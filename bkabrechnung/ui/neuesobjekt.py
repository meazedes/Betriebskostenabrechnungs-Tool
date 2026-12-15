"""Dialog: Objekt ohne Excel manuell anlegen."""
from PySide6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QLineEdit, QSpinBox, QVBoxLayout

from ..katalog import OBJEKTARTEN
from . import adresse
from .hilfen import fehler, formular, label, zeile
from .objektseite import kurzname


class NeuesObjektDialog(QDialog):
    def __init__(self, parent, db):
        super().__init__(parent)
        self.db = db
        self.objekt_id = None
        self.setWindowTitle("Objekt anlegen")
        self.setMinimumWidth(560)
        lay = QVBoxLayout(self)
        lay.addWidget(label("Neues Objekt", "Abschnitt"))
        f = formular()
        self.strasse, self.hausnr, self.plz, self.ort = QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit()
        self.strasse.setPlaceholderText("Straße")
        self.hausnr.setPlaceholderText("Nr.")
        self.hausnr.setMaximumWidth(80)
        self.plz.setPlaceholderText("PLZ")
        self.plz.setMaximumWidth(90)
        self.ort.setPlaceholderText("Ort")
        f.addRow("Adresse", zeile(self.strasse, self.hausnr, stretch=False))
        f.addRow("", zeile(self.plz, self.ort, stretch=False))
        self.hinweis = label("", "Hinweis")
        f.addRow("", self.hinweis)
        adresse.verbinde(self.strasse, self.hausnr, self.plz, self.ort, self.hinweis)
        self.art = QComboBox()
        for k, t in OBJEKTARTEN:
            self.art.addItem(t, k)
        f.addRow("Objektart", self.art)
        self.anzahl = QSpinBox()
        self.anzahl.setRange(1, 300)
        self.anzahl.setValue(1)
        f.addRow("Anzahl Wohnungen", self.anzahl)
        self.stellplaetze = QSpinBox()
        self.stellplaetze.setRange(0, 10)
        f.addRow("Stellplätze / TG-Plätze", self.stellplaetze)
        self.wohnung_nr = QLineEdit()
        self.wohnung_nr.setPlaceholderText("z. B. 12 laut Teilungserklärung")
        f.addRow("Wohnungsnummer", self.wohnung_nr)
        self._f = f
        self.scalara = QLineEdit()
        self.scalara.setPlaceholderText("nur bei Objekten in unserer Verwaltung, sonst automatisch")
        f.addRow("Eigene Objektnummer", self.scalara)
        self.art.currentIndexChanged.connect(self._art_geaendert)
        self._art_geaendert()
        self.vermieter = QComboBox()
        self.vermieter.setEditable(True)
        self.vermieter.lineEdit().setPlaceholderText("Name des Vermieters wählen oder neu eintippen")
        for v in db.vermieter():
            self.vermieter.addItem(v["name"], v["id"])
        self.vermieter.setCurrentIndex(-1)
        f.addRow("Vermieter", self.vermieter)
        lay.addLayout(f)
        self.info = label("", "Hinweis")
        lay.addWidget(self.info)
        self._art_geaendert()
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Anlegen")
        bb.button(QDialogButtonBox.Ok).setObjectName("Primaer")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self._anlegen)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.strasse.setFocus()

    def _art_geaendert(self):
        art = self.art.currentData()
        if art in ("EFH", "SEV"):
            self.anzahl.setValue(1)
        sev = art == "SEV"
        self._f.setRowVisible(self.anzahl, not sev)
        self._f.setRowVisible(self.stellplaetze, sev)
        self._f.setRowVisible(self.wohnung_nr, sev)
        if hasattr(self, "info"):
            self.info.setText("Angelegt werden die Wohnung und die Stellplätze. MEA, Fläche und Mieter trägst du danach "
                              "unter „Einheiten und Mieter“ ein. Die Kosten übernimmst du aus der Hausgeldabrechnung."
                              if sev else "Die Wohnungen werden als „Whg. 01“, „Whg. 02“ … angelegt. Flächen und "
                              "Details trägst du danach unter „Einheiten und Mieter“ ein.")

    def _anlegen(self):
        s, n, p, o = (w.text().strip() for w in (self.strasse, self.hausnr, self.plz, self.ort))
        name = self.vermieter.currentText().strip()
        if not (s and p and o):
            return fehler(self, "Bitte Straße, PLZ und Ort eintragen.")
        if not name:
            return fehler(self, "Bitte den Vermieter angeben.")
        vid = self.vermieter.currentData() if self.vermieter.currentText() == self.vermieter.itemText(
            self.vermieter.currentIndex()) else None
        if not vid:
            vid = self.db.einfuegen("vermieter", {"name": name, "kontoinhaber": name})
        nr = self.scalara.text().strip()
        if nr and not self.db.liegenschaftsnr_frei(nr):
            return fehler(self, f"Die Liegenschafts-Nr. {nr} ist schon vergeben.")
        self.objekt_id = self.db.einfuegen("objekte", dict(
            objekt_nr=nr, bezeichnung=kurzname(s, n, o), strasse=s, hausnr=n, plz=p, ort=o, objektart=self.art.currentData(),
            vermieter_id=vid, heizungsart="Zentralheizung Gas", ww_zentral="ja",
            hk_dienstleister="Kein Messdienstleister"))
        if self.art.currentData() == "SEV":
            wnr = self.wohnung_nr.text().strip() or "01"
            self.db.einfuegen("einheiten", dict(objekt_id=self.objekt_id, nr=wnr, bezeichnung=f"Whg. {wnr}",
                                                art="Wohnung"))
            for i in range(1, self.stellplaetze.value() + 1):
                self.db.einfuegen("einheiten", dict(objekt_id=self.objekt_id, nr=f"S{i:02d}",
                                                    bezeichnung=f"Stellplatz {i}", art="Stellplatz"))
        else:
            for i in range(1, self.anzahl.value() + 1):
                self.db.einfuegen("einheiten", dict(objekt_id=self.objekt_id, nr=f"{i:02d}",
                                                    bezeichnung=f"Whg. {i:02d}", art="Wohnung"))
        self.accept()
