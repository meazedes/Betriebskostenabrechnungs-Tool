"""Verbindet Datenbank und Rechenkern."""
from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal

from . import calc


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


def lade_abrechnung(db, abrechnung_id: int):
    abr = db.eins("SELECT * FROM abrechnungen WHERE id=?", abrechnung_id)
    beginn, ende = parse_datum(abr["beginn"]), parse_datum(abr["ende"])
    einheiten_db = db.einheiten(abr["objekt_id"])
    einheiten = [calc.Einheit(e["id"], e["bezeichnung"] or e["nr"], e["wohnflaeche"], e["nutzflaeche"], e["mea"])
                 for e in einheiten_db]
    mvs, mieter_db = [], {}
    ohne_hk = (abr.get("hk_modus") or "extern") == "keine"
    for m in db.mieter_von_objekt(abr["objekt_id"]):
        am = db.abr_mieter(abrechnung_id, m["id"])
        if ohne_hk:
            am = {**am, "heizkosten": None, "hk_pdf": None}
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
                                  Decimal(str(k["haushaltsnah"] or 0)), k["kostenart"] or "")
              for k in db.kosten(abrechnung_id)]
    erg, leer, hinweise = calc.berechne(beginn, ende, einheiten, mvs, kosten)
    return {"abr": abr, "beginn": beginn, "ende": ende, "objekt": db.eins("SELECT * FROM objekte WHERE id=?", abr["objekt_id"]),
            "vermieter": db.vermieter_von_objekt(abr["objekt_id"]),
            "einheiten": {e["id"]: e for e in einheiten_db}, "mieter": mieter_db, "ergebnisse": erg,
            "leerstand": leer, "hinweise": hinweise, "kosten": kosten}
