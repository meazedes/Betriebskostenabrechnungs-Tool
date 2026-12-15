import json
from pathlib import Path
from test_pdf import beispiel
from bkabrechnung import sicherung, service
from bkabrechnung.db import DB


def test_gesamt_und_objekt(tmp_path):
    db, a, (m1, m2, m3) = beispiel(tmp_path)
    oid = db.eins("SELECT objekt_id FROM abrechnungen WHERE id=?", a)["objekt_id"]
    e = {x["nr"]: x["id"] for x in db.einheiten(oid)}
    db.setze_hk_eingaben(a, {"ablesung": {str(e["01"]): {"heiz_neu": 5}}, "zwischen": {str(m2): {"heiz": 1}}})
    z = sicherung.sicherung_erstellen(db, tmp_path / "s.zip")
    vorher = service.lade_abrechnung(db, a)["ergebnisse"][0].saldo
    db.loeschen("objekte", oid)
    assert not db.objekte()
    sicherung.wiederherstellen(db, z)
    assert db.objekte() and service.lade_abrechnung(db, a)["ergebnisse"][0].saldo == vorher
    # Objekt-Export in eine leere Datenbank
    x = sicherung.objekt_exportieren(db, oid, tmp_path / "o.zip")
    db2 = DB(tmp_path / "neu.sqlite")
    oid2 = sicherung.objekt_importieren(db2, x)
    a2 = db2.abrechnungen(oid2)[0]["id"]
    assert service.lade_abrechnung(db2, a2)["ergebnisse"][0].saldo == vorher
    h = db2.hk_eingaben(a2)
    neue_e = {x["nr"]: x["id"] for x in db2.einheiten(oid2)}
    assert list(h["ablesung"]) == [str(neue_e["01"])]
    try:
        sicherung.objekt_importieren(db2, x)
        assert False
    except sicherung.SicherungsFehler:
        pass


def test_sev_eine_abrechnung(tmp_path):
    db = DB(tmp_path / "s.sqlite")
    v = db.einfuegen("vermieter", {"name": "Kern"})
    oid = db.einfuegen("objekte", {"bezeichnung": "ETW", "strasse": "A", "hausnr": "1", "plz": "1", "ort": "B",
                                   "objektart": "SEV", "vermieter_id": v})
    w = db.einfuegen("einheiten", {"objekt_id": oid, "nr": "12", "bezeichnung": "Whg. 12", "art": "Wohnung", "mea": 85})
    s1 = db.einfuegen("einheiten", {"objekt_id": oid, "nr": "S01", "bezeichnung": "Stellplatz 1", "art": "Stellplatz", "mea": 2})
    db.einfuegen("einheiten", {"objekt_id": oid, "nr": "S02", "bezeichnung": "Stellplatz 2", "art": "Stellplatz", "mea": 2})
    db.einfuegen("mieter", {"einheit_id": w, "name": "Tom"})
    db.einfuegen("mieter", {"einheit_id": s1, "name": "Tom"})
    a = db.einfuegen("abrechnungen", {"objekt_id": oid, "beginn": "2025-01-01", "ende": "2025-12-31", "hk_modus": "keine"})
    db.speichere_kosten({"abrechnung_id": a, "kostenart": "8", "bezeichnung": "Müll", "betrag": 1000, "schluessel": "weg",
                         "weg_einheit": "MEA", "weg_gesamt": 1000, "weg_anteil": 89})
    d = service.lade_abrechnung(db, a)
    assert len(d["ergebnisse"]) == 1 and str(d["ergebnisse"][0].summe_bk) == "89.00"
    assert d["sev_text"] == "Whg. 12 mit Stellplatz 1 und Stellplatz 2"
    assert any("Stellplatz 1" in h for h in d["hinweise"])
