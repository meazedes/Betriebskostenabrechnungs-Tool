"""Kleine Hilfsbausteine für Formulare."""
from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (QDateEdit, QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
                               QVBoxLayout, QWidget, QFormLayout)


def betrag_parse(text: str) -> Decimal | None:
    t = (text or "").replace("€", "").replace(" ", "").strip()
    if not t:
        return None
    import re
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", t):
        t = t.replace(".", "")  # Tausenderpunkte, z. B. 2.350
    try:
        return Decimal(t)
    except InvalidOperation:
        raise ValueError(f"„{text}“ ist kein gültiger Betrag.")


def betrag_text(x, leer="") -> str:
    if x is None or x == "":
        return leer
    x = Decimal(str(x)).quantize(Decimal("0.01"))
    return f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def zahl_text(x, stellen=2) -> str:
    if x is None or x == "":
        return ""
    s = f"{float(x):,.{stellen}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return s


class BetragFeld(QLineEdit):
    def __init__(self, platzhalter="0,00", parent=None):
        super().__init__(parent)
        self.setPlaceholderText(platzhalter)
        self.setAlignment(Qt.AlignRight)
        self.editingFinished.connect(self._format)

    def _format(self):
        try:
            v = betrag_parse(self.text())
            if v is not None:
                self.setText(betrag_text(v))
        except ValueError:
            pass

    def wert(self) -> Decimal | None:
        return betrag_parse(self.text())

    def setze(self, v):
        self.setText(betrag_text(v))


class MonatFeld(QDateEdit):
    """Eingabe Monat/Jahr. Speichert den Monatsersten (oder -letzten bei ende=True)."""

    def __init__(self, ende=False, parent=None):
        super().__init__(parent)
        self.ende = ende
        self.setDisplayFormat("MM.yyyy")
        self.setCalendarPopup(False)
        self.setDate(QDate.currentDate())

    def setze(self, iso: str | None):
        if iso:
            y, m, *_ = (int(x) for x in iso.split("-"))
            self.setDate(QDate(y, m, 1))

    def wert(self) -> str:
        d = self.date()
        if self.ende:
            return QDate(d.year(), d.month(), d.daysInMonth()).toString("yyyy-MM-dd")
        return QDate(d.year(), d.month(), 1).toString("yyyy-MM-dd")


def label(text, name=None):
    l = QLabel(text)
    if name:
        l.setObjectName(name)
    l.setWordWrap(True)
    return l


def knopf(text, art=None, klick=None):
    b = QPushButton(text)
    if art:
        b.setObjectName(art)
    if klick:
        b.clicked.connect(klick)
    b.setCursor(Qt.PointingHandCursor)
    return b


def panel():
    f = QFrame()
    f.setObjectName("Panel")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(20, 18, 20, 18)
    lay.setSpacing(10)
    return f, lay


def formular():
    f = QFormLayout()
    f.setLabelAlignment(Qt.AlignLeft)
    f.setHorizontalSpacing(16)
    f.setVerticalSpacing(8)
    f.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
    return f


def zeile(*widgets, stretch=True):
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(8)
    for x in widgets:
        h.addWidget(x)
    if stretch:
        h.addStretch(1)
    return w


def fehler(parent, text):
    QMessageBox.warning(parent, "Hinweis", text)


def frage(parent, text) -> bool:
    return QMessageBox.question(parent, "Bitte bestätigen", text) == QMessageBox.Yes


def heute() -> date:
    return date.today()
