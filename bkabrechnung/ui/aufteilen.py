"""Dialog zum Aufteilen der Sammel-Heizkostenabrechnung. Vorschlag automatisch, Kontrolle durch den Anwender."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QScrollArea,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QHeaderView, QAbstractItemView)

from .. import heizpdf
from .hilfen import label


class AufteilenDialog(QDialog):
    def __init__(self, parent, pfad: str, mieter: list[dict]):
        super().__init__(parent)
        self.setWindowTitle("Sammel-PDF aufteilen")
        self.resize(1200, 780)
        self.pfad, self.mieter = pfad, mieter
        self.texte = heizpdf.seitentexte(pfad)
        vorschlag = heizpdf.vorschlag(self.texte, mieter)
        erkannt = sum(1 for v in vorschlag if v)

        lay = QVBoxLayout(self)
        lay.addWidget(label("Seiten den Mietern zuordnen", "Abschnitt"))
        ohne_text = sum(1 for t in self.texte if not t.strip())
        hinweis = (f"{len(self.texte)} Seiten, {erkannt} automatisch zugeordnet über Nutzernummer oder Name. "
                   "Bitte prüfen und fehlende Seiten auswählen. Übersichtsseiten bleiben „nicht zuordnen“.")
        if ohne_text:
            hinweis += f" {ohne_text} Seiten enthalten keinen lesbaren Text (Scan) und müssen von Hand zugeordnet werden."
        lay.addWidget(label(hinweis, "Hinweis"))
        h = QHBoxLayout()
        lay.addLayout(h, 1)
        self.t = QTableWidget(len(self.texte), 3)
        self.t.setHorizontalHeaderLabels(["Seite", "Mieter", "Textauszug"])
        self.t.verticalHeader().setVisible(False)
        self.t.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.t.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.t.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.t.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.t.verticalHeader().setDefaultSectionSize(36)
        self.combos = []
        for i, (txt, mid) in enumerate(zip(self.texte, vorschlag)):
            it = QTableWidgetItem(str(i + 1))
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            self.t.setItem(i, 0, it)
            cb = QComboBox()
            cb.addItem("nicht zuordnen", None)
            for m in mieter:
                cb.addItem(f"{m['einheit'] or m['einheit_nr']} · {m['name']}", m["id"])
            cb.setCurrentIndex(max(0, cb.findData(mid)))
            self.t.setCellWidget(i, 1, cb)
            self.combos.append(cb)
            auszug = " ".join(txt.split())[:140] or "(kein Text erkannt)"
            it = QTableWidgetItem(auszug)
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            self.t.setItem(i, 2, it)
        self.t.currentCellChanged.connect(lambda r, *_: self._vorschau(r))
        h.addWidget(self.t, 3)
        self.bild = QLabel("Seite anklicken für Vorschau")
        self.bild.setAlignment(Qt.AlignCenter)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.bild)
        scroll.setMinimumWidth(440)
        h.addWidget(scroll, 2)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Aufteilen und zuordnen")
        bb.button(QDialogButtonBox.Ok).setObjectName("Primaer")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        if self.texte:
            self.t.selectRow(0)

    def _vorschau(self, seite):
        try:
            import pypdfium2 as pdfium
            doc = pdfium.PdfDocument(self.pfad)
            bild = doc[seite].render(scale=0.9).to_pil().convert("RGB")
            q = QImage(bild.tobytes(), bild.width, bild.height, bild.width * 3, QImage.Format_RGB888)
            self.bild.setPixmap(QPixmap.fromImage(q.copy()))
        except Exception:
            self.bild.setText("Vorschau nicht verfügbar")

    def zuordnung(self):
        return [cb.currentData() for cb in self.combos]
