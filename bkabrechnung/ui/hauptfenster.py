"""Hauptfenster: links die Objekte, rechts die Arbeitsbereiche."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QButtonGroup, QFileDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QMainWindow, QMessageBox, QStackedWidget, QVBoxLayout, QWidget)

from .. import APP_NAME, __version__, ressource
from ..importer import ImportFehler, importiere
from .abrechnungsseite import AbrechnungSeite
from .einheitenseite import EinheitenSeite
from .einstellungsdialog import EinstellungsDialog
from .hilfen import knopf, label
from .objektseite import ObjektSeite


class Hauptfenster(QMainWindow):
    def __init__(self, db):
        super().__init__()
        self.db = db
        self.objekt_id = None
        from . import adresse
        adresse.ONLINE["an"] = db.einstellung("adresse_online", "ja") == "ja"
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.resize(1440, 900)
        zentral = QWidget()
        self.setCentralWidget(zentral)
        h = QHBoxLayout(zentral)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)

        # Seitenleiste
        leiste = QWidget()
        leiste.setObjectName("Seitenleiste")
        leiste.setMinimumWidth(290)
        leiste.setMaximumWidth(340)
        sl = QVBoxLayout(leiste)
        sl.setContentsMargins(18, 20, 18, 18)
        sl.setSpacing(10)
        logo = QLabel()
        pm = QPixmap(str(ressource.pfad("logo_verwaltung.png")))
        logo.setPixmap(pm.scaledToWidth(170, Qt.SmoothTransformation))
        sl.addWidget(logo)
        sl.addSpacing(4)
        sl.addWidget(label("Betriebskostenabrechnung", "Untertitel"))
        sl.addSpacing(14)
        sl.addWidget(label("Objekte", "Abschnitt"))
        self.objekte = QListWidget()
        self.objekte.currentItemChanged.connect(self._objekt_gewaehlt)
        sl.addWidget(self.objekte, 1)
        sl.addWidget(knopf("Excel importieren", "Primaer", self._import))
        sl.addWidget(knopf("Objekt manuell anlegen", None, self._neu))
        sl.addWidget(knopf("Datensicherung und Export", None, self._sicherung))
        sl.addWidget(knopf("Einstellungen", None, self._einstellungen))
        self.status = label("", "Hinweis")
        sl.addWidget(self.status)
        from .. import updater
        sl.addWidget(label(f"Version {updater.version_text(updater.aktuelle_version())}", "Hinweis"))
        h.addWidget(leiste)

        # Inhalt
        inhalt = QWidget()
        inhalt.setObjectName("Inhalt")
        il = QVBoxLayout(inhalt)
        il.setContentsMargins(28, 22, 28, 16)
        il.setSpacing(6)
        self.titel = label("", "Titel")
        self.untertitel = label("", "Untertitel")
        il.addWidget(self.titel)
        il.addWidget(self.untertitel)
        nav = QHBoxLayout()
        nav.setSpacing(0)
        self.nav = QButtonGroup(self)
        self.stapel = QStackedWidget()
        self.seiten = [EinheitenSeite(self), AbrechnungSeite(self), ObjektSeite(self)]
        for i, t in enumerate(["Einheiten und Mieter", "Abrechnung", "Objekt und Vermieter"]):
            b = knopf(t, "Reiter")
            b.setCheckable(True)
            self.nav.addButton(b, i)
            nav.addWidget(b)
            self.stapel.addWidget(self.seiten[i])
        nav.addStretch(1)
        self.nav.button(0).setChecked(True)
        self.nav.idClicked.connect(self._seite)
        il.addLayout(nav)
        self.leer = label("Noch kein Objekt vorhanden. Importieren Sie die Stammdaten über die Muster-Excel "
                          "oder legen Sie ein Objekt manuell an (Buttons links unten).", "Hinweis")
        il.addWidget(self.leer)
        il.addWidget(self.stapel, 1)
        h.addWidget(inhalt, 1)
        self.objekte_neu_laden(None)
        from .update_ui import UpdatePruefer
        self.updates = UpdatePruefer(self, db)
        QTimer.singleShot(2500, lambda: self.updates.pruefen(still=True))

    def _sicherung(self):
        from .sicherung_ui import SicherungsDialog
        SicherungsDialog(self).exec()

    def closeEvent(self, ev):
        from .. import sicherung
        sicherung.auto_sicherung(self.db)
        super().closeEvent(ev)

    def meldung(self, text):
        self.status.setText(text)
        QTimer.singleShot(6000, lambda: self.status.setText(""))

    def objekte_neu_laden(self, waehle):
        self.objekte.blockSignals(True)
        self.objekte.clear()
        for o in self.db.objekte():
            n = self.db.eins("SELECT COUNT(*) AS n FROM einheiten WHERE objekt_id=?", o["id"])["n"]
            it = QListWidgetItem(f"{o['bezeichnung']}\n{o['plz']} {o['ort']} · {n} Einheiten")
            it.setData(Qt.UserRole, o["id"])
            self.objekte.addItem(it)
        self.objekte.blockSignals(False)
        ziel = None
        for i in range(self.objekte.count()):
            if self.objekte.item(i).data(Qt.UserRole) == waehle:
                ziel = i
        if ziel is None and self.objekte.count():
            ziel = 0
        if ziel is not None:
            self.objekte.setCurrentRow(ziel)
        else:
            self.objekt_id = None
            self._anzeigen()

    def _objekt_gewaehlt(self, it, _alt=None):
        self.objekt_id = it.data(Qt.UserRole) if it else None
        self._anzeigen()

    def _anzeigen(self):
        hat = self.objekt_id is not None
        self.stapel.setVisible(hat)
        self.leer.setVisible(not hat)
        for b in self.nav.buttons():
            b.setVisible(hat)
        if not hat:
            self.titel.setText("Willkommen")
            self.untertitel.setText("")
            return
        o = self.db.eins("SELECT * FROM objekte WHERE id=?", self.objekt_id)
        v = self.db.vermieter_von_objekt(self.objekt_id)
        self.titel.setText(o["bezeichnung"] or "")
        self.untertitel.setText(" · ".join(x for x in (f"{o['strasse']} {o['hausnr']}, {o['plz']} {o['ort']}",
                                                      f"Vermieter: {v.get('name')}" if v else "",
                                                      f"Liegenschafts-Nr. {o['objekt_nr']}" if o["objekt_nr"] else "") if x))
        self._seite(self.nav.checkedId())

    def _seite(self, i):
        self.stapel.setCurrentIndex(i)
        if self.objekt_id:
            self.seiten[i].lade(self.objekt_id)

    def _import(self):
        pfad, _ = QFileDialog.getOpenFileName(self, "Stammdaten-Excel wählen", "", "Excel (*.xlsx)")
        if not pfad:
            return
        try:
            oid, warnungen = importiere(self.db, pfad)
        except ImportFehler as e:
            return QMessageBox.warning(self, "Import nicht möglich", str(e))
        except Exception as e:
            return QMessageBox.warning(self, "Import nicht möglich", f"Die Datei konnte nicht gelesen werden.\n{e}")
        self.objekte_neu_laden(oid)
        text = "Stammdaten importiert."
        if warnungen:
            text += "\n\n" + "\n".join(f"• {w}" for w in warnungen)
        QMessageBox.information(self, "Import", text)

    def _einstellungen(self):
        EinstellungsDialog(self, self.db).exec()

    def _neu(self):
        from .neuesobjekt import NeuesObjektDialog
        dlg = NeuesObjektDialog(self, self.db)
        if dlg.exec() and dlg.objekt_id:
            self.nav.button(0).setChecked(True)
            self.objekte_neu_laden(dlg.objekt_id)
            self.meldung("Objekt angelegt. Bitte Flächen der Einheiten ergänzen.")
