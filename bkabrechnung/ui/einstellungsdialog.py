"""Einstellungen der Hausverwaltung und Brieftexte."""
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QLineEdit, QPlainTextEdit,
                               QScrollArea, QSpinBox, QVBoxLayout, QWidget)

from .. import einstellungen
from ..pdf import STANDARD_TEXTE
from .hilfen import formular, knopf, label, zeile


class EinstellungsDialog(QDialog):
    def __init__(self, parent, db):
        super().__init__(parent)
        self.db = db
        self.setWindowTitle("Einstellungen")
        self.resize(760, 760)
        werte = einstellungen.lade(db)
        aussen = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        from PySide6.QtCore import Qt
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inhalt = QWidget()
        scroll.setWidget(inhalt)
        aussen.addWidget(scroll)
        lay = QVBoxLayout(inhalt)
        lay.addWidget(label("Hausverwaltung", "Abschnitt"))
        lay.addWidget(label("Diese Angaben erscheinen als Ansprechpartner neben dem Vermieter.", "Hinweis"))
        f = formular()
        self.felder = {}
        for k, t in [("firma", "Firma"), ("ansprechpartner", "Unterschrift / Ansprechpartner"),
                     ("strasse", "Straße + Nr."), ("plz", "PLZ"), ("ort", "Ort"), ("telefon", "Telefon"),
                     ("email", "E-Mail"), ("web", "Website")]:
            self.felder[k] = QLineEdit(werte.get(k, ""))
            f.addRow(t, self.felder[k])
        self.felder["logo_pfad"] = QLineEdit(werte.get("logo_pfad", ""))
        self.felder["logo_pfad"].setPlaceholderText("leer = Stockhausen-Logo")
        f.addRow("Logo", zeile(self.felder["logo_pfad"], knopf("Wählen …", None, self._logo), stretch=False))
        self.banner_an = QCheckBox("Banner unten rechts anzeigen (Standard: Mitglied bei Haus & Grund)")
        self.banner_an.setChecked(werte.get("banner_an", "ja") == "ja")
        f.addRow("Banner", self.banner_an)
        self.felder["banner_pfad"] = QLineEdit(werte.get("banner_pfad", ""))
        self.felder["banner_pfad"].setPlaceholderText("leer = Haus & Grund")
        f.addRow("", zeile(self.felder["banner_pfad"], knopf("Wählen …", None, self._banner), stretch=False))
        self.fuss = QPlainTextEdit(werte.get("fusszeile", ""))
        self.fuss.setMaximumHeight(70)
        self.fuss.setPlaceholderText("bis zu 2 Zeilen, z. B. Website, USt-IdNr.")
        f.addRow("Fußzeile Verwaltung", self.fuss)
        self.frist = QSpinBox()
        self.frist.setRange(1, 90)
        self.frist.setValue(int(werte.get("zahlungsfrist") or 30))
        self.frist.setSuffix(" Tage")
        f.addRow("Zahlungsfrist", self.frist)
        self.p35a = QCheckBox("Anteile nach § 35a EStG in der Abrechnung ausweisen")
        self.p35a.setChecked(werte.get("par35a", "ja") == "ja")
        f.addRow("", self.p35a)
        self.online = QCheckBox("Adresssuche online (sendet nur die Objektadresse)")
        self.online.setChecked(werte.get("adresse_online", "ja") == "ja")
        f.addRow("", self.online)
        lay.addLayout(f)
        lay.addWidget(label("Updates", "Abschnitt"))
        from .. import updater
        lay.addWidget(label(f"Installiert: Version {updater.version_text(updater.aktuelle_version())}. "
                            "Mit dem GitHub-Zugangsschlüssel prüft das Programm beim Start, ob es eine neue "
                            "Version gibt. Der Schlüssel wird nur auf diesem PC gespeichert und verschlüsselt.",
                            "Hinweis"))
        fu = formular()
        self.token = QLineEdit(updater.token_laden(db))
        self.token.setEchoMode(QLineEdit.Password)
        self.token.setPlaceholderText("github_pat_…")
        fu.addRow("Zugangsschlüssel", zeile(self.token, knopf("Jetzt prüfen", None, self._pruefen), stretch=False))
        lay.addLayout(fu)
        lay.addWidget(label("Brieftexte", "Abschnitt"))
        lay.addWidget(label("Platzhalter: {zeitraum} {einheit} {objekt} {betrag} {frist} {konto} {verwendung}",
                            "Hinweis"))
        f2 = formular()
        self.texte = {}
        for k, t in [("text_einleitung", "Einleitung"), ("text_nachzahlung", "Bei Nachzahlung"),
                     ("text_guthaben", "Bei Guthaben"), ("text_schluss", "Schluss"), ("text_gruss", "Grußformel")]:
            w = QPlainTextEdit(werte.get(k) or STANDARD_TEXTE[k])
            w.setMaximumHeight(40 if k == "text_gruss" else 90)
            self.texte[k] = w
            f2.addRow(t, w)
        lay.addLayout(f2)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Save).setText("Speichern")
        bb.button(QDialogButtonBox.Save).setObjectName("Primaer")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self._speichern)
        bb.rejected.connect(self.reject)
        aussen.addWidget(bb)

    def _pruefen(self):
        from .. import updater
        updater.token_speichern(self.db, self.token.text())
        self.parent().updates.pruefen(still=False)

    def _banner(self):
        pfad, _ = QFileDialog.getOpenFileName(self, "Banner wählen", "", "Bilder (*.png *.jpg *.jpeg)")
        if pfad:
            self.felder["banner_pfad"].setText(pfad)

    def _logo(self):
        pfad, _ = QFileDialog.getOpenFileName(self, "Logo wählen", "", "Bilder (*.png *.jpg *.jpeg)")
        if pfad:
            self.felder["logo_pfad"].setText(pfad)

    def _speichern(self):
        werte = {k: w.text().strip() for k, w in self.felder.items()}
        werte["fusszeile"] = self.fuss.toPlainText().strip()
        werte["banner_an"] = "ja" if self.banner_an.isChecked() else "nein"
        werte["zahlungsfrist"] = str(self.frist.value())
        werte["par35a"] = "ja" if self.p35a.isChecked() else "nein"
        werte["adresse_online"] = "ja" if self.online.isChecked() else "nein"
        from . import adresse
        adresse.ONLINE["an"] = self.online.isChecked()
        for k, w in self.texte.items():
            t = w.toPlainText().strip()
            werte[k] = "" if t == STANDARD_TEXTE[k] else t
        einstellungen.speichere(self.db, werte)
        from .. import updater
        updater.token_speichern(self.db, self.token.text())
        self.accept()
