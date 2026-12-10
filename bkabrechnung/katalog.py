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
}
STANDARD_SCHLUESSEL = "flaeche"  # § 556a Abs. 1 BGB
