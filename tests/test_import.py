from pathlib import Path
from bkabrechnung.db import DB
from bkabrechnung.importer import importiere

MUSTER = Path("vorlagen/Muster_Stammdaten_Import.xlsx")


def test_import_muster(tmp_path):
    db = DB(tmp_path / "t.sqlite")
    oid, w = importiere(db, MUSTER)
    assert db.eins("SELECT * FROM objekte WHERE id=?", oid)["ort"] == "Köln"
    e = db.einheiten(oid)
    assert [x["nr"] for x in e] == ["01", "02", "03", "G1"]
    assert e[0]["wohnflaeche"] == 72.5 and e[0]["nutzer_nr"] == "001"
    oid2, w2 = importiere(db, MUSTER)
    assert oid2 == oid and len(db.einheiten(oid)) == 4
