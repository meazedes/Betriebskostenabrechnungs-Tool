"""Kostenarten nach § 2 BetrKV und Umlageschlüssel."""

KOSTENARTEN = [
    ("1", "Laufende öffentliche Lasten des Grundstücks (Grundsteuer)"),
    ("2", "Wasserversorgung"),
    ("3", "Entwässerung"),
    ("4", "Heizung (sofern nicht über Heizkostenabrechnung)"),
    ("5", "Warmwasserversorgung (sofern nicht über Heizkostenabrechnung)"),
    ("6", "Verbundene Heizungs- und Warmwasserversorgungsanlagen"),
    ("7", "Personen- oder Lastenaufzug"),
    ("8", "Straßenreinigung und Müllbeseitigung"),
    ("9", "Gebäudereinigung und Ungezieferbekämpfung"),
    ("10", "Gartenpflege"),
    ("11", "Beleuchtung (Allgemeinstrom)"),
    ("12", "Schornsteinreinigung"),
    ("13", "Sach- und Haftpflichtversicherung"),
    ("14", "Hauswart"),
    ("15", "Gemeinschafts-Antennenanlage / Breitbandnetz"),
    ("16", "Einrichtungen für die Wäschepflege"),
    ("17", "Sonstige Betriebskosten"),
]
KOSTENART_TEXT = dict(KOSTENARTEN)

# Schlüssel-ID -> (Bezeichnung, Einheit für Anzeige)
SCHLUESSEL = {
    "flaeche": ("Wohn-/Nutzfläche", "m²"),
    "mea": ("Miteigentumsanteile", "MEA"),
    "einheiten": ("Anzahl Einheiten", "Einh."),
    "personen": ("Personen", "Pers."),
    "verbrauch": ("Verbrauch lt. Zähler", ""),
    "direkt": ("Direktzuordnung", "€"),
    "weg": ("Laut Hausgeldabrechnung (WEG)", ""),
    "objekt": ("Betrag der Wohnung (z. B. Grundsteuer)", "€"),
}
NUR_SEV = {"weg", "objekt"}
WEG_EINHEITEN = ["MEA", "m²", "Einh.", "Pers.", "m³", "kWh"]
STANDARD_SCHLUESSEL = "flaeche"  # § 556a Abs. 1 BGB

OBJEKTARTEN = [("MFH", "Mehrfamilienhaus (MFH)"), ("EFH", "Einfamilienhaus (EFH)"),
               ("SEV", "Eigentumswohnung (Sondereigentumsverwaltung)")]
HEIZUNGSARTEN = ["Zentralheizung Gas", "Zentralheizung Öl", "Fernwärme", "Wärmepumpe", "Pellets/Holz",
                 "Etagenheizung", "Wärmecontracting", "Keine Zentralheizung"]
MESSDIENSTLEISTER = ["Kein Messdienstleister", "ista", "Techem", "Brunata-Metrona", "Minol", "Kalorimeta",
                     "KALO", "Sonstiger"]


def objektart_kurz(text: str) -> str:
    t = (text or "").strip().lower()
    if t in ("efh",) or "einfamilien" in t:
        return "EFH"
    if t in ("sev", "etw", "weg") or "sondereigentum" in t or "eigentumswohnung" in t:
        return "SEV"
    return "MFH"


def dienstleister_normal(text: str) -> str:
    t = (text or "").strip()
    if not t or t.lower() in ("kein", "keiner", "nein", "-", "eigenablesung", "kein messdienstleister"):
        return MESSDIENSTLEISTER[0]
    for m in MESSDIENSTLEISTER[1:]:
        if m.lower().split("-")[0] in t.lower():
            return m
    return "Sonstiger"

# Wie die Heizkosten in die Abrechnung kommen
HK_MODI = [
    ("extern", "Abrechnung des Messdienstleisters beifügen"),
    ("keine", "Keine Heizkostenabrechnung (z. B. Etagenheizung)"),
    ("programm", "Heizkostenabrechnung im Programm erstellen"),
]
