"""Adresshilfe für das Objekt.

Offline: mitgelieferte Liste der deutschen Postleitzahlen (GeoNames, CC BY 4.0) ergänzt Ort zu PLZ und umgekehrt.
Online (abschaltbar in den Einstellungen): Straßensuche über Photon/OpenStreetMap. Gesendet wird nur die
eingegebene Objektadresse, niemals Mieter- oder Abrechnungsdaten.
"""
from __future__ import annotations

import json
from functools import lru_cache

from PySide6.QtCore import QStringListModel, Qt, QTimer, QUrl, QUrlQuery
from PySide6.QtWidgets import QCompleter

from .. import ressource

PHOTON = "https://photon.komoot.io/api/"
ONLINE = {"an": True}  # wird beim Start aus den Einstellungen gesetzt


@lru_cache(maxsize=1)
def plz_daten() -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    plz_ort: dict[str, list[str]] = {}
    ort_plz: dict[str, list[str]] = {}
    datei = ressource.pfad("plz_de.tsv")
    if not datei.exists():
        return plz_ort, ort_plz
    for zeile in datei.read_text(encoding="utf-8").splitlines():
        teile = zeile.split("\t")
        if len(teile) < 2:
            continue
        plz, ort = teile[0], teile[1]
        plz_ort.setdefault(plz, [])
        if ort not in plz_ort[plz]:
            plz_ort[plz].append(ort)
        ort_plz.setdefault(ort.lower(), [])
        if plz not in ort_plz[ort.lower()]:
            ort_plz[ort.lower()].append(plz)
    return plz_ort, ort_plz


class _Helfer:
    def __init__(self, strasse, hausnr, plz, ort, hinweis):
        self.strasse, self.hausnr, self.plz, self.ort, self.hinweis = strasse, hausnr, plz, ort, hinweis
        self.treffer: list[dict] = []
        self.modell = QStringListModel()
        hinweis.setVisible(False)
        self.completer = QCompleter(self.modell, strasse)
        self.completer.setCaseSensitivity(Qt.CaseInsensitive)
        self.completer.setFilterMode(Qt.MatchContains)
        self.completer.setCompletionMode(QCompleter.UnfilteredPopupCompletion)
        self.completer.activated[str].connect(self._gewaehlt)
        strasse.setCompleter(self.completer)
        self.timer = QTimer(strasse)
        self.timer.setSingleShot(True)
        self.timer.setInterval(450)
        self.timer.timeout.connect(self._suche)
        self.netz = None
        for w in (strasse, hausnr):
            w.textEdited.connect(lambda _=None: self.timer.start())
        plz.editingFinished.connect(self._plz_fertig)
        ort.editingFinished.connect(self._ort_fertig)
        ort_modell = QStringListModel(sorted({o for orte in plz_daten()[0].values() for o in orte}))
        oc = QCompleter(ort_modell, ort)
        oc.setCaseSensitivity(Qt.CaseInsensitive)
        oc.setFilterMode(Qt.MatchStartsWith)
        ort.setCompleter(oc)

    def _hinweis(self, text):
        self.hinweis.setText(text)
        self.hinweis.setVisible(bool(text))

    # --- offline
    def _plz_fertig(self):
        plz_ort, _ = plz_daten()
        p = self.plz.text().strip()
        if len(p) == 5 and p in plz_ort:
            orte = plz_ort[p]
            if self.ort.text().strip() not in orte:
                self.ort.setText(orte[0])
            self._hinweis("" if len(orte) == 1 else "Mehrere Orte zu dieser PLZ: " + ", ".join(orte[:6]))
        elif len(p) == 5 and plz_ort:
            self._hinweis("Diese PLZ ist nicht bekannt. Bitte prüfen.")

    def _ort_fertig(self):
        _, ort_plz = plz_daten()
        o = self.ort.text().strip().lower()
        if o in ort_plz and not self.plz.text().strip():
            plz = ort_plz[o]
            if len(plz) == 1:
                self.plz.setText(plz[0])
            else:
                self._hinweis(f"{len(plz)} Postleitzahlen für diesen Ort. Bitte PLZ eintragen "
                                     "oder die Straße suchen lassen.")

    # --- online
    def _suche(self):
        if not ONLINE["an"]:
            return
        text = " ".join(x for x in (self.strasse.text(), self.hausnr.text(), self.plz.text(), self.ort.text())
                        if x.strip())
        if len(self.strasse.text().strip()) < 4:
            return
        from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest
        if self.netz is None:
            self.netz = QNetworkAccessManager(self.strasse)
        url = QUrl(PHOTON)
        q = QUrlQuery()
        q.addQueryItem("q", text)
        q.addQueryItem("lang", "de")
        q.addQueryItem("limit", "8")
        q.addQueryItem("bbox", "5.8,47.2,15.1,55.1")  # Deutschland
        url.setQuery(q)
        req = QNetworkRequest(url)
        req.setRawHeader(b"User-Agent", b"Betriebskostenabrechnung/0.2 (Desktop)")
        req.setTransferTimeout(5000)
        antwort = self.netz.get(req)
        antwort.finished.connect(lambda: self._antwort(antwort))

    def _antwort(self, antwort):
        try:
            if antwort.error():
                self._hinweis("Adresssuche gerade nicht erreichbar. Eingabe bleibt wie getippt.")
                return
            daten = json.loads(bytes(antwort.readAll()).decode("utf-8"))
        except Exception:
            return
        finally:
            antwort.deleteLater()
        self.treffer = []
        texte = []
        for f in daten.get("features", []):
            p = f.get("properties", {})
            if p.get("countrycode") not in (None, "DE"):
                continue
            strasse = p.get("street") or (p.get("name") if p.get("osm_key") == "highway" else None)
            if not strasse or not p.get("postcode"):
                continue
            ort = p.get("city") or p.get("town") or p.get("village") or p.get("locality") or ""
            eintrag = {"strasse": strasse, "hausnr": p.get("housenumber") or "", "plz": p.get("postcode"), "ort": ort}
            t = f"{strasse} {eintrag['hausnr']}".strip() + f", {eintrag['plz']} {ort}"
            if t not in texte:
                texte.append(t)
                self.treffer.append(eintrag)
        self.modell.setStringList(texte)
        if texte and self.strasse.hasFocus():
            self.completer.complete()

    def _gewaehlt(self, text):
        for t in self.treffer:
            if f"{t['strasse']} {t['hausnr']}".strip() + f", {t['plz']} {t['ort']}" == text:
                QTimer.singleShot(0, lambda t=t: self._uebernehmen(t))
                return

    def _uebernehmen(self, t):
        self.strasse.setText(t["strasse"])
        if t["hausnr"]:
            self.hausnr.setText(t["hausnr"])
        self.plz.setText(t["plz"])
        self.ort.setText(t["ort"])
        self._hinweis("Adresse übernommen.")


def verbinde(strasse, hausnr, plz, ort, hinweis):
    strasse._adresshelfer = _Helfer(strasse, hausnr, plz, ort, hinweis)
