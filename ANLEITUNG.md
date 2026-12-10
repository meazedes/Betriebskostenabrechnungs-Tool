# Betriebskostenabrechnung

Offline-Programm für Windows 10/11. Keine Cloud, keine Internetverbindung, keine externe KI.
Alle Daten liegen in `%APPDATA%\Betriebskostenabrechnung\daten.sqlite` auf Ihrem Rechner.
Für eine Datensicherung genügt es, diesen Ordner zu kopieren.

## Start
`Betriebskostenabrechnung.exe` doppelklicken. Beim ersten Start kann Windows SmartScreen warnen,
weil das Programm nicht signiert ist: „Weitere Informationen“ und dann „Trotzdem ausführen“.

## Ablauf
1. **Excel-Stammdaten importieren** (links unten). Grundlage ist `Muster_Stammdaten_Import.xlsx`.
   Ein erneuter Import derselben Objekt-Nr. aktualisiert Objekt, Einheiten und Vermieter. Mieter bleiben erhalten.
2. **Einheiten und Mieter**: Einheit anklicken, Mietverhältnis anlegen. Einzug und Auszug werden als Monat erfasst.
   Hat sich die Vorauszahlung im Jahr geändert, Haken setzen und „ab Monat“ mit neuem Betrag eintragen.
3. **Objekt und Vermieter**: Briefkopf und Bankverbindung des Vermieters prüfen.
4. **Abrechnung**: „Neue Abrechnung“ anlegen (Kostenpositionen können aus dem Vorjahr übernommen werden).
   - *Kosten*: je Position Kostenart nach § 2 BetrKV, Betrag, Umlageschlüssel, beteiligte Einheiten und
     optional den Anteil nach § 35a EStG.
   - *Heizkosten*: Sammel-PDF des Messdienstleisters laden. Die Seiten werden über Nutzernummer und Namen
     zugeordnet. Bitte prüfen, fehlende Seiten von Hand wählen. Endbetrag je Mieter eintragen.
   - *Vorauszahlungen*: werden berechnet; abweichende tatsächliche Zahlungen können eingetragen werden.
   - *Ergebnis und Versand*: Hinweise prüfen, Vorschau ansehen, „Alle PDFs erstellen“.

## Umlageschlüssel
Wohn-/Nutzfläche (Standard nach § 556a BGB), Miteigentumsanteile, Anzahl Einheiten, Personen,
Verbrauch laut Zähler, Direktzuordnung. Zeitanteile werden monatsweise berechnet. Leerstand trägt der Vermieter.
