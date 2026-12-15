"""Seite „Einheiten & Mieter“: Karten je Einheit, rechts das Formular für die Mietverhältnisse."""
from __future__ import annotations

import json

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QScrollArea, QVBoxLayout, QWidget)

from ..service import parse_datum
from .hilfen import (BetragFeld, MonatFeld, betrag_text, fehler, formular, frage, knopf, label, panel, zeile,
                     zahl_text)


class Karte(QFrame):
    geklickt = Signal(int)

    def __init__(self, einheit: dict, mieter: list[dict], gehoert_zu: str | None = None):
        super().__init__()
        self.setObjectName("Karte")
        self.eid = einheit["id"]
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumWidth(200)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(2)
        kopf = QLabel(f"<b>{einheit['bezeichnung'] or einheit['nr']}</b>")
        kopf.setStyleSheet("font-size: 11pt; color: #1A2A80;")
        lay.addWidget(kopf)
        flaeche = einheit["wohnflaeche"] or einheit["nutzflaeche"]
        info1 = " · ".join(x for x in (einheit["art"], f"{zahl_text(flaeche)} m²" if flaeche else "") if x)
        info2 = " ".join(x for x in (einheit["geschoss"], einheit["lage"]) if x)
        for info in (info1, info2):
            if info:
                l = QLabel(info)
                l.setObjectName("Hinweis")
                lay.addWidget(l)
        lay.addSpacing(6)
        aktuell = [m for m in mieter if not m["auszug"]]
        if gehoert_zu:
            text = f"Wird mit {gehoert_zu} abgerechnet" + (f" · MEA {zahl_text(einheit['mea'])}" if einheit["mea"] else "")
            if mieter:
                text += "\nMieter hier bitte löschen"
            l = QLabel(text)
            lay.addWidget(l)
            return
        if aktuell:
            text = aktuell[-1]["name"]
        elif mieter:
            text = "Kein laufendes Mietverhältnis"
        else:
            text = "Noch kein Mieter erfasst"
        l = QLabel(text)
        if not aktuell:
            l.setStyleSheet("color: #3A4152;")
        lay.addWidget(l)
        if len(mieter) > 1:
            lay.addWidget(label(f"{len(mieter)} Mietverhältnisse erfasst", "Hinweis"))

    def mousePressEvent(self, e):
        self.geklickt.emit(self.eid)

    def setze_aktiv(self, aktiv: bool):
        self.setProperty("aktiv", "true" if aktiv else "false")
        self.style().unpolish(self)
        self.style().polish(self)


class StaffelZeile(QWidget):
    def __init__(self, eintrag: dict, entfernen):
        super().__init__()
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        self.ab = MonatFeld()
        self.ab.setze(eintrag.get("ab"))
        self.bk, self.hk = BetragFeld(), BetragFeld()
        self.bk.setze(eintrag.get("vz_bk"))
        self.hk.setze(eintrag.get("vz_hk"))
        h.addWidget(QLabel("ab"))
        h.addWidget(self.ab)
        h.addWidget(QLabel("BK"))
        h.addWidget(self.bk)
        h.addWidget(QLabel("HK"))
        h.addWidget(self.hk)
        h.addWidget(knopf("Entfernen", "Leise", lambda: entfernen(self)))

    def wert(self):
        bk, hk = self.bk.wert(), self.hk.wert()
        return {"ab": self.ab.wert(), "vz_bk": float(bk) if bk is not None else None,
                "vz_hk": float(hk) if hk is not None else None}


class MieterFormular(QWidget):
    gespeichert = Signal()

    def __init__(self, db):
        super().__init__()
        self.db = db
        self.mid = None
        self.eid = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        f = formular()
        self.anrede = QComboBox()
        self.anrede.addItems(["Frau", "Herr", "Familie", "Eheleute", "Firma", "Damen und Herren"])
        self.name, self.name2 = QLineEdit(), QLineEdit()
        self.name.setPlaceholderText("z. B. Anna Schmidt")
        self.name2.setPlaceholderText("optional, z. B. zweiter Mieter")
        self.email = QLineEdit()
        f.addRow("Anrede", self.anrede)
        f.addRow("Name", self.name)
        f.addRow("Namenszusatz", self.name2)
        f.addRow("E-Mail", self.email)
        lay.addLayout(f)

        self.abweichend = QCheckBox("Abweichende Postanschrift (z. B. nach Auszug)")
        lay.addWidget(self.abweichend)
        self.adresse = QWidget()
        fa = formular()
        self.strasse, self.plz, self.ort = QLineEdit(), QLineEdit(), QLineEdit()
        fa.addRow("Straße + Nr.", self.strasse)
        fa.addRow("PLZ / Ort", zeile(self.plz, self.ort, stretch=False))
        self.plz.setMaximumWidth(90)
        self.adresse.setLayout(fa)
        lay.addWidget(self.adresse)
        self.abweichend.toggled.connect(self.adresse.setVisible)

        lay.addWidget(label("Mietzeit und Personen", "Abschnitt"))
        f2 = formular()
        self.einzug = MonatFeld()
        self.bis_offen = QCheckBox("Mietverhältnis beendet")
        self.auszug = MonatFeld(ende=True)
        self.bis_offen.toggled.connect(self.auszug.setEnabled)
        self.personen = QDoubleSpinBox()
        self.personen.setDecimals(1)
        self.personen.setRange(0, 30)
        self.personen.setSingleStep(1)
        f2.addRow("Einzug (Monat)", self.einzug)
        f2.addRow("", self.bis_offen)
        f2.addRow("Auszug (Monat)", self.auszug)
        self._f2 = f2
        self.bis_offen.toggled.connect(lambda an: f2.setRowVisible(self.auszug, an))
        f2.addRow("Personen", self.personen)
        lay.addLayout(f2)

        lay.addWidget(label("Monatliche Vorauszahlung", "Abschnitt"))
        f3 = formular()
        self.vz_bk, self.vz_hk = BetragFeld(), BetragFeld()
        f3.addRow("Betriebskosten €", self.vz_bk)
        f3.addRow("Heizkosten €", self.vz_hk)
        lay.addLayout(f3)
        self.geaendert = QCheckBox("Die Vorauszahlung hat sich geändert")
        lay.addWidget(self.geaendert)
        self.staffel_box = QWidget()
        self.staffel_lay = QVBoxLayout(self.staffel_box)
        self.staffel_lay.setContentsMargins(0, 0, 0, 0)
        self.staffel_lay.addWidget(knopf("Weitere Änderung hinzufügen", "Leise", lambda: self._staffel_zeile({})))
        lay.addWidget(self.staffel_box)
        self.geaendert.toggled.connect(self._staffel_umschalten)

        lay.addSpacing(8)
        self.loeschen_knopf = knopf("Mietverhältnis löschen", None, self._loeschen)
        lay.addWidget(zeile(self.loeschen_knopf, knopf("Speichern", "Primaer", self.speichern)))
        self._staffel: list[StaffelZeile] = []

    def _staffel_umschalten(self, an):
        self.staffel_box.setVisible(an)
        if an and not self._staffel:
            self._staffel_zeile({})

    def _staffel_zeile(self, eintrag):
        z = StaffelZeile(eintrag, self._staffel_entfernen)
        self.staffel_lay.insertWidget(len(self._staffel), z)
        self._staffel.append(z)

    def _staffel_entfernen(self, z):
        self._staffel.remove(z)
        z.deleteLater()

    def lade(self, eid, m: dict | None):
        self.eid, self.mid = eid, (m or {}).get("id")
        m = m or {}
        self.anrede.setCurrentText(m.get("anrede") or "Frau")
        for w, k in ((self.name, "name"), (self.name2, "name2"), (self.email, "email"),
                     (self.strasse, "strasse"), (self.plz, "plz"), (self.ort, "ort")):
            w.setText(m.get(k) or "")
        self.abweichend.setChecked(bool(m.get("strasse")))
        self.adresse.setVisible(bool(m.get("strasse")))
        self.einzug.setze(m.get("einzug") or "2000-01-01")
        self.bis_offen.setChecked(bool(m.get("auszug")))
        self.auszug.setEnabled(bool(m.get("auszug")))
        self._f2.setRowVisible(self.auszug, bool(m.get("auszug")))
        self.auszug.setze(m.get("auszug"))
        self.personen.setValue(float(m.get("personen") if m.get("personen") is not None else 1))
        self.vz_bk.setze(m.get("vz_bk_monat"))
        self.vz_hk.setze(m.get("vz_hk_monat"))
        for z in self._staffel:
            z.deleteLater()
        self._staffel = []
        staffel = json.loads(m.get("vz_staffel") or "[]")
        for e in staffel:
            self._staffel_zeile(e)
        self.geaendert.setChecked(bool(staffel))
        self.staffel_box.setVisible(bool(staffel))
        self.loeschen_knopf.setVisible(bool(self.mid))
        self.name.setFocus()

    def speichern(self):
        if not self.name.text().strip():
            return fehler(self, "Bitte den Namen des Mieters eintragen.")
        try:
            bk, hk = self.vz_bk.wert(), self.vz_hk.wert()
            staffel = [z.wert() for z in self._staffel] if self.geaendert.isChecked() else []
        except ValueError as e:
            return fehler(self, str(e))
        auszug = self.auszug.wert() if self.bis_offen.isChecked() else None
        if auszug and auszug < self.einzug.wert():
            return fehler(self, "Der Auszug liegt vor dem Einzug.")
        daten = dict(einheit_id=self.eid, anrede=self.anrede.currentText(), name=self.name.text().strip(),
                     name2=self.name2.text().strip(), email=self.email.text().strip(),
                     strasse=self.strasse.text().strip() if self.abweichend.isChecked() else "",
                     plz=self.plz.text().strip() if self.abweichend.isChecked() else "",
                     ort=self.ort.text().strip() if self.abweichend.isChecked() else "",
                     einzug=self.einzug.wert(), auszug=auszug, personen=self.personen.value(),
                     vz_bk_monat=float(bk) if bk is not None else None,
                     vz_hk_monat=float(hk) if hk is not None else None,
                     vz_staffel=json.dumps(staffel) if staffel else None)
        if self.mid:
            self.db.aendern("mieter", self.mid, daten)
        else:
            self.mid = self.db.einfuegen("mieter", daten)
        self.gespeichert.emit()

    def _loeschen(self):
        if self.mid and frage(self, "Dieses Mietverhältnis wirklich löschen?"):
            self.db.loeschen("mieter", self.mid)
            self.mid = None
            self.gespeichert.emit()


EINHEITSARTEN = ["Wohnung", "Gewerbe", "Büro", "Praxis", "Laden", "Garage", "Stellplatz", "Tiefgaragenstellplatz",
                 "Keller", "Lager", "Hausmeisterwohnung", "Sonstiges"]


class EinheitFormular(QWidget):
    gespeichert = Signal(object)

    def __init__(self, db):
        super().__init__()
        self.db = db
        self.eid, self.objekt_id = None, None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        f = formular()
        self.bez = QLineEdit()
        self.art = QComboBox()
        self.art.addItems(EINHEITSARTEN)
        self.geschoss, self.lage = QLineEdit(), QLineEdit()
        self.geschoss.setPlaceholderText("z. B. EG, 1. OG")
        self.lage.setPlaceholderText("z. B. links")
        self.wfl, self.nfl, self.mea = BetragFeld(""), BetragFeld(""), BetragFeld("")
        self.nutzer = QLineEdit()
        self.nutzer.setPlaceholderText("Nutzernummer beim Messdienstleister")
        f.addRow("Bezeichnung", self.bez)
        f.addRow("Art", self.art)
        f.addRow("Lage", zeile(self.geschoss, self.lage, stretch=False))
        f.addRow("Wohnfläche m²", self.wfl)
        f.addRow("Nutzfläche m²", self.nfl)
        f.addRow("MEA", self.mea)
        f.addRow("Nutzer-Nr.", self.nutzer)
        lay.addLayout(f)
        self.loeschen_knopf = knopf("Einheit löschen", None, self._loeschen)
        lay.addWidget(zeile(self.loeschen_knopf, knopf("Einheit speichern", "Primaer", self.speichern)))

    def lade(self, objekt_id, e: dict | None):
        self.objekt_id, self.eid = objekt_id, (e or {}).get("id")
        e = e or {}
        self.bez.setText(e.get("bezeichnung") or "")
        i = self.art.findText(e.get("art") or "Wohnung")
        self.art.setCurrentIndex(max(0, i))
        self.geschoss.setText(e.get("geschoss") or "")
        self.lage.setText(e.get("lage") or "")
        self.wfl.setze(e.get("wohnflaeche"))
        self.nfl.setze(e.get("nutzflaeche"))
        self.mea.setze(e.get("mea"))
        self.nutzer.setText(e.get("nutzer_nr") or "")
        self.loeschen_knopf.setVisible(bool(self.eid))
        self.bez.setFocus()

    def speichern(self):
        try:
            wfl, nfl, mea = self.wfl.wert(), self.nfl.wert(), self.mea.wert()
        except ValueError as ex:
            return fehler(self, str(ex))
        if not self.bez.text().strip():
            return fehler(self, "Bitte eine Bezeichnung eintragen, z. B. „Whg. 03“.")
        daten = dict(bezeichnung=self.bez.text().strip(), art=self.art.currentText(),
                     geschoss=self.geschoss.text().strip(), lage=self.lage.text().strip(),
                     wohnflaeche=float(wfl) if wfl is not None else None,
                     nutzflaeche=float(nfl) if nfl is not None else None,
                     mea=float(mea) if mea is not None else None, nutzer_nr=self.nutzer.text().strip())
        if self.eid:
            self.db.aendern("einheiten", self.eid, daten)
        else:
            n = len(self.db.einheiten(self.objekt_id)) + 1
            nrs = {e["nr"] for e in self.db.einheiten(self.objekt_id)}
            while f"{n:02d}" in nrs:
                n += 1
            self.eid = self.db.einfuegen("einheiten", {**daten, "objekt_id": self.objekt_id, "nr": f"{n:02d}"})
        self.gespeichert.emit(self.eid)

    def _loeschen(self):
        if self.eid and frage(self, "Einheit mit allen Mietverhältnissen löschen?"):
            self.db.loeschen("einheiten", self.eid)
            self.eid = None
            self.gespeichert.emit(None)


class EinheitenSeite(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app, self.db = app, app.db
        self.objekt_id, self.eid = None, None
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 8, 0, 8)
        h.setSpacing(16)

        links = QScrollArea()
        links.setWidgetResizable(True)
        links.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._links = links
        self.karten_widget = QWidget()
        self.karten = QGridLayout(self.karten_widget)
        self.karten.setSpacing(12)
        self.karten.setAlignment(Qt.AlignTop)
        links.setWidget(self.karten_widget)
        lw = QWidget()
        ll = QVBoxLayout(lw)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(links, 1)
        ll.addWidget(zeile(knopf("Einheit hinzufügen", None, self._einheit_neu)))
        h.addWidget(lw, 3)

        rechts = QScrollArea()
        rechts.setWidgetResizable(True)
        rechts.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        rechts.setMinimumWidth(460)
        p, lay = panel()
        self.titel = label("Einheit wählen", "Abschnitt")
        self.info = label("", "Hinweis")
        self.bearbeiten_knopf = knopf("Einheit bearbeiten", "Leise", self._einheit_bearbeiten)
        lay.addWidget(zeile(self.titel, self.bearbeiten_knopf))
        lay.addWidget(self.info)
        self.einheit_form = EinheitFormular(self.db)
        self.einheit_form.gespeichert.connect(self._einheit_gespeichert)
        self.einheit_form.setVisible(False)
        lay.addWidget(self.einheit_form)
        self.mieter_bereich = QWidget()
        mb = QVBoxLayout(self.mieter_bereich)
        mb.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.mieter_bereich)
        lay = mb
        lay.addWidget(label("Mietverhältnisse", "Abschnitt"))
        self.liste = QListWidget()
        self.liste.setMaximumHeight(130)
        self.liste.currentRowChanged.connect(self._mieter_gewaehlt)
        lay.addWidget(self.liste)
        lay.addWidget(zeile(knopf("Neues Mietverhältnis", None, self._neu)))
        self.formular = MieterFormular(self.db)
        self.formular.gespeichert.connect(self._nach_speichern)
        self.formular.setVisible(False)
        lay.addWidget(self.formular)
        p.layout().addStretch(1)
        rechts.setWidget(p)
        h.addWidget(rechts, 2)
        self._karten: dict[int, Karte] = {}

    def lade(self, objekt_id):
        self.objekt_id = objekt_id
        self._letzte_spalten = self._spalten()
        self._karten_bauen()
        einheiten = self.db.einheiten(objekt_id)
        if einheiten and (self.eid not in self._karten):
            self.waehle(einheiten[0]["id"])
        elif self.eid:
            self.waehle(self.eid)

    def _karten_bauen(self):
        while self.karten.count():
            w = self.karten.takeAt(0).widget()
            if w:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._karten = {}
        spalten = self._spalten()
        self._haupt = self.db.sev_haupteinheit(self.objekt_id)
        for i, e in enumerate(self.db.einheiten(self.objekt_id)):
            zu = (self._haupt["bezeichnung"] or self._haupt["nr"]) if self._haupt and e["id"] != self._haupt["id"] else None
            k = Karte(e, self.db.mieter_von_einheit(e["id"]), zu)
            k.geklickt.connect(self.waehle)
            self.karten.addWidget(k, i // spalten, i % spalten)
            self._karten[e["id"]] = k
        if not self._karten:
            self.karten.addWidget(label("Dieses Objekt hat noch keine Einheiten. Über „Einheit hinzufügen“ "
                                        "anlegen oder die Stammdaten per Excel importieren.", "Hinweis"), 0, 0)

    def _spalten(self):
        return max(1, (self._links.viewport().width() - 10) // 225)

    def waehle(self, eid):
        self.eid = eid
        if self.einheit_form.isVisible():
            self.einheit_form.setVisible(False)
            self.mieter_bereich.setVisible(True)
            self.bearbeiten_knopf.setText("Einheit bearbeiten")
        for k_id, k in self._karten.items():
            k.setze_aktiv(k_id == eid)
        e = self.db.eins("SELECT * FROM einheiten WHERE id=?", eid)
        if not e:
            return
        self.titel.setText(e["bezeichnung"] or e["nr"])
        teile = [e["art"], e["geschoss"], e["lage"],
                 f"Wohnfläche {zahl_text(e['wohnflaeche'])} m²" if e["wohnflaeche"] else "",
                 f"Nutzfläche {zahl_text(e['nutzflaeche'])} m²" if e["nutzflaeche"] else "",
                 f"MEA {zahl_text(e['mea'], 0)}" if e["mea"] else "",
                 f"Nutzer-Nr. {e['nutzer_nr']}" if e["nutzer_nr"] else ""]
        self.info.setText(" · ".join(t for t in teile if t))
        self._mieter = self.db.mieter_von_einheit(eid)
        haupt = getattr(self, "_haupt", None)
        if haupt:
            mea = sum((x["mea"] or 0) for x in self.db.einheiten(self.objekt_id))
            self.info.setText(self.info.text() + f"\nMEA aller Einheiten zusammen: {zahl_text(mea)}")
        if haupt and eid != haupt["id"] and not self._mieter:
            self.mieter_bereich.setVisible(False)
            self.info.setText(self.info.text() + f"\nGehört zur Eigentumswohnung. Mieter, Vorauszahlungen und "
                              f"Abrechnung laufen über „{haupt['bezeichnung'] or haupt['nr']}“.")
            return
        self.mieter_bereich.setVisible(True)
        self.liste.blockSignals(True)
        self.liste.clear()
        for m in self._mieter:
            ein, aus = parse_datum(m["einzug"]), parse_datum(m["auszug"])
            zeit = f"{ein:%m/%Y} bis {aus:%m/%Y}" if aus else f"seit {ein:%m/%Y}" if ein else ""
            vz = betrag_text((m["vz_bk_monat"] or 0) + (m["vz_hk_monat"] or 0))
            self.liste.addItem(QListWidgetItem(f"{m['name']}   ·   {zeit}   ·   VZ {vz} € mtl."))
        self.liste.blockSignals(False)
        if self._mieter:
            self.liste.setCurrentRow(len(self._mieter) - 1)
            self._mieter_gewaehlt(len(self._mieter) - 1)
        else:
            self._neu()

    def _einheit_bearbeiten(self):
        an = not self.einheit_form.isVisible()
        self.einheit_form.setVisible(an)
        self.mieter_bereich.setVisible(not an)
        self.bearbeiten_knopf.setText("Abbrechen" if an else "Einheit bearbeiten")
        if an:
            self.einheit_form.lade(self.objekt_id, self.db.eins("SELECT * FROM einheiten WHERE id=?", self.eid))

    def _einheit_neu(self):
        if not self.objekt_id:
            return
        for k in self._karten.values():
            k.setze_aktiv(False)
        self.titel.setText("Neue Einheit")
        self.info.setText("")
        self.einheit_form.setVisible(True)
        self.mieter_bereich.setVisible(False)
        self.bearbeiten_knopf.setText("Abbrechen")
        self.einheit_form.lade(self.objekt_id, None)

    def _einheit_gespeichert(self, eid):
        self.einheit_form.setVisible(False)
        self.mieter_bereich.setVisible(True)
        self.bearbeiten_knopf.setText("Einheit bearbeiten")
        self.eid = eid
        self._karten_bauen()
        if eid:
            self.waehle(eid)
        elif self._karten:
            self.waehle(next(iter(self._karten)))
        self.app.meldung("Einheit gespeichert." if eid else "Einheit gelöscht.")

    def _mieter_gewaehlt(self, row):
        if 0 <= row < len(self._mieter):
            self.formular.setVisible(True)
            self.formular.lade(self.eid, self._mieter[row])

    def _neu(self):
        self.liste.clearSelection()
        self.formular.setVisible(True)
        self.formular.lade(self.eid, None)

    def _nach_speichern(self):
        eid = self.eid
        self._karten_bauen()
        self.waehle(eid)
        self.app.meldung("Mietverhältnis gespeichert.")

    def resizeEvent(self, e):
        super().resizeEvent(e)
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, self._spalten_pruefen)

    def _spalten_pruefen(self):
        if self.objekt_id and getattr(self, "_letzte_spalten", None) != self._spalten():
            self._letzte_spalten = self._spalten()
            self._karten_bauen()
            if self.eid in self._karten:
                self._karten[self.eid].setze_aktiv(True)
