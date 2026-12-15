"""Dialog „Datensicherung und Export“."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog, QFileDialog, QLineEdit, QMessageBox, QVBoxLayout

from .. import sicherung
from .hilfen import fehler, frage, knopf, label, panel, zeile


class SicherungsDialog(QDialog):
    def __init__(self, app):
        super().__init__(app)
        self.app, self.db = app, app.db
        self.setWindowTitle("Datensicherung und Export")
        self.setMinimumWidth(720)
        lay = QVBoxLayout(self)
        lay.setSpacing(14)

        p, pl = panel()
        pl.addWidget(label("Gesamtes Programm", "Abschnitt"))
        pl.addWidget(label("Alle Objekte, Mieter, Abrechnungen, Einstellungen und Heizkosten-PDFs in einer ZIP-Datei. "
                           "Beim Beenden sichert das Programm automatisch, die letzten 10 Sicherungen bleiben erhalten.",
                           "Hinweis"))
        pl.addWidget(zeile(knopf("Jetzt sichern …", "Primaer", self._sichern),
                           knopf("Wiederherstellen …", None, self._wiederherstellen)))
        pl.addWidget(zeile(knopf("Ordner mit automatischen Sicherungen öffnen", "Leise", self._ordner_oeffnen)))
        self.extra = QLineEdit(self.db.einstellung("sicherung_ordner", ""))
        self.extra.setPlaceholderText("optional, z. B. OneDrive- oder NAS-Ordner")
        pl.addWidget(label("Automatische Sicherung zusätzlich kopieren nach", "Hinweis"))
        pl.addWidget(zeile(self.extra, knopf("Ordner wählen …", None, self._extra_waehlen), stretch=False))
        lay.addWidget(p)

        p, pl = panel()
        pl.addWidget(label("Einzelnes Objekt", "Abschnitt"))
        o = self.db.eins("SELECT * FROM objekte WHERE id=?", app.objekt_id) if app.objekt_id else None
        self.objekt = o
        pl.addWidget(label(f"Ausgewählt: {o['bezeichnung']} ({o.get('objekt_nr') or ''})" if o
                           else "Kein Objekt ausgewählt.", "Hinweis"))
        b = knopf("Objekt exportieren …", None, self._objekt_export)
        b.setEnabled(bool(o))
        pl.addWidget(zeile(b, knopf("Objekt importieren …", None, self._objekt_import)))
        lay.addWidget(p)
        lay.addWidget(zeile(knopf("Schließen", None, self._schliessen)))

    def _schliessen(self):
        self.db.setze_einstellung("sicherung_ordner", self.extra.text().strip())
        self.accept()

    def _extra_waehlen(self):
        p = QFileDialog.getExistingDirectory(self, "Ordner für zusätzliche Sicherungen")
        if p:
            self.extra.setText(p)

    def _ordner_oeffnen(self):
        o = self.db.pfad.parent / "Sicherungen"
        o.mkdir(exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(o)))

    def _sichern(self):
        name = f"Datensicherung_Betriebskosten_{datetime.now():%Y-%m-%d_%H%M}.zip"
        pfad, _ = QFileDialog.getSaveFileName(self, "Datensicherung speichern", str(Path.home() / name), "ZIP (*.zip)")
        if pfad:
            sicherung.sicherung_erstellen(self.db, Path(pfad))
            self.app.meldung("Datensicherung erstellt.")

    def _wiederherstellen(self):
        pfad, _ = QFileDialog.getOpenFileName(self, "Datensicherung wählen", "", "ZIP (*.zip)")
        if not pfad:
            return
        try:
            info = sicherung.sicherung_lesen(Path(pfad))
        except sicherung.SicherungsFehler as e:
            return fehler(self, str(e))
        if not frage(self, f"Alle aktuellen Daten durch die Sicherung vom {info.get('erstellt', '')[:16].replace('T', ' ')} "
                           "ersetzen? Der jetzige Stand wird vorher automatisch gesichert."):
            return
        try:
            sicherung.wiederherstellen(self.db, Path(pfad))
        except sicherung.SicherungsFehler as e:
            return fehler(self, str(e))
        QMessageBox.information(self, "Wiederhergestellt", "Die Daten wurden wiederhergestellt.")
        self.app.objekte_neu_laden(None)
        self.accept()

    def _objekt_export(self):
        from .abrechnungsseite import dateiname
        o = self.objekt
        name = dateiname(f"Objekt_{o.get('objekt_nr') or ''}_{o['bezeichnung']}") + ".zip"
        pfad, _ = QFileDialog.getSaveFileName(self, "Objekt exportieren", str(Path.home() / name), "ZIP (*.zip)")
        if pfad:
            sicherung.objekt_exportieren(self.db, o["id"], Path(pfad))
            self.app.meldung("Objekt exportiert.")

    def _objekt_import(self):
        pfad, _ = QFileDialog.getOpenFileName(self, "Objekt-Export wählen", "", "ZIP (*.zip)")
        if not pfad:
            return
        try:
            oid = sicherung.objekt_importieren(self.db, Path(pfad))
        except sicherung.SicherungsFehler as e:
            return fehler(self, str(e))
        self.app.objekte_neu_laden(oid)
        self.app.meldung("Objekt importiert.")
        self.accept()
