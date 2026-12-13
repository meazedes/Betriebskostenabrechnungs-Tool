from datetime import date
from decimal import Decimal as D

from bkabrechnung.hk_calc import bestandsrechnung, berechne_hk, vermieter_anteil_co2

B, E = date(2025, 1, 1), date(2025, 12, 31)
EH = [{"id": 1, "bezeichnung": "W1", "wohnflaeche": 60}, {"id": 2, "bezeichnung": "W2", "wohnflaeche": 40}]


def test_co2_stufen():
    assert vermieter_anteil_co2(D("11.9")) == 0
    assert vermieter_anteil_co2(D("12")) == 10
    assert vermieter_anteil_co2(D("33")) == 50
    assert vermieter_anteil_co2(D("60")) == 95


def test_bestand_fifo():
    menge, kosten, wert_ende = bestandsrechnung(1000, 900, [{"datum": "2025-10-01", "menge": 2000, "betrag": 2200}], 500)
    assert menge == D("2500") and wert_ende == D("550.00") and kosten == D("2550.00")


def test_verteilung_70_30_mit_warmwasser_und_co2():
    mieter = [{"id": 10, "einheit_id": 1, "name": "A", "einzug": None, "auszug": None},
              {"id": 20, "einheit_id": 2, "name": "B", "einzug": None, "auszug": None}]
    e = {"energietraeger": "Erdgas", "posten": [{"menge": 30000, "betrag": 3000}],
         "nebenkosten": {"Wartung und Einstellung": 300}, "verbrauchsanteil": 70, "messung": "wmz",
         "ww_aktiv": True, "ww_methode": "wmz", "ww_waerme_kwh": 4504.5,
         "ablesung": {1: {"heiz_alt": 0, "heiz_neu": 6000, "ww_alt": 10, "ww_neu": 40},
                      2: {"heiz_alt": 0, "heiz_neu": 4000, "ww_alt": 0, "ww_neu": 20}},
         "co2_kg": 5000, "co2_kosten": 275}
    g = berechne_hk(B, E, EH, mieter, e)
    w = g.werte
    # WW-Anteil: 4504,5 kWh × 1,11 / 30000 kWh = 16,67 %
    assert round(w["anteil_ww"], 4) == D("0.1667")
    assert w["k_ww"] == D("550.00") and w["k_hz"] == D("2750.00")
    a, b = g.ergebnisse
    assert a.kosten + b.kosten == D("3300.00")
    # Heizung A: 825*0,6 + 1925*0,6 = 1650 ; WW A: 165*0,6 + 385*30/50 = 330 -> 1980
    assert a.kosten == D("1980.00")
    # 5000 kg / 100 m² = 50 kg/m² -> Vermieter 80 %
    assert w["co2_vermieter_proz"] == 80
    assert a.co2_anteil == D("165.00") and a.co2_vermieter == D("132.00") and a.endbetrag == D("1848.00")


def test_nutzerwechsel_gradtage_und_leerstand():
    mieter = [{"id": 10, "einheit_id": 1, "name": "Alt", "einzug": None, "auszug": date(2025, 3, 31)},
              {"id": 11, "einheit_id": 1, "name": "Neu", "einzug": date(2025, 5, 1), "auszug": None}]
    e = {"energietraeger": "Heizöl", "posten": [{"datum": "2025-02-01", "menge": 1000, "betrag": 1000}],
         "anfang_menge": 0, "ende_menge": 0, "messung": "wmz", "verbrauchsanteil": 70,
         "ablesung": {1: {"heiz_alt": 0, "heiz_neu": 1000}}, "co2_kosten": 0}
    g = berechne_hk(B, E, EH[:1], mieter, e)
    alt, neu, leer = g.ergebnisse
    # Gradtage Jan-Mär = 450, April = 80, Mai-Dez = 470
    assert round(alt.verbrauch_heiz) == 450 and round(neu.verbrauch_heiz) == 470 and round(leer.verbrauch_heiz) == 80
    assert leer.mieter_id is None
    assert alt.kosten + neu.kosten + leer.kosten == D("1000.00")


def test_zwischenablesung_hat_vorrang_und_flaeche_ohne_zaehler():
    mieter = [{"id": 10, "einheit_id": 1, "name": "Alt", "einzug": None, "auszug": date(2025, 6, 30)},
              {"id": 11, "einheit_id": 1, "name": "Neu", "einzug": date(2025, 7, 1), "auszug": None}]
    e = {"energietraeger": "Erdgas", "posten": [{"menge": 10000, "betrag": 1000}], "messung": "wmz",
         "ablesung": {1: {"heiz_alt": 0, "heiz_neu": 1000}}, "zwischen": {10: {"heiz": 700}}, "co2_kosten": 0}
    g = berechne_hk(B, E, EH[:1], mieter, e)
    assert [round(r.verbrauch_heiz) for r in g.ergebnisse] == [700, 300]
    e2 = dict(e, messung="flaeche")
    g2 = berechne_hk(B, E, EH, [{"id": 1, "einheit_id": 1, "name": "A"}, {"id": 2, "einheit_id": 2, "name": "B"}], e2)
    assert [r.kosten for r in g2.ergebnisse] == [D("600.00"), D("400.00")]


def test_garage_unbeheizt():
    from datetime import date
    from bkabrechnung.hk_calc import berechne_hk
    einheiten = [{"id": 1, "bezeichnung": "W1", "wohnflaeche": 50, "art": "Wohnung"},
                 {"id": 2, "bezeichnung": "G1", "nutzflaeche": 18, "art": "Garage"}]
    g = berechne_hk(date(2025, 1, 1), date(2025, 12, 31), einheiten,
                    [{"id": 7, "einheit_id": 1, "name": "A"}],
                    {"energietraeger": "Erdgas", "posten": [{"menge": 10000, "betrag": 1000}], "messung": "flaeche",
                     "co2_kosten": 0})
    assert [r.einheit_id for r in g.ergebnisse] == [1]
