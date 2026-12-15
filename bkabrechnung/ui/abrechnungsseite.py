"""Seite „Abrechnung“: Kosten, Heizkosten, Vorauszahlungen, Ergebnis und PDF-Export."""
from __future__ import annotations

import re
import tempfile
from datetime import date
from pathlib import Path

from PySide6.QtCore import QDate, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QComboBox, QDateEdit, QDialog, QDialogButtonBox,
                               QFileDialog, QHBoxLayout, QHeaderView, QLineEdit, QListWidget, QListWidgetItem,
                               QStackedWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QScrollArea)

from .. import einstellungen, service
from ..db import datenordner
from ..katalog import HK_MODI, KOSTENARTEN, NUR_SEV, SCHLUESSEL, STANDARD_SCHLUESSEL, WEG_EINHEITEN
from ..pdf import Brief
from ..service import fmt_datum, parse_datum
from .hilfen import (BetragFeld, betrag_parse, betrag_text, fehler, formular, frage, knopf, label, panel, zeile)


def _item(text, rechts=False, editierbar=False, daten=None):
    it = QTableWidgetItem(text)
    if rechts:
        it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
    if not editierbar:
        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    if daten is not None:
        it.setData(Qt.UserRole, daten)
    return it


def _tabelle(spalten, dehnen=1):
    t = QTableWidget(0, len(spalten))
    t.setHorizontalHeaderLabels(spalten)
    t.verticalHeader().setVisible(False)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    t.horizontalHeader().setSectionResizeMode(dehnen, QHeaderView.Stretch)
    t.setAlternatingRowColors(False)
    t.setShowGrid(False)
    t.verticalHeader().setDefaultSectionSize(34)
    return t


def dateiname(text: str) -> str:
    text = text.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    text = text.replace("Ä", "Ae").replace("Ö", "Oe").replace("Ü", "Ue")
    return re.sub(r"[^A-Za-z0-9_-]+", "_", text).strip("_")


def hk_modus_combo() -> QComboBox:
    cb = QComboBox()
    for k, t in HK_MODI:
        cb.addItem(t, k)
    return cb


class NeueAbrechnungDialog(QDialog):
    def __init__(self, parent, vorschlag_beginn: date):
        super().__init__(parent)
        self.setWindowTitle("Neue Abrechnung")
        lay = QVBoxLayout(self)
        lay.addWidget(label("Abrechnungszeitraum (höchstens 12 Monate)", "Abschnitt"))
        f = formular()
        self.beginn, self.ende = QDateEdit(), QDateEdit()
        for w in (self.beginn, self.ende):
            w.setDisplayFormat("dd.MM.yyyy")
            w.setCalendarPopup(True)
        self.beginn.setDate(QDate(vorschlag_beginn.year, vorschlag_beginn.month, 1))
        self.beginn.dateChanged.connect(lambda d: self.ende.setDate(d.addYears(1).addDays(-1)))
        self.ende.setDate(self.beginn.date().addYears(1).addDays(-1))
        f.addRow("Beginn", self.beginn)
        f.addRow("Ende", self.ende)
        lay.addLayout(f)
        lay.addWidget(label("Heizkosten", "Hinweis"))
        self.hk_modus = hk_modus_combo()
        lay.addWidget(self.hk_modus)
        self.uebernehmen = QComboBox()
        lay.addWidget(label("Kostenpositionen übernehmen aus", "Hinweis"))
        lay.addWidget(self.uebernehmen)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Anlegen")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)


# ---------------------------------------------------------------- Kosten
class KostenTeil(QWidget):
    def __init__(self, seite):
        super().__init__()
        self.seite, self.db = seite, seite.db
        self.kid = None
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(16)
        links = QVBoxLayout()
        self.liste = QListWidget()
        self.liste.currentRowChanged.connect(self._gewaehlt)
        links.addWidget(self.liste, 1)
        self.summe = label("", "Hinweis")
        links.addWidget(self.summe)
        links.addWidget(zeile(knopf("Kostenposition hinzufügen", "Primaer", self._neu)))
        lw = QWidget()
        lw.setLayout(links)
        h.addWidget(lw, 2)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        p, lay = panel()
        scroll.setWidget(p)
        h.addWidget(scroll, 3)
        lay.addWidget(label("Kostenposition", "Abschnitt"))
        f = formular()
        self.kostenart = QComboBox()
        for nr, t in KOSTENARTEN:
            self.kostenart.addItem(f"Nr. {nr}  {t}", nr)
        self.kostenart.activated.connect(self._kostenart_gewaehlt)
        self.kostenart.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.kostenart.setMinimumContentsLength(24)
        self.kostenart.view().setTextElideMode(Qt.ElideNone)
        self.kostenart.view().setMinimumWidth(self.kostenart.view().sizeHintForColumn(0) + 40)
        self.bezeichnung = QLineEdit()
        self.betrag = BetragFeld()
        self.schluessel = QComboBox()
        for k, (t, _) in SCHLUESSEL.items():
            self.schluessel.addItem(t, k)
        self.schluessel.currentIndexChanged.connect(self._schluessel_geaendert)
        self.hn = BetragFeld("0,00")
        self.hn.setToolTip("Lohn- und Fahrtkosten inkl. USt aus der Rechnung, ohne Material")
        f.addRow("Kostenart (§ 2 BetrKV)", self.kostenart)
        f.addRow("Bezeichnung im Brief", self.bezeichnung)
        f.addRow("Umlageschlüssel", self.schluessel)
        f.addRow("Gesamtbetrag €", self.betrag)
        # Sondereigentum: Werte laut Hausgeldabrechnung
        self.weg_einheit = QComboBox()
        self.weg_einheit.setEditable(True)
        self.weg_einheit.addItems(WEG_EINHEITEN)
        self.weg_gesamt, self.weg_anteil = QLineEdit(), QLineEdit()
        for w_ in (self.weg_gesamt, self.weg_anteil):
            w_.setAlignment(Qt.AlignRight)
            w_.editingFinished.connect(self._weg_rechnen)
        self.weg_betrag = BetragFeld("wird berechnet")
        self.weg_betrag.setToolTip("Steht der Betrag Ihrer Wohnung auf der Hausgeldabrechnung, hier eintragen. "
                                   "Er wird 1:1 übernommen.")
        self.weg_betrag.editingFinished.connect(self._weg_rechnen)
        self.betrag.editingFinished.connect(self._weg_rechnen)
        f.addRow("Schlüssel laut Hausgeldabrechnung", self.weg_einheit)
        f.addRow("Gesamt der WEG", self.weg_gesamt)
        f.addRow("Anteil der Wohnung", self.weg_anteil)
        f.addRow("Betrag der Wohnung €", self.weg_betrag)
        self.weg_info = label("", "Hinweis")
        f.addRow("", self.weg_info)
        f.addRow("davon § 35a EStG €", self.hn)
        self.f = f
        lay.addLayout(f)
        self.schluessel_hinweis = label("", "Hinweis")
        lay.addWidget(self.schluessel_hinweis)

        self.einheiten_titel = label("Beteiligte Einheiten", "Abschnitt")
        lay.addWidget(self.einheiten_titel)
        self.einheiten = QListWidget()
        self.einheiten.setMaximumHeight(150)
        lay.addWidget(self.einheiten)
        self.werte_titel = label("Werte je Mieter", "Abschnitt")
        lay.addWidget(self.werte_titel)
        self.werte = _tabelle(["Einheit", "Mieter", "Wert"])
        self.werte.setMinimumHeight(160)
        lay.addWidget(self.werte)
        lay.addWidget(zeile(knopf("Position löschen", None, self._loeschen), knopf("Speichern", "Primaer", self.speichern)))
        lay.addStretch(1)
        self._kosten = []

    def _sev(self) -> bool:
        o = self.db.eins("SELECT objektart FROM objekte WHERE id=?", self.seite.objekt_id) or {}
        return o.get("objektart") == "SEV"

    def _schluessel_liste(self):
        sev = self._sev()
        alt = self.schluessel.currentData()
        self.schluessel.blockSignals(True)
        self.schluessel.clear()
        for k, (t, _) in SCHLUESSEL.items():
            if sev or k not in NUR_SEV:
                self.schluessel.addItem(t, k)
        i = self.schluessel.findData(alt)
        self.schluessel.setCurrentIndex(max(0, i))
        self.schluessel.blockSignals(False)

    def lade(self):
        aid = self.seite.aid
        self._schluessel_liste()
        self._kosten = self.db.kosten(aid) if aid else []
        self.liste.blockSignals(True)
        self.liste.clear()
        for k in self._kosten:
            st = SCHLUESSEL.get(k["schluessel"], ("", ""))[0]
            self.liste.addItem(QListWidgetItem(f"{k['bezeichnung']}\n{betrag_text(k['betrag'])} €  ·  {st}"))
        self.liste.blockSignals(False)
        gesamt = sum((k["betrag"] or 0) for k in self._kosten)
        self.summe.setText(f"{len(self._kosten)} Positionen · Summe {betrag_text(gesamt)} €")
        if self._kosten:
            row = next((i for i, k in enumerate(self._kosten) if k["id"] == self.kid), 0)
            self.liste.setCurrentRow(row)
            self._gewaehlt(row)
        else:
            self._neu()

    def _gewaehlt(self, row):
        if 0 <= row < len(self._kosten):
            self._zeige(self._kosten[row])

    def _neu(self):
        self.liste.clearSelection()
        sev = self._sev()
        mea = sum((e["mea"] or 0) for e in self.db.einheiten(self.seite.objekt_id)) if sev else None
        self._zeige({"id": None, "kostenart": "1", "bezeichnung": KOSTENARTEN[0][1].split(" (")[0],
                     "betrag": None, "schluessel": "weg" if sev else STANDARD_SCHLUESSEL, "einheiten": None,
                     "werte": {}, "haushaltsnah": 0, "weg_einheit": "MEA", "weg_anteil": mea or None})
        self.betrag.setFocus()

    def _zeige(self, k):
        self.kid = k["id"]
        self.kostenart.setCurrentIndex(max(0, self.kostenart.findData(k["kostenart"] or "17")))
        self.bezeichnung.setText(k["bezeichnung"] or "")
        self.betrag.setze(k["betrag"])
        self.hn.setze(k["haushaltsnah"] or None)
        self.schluessel.setCurrentIndex(max(0, self.schluessel.findData(k["schluessel"])))
        self.weg_einheit.setCurrentText(k.get("weg_einheit") or "MEA")
        self.weg_gesamt.setText(betrag_text(k.get("weg_gesamt")) if k.get("weg_gesamt") is not None else "")
        self.weg_anteil.setText(betrag_text(k.get("weg_anteil")) if k.get("weg_anteil") is not None else "")
        self.weg_betrag.setze(k.get("weg_betrag"))
        self.einheiten.clear()
        for e in self.db.einheiten(self.seite.objekt_id):
            it = QListWidgetItem(f"{e['bezeichnung'] or e['nr']}  ({e['art'] or ''})")
            it.setData(Qt.UserRole, e["id"])
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if k["einheiten"] is None or e["id"] in k["einheiten"] else Qt.Unchecked)
            self.einheiten.addItem(it)
        self.werte.setRowCount(0)
        for m in self.seite.aktive_mieter():
            r = self.werte.rowCount()
            self.werte.insertRow(r)
            self.werte.setItem(r, 0, _item(m["einheit"] or m["einheit_nr"]))
            self.werte.setItem(r, 1, _item(m["name"], daten=m["id"]))
            v = k["werte"].get(m["id"])
            self.werte.setItem(r, 2, _item(betrag_text(v) if v is not None else "", True, True))
        self._schluessel_geaendert()

    def _weg_rechnen(self):
        if self.schluessel.currentData() != "weg":
            return
        try:
            b, g, a = self.betrag.wert(), betrag_parse(self.weg_gesamt.text()), betrag_parse(self.weg_anteil.text())
            eigen = self.weg_betrag.wert()
        except ValueError:
            return self.weg_info.setText("")
        eh = self.weg_einheit.currentText()
        teile = []
        if b is not None and g:
            teile.append(f"Einheitspreis {betrag_text(b / g)} € je {eh}".replace(",00 €", ",00 €"))
            if a is not None:
                teile.append(f"rechnerisch {betrag_text(b * a / g)} €")
        if eigen is not None:
            teile.append(f"übernommen: {betrag_text(eigen)} €")
        self.weg_info.setText(" · ".join(teile))

    def _kostenart_gewaehlt(self):
        text = dict(KOSTENARTEN).get(self.kostenart.currentData(), "")
        self.bezeichnung.setText(text.split(" (")[0])

    def _schluessel_geaendert(self):
        s = self.schluessel.currentData()
        sichtbar = s in ("verbrauch", "direkt")
        self.werte.setVisible(sichtbar)
        self.werte_titel.setVisible(sichtbar)
        self.werte_titel.setText("Verbrauch je Mieter (z. B. m³ laut Zähler)" if s == "verbrauch"
                                 else "Betrag je Mieter in €")
        hinweise = {
            "flaeche": "Standard nach § 556a BGB. Verteilung nach Wohnfläche, bei Gewerbe/Garagen nach Nutzfläche.",
            "mea": "Verteilung nach Miteigentumsanteilen. Nur wenn im Mietvertrag vereinbart.",
            "einheiten": "Gleiche Anteile je Einheit, z. B. Kabelanschluss je Wohnung.",
            "personen": "Verteilung nach Personenmonaten, z. B. für Müll oder Wasser ohne Zähler.",
            "verbrauch": "Verteilung nach erfasstem Verbrauch, z. B. Wasserzähler.",
            "direkt": "Kosten werden einzelnen Mietern direkt zugeordnet.",
            "weg": "Werte aus der Hausgeldabrechnung übernehmen. Der Schlüssel muss zum Mietvertrag passen. "
                   "Nicht umlagefähige Kosten (Verwaltung, Rücklage, Instandhaltung) nicht erfassen.",
            "objekt": "Betrag, der nur Ihre Wohnung betrifft, z. B. Grundsteuer laut Bescheid.",
        }
        self.schluessel_hinweis.setText(hinweise.get(s, ""))
        weg, obj = s == "weg", s == "objekt"
        for w_ in (self.weg_einheit, self.weg_gesamt, self.weg_anteil, self.weg_betrag, self.weg_info):
            w_.setVisible(weg)
            if self.f.labelForField(w_):
                self.f.labelForField(w_).setVisible(weg)
        self.f.labelForField(self.betrag).setText("Gesamtkosten der WEG €" if weg else
                                                  "Betrag der Wohnung €" if obj else "Gesamtbetrag €")
        self.f.labelForField(self.hn).setText("davon § 35a EStG (Anteil Wohnung) €" if weg or obj
                                              else "davon § 35a EStG €")
        sev = self._sev()
        self.einheiten.setVisible(not sev)
        self.einheiten_titel.setVisible(not sev)
        self._weg_rechnen()

    def speichern(self):
        if not self.seite.aid:
            return
        try:
            betrag = self.betrag.wert()
            hn = self.hn.wert() or 0
            werte = {}
            if self.schluessel.currentData() in ("verbrauch", "direkt"):
                for r in range(self.werte.rowCount()):
                    v = betrag_parse(self.werte.item(r, 2).text())
                    if v is not None:
                        werte[self.werte.item(r, 1).data(Qt.UserRole)] = float(v)
        except ValueError as e:
            return fehler(self, str(e))
        if self.schluessel.currentData() == "direkt" and betrag is None:
            betrag = sum(werte.values())
        weg = {"weg_einheit": None, "weg_gesamt": None, "weg_anteil": None, "weg_betrag": None}
        if self.schluessel.currentData() == "weg":
            try:
                g, a, eigen = (betrag_parse(self.weg_gesamt.text()), betrag_parse(self.weg_anteil.text()),
                               self.weg_betrag.wert())
            except ValueError as ex:
                return fehler(self, str(ex))
            if eigen is None and not (g and a is not None):
                return fehler(self, "Bitte Gesamt und Anteil laut Hausgeldabrechnung oder den Betrag der Wohnung "
                                    "eintragen.")
            if betrag is None and eigen is not None:
                betrag = eigen
            weg = {"weg_einheit": self.weg_einheit.currentText().strip(), "weg_gesamt": float(g) if g else None,
                   "weg_anteil": float(a) if a is not None else None,
                   "weg_betrag": float(eigen) if eigen is not None else None}
        if betrag is None:
            return fehler(self, "Bitte den Gesamtbetrag eintragen.")
        if hn > betrag:
            return fehler(self, "Der Anteil nach § 35a EStG ist größer als der Gesamtbetrag.")
        alle = [self.einheiten.item(i) for i in range(self.einheiten.count())]
        gewaehlt = {it.data(Qt.UserRole) for it in alle if it.checkState() == Qt.Checked}
        if not gewaehlt:
            return fehler(self, "Mindestens eine Einheit muss beteiligt sein.")
        self.kid = self.db.speichere_kosten(dict(
            id=self.kid, abrechnung_id=self.seite.aid, kostenart=self.kostenart.currentData(),
            bezeichnung=self.bezeichnung.text().strip() or self.kostenart.currentText(), betrag=float(betrag),
            schluessel=self.schluessel.currentData(),
            einheiten=None if len(gewaehlt) == len(alle) or self._sev() else gewaehlt, werte=werte,
            haushaltsnah=float(hn), **weg,
            sort=self.kostenart.currentIndex()))
        self.lade()
        self.seite.app.meldung("Kostenposition gespeichert.")

    def _loeschen(self):
        if self.kid and frage(self, "Diese Kostenposition löschen?"):
            self.db.loeschen("kosten", self.kid)
            self.kid = None
            self.lade()


# ---------------------------------------------------------------- Heizkosten
class HeizkostenTeil(QWidget):
    def __init__(self, seite):
        super().__init__()
        self.seite, self.db = seite, seite.db
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(label("Tragen Sie je Mieter den Endbetrag der Heiz- und Warmwasserkosten aus der Abrechnung "
                            "des Messdienstleisters ein. Die Sammel-PDF wird auf Ihrem Rechner aufgeteilt und jedem "
                            "Mieter als Anlage beigefügt.", "Hinweis"))
        lay.addWidget(zeile(knopf("Sammel-PDF aufteilen …", "Primaer", self._aufteilen),
                            knopf("Einzel-PDF zuordnen …", None, self._einzeln),
                            knopf("PDF ansehen", None, self._ansehen),
                            knopf("Zuordnung entfernen", "Leise", self._entfernen)))
        self.t = _tabelle(["Einheit", "Mieter", "Nutzer-Nr.", "Heizkosten €", "Anlage"], 1)
        self.t.itemChanged.connect(self._geaendert)
        lay.addWidget(self.t, 1)
        self.summe = label("", "Hinweis")
        lay.addWidget(self.summe)

    def lade(self):
        self.t.blockSignals(True)
        self.t.setRowCount(0)
        summe = 0
        for m in self.seite.aktive_mieter():
            am = self.db.abr_mieter(self.seite.aid, m["id"])
            r = self.t.rowCount()
            self.t.insertRow(r)
            self.t.setItem(r, 0, _item(m["einheit"] or m["einheit_nr"]))
            self.t.setItem(r, 1, _item(m["name"], daten=m["id"]))
            self.t.setItem(r, 2, _item(m["nutzer_nr"] or ""))
            self.t.setItem(r, 3, _item(betrag_text(am["heizkosten"]), True, True))
            pdf = am["hk_pdf"]
            self.t.setItem(r, 4, _item(Path(pdf).name if pdf and Path(pdf).exists() else "fehlt"))
            summe += am["heizkosten"] or 0
        self.t.blockSignals(False)
        self.summe.setText(f"Summe Heizkosten: {betrag_text(summe)} €")

    def _mid(self):
        r = self.t.currentRow()
        return self.t.item(r, 1).data(Qt.UserRole) if r >= 0 else None

    def _geaendert(self, it):
        if it.column() != 3:
            return
        mid = self.t.item(it.row(), 1).data(Qt.UserRole)
        try:
            v = betrag_parse(it.text())
        except ValueError as e:
            fehler(self, str(e))
            return self.lade()
        self.db.setze_abr_mieter(self.seite.aid, mid, heizkosten=float(v) if v is not None else None)
        self.lade()

    def _ablage(self) -> Path:
        p = datenordner() / "heizkosten" / f"abrechnung_{self.seite.aid}"
        p.mkdir(parents=True, exist_ok=True)
        return p

    def _aufteilen(self):
        pfad, _ = QFileDialog.getOpenFileName(self, "Sammel-PDF der Heizkostenabrechnung wählen", "", "PDF (*.pdf)")
        if not pfad:
            return
        from .aufteilen import AufteilenDialog
        mieter = self.seite.aktive_mieter()
        dlg = AufteilenDialog(self, pfad, mieter)
        if dlg.exec():
            from .. import heizpdf
            namen = {m["id"]: dateiname(f"HK_{m['einheit'] or m['einheit_nr']}_{m['name']}") + ".pdf" for m in mieter}
            dateien = heizpdf.aufteilen(pfad, dlg.zuordnung(), self._ablage(), lambda mid: namen[mid])
            for mid, datei in dateien.items():
                self.db.setze_abr_mieter(self.seite.aid, mid, hk_pdf=str(datei))
            self.lade()
            fehlend = len(mieter) - len(dateien)
            self.seite.app.meldung(f"{len(dateien)} Mietern zugeordnet." +
                                   (f" {fehlend} ohne Anlage, bitte manuell nachtragen." if fehlend else ""))

    def _einzeln(self):
        mid = self._mid()
        if not mid:
            return fehler(self, "Bitte zuerst einen Mieter in der Tabelle auswählen.")
        pfad, _ = QFileDialog.getOpenFileName(self, "Heizkostenabrechnung (PDF) wählen", "", "PDF (*.pdf)")
        if pfad:
            import shutil
            ziel = self._ablage() / f"HK_einzeln_{mid}.pdf"
            shutil.copyfile(pfad, ziel)
            self.db.setze_abr_mieter(self.seite.aid, mid, hk_pdf=str(ziel))
            self.lade()

    def _ansehen(self):
        mid = self._mid()
        if mid:
            pdf = self.db.abr_mieter(self.seite.aid, mid)["hk_pdf"]
            if pdf and Path(pdf).exists():
                QDesktopServices.openUrl(QUrl.fromLocalFile(pdf))

    def _entfernen(self):
        mid = self._mid()
        if mid:
            self.db.setze_abr_mieter(self.seite.aid, mid, hk_pdf=None)
            self.lade()


class HeizkostenReiter(QStackedWidget):
    """Je nach Auswahl: Abrechnung des Messdienstleisters beifügen oder im Programm erstellen."""

    def __init__(self, seite):
        super().__init__()
        from .heizkosten_eingabe import HkEingabe
        self.seite = seite
        self.extern = HeizkostenTeil(seite)
        self.programm = HkEingabe(seite)
        self.addWidget(self.extern)
        self.addWidget(self.programm)

    def lade(self):
        teil = self.programm if self.seite.hk_modus.currentData() == "programm" else self.extern
        self.setCurrentWidget(teil)
        teil.lade()


# ---------------------------------------------------------------- Vorauszahlungen
class VorauszahlungTeil(QWidget):
    def __init__(self, seite):
        super().__init__()
        self.seite, self.db = seite, seite.db
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(label("Die Vorauszahlungen werden aus den monatlichen Beträgen der Mieter und den Monaten im "
                            "Zeitraum berechnet. Weicht die tatsächlich gezahlte Summe ab, tragen Sie sie rechts ein. "
                            "Leer bedeutet: berechneter Wert.", "Hinweis"))
        self.t = _tabelle(["Einheit", "Mieter", "Monate", "BK berechnet", "HK berechnet",
                           "BK abweichend", "HK abweichend"], 1)
        self.t.itemChanged.connect(self._geaendert)
        lay.addWidget(self.t, 1)

    def lade(self):
        b, e = self.seite.zeitraum()
        self.t.blockSignals(True)
        self.t.setRowCount(0)
        from ..calc import monate_belegt
        for m in self.seite.aktive_mieter():
            am = self.db.abr_mieter(self.seite.aid, m["id"])
            bk, hk = service.berechnete_vz(m, b, e)
            r = self.t.rowCount()
            self.t.insertRow(r)
            self.t.setItem(r, 0, _item(m["einheit"] or m["einheit_nr"]))
            self.t.setItem(r, 1, _item(m["name"], daten=m["id"]))
            self.t.setItem(r, 2, _item(str(len(monate_belegt(b, e, parse_datum(m["einzug"]), parse_datum(m["auszug"])))), True))
            self.t.setItem(r, 3, _item(betrag_text(bk), True))
            self.t.setItem(r, 4, _item(betrag_text(hk), True))
            self.t.setItem(r, 5, _item(betrag_text(am["vz_bk"]), True, True))
            self.t.setItem(r, 6, _item(betrag_text(am["vz_hk"]), True, True))
        self.t.blockSignals(False)

    def _geaendert(self, it):
        if it.column() not in (5, 6):
            return
        mid = self.t.item(it.row(), 1).data(Qt.UserRole)
        try:
            v = betrag_parse(it.text())
        except ValueError as ex:
            fehler(self, str(ex))
            return self.lade()
        feld = "vz_bk" if it.column() == 5 else "vz_hk"
        self.db.setze_abr_mieter(self.seite.aid, mid, **{feld: float(v) if v is not None else None})
        self.lade()


# ---------------------------------------------------------------- Ergebnis
class ErgebnisTeil(QWidget):
    def __init__(self, seite):
        super().__init__()
        self.seite, self.db = seite, seite.db
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.hinweise = label("", "Warnung")
        lay.addWidget(self.hinweise)
        self.t = _tabelle(["Einheit", "Mieter", "Monate", "Betriebskosten", "Heizkosten", "Vorauszahlungen",
                           "Ergebnis", "Anlage", "Dokument-Nr."], 1)
        lay.addWidget(self.t, 1)
        self.leer = label("", "Hinweis")
        lay.addWidget(self.leer)
        lay.addWidget(zeile(knopf("Vorschau ausgewählter Mieter", None, self._vorschau),
                            knopf("Gesamtaufstellung für den Eigentümer", None, self._gesamt),
                            knopf("§ 35a-Bescheinigungen …", None, self._par35a),
                            knopf("Alle PDFs erstellen …", "Primaer", self._alle)))
        self.daten = None

    def lade(self):
        if not self.seite.aid:
            return
        self.daten = d = service.lade_abrechnung(self.db, self.seite.aid)
        hinweise = list(d["hinweise"])
        if not d["kosten"]:
            hinweise.append("Es sind noch keine Kostenpositionen erfasst.")
        hk = self.seite.hk_aktiv()
        programm = self.seite.hk_modus.currentData() == "programm"
        ohne_hk = [e.mv.name for e in d["ergebnisse"]
                   if hk and not programm and not d["mieter"][e.mv.id].get("hk_pdf")]
        if ohne_hk:
            hinweise.append("Ohne Heizkostenabrechnung als Anlage: " + ", ".join(ohne_hk))
        if not d.get("vermieter", {}).get("iban"):
            hinweise.append("Beim Vermieter ist keine IBAN hinterlegt (Seite „Objekt“).")
        self.hinweise.setText("\n".join(f"• {h}" for h in hinweise))
        self.hinweise.setVisible(bool(hinweise))
        self.t.setRowCount(0)
        for e in d["ergebnisse"]:
            r = self.t.rowCount()
            self.t.insertRow(r)
            einheit = d["einheiten"][e.mv.einheit_id]
            self.t.setItem(r, 0, _item(einheit["bezeichnung"] or einheit["nr"]))
            self.t.setItem(r, 1, _item(e.mv.name, daten=e.mv.id))
            self.t.setItem(r, 2, _item(f"{e.monate}/{e.monate_gesamt}", True))
            self.t.setItem(r, 3, _item(betrag_text(e.summe_bk) + " €", True))
            self.t.setItem(r, 4, _item(betrag_text(e.summe_hk) + " €", True))
            self.t.setItem(r, 5, _item(betrag_text(e.summe_vz) + " €", True))
            art = "Nachzahlung" if e.saldo > 0 else "Guthaben" if e.saldo < 0 else ""
            self.t.setItem(r, 6, _item(f"{art} {betrag_text(abs(e.saldo))} €".strip(), True))
            anlage = ("im Programm" if programm else "ja" if d["mieter"][e.mv.id].get("hk_pdf")
                      else "fehlt" if hk else "–")
            self.t.setItem(r, 7, _item(anlage))
            self.t.setItem(r, 8, _item(self.db.abr_mieter(self.seite.aid, e.mv.id).get("dok_nr") or "wird vergeben"))
        leer = {k: v for k, v in d["leerstand"].items() if v}
        texte = []
        if leer:
            teile = [f"{d['einheiten'][k]['bezeichnung'] or d['einheiten'][k]['nr']} {betrag_text(v)} €"
                     for k, v in leer.items()]
            texte.append("Leerstand Betriebskosten, trägt der Vermieter: " + " · ".join(teile))
        if d.get("hk"):
            hk_leer = [r for r in d["hk"].ergebnisse if r.mieter_id is None and r.kosten]
            if hk_leer:
                texte.append("Leerstand Heizkosten, trägt der Vermieter: " + " · ".join(
                    f"{d['einheiten'][r.einheit_id]['bezeichnung'] or d['einheiten'][r.einheit_id]['nr']} "
                    f"{betrag_text(r.kosten)} €" for r in hk_leer))
            co2 = sum(r.co2_vermieter for r in d["hk"].ergebnisse)
            if co2:
                texte.append(f"CO2-Kostenanteil des Vermieters: {betrag_text(co2)} €")
        self.leer.setText("\n".join(texte) if texte else "Kein Leerstand im Abrechnungszeitraum.")

    def _brief(self):
        return Brief(einstellungen.lade(self.db))

    def _name(self, e):
        d = self.daten
        einheit = d["einheiten"][e.mv.einheit_id]
        return dateiname(f"{self._nr(e)}_{d['objekt']['bezeichnung']}_{einheit['bezeichnung'] or einheit['nr']}"
                         f"_{e.mv.name}") + ".pdf"

    def _nr(self, e) -> str:
        return self.db.dokumentnummer(self.seite.aid, e.mv.id, self.daten["ende"].year)

    def _vorschau(self):
        r = self.t.currentRow()
        if r < 0 or not self.daten:
            return fehler(self, "Bitte zuerst einen Mieter in der Tabelle auswählen.")
        mid = self.t.item(r, 1).data(Qt.UserRole)
        e = next(x for x in self.daten["ergebnisse"] if x.mv.id == mid)
        ziel = Path(tempfile.gettempdir()) / "Betriebskostenabrechnung_Vorschau" / self._name(e)
        try:
            self._brief().erzeuge(self.daten, e, ziel, self.daten["mieter"][mid].get("hk_pdf"), self._nr(e))
        except PermissionError:
            return fehler(self, "Die Vorschau ist noch geöffnet. Bitte das PDF schließen und erneut versuchen.")
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(ziel)))

    def _gesamt_name(self):
        d = self.daten
        return dateiname(f"Gesamtaufstellung_{d['ende'].year}_{d['objekt']['bezeichnung']}") + ".pdf"

    def _gesamt(self):
        if not self.daten:
            return
        ziel = Path(tempfile.gettempdir()) / "Betriebskostenabrechnung_Vorschau" / self._gesamt_name()
        try:
            self._brief().gesamtaufstellung(self.daten, ziel)
        except PermissionError:
            return fehler(self, "Die Gesamtaufstellung ist noch geöffnet. Bitte das PDF schließen und erneut versuchen.")
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(ziel)))

    def _par35a_name(self, e):
        return "35a_" + self._name(e)

    def _par35a(self):
        if not self.daten:
            return
        brief = self._brief()
        mit = [e for e in self.daten["ergebnisse"] if brief.hat_par35a(e)]
        if not mit:
            return fehler(self, "In dieser Abrechnung gibt es keine Beträge nach § 35a EStG.")
        ordner = QFileDialog.getExistingDirectory(self, "Zielordner für die § 35a-Bescheinigungen wählen")
        if not ordner:
            return
        d = self.daten
        unter = Path(ordner) / dateiname(f"BK{d['ende'].year}_{d['objekt']['bezeichnung']}")
        for e in mit:
            brief.par35a_dokument(d, e, unter / self._par35a_name(e), self._nr(e))
        self.seite.app.meldung(f"{len(mit)} Bescheinigungen nach § 35a EStG erstellt.")
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(unter)))

    def _alle(self):
        if not self.daten or not self.daten["ergebnisse"]:
            return
        ordner = QFileDialog.getExistingDirectory(self, "Zielordner für die PDFs wählen")
        if not ordner:
            return
        d = self.daten
        unter = Path(ordner) / dateiname(f"BK{d['ende'].year}_{d['objekt']['bezeichnung']}")
        brief = self._brief()
        fehlerliste = []
        for e in d["ergebnisse"]:
            try:
                brief.erzeuge(d, e, unter / self._name(e), d["mieter"][e.mv.id].get("hk_pdf"), self._nr(e))
                if brief.hat_par35a(e) and brief.vw.get("par35a_dokument", "ja") == "ja":
                    brief.par35a_dokument(d, e, unter / self._par35a_name(e), self._nr(e))
            except Exception as ex:  # einzelne Fehler sammeln, Rest trotzdem erzeugen
                fehlerliste.append(f"{e.mv.name}: {ex}")
        try:
            brief.gesamtaufstellung(d, unter / self._gesamt_name())
        except Exception as ex:
            fehlerliste.append(f"Gesamtaufstellung: {ex}")
        if fehlerliste:
            fehler(self, "Einige PDFs konnten nicht erstellt werden:\n" + "\n".join(fehlerliste))
        self.seite.app.meldung(f"{len(d['ergebnisse']) - len([f for f in fehlerliste if not f.startswith('Gesamt')])} PDFs und die Gesamtaufstellung erstellt.")
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(unter)))


# ---------------------------------------------------------------- Seite
class AbrechnungSeite(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app, self.db = app, app.db
        self.objekt_id, self.aid = None, None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 8, 0, 8)
        lay.setSpacing(12)
        self.wahl = QComboBox()
        self.wahl.setMinimumWidth(260)
        self.wahl.activated.connect(lambda _: self._abrechnung_gewaehlt(self.wahl.currentData()))
        lay.addWidget(zeile(label("Abrechnung", "Abschnitt"), self.wahl,
                            knopf("Neue Abrechnung", None, self._neu),
                            knopf("Löschen", "Leise", self._loeschen)))
        self.hk_modus = hk_modus_combo()
        self.hk_modus.activated.connect(self._hk_modus_geaendert)
        self.hk_zeile = zeile(label("Heizkosten:", "Hinweis"), self.hk_modus)
        lay.addWidget(self.hk_zeile)
        self.reiter = QButtonGroup(self)
        self.reiter.setExclusive(True)
        leiste = QHBoxLayout()
        leiste.setSpacing(0)
        self.stapel = QStackedWidget()
        self.teile = [KostenTeil(self), HeizkostenReiter(self), VorauszahlungTeil(self), ErgebnisTeil(self)]
        for i, (t, teil) in enumerate(zip(["1  Kosten", "2  Heizkosten", "3  Vorauszahlungen",
                                           "4  Ergebnis und Versand"], self.teile)):
            b = knopf(t, "Reiter")
            b.setCheckable(True)
            self.reiter.addButton(b, i)
            leiste.addWidget(b)
            self.stapel.addWidget(teil)
        leiste.addStretch(1)
        self.reiter.idClicked.connect(self._reiter)
        self.reiter.button(0).setChecked(True)
        lay.addLayout(leiste)
        self.leer = label("Für dieses Objekt gibt es noch keine Abrechnung. Legen Sie eine neue an.", "Hinweis")
        lay.addWidget(self.leer)
        lay.addWidget(self.stapel, 1)

    def zeitraum(self):
        a = self.db.eins("SELECT * FROM abrechnungen WHERE id=?", self.aid)
        return parse_datum(a["beginn"]), parse_datum(a["ende"])

    def aktive_mieter(self):
        if not self.aid:
            return []
        from ..calc import monate_belegt
        b, e = self.zeitraum()
        return [m for m in self.db.mieter_von_objekt(self.objekt_id)
                if monate_belegt(b, e, parse_datum(m["einzug"]), parse_datum(m["auszug"]))]

    def lade(self, objekt_id):
        self.objekt_id = objekt_id
        abr = self.db.abrechnungen(objekt_id)
        self.wahl.clear()
        for a in abr:
            self.wahl.addItem(f"{fmt_datum(parse_datum(a['beginn']))} bis {fmt_datum(parse_datum(a['ende']))}", a["id"])
        if abr:
            ziel = self.aid if any(a["id"] == self.aid for a in abr) else abr[0]["id"]
            self.wahl.setCurrentIndex(self.wahl.findData(ziel))
            self._abrechnung_gewaehlt(ziel)
        else:
            self.aid = None
        self.leer.setVisible(not abr)
        self.stapel.setVisible(bool(abr))
        self.hk_zeile.setVisible(bool(abr))
        for b in self.reiter.buttons():
            b.setVisible(bool(abr))
        self._hk_reiter_anpassen()

    def _abrechnung_gewaehlt(self, aid):
        self.aid = aid
        a = self.db.eins("SELECT * FROM abrechnungen WHERE id=?", aid) or {}
        self.hk_modus.setCurrentIndex(max(0, self.hk_modus.findData(a.get("hk_modus") or "extern")))
        self._hk_reiter_anpassen()
        self._reiter(self.reiter.checkedId())

    def hk_aktiv(self) -> bool:
        return self.hk_modus.currentData() != "keine"

    def _hk_reiter_anpassen(self):
        self.reiter.button(1).setVisible(bool(self.aid) and self.hk_aktiv())
        if not self.hk_aktiv() and self.reiter.checkedId() == 1:
            self.reiter.button(0).setChecked(True)

    def _hk_modus_geaendert(self):
        if self.aid:
            self.db.aendern("abrechnungen", self.aid, {"hk_modus": self.hk_modus.currentData()})
            self._hk_reiter_anpassen()
            self._reiter(self.reiter.checkedId())

    def _reiter(self, i):
        self.stapel.setCurrentIndex(i)
        if self.aid:
            self.teile[i].lade()

    def _neu(self):
        if not self.objekt_id:
            return
        o = self.db.eins("SELECT * FROM objekte WHERE id=?", self.objekt_id)
        vorschlag = parse_datum(o.get("zeitraum_beginn")) or date(date.today().year - 1, 1, 1)
        letzte = self.db.abrechnungen(self.objekt_id)
        if letzte:
            e = parse_datum(letzte[0]["ende"])
            vorschlag = date(e.year + (e.month == 12), e.month % 12 + 1, 1)
        dlg = NeueAbrechnungDialog(self, vorschlag)
        ohne = (o.get("hk_dienstleister") or "").startswith("Kein") or o.get("heizungsart") in (
            "Etagenheizung", "Keine Zentralheizung")
        dlg.hk_modus.setCurrentIndex(dlg.hk_modus.findData("keine" if ohne else "extern"))
        dlg.uebernehmen.addItem("nicht übernehmen", None)
        for a in letzte:
            dlg.uebernehmen.addItem(f"{fmt_datum(parse_datum(a['beginn']))} bis {fmt_datum(parse_datum(a['ende']))}", a["id"])
        if letzte:
            dlg.uebernehmen.setCurrentIndex(1)
        if not dlg.exec():
            return
        b, e = dlg.beginn.date().toPython(), dlg.ende.date().toPython()
        if e < b or (e.year - b.year) * 12 + e.month - b.month >= 12:
            return fehler(self, "Der Abrechnungszeitraum darf höchstens 12 Monate umfassen.")
        aid = self.db.einfuegen("abrechnungen", dict(objekt_id=self.objekt_id, beginn=b.isoformat(), ende=e.isoformat(),
                                                     hk_modus=dlg.hk_modus.currentData()))
        quelle = dlg.uebernehmen.currentData()
        if quelle:
            for k in self.db.kosten(quelle):
                k = dict(k, id=None, abrechnung_id=aid, werte={})
                self.db.speichere_kosten(k)
        self.aid = aid
        self.lade(self.objekt_id)
        self.app.meldung("Abrechnung angelegt. Bitte Beträge prüfen." if quelle else "Abrechnung angelegt.")

    def _loeschen(self):
        if self.aid and frage(self, "Diese Abrechnung mit allen Kosten und Zuordnungen löschen?"):
            self.db.loeschen("abrechnungen", self.aid)
            self.aid = None
            self.lade(self.objekt_id)
