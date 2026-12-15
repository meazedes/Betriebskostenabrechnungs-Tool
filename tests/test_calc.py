from datetime import date
from decimal import Decimal as D
from bkabrechnung.calc import (Einheit, Mietverhaeltnis, Kostenposition, berechne, vorauszahlungen)

B, E = date(2025, 1, 1), date(2025, 12, 31)
EH = [Einheit(1, "W1", 60), Einheit(2, "W2", 40)]


def test_flaeche_ganzjahr():
    mvs = [Mietverhaeltnis(1, 1, "A"), Mietverhaeltnis(2, 2, "B")]
    erg, leer, h = berechne(B, E, EH, mvs, [Kostenposition(1, "Grundsteuer", D("1000"))])
    assert [e.summe_bk for e in erg] == [D("600.00"), D("400.00")]
    assert leer == {1: 0, 2: 0} and not h


def test_mieterwechsel_monatsgenau_und_leerstand():
    mvs = [Mietverhaeltnis(1, 1, "Alt", auszug=date(2025, 3, 31)),
           Mietverhaeltnis(2, 1, "Neu", einzug=date(2025, 5, 1)),
           Mietverhaeltnis(3, 2, "B")]
    erg, leer, h = berechne(B, E, EH, mvs, [Kostenposition(1, "Versicherung", D("1200"))])
    by = {e.mv.name: e.summe_bk for e in erg}
    # W1 trägt 720 €: Alt 3 Monate, Neu 8 Monate, April Leerstand
    assert by["Alt"] == D("180.00") and by["Neu"] == D("480.00")
    assert leer[1] == D("60.00") and by["B"] == D("480.00") and not h


def test_ueberschneidung_wird_gemeldet():
    mvs = [Mietverhaeltnis(1, 1, "Alt", auszug=date(2025, 5, 31)),
           Mietverhaeltnis(2, 1, "Neu", einzug=date(2025, 5, 1))]
    _, _, h = berechne(B, E, EH, mvs, [])
    assert h and "überschneiden" in h[0]


def test_personen_verbrauch_direkt_und_filter():
    mvs = [Mietverhaeltnis(1, 1, "A", personen=3), Mietverhaeltnis(2, 2, "B", personen=1)]
    k = [Kostenposition(1, "Müll", D("400"), "personen"),
         Kostenposition(2, "Wasser", D("500"), "verbrauch", werte={1: D("80"), 2: D("20")}),
         Kostenposition(3, "Reparatur", D("50"), "direkt", werte={2: D("50")}),
         Kostenposition(4, "Aufzug", D("90"), "einheiten", einheiten={2}, haushaltsnah=D("45"))]
    erg, _, h = berechne(B, E, EH, mvs, k)
    a, b = erg
    assert a.summe_bk == D("700.00")
    assert b.summe_bk == D("340.00") and b.summe_haushaltsnah == D("45.00")
    assert not h


def test_saldo():
    m = Mietverhaeltnis(1, 1, "A", vz_bk=D("500"), vz_hk=D("600"), heizkosten=D("650.40"))
    erg, _, _ = berechne(B, E, [Einheit(1, "W1", 50)], [m], [Kostenposition(1, "X", D("400"))])
    assert erg[0].saldo == D("-49.60")


def test_vorauszahlungen_staffel_und_einzug():
    s = [(date(1900, 1, 1), D("100"))]
    assert vorauszahlungen(B, E, None, None, s) == D("1200.00")
    assert vorauszahlungen(B, E, None, None, s + [(date(2025, 7, 1), D("120"))]) == D("1320.00")
    assert vorauszahlungen(B, E, date(2025, 4, 1), None, s) == D("900.00")


def test_sondereigentum_weg_schluessel():
    from datetime import date
    from decimal import Decimal as D
    from bkabrechnung.calc import Einheit, Kostenposition, Mietverhaeltnis, berechne
    e = [Einheit(1, "Whg. 12", 70, None, 85.3), Einheit(2, "Stellplatz 1", None, None, 2)]
    mv = [Mietverhaeltnis(5, 1, "A", None, date(2025, 9, 30))]
    k = [Kostenposition(1, "Müll", D("4000"), "weg", weg_einheit="MEA", weg_gesamt=D("1000"), weg_anteil=D("87.3")),
         Kostenposition(2, "Wasser", D("9999"), "weg", weg_einheit="m³", weg_betrag=D("312.40")),
         Kostenposition(3, "Grundsteuer", D("240"), "objekt")]
    erg, leer, h = berechne(date(2025, 1, 1), date(2025, 12, 31), e, mv, k)
    z = {x.bezeichnung: x for x in erg[0].zeilen}
    assert z["Müll"].betrag == D("261.90")          # 4000 × 87,3/1000 × 9/12
    assert z["Wasser"].betrag == D("234.30")        # 312,40 × 9/12
    assert z["Grundsteuer"].betrag == D("180.00")
    assert leer[1] == D("87.30") + D("78.10") + D("60.00")
