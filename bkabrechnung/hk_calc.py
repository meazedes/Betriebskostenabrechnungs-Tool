"""Heizkostenabrechnung nach der Heizkostenverordnung (HeizKostenV) und dem CO2KostAufG.

Reiner Rechenkern ohne Oberfläche. Grundsätze:
- Energiekosten: Rechnungen (Gas, Strom) oder Bestandsrechnung bei lagerfähigen Brennstoffen
  (Anfangsbestand + Zukäufe − Endbestand, Endbestand nach FIFO zum Preis der letzten Zukäufe bewertet).
- Heiznebenkosten nach § 7 Abs. 2 und § 8 Abs. 2 werden mit den Brennstoffkosten verteilt.
- Warmwasseranteil bei verbundenen Anlagen nach § 9: gemessene Wärmemenge oder Ersatzformel
  Q = 2,5 kWh/(m³·K) · V · (tw − 10 °C); bei Heizkesseln B = Q / Hi (bei Erdgas mit Brennwert-Abrechnung · 1,11).
- Verteilung §§ 7, 8: 50–70 % nach Verbrauch, Rest nach Fläche (Standard 70/30).
- Ohne Verbrauchserfassung: Verteilung vollständig nach Fläche.
- Nutzerwechsel § 9b: Grundkosten monatsweise, Verbrauchskosten Heizung nach Gradtagszahlen,
  Warmwasser monatsweise; Zwischenablesewerte haben Vorrang.
- Schätzung § 9a: geschätzte Werte werden gekennzeichnet.
- CO2-Kosten: Stufenmodell nach CO2KostAufG (Wohngebäude), Tabelle austauschbar.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from .calc import d, monate_belegt, monate_im_zeitraum, runde
from .service import zahl

# Energieträger: Mengeneinheit, Heizwert Hi in kWh je Einheit (§ 9 Abs. 3), lagerfähig, CO2-Faktor kg/kWh (Hi)
ENERGIETRAEGER = {
    "Erdgas": {"einheit": "kWh", "hi": 1.0, "lager": False, "co2": 0.201, "brennwert_faktor": 1.11},
    "Flüssiggas": {"einheit": "kg", "hi": 13.0, "lager": True, "co2": 0.239, "brennwert_faktor": 1.0},
    "Heizöl": {"einheit": "l", "hi": 10.0, "lager": True, "co2": 0.266, "brennwert_faktor": 1.0},
    "Pellets": {"einheit": "kg", "hi": 4.9, "lager": True, "co2": 0.0, "brennwert_faktor": 1.0},
    "Wärmepumpe (Strom)": {"einheit": "kWh", "hi": 1.0, "lager": False, "co2": 0.0, "brennwert_faktor": 1.0},
}
KESSEL = {"Erdgas", "Flüssiggas", "Heizöl", "Pellets"}

NEBENKOSTEN = ["Betriebsstrom", "Wartung und Einstellung", "Schornsteinfeger / Emissionsmessung",
               "Reinigung der Anlage", "Gerätemiete Messgeräte", "Ablesung und Abrechnung", "Eichkosten",
               "Sonstiges"]

# Gradtagszahlen in Promille je Monat (VDI 2067), Summe 1000
GRADTAGE = {1: 170, 2: 150, 3: 130, 4: 80, 5: 40, 6: 40 / 3, 7: 40 / 3, 8: 40 / 3, 9: 30, 10: 80, 11: 120, 12: 160}

# CO2KostAufG, Anlage (Wohngebäude): (ab kg CO2 je m² und Jahr, Anteil Vermieter in %)
CO2_STUFEN = [(0, 0), (12, 10), (17, 20), (22, 30), (27, 40), (32, 50), (37, 60), (42, 70), (47, 80), (52, 95)]
# CO2-Preis nach BEHG in € je Tonne (nur Ersatzwert, wenn die Rechnung keine CO2-Kosten ausweist)
CO2_PREIS = {2021: 25, 2022: 30, 2023: 30, 2024: 45, 2025: 55}

VERTEILUNGEN = [70, 60, 50]
UNBEHEIZT = ("garage", "stellplatz", "keller", "lager")  # Verbrauchsanteil in %


def vermieter_anteil_co2(kg_je_m2: Decimal, stufen=CO2_STUFEN) -> int:
    anteil = 0
    for ab, v in sorted(stufen):
        if kg_je_m2 >= Decimal(str(ab)):
            anteil = v
    return anteil


def bestandsrechnung(anfang_menge, anfang_betrag, zukaeufe: list[dict], ende_menge):
    """FIFO: liefert (Verbrauchsmenge, Verbrauchskosten, Wert Endbestand)."""
    schichten = []
    if d(anfang_menge) > 0:
        schichten.append((d(anfang_menge), d(anfang_betrag)))
    for z in sorted(zukaeufe, key=lambda z: str(z.get("datum") or "")):
        if d(z.get("menge")) > 0:
            schichten.append((d(z["menge"]), d(z.get("betrag"))))
    gesamt_menge = sum((s[0] for s in schichten), Decimal(0))
    gesamt_wert = sum((s[1] for s in schichten), Decimal(0))
    rest, wert_ende = d(ende_menge), Decimal(0)
    if rest > gesamt_menge:
        raise ValueError("Der Endbestand ist größer als Anfangsbestand und Zukäufe zusammen.")
    for menge, betrag in reversed(schichten):  # Endbestand stammt aus den letzten Zukäufen
        teil = min(rest, menge)
        wert_ende += betrag * teil / menge
        rest -= teil
        if rest <= 0:
            break
    return gesamt_menge - d(ende_menge), runde(gesamt_wert - wert_ende), runde(wert_ende)


@dataclass
class HkNutzer:
    """Ein Mietverhältnis (oder Leerstand, mieter_id None) in einer Einheit."""
    mieter_id: int | None
    einheit_id: int
    name: str
    monate: list[int]


@dataclass
class HkZeile:
    text: str
    basis: str
    betrag: Decimal


@dataclass
class HkErgebnis:
    mieter_id: int | None
    einheit_id: int
    name: str
    monate: int
    zeilen: list[HkZeile] = field(default_factory=list)
    kosten: Decimal = Decimal(0)          # vor CO2-Entlastung
    co2_anteil: Decimal = Decimal(0)      # auf den Nutzer entfallende CO2-Kosten
    co2_vermieter: Decimal = Decimal(0)   # davon trägt der Vermieter
    verbrauch_heiz: Decimal = Decimal(0)  # kWh
    verbrauch_ww: Decimal = Decimal(0)    # m³
    flaeche: Decimal = Decimal(0)
    kalendermonate: list[int] = field(default_factory=list)  # 1..12

    @property
    def endbetrag(self) -> Decimal:
        return runde(self.kosten - self.co2_vermieter)


@dataclass
class HkGesamt:
    ergebnisse: list[HkErgebnis]
    hinweise: list[str]
    werte: dict  # Kennzahlen für die Abrechnung


def berechne_hk(beginn: date, ende: date, einheiten: list[dict], mieter: list[dict], e: dict) -> HkGesamt:
    """einheiten: dicts mit id, bezeichnung, wohnflaeche, nutzflaeche, heizflaeche.
    mieter: dicts mit id, einheit_id, name, einzug (date|None), auszug (date|None).
    e: Eingaben der Heizkostenabrechnung (siehe ui/heizkosten_eingabe.py)."""
    hinweise: list[str] = []
    w: dict = {}
    traeger = e.get("energietraeger") or "Erdgas"
    info = ENERGIETRAEGER[traeger]
    hi = d(e.get("hi") or info["hi"])
    w.update(traeger=traeger, einheit=info["einheit"], hi=hi)

    # 1. Brennstoff- bzw. Energiekosten
    posten = e.get("posten") or []
    if info["lager"]:
        menge, kosten_brennstoff, wert_ende = bestandsrechnung(
            e.get("anfang_menge"), e.get("anfang_betrag"), posten, e.get("ende_menge"))
        w.update(bestand=True, anfang_menge=d(e.get("anfang_menge")), anfang_betrag=d(e.get("anfang_betrag")),
                 ende_menge=d(e.get("ende_menge")), wert_ende=wert_ende)
    else:
        menge = sum((d(p.get("menge")) for p in posten), Decimal(0))
        kosten_brennstoff = runde(sum((d(p.get("betrag")) for p in posten), Decimal(0)))
        w.update(bestand=False)
    energie_kwh = menge * hi
    if traeger == "Erdgas":
        energie_hi = energie_kwh / Decimal("1.11")  # Rechnung in kWh Brennwert -> Heizwert
    else:
        energie_hi = energie_kwh
    nebenkosten = {k: runde(d(v)) for k, v in (e.get("nebenkosten") or {}).items() if d(v)}
    summe_neben = sum(nebenkosten.values(), Decimal(0))
    gesamt = kosten_brennstoff + summe_neben
    w["steuern"] = d(e.get("steuern")) if e.get("steuern") not in (None, "") else None
    w.update(menge=menge, energie_kwh=energie_kwh, energie_hi=energie_hi, kosten_brennstoff=kosten_brennstoff,
             nebenkosten=nebenkosten, summe_neben=summe_neben, gesamt=gesamt, posten=posten)
    if menge <= 0:
        hinweise.append("Es ist noch kein Energieverbrauch erfasst.")

    # 2. Warmwasseranteil (§ 9)
    ww_aktiv = bool(e.get("ww_aktiv"))
    ablesung = {int(k): v for k, v in (e.get("ablesung") or {}).items()}
    ww_m3_nutzer = {eid: max(Decimal(0), d(a.get("ww_neu")) - d(a.get("ww_alt"))) for eid, a in ablesung.items()}
    anteil_ww = Decimal(0)
    if ww_aktiv:
        if e.get("ww_methode") == "wmz":
            q = d(e.get("ww_waerme_kwh"))
            w["ww_methode_text"] = f"gemessen mit Wärmemengenzähler: {zahl(q, 0)} kWh"
        else:
            v = d(e.get("ww_volumen_m3")) or sum(ww_m3_nutzer.values(), Decimal(0))
            tw = d(e.get("ww_temp") or 60)
            q = Decimal("2.5") * v * (tw - 10)
            w["ww_methode_text"] = (f"Ersatzformel § 9 Abs. 2: Q = 2,5 kWh/(m³·K) × {zahl(v)} m³ × ({zahl(tw, 0)} °C − 10 °C)"
                                    f" = {zahl(q, 0)} kWh")
        if traeger in KESSEL:
            b = q * d(info["brennwert_faktor"]) / hi  # Brennstoffmenge für Warmwasser
            anteil_ww = b / menge if menge else Decimal(0)
            w["ww_brennstoff"] = b
        else:
            q_ges = d(e.get("waerme_gesamt_kwh"))
            anteil_ww = q / q_ges if q_ges else Decimal(0)
            if not q_ges:
                hinweise.append("Für die Wärmepumpe fehlt die gesamte erzeugte Wärmemenge (Wärmemengenzähler).")
        if anteil_ww > 1:
            hinweise.append("Der Warmwasseranteil ist größer als 100 %. Bitte Werte prüfen.")
            anteil_ww = Decimal(1)
        w["ww_q"] = q
    w["anteil_ww"] = anteil_ww
    k_ww = runde(gesamt * anteil_ww)
    k_hz = gesamt - k_ww
    w.update(k_ww=k_ww, k_hz=k_hz)

    # 3. Flächen und Verbräuche je Einheit
    def flaeche(x):
        if x.get("heizflaeche"):
            return d(x["heizflaeche"])
        if any(w in (x.get("art") or "").lower() for w in UNBEHEIZT):
            return Decimal(0)  # Garagen, Stellplätze, Keller werden nicht beheizt
        return d(x.get("wohnflaeche") or x.get("nutzflaeche"))
    beheizt = [x for x in einheiten if flaeche(x) > 0]
    a_ges = sum((flaeche(x) for x in beheizt), Decimal(0))
    v_anteil = Decimal(int(e.get("verbrauchsanteil") or 70)) / 100
    messung = e.get("messung") or "wmz"
    heiz_nutzer = {eid: max(Decimal(0), d(a.get("heiz_neu")) - d(a.get("heiz_alt"))) for eid, a in ablesung.items()}
    c_ges = sum((heiz_nutzer.get(x["id"], Decimal(0)) for x in beheizt), Decimal(0))
    m_ges = sum((ww_m3_nutzer.get(x["id"], Decimal(0)) for x in beheizt), Decimal(0))
    if messung == "wmz" and c_ges == 0:
        hinweise.append("Keine Wärmemengen der Nutzer erfasst. Heizkosten werden vollständig nach Fläche verteilt.")
        messung = "flaeche"
    ww_verbrauch = ww_aktiv and m_ges > 0
    if ww_aktiv and not ww_verbrauch:
        hinweise.append("Keine Warmwasserzählerstände erfasst. Warmwasserkosten werden nach Fläche verteilt.")
    for x in beheizt:
        a = ablesung.get(x["id"], {})
        if a.get("heiz_geschaetzt") or a.get("ww_geschaetzt"):
            hinweise.append(f"{x['bezeichnung']}: Verbrauch geschätzt nach § 9a HeizKostenV.")
    w.update(a_ges=a_ges, v_anteil=v_anteil, messung=messung, c_ges=c_ges, m_ges=m_ges, ww_verbrauch=ww_verbrauch,
             heiz_nutzer=heiz_nutzer, ww_nutzer=ww_m3_nutzer, ablesung=ablesung)

    hz_grund = k_hz * (1 - v_anteil) if messung == "wmz" else k_hz
    hz_verbr = k_hz - hz_grund
    ww_grund = k_ww * (1 - v_anteil) if ww_verbrauch else k_ww
    ww_verbr = k_ww - ww_grund
    preis = {
        "hz_m2": hz_grund / a_ges if a_ges else Decimal(0),
        "hz_kwh": hz_verbr / c_ges if c_ges and messung == "wmz" else Decimal(0),
        "ww_m2": ww_grund / a_ges if a_ges else Decimal(0),
        "ww_m3": ww_verbr / m_ges if ww_verbrauch else Decimal(0),
    }
    w.update(preis=preis, hz_grund=hz_grund, hz_verbr=hz_verbr, ww_grund=ww_grund, ww_verbr=ww_verbr)

    # 4. Nutzer je Einheit inklusive Leerstand
    alle_monate = monate_im_zeitraum(beginn, ende)
    mg = len(alle_monate)
    zwischen = {int(k): v for k, v in (e.get("zwischen") or {}).items()}
    ergebnisse: list[HkErgebnis] = []
    for x in beheizt:
        eid, a_u = x["id"], flaeche(x)
        nutzer = []
        belegt = set()
        for m in mieter:
            if m["einheit_id"] != eid:
                continue
            mon = monate_belegt(beginn, ende, m.get("einzug"), m.get("auszug"))
            if mon:
                nutzer.append(HkNutzer(m["id"], eid, m["name"], mon))
                belegt.update(mon)
        frei = [mo for mo in alle_monate if mo not in belegt]
        if frei:
            nutzer.append(HkNutzer(None, eid, "Leerstand (Eigentümer)", frei))

        def gewicht_heiz(n):
            return sum((Decimal(str(GRADTAGE[mo % 12 + 1])) for mo in n.monate), Decimal(0))

        def verteile(gesamtwert, schluessel, gewicht):
            """Verbrauch der Einheit auf die Nutzer: Zwischenablesung zuerst, Rest nach Gewicht."""
            fest = {id(n): d(zwischen.get(n.mieter_id, {}).get(schluessel))
                    for n in nutzer if n.mieter_id is not None and zwischen.get(n.mieter_id, {}).get(schluessel)
                    not in (None, "")}
            rest = max(Decimal(0), gesamtwert - sum(fest.values(), Decimal(0)))
            offen = [n for n in nutzer if id(n) not in fest]
            g_sum = sum((gewicht(n) for n in offen), Decimal(0))
            out = {}
            for n in nutzer:
                out[id(n)] = fest[id(n)] if id(n) in fest else (rest * gewicht(n) / g_sum if g_sum else Decimal(0))
            return out

        heiz_u = heiz_nutzer.get(eid, Decimal(0))
        ww_u = ww_m3_nutzer.get(eid, Decimal(0))
        hv = verteile(heiz_u, "heiz", gewicht_heiz) if messung == "wmz" else {}
        wv = verteile(ww_u, "ww", lambda n: Decimal(len(n.monate))) if ww_verbrauch else {}

        for n in nutzer:
            r = HkErgebnis(n.mieter_id, eid, n.name, len(n.monate), flaeche=a_u,
                           kalendermonate=[mo % 12 + 1 for mo in n.monate])
            anteil_zeit = Decimal(len(n.monate)) / mg
            mtxt = f"{len(n.monate)}/{mg} Monate"
            r.zeilen.append(HkZeile("Heizung Grundkosten", f"{zahl(a_u)} m² × {zahl(preis['hz_m2'], 4)} €/m² × {mtxt}",
                                    runde(a_u * preis["hz_m2"] * anteil_zeit)))
            if messung == "wmz":
                r.verbrauch_heiz = hv[id(n)]
                r.zeilen.append(HkZeile("Heizung Verbrauchskosten",
                                        f"{zahl(hv[id(n)], 0)} kWh × {zahl(preis['hz_kwh'], 4)} €/kWh",
                                        runde(hv[id(n)] * preis["hz_kwh"])))
            if ww_aktiv:
                r.zeilen.append(HkZeile("Warmwasser Grundkosten",
                                        f"{zahl(a_u)} m² × {zahl(preis['ww_m2'], 4)} €/m² × {mtxt}",
                                        runde(a_u * preis["ww_m2"] * anteil_zeit)))
                if ww_verbrauch:
                    r.verbrauch_ww = wv[id(n)]
                    r.zeilen.append(HkZeile("Warmwasser Verbrauchskosten",
                                            f"{zahl(wv[id(n)])} m³ × {zahl(preis['ww_m3'], 4)} €/m³",
                                            runde(wv[id(n)] * preis["ww_m3"])))
            r.kosten = sum((z.betrag for z in r.zeilen), Decimal(0))
            ergebnisse.append(r)

    # 5. CO2-Kostenaufteilung
    co2_kg = d(e.get("co2_kg")) if e.get("co2_kg") not in (None, "") else energie_hi * d(info["co2"])
    co2_kosten = d(e.get("co2_kosten")) if e.get("co2_kosten") not in (None, "") else None
    if co2_kosten is None and co2_kg > 0:
        p = (e.get("co2_preise") or CO2_PREIS).get(ende.year) or (e.get("co2_preise") or CO2_PREIS).get(str(ende.year))
        if p:
            co2_kosten = runde(co2_kg / 1000 * d(p))
            hinweise.append(f"CO2-Kosten mit dem gesetzlichen Preis {p} €/t berechnet, weil die Rechnung keine "
                            "Angabe enthält.")
        else:
            co2_kosten = Decimal(0)
            hinweise.append("Bitte die CO2-Kosten aus der Versorgerrechnung eintragen.")
    co2_kosten = co2_kosten or Decimal(0)
    wohnflaeche_ges = sum((d(x.get("wohnflaeche") or x.get("nutzflaeche")) for x in beheizt), Decimal(0))
    kg_m2 = co2_kg / wohnflaeche_ges if wohnflaeche_ges else Decimal(0)
    v_proz = vermieter_anteil_co2(kg_m2, e.get("co2_stufen") or CO2_STUFEN) if co2_kosten else 0
    w.update(co2_kg=co2_kg, co2_kosten=co2_kosten, co2_kg_m2=kg_m2, co2_vermieter_proz=v_proz,
             co2_wohnflaeche=wohnflaeche_ges, co2_relevant=bool(co2_kosten))
    summe_kosten = sum((r.kosten for r in ergebnisse), Decimal(0))
    if co2_kosten and summe_kosten:
        for r in ergebnisse:
            r.co2_anteil = runde(co2_kosten * r.kosten / summe_kosten)
            r.co2_vermieter = runde(r.co2_anteil * v_proz / 100) if r.mieter_id is not None else Decimal(0)

    # 6. Kennzahlen für § 6a (Vergleich mit dem Durchschnitt)
    if a_ges:
        w["durchschnitt_kwh_m2"] = (c_ges / a_ges) if messung == "wmz" else (energie_kwh * (1 - anteil_ww) / a_ges)
    w["mg"] = mg
    return HkGesamt(ergebnisse, hinweise, w)
