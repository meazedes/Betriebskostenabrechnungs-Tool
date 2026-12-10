"""Aufteilen einer Sammel-Heizkostenabrechnung (z. B. ista, Techem) – vollständig lokal, ohne KI.

Vorgehen: Text jeder Seite auslesen und nach Nutzernummer bzw. Mietername durchsuchen.
Seiten ohne Treffer gehören zum zuletzt erkannten Nutzer (Folgeseiten). Das Ergebnis ist
nur ein Vorschlag und wird im Programm vom Anwender bestätigt.
"""
from __future__ import annotations

import re
from pathlib import Path

from pypdf import PdfReader, PdfWriter


def seitentexte(pfad) -> list[str]:
    return [(p.extract_text() or "") for p in PdfReader(pfad).pages]


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip().lower()


def vorschlag(texte: list[str], mieter: list[dict]) -> list[int | None]:
    """Je Seite die vorgeschlagene Mieter-ID (oder None).

    Name zählt mehr als Nutzernummer, damit bei Nutzerwechsel (gleiche Nummer, zwei Mieter)
    die richtige Person gewählt wird. Seiten ohne Treffer gelten als Folgeseiten.
    """
    muster = []
    for m in mieter:
        nr_pats = []
        nr = (m.get("nutzer_nr") or "").strip()
        if nr:
            nr_pats.append(re.compile(rf"(?<![\d]){re.escape(nr)}(?![\d])"))
            kurz = nr.lstrip("0")
            if nr.isdigit() and kurz and kurz != nr:
                nr_pats.append(re.compile(rf"(?:nutzer|nr|wohnung)[^\n\d]{{0,20}}0*{re.escape(kurz)}(?![\d])", re.I))
        name = _norm(m.get("name"))
        name_pat = re.compile(re.escape(name), re.I) if len(name) >= 4 else None
        muster.append((m["id"], nr_pats, name_pat))
    ergebnis, letzter = [], None
    for t in texte:
        tn = _norm(t)
        punkte = {}
        for mid, nr_pats, name_pat in muster:
            p = 0
            if any(x.search(t) or x.search(tn) for x in nr_pats):
                p += 1
            if name_pat and name_pat.search(tn):
                p += 2
            if p:
                punkte[mid] = p
        if not punkte:
            ergebnis.append(letzter)
            continue
        best = max(punkte.values())
        kandidaten = [mid for mid, p in punkte.items() if p == best]
        if len(kandidaten) == 1 and len(punkte) <= 2:
            letzter = kandidaten[0]
            ergebnis.append(letzter)
        else:
            letzter = None  # Übersichtsseite oder nicht eindeutig
            ergebnis.append(None)
    return ergebnis


def aufteilen(pfad, zuordnung: list[int | None], zielordner: Path, dateiname) -> dict[int, Path]:
    """Schreibt je Mieter-ID ein PDF mit den zugeordneten Seiten. dateiname(mid) -> str."""
    reader = PdfReader(pfad)
    seiten: dict[int, list[int]] = {}
    for i, mid in enumerate(zuordnung):
        if mid is not None:
            seiten.setdefault(mid, []).append(i)
    zielordner.mkdir(parents=True, exist_ok=True)
    out = {}
    for mid, idx in seiten.items():
        w = PdfWriter()
        for i in idx:
            w.add_page(reader.pages[i])
        ziel = zielordner / dateiname(mid)
        with open(ziel, "wb") as f:
            w.write(f)
        out[mid] = ziel
    return out
