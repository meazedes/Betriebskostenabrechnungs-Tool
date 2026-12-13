"""Einfache Vektorgrafiken für die Heizkostenabrechnung (reportlab.graphics).

Schlicht im Stockhausen-Design: eine Farbe (Königsblau) für die eigenen Werte, ein heller Ton für Vergleichswerte,
Werte stehen direkt an den Balken, Texte in Tiefblau/Grau.
"""
from __future__ import annotations

from reportlab.graphics.shapes import Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics

KOENIGSBLAU = colors.HexColor("#1A2A80")
HELLBLAU = colors.HexColor("#C9CEE8")
TIEFBLAU = colors.HexColor("#050E3C")
GRAU = colors.HexColor("#6B7280")
LINIE = colors.HexColor("#E3E5EA")
FLAECHE = colors.HexColor("#F2F3FA")

MONATE = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]


def _z(x, stellen=0):
    s = f"{float(x):,.{stellen}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def _text(d, x, y, t, groesse=7, farbe=TIEFBLAU, schrift="Poppins", anker="start"):
    d.add(String(x, y, t, fontName=schrift, fontSize=groesse, fillColor=farbe, textAnchor=anker))


def balken(zeilen: list[tuple[str, float, str, bool]], breite=170 * mm, zeilenhoehe=7 * mm) -> Drawing:
    """Waagerechte Balken. zeilen: (Beschriftung, Wert, Wert als Text, hervorgehoben)."""
    label_b = max(pdfmetrics.stringWidth(z[0], "Poppins", 7) for z in zeilen) + 4 * mm
    wert_b = max(pdfmetrics.stringWidth(z[2], "Poppins-Medium", 7) for z in zeilen) + 3 * mm
    plot = breite - label_b - wert_b
    hoehe = zeilenhoehe * len(zeilen)
    d = Drawing(breite, hoehe)
    maxi = max((z[1] for z in zeilen), default=0) or 1
    for i, (txt, wert, wtxt, hervor) in enumerate(zeilen):
        y = hoehe - (i + 1) * zeilenhoehe
        bh = zeilenhoehe * 0.58
        by = y + (zeilenhoehe - bh) / 2
        _text(d, 0, by + bh / 2 - 2.4, txt, 7, TIEFBLAU)
        lang = max(plot * wert / maxi, 0.6)
        d.add(Rect(label_b, by, lang, bh, rx=1.2, ry=1.2, fillColor=KOENIGSBLAU if hervor else HELLBLAU,
                   strokeColor=None))
        _text(d, label_b + lang + 2 * mm, by + bh / 2 - 2.4, wtxt, 7, TIEFBLAU, "Poppins-Medium")
    d.add(Line(label_b, 0, label_b, hoehe, strokeColor=LINIE, strokeWidth=0.6))
    return d


def gradtage(promille: dict, eigene: set[int], breite=170 * mm, hoehe=38 * mm) -> Drawing:
    """Säulen der Gradtagszahlen je Monat (Promille), eigene Monate hervorgehoben."""
    d = Drawing(breite, hoehe)
    unten, oben = 9 * mm, 5 * mm
    plot_h = hoehe - unten - oben
    spalte = breite / 12
    maxi = max(promille.values())
    for m in range(1, 13):
        w = promille[m]
        x = (m - 1) * spalte
        bh = plot_h * w / maxi
        bb = spalte * 0.62
        d.add(Rect(x + (spalte - bb) / 2, unten, bb, bh, rx=1.2, ry=1.2,
                   fillColor=KOENIGSBLAU if m in eigene else HELLBLAU, strokeColor=None))
        _text(d, x + spalte / 2, unten + bh + 1.2 * mm, _z(w, 0 if float(w).is_integer() else 1), 6.5,
              TIEFBLAU, "Poppins-Medium", "middle")
        _text(d, x + spalte / 2, unten - 4 * mm, MONATE[m - 1], 6.5, GRAU, "Poppins", "middle")
    d.add(Line(0, unten, breite, unten, strokeColor=LINIE, strokeWidth=0.6))
    return d


def co2_stufen(stufen: list[tuple[float, int]], kg_m2: float, breite=170 * mm, hoehe=17 * mm) -> Drawing:
    """Stufenleiste des CO2KostAufG, die zutreffende Stufe hervorgehoben."""
    st = sorted(stufen)
    d = Drawing(breite, hoehe)
    n = len(st)
    feld = breite / n
    aktiv = max(i for i, (ab, _) in enumerate(st) if kg_m2 >= ab)
    for i, (ab, proz) in enumerate(st):
        x = i * feld
        an = i == aktiv
        d.add(Rect(x + 0.6, 6 * mm, feld - 1.2, 7 * mm, rx=1.2, ry=1.2, fillColor=KOENIGSBLAU if an else FLAECHE,
                   strokeColor=None))
        _text(d, x + feld / 2, 8.6 * mm, f"{proz} %", 7, colors.white if an else TIEFBLAU, "Poppins-Medium", "middle")
        bis = f"< {st[i + 1][0]}" if i + 1 < n else f"≥ {ab}"
        von = f"{ab}–{st[i + 1][0]}" if 0 < i < n - 1 else bis
        _text(d, x + feld / 2, 2.2 * mm, von, 6, TIEFBLAU if an else GRAU, "Poppins", "middle")
    _text(d, 0, 14.8 * mm, "kg CO2 je m² und Jahr (unten) und Anteil des Vermieters (oben)", 6, GRAU)
    return d
