"""Lokale Datenhaltung in einer SQLite-Datei. Keine Netzwerkzugriffe."""
from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS einstellungen (schluessel TEXT PRIMARY KEY, wert TEXT);
CREATE TABLE IF NOT EXISTS vermieter (
  id INTEGER PRIMARY KEY, name TEXT, name2 TEXT, strasse TEXT, plz TEXT, ort TEXT, telefon TEXT,
  email TEXT, kontoinhaber TEXT, iban TEXT, bic TEXT, bank TEXT, logo_pfad TEXT, bemerkung TEXT);
CREATE TABLE IF NOT EXISTS objekte (
  id INTEGER PRIMARY KEY, objekt_nr TEXT, bezeichnung TEXT, strasse TEXT, hausnr TEXT, plz TEXT,
  ort TEXT, ortsteil TEXT, objektart TEXT, baujahr TEXT, gebaeude_anzahl TEXT, grundstueck TEXT,
  vermieter_id INTEGER REFERENCES vermieter(id), heizungsart TEXT, ww_zentral TEXT,
  hk_dienstleister TEXT, liegenschaft_nr TEXT, grundsteuer_az TEXT, zeitraum_beginn TEXT,
  zeitraum_ende TEXT, bemerkung TEXT);
CREATE TABLE IF NOT EXISTS einheiten (
  id INTEGER PRIMARY KEY, objekt_id INTEGER REFERENCES objekte(id) ON DELETE CASCADE,
  nr TEXT, bezeichnung TEXT, art TEXT, gebaeude TEXT, geschoss TEXT, lage TEXT, zimmer REAL,
  wohnflaeche REAL, nutzflaeche REAL, heizflaeche REAL, mea REAL, nutzer_nr TEXT,
  kw_zaehler TEXT, ww_zaehler TEXT, strom_zaehler TEXT, ust TEXT, bemerkung TEXT);
CREATE TABLE IF NOT EXISTS mieter (
  id INTEGER PRIMARY KEY, einheit_id INTEGER REFERENCES einheiten(id) ON DELETE CASCADE,
  anrede TEXT, name TEXT, name2 TEXT, strasse TEXT, plz TEXT, ort TEXT, email TEXT,
  einzug TEXT, auszug TEXT, personen REAL DEFAULT 1, vz_bk_monat REAL, vz_hk_monat REAL,
  vz_staffel TEXT, bemerkung TEXT);
CREATE TABLE IF NOT EXISTS abrechnungen (
  id INTEGER PRIMARY KEY, objekt_id INTEGER REFERENCES objekte(id) ON DELETE CASCADE,
  beginn TEXT, ende TEXT, datum TEXT, notiz TEXT);
CREATE TABLE IF NOT EXISTS kosten (
  id INTEGER PRIMARY KEY, abrechnung_id INTEGER REFERENCES abrechnungen(id) ON DELETE CASCADE,
  kostenart TEXT, bezeichnung TEXT, betrag REAL, schluessel TEXT, einheiten TEXT,
  werte TEXT, haushaltsnah REAL DEFAULT 0, sort INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS abr_mieter (
  abrechnung_id INTEGER REFERENCES abrechnungen(id) ON DELETE CASCADE,
  mieter_id INTEGER REFERENCES mieter(id) ON DELETE CASCADE,
  vz_bk REAL, vz_hk REAL, heizkosten REAL, hk_pdf TEXT, PRIMARY KEY (abrechnung_id, mieter_id));
CREATE TABLE IF NOT EXISTS hk_daten (
  abrechnung_id INTEGER PRIMARY KEY REFERENCES abrechnungen(id) ON DELETE CASCADE, daten TEXT);
"""


def datenordner() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".local" / "share")
    p = Path(base) / "Betriebskostenabrechnung"
    (p / "heizkosten").mkdir(parents=True, exist_ok=True)
    return p


class DB:
    def __init__(self, pfad: Path | str | None = None):
        self.pfad = Path(pfad) if pfad else datenordner() / "daten.sqlite"
        self.con = sqlite3.connect(self.pfad)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA foreign_keys = ON")
        self.con.executescript(SCHEMA)
        self._migrieren()
        self.con.commit()

    def _spalte_fehlt(self, tabelle, spalte):
        return spalte not in {r[1] for r in self.con.execute(f"PRAGMA table_info({tabelle})")}

    def _migrieren(self):
        """Ältere Datenbanken still auf den aktuellen Stand bringen."""
        if self._spalte_fehlt("abrechnungen", "hk_modus"):
            self.con.execute("ALTER TABLE abrechnungen ADD COLUMN hk_modus TEXT DEFAULT 'extern'")
        if self._spalte_fehlt("abr_mieter", "dok_nr"):
            self.con.execute("ALTER TABLE abr_mieter ADD COLUMN dok_nr TEXT")
        for spalte, typ in (("weg_einheit", "TEXT"), ("weg_gesamt", "REAL"), ("weg_anteil", "REAL"),
                            ("weg_betrag", "REAL")):
            if self._spalte_fehlt("kosten", spalte):
                self.con.execute(f"ALTER TABLE kosten ADD COLUMN {spalte} {typ}")
        if self._spalte_fehlt("objekte", "in_verwaltung"):
            self.con.execute("ALTER TABLE objekte ADD COLUMN in_verwaltung TEXT")
            self.con.execute("UPDATE objekte SET in_verwaltung = CASE WHEN COALESCE(objekt_nr,'')<>'' THEN 'ja' "
                             "ELSE 'nein' END")
            for r in self.con.execute("SELECT id FROM objekte WHERE COALESCE(objekt_nr,'')=''").fetchall():
                self.con.execute("UPDATE objekte SET objekt_nr=? WHERE id=?", (self.naechste_liegenschaftsnr(), r[0]))

    # --- allgemein
    def alle(self, sql, *args):
        return [dict(r) for r in self.con.execute(sql, args).fetchall()]

    def eins(self, sql, *args):
        r = self.con.execute(sql, args).fetchone()
        return dict(r) if r else None

    def einfuegen(self, tabelle: str, daten: dict) -> int:
        if tabelle == "objekte":
            daten = dict(daten)
            if (daten.get("objekt_nr") or "").strip():
                daten.setdefault("in_verwaltung", "ja")
            else:
                daten["objekt_nr"], daten["in_verwaltung"] = self.naechste_liegenschaftsnr(), "nein"
        cols = ",".join(daten)
        cur = self.con.execute(f"INSERT INTO {tabelle} ({cols}) VALUES ({','.join('?' * len(daten))})",
                               list(daten.values()))
        self.con.commit()
        return cur.lastrowid

    def aendern(self, tabelle: str, id_: int, daten: dict):
        if not daten:
            return
        sets = ",".join(f"{k}=?" for k in daten)
        self.con.execute(f"UPDATE {tabelle} SET {sets} WHERE id=?", [*daten.values(), id_])
        self.con.commit()

    def loeschen(self, tabelle: str, id_: int):
        self.con.execute(f"DELETE FROM {tabelle} WHERE id=?", (id_,))
        self.con.commit()

    # --- Einstellungen
    def einstellung(self, k: str, standard: str = "") -> str:
        r = self.eins("SELECT wert FROM einstellungen WHERE schluessel=?", k)
        return r["wert"] if r and r["wert"] is not None else standard

    def setze_einstellung(self, k: str, v: str):
        self.con.execute("INSERT OR REPLACE INTO einstellungen VALUES (?,?)", (k, v))
        self.con.commit()

    # --- Liegenschaftsnummern
    def naechste_liegenschaftsnr(self) -> str:
        """Nummer für Objekte ohne eigene (interne) Nummer: Anlagejahr und vierstellige fortlaufende Nummer,
        z. B. 2026-0001. Der Zähler läuft über alle Jahre weiter und beginnt bei 0001."""
        from datetime import date
        jahr = date.today().year
        n = int(self.einstellung("liegenschaft_zaehler", "0") or 0)
        while True:
            n += 1
            nr = f"{jahr}-{n:04d}"
            if not self.eins("SELECT id FROM objekte WHERE objekt_nr=?", nr):
                break
        self.con.execute("INSERT OR REPLACE INTO einstellungen VALUES (?,?)", ("liegenschaft_zaehler", str(n)))
        return nr

    def liegenschaftsnr_frei(self, nr: str, ausser_id=None) -> bool:
        r = self.eins("SELECT id FROM objekte WHERE objekt_nr=? AND id<>?", nr, ausser_id or -1)
        return r is None

    # --- Fachliche Abfragen
    def objekte(self):
        return self.alle("SELECT * FROM objekte ORDER BY bezeichnung")

    def vermieter(self):
        return self.alle("SELECT * FROM vermieter ORDER BY name")

    def vermieter_von_objekt(self, objekt_id):
        return self.eins("SELECT v.* FROM vermieter v JOIN objekte o ON o.vermieter_id=v.id WHERE o.id=?",
                         objekt_id) or {}

    def einheiten(self, objekt_id):
        return self.alle("SELECT * FROM einheiten WHERE objekt_id=? ORDER BY nr", objekt_id)

    def sev_haupteinheit(self, objekt_id) -> dict | None:
        """Bei einer Eigentumswohnung (SEV) die Wohnung, über die Mieter und Abrechnung laufen.
        Stellplätze und Garagen desselben Objekts werden mit ihr zusammen abgerechnet."""
        o = self.eins("SELECT objektart FROM objekte WHERE id=?", objekt_id) or {}
        if o.get("objektart") != "SEV":
            return None
        e = self.einheiten(objekt_id)
        return next((x for x in e if (x["art"] or "").lower() == "wohnung"), e[0] if e else None)

    def mieter_von_einheit(self, einheit_id):
        return self.alle("SELECT * FROM mieter WHERE einheit_id=? ORDER BY einzug", einheit_id)

    def mieter_von_objekt(self, objekt_id):
        return self.alle("""SELECT m.*, e.bezeichnung AS einheit, e.nr AS einheit_nr, e.nutzer_nr
                            FROM mieter m JOIN einheiten e ON e.id=m.einheit_id
                            WHERE e.objekt_id=? ORDER BY e.nr, m.einzug""", objekt_id)

    def abrechnungen(self, objekt_id):
        return self.alle("SELECT * FROM abrechnungen WHERE objekt_id=? ORDER BY beginn DESC", objekt_id)

    def kosten(self, abrechnung_id):
        rows = self.alle("SELECT * FROM kosten WHERE abrechnung_id=? ORDER BY sort, id", abrechnung_id)
        for r in rows:
            r["einheiten"] = set(json.loads(r["einheiten"])) if r["einheiten"] else None
            r["werte"] = {int(k): v for k, v in json.loads(r["werte"] or "{}").items()}
        return rows

    def speichere_kosten(self, k: dict) -> int:
        daten = dict(k)
        daten["einheiten"] = json.dumps(sorted(k["einheiten"])) if k.get("einheiten") is not None else None
        daten["werte"] = json.dumps({str(a): b for a, b in (k.get("werte") or {}).items()})
        kid = daten.pop("id", None)
        if kid:
            self.aendern("kosten", kid, daten)
            return kid
        return self.einfuegen("kosten", daten)

    def hk_eingaben(self, abrechnung_id) -> dict | None:
        """Eingaben der im Programm erstellten Heizkostenabrechnung (JSON) oder None."""
        r = self.eins("SELECT daten FROM hk_daten WHERE abrechnung_id=?", abrechnung_id)
        return json.loads(r["daten"]) if r and r["daten"] else None

    def setze_hk_eingaben(self, abrechnung_id, daten: dict):
        self.con.execute("INSERT OR REPLACE INTO hk_daten VALUES (?,?)",
                         (abrechnung_id, json.dumps(daten, ensure_ascii=False, default=str)))
        self.con.commit()

    def abr_mieter(self, abrechnung_id, mieter_id):
        r = self.eins("SELECT * FROM abr_mieter WHERE abrechnung_id=? AND mieter_id=?", abrechnung_id, mieter_id)
        return r or {"abrechnung_id": abrechnung_id, "mieter_id": mieter_id,
                     "vz_bk": None, "vz_hk": None, "heizkosten": None, "hk_pdf": None, "dok_nr": None}

    def setze_abr_mieter(self, abrechnung_id, mieter_id, **werte):
        cur = self.abr_mieter(abrechnung_id, mieter_id)
        cur.update(werte)
        self.con.execute("INSERT OR REPLACE INTO abr_mieter (abrechnung_id, mieter_id, vz_bk, vz_hk, heizkosten, "
                         "hk_pdf, dok_nr) VALUES (?,?,?,?,?,?,?)",
                         (abrechnung_id, mieter_id, cur["vz_bk"], cur["vz_hk"], cur["heizkosten"], cur["hk_pdf"],
                          cur.get("dok_nr")))
        self.con.commit()

    def dokumentnummer(self, abrechnung_id, mieter_id, jahr: int) -> str:
        """Eindeutige, fortlaufende Nummer je Abrechnungsdokument (BK-JJJJ-NNNN). Bleibt beim Neuerstellen gleich."""
        vorhanden = self.abr_mieter(abrechnung_id, mieter_id).get("dok_nr")
        if vorhanden:
            return vorhanden
        schluessel = f"dok_zaehler_{jahr}"
        n = int(self.einstellung(schluessel, "0") or 0) + 1
        nr = f"BK-{jahr}-{n:04d}"
        self.setze_einstellung(schluessel, str(n))
        self.setze_abr_mieter(abrechnung_id, mieter_id, dok_nr=nr)
        return nr
