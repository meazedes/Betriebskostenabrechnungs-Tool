"""Eingabe der im Programm erstellten Heizkostenabrechnung (HeizKostenV)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QHeaderView, QLineEdit, QScrollArea,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from .. import service
from ..calc import monate_belegt
from ..hk_calc import ENERGIETRAEGER, NEBENKOSTEN, UNBEHEIZT, VERTEILUNGEN
from ..service import fmt_datum, parse_datum
from .hilfen import BetragFeld, betrag_parse, betrag_text, fehler, formular, knopf, label, panel, zahl_text, zeile


def _zahl(text):
    v = betrag_parse(text)
    return None if v is None else str(v)


def _txt(v, stellen=2):
    if v in (None, ""):
        return ""
    return zahl_text(v, stellen)


def _feld(platzhalter=""):
    f = QLineEdit()
    f.setPlaceholderText(platzhalter)
    f.setAlignment(Qt.AlignRight)
    return f


def _tabelle(spalten, dehnen=0):
    t = QTableWidget(0, len(spalten))
    t.setHorizontalHeaderLabels(spalten)
    t.verticalHeader().setVisible(False)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    t.horizontalHeader().setSectionResizeMode(dehnen, QHeaderView.Stretch)
    t.setShowGrid(False)
    t.verticalHeader().setDefaultSectionSize(34)
    return t


def _it(text="", editierbar=False, rechts=False, daten=None, haken=None):
    it = QTableWidgetItem(text)
    if rechts:
        it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
    if not editierbar:
        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    if haken is not None:
        it.setFlags((it.flags() | Qt.ItemIsUserCheckable) & ~Qt.ItemIsEditable)
        it.setCheckState(Qt.Checked if haken else Qt.Unchecked)
    if daten is not None:
        it.setData(Qt.UserRole, daten)
    return it


def _hoehe(t: QTableWidget, min_zeilen=2):
    t.setMinimumHeight(40 + 34 * max(min_zeilen, t.rowCount()))
    t.setMaximumHeight(40 + 34 * max(min_zeilen, t.rowCount()))


class HkEingabe(QWidget):
    """Alle Angaben der Heizkostenabrechnung auf einer Seite, von oben nach unten auszufüllen."""

    def __init__(self, seite):
        super().__init__()
        self.seite, self.db = seite, seite.db
        aussen = QVBoxLayout(self)
        aussen.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inhalt = QWidget()
        lay = QVBoxLayout(inhalt)
        lay.setContentsMargins(0, 0, 8, 0)
        lay.setSpacing(14)
        scroll.setWidget(inhalt)
        aussen.addWidget(scroll, 1)
        aussen.addWidget(zeile(knopf("Speichern und berechnen", "Primaer", self.speichern)))

        # 1. Energie
        p, pl = panel()
        pl.addWidget(label("1  Energie und Brennstoff", "Abschnitt"))
        f = formular()
        self.traeger = QComboBox()
        for t in ENERGIETRAEGER:
            self.traeger.addItem(t, t)
        self.traeger.currentIndexChanged.connect(self._traeger_geaendert)
        self.hi = _feld()
        self.hi.setToolTip("Heizwert je Mengeneinheit nach § 9 Abs. 3 HeizKostenV. Leer = Standardwert.")
        f.addRow("Energieträger", self.traeger)
        f.addRow("Heizwert (kWh je Einheit)", self.hi)
        pl.addLayout(f)
        self.bestand = QWidget()
        fb = formular()
        fb.setContentsMargins(0, 0, 0, 0)
        self.anfang_menge, self.anfang_betrag, self.ende_menge = _feld(), BetragFeld(), _feld()
        fb.addRow("Anfangsbestand Menge", self.anfang_menge)
        fb.addRow("Anfangsbestand Wert €", self.anfang_betrag)
        fb.addRow("Endbestand Menge (Ablesung)", self.ende_menge)
        self.bestand.setLayout(fb)
        pl.addWidget(self.bestand)
        self.posten_titel = label("", "Hinweis")
        pl.addWidget(self.posten_titel)
        self.posten = _tabelle(["Datum", "Menge", "Betrag € (brutto)"], 0)
        pl.addWidget(self.posten)
        pl.addWidget(zeile(knopf("Zeile hinzufügen", None, lambda: self._posten_zeile({})),
                           knopf("Zeile entfernen", "Leise", self._posten_weg)))
        f2 = formular()
        self.co2_kg, self.co2_kosten, self.steuern = _feld("wird berechnet"), BetragFeld("laut Rechnung"), BetragFeld("")
        self.co2_kg.setToolTip("Leer lassen: wird aus dem Verbrauch und dem Emissionsfaktor berechnet.")
        self.co2_kosten.setToolTip("CO2-Kosten laut Rechnung des Versorgers. Leer: Berechnung mit dem gesetzlichen "
                                   "CO2-Preis, falls für das Jahr hinterlegt.")
        f2.addRow("CO2-Ausstoß kg (optional)", self.co2_kg)
        f2.addRow("CO2-Kosten laut Rechnung €", self.co2_kosten)
        f2.addRow("darin Steuern, Abgaben, Zölle € (optional)", self.steuern)
        self.co2_zeilen = f2
        pl.addLayout(f2)
        lay.addWidget(p)

        # 2. Heiznebenkosten
        p, pl = panel()
        pl.addWidget(label("2  Heiznebenkosten", "Abschnitt"))
        pl.addWidget(label("Nur Kosten, die nicht schon in den Betriebskosten stehen.", "Hinweis"))
        f = formular()
        self.neben = {}
        for n in NEBENKOSTEN:
            self.neben[n] = BetragFeld("")
            f.addRow(n + " €", self.neben[n])
        pl.addLayout(f)
        lay.addWidget(p)

        # 3. Verteilung und Warmwasser
        p, pl = panel()
        pl.addWidget(label("3  Verteilung und Warmwasser", "Abschnitt"))
        f = formular()
        self.messung = QComboBox()
        self.messung.addItem("Wärmemengenzähler je Einheit (kWh)", "wmz")
        self.messung.addItem("Keine Zähler: nach Fläche", "flaeche")
        self.messung.currentIndexChanged.connect(self._sichtbarkeit)
        self.verteilung = QComboBox()
        for v in VERTEILUNGEN:
            self.verteilung.addItem(f"{v} % Verbrauch / {100 - v} % Fläche", v)
        f.addRow("Erfassung", self.messung)
        f.addRow("Verteilung", self.verteilung)
        pl.addLayout(f)
        self.ww_aktiv = QCheckBox("Warmwasser wird über die Heizanlage erzeugt")
        self.ww_aktiv.toggled.connect(self._sichtbarkeit)
        pl.addWidget(self.ww_aktiv)
        self.ww_box = QWidget()
        fw = formular()
        fw.setContentsMargins(0, 0, 0, 0)
        self.ww_methode = QComboBox()
        self.ww_methode.addItem("Formel nach § 9 (aus der Warmwassermenge)", "formel")
        self.ww_methode.addItem("Wärmemengenzähler für Warmwasser", "wmz")
        self.ww_methode.currentIndexChanged.connect(self._sichtbarkeit)
        self.ww_kwh, self.ww_m3, self.ww_temp = _feld(), _feld("Summe der Wohnungszähler"), _feld("60")
        self.waerme_ges = _feld()
        self.waerme_ges.setToolTip("Bei Wärmepumpen: insgesamt erzeugte Wärme laut Wärmemengenzähler der Anlage.")
        fw.addRow("Ermittlung Warmwasseranteil", self.ww_methode)
        fw.addRow("Wärmemenge Warmwasser kWh", self.ww_kwh)
        fw.addRow("Warmwassermenge gesamt m³", self.ww_m3)
        fw.addRow("Warmwassertemperatur °C", self.ww_temp)
        fw.addRow("Erzeugte Wärme gesamt kWh", self.waerme_ges)
        self.fw = fw
        self.ww_box.setLayout(fw)
        pl.addWidget(self.ww_box)
        lay.addWidget(p)

        # 4. Ablesewerte
        p, pl = panel()
        pl.addWidget(label("4  Ablesewerte je Einheit", "Abschnitt"))
        pl.addWidget(label("Zählerstände zu Beginn und Ende des Zeitraums. Fehlt ein Wert, tragen Sie eine Schätzung "
                           "ein und setzen den Haken „geschätzt“.", "Hinweis"))
        self.ablesung = _tabelle(["Einheit", "Fläche m²", "Heizung alt", "Heizung neu", "geschätzt",
                                  "Warmwasser alt", "Warmwasser neu", "geschätzt"], 0)
        pl.addWidget(self.ablesung)
        lay.addWidget(p)

        # 5. Zwischenablesung
        self.zw_panel, pl = panel()
        pl.addWidget(label("5  Mieterwechsel", "Abschnitt"))
        pl.addWidget(label("Leer lassen: Heizung wird nach Gradtagszahlen, Warmwasser nach Monaten aufgeteilt "
                           "(§ 9b HeizKostenV). Bei einer Zwischenablesung den Verbrauch des Mieters eintragen.",
                           "Hinweis"))
        self.zwischen = _tabelle(["Einheit", "Mieter", "Zeitraum", "Verbrauch Heizung kWh", "Verbrauch Warmwasser m³"],
                                 1)
        pl.addWidget(self.zwischen)
        lay.addWidget(self.zw_panel)

        # 6. Ergebnis
        p, pl = panel()
        pl.addWidget(label("6  Ergebnis", "Abschnitt"))
        self.hinweise = label("", "Warnung")
        pl.addWidget(self.hinweise)
        self.kennzahlen = label("", "Hinweis")
        pl.addWidget(self.kennzahlen)
        self.ergebnis = _tabelle(["Einheit", "Nutzer", "Monate", "Kosten", "CO2-Anteil Vermieter", "Endbetrag"], 1)
        pl.addWidget(self.ergebnis)
        lay.addWidget(p)
        lay.addStretch(1)

    # ------------------------------------------------------------ laden
    def lade(self):
        aid = self.seite.aid
        if not aid:
            return
        abr = self.db.eins("SELECT * FROM abrechnungen WHERE id=?", aid)
        e = service.hk_eingaben(self.db, abr)
        self.traeger.setCurrentIndex(max(0, self.traeger.findData(e.get("energietraeger") or "Erdgas")))
        self.hi.setText(_txt(e.get("hi"), 2))
        self.anfang_menge.setText(_txt(e.get("anfang_menge")))
        self.anfang_betrag.setze(e.get("anfang_betrag"))
        self.ende_menge.setText(_txt(e.get("ende_menge")))
        self.posten.setRowCount(0)
        for po in e.get("posten") or []:
            self._posten_zeile(po)
        self.co2_kg.setText(_txt(e.get("co2_kg"), 0))
        self.co2_kosten.setze(e.get("co2_kosten"))
        self.steuern.setze(e.get("steuern"))
        for n, feld in self.neben.items():
            feld.setze((e.get("nebenkosten") or {}).get(n))
        self.messung.setCurrentIndex(max(0, self.messung.findData(e.get("messung") or "wmz")))
        self.verteilung.setCurrentIndex(max(0, self.verteilung.findData(int(e.get("verbrauchsanteil") or 70))))
        self.ww_aktiv.setChecked(bool(e.get("ww_aktiv")))
        self.ww_methode.setCurrentIndex(max(0, self.ww_methode.findData(e.get("ww_methode") or "formel")))
        self.ww_kwh.setText(_txt(e.get("ww_waerme_kwh"), 0))
        self.ww_m3.setText(_txt(e.get("ww_volumen_m3")))
        self.ww_temp.setText(_txt(e.get("ww_temp"), 0))
        self.waerme_ges.setText(_txt(e.get("waerme_gesamt_kwh"), 0))

        abl = e.get("ablesung") or {}
        self.ablesung.setRowCount(0)
        for x in self.db.einheiten(self.seite.objekt_id):
            fl = x["heizflaeche"] or (None if any(w in (x["art"] or "").lower() for w in UNBEHEIZT)
                                      else x["wohnflaeche"] or x["nutzflaeche"])
            if not fl:
                continue
            a = abl.get(str(x["id"])) or abl.get(x["id"]) or {}
            r = self.ablesung.rowCount()
            self.ablesung.insertRow(r)
            self.ablesung.setItem(r, 0, _it(x["bezeichnung"] or x["nr"], daten=x["id"]))
            self.ablesung.setItem(r, 1, _it(_txt(fl), rechts=True))
            self.ablesung.setItem(r, 2, _it(_txt(a.get("heiz_alt"), 0), True, True))
            self.ablesung.setItem(r, 3, _it(_txt(a.get("heiz_neu"), 0), True, True))
            self.ablesung.setItem(r, 4, _it(haken=bool(a.get("heiz_geschaetzt"))))
            self.ablesung.setItem(r, 5, _it(_txt(a.get("ww_alt")), True, True))
            self.ablesung.setItem(r, 6, _it(_txt(a.get("ww_neu")), True, True))
            self.ablesung.setItem(r, 7, _it(haken=bool(a.get("ww_geschaetzt"))))
        _hoehe(self.ablesung)

        zw = e.get("zwischen") or {}
        b, en = self.seite.zeitraum()
        self.zwischen.setRowCount(0)
        mieter = [m for m in self.db.mieter_von_objekt(self.seite.objekt_id)
                  if monate_belegt(b, en, parse_datum(m["einzug"]), parse_datum(m["auszug"]))]
        for m in mieter:
            mon = monate_belegt(b, en, parse_datum(m["einzug"]), parse_datum(m["auszug"]))
            andere = [x for x in mieter if x["einheit_id"] == m["einheit_id"] and x["id"] != m["id"]]
            if len(mon) == len(monate_belegt(b, en, None, None)) and not andere:
                continue  # ganzes Jahr, kein Wechsel
            z = zw.get(str(m["id"])) or zw.get(m["id"]) or {}
            r = self.zwischen.rowCount()
            self.zwischen.insertRow(r)
            self.zwischen.setItem(r, 0, _it(m["einheit"] or m["einheit_nr"]))
            self.zwischen.setItem(r, 1, _it(m["name"], daten=m["id"]))
            von = max(b, parse_datum(m["einzug"]) or b)
            bis = min(en, parse_datum(m["auszug"]) or en)
            self.zwischen.setItem(r, 2, _it(f"{fmt_datum(von)} – {fmt_datum(bis)}"))
            self.zwischen.setItem(r, 3, _it(_txt(z.get("heiz"), 0), True, True))
            self.zwischen.setItem(r, 4, _it(_txt(z.get("ww")), True, True))
        _hoehe(self.zwischen, 1)
        self.zw_panel.setVisible(self.zwischen.rowCount() > 0)
        self._traeger_geaendert()
        self._berechnen(e)

    def _posten_zeile(self, po):
        r = self.posten.rowCount()
        self.posten.insertRow(r)
        self.posten.setItem(r, 0, _it(fmt_datum(parse_datum(po.get("datum"))), True))
        self.posten.setItem(r, 1, _it(_txt(po.get("menge")), True, True))
        self.posten.setItem(r, 2, _it(betrag_text(po.get("betrag")), True, True))
        _hoehe(self.posten)

    def _posten_weg(self):
        r = self.posten.currentRow()
        if r >= 0:
            self.posten.removeRow(r)
            _hoehe(self.posten)

    def _traeger_geaendert(self):
        t = self.traeger.currentData()
        info = ENERGIETRAEGER[t]
        self.hi.setPlaceholderText(zahl_text(info["hi"], 1))
        self.hi.setEnabled(t not in ("Erdgas", "Wärmepumpe (Strom)"))
        self.bestand.setVisible(info["lager"])
        eh = info["einheit"]
        self.posten.setHorizontalHeaderLabels(["Datum", f"Menge in {eh}", "Betrag € (brutto)"])
        if info["lager"]:
            self.posten_titel.setText(f"Lieferungen im Zeitraum. Mengen in {eh}. Der Endbestand wird mit dem Preis "
                                      "der letzten Lieferungen bewertet.")
        elif t == "Erdgas":
            self.posten_titel.setText("Rechnungen des Gasversorgers. Menge in kWh wie auf der Rechnung (Brennwert).")
        else:
            self.posten_titel.setText("Stromrechnungen der Wärmepumpe. Menge in kWh.")
        self._sichtbarkeit()

    def _sichtbarkeit(self):
        self.verteilung.setEnabled(self.messung.currentData() == "wmz")
        self.ww_box.setVisible(self.ww_aktiv.isChecked())
        wmz = self.ww_methode.currentData() == "wmz"
        wp = self.traeger.currentData() == "Wärmepumpe (Strom)"
        for feld, sichtbar in ((self.ww_kwh, wmz), (self.ww_m3, not wmz), (self.ww_temp, not wmz),
                               (self.waerme_ges, wp)):
            feld.setVisible(sichtbar)
            self.fw.labelForField(feld).setVisible(sichtbar)
        for c in (5, 6, 7):
            self.ablesung.setColumnHidden(c, not self.ww_aktiv.isChecked())
        for c in (2, 3, 4):
            self.ablesung.setColumnHidden(c, self.messung.currentData() != "wmz")
        self.zwischen.setColumnHidden(3, self.messung.currentData() != "wmz")
        self.zwischen.setColumnHidden(4, not self.ww_aktiv.isChecked())

    # ------------------------------------------------------------ speichern
    def eingaben(self) -> dict:
        """Liest das Formular. Wirft ValueError bei ungültigen Zahlen."""
        posten = []
        for r in range(self.posten.rowCount()):
            txt = [(self.posten.item(r, c).text() if self.posten.item(r, c) else "") for c in range(3)]
            if not any(t.strip() for t in txt):
                continue
            dat = parse_datum(txt[0])
            if txt[0].strip() and not dat:
                raise ValueError(f"„{txt[0]}“ ist kein Datum (TT.MM.JJJJ).")
            posten.append({"datum": dat.isoformat() if dat else None, "menge": _zahl(txt[1]),
                           "betrag": _zahl(txt[2])})
        ablesung = {}
        for r in range(self.ablesung.rowCount()):
            eid = self.ablesung.item(r, 0).data(Qt.UserRole)
            ablesung[str(eid)] = {
                "heiz_alt": _zahl(self.ablesung.item(r, 2).text()), "heiz_neu": _zahl(self.ablesung.item(r, 3).text()),
                "heiz_geschaetzt": self.ablesung.item(r, 4).checkState() == Qt.Checked,
                "ww_alt": _zahl(self.ablesung.item(r, 5).text()), "ww_neu": _zahl(self.ablesung.item(r, 6).text()),
                "ww_geschaetzt": self.ablesung.item(r, 7).checkState() == Qt.Checked}
            a = ablesung[str(eid)]
            for alt, neu, name in (("heiz_alt", "heiz_neu", "Heizung"), ("ww_alt", "ww_neu", "Warmwasser")):
                if a[alt] is not None and a[neu] is not None and float(a[neu]) < float(a[alt]):
                    raise ValueError(f"{self.ablesung.item(r, 0).text()}: Zählerstand {name} neu ist kleiner als alt.")
        zwischen = {}
        for r in range(self.zwischen.rowCount()):
            mid = self.zwischen.item(r, 1).data(Qt.UserRole)
            h, w = _zahl(self.zwischen.item(r, 3).text()), _zahl(self.zwischen.item(r, 4).text())
            if h is not None or w is not None:
                zwischen[str(mid)] = {k: v for k, v in (("heiz", h), ("ww", w)) if v is not None}
        neben = {}
        for n, feld in self.neben.items():
            v = feld.wert()
            if v:
                neben[n] = str(v)
        e = {"energietraeger": self.traeger.currentData(), "hi": _zahl(self.hi.text()) if self.hi.isEnabled() else None,
             "anfang_menge": _zahl(self.anfang_menge.text()), "anfang_betrag": _zahl(self.anfang_betrag.text()),
             "ende_menge": _zahl(self.ende_menge.text()), "posten": posten, "nebenkosten": neben,
             "verbrauchsanteil": self.verteilung.currentData(), "messung": self.messung.currentData(),
             "ww_aktiv": self.ww_aktiv.isChecked(), "ww_methode": self.ww_methode.currentData(),
             "ww_waerme_kwh": _zahl(self.ww_kwh.text()), "ww_volumen_m3": _zahl(self.ww_m3.text()),
             "ww_temp": _zahl(self.ww_temp.text()) or "60", "waerme_gesamt_kwh": _zahl(self.waerme_ges.text()),
             "ablesung": ablesung, "zwischen": zwischen, "co2_kg": _zahl(self.co2_kg.text()),
             "co2_kosten": _zahl(self.co2_kosten.text()), "steuern": _zahl(self.steuern.text())}
        return e

    def speichern(self):
        if not self.seite.aid:
            return
        try:
            e = self.eingaben()
            abr = self.db.eins("SELECT * FROM abrechnungen WHERE id=?", self.seite.aid)
            service.hk_berechnen_fuer(self.db, abr, e)  # prüft z. B. Endbestand
        except ValueError as ex:
            return fehler(self, str(ex))
        self.db.setze_hk_eingaben(self.seite.aid, e)
        self._berechnen(e)
        self.seite.app.meldung("Heizkostenabrechnung gespeichert und berechnet.")

    def _berechnen(self, e):
        abr = self.db.eins("SELECT * FROM abrechnungen WHERE id=?", self.seite.aid)
        self.ergebnis.setRowCount(0)
        try:
            g = service.hk_berechnen_fuer(self.db, abr, e)
        except (ValueError, KeyError) as ex:
            self.hinweise.setText(f"• {ex}")
            self.hinweise.setVisible(True)
            self.kennzahlen.setText("")
            return
        self.hinweise.setText("\n".join(f"• {h}" for h in g.hinweise))
        self.hinweise.setVisible(bool(g.hinweise))
        w = g.werte
        teile = [f"Gesamtkosten {betrag_text(w['gesamt'])} €"]
        if w["anteil_ww"]:
            teile.append(f"davon Warmwasser {zahl_text(w['anteil_ww'] * 100, 1)} %")
        if w["co2_relevant"]:
            teile.append(f"CO2 {zahl_text(w['co2_kg_m2'], 1)} kg/m² → Vermieter {w['co2_vermieter_proz']} %")
        self.kennzahlen.setText(" · ".join(teile))
        einheiten = {x["id"]: x for x in self.db.einheiten(self.seite.objekt_id)}
        for r in g.ergebnisse:
            z = self.ergebnis.rowCount()
            self.ergebnis.insertRow(z)
            x = einheiten.get(r.einheit_id, {})
            self.ergebnis.setItem(z, 0, _it(x.get("bezeichnung") or x.get("nr") or ""))
            self.ergebnis.setItem(z, 1, _it(r.name))
            self.ergebnis.setItem(z, 2, _it(f"{r.monate}/{w['mg']}", rechts=True))
            self.ergebnis.setItem(z, 3, _it(betrag_text(r.kosten) + " €", rechts=True))
            self.ergebnis.setItem(z, 4, _it(betrag_text(r.co2_vermieter) + " €", rechts=True))
            self.ergebnis.setItem(z, 5, _it(betrag_text(r.endbetrag) + " €", rechts=True))
        _hoehe(self.ergebnis)
