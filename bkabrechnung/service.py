"""Verbindet Datenbank und Rechenkern."""
from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal

from . import calc


def _dez(x):
    return None if x is None or x == "" else Decimal(str(x))


def parse_datum(s) -> date | None:
    if not s:
        return None
    if isinstance(s, date):
        return s
    for fmt in ("%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(str(s).strip(), fmt).date()
        except ValueError:
            pass
    return None


def fmt_datum(d: date | None) -> str:
    return d.strftime("%d.%m.%Y") if d else ""


def euro(x) -> str:
    x = Decimal(str(x or 0)).quantize(Decimal("0.01"))
    s = f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{s} €"


def zahl(x, stellen=2) -> str:
    s = f"{float(x or 0):,.{stellen}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def monat_text(d: date | None) -> str:
    return d.strftime("%m/%Y") if d else ""


def staffel(m: dict, feld: str) -> list[tuple[date, Decimal]]:
    """Vorauszahlungs-Staffel: Grundbetrag ab Einzug/01.01.1900 plus Änderungen aus vz_staffel (JSON)."""
    st = []
    if m.get(f"{feld}_monat") is not None:
        st.append((date(1900, 1, 1), Decimal(str(m[f"{feld}_monat"]))))
    for eintrag in json.loads(m.get("vz_staffel") or "[]"):
        if eintrag.get(feld) is not None and parse_datum(eintrag.get("ab")):
            st.append((parse_datum(eintrag["ab"]), Decimal(str(eintrag[feld]))))
    return st


def berechnete_vz(m: dict, beginn: date, ende: date) -> tuple[Decimal, Decimal]:
    ein, aus = parse_datum(m["einzug"]), parse_datum(m["auszug"])
    return (calc.vorauszahlungen(beginn, ende, ein, aus, staffel(m, "vz_bk")),
            calc.vorauszahlungen(beginn, ende, ein, aus, staffel(m, "vz_hk")))


# ---------------------------------------------------------------- Heizkosten im Programm
HK_UEBERNEHMEN = ("energietraeger", "hi", "brennwert", "verbrauchsanteil", "messung", "ww_aktiv", "ww_methode",
                  "ww_temp", "nebenkosten")


def _hk_basis(db, abr):
    einheiten = db.einheiten(abr["objekt_id"])
    mieter = [{"id": m["id"], "einheit_id": m["einheit_id"], "name": m["name"],
               "einzug": parse_datum(m["einzug"]), "auszug": parse_datum(m["auszug"])}
              for m in db.mieter_von_objekt(abr["objekt_id"])]
    return einheiten, mieter


def vorige_hk_abrechnung(db, abr) -> dict | None:
    """Die letzte frühere Abrechnung desselben Objekts mit im Programm erstellter Heizkostenabrechnung."""
    for a in db.abrechnungen(abr["objekt_id"]):
        if a["ende"] < abr["beginn"] and (a.get("hk_modus") == "programm") and db.hk_eingaben(a["id"]):
            return a
    return None


def hk_berechnen_fuer(db, abr, eingaben=None):
    from . import hk_calc
    e = eingaben if eingaben is not None else db.hk_eingaben(abr["id"])
    if not e:
        return None
    einheiten, mieter = _hk_basis(db, abr)
    return hk_calc.berechne_hk(parse_datum(abr["beginn"]), parse_datum(abr["ende"]), einheiten, mieter, e)


def hk_eingaben(db, abr) -> dict:
    """Gespeicherte Eingaben oder ein Vorschlag aus der Vorjahresabrechnung (Anfangsbestand, Zählerstände alt)."""
    e = db.hk_eingaben(abr["id"])
    if e:
        return e
    e = {"energietraeger": "Erdgas", "verbrauchsanteil": 70, "messung": "wmz", "ww_aktiv": False,
         "ww_methode": "formel", "ww_temp": 60, "posten": [], "nebenkosten": {}, "ablesung": {}, "zwischen": {}}
    vor = vorige_hk_abrechnung(db, abr)
    if vor:
        alt = db.hk_eingaben(vor["id"])
        e.update({k: alt[k] for k in HK_UEBERNEHMEN if k in alt})
        e["nebenkosten"] = {k: None for k in (alt.get("nebenkosten") or {})}
        e["ablesung"] = {k: {"heiz_alt": a.get("heiz_neu"), "ww_alt": a.get("ww_neu")}
                         for k, a in (alt.get("ablesung") or {}).items()}
        try:
            g = hk_berechnen_fuer(db, vor, alt)
            if g.werte.get("bestand"):
                e["anfang_menge"] = str(g.werte["ende_menge"])
                e["anfang_betrag"] = str(g.werte["wert_ende"])
        except Exception:
            pass
    return e


def hk_vorjahr(db, abr) -> dict:
    """Verbrauch je Mieter und Einheit aus der Vorjahresabrechnung (für § 6a HeizKostenV)."""
    vor = vorige_hk_abrechnung(db, abr)
    if not vor:
        return {}
    try:
        g = hk_berechnen_fuer(db, vor)
    except Exception:
        return {}
    if not g:
        return {}
    return {"zeitraum": f"{fmt_datum(parse_datum(vor['beginn']))} bis {fmt_datum(parse_datum(vor['ende']))}",
            "messung": g.werte["messung"],
            "mieter": {r.mieter_id: r for r in g.ergebnisse if r.mieter_id is not None},
            "durchschnitt_kwh_m2": g.werte.get("durchschnitt_kwh_m2")}


def lade_abrechnung(db, abrechnung_id: int):
    abr = db.eins("SELECT * FROM abrechnungen WHERE id=?", abrechnung_id)
    beginn, ende = parse_datum(abr["beginn"]), parse_datum(abr["ende"])
    einheiten_db = db.einheiten(abr["objekt_id"])
    einheiten = [calc.Einheit(e["id"], e["bezeichnung"] or e["nr"], e["wohnflaeche"], e["nutzflaeche"], e["mea"])
                 for e in einheiten_db]
    mvs, mieter_db = [], {}
    ohne_hk = (abr.get("hk_modus") or "extern") == "keine"
    hk = None
    hk_fehler = None
    if abr.get("hk_modus") == "programm":
        try:
            hk = hk_berechnen_fuer(db, abr)
        except ValueError as ex:
            hk_fehler = str(ex)
    hk_mieter = {r.mieter_id: r for r in hk.ergebnisse if r.mieter_id is not None} if hk else {}
    haupt = db.sev_haupteinheit(abr["objekt_id"])
    sev_hinweise = []
    for m in db.mieter_von_objekt(abr["objekt_id"]):
        if haupt and m["einheit_id"] != haupt["id"]:
            sev_hinweise.append(f"{m['name']} ist bei „{m['einheit'] or m['einheit_nr']}“ eingetragen und wird nicht "
                                f"berücksichtigt. Bei Eigentumswohnungen läuft alles über „{haupt['bezeichnung']}“. "
                                "Bitte dort eintragen und hier löschen.")
            continue
        am = db.abr_mieter(abrechnung_id, m["id"])
        if ohne_hk:
            am = {**am, "heizkosten": None, "hk_pdf": None}
        elif abr.get("hk_modus") == "programm":
            r = hk_mieter.get(m["id"])
            am = {**am, "heizkosten": float(r.endbetrag) if r else 0.0, "hk_pdf": None}
        vbk, vhk = berechnete_vz(m, beginn, ende)
        mvs.append(calc.Mietverhaeltnis(
            m["id"], m["einheit_id"], m["name"], parse_datum(m["einzug"]), parse_datum(m["auszug"]),
            m["personen"] or 0,
            Decimal(str(am["vz_bk"])) if am["vz_bk"] is not None else vbk,
            Decimal(str(am["vz_hk"])) if am["vz_hk"] is not None else vhk,
            Decimal(str(am["heizkosten"])) if am["heizkosten"] is not None else None))
        mieter_db[m["id"]] = {**m, **{"hk_pdf": am["hk_pdf"]}}
    kosten = [calc.Kostenposition(k["id"], k["bezeichnung"], Decimal(str(k["betrag"] or 0)), k["schluessel"],
                                  k["einheiten"], {a: Decimal(str(b or 0)) for a, b in k["werte"].items()},
                                  Decimal(str(k["haushaltsnah"] or 0)), k["kostenart"] or "",
                                  k.get("weg_einheit") or "", _dez(k.get("weg_gesamt")), _dez(k.get("weg_anteil")),
                                  _dez(k.get("weg_betrag")))
              for k in db.kosten(abrechnung_id)]
    erg, leer, hinweise = calc.berechne(beginn, ende, einheiten, mvs, kosten)
    hinweise += sev_hinweise
    sev_text = None
    if haupt:
        neben = [e["bezeichnung"] or e["nr"] for e in einheiten_db if e["id"] != haupt["id"]]
        sev_text = (haupt["bezeichnung"] or haupt["nr"]) + (" mit " + ", ".join(neben[:-1]) +
                                                            (" und " if len(neben) > 1 else "") + neben[-1]
                                                            if neben else "")
    if abr.get("hk_modus") == "programm":
        if hk_fehler:
            hinweise.append(f"Heizkosten: {hk_fehler}")
        elif not hk:
            hinweise.append("Die Heizkostenabrechnung ist noch nicht erfasst (Reiter Heizkosten).")
        else:
            hinweise += [f"Heizkosten: {h}" for h in hk.hinweise]
    return {"abr": abr, "beginn": beginn, "ende": ende, "objekt": db.eins("SELECT * FROM objekte WHERE id=?", abr["objekt_id"]),
            "vermieter": {k: ("" if v is None else v) for k, v in db.vermieter_von_objekt(abr["objekt_id"]).items()},
            "einheiten": {e["id"]: e for e in einheiten_db}, "mieter": mieter_db, "ergebnisse": erg,
            "leerstand": leer, "hinweise": hinweise, "kosten": kosten, "hk": hk, "sev_text": sev_text,
            "hk_mieter": hk_mieter, "hk_vorjahr": hk_vorjahr(db, abr) if hk else {}}
