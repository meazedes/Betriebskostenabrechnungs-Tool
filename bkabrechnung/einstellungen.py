"""Einstellungen der Hausverwaltung (Absender im Auftrag des Vermieters)."""

STANDARD_VERWALTUNG = {
    "firma": "Stockhausen Hausverwaltung",
    "strasse": "In der Brückenwiese 12 - Halle 3",
    "plz": "53639",
    "ort": "Königswinter",
    "telefon": "02223-7969200",
    "email": "hv@stockhausen.immo",
    "web": "www.stockhausen.immo",
    "ansprechpartner": "",
    "fusszeile": "www.stockhausen.immo",
    "logo_pfad": "",
    "zahlungsfrist": "30",
    "par35a": "ja",
    "adresse_online": "ja",
    "banner_an": "ja",
    "banner_pfad": "",
}
FELDER = list(STANDARD_VERWALTUNG) + ["text_einleitung", "text_nachzahlung", "text_guthaben",
                                      "text_schluss", "text_gruss"]


def lade(db) -> dict:
    return {k: db.einstellung(k, STANDARD_VERWALTUNG.get(k, "")) for k in FELDER}


def speichere(db, werte: dict):
    for k, v in werte.items():
        if k in FELDER:
            db.setze_einstellung(k, v or "")
