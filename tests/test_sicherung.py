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
