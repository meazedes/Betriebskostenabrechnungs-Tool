"""Datensicherung und Export: komplettes Programm oder einzelnes Objekt als ZIP-Datei. Alles lokal."""
from __future__ import annotations

import json
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from . import __version__

FORMAT = 1
AUTO_BEHALTEN = 10


class SicherungsFehler(Exception):
    pass


# ---------------------------------------------------------------- Gesamtsicherung
def sicherung_erstellen(db, ziel: Path) -> Path:
    """Datenbank (konsistente Kopie) und alle abgelegten Heizkosten-PDFs in eine ZIP-Datei."""
    ziel = Path(ziel)
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ordner = db.pfad.parent
    with tempfile.TemporaryDirectory() as tmp:
        kopie = Path(tmp) / "daten.sqlite"
        ziel_con = sqlite3.connect(kopie)
        db.con.backup(ziel_con)
        ziel_con.close()
        with zipfile.ZipFile(ziel, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("sicherung.json", json.dumps({"art": "gesamt", "format": FORMAT, "version": __version__,
                                                     "erstellt": datetime.now().isoformat(timespec="seconds"),
                                                     "datenordner": str(ordner)}, ensure_ascii=False))
            z.write(kopie, "daten.sqlite")
            hk = ordner / "heizkosten"
            if hk.exists():
                for f in hk.rglob("*"):
                    if f.is_file():
                        z.write(f, f"heizkosten/{f.relative_to(hk).as_posix()}")
    return ziel


def auto_sicherung(db) -> Path | None:
    """Beim Beenden: Sicherung in den Datenordner, die letzten AUTO_BEHALTEN bleiben erhalten."""
    ordner = db.pfad.parent / "Sicherungen"
    ziel = ordner / f"auto_{datetime.now():%Y-%m-%d_%H%M%S}.zip"
    try:
        sicherung_erstellen(db, ziel)
    except Exception:
        return None
    for alt in sorted(ordner.glob("auto_*.zip"))[:-AUTO_BEHALTEN]:
        try:
            alt.unlink()
        except OSError:
            pass
    if (db.einstellung("sicherung_ordner") or "").strip():
        try:
            extra = Path(db.einstellung("sicherung_ordner"))
            extra.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ziel, extra / ziel.name)
            for alt in sorted(extra.glob("auto_*.zip"))[:-AUTO_BEHALTEN]:
                alt.unlink()
        except OSError:
            pass
    return ziel


def sicherung_lesen(quelle: Path) -> dict:
    try:
        with zipfile.ZipFile(quelle) as z:
            info = json.loads(z.read("sicherung.json"))
    except (KeyError, zipfile.BadZipFile, json.JSONDecodeError):
        raise SicherungsFehler("Die Datei ist keine Datensicherung dieses Programms.")
    return info


def wiederherstellen(db, quelle: Path) -> Path:
    """Ersetzt alle Daten durch die Sicherung. Vorher wird der aktuelle Stand automatisch gesichert.
    Danach muss das Programm neu gestartet werden. Gibt den Pfad der Vorher-Sicherung zurück."""
    info = sicherung_lesen(quelle)
    if info.get("art") != "gesamt":
        raise SicherungsFehler("Das ist ein Objekt-Export. Bitte „Objekt importieren“ verwenden.")
    ordner = db.pfad.parent
    vorher = sicherung_erstellen(db, ordner / "Sicherungen" / f"vor_wiederherstellung_{datetime.now():%Y-%m-%d_%H%M%S}.zip")
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(quelle) as z:
            z.extractall(tmp)
        neu = sqlite3.connect(Path(tmp) / "daten.sqlite")
        neu.backup(db.con)  # überschreibt die laufende Datenbank vollständig
        neu.close()
        hk_alt = ordner / "heizkosten"
        hk_neu = Path(tmp) / "heizkosten"
        if hk_neu.exists():
            shutil.copytree(hk_neu, hk_alt, dirs_exist_ok=True)
    # Pfade der Heizkosten-PDFs an den Datenordner dieses PCs anpassen
    alt_ordner = info.get("datenordner") or ""
    for r in db.alle("SELECT abrechnung_id, mieter_id, hk_pdf FROM abr_mieter WHERE hk_pdf IS NOT NULL"):
        p = r["hk_pdf"]
        if alt_ordner and p.startswith(alt_ordner):
            rest = p[len(alt_ordner):].lstrip("\\/")
            db.con.execute("UPDATE abr_mieter SET hk_pdf=? WHERE abrechnung_id=? AND mieter_id=?",
                           (str(ordner / Path(rest.replace("\\", "/"))), r["abrechnung_id"], r["mieter_id"]))
    db.con.commit()
    db._migrieren()
    db.con.commit()
    return vorher


# ---------------------------------------------------------------- Objekt-Export
def objekt_exportieren(db, objekt_id: int, ziel: Path) -> Path:
    o = db.eins("SELECT * FROM objekte WHERE id=?", objekt_id)
    if not o:
        raise SicherungsFehler("Objekt nicht gefunden.")
    daten = {
        "objekt": o,
        "vermieter": db.eins("SELECT * FROM vermieter WHERE id=?", o["vermieter_id"]) if o.get("vermieter_id") else None,
        "einheiten": db.alle("SELECT * FROM einheiten WHERE objekt_id=?", objekt_id),
        "mieter": db.alle("SELECT m.* FROM mieter m JOIN einheiten e ON e.id=m.einheit_id WHERE e.objekt_id=?",
                          objekt_id),
        "abrechnungen": db.alle("SELECT * FROM abrechnungen WHERE objekt_id=?", objekt_id),
    }
    aids = [a["id"] for a in daten["abrechnungen"]]
    ph = ",".join("?" * len(aids)) or "NULL"
    daten["kosten"] = db.alle(f"SELECT * FROM kosten WHERE abrechnung_id IN ({ph})", *aids)
    daten["abr_mieter"] = db.alle(f"SELECT * FROM abr_mieter WHERE abrechnung_id IN ({ph})", *aids)
    daten["hk_daten"] = db.alle(f"SELECT * FROM hk_daten WHERE abrechnung_id IN ({ph})", *aids)
    ziel = Path(ziel)
    ziel.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ziel, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("sicherung.json", json.dumps({"art": "objekt", "format": FORMAT, "version": __version__,
                                                 "erstellt": datetime.now().isoformat(timespec="seconds"),
                                                 "objekt": o.get("bezeichnung")}, ensure_ascii=False))
        for am in daten["abr_mieter"]:
            p = am.get("hk_pdf")
            if p and Path(p).exists():
                name = f"pdf/{am['abrechnung_id']}_{am['mieter_id']}.pdf"
                z.write(p, name)
                am["hk_pdf"] = name
            else:
                am["hk_pdf"] = None
        z.writestr("objekt.json", json.dumps(daten, ensure_ascii=False, default=str, indent=1))
    return ziel


def objekt_importieren(db, quelle: Path) -> int:
    """Legt das Objekt mit allen Daten neu an (neue interne IDs). Gibt die neue Objekt-ID zurück."""
    from .db import datenordner
    info = sicherung_lesen(quelle)
    if info.get("art") != "objekt":
        raise SicherungsFehler("Das ist eine Gesamtsicherung. Bitte „Datensicherung wiederherstellen“ verwenden.")
    with zipfile.ZipFile(quelle) as z:
        daten = json.loads(z.read("objekt.json"))
        con = db.con

        def neu(tabelle, zeile, **ersetze):
            z_ = {k: v for k, v in zeile.items() if k != "id"}
            z_.update(ersetze)
            spalten = {r[1] for r in con.execute(f"PRAGMA table_info({tabelle})")}
            z_ = {k: v for k, v in z_.items() if k in spalten}
            cur = con.execute(f"INSERT INTO {tabelle} ({','.join(z_)}) VALUES ({','.join('?' * len(z_))})",
                              list(z_.values()))
            return cur.lastrowid

        o = dict(daten["objekt"])
        if not db.liegenschaftsnr_frei(o.get("objekt_nr") or ""):
            raise SicherungsFehler(f"Ein Objekt mit der Liegenschafts-Nr. {o['objekt_nr']} gibt es hier schon.")
        vid = None
        if daten.get("vermieter"):
            v = daten["vermieter"]
            r = db.eins("SELECT id FROM vermieter WHERE name=?", v.get("name"))
            vid = r["id"] if r else neu("vermieter", v)
        oid = neu("objekte", o, vermieter_id=vid)
        e_map = {e["id"]: neu("einheiten", e, objekt_id=oid) for e in daten["einheiten"]}
        m_map = {m["id"]: neu("mieter", m, einheit_id=e_map[m["einheit_id"]]) for m in daten["mieter"]}
        a_map = {a["id"]: neu("abrechnungen", a, objekt_id=oid) for a in daten["abrechnungen"]}
        for k in daten["kosten"]:
            einh = json.loads(k["einheiten"]) if k.get("einheiten") else None
            werte = json.loads(k.get("werte") or "{}")
            neu("kosten", k, abrechnung_id=a_map[k["abrechnung_id"]],
                einheiten=json.dumps(sorted(e_map[int(x)] for x in einh)) if einh is not None else None,
                werte=json.dumps({str(m_map[int(a)]): b for a, b in werte.items() if int(a) in m_map}))
        ablage = datenordner() / "heizkosten"
        for am in daten["abr_mieter"]:
            pdf = None
            if am.get("hk_pdf"):
                ordner = ablage / f"abrechnung_{a_map[am['abrechnung_id']]}"
                ordner.mkdir(parents=True, exist_ok=True)
                pdf = ordner / f"HK_import_{m_map[am['mieter_id']]}.pdf"
                pdf.write_bytes(z.read(am["hk_pdf"]))
                pdf = str(pdf)
            neu("abr_mieter", am, abrechnung_id=a_map[am["abrechnung_id"]], mieter_id=m_map[am["mieter_id"]],
                hk_pdf=pdf, dok_nr=am.get("dok_nr"))
        for h in daten["hk_daten"]:
            e = json.loads(h["daten"])
            e["ablesung"] = {str(e_map[int(k)]): v for k, v in (e.get("ablesung") or {}).items() if int(k) in e_map}
            e["zwischen"] = {str(m_map[int(k)]): v for k, v in (e.get("zwischen") or {}).items() if int(k) in m_map}
            con.execute("INSERT INTO hk_daten VALUES (?,?)", (a_map[h["abrechnung_id"]], json.dumps(e, ensure_ascii=False)))
    db.con.commit()
    return oid
