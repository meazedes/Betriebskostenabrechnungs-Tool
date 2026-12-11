"""Import der Objektstammdaten aus der Muster-Excel."""
from __future__ import annotations

from datetime import date, datetime

from openpyxl import load_workbook

OBJEKT_FELDER = {
    "Objekt-Nr": "objekt_nr", "Objektbezeichnung": "bezeichnung", "Straße": "strasse",
    "Hausnummer": "hausnr", "PLZ": "plz", "Ort": "ort", "Ortsteil": "ortsteil",
    "Objektart": "objektart", "Baujahr": "baujahr", "Anzahl Gebäude": "gebaeude_anzahl",
    "Grundstücksfläche m²": "grundstueck",
    "Heizungsart": "heizungsart", "Warmwasser zentral": "ww_zentral",
    "Heizkostendienstleister": "hk_dienstleister", "Liegenschafts-Nr. Dienstleister": "liegenschaft_nr",
    "Grundsteuer-Aktenzeichen": "grundsteuer_az", "Abrechnungszeitraum Beginn": "zeitraum_beginn",
    "Abrechnungszeitraum Ende": "zeitraum_ende", "Bemerkung": "bemerkung",
}
PFLICHT_OBJEKT = ["Straße", "Hausnummer", "PLZ", "Ort"]

VERMIETER_FELDER = {
    "Vermieter Name": "name", "Vermieter Namenszusatz": "name2", "Vermieter Straße + Nr.": "strasse",
    "Vermieter PLZ": "plz", "Vermieter Ort": "ort", "Vermieter Telefon": "telefon",
    "Vermieter E-Mail": "email", "Kontoinhaber": "kontoinhaber", "IBAN": "iban", "BIC": "bic",
    "Bank": "bank",
    # ältere Bezeichnungen
    "Eigentümer Name": "name", "Eigentümer Straße + Nr.": "strasse", "Eigentümer PLZ": "plz",
    "Eigentümer Ort": "ort",
}

EINHEIT_SPALTEN = {
    "Einheit-Nr": "nr", "Bezeichnung": "bezeichnung", "Einheitsart": "art", "Gebäude": "gebaeude",
    "Geschoss": "geschoss", "Lage": "lage", "Zimmer": "zimmer", "Wohnfläche m²": "wohnflaeche",
    "Nutzfläche m²": "nutzflaeche", "Beheizte Fläche m²": "heizflaeche", "MEA": "mea",
    "Nutzer-Nr. Heizkostendienstleister": "nutzer_nr", "Kaltwasserzähler-Nr.": "kw_zaehler",
    "Warmwasserzähler-Nr.": "ww_zaehler", "Stromzähler-Nr.": "strom_zaehler",
    "Umsatzsteuerpflichtig": "ust", "Bemerkung": "bemerkung",
}
ZAHLEN = {"zimmer", "wohnflaeche", "nutzflaeche", "heizflaeche", "mea"}


class ImportFehler(Exception):
    pass


def _text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, (datetime, date)):
        return v.strftime("%d.%m.%Y")
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _zahl(v):
    if v in (None, ""):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace("m²", "").replace(" ", "").strip()
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        raise ImportFehler(f"„{v}“ ist keine Zahl")


def lese_excel(pfad) -> tuple[dict, list[dict], list[str]]:
    """Liefert (Objekt, Einheiten, Warnungen). Wirft ImportFehler bei harten Fehlern."""
    wb = load_workbook(pfad, data_only=True)
    for blatt in ("Objekt", "Einheiten"):
        if blatt not in wb.sheetnames:
            raise ImportFehler(f"Blatt „{blatt}“ fehlt. Bitte die Muster-Excel verwenden.")
    warnungen = []

    objekt, vermieter, anzahl = {}, {}, None
    for row in wb["Objekt"].iter_rows(min_row=2, values_only=True):
        if not row or row[0] is None:
            continue
        feld = str(row[0]).strip()
        wert = row[1] if len(row) > 1 else None
        if feld == "Anzahl Einheiten":
            anzahl = _zahl(wert)
        elif feld in OBJEKT_FELDER:
            objekt[OBJEKT_FELDER[feld]] = _text(wert)
        elif feld in VERMIETER_FELDER:
            vermieter[VERMIETER_FELDER[feld]] = _text(wert)
    from .katalog import dienstleister_normal, objektart_kurz
    objekt["objektart"] = objektart_kurz(objekt.get("objektart", ""))
    objekt["hk_dienstleister"] = dienstleister_normal(objekt.get("hk_dienstleister", ""))
    if objekt.get("ww_zentral"):
        objekt["ww_zentral"] = "ja" if objekt["ww_zentral"].lower().startswith(("j", "y", "1", "x")) else "nein"
    if not objekt.get("bezeichnung"):
        objekt["bezeichnung"] = ", ".join(x for x in (" ".join(x for x in (objekt.get("strasse"), objekt.get("hausnr")) if x),
                                                     objekt.get("ort")) if x)
    fehlend = [f for f in PFLICHT_OBJEKT if not objekt.get(OBJEKT_FELDER[f])]
    if fehlend:
        raise ImportFehler("Pflichtfelder im Blatt „Objekt“ fehlen: " + ", ".join(fehlend))
    if not vermieter.get("name"):
        raise ImportFehler("Pflichtfeld „Vermieter Name“ fehlt im Blatt „Objekt“.")
    if vermieter.get("iban"):
        vermieter["iban"] = " ".join(vermieter["iban"].replace(" ", "").upper()[i:i + 4]
                                     for i in range(0, len(vermieter["iban"].replace(" ", "")), 4))

    ws = wb["Einheiten"]
    kopf = [(_text(c.value)) for c in ws[1]]
    unbekannt = [k for k in kopf if k and k not in EINHEIT_SPALTEN]
    if unbekannt:
        warnungen.append("Unbekannte Spalten werden ignoriert: " + ", ".join(unbekannt))
    if "Einheit-Nr" not in kopf or "Bezeichnung" not in kopf:
        raise ImportFehler("Spalten „Einheit-Nr“ und „Bezeichnung“ werden im Blatt „Einheiten“ benötigt.")
    einheiten = []
    for nr, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        werte = dict(zip(kopf, row))
        if all(v in (None, "") for v in werte.values()):
            continue
        e = {}
        for spalte, feld in EINHEIT_SPALTEN.items():
            v = werte.get(spalte)
            try:
                e[feld] = _zahl(v) if feld in ZAHLEN else _text(v)
            except ImportFehler as ex:
                raise ImportFehler(f"Zeile {nr}, Spalte „{spalte}“: {ex}")
        if not e["nr"]:
            raise ImportFehler(f"Zeile {nr}: Einheit-Nr fehlt.")
        if not e["wohnflaeche"] and not e["nutzflaeche"]:
            warnungen.append(f"Einheit {e['nr']}: keine Fläche angegeben.")
        einheiten.append(e)
    nrs = [e["nr"] for e in einheiten]
    doppelt = sorted({n for n in nrs if nrs.count(n) > 1})
    if doppelt:
        raise ImportFehler("Doppelte Einheit-Nr: " + ", ".join(doppelt))
    if anzahl is not None and int(anzahl) != len(einheiten):
        warnungen.append(f"„Anzahl Einheiten“ ist {int(anzahl)}, im Blatt stehen {len(einheiten)} Einheiten.")
    objekt["_vermieter"] = vermieter
    return objekt, einheiten, warnungen


def importiere(db, pfad) -> tuple[int, list[str]]:
    """Legt ein Objekt an oder aktualisiert es (gleiche Objekt-Nr). Mieter bleiben erhalten."""
    objekt, einheiten, warnungen = lese_excel(pfad)
    vermieter = objekt.pop("_vermieter")
    v = db.eins("SELECT id FROM vermieter WHERE name=?", vermieter["name"])
    if v:
        db.aendern("vermieter", v["id"], {k: w for k, w in vermieter.items() if w})
        objekt["vermieter_id"] = v["id"]
    else:
        objekt["vermieter_id"] = db.einfuegen("vermieter", vermieter)
    vorhanden = None
    if objekt.get("objekt_nr"):
        vorhanden = db.eins("SELECT id FROM objekte WHERE objekt_nr=?", objekt["objekt_nr"])
    if vorhanden:
        oid = vorhanden["id"]
        db.aendern("objekte", oid, objekt)
        warnungen.insert(0, "Bestehendes Objekt aktualisiert; erfasste Mieter bleiben erhalten.")
    else:
        oid = db.einfuegen("objekte", objekt)
    alt = {e["nr"]: e["id"] for e in db.einheiten(oid)}
    for e in einheiten:
        if e["nr"] in alt:
            db.aendern("einheiten", alt.pop(e["nr"]), e)
        else:
            db.einfuegen("einheiten", {**e, "objekt_id": oid})
    if alt:
        warnungen.append("Nicht mehr in der Excel enthalten (bitte prüfen, nicht gelöscht): "
                         + ", ".join(alt))
    return oid, warnungen
