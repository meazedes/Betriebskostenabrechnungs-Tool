"""Seite „Objekt“: Stammdaten des Objekts und des Vermieters (Kunde) inkl. Bankverbindung."""
from __future__ import annotations

from PySide6.QtWidgets import (QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QLineEdit, QScrollArea,
                               QVBoxLayout, QWidget)

from .hilfen import fehler, formular, knopf, label, panel, zeile

OBJEKT = [("objekt_nr", "Objekt-Nr."), ("bezeichnung", "Bezeichnung"), ("strasse", "Straße"),
          ("hausnr", "Hausnummer"), ("plz", "PLZ"), ("ort", "Ort"), ("objektart", "Objektart"),
          ("baujahr", "Baujahr"), ("heizungsart", "Heizungsart"), ("ww_zentral", "Warmwasser zentral"),
          ("hk_dienstleister", "Heizkostendienstleister"), ("liegenschaft_nr", "Liegenschafts-Nr.")]
VERMIETER = [("name", "Name"), ("name2", "Namenszusatz"), ("strasse", "Straße + Nr."), ("plz", "PLZ"),
             ("ort", "Ort"), ("telefon", "Telefon"), ("email", "E-Mail")]
BANK = [("kontoinhaber", "Kontoinhaber"), ("iban", "IBAN"), ("bic", "BIC"), ("bank", "Bank")]


class ObjektSeite(QScrollArea):
    def __init__(self, app):
        super().__init__()
        self.app, self.db = app, app.db
        self.objekt_id = None
        self.setWidgetResizable(True)
        from PySide6.QtCore import Qt
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inhalt = QWidget()
        self.setWidget(inhalt)
        lay = QVBoxLayout(inhalt)
        lay.setContentsMargins(0, 8, 0, 8)
        lay.setSpacing(16)
        raster = QGridLayout()
        raster.setSpacing(16)
        lay.addLayout(raster)

        p1, l1 = panel()
        l1.addWidget(label("Objekt", "Abschnitt"))
        f1 = formular()
        self.of = {}
        for k, t in OBJEKT:
            self.of[k] = QLineEdit()
            f1.addRow(t, self.of[k])
        l1.addLayout(f1)
        l1.addStretch(1)
        raster.addWidget(p1, 0, 0, 2, 1)

        p2, l2 = panel()
        l2.addWidget(label("Vermieter (Kunde)", "Abschnitt"))
        l2.addWidget(label("Erscheint im Briefkopf jeder Abrechnung dieses Objekts. Ein Vermieter kann "
                           "mehrere Objekte haben.", "Hinweis"))
        self.vermieter_wahl = QComboBox()
        self.vermieter_wahl.activated.connect(self._vermieter_gewaehlt)
        l2.addWidget(zeile(self.vermieter_wahl, knopf("Neuer Vermieter", "Leise", self._neuer_vermieter)))
        f2 = formular()
        self.vf = {}
        for k, t in VERMIETER:
            self.vf[k] = QLineEdit()
            f2.addRow(t, self.vf[k])
        l2.addLayout(f2)
        l2.addWidget(label("Bankverbindung für Nachzahlungen", "Abschnitt"))
        f3 = formular()
        for k, t in BANK:
            self.vf[k] = QLineEdit()
            f3.addRow(t, self.vf[k])
        self.vf["logo_pfad"] = QLineEdit()
        self.vf["logo_pfad"].setPlaceholderText("leer = Logo der Hausverwaltung")
        f3.addRow("Eigenes Logo", zeile(self.vf["logo_pfad"], knopf("Wählen …", None, self._logo), stretch=False))
        l2.addLayout(f3)
        raster.addWidget(p2, 0, 1)
        raster.setColumnStretch(0, 1)
        raster.setColumnStretch(1, 1)

        unten = QHBoxLayout()
        unten.addStretch(1)
        unten.addWidget(knopf("Objekt löschen", None, self._loeschen))
        unten.addWidget(knopf("Speichern", "Primaer", self.speichern))
        lay.addLayout(unten)
        lay.addStretch(1)

    def lade(self, objekt_id):
        self.objekt_id = objekt_id
        o = self.db.eins("SELECT * FROM objekte WHERE id=?", objekt_id) or {}
        for k, w in self.of.items():
            w.setText(str(o.get(k) or ""))
        self._fuelle_vermieterliste(o.get("vermieter_id"))
        self._zeige_vermieter(o.get("vermieter_id"))

    def _fuelle_vermieterliste(self, aktiv):
        self.vermieter_wahl.clear()
        for v in self.db.vermieter():
            self.vermieter_wahl.addItem(v["name"] or "(ohne Namen)", v["id"])
        i = self.vermieter_wahl.findData(aktiv)
        self.vermieter_wahl.setCurrentIndex(i)

    def _zeige_vermieter(self, vid):
        v = self.db.eins("SELECT * FROM vermieter WHERE id=?", vid) if vid else {}
        self._vid = vid
        for k, w in self.vf.items():
            w.setText(str((v or {}).get(k) or ""))

    def _vermieter_gewaehlt(self):
        self._zeige_vermieter(self.vermieter_wahl.currentData())

    def _neuer_vermieter(self):
        self._vid = None
        self.vermieter_wahl.setCurrentIndex(-1)
        for w in self.vf.values():
            w.clear()
        self.vf["name"].setFocus()

    def _logo(self):
        pfad, _ = QFileDialog.getOpenFileName(self, "Logo wählen", "", "Bilder (*.png *.jpg *.jpeg)")
        if pfad:
            self.vf["logo_pfad"].setText(pfad)

    def speichern(self):
        if not self.objekt_id:
            return
        v = {k: w.text().strip() for k, w in self.vf.items()}
        if not v["name"]:
            return fehler(self, "Bitte den Namen des Vermieters eintragen.")
        if self._vid:
            self.db.aendern("vermieter", self._vid, v)
        else:
            self._vid = self.db.einfuegen("vermieter", v)
        o = {k: w.text().strip() for k, w in self.of.items()}
        o["vermieter_id"] = self._vid
        self.db.aendern("objekte", self.objekt_id, o)
        self.app.objekte_neu_laden(self.objekt_id)
        self.app.meldung("Gespeichert.")

    def _loeschen(self):
        from .hilfen import frage
        if self.objekt_id and frage(self, "Objekt mit allen Einheiten, Mietern und Abrechnungen löschen?"):
            self.db.loeschen("objekte", self.objekt_id)
            self.app.objekte_neu_laden(None)
