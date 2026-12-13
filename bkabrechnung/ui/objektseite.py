"""Seite „Objekt und Vermieter“: Stammdaten des Objekts und des Vermieters (Kunde) inkl. Bankverbindung."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QLineEdit, QScrollArea,
                               QVBoxLayout, QWidget)

from ..katalog import HEIZUNGSARTEN, MESSDIENSTLEISTER, OBJEKTARTEN
from . import adresse
from .hilfen import fehler, formular, frage, knopf, label, panel, zeile

VERMIETER = [("name", "Name"), ("name2", "Namenszusatz"), ("strasse", "Straße + Nr."), ("plz", "PLZ"),
             ("ort", "Ort"), ("telefon", "Telefon"), ("email", "E-Mail")]
BANK = [("kontoinhaber", "Kontoinhaber"), ("iban", "IBAN"), ("bic", "BIC"), ("bank", "Bank")]
KEIN_DIENSTLEISTER = MESSDIENSTLEISTER[0]


def kurzname(strasse, hausnr, ort) -> str:
    teil = " ".join(x for x in (strasse, hausnr) if x)
    return ", ".join(x for x in (teil, ort) if x)


class ObjektSeite(QScrollArea):
    def __init__(self, app):
        super().__init__()
        self.app, self.db = app, app.db
        self.objekt_id = None
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inhalt = QWidget()
        self.setWidget(inhalt)
        lay = QVBoxLayout(inhalt)
        lay.setContentsMargins(0, 8, 0, 8)
        lay.setSpacing(16)
        raster = QGridLayout()
        raster.setSpacing(16)
        lay.addLayout(raster)

        # Objekt
        p1, l1 = panel()
        l1.addWidget(label("Objekt", "Abschnitt"))
        f1 = formular()
        self.in_verwaltung = QCheckBox("Objekt ist bei uns in der Verwaltung (Nummer aus Scalara)")
        self.in_verwaltung.toggled.connect(self._verwaltung_geaendert)
        f1.addRow("", self.in_verwaltung)
        self.objekt_nr = QLineEdit()
        f1.addRow("Liegenschafts-Nr.", self.objekt_nr)

        self.strasse, self.hausnr = QLineEdit(), QLineEdit()
        self.strasse.setPlaceholderText("Straße")
        self.hausnr.setPlaceholderText("Nr.")
        self.hausnr.setMaximumWidth(80)
        f1.addRow("Adresse", zeile(self.strasse, self.hausnr, stretch=False))
        self.plz, self.ort = QLineEdit(), QLineEdit()
        self.plz.setPlaceholderText("PLZ")
        self.plz.setMaximumWidth(90)
        self.ort.setPlaceholderText("Ort")
        f1.addRow("", zeile(self.plz, self.ort, stretch=False))
        self.adress_hinweis = label("", "Hinweis")
        f1.addRow("", self.adress_hinweis)
        adresse.verbinde(self.strasse, self.hausnr, self.plz, self.ort, self.adress_hinweis)

        self.objektart = QComboBox()
        for kurz, lang in OBJEKTARTEN:
            self.objektart.addItem(lang, kurz)
        f1.addRow("Objektart", self.objektart)
        self.baujahr = QLineEdit()
        self.baujahr.setMaximumWidth(90)
        f1.addRow("Baujahr", self.baujahr)
        l1.addLayout(f1)

        l1.addWidget(label("Heizung und Warmwasser", "Abschnitt"))
        f2 = formular()
        self.heizungsart = QComboBox()
        self.heizungsart.addItems(HEIZUNGSARTEN)
        f2.addRow("Heizungsart", self.heizungsart)
        self.ww = QCheckBox("Warmwasser wird zentral erzeugt")
        f2.addRow("", self.ww)
        self.dienstleister = QComboBox()
        self.dienstleister.addItems(MESSDIENSTLEISTER)
        self.dienstleister.setEditable(False)
        f2.addRow("Messdienstleister", self.dienstleister)
        self.liegenschaft = QLineEdit()
        self.liegenschaft.setPlaceholderText("Liegenschaftsnummer beim Messdienstleister")
        f2.addRow("Nr. beim Messdienst", self.liegenschaft)
        self._f2 = f2
        self.dienstleister.currentTextChanged.connect(self._dienstleister_geaendert)
        l1.addLayout(f2)

        self.kurz = QLineEdit()
        self.kurz.setPlaceholderText("wird aus der Adresse gebildet")
        f3 = formular()
        f3.addRow("Anzeigename", self.kurz)
        l1.addLayout(f3)
        l1.addStretch(1)
        raster.addWidget(p1, 0, 0)

        # Vermieter
        p2, l2 = panel()
        l2.addWidget(label("Vermieter (Kunde)", "Abschnitt"))
        l2.addWidget(label("Erscheint im Briefkopf jeder Abrechnung dieses Objekts.", "Hinweis"))
        self.vermieter_wahl = QComboBox()
        self.vermieter_wahl.activated.connect(self._vermieter_gewaehlt)
        l2.addWidget(zeile(self.vermieter_wahl, knopf("Neuer Vermieter", "Leise", self._neuer_vermieter)))
        fv = formular()
        self.vf = {}
        for k, t in VERMIETER:
            self.vf[k] = QLineEdit()
            fv.addRow(t, self.vf[k])
        l2.addLayout(fv)
        l2.addWidget(label("Bankverbindung für Nachzahlungen", "Abschnitt"))
        fb = formular()
        for k, t in BANK:
            self.vf[k] = QLineEdit()
            fb.addRow(t, self.vf[k])
        self.vf["logo_pfad"] = QLineEdit()
        self.vf["logo_pfad"].setPlaceholderText("leer = Logo der Hausverwaltung")
        fb.addRow("Eigenes Logo", zeile(self.vf["logo_pfad"], knopf("Wählen …", None, self._logo), stretch=False))
        l2.addLayout(fb)
        l2.addStretch(1)
        raster.addWidget(p2, 0, 1)
        raster.setColumnStretch(0, 1)
        raster.setColumnStretch(1, 1)

        unten = QHBoxLayout()
        unten.addStretch(1)
        unten.addWidget(knopf("Objekt löschen", None, self._loeschen))
        unten.addWidget(knopf("Speichern", "Primaer", self.speichern))
        lay.addLayout(unten)
        lay.addStretch(1)

    def _dienstleister_geaendert(self, text):
        self._f2.setRowVisible(self.liegenschaft, text != KEIN_DIENSTLEISTER)

    @staticmethod
    def _combo_setzen(cb: QComboBox, wert: str, daten=False):
        i = cb.findData(wert) if daten else cb.findText(wert)
        if i < 0 and wert and not daten:
            cb.addItem(wert)
            i = cb.count() - 1
        cb.setCurrentIndex(max(0, i))

    def lade(self, objekt_id):
        self.objekt_id = objekt_id
        o = self.db.eins("SELECT * FROM objekte WHERE id=?", objekt_id) or {}
        self.objekt_nr.setText(o.get("objekt_nr") or "")
        self._auto_nr = o.get("objekt_nr") if o.get("in_verwaltung") != "ja" else None
        self.in_verwaltung.blockSignals(True)
        self.in_verwaltung.setChecked(o.get("in_verwaltung") == "ja")
        self.in_verwaltung.blockSignals(False)
        self._nr_feld_anpassen()
        for w, k in ((self.strasse, "strasse"), (self.hausnr, "hausnr"), (self.plz, "plz"), (self.ort, "ort"),
                     (self.baujahr, "baujahr"), (self.liegenschaft, "liegenschaft_nr")):
            w.setText(o.get(k) or "")
        self.adress_hinweis.setText("")
        self.adress_hinweis.setVisible(False)
        auto = kurzname(o.get("strasse"), o.get("hausnr"), o.get("ort"))
        self.kurz.setText("" if (o.get("bezeichnung") or "") == auto else (o.get("bezeichnung") or ""))
        self._combo_setzen(self.objektart, o.get("objektart") or "MFH", daten=True)
        self._combo_setzen(self.heizungsart, o.get("heizungsart") or HEIZUNGSARTEN[0])
        self.ww.setChecked((o.get("ww_zentral") or "ja") == "ja")
        self._combo_setzen(self.dienstleister, o.get("hk_dienstleister") or KEIN_DIENSTLEISTER)
        self._dienstleister_geaendert(self.dienstleister.currentText())
        self._fuelle_vermieterliste(o.get("vermieter_id"))
        self._zeige_vermieter(o.get("vermieter_id"))

    def _fuelle_vermieterliste(self, aktiv):
        self.vermieter_wahl.clear()
        for v in self.db.vermieter():
            self.vermieter_wahl.addItem(v["name"] or "(ohne Namen)", v["id"])
        self.vermieter_wahl.setCurrentIndex(self.vermieter_wahl.findData(aktiv))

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
        if not (self.strasse.text().strip() and self.plz.text().strip() and self.ort.text().strip()):
            return fehler(self, "Bitte Straße, PLZ und Ort des Objekts eintragen.")
        v = {k: w.text().strip() for k, w in self.vf.items()}
        if not v["name"]:
            return fehler(self, "Bitte den Namen des Vermieters eintragen.")
        if self._vid:
            self.db.aendern("vermieter", self._vid, v)
        else:
            self._vid = self.db.einfuegen("vermieter", v)
        strasse, hausnr, ort = self.strasse.text().strip(), self.hausnr.text().strip(), self.ort.text().strip()
        nr = self.objekt_nr.text().strip()
        if self.in_verwaltung.isChecked() and not nr:
            return fehler(self, "Bitte die Objektnummer aus Scalara eintragen.")
        if not self.in_verwaltung.isChecked() and not nr:
            nr = self._auto_nr = self.db.naechste_liegenschaftsnr()
        if not self.db.liegenschaftsnr_frei(nr, self.objekt_id):
            return fehler(self, f"Die Liegenschafts-Nr. {nr} ist schon an ein anderes Objekt vergeben.")
        o = dict(objekt_nr=nr, in_verwaltung="ja" if self.in_verwaltung.isChecked() else "nein",
                 strasse=strasse, hausnr=hausnr,
                 plz=self.plz.text().strip(), ort=ort, objektart=self.objektart.currentData(),
                 baujahr=self.baujahr.text().strip(), heizungsart=self.heizungsart.currentText(),
                 ww_zentral="ja" if self.ww.isChecked() else "nein",
                 hk_dienstleister=self.dienstleister.currentText(),
                 liegenschaft_nr=self.liegenschaft.text().strip()
                 if self.dienstleister.currentText() != KEIN_DIENSTLEISTER else "",
                 bezeichnung=self.kurz.text().strip() or kurzname(strasse, hausnr, ort),
                 vermieter_id=self._vid)
        self.db.aendern("objekte", self.objekt_id, o)
        self.app.objekte_neu_laden(self.objekt_id)
        self.app.meldung("Gespeichert.")

    def _nr_feld_anpassen(self):
        manuell = self.in_verwaltung.isChecked()
        self.objekt_nr.setReadOnly(not manuell)
        self.objekt_nr.setPlaceholderText("Objektnummer aus Scalara" if manuell else "wird automatisch vergeben")
        self.objekt_nr.setToolTip("" if manuell else "Fortlaufende Nummer für Objekte außerhalb der Verwaltung")

    def _verwaltung_geaendert(self, an):
        if an:
            self.objekt_nr.clear()
            self.objekt_nr.setFocus()
        else:
            self.objekt_nr.setText(self._auto_nr or "")
        self._nr_feld_anpassen()

    def _loeschen(self):
        if self.objekt_id and frage(self, "Objekt mit allen Einheiten, Mietern und Abrechnungen löschen?"):
            self.db.loeschen("objekte", self.objekt_id)
            self.app.objekte_neu_laden(None)
