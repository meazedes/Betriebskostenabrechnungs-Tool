"""Rechenkern der Betriebskostenabrechnung. Reine Funktionen ohne GUI, gut testbar.

Grundsätze:
- Verteilung nach Umlageschlüssel auf die beteiligten Einheiten (Standard: Fläche, § 556a BGB).
- Innerhalb einer Einheit monatsgenau zeitanteilig auf die Mietverhältnisse
  (kleinste Einheit ist der Monat; Einzug/Auszug werden als Monat erfasst).
- Nicht vermietete Monate (Leerstand) trägt der Eigentümer.
- Heizkosten kommen als Endbetrag je Mietverhältnis aus der Abrechnung des Dienstleisters
  (die Verteilung nach HeizkostenV erfolgt dort).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from .katalog import SCHLUESSEL

CENT = Decimal("0.01")


def d(x) -> Decimal:
    if x is None or x == "":
        return Decimal(0)
    return x if isinstance(x, Decimal) else Decimal(str(x))


def runde(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


def monatsindex(t: date) -> int:
    return t.year * 12 + t.month - 1


def monate_im_zeitraum(beginn: date, ende: date) -> list[int]:
    return list(range(monatsindex(beginn), monatsindex(ende) + 1))


def monate_belegt(beginn: date, ende: date, einzug: date | None, auszug: date | None) -> list[int]:
    """Monate des Zeitraums, in denen das Mietverhältnis bestand (Einzugs- und Auszugsmonat zählen voll)."""
    lo = monatsindex(einzug) if einzug else -1
    hi = monatsindex(auszug) if auszug else 10 ** 9
    return [m for m in monate_im_zeitraum(beginn, ende) if lo <= m <= hi]


@dataclass
class Einheit:
    id: int
    bezeichnung: str
    wohnflaeche: float | None = None
    nutzflaeche: float | None = None
    mea: float | None = None

    @property
    def flaeche(self) -> Decimal:
        return d(self.wohnflaeche) if self.wohnflaeche else d(self.nutzflaeche)


@dataclass
class Mietverhaeltnis:
    id: int
    einheit_id: int
    name: str
    einzug: date | None = None
    auszug: date | None = None
    personen: float = 1
    vz_bk: Decimal | None = None  # geleistete Vorauszahlungen Betriebskosten im Zeitraum
    vz_hk: Decimal | None = None  # geleistete Vorauszahlungen Heizkosten im Zeitraum
    heizkosten: Decimal | None = None  # Endbetrag lt. Heizkostenabrechnung


@dataclass
class Kostenposition:
    id: int
    bezeichnung: str
    betrag: Decimal
    schluessel: str = "flaeche"
    einheiten: set[int] | None = None  # None = alle Einheiten
    werte: dict[int, Decimal] = field(default_factory=dict)  # Mietverhältnis-ID -> Verbrauch/€
    haushaltsnah: Decimal = Decimal(0)  # davon Lohnanteil § 35a EStG
    kostenart: str = ""
    # Sondereigentum: Werte laut Hausgeldabrechnung der WEG (Schlüssel "weg")
    weg_einheit: str = ""                 # z. B. MEA, m², Einh.
    weg_gesamt: Decimal | None = None     # Summe der Verteilgröße der WEG
    weg_anteil: Decimal | None = None     # Anteil der Wohnung
    weg_betrag: Decimal | None = None     # Betrag der Wohnung laut Hausgeldabrechnung (1:1)

    def objektkosten(self) -> Decimal:
        """Auf das Objekt (Sondereigentum) entfallender Betrag."""
        if self.schluessel == "weg":
            if self.weg_betrag is not None:
                return d(self.weg_betrag)
            if self.weg_gesamt and self.weg_anteil is not None:
                return d(self.betrag) * d(self.weg_anteil) / d(self.weg_gesamt)
        return d(self.betrag)


@dataclass
class Zeile:
    kosten_id: int
    bezeichnung: str
    gesamtbetrag: Decimal
    schluessel: str
    basis_gesamt: Decimal
    basis_anteil: Decimal
    monate: int
    monate_gesamt: int
    betrag: Decimal
    haushaltsnah: Decimal = Decimal(0)
    einheit: str = ""  # abweichende Einheit der Verteilgröße (Sondereigentum)

    @property
    def schluessel_text(self) -> str:
        return SCHLUESSEL.get(self.schluessel, (self.schluessel, ""))[0]


@dataclass
class Ergebnis:
    mv: Mietverhaeltnis
    zeilen: list[Zeile]
    monate: int
    monate_gesamt: int

    @property
    def summe_bk(self) -> Decimal:
        return sum((z.betrag for z in self.zeilen), Decimal(0))

    @property
    def summe_hk(self) -> Decimal:
        return runde(d(self.mv.heizkosten))

    @property
    def summe_kosten(self) -> Decimal:
        return self.summe_bk + self.summe_hk

    @property
    def summe_vz(self) -> Decimal:
        return runde(d(self.mv.vz_bk) + d(self.mv.vz_hk))

    @property
    def saldo(self) -> Decimal:
        """> 0 Nachzahlung, < 0 Guthaben."""
        return self.summe_kosten - self.summe_vz

    @property
    def summe_haushaltsnah(self) -> Decimal:
        return sum((z.haushaltsnah for z in self.zeilen), Decimal(0))


def vorauszahlungen(beginn: date, ende: date, einzug: date | None, auszug: date | None,
                    staffel: list[tuple[date, Decimal]]) -> Decimal:
    """Summe der monatlichen Vorauszahlungen für die belegten Monate.

    staffel: (gültig ab, Monatsbetrag), z. B. [(01.01.1900, 150), (01.07.2025, 170)].
    """
    if not staffel:
        return Decimal(0)
    staffel = sorted(staffel, key=lambda s: s[0])
    summe = Decimal(0)
    for m in monate_belegt(beginn, ende, einzug, auszug):
        betrag = Decimal(0)
        for ab, wert in staffel:
            if monatsindex(ab) <= m:
                betrag = d(wert)
        summe += betrag
    return runde(summe)


def _basis(schluessel: str, e: Einheit) -> Decimal:
    if schluessel == "flaeche":
        return e.flaeche
    if schluessel == "mea":
        return d(e.mea)
    if schluessel == "einheiten":
        return Decimal(1)
    raise ValueError(schluessel)


def berechne(beginn: date, ende: date, einheiten: list[Einheit], mvs: list[Mietverhaeltnis],
             kosten: list[Kostenposition]) -> tuple[list[Ergebnis], dict[int, Decimal], list[str]]:
    """Liefert (Ergebnisse je Mietverhältnis, Leerstandskosten je Einheit, Hinweise)."""
    mg = len(monate_im_zeitraum(beginn, ende))
    hinweise: list[str] = []
    belegt = {m.id: monate_belegt(beginn, ende, m.einzug, m.auszug) for m in mvs}
    mon = {k: len(v) for k, v in belegt.items()}
    aktive = [m for m in mvs if mon[m.id] > 0]
    ergebnisse = {m.id: Ergebnis(m, [], mon[m.id], mg) for m in aktive}
    leerstand: dict[int, Decimal] = {e.id: Decimal(0) for e in einheiten}

    # Überschneidungen innerhalb einer Einheit melden
    for e in einheiten:
        monate: dict[int, str] = {}
        for m in aktive:
            if m.einheit_id != e.id:
                continue
            for x in belegt[m.id]:
                if x in monate:
                    hinweise.append(f"{e.bezeichnung}: Mietzeiten von {monate[x]} und {m.name} überschneiden sich.")
                    break
                monate[x] = m.name

    for k in kosten:
        teil_e = [e for e in einheiten if k.einheiten is None or e.id in k.einheiten]
        teil_ids = {e.id for e in teil_e}
        teil_mv = [m for m in aktive if m.einheit_id in teil_ids]
        betrag = d(k.betrag)
        hn_quote = (d(k.haushaltsnah) / betrag) if betrag else Decimal(0)

        def zeile(m, basis_gesamt, basis_anteil, wert):
            w = runde(wert)
            ergebnisse[m.id].zeilen.append(Zeile(
                k.id, k.bezeichnung, betrag, k.schluessel, basis_gesamt, basis_anteil,
                mon[m.id], mg, w, runde(w * hn_quote)))

        if k.schluessel in ("flaeche", "mea", "einheiten"):
            basen = {e.id: _basis(k.schluessel, e) for e in teil_e}
            gesamt = sum(basen.values(), Decimal(0))
            if gesamt == 0:
                hinweise.append(f"„{k.bezeichnung}“: Summe der Verteilergrundlage ist 0. Nicht verteilt.")
                continue
            for e in teil_e:
                e_kosten = betrag * basen[e.id] / gesamt
                vermietet = Decimal(0)
                for m in teil_mv:
                    if m.einheit_id != e.id:
                        continue
                    anteil = e_kosten * mon[m.id] / mg
                    vermietet += anteil
                    zeile(m, gesamt, basen[e.id], anteil)
                leerstand[e.id] += e_kosten - vermietet
        elif k.schluessel == "personen":
            pm = {m.id: d(m.personen) * mon[m.id] for m in teil_mv}
            gesamt = sum(pm.values(), Decimal(0))
            if gesamt == 0:
                hinweise.append(f"„{k.bezeichnung}“: keine Personen erfasst. Nicht verteilt.")
                continue
            for m in teil_mv:
                zeile(m, gesamt / mg, d(m.personen), betrag * pm[m.id] / gesamt)
        elif k.schluessel == "verbrauch":
            gesamt = sum((d(k.werte.get(m.id)) for m in teil_mv), Decimal(0))
            if gesamt == 0:
                hinweise.append(f"„{k.bezeichnung}“: keine Verbrauchswerte erfasst. Nicht verteilt.")
                continue
            for m in teil_mv:
                v = d(k.werte.get(m.id))
                zeile(m, gesamt, v, betrag * v / gesamt)
        elif k.schluessel in ("weg", "objekt"):
            # Sondereigentum: Anteil der Wohnung laut Hausgeldabrechnung bzw. eigener Betrag,
            # monatsweise auf die Mieter des Objekts, Rest (Leerstand) trägt der Eigentümer
            obj = k.objektkosten()
            vermietet = Decimal(0)
            for m in teil_mv:
                anteil = obj * mon[m.id] / mg
                vermietet += anteil
                w = runde(anteil)
                ergebnisse[m.id].zeilen.append(Zeile(
                    k.id, k.bezeichnung, betrag if k.schluessel == "weg" else obj, k.schluessel,
                    d(k.weg_gesamt), d(k.weg_anteil), mon[m.id], mg, w,
                    runde(w * (d(k.haushaltsnah) / obj if obj else Decimal(0))), k.weg_einheit))
            if teil_e:
                leerstand[teil_e[0].id] += obj - vermietet
        elif k.schluessel == "direkt":
            summe = sum((d(k.werte.get(m.id)) for m in teil_mv), Decimal(0))
            if summe != betrag:
                hinweise.append(f"„{k.bezeichnung}“: Direktbeträge ({summe:.2f} €) weichen vom "
                                f"Gesamtbetrag ({betrag:.2f} €) ab. Die Differenz trägt der Eigentümer.")
            for m in teil_mv:
                v = d(k.werte.get(m.id))
                zeile(m, betrag, v, v)
        else:
            hinweise.append(f"Unbekannter Schlüssel {k.schluessel}")

    for e in einheiten:
        leerstand[e.id] = runde(leerstand[e.id])
    return list(ergebnisse.values()), leerstand, hinweise
