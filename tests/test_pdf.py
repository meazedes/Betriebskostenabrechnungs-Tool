import json
from pathlib import Path
from pypdf import PdfReader
from reportlab.pdfgen import canvas
from bkabrechnung.db import DB
from bkabrechnung.importer import importiere
from bkabrechnung import service, heizpdf
from bkabrechnung.pdf import Brief

MUSTER = Path("vorlagen/Muster_Stammdaten_Import.xlsx")


def beispiel(tmp_path):
    db = DB(tmp_path / "t.sqlite")
    oid, _ = importiere(db, MUSTER)
    e = {x["nr"]: x["id"] for x in db.einheiten(oid)}
    m1 = db.einfuegen("mieter", dict(einheit_id=e["01"], anrede="Frau", name="Anna Schmidt", einzug="2020-03-01",
                                    personen=2, vz_bk_monat=150, vz_hk_monat=90,
                                    vz_staffel=json.dumps([{"ab": "2025-07-01", "vz_bk": 170, "vz_hk": 90}])))
    m2 = db.einfuegen("mieter", dict(einheit_id=e["02"], anrede="Herr", name="Jens Becker", auszug="2025-06-30",
                                    personen=1, vz_bk_monat=110, vz_hk_monat=70))
    m3 = db.einfuegen("mieter", dict(einheit_id=e["03"], anrede="Firma", name="Bäckerei Korn GmbH", personen=0,
                                    vz_bk_monat=200, vz_hk_monat=120))
    a = db.einfuegen("abrechnungen", dict(objekt_id=oid, beginn="2025-01-01", ende="2025-12-31"))
    for k in [dict(kostenart="1", bezeichnung="Grundsteuer", betrag=1850.40, schluessel="flaeche"),
              dict(kostenart="2", bezeichnung="Wasserversorgung", betrag=2100, schluessel="personen",
                   einheiten={e["01"], e["02"], e["03"]}),
              dict(kostenart="9", bezeichnung="Treppenhausreinigung", betrag=1440, schluessel="einheiten",
                   einheiten={e["01"], e["02"], e["03"]}, haushaltsnah=1200),
              dict(kostenart="10", bezeichnung="Gartenpflege", betrag=600, schluessel="flaeche", haushaltsnah=480),
              dict(kostenart="17", bezeichnung="Wartung Rauchwarnmelder", betrag=120, schluessel="direkt",
                   werte={m1: 40, m2: 40, m3: 40})]:
        db.speichere_kosten({**k, "abrechnung_id": a})
    db.setze_abr_mieter(a, m1, heizkosten=1012.55)
    db.setze_abr_mieter(a, m2, heizkosten=388.10)
    db.setze_abr_mieter(a, m3, heizkosten=1500.00)
    return db, a, (m1, m2, m3)


def test_pdf_und_aufteilung(tmp_path):
    db, a, (m1, m2, m3) = beispiel(tmp_path)
    daten = service.lade_abrechnung(db, a)
    assert not daten["hinweise"], daten["hinweise"]
    # Sammel-PDF simulieren
    sammel = tmp_path / "ista.pdf"
    c = canvas.Canvas(str(sammel))
    for t in ["Liegenschaft 123456789 Übersicht Nutzer 001 002 003", "Nutzer-Nr. 001 Anna Schmidt", "Folgeseite",
              "Nutzer-Nr. 002 Jens Becker", "Nutzer-Nr. 003 Bäckerei Korn GmbH"]:
        c.drawString(50, 800, t); c.showPage()
    c.save()
    mieter = db.mieter_von_objekt(daten["objekt"]["id"])
    vor = heizpdf.vorschlag(heizpdf.seitentexte(sammel), mieter)
    assert vor == [None, m1, m1, m2, m3]
    dateien = heizpdf.aufteilen(sammel, vor, tmp_path / "hk", lambda mid: f"hk_{mid}.pdf")
    assert len(PdfReader(dateien[m1]).pages) == 2
    from bkabrechnung.einstellungen import STANDARD_VERWALTUNG
    brief = Brief(dict(STANDARD_VERWALTUNG, ansprechpartner="Alexander Stockhausen"))
    for erg in daten["ergebnisse"]:
        nr = db.dokumentnummer(a, erg.mv.id, 2025)
        ziel = brief.erzeuge(daten, erg, tmp_path / "out" / f"{erg.mv.id}.pdf", str(dateien.get(erg.mv.id)), nr)
        seiten = PdfReader(ziel).pages
        assert len(seiten) >= 3
        assert f"{nr}-01" in seiten[0].extract_text() and f"{nr}-{len(seiten):02d}" in seiten[-1].extract_text()
    assert db.dokumentnummer(a, m1, 2025) == "BK-2025-0001"
    assert db.dokumentnummer(a, m3, 2025) == "BK-2025-0003"
    import os
    if os.environ.get("BEISPIEL_PDF"):
        Path(os.environ["BEISPIEL_PDF"]).write_bytes((tmp_path / "out" / f"{m1}.pdf").read_bytes())


def test_nutzerwechsel_gleiche_nummer():
    mieter = [{"id": 1, "nutzer_nr": "002", "name": "Jens Becker"}, {"id": 2, "nutzer_nr": "002", "name": "Lea Wagner"},
              {"id": 3, "nutzer_nr": "001", "name": "Anna Schmidt"}]
    texte = ["Gesamtübersicht 001 002", "Nutzer 002 Jens Becker", "Nutzer 002 Lea Wagner", "Seite 2", "Nutzer 001 Schmidt Anna"]
    assert heizpdf.vorschlag(texte, mieter) == [None, 1, 2, 2, 3]


def test_heizkosten_im_programm(tmp_path):
    db, a, (m1, m2, m3) = beispiel(tmp_path)
    oid = db.eins("SELECT objekt_id FROM abrechnungen WHERE id=?", a)["objekt_id"]
    e = {x["nr"]: x["id"] for x in db.einheiten(oid)}
    db.aendern("abrechnungen", a, {"hk_modus": "programm"})
    abl = {str(eid): {"heiz_alt": 1000, "heiz_neu": 1000 + 2000 * (i + 1), "ww_alt": 10, "ww_neu": 30 + 5 * i}
           for i, eid in enumerate(e.values())}
    db.setze_hk_eingaben(a, {"energietraeger": "Heizöl", "anfang_menge": 2000, "anfang_betrag": 1800,
                             "posten": [{"datum": "2025-10-01", "menge": 3000, "betrag": 3150}], "ende_menge": 1500,
                             "nebenkosten": {"Betriebsstrom": 250, "Wartung und Einstellung": 320},
                             "verbrauchsanteil": 70, "messung": "wmz", "ww_aktiv": True, "ww_methode": "formel",
                             "ww_temp": 60, "ablesung": abl, "co2_kosten": 560, "steuern": 410})
    daten = service.lade_abrechnung(db, a)
    assert daten["hk"] is not None
    summe = sum(r.kosten for r in daten["hk"].ergebnisse)
    assert abs(summe - daten["hk"].werte["gesamt"]) < 0.05
    for erg in daten["ergebnisse"]:
        assert erg.summe_hk == daten["hk_mieter"][erg.mv.id].endbetrag
    from bkabrechnung.einstellungen import STANDARD_VERWALTUNG
    brief = Brief(dict(STANDARD_VERWALTUNG))
    erg = daten["ergebnisse"][0]
    ziel = brief.erzeuge(daten, erg, tmp_path / "hk.pdf", None, "BK-2025-0009")
    text = "".join(p.extract_text() for p in PdfReader(ziel).pages)
    assert "Heiz- und Warmwasserkostenabrechnung" in text and "6a" in text
    assert "Vorjahr" in text and "Kürzung" not in text
    g = brief.gesamtaufstellung(daten, tmp_path / "gesamt.pdf")
    assert "Summe Eigentümer" in "".join(p.extract_text() for p in PdfReader(g).pages)
    import os
    if os.environ.get("BEISPIEL_HK"):
        Path(os.environ["BEISPIEL_HK"]).write_bytes(ziel.read_bytes())
        Path(os.environ["BEISPIEL_HK"].replace(".pdf", "_Gesamt.pdf")).write_bytes(g.read_bytes())


def test_par35a_dokument_und_liegenschaftsnr(tmp_path):
    db, a, (m1, m2, m3) = beispiel(tmp_path)
    daten = service.lade_abrechnung(db, a)
    assert daten["objekt"]["objekt_nr"] == "1042" and daten["objekt"]["in_verwaltung"] == "ja"
    neu = db.einfuegen("objekte", {"bezeichnung": "Fremdobjekt", "strasse": "A", "plz": "1", "ort": "B"})
    neu2 = db.einfuegen("objekte", {"bezeichnung": "Fremdobjekt 2", "strasse": "A", "plz": "1", "ort": "B"})
    o1 = db.eins("SELECT * FROM objekte WHERE id=?", neu)
    from datetime import date
    j = date.today().year
    assert o1["objekt_nr"] == f"{j}-0001" and o1["in_verwaltung"] == "nein"
    assert db.eins("SELECT objekt_nr FROM objekte WHERE id=?", neu2)["objekt_nr"] == f"{j}-0002"
    assert not db.liegenschaftsnr_frei("1042")
    from bkabrechnung.einstellungen import STANDARD_VERWALTUNG
    brief = Brief(dict(STANDARD_VERWALTUNG))
    erg = daten["ergebnisse"][0]
    assert brief.hat_par35a(erg)
    ziel = brief.par35a_dokument(daten, erg, tmp_path / "35a.pdf", "BK-2025-0001")
    text = "".join(p.extract_text() for p in PdfReader(ziel).pages)
    assert "Abs. 2" in text and "BK-2025-0001-35a-01" in text and "1/1" in text
