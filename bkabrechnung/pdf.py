"""Erzeugt das versandfertige PDF je Mietverhältnis (Brief + Einzelaufstellung + Heizkosten-Anlage).

Layout nach DIN 5008 im Stockhausen-Designsystem: Poppins, Königsblau für Überschriften,
Tiefblau für Text, eine orange Linie über der Fußzeile. Im Briefkopf steht der Vermieter,
die Hausverwaltung erscheint als Ansprechpartner.
"""
from __future__ import annotations

import io
from datetime import date, timedelta
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, PageTemplate, Paragraph, Spacer, Table,
                                TableStyle, NextPageTemplate, PageBreak, KeepTogether, CondPageBreak)
from xml.sax.saxutils import escape

from . import ressource
from .katalog import SCHLUESSEL
from .service import euro, fmt_datum, zahl

KOENIGSBLAU = colors.HexColor("#1A2A80")
TIEFBLAU = colors.HexColor("#050E3C")
ORANGE = colors.HexColor("#F25E0D")
GRAU = colors.HexColor("#353C4E")  # dunkles Grau, gut lesbar
LINIE = colors.HexColor("#E3E5EA")

STANDARD_TEXTE = {
    "text_einleitung": "anbei erhalten Sie die Abrechnung der Betriebs- und Heizkosten für den Zeitraum "
                       "{zeitraum} für Ihre Mieteinheit {einheit}, {objekt}. Die Einzelaufstellung und die "
                       "Heizkostenabrechnung des Messdienstleisters liegen bei.",
    "text_nachzahlung": "Es ergibt sich eine Nachzahlung von {betrag}. Bitte überweisen Sie den Betrag bis zum "
                        "{frist} auf das Konto des Vermieters: {konto}. Verwendungszweck: {verwendung}.",
    "text_guthaben": "Es ergibt sich ein Guthaben von {betrag} zu Ihren Gunsten. Der Betrag wird Ihnen in den "
                     "nächsten Tagen erstattet.",
    "text_schluss": "Die Belege können Sie nach vorheriger Terminabsprache bei uns einsehen. Bei Fragen sind wir "
                    "gerne für Sie da.",
    "text_gruss": "Mit freundlichen Grüßen",
}

_FONTS = False


def _fonts():
    global _FONTS
    if _FONTS:
        return
    for name, datei in (("Poppins", "Poppins-Regular.ttf"), ("Poppins-Medium", "Poppins-Medium.ttf"),
                        ("Poppins-Bold", "Poppins-Bold.ttf")):
        pdfmetrics.registerFont(TTFont(name, str(ressource.pfad("fonts", datei))))
    pdfmetrics.registerFontFamily("Poppins", normal="Poppins", bold="Poppins-Bold",
                                  italic="Poppins", boldItalic="Poppins-Bold")
    _FONTS = True


def anrede(m: dict) -> str:
    a, name = (m.get("anrede") or "").strip(), (m.get("name") or "").strip()
    nachname = name.split()[-1] if name else ""
    if a == "Herr":
        return f"Sehr geehrter Herr {nachname},"
    if a == "Frau":
        return f"Sehr geehrte Frau {nachname},"
    if a == "Familie":
        return f"Sehr geehrte Familie {nachname},"
    if a == "Eheleute":
        return f"Sehr geehrte Eheleute {nachname},"
    return "Sehr geehrte Damen und Herren,"


def seitenmarke(c, x_rechts, y_unten, seite, gesamt):
    """Seitenangabe wie bei Messdienstleistern: „Seite“, darüber „1/8“, daneben ein Strich je Seite,
    der Strich der aktuellen Seite lang und kräftig."""
    abstand, hoehe = 1.25 * mm, 6 * mm
    breite = (gesamt - 1) * abstand
    x0 = x_rechts - breite
    c.saveState()
    c.setStrokeColor(TIEFBLAU)
    for j in range(gesamt):
        x = x0 + j * abstand
        if j + 1 == seite:
            c.setLineWidth(1.4)
            c.line(x, y_unten - 1.2 * mm, x, y_unten + hoehe)
        else:
            c.setLineWidth(0.5)
            c.line(x, y_unten, x, y_unten + hoehe * 0.8)
    c.setFillColor(TIEFBLAU)
    c.setFont("Poppins-Medium", 8)
    c.drawCentredString(x0 + breite / 2, y_unten + hoehe + 1.8 * mm, f"{seite}/{gesamt}")
    c.setFont("Poppins", 6.5)
    c.setFillColor(GRAU)
    c.drawRightString(x0 - 3 * mm, y_unten + 1 * mm, "Seite")
    c.restoreState()


def stempeln(writer: PdfWriter, dok_nr: str | None):
    """Setzt auf jede Seite die Seitenangabe oben rechts und links mittig senkrecht die Dokumentnummer
    mit Seitenzähler (…-01, …-02)."""
    from reportlab.pdfgen import canvas as rl_canvas
    gesamt = len(writer.pages)
    for i, seite in enumerate(writer.pages, start=1):
        box = seite.mediabox
        b, h = float(box.width), float(box.height)
        puffer = io.BytesIO()
        c = rl_canvas.Canvas(puffer, pagesize=(b, h))
        seitenmarke(c, float(box.left) + b - 20 * mm, float(box.bottom) + h - 38 * mm, i, gesamt)
        if dok_nr:
            c.setFont("Poppins", 6.5)
            c.setFillColor(GRAU)
            c.translate(float(box.left) + 9 * mm, float(box.bottom) + h / 2)
            c.rotate(90)
            c.drawCentredString(0, 0, f"{dok_nr}-{i:02d}")
        c.save()
        seite.merge_page(PdfReader(io.BytesIO(puffer.getvalue())).pages[0])


def _p(t: str) -> str:
    return escape(t or "")


class Brief:
    def __init__(self, verwaltung: dict):
        _fonts()
        self.vw = verwaltung
        self.s = {
            "n": ParagraphStyle("n", fontName="Poppins", fontSize=9.5, leading=14.5, textColor=TIEFBLAU),
            "k": ParagraphStyle("k", fontName="Poppins", fontSize=7.5, leading=10.5, textColor=GRAU),
            "b": ParagraphStyle("b", fontName="Poppins-Bold", fontSize=12, leading=16, textColor=KOENIGSBLAU),
            "h": ParagraphStyle("h", fontName="Poppins-Bold", fontSize=12, leading=16, textColor=KOENIGSBLAU,
                                spaceAfter=2),
            "t": ParagraphStyle("t", fontName="Poppins", fontSize=8, leading=10.5, textColor=TIEFBLAU),
            "tr": ParagraphStyle("tr", fontName="Poppins", fontSize=8, leading=10.5, textColor=TIEFBLAU, alignment=2),
            "tb": ParagraphStyle("tb", fontName="Poppins-Bold", fontSize=8, leading=10.5, textColor=TIEFBLAU),
            "tbr": ParagraphStyle("tbr", fontName="Poppins-Bold", fontSize=8, leading=10.5, textColor=TIEFBLAU,
                                  alignment=2),
            "th": ParagraphStyle("th", fontName="Poppins-Medium", fontSize=7.5, leading=10, textColor=GRAU),
            "thr": ParagraphStyle("thr", fontName="Poppins-Medium", fontSize=7.5, leading=10, textColor=GRAU,
                                  alignment=2),
        }

    # --- Seitenrahmen
    def _logo(self, c, vermieter):
        w, h = A4
        logo = vermieter.get("logo_pfad") or self.vw.get("logo_pfad") or str(ressource.pfad("logo_verwaltung.png"))
        if logo and Path(logo).exists():
            try:
                img = ImageReader(logo)
                iw, ih = img.getSize()
                hoehe = 15 * mm
                breite = min(70 * mm, hoehe * iw / ih)
                hoehe = breite * ih / iw
                c.drawImage(img, w - 20 * mm - breite, h - 12 * mm - hoehe, width=breite, height=hoehe, mask="auto")
            except Exception:
                pass

    def _fuss(self, c, doc, vermieter):
        w, h = A4
        vw = self.vw
        c.saveState()
        self._logo(c, vermieter)
        c.setStrokeColor(ORANGE)
        c.setLineWidth(1.1)
        c.line(20 * mm, 24 * mm, w - 20 * mm, 24 * mm)
        c.setFont("Poppins", 6.5)
        c.setFillColor(GRAU)
        spalten = [
            ["Vermieter", vermieter.get("name", ""), vermieter.get("strasse", ""),
             f"{vermieter.get('plz', '')} {vermieter.get('ort', '')}".strip()],
            ["Verwaltung", vw.get("firma", ""), f"Tel. {vw['telefon']}" if vw.get("telefon") else "",
             vw.get("email", "")],
            ["Bankverbindung Vermieter", vermieter.get("kontoinhaber") or vermieter.get("name", ""),
             f"IBAN {vermieter['iban']}" if vermieter.get("iban") else "",
             " · ".join(x for x in (vermieter.get("bic"), vermieter.get("bank")) if x)],
        ]
        spalten[1] += [z for z in (vw.get("fusszeile") or "").splitlines()[:2] if z not in spalten[1]]
        breiten = [38 * mm, 42 * mm, 50 * mm]
        x = 20 * mm
        for zeilen, breite in zip(spalten, breiten):
            y = 20 * mm
            for j, z in enumerate(zeilen):
                if z:
                    c.setFont("Poppins-Medium" if j == 0 else "Poppins", 6.5)
                    c.drawString(x, y, z)
                y -= 3 * mm
            x += breite
        self._banner(c)
        c.restoreState()

    def _banner(self, c):
        """Banner (z. B. „Mitglied bei Haus & Grund“) unten rechts unter der Linie."""
        if self.vw.get("banner_an", "ja") != "ja":
            return
        pfad = self.vw.get("banner_pfad") or str(ressource.pfad("banner_haus_und_grund.png"))
        if not Path(pfad).exists():
            return
        try:
            img = ImageReader(pfad)
            iw, ih = img.getSize()
            max_b, max_h = 26 * mm, 11 * mm
            f = min(max_b / iw, max_h / ih)
            b, h = iw * f, ih * f
            c.drawImage(img, A4[0] - 20 * mm - b, 21 * mm - h, width=b, height=h, mask="auto")
        except Exception:
            pass

    def _erste_seite(self, c, doc, ctx):
        self._fuss(c, doc, ctx["vermieter"])
        w, h = A4
        vw, vm, m, objekt = self.vw, ctx["vermieter"], ctx["m"], ctx["objekt"]
        c.saveState()
        # Absenderzeile im Anschriftfeld
        x, y = 20 * mm, h - 50 * mm
        c.setFont("Poppins", 6.5)
        c.setFillColor(colors.black)
        teile = [vm.get("name"), f"c/o {vw['firma']}" if vw.get("firma") else "", vw.get("strasse"),
                 f"{vw.get('plz', '')} {vw.get('ort', '')}".strip()]
        absender = " · ".join(t for t in teile if t)
        if pdfmetrics.stringWidth(absender, "Poppins", 6.5) <= 100 * mm:
            c.drawString(x, y, absender)
        else:  # zu lang für eine Zeile: Vermieter oben, Rücksendeadresse darunter
            c.drawString(x, y + 2.8 * mm, vm.get("name") or "")
            rest = " · ".join(t for t in teile[1:] if t)
            groesse = 6.5
            while pdfmetrics.stringWidth(rest, "Poppins", groesse) > 100 * mm and groesse > 5.5:
                groesse -= 0.1
            c.setFont("Poppins", groesse)
            c.drawString(x, y, rest)
        c.setStrokeColor(LINIE)
        c.setLineWidth(0.5)
        c.line(x, y - 1.5 * mm, x + 100 * mm, y - 1.5 * mm)
        c.setFillColor(TIEFBLAU)
        c.setFont("Poppins", 10)
        zeilen = [m.get("name") or "", m.get("name2") or ""]
        if m.get("strasse"):
            zeilen += [m["strasse"], f"{m.get('plz') or ''} {m.get('ort') or ''}"]
        else:
            zeilen += [f"{objekt['strasse']} {objekt['hausnr']}", f"{objekt['plz']} {objekt['ort']}"]
        y -= 7 * mm
        for z in [z for z in zeilen if z.strip()]:
            c.drawString(x, y, z)
            y -= 4.8 * mm
        # Informationsblock rechts
        ix, iy = 125 * mm, h - 44 * mm
        bloecke = [
            ("Vermieter", [vm.get("name", ""), vm.get("name2", ""), vm.get("strasse", ""),
                           f"{vm.get('plz', '')} {vm.get('ort', '')}".strip()]),
            ("Ihre Hausverwaltung", [vw.get("firma", ""), vw.get("ansprechpartner", ""),
                                    f"Tel. {vw['telefon']}" if vw.get("telefon") else "", vw.get("email", "")]),
            ("Datum", [fmt_datum(ctx["heute"])]),
            ("Liegenschaft / Dokument", [f"{objekt.get('objekt_nr') or '–'} / {ctx.get('dok_nr') or '–'}"]),
        ]
        for titel, werte in bloecke:
            c.setFont("Poppins-Medium", 6.5)
            c.setFillColor(GRAU)
            c.drawString(ix, iy, titel.upper())
            iy -= 3.6 * mm
            c.setFont("Poppins", 8)
            c.setFillColor(TIEFBLAU)
            for wert in werte:
                if wert:
                    c.drawString(ix, iy, wert)
                    iy -= 3.6 * mm
            iy -= 2 * mm
        c.restoreState()

    # --- Inhalt
    def erzeuge(self, daten: dict, erg, ziel: Path, hk_pdf: str | None = None, dok_nr: str = "") -> Path:
        vw, s = self.vw, self.s
        m = daten["mieter"][erg.mv.id]
        einheit = daten["einheiten"][erg.mv.einheit_id]
        objekt, vermieter = daten["objekt"], daten.get("vermieter") or {}
        objekt_text = f"{objekt['strasse']} {objekt['hausnr']}, {objekt['plz']} {objekt['ort']}"
        zeitraum = f"{fmt_datum(daten['beginn'])} bis {fmt_datum(daten['ende'])}"
        heute = date.today()
        frist = heute + timedelta(days=int(vw.get("zahlungsfrist") or 30))
        tx = {k: (vw.get(k) or v) for k, v in STANDARD_TEXTE.items()}
        self.mit_hk = (daten["abr"].get("hk_modus") or "extern") != "keine"
        sev = objekt.get("objektart") == "SEV"
        self.sev = sev
        hk_programm = daten["abr"].get("hk_modus") == "programm" and daten.get("hk") is not None
        if hk_programm and not vw.get("text_einleitung"):
            tx["text_einleitung"] = ("anbei erhalten Sie die Abrechnung der Betriebs- und Heizkosten für den Zeitraum "
                                     "{zeitraum} für Ihre Mieteinheit {einheit}, {objekt}. Die Einzelaufstellung der "
                                     "Betriebskosten und die Heiz- und Warmwasserkostenabrechnung liegen bei.")
        # Hinweise auf den Messdienstleister nur, wenn dessen Abrechnung wirklich beiliegt
        self.hk_anlage = bool(hk_programm or (self.mit_hk and hk_pdf and Path(hk_pdf).exists()))
        if self.mit_hk and not self.hk_anlage and not vw.get("text_einleitung"):
            tx["text_einleitung"] = ("anbei erhalten Sie die Abrechnung der Betriebs- und Heizkosten für den Zeitraum "
                                     "{zeitraum} für Ihre Mieteinheit {einheit}, {objekt}. Die Einzelaufstellung "
                                     "liegt bei.")
        if not self.mit_hk and not vw.get("text_einleitung"):
            tx["text_einleitung"] = ("anbei erhalten Sie die Abrechnung der Betriebskosten für den Zeitraum {zeitraum} "
                                     "für Ihre Mieteinheit {einheit}, {objekt}. Die Einzelaufstellung liegt bei.")
        konto = ", ".join(x for x in (vermieter.get("kontoinhaber") or vermieter.get("name"),
                                      f"IBAN {vermieter['iban']}" if vermieter.get("iban") else "",
                                      vermieter.get("bank")) if x)
        einheit_name = daten.get("sev_text") or einheit["bezeichnung"] or einheit["nr"]
        platzhalter = dict(zeitraum=zeitraum, einheit=einheit_name, objekt=objekt_text, betrag=euro(abs(erg.saldo)),
                           frist=fmt_datum(frist), konto=konto or "siehe Fußzeile",
                           verwendung=f"BK {daten['ende'].year} {objekt.get('bezeichnung') or ''} {einheit_name}".strip())
        ctx = dict(m=m, objekt=objekt, vermieter=vermieter, heute=heute, dok_nr=dok_nr)

        buf = io.BytesIO()
        titel = f"Betriebskostenabrechnung {daten['ende'].year} – {m['name']}"
        ueberschrift = "Betriebs- und Heizkostenabrechnung" if self.mit_hk else "Betriebskostenabrechnung"
        doc = BaseDocTemplate(buf, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm,
                              topMargin=20 * mm, bottomMargin=30 * mm, title=titel,
                              author=vw.get("firma", ""))
        unten, breite = 30 * mm, A4[0] - 40 * mm
        f1 = Frame(20 * mm, unten, breite, A4[1] - unten - 104 * mm, id="f1", leftPadding=0, rightPadding=0)
        f2 = Frame(20 * mm, unten, breite, A4[1] - unten - 44 * mm, id="f2", leftPadding=0, rightPadding=0)
        doc.addPageTemplates([
            PageTemplate("erste", [f1], onPage=lambda c, d: self._erste_seite(c, d, ctx)),
            PageTemplate("folge", [f2], onPage=lambda c, d: self._fuss(c, d, vermieter)),
        ])
        st = [NextPageTemplate("folge")]
        st.append(Paragraph(f"{ueberschrift} {daten['ende'].year}", s["b"]))
        st.append(Paragraph(_p(f"{objekt_text} · {einheit_name} · Zeitraum {zeitraum}"), s["k"]))
        st.append(Spacer(1, 6 * mm))
        st.append(Paragraph(_p(anrede(m)), s["n"]))
        st.append(Spacer(1, 2.5 * mm))
        st.append(Paragraph(_p(tx["text_einleitung"].format(**platzhalter)), s["n"]))
        st.append(Spacer(1, 4 * mm))
        st.append(self._zusammenfassung(erg))
        st.append(Spacer(1, 4 * mm))
        if erg.saldo > 0:
            st.append(Paragraph(_p(tx["text_nachzahlung"].format(**platzhalter)), s["n"]))
        elif erg.saldo < 0:
            st.append(Paragraph(_p(tx["text_guthaben"].format(**platzhalter)), s["n"]))
        st.append(Spacer(1, 2.5 * mm))
        st.append(Paragraph(_p(tx["text_schluss"].format(**platzhalter)), s["n"]))
        st.append(Spacer(1, 5 * mm))
        st.append(Paragraph(_p(tx["text_gruss"]), s["n"]))
        st.append(Spacer(1, 6 * mm))
        st.append(Paragraph(_p(vw.get("ansprechpartner") or vw.get("firma") or ""), s["tb"]))
        if vw.get("firma"):
            st.append(Paragraph(_p(f"{vw['firma']} im Auftrag von {vermieter.get('name', 'dem Vermieter')}"), s["k"]))

        einheit_flaeche = einheit["wohnflaeche"] or einheit["nutzflaeche"]
        st += [PageBreak(), Paragraph("Einzelaufstellung der Betriebskosten", s["h"]),
               Paragraph(_p(f"{einheit_name} · Fläche {zahl(einheit_flaeche)} m² · Personen "
                            f"{zahl(m.get('personen'), 0 if float(m.get('personen') or 0).is_integer() else 1)} · Ihr Nutzungszeitraum {erg.monate} von "
                            f"{erg.monate_gesamt} Monaten"), s["k"]),
               Spacer(1, 4 * mm), self._aufstellung(erg)]
        st += [Spacer(1, 6 * mm), KeepTogether(self._ergebnis(erg))]
        if vw.get("par35a", "ja") == "ja" and erg.summe_haushaltsnah > 0:
            st += [Spacer(1, 8 * mm), KeepTogether(self._par35a(erg))]
        st += [Spacer(1, 8 * mm), CondPageBreak(30 * mm), Paragraph("Hinweise zur Abrechnung", s["tb"]), Spacer(1, 1 * mm),
               Paragraph(("Grundlage ist die Hausgeldabrechnung der Wohnungseigentümergemeinschaft. Übernommen werden "
                          "nur die umlagefähigen Betriebskosten mit dem Schlüssel der Hausgeldabrechnung. "
                          if sev else "Die Kosten werden nach dem angegebenen Umlageschlüssel auf die Einheiten verteilt. ")
                         + 
                         "Bei einem Mieterwechsel erfolgt die Aufteilung monatsweise. Kosten für Zeiten ohne "
                         "Vermietung trägt der Vermieter."
                         + (" Die Heiz- und Warmwasserkosten sind nach der Heizkostenverordnung ermittelt, "
                            "siehe Heiz- und Warmwasserkostenabrechnung." if hk_programm else
                            " Die Heiz- und Warmwasserkosten ermittelt der Messdienstleister nach der "
                            "Heizkostenverordnung. Seine Abrechnung liegt bei." if self.hk_anlage else ""), s["k"])]
        if hk_programm:
            st += self._hk_teil(daten, erg)
        if vw.get("erlaeuterungen", "ja") == "ja":
            st += self._erlaeuterungen(hk_programm, self.hk_anlage, sev)
        doc.build(st)

        writer = PdfWriter()
        writer.append(PdfReader(io.BytesIO(buf.getvalue())))
        if hk_pdf and Path(hk_pdf).exists() and not hk_programm:
            writer.append(PdfReader(hk_pdf))
        stempeln(writer, dok_nr)
        writer.add_metadata({"/Title": f"{titel} ({dok_nr})" if dok_nr else titel, "/Author": vw.get("firma", "")})
        ziel.parent.mkdir(parents=True, exist_ok=True)
        with open(ziel, "wb") as f:
            writer.write(f)
        return ziel

    def _tabelle(self, daten, breiten, summenzeilen=1, kopf=True):
        t = Table(daten, colWidths=breiten, repeatRows=1 if kopf else 0)
        stil = [("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINIE)]
        if kopf:
            stil += [("LINEBELOW", (0, 0), (-1, 0), 0.8, KOENIGSBLAU)]
        if len(daten) > 1:
            # Summenzeile nie allein auf eine neue Seite, mindestens zwei Zeilen davor mitnehmen
            stil += [("NOSPLIT", (0, max(1 if kopf else 0, len(daten) - summenzeilen - 2)), (-1, -1))]
            if kopf and len(daten) > 3:
                stil += [("NOSPLIT", (0, 0), (-1, 2))]  # Kopf nie ohne Inhaltszeilen
        if summenzeilen:
            stil += [("LINEABOVE", (0, -summenzeilen), (-1, -summenzeilen), 0.8, KOENIGSBLAU),
                     ("BACKGROUND", (0, -summenzeilen), (-1, -1), colors.HexColor("#F2F3FA"))]
        t.setStyle(TableStyle(stil))
        return t

    def _ergebnis_text(self, erg):
        return "Nachzahlung" if erg.saldo > 0 else "Guthaben" if erg.saldo < 0 else "Ergebnis"

    def _zusammenfassung(self, erg):
        s = self.s
        rows = [[Paragraph("Ihre Betriebskosten", s["t"]), Paragraph(euro(erg.summe_bk), s["tr"])]]
        if self.mit_hk:
            rows.append([Paragraph("Ihre Heiz- und Warmwasserkosten", s["t"]), Paragraph(euro(erg.summe_hk), s["tr"])])
        rows += [[Paragraph("abzüglich Ihrer Vorauszahlungen", s["t"]), Paragraph("− " + euro(erg.summe_vz), s["tr"])],
                [Paragraph(self._ergebnis_text(erg), s["tb"]), Paragraph(euro(abs(erg.saldo)), s["tbr"])]]
        return self._tabelle(rows, [120 * mm, 50 * mm], kopf=False)

    def _aufstellung(self, erg):
        s = self.s
        rows = [[Paragraph(x, s["th"] if i in (0, 2) else s["thr"]) for i, x in enumerate(
            ["Kostenart", "Gesamtkosten", "Umlageschlüssel", "Gesamt", "Ihr Anteil", "Monate", "Ihre Kosten"])]]
        for z in erg.zeilen:
            einh = SCHLUESSEL.get(z.schluessel, ("", ""))[1]
            if z.schluessel == "direkt":
                gesamt, anteil, mon = "", "direkt", ""
            elif z.schluessel == "objekt":
                gesamt, anteil, mon = "", "Wohnung", f"{z.monate}/{z.monate_gesamt}"
            elif z.schluessel == "weg":
                if z.basis_gesamt:
                    gesamt = f"{zahl(z.basis_gesamt)} {z.einheit}".strip()
                    anteil = f"{zahl(z.basis_anteil)} {z.einheit}".strip()
                else:
                    gesamt, anteil = "", "Wohnung"
                mon = f"{z.monate}/{z.monate_gesamt}"
            else:
                st = 1 if z.schluessel == "personen" else 2
                gesamt = f"{zahl(z.basis_gesamt, st)} {einh}".strip()
                anteil = f"{zahl(z.basis_anteil, st)} {einh}".strip()
                mon = f"{z.monate}/{z.monate_gesamt}"
            rows.append([Paragraph(_p(z.bezeichnung), s["t"]), Paragraph(euro(z.gesamtbetrag), s["tr"]),
                         Paragraph(_p(f"{z.einheit} (WEG)" if z.schluessel == "weg" and z.einheit
                                      else "Einzelbetrag" if z.schluessel in ("weg", "objekt")
                                      else z.schluessel_text), s["t"]), Paragraph(gesamt, s["tr"]),
                         Paragraph(anteil, s["tr"]), Paragraph(mon, s["tr"]), Paragraph(euro(z.betrag), s["tr"])])
        rows.append([Paragraph("Summe Betriebskosten", s["tb"]), "", "", "", "", "",
                     Paragraph(euro(erg.summe_bk), s["tbr"])])
        return self._tabelle(rows, [43 * mm, 23 * mm, 30 * mm, 22 * mm, 19 * mm, 13 * mm, 20 * mm])

    def _ergebnis(self, erg):
        s = self.s
        vz_bk, vz_hk = erg.mv.vz_bk or 0, erg.mv.vz_hk or 0
        rows = [[Paragraph("Ergebnis", s["th"]), Paragraph("Betrag", s["thr"])],
                [Paragraph("Betriebskosten laut Einzelaufstellung", s["t"]), Paragraph(euro(erg.summe_bk), s["tr"])],
                ]
        if self.mit_hk:
            rows.append([Paragraph("Heiz- und Warmwasserkosten" + (" laut Heizkostenabrechnung (Anlage)"
                                                                     if self.hk_anlage else ""), s["t"]),
                         Paragraph(euro(erg.summe_hk), s["tr"])])
        rows += [[Paragraph("Gesamtkosten", s["tb"]), Paragraph(euro(erg.summe_kosten), s["tbr"])],
                 [Paragraph("Vorauszahlungen Betriebskosten", s["t"]), Paragraph("− " + euro(vz_bk), s["tr"])]]
        if self.mit_hk or vz_hk:
            rows.append([Paragraph("Vorauszahlungen Heizkosten", s["t"]), Paragraph("− " + euro(vz_hk), s["tr"])])
        rows.append([Paragraph(self._ergebnis_text(erg), s["tb"]), Paragraph(euro(abs(erg.saldo)), s["tbr"])])
        return [self._tabelle(rows, [120 * mm, 50 * mm])]

    def _par35a(self, erg):
        s = self.s
        rows = [[Paragraph("Kostenart", s["th"]), Paragraph("Ihr Anteil Arbeitskosten", s["thr"])]]
        for z in erg.zeilen:
            if z.haushaltsnah:
                rows.append([Paragraph(_p(z.bezeichnung), s["t"]), Paragraph(euro(z.haushaltsnah), s["tr"])])
        rows.append([Paragraph("Summe", s["tb"]), Paragraph(euro(erg.summe_haushaltsnah), s["tbr"])])
        return [Paragraph("Haushaltsnahe Dienstleistungen und Handwerkerleistungen nach § 35a EStG", s["h"]),
                Spacer(1, 2 * mm), self._tabelle(rows, [120 * mm, 50 * mm]), Spacer(1, 1.5 * mm),
                Paragraph("Angegeben sind die auf Sie entfallenden Arbeits- und Fahrtkosten inklusive Umsatzsteuer. "
                          "Material- und Warenkosten sind nicht enthalten.", s["k"])]

    # --- Heiz- und Warmwasserkostenabrechnung (im Programm erstellt)
    def _zw(self, links, rechts, fett=False):
        s = self.s
        return [Paragraph(links, s["tb" if fett else "t"]), Paragraph(rechts, s["tbr" if fett else "tr"])]

    def _hk_teil(self, daten, erg) -> list:
        from .hk_calc import ENERGIETRAEGER
        s = self.s
        g = daten["hk"]
        w = g.werte
        r = daten["hk_mieter"].get(erg.mv.id)
        einheit = daten["einheiten"][erg.mv.einheit_id]
        einheit_name = daten.get("sev_text") or einheit["bezeichnung"] or einheit["nr"]
        eh = w["einheit"]
        st = [PageBreak(), Paragraph(f"Heiz- und Warmwasserkostenabrechnung {daten['ende'].year}", s["h"]),
              Paragraph(_p(f"nach der Heizkostenverordnung · {einheit_name} · Zeitraum "
                           f"{fmt_datum(daten['beginn'])} bis {fmt_datum(daten['ende'])}"), s["k"]),
              Spacer(1, 4 * mm)]
        if r is None:
            st.append(Paragraph("Auf Ihre Einheit entfallen keine Heiz- und Warmwasserkosten.", s["n"]))
            return st

        # 1. Ihre Kosten
        rows = [[Paragraph(x, s["th"] if i < 2 else s["thr"]) for i, x in
                 enumerate(["Kostenanteil", "Berechnung", "Betrag"])]]
        for z in r.zeilen:
            rows.append([Paragraph(_p(z.text), s["t"]), Paragraph(_p(z.basis), s["t"]),
                         Paragraph(euro(z.betrag), s["tr"])])
        rows.append([Paragraph("Summe Heiz- und Warmwasserkosten", s["tb"]), "", Paragraph(euro(r.kosten), s["tbr"])])
        if r.co2_vermieter:
            rows.append([Paragraph("abzüglich Anteil des Vermieters an den CO2-Kosten", s["t"]),
                         Paragraph(f"{w['co2_vermieter_proz']} % von {euro(r.co2_anteil)}", s["t"]),
                         Paragraph("− " + euro(r.co2_vermieter), s["tr"])])
        rows.append([Paragraph("Ihre Heiz- und Warmwasserkosten", s["tb"]), "", Paragraph(euro(r.endbetrag), s["tbr"])])
        st += [Paragraph("Ihre Kosten", s["tb"]), Spacer(1, 2.5 * mm),
               self._tabelle(rows, [58 * mm, 82 * mm, 30 * mm], summenzeilen=1), Spacer(1, 3 * mm)]
        from . import pdf_grafik as gr
        st += [gr.balken([(z.text, float(z.betrag), euro(z.betrag), True) for z in r.zeilen]), Spacer(1, 10 * mm)]

        # 2. Gesamtkosten der Liegenschaft
        rows = [[Paragraph("Gesamtkosten der Heizanlage", s["th"]), Paragraph("Betrag", s["thr"])]]
        if w.get("bestand"):
            rows.append(self._zw(f"Anfangsbestand {zahl(w['anfang_menge'])} {eh}", euro(w["anfang_betrag"])))
            for p in w["posten"]:
                rows.append(self._zw(_p(f"Lieferung {fmt_datum(_datum(p.get('datum')))}: "
                                        f"{zahl(p.get('menge'))} {eh}"), euro(p.get("betrag"))))
            rows.append(self._zw(f"abzüglich Endbestand {zahl(w['ende_menge'])} {eh}", "− " + euro(w["wert_ende"])))
            rows.append(self._zw(f"Brennstoffkosten (Verbrauch {zahl(w['menge'])} {eh})", euro(w["kosten_brennstoff"]),
                                 True))
        else:
            for p in w["posten"]:
                txt = p.get("text") or "Rechnung"
                rows.append(self._zw(_p(f"{txt} {fmt_datum(_datum(p.get('datum')))}: {zahl(p.get('menge'), 0)} {eh}"),
                                     euro(p.get("betrag"))))
            rows.append(self._zw(f"Energiekosten (Verbrauch {zahl(w['menge'], 0)} {eh})", euro(w["kosten_brennstoff"]),
                                 True))
        for k, v in w["nebenkosten"].items():
            rows.append(self._zw(_p(k), euro(v)))
        rows.append(self._zw("Gesamtkosten Heizung und Warmwasser", euro(w["gesamt"]), True))
        st += [CondPageBreak(50 * mm), Paragraph("Ermittlung der Gesamtkosten", s["tb"]), Spacer(1, 2.5 * mm),
               self._tabelle(rows, [140 * mm, 30 * mm]), Spacer(1, 10 * mm)]

        # 3. Aufteilung
        p = w["preis"]
        v = int(w["v_anteil"] * 100)
        txt = []
        if w["anteil_ww"]:
            txt.append(f"Anteil Warmwasser an den Gesamtkosten: {zahl(w['anteil_ww'] * 100, 1)} % "
                       f"({w.get('ww_methode_text', '')}).")
        if w["messung"] == "wmz":
            txt.append(f"Verteilung: {v} % nach erfasstem Verbrauch, {100 - v} % nach Fläche.")
        else:
            txt.append("Es wird kein Verbrauch je Einheit erfasst. Die Heizkosten werden nach der beheizten "
                       "Fläche verteilt.")
        rows = [[Paragraph(x, s["th"] if i == 0 else s["thr"]) for i, x in
                 enumerate(["Kostengruppe", "Kosten", "Verteilgröße gesamt", "Preis je Einheit"])]]
        rows.append([Paragraph("Heizung Grundkosten (Fläche)", s["t"]), Paragraph(euro(w["hz_grund"]), s["tr"]),
                     Paragraph(f"{zahl(w['a_ges'])} m²", s["tr"]), Paragraph(f"{zahl(p['hz_m2'], 4)} €/m²", s["tr"])])
        if w["messung"] == "wmz":
            rows.append([Paragraph("Heizung Verbrauchskosten", s["t"]), Paragraph(euro(w["hz_verbr"]), s["tr"]),
                         Paragraph(f"{zahl(w['c_ges'], 0)} kWh", s["tr"]),
                         Paragraph(f"{zahl(p['hz_kwh'], 4)} €/kWh", s["tr"])])
        if w["anteil_ww"]:
            rows.append([Paragraph("Warmwasser Grundkosten (Fläche)", s["t"]), Paragraph(euro(w["ww_grund"]), s["tr"]),
                         Paragraph(f"{zahl(w['a_ges'])} m²", s["tr"]), Paragraph(f"{zahl(p['ww_m2'], 4)} €/m²", s["tr"])])
            if w["ww_verbrauch"]:
                rows.append([Paragraph("Warmwasser Verbrauchskosten", s["t"]), Paragraph(euro(w["ww_verbr"]), s["tr"]),
                             Paragraph(f"{zahl(w['m_ges'])} m³", s["tr"]),
                             Paragraph(f"{zahl(p['ww_m3'], 4)} €/m³", s["tr"])])
        st += [KeepTogether([Paragraph("Aufteilung der Kosten", s["tb"]), Spacer(1, 2.5 * mm),
                             Paragraph(_p(" ".join(txt)), s["k"]), Spacer(1, 2.5 * mm),
                             self._tabelle(rows, [62 * mm, 30 * mm, 40 * mm, 38 * mm], summenzeilen=0)]),
               Spacer(1, 10 * mm)]

        # 4. Ablesewerte
        a = w["ablesung"].get(erg.mv.einheit_id, {})
        rows = [[Paragraph(x, s["th"] if i == 0 else s["thr"]) for i, x in
                 enumerate(["Zähler", "Stand alt", "Stand neu", "Verbrauch Einheit", "Ihr Anteil"])]]
        if w["messung"] == "wmz":
            g_ = " (geschätzt)" if a.get("heiz_geschaetzt") else ""
            rows.append([Paragraph("Wärmemengenzähler Heizung" + g_, s["t"]),
                         Paragraph(zahl(_dz(a.get("heiz_alt")), 0), s["tr"]),
                         Paragraph(zahl(_dz(a.get("heiz_neu")), 0), s["tr"]),
                         Paragraph(f"{zahl(w['heiz_nutzer'].get(erg.mv.einheit_id, 0), 0)} kWh", s["tr"]),
                         Paragraph(f"{zahl(r.verbrauch_heiz, 0)} kWh", s["tr"])])
        if w["ww_verbrauch"]:
            g_ = " (geschätzt)" if a.get("ww_geschaetzt") else ""
            rows.append([Paragraph("Warmwasserzähler" + g_, s["t"]),
                         Paragraph(zahl(_dz(a.get("ww_alt")), 2), s["tr"]),
                         Paragraph(zahl(_dz(a.get("ww_neu")), 2), s["tr"]),
                         Paragraph(f"{zahl(w['ww_nutzer'].get(erg.mv.einheit_id, 0))} m³", s["tr"]),
                         Paragraph(f"{zahl(r.verbrauch_ww)} m³", s["tr"])])
        if len(rows) > 1:
            hinweis = []
            if r.monate < w["mg"] or any(x.einheit_id == r.einheit_id and x is not r for x in g.ergebnisse):
                hinweis.append("Wegen eines Nutzerwechsels wurde der Verbrauch der Einheit aufgeteilt: "
                               "nach Zwischenablesung, sonst Heizung nach Gradtagszahlen und Warmwasser nach Monaten "
                               "(§ 9b HeizKostenV).")
            if a.get("heiz_geschaetzt") or a.get("ww_geschaetzt"):
                hinweis.append("Geschätzte Werte wurden nach § 9a HeizKostenV ermittelt.")
            teil = [Paragraph("Ihre Ablesewerte", s["tb"]), Spacer(1, 2.5 * mm),
                    self._tabelle(rows, [58 * mm, 26 * mm, 26 * mm, 32 * mm, 28 * mm], summenzeilen=0)]
            if hinweis:
                teil += [Spacer(1, 2.5 * mm), Paragraph(_p(" ".join(hinweis)), s["k"])]
            st += [KeepTogether(teil), Spacer(1, 10 * mm)]

        # Gradtagszahlen (§ 9b)
        from .hk_calc import GRADTAGE
        eigene = set(r.kalendermonate)
        anteil = sum(GRADTAGE[m] for m in eigene)
        txt = (f"Ihr Nutzungszeitraum ({r.monate} von {w['mg']} Monaten) entspricht {zahl(anteil, 0 if abs(anteil - round(anteil)) < 0.05 else 1)} ‰ der "
               "Gradtagszahlen des Jahres.")
        if w["messung"] == "wmz" and len([x for x in g.ergebnisse if x.einheit_id == r.einheit_id]) > 1:
            txt += (" Ohne Zwischenablesung wird der Heizverbrauch Ihrer Einheit nach diesen Werten auf die Nutzer "
                    "verteilt.")
        st += [KeepTogether([Paragraph("Gradtagszahlen nach § 9b HeizKostenV", s["tb"]), Spacer(1, 2.5 * mm),
                             Paragraph(_p("Gradtagszahlen in Promille je Monat. Ihre Nutzungsmonate sind dunkel "
                                          "markiert. " + txt), s["k"]),
                             Spacer(1, 2 * mm), gr.gradtage(GRADTAGE, eigene)]), Spacer(1, 10 * mm)]

        # 5. CO2-Kosten
        if w["co2_relevant"]:
            rows = [self._zw("CO2-Ausstoß der Heizanlage", f"{zahl(w['co2_kg'], 0)} kg"),
                    self._zw("Wohnfläche des Gebäudes", f"{zahl(w['co2_wohnflaeche'])} m²"),
                    self._zw("CO2-Ausstoß je m² Wohnfläche und Jahr", f"{zahl(w['co2_kg_m2'], 1)} kg"),
                    self._zw("Anteil Vermieter nach Stufenmodell", f"{w['co2_vermieter_proz']} %"),
                    self._zw("CO2-Kosten der Liegenschaft", euro(w["co2_kosten"])),
                    self._zw("Ihr Anteil an den CO2-Kosten", euro(r.co2_anteil)),
                    self._zw("davon trägt der Vermieter", euro(r.co2_vermieter), True)]
            from .hk_calc import CO2_STUFEN
            st += [KeepTogether([Paragraph("Aufteilung der CO2-Kosten nach dem CO2-Kostenaufteilungsgesetz", s["tb"]),
                                 Spacer(1, 2.5 * mm), self._tabelle(rows, [140 * mm, 30 * mm]), Spacer(1, 3 * mm),
                                 gr.co2_stufen(w.get("co2_stufen") or CO2_STUFEN, float(w["co2_kg_m2"]))]),
                   Spacer(1, 10 * mm)]

        # 6. Informationen nach § 6a HeizKostenV
        traeger = w["traeger"]
        info = [f"Energieträger: {traeger}. Eingesetzte Energie: {zahl(w['energie_kwh'], 0)} kWh"
                + (" (Brennwert)" if traeger == "Erdgas" else "") + "."]
        if ENERGIETRAEGER[traeger]["co2"]:
            info.append(f"Treibhausgasemissionen: {zahl(w['co2_kg'], 0)} kg CO2"
                        f" (Emissionsfaktor {zahl(ENERGIETRAEGER[traeger]['co2'], 3)} kg/kWh).")
        else:
            info.append("Bei diesem Energieträger fallen keine CO2-Kosten nach dem Brennstoffemissionshandelsgesetz an.")
        if w.get("steuern") is not None:
            info.append(f"In den Energiekosten enthaltene Steuern, Abgaben und Zölle: {euro(w['steuern'])}.")
        flaeche = r.flaeche or Decimal_null()
        if w["messung"] == "wmz" and flaeche:
            ihr = r.verbrauch_heiz / flaeche * 12 / max(r.monate, 1)
            info.append(f"Ihr Heizverbrauch: {zahl(r.verbrauch_heiz, 0)} kWh, das sind {zahl(ihr, 1)} kWh je m² "
                        f"und Jahr. Durchschnitt aller Nutzer im Gebäude: {zahl(w.get('durchschnitt_kwh_m2'), 1)} "
                        "kWh je m².")
        else:
            info.append(f"Wärmeverbrauch des Gebäudes für Heizung: {zahl(w.get('durchschnitt_kwh_m2'), 1)} kWh je m² "
                        "beheizter Fläche.")
        vj = daten.get("hk_vorjahr") or {}
        alt = (vj.get("mieter") or {}).get(erg.mv.id)
        grafik = None
        if w["messung"] == "wmz" and flaeche:
            zeilen = [("Ihr Verbrauch", float(ihr), f"{zahl(ihr, 1)} kWh/m²", True)]
            if alt is not None and vj.get("messung") == "wmz" and alt.flaeche:
                vj_wert = alt.verbrauch_heiz / alt.flaeche * 12 / max(alt.monate, 1)
                zeilen.append(("Ihr Verbrauch im Vorjahr", float(vj_wert), f"{zahl(vj_wert, 1)} kWh/m²", False))
            zeilen.append(("Durchschnitt im Gebäude", float(w.get("durchschnitt_kwh_m2") or 0),
                           f"{zahl(w.get('durchschnitt_kwh_m2'), 1)} kWh/m²", False))
            grafik = gr.balken(zeilen)
        if alt is not None and w["messung"] == "wmz" and vj.get("messung") == "wmz":
            info.append(f"Vorjahresvergleich ({vj['zeitraum']}): Ihr Verbrauch damals {zahl(alt.verbrauch_heiz, 0)} "
                        f"kWh, jetzt {zahl(r.verbrauch_heiz, 0)} kWh.")
        elif alt is not None:
            info.append(f"Vorjahresvergleich ({vj['zeitraum']}): Ihre Heiz- und Warmwasserkosten damals "
                        f"{euro(alt.endbetrag)}, jetzt {euro(r.endbetrag)}.")
        else:
            info.append("Ein Vergleich mit dem Vorjahr ist nicht möglich, weil für Sie keine Vorjahresabrechnung "
                        "vorliegt. Er erscheint ab der nächsten Abrechnung.")
        info.append("Informationen und Beratung zur Energieeinsparung: Verbraucherzentralen "
                    "(www.verbraucherzentrale.de) und Deutsche Energie-Agentur (www.dena.de). Bei Streitigkeiten "
                    "mit Energieversorgern: Schlichtungsstelle Energie e. V. (www.schlichtungsstelle-energie.de).")
        kopf = [Paragraph("Informationen nach § 6a Heizkostenverordnung", s["tb"]), Spacer(1, 2.5 * mm)]
        if grafik is not None:
            kopf += [Paragraph("Heizverbrauch je m² Fläche und Jahr im Vergleich", s["k"]), Spacer(1, 2.5 * mm),
                     grafik, Spacer(1, 3 * mm)]
        st += [KeepTogether(kopf + [Paragraph(_p(t), s["k"]) for t in info])]
        return st

    # --- Gesamtaufstellung je Objekt und Abrechnung (für Vermieter/Eigentümer)
    def gesamtaufstellung(self, daten: dict, ziel: Path) -> Path:
        s = self.s
        objekt, vermieter = daten["objekt"], daten.get("vermieter") or {}
        jahr = daten["ende"].year
        zeitraum = f"{fmt_datum(daten['beginn'])} bis {fmt_datum(daten['ende'])}"
        objekt_text = f"{objekt['strasse']} {objekt['hausnr']}, {objekt['plz']} {objekt['ort']}"
        buf = io.BytesIO()
        doc = BaseDocTemplate(buf, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=20 * mm,
                              bottomMargin=30 * mm, title=f"Gesamtaufstellung {jahr} – {objekt.get('bezeichnung') or ''}",
                              author=self.vw.get("firma", ""))
        unten, breite = 30 * mm, A4[0] - 40 * mm
        fr = Frame(20 * mm, unten, breite, A4[1] - unten - 44 * mm, leftPadding=0, rightPadding=0)
        doc.addPageTemplates([PageTemplate("folge", [fr], onPage=lambda c, d: self._fuss(c, d, vermieter))])
        st = [Paragraph(f"Gesamtaufstellung Betriebs- und Heizkosten {jahr}", s["b"]),
              Paragraph(_p(f"Liegenschafts-Nr. {objekt.get('objekt_nr') or ''} · {objekt_text} · Zeitraum {zeitraum} · "
                           f"Vermieter {vermieter.get('name', '')}"), s["k"]),
              Spacer(1, 6 * mm)]
        # Betriebskosten
        rows = [[Paragraph("Betriebskosten", s["th"]), Paragraph("Umlageschlüssel", s["th"]),
                 Paragraph("Betrag", s["thr"])]]
        summe_bk = 0
        for k in daten["kosten"]:
            betrag = k.objektkosten() if k.schluessel in ("weg", "objekt") else k.betrag
            rows.append([Paragraph(_p(k.bezeichnung), s["t"]),
                         Paragraph(_p(SCHLUESSEL.get(k.schluessel, ("", ""))[0]), s["t"]),
                         Paragraph(euro(betrag), s["tr"])])
            summe_bk += betrag
        rows.append([Paragraph("Summe Betriebskosten", s["tb"]), "", Paragraph(euro(summe_bk), s["tbr"])])
        st += [self._tabelle(rows, [85 * mm, 55 * mm, 30 * mm]), Spacer(1, 6 * mm)]
        # Heizkosten
        modus = daten["abr"].get("hk_modus") or "extern"
        hk, hk_leer, co2_verm = daten.get("hk"), 0, 0
        if modus != "keine":
            rows = [[Paragraph("Heiz- und Warmwasserkosten", s["th"]), Paragraph("Betrag", s["thr"])]]
            if hk:
                w = hk.werte
                rows.append(self._zw(f"Energiekosten {w['traeger']}", euro(w["kosten_brennstoff"])))
                for k, v in w["nebenkosten"].items():
                    rows.append(self._zw(_p(k), euro(v)))
                rows.append(self._zw("Gesamtkosten Heizung und Warmwasser", euro(w["gesamt"]), True))
                if w["co2_relevant"]:
                    rows.append(self._zw(f"darin CO2-Kosten {euro(w['co2_kosten'])}, Vermieteranteil "
                                         f"{w['co2_vermieter_proz']} %", ""))
                hk_leer = sum((r.kosten for r in hk.ergebnisse if r.mieter_id is None), 0)
                co2_verm = sum((r.co2_vermieter for r in hk.ergebnisse), 0)
            else:
                rows.append(self._zw("Summe Heiz- und Warmwasserkosten",
                                     euro(sum((e.summe_hk for e in daten["ergebnisse"]), 0)), True))
            st += [KeepTogether(self._tabelle(rows, [140 * mm, 30 * mm])), Spacer(1, 6 * mm)]
        # Je Nutzer
        kopf = ["Einheit", "Mieter", "Monate", "Betriebskosten", "Heizkosten", "Vorauszahl.", "Ergebnis"]
        rows = [[Paragraph(x, s["th"] if i < 2 else s["thr"]) for i, x in enumerate(kopf)]]
        t_bk = t_hk = t_vz = t_saldo = 0
        for e in daten["ergebnisse"]:
            ei = daten["einheiten"][e.mv.einheit_id]
            art = "Nachz." if e.saldo > 0 else "Guth." if e.saldo < 0 else ""
            rows.append([Paragraph(_p(ei["bezeichnung"] or ei["nr"]), s["t"]), Paragraph(_p(e.mv.name), s["t"]),
                         Paragraph(f"{e.monate}/{e.monate_gesamt}", s["tr"]), Paragraph(euro(e.summe_bk), s["tr"]),
                         Paragraph(euro(e.summe_hk), s["tr"]), Paragraph(euro(e.summe_vz), s["tr"]),
                         Paragraph(f"{art} {euro(abs(e.saldo))}".strip(), s["tr"])])
            t_bk += e.summe_bk
            t_hk += e.summe_hk
            t_vz += e.summe_vz
            t_saldo += e.saldo
        rows.append([Paragraph("Summe Mieter", s["tb"]), "", "", Paragraph(euro(t_bk), s["tbr"]),
                     Paragraph(euro(t_hk), s["tbr"]), Paragraph(euro(t_vz), s["tbr"]),
                     Paragraph(("Nachz. " if t_saldo > 0 else "Guth. " if t_saldo < 0 else "") + euro(abs(t_saldo)),
                               s["tbr"])])
        st += [CondPageBreak(45 * mm), Paragraph("Ergebnis je Mieter", s["tb"]), Spacer(1, 1.5 * mm),
               self._tabelle(rows, [20 * mm, 34 * mm, 13 * mm, 24 * mm, 23 * mm, 24 * mm, 32 * mm]), Spacer(1, 6 * mm)]
        # Eigentümer
        leer_bk = sum(daten["leerstand"].values(), 0)
        rows = [[Paragraph("Vom Eigentümer zu tragen", s["th"]), Paragraph("Betrag", s["thr"])],
                self._zw("Betriebskosten für Leerstand", euro(leer_bk))]
        if modus != "keine" and hk:
            rows.append(self._zw("Heizkosten für Leerstand", euro(hk_leer)))
            rows.append(self._zw("Anteil an den CO2-Kosten (CO2KostAufG)", euro(co2_verm)))
        rows.append(self._zw("Summe Eigentümer", euro(leer_bk + hk_leer + co2_verm), True))
        st += [KeepTogether(self._tabelle(rows, [140 * mm, 30 * mm]))]
        doc.build(st)
        writer = PdfWriter()
        writer.append(PdfReader(io.BytesIO(buf.getvalue())))
        stempeln(writer, None)
        ziel.parent.mkdir(parents=True, exist_ok=True)
        with open(ziel, "wb") as f:
            writer.write(f)
        return ziel

    # --- Letzte Seite: Erläuterungen und Abkürzungen
    def _erlaeuterungen(self, hk_programm: bool, mit_hk: bool, sev: bool = False) -> list:
        s = self.s
        tt = ParagraphStyle("et", parent=s["tb"], fontSize=8, leading=11, spaceBefore=5, spaceAfter=1)
        tx = ParagraphStyle("ex", parent=s["n"], fontSize=7.5, leading=10.5)
        abschnitte = [
            ("Abrechnungsgrundlage",
             "Grundlage sind Ihr Mietvertrag, § 556 BGB und die Betriebskostenverordnung (BetrKV)"
             + (", für Heizung und Warmwasser die Heizkostenverordnung (HeizKostenV) und das "
                "CO2-Kostenaufteilungsgesetz (CO2KostAufG)" if hk_programm else "") + "."),
            ("Eigentumswohnung und Hausgeldabrechnung",
             "Die Wohnung gehört zu einer Wohnungseigentümergemeinschaft (WEG). Deren Verwalter rechnet die "
             "Kosten des Hauses jährlich mit dem Eigentümer ab (Hausgeldabrechnung). Daraus werden nur die "
             "umlagefähigen Betriebskosten übernommen, nicht etwa Verwaltervergütung, Instandhaltung oder "
             "Erhaltungsrücklage. Kosten nur für Ihre Wohnung, wie die Grundsteuer, kommen als Einzelbetrag hinzu.")
            if sev else None,
            ("Betriebskosten und Umlageschlüssel",
             "Jede Kostenart wird nach einem Schlüssel auf die Einheiten verteilt: nach Wohn- bzw. Nutzfläche, "
             "Miteigentumsanteilen, Anzahl der Einheiten, Personen, gemessenem Verbrauch oder direkt einer Einheit "
             "zugeordnet. Ihr Anteil ist Ihre Verteilgröße geteilt durch die Summe aller Verteilgrößen."),
            ("Monatsweise Abrechnung und Leerstand",
             "Bei Ein- oder Auszug im Abrechnungszeitraum werden die Kosten nach vollen Monaten aufgeteilt. Kosten "
             "für Zeiten ohne Vermietung trägt der Vermieter."),
        ]
        abschnitte = [a for a in abschnitte if a]
        if hk_programm:
            abschnitte += [
                ("Gesamtkosten der Heizanlage",
                 "Sie bestehen aus den Brennstoff- bzw. Energiekosten und den Heiznebenkosten wie Betriebsstrom, "
                 "Wartung oder Schornsteinfeger. Bei Öl, Flüssiggas und Pellets zählt der tatsächliche Verbrauch: "
                 "Anfangsbestand plus Lieferungen minus Endbestand."),
                ("Heizung und Warmwasser",
                 "Wird das Warmwasser über die Heizanlage erzeugt, werden die Gesamtkosten zuerst in einen Anteil "
                 "Heizung und einen Anteil Warmwasser getrennt (§ 9 HeizKostenV), entweder gemessen oder mit der "
                 "gesetzlichen Formel aus der Warmwassermenge."),
                ("Grund- und Verbrauchskosten",
                 "Ein Teil der Kosten wird nach der Fläche verteilt (Grundkosten), der andere nach dem gemessenen "
                 "Verbrauch (Verbrauchskosten), meist 30 zu 70. Die Grundkosten decken Kosten, die unabhängig vom "
                 "Verbrauch entstehen. Ohne Zähler wird nach der Fläche verteilt."),
                ("Nutzerwechsel und Gradtagszahlen",
                 "Wechselt der Mieter im Jahr, wird der Verbrauch nach einer Zwischenablesung aufgeteilt. Ohne "
                 "Zwischenablesung gelten die Gradtagszahlen: Wintermonate zählen stärker als Sommermonate, weil "
                 "dann mehr geheizt wird. Warmwasser und Grundkosten werden nach Monaten geteilt."),
                ("Schätzung",
                 "Konnte ein Zähler nicht abgelesen werden, wird der Verbrauch nach § 9a HeizKostenV geschätzt, "
                 "zum Beispiel aus früheren Zeiträumen. Geschätzte Werte sind gekennzeichnet."),
                ("CO2-Kosten",
                 "Auf fossile Brennstoffe fällt ein CO2-Preis an. Je schlechter die Energiebilanz des Gebäudes "
                 "(kg CO2 je m² und Jahr), desto mehr davon trägt der Vermieter. Sein Anteil ist von Ihren Kosten "
                 "bereits abgezogen."),
            ]
        elif mit_hk:
            abschnitte.append(("Heiz- und Warmwasserkosten",
                               "Diese Kosten ermittelt der Messdienstleister nach der Heizkostenverordnung. "
                               "Seine Abrechnung liegt bei, der Endbetrag ist hier übernommen."))
        abschnitte += [
            ("Vorauszahlungen und Ergebnis",
             "Von Ihren Kosten werden die im Zeitraum geleisteten Vorauszahlungen abgezogen. Ist das Ergebnis "
             "positiv, ergibt sich eine Nachzahlung, sonst ein Guthaben."),
            ("Haushaltsnahe Dienstleistungen (§ 35a EStG)",
             "Arbeitskosten etwa für Hausreinigung, Gartenpflege oder Wartung können Sie bei Ihrer Einkommensteuer "
             "geltend machen. Ihr Anteil steht in der Einzelaufstellung."),
            ("Belegeinsicht und Einwendungen",
             "Die Belege können Sie nach Terminabsprache bei der Hausverwaltung einsehen. Einwendungen sind "
             "spätestens bis zum Ende des zwölften Monats nach Zugang der Abrechnung mitzuteilen (§ 556 Abs. 3 BGB)."),
        ]
        abk = [("BetrKV", "Betriebskostenverordnung"), ("BGB", "Bürgerliches Gesetzbuch"),
               ("EStG", "Einkommensteuergesetz"), ("BK", "Betriebskosten"), ("VZ", "Vorauszahlungen"),
               ("MEA", "Miteigentumsanteile"), ("m²", "Quadratmeter Fläche")]
        if sev:
            abk += [("WEG", "Wohnungseigentümergemeinschaft")]
        if mit_hk:
            abk += [("HK", "Heiz- und Warmwasserkosten"), ("WW", "Warmwasser")]
        if hk_programm:
            abk += [("HeizKostenV", "Heizkostenverordnung"), ("CO2KostAufG", "CO2-Kostenaufteilungsgesetz"),
                    ("BEHG", "Brennstoffemissionshandelsgesetz"), ("WMZ", "Wärmemengenzähler"),
                    ("kWh", "Kilowattstunde"), ("m³", "Kubikmeter"), ("Hi", "Heizwert des Brennstoffs"),
                    ("‰", "Promille (Tausendstel)"), ("CO2", "Kohlendioxid")]
        spalte_b = 82 * mm
        teile = []
        for titel, text in abschnitte:
            teile.append([Paragraph(_p(titel), tt), Paragraph(_p(text), tx)])
        rows = [[Paragraph(_p(k), s["tb"]), Paragraph(_p(v), s["t"])] for k, v in abk]
        tab = Table(rows, colWidths=[24 * mm, 56 * mm])
        tab.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 2),
                                 ("TOPPADDING", (0, 0), (-1, -1), 1.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.2),
                                 ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINIE)]))
        teile.append([Paragraph("Abkürzungen", tt), Spacer(1, 1 * mm), tab])

        def hoehe(block):
            return sum(f.wrap(spalte_b, 1000)[1] + f.getSpaceBefore() + f.getSpaceAfter() for f in block)
        gesamt = sum(hoehe(b) for b in teile)
        links, rechts, h = [], [], 0
        for b in teile:  # Abschnitte der Reihe nach, bis etwa die Hälfte erreicht ist
            if not rechts and h + hoehe(b) / 2 <= gesamt / 2:
                links.extend(b)
                h += hoehe(b)
            else:
                rechts.extend(b)
        spalten = Table([[links, rechts]], colWidths=[spalte_b + 6 * mm, spalte_b])
        spalten.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                     ("RIGHTPADDING", (0, 0), (0, 0), 6 * mm), ("RIGHTPADDING", (1, 0), (1, 0), 0)]))
        return [PageBreak(), Paragraph("Erläuterungen zur Abrechnung", s["h"]), Spacer(1, 3 * mm), spalten]

    # --- Eigenes Dokument für die Steuererklärung (§ 35a EStG)
    HAUSHALTSNAH_ABS2 = {"8", "9", "10", "14"}  # Reinigung, Müll, Garten, Hauswart: Dienstleistungen

    def hat_par35a(self, erg) -> bool:
        return erg.summe_haushaltsnah > 0

    def par35a_dokument(self, daten: dict, erg, ziel: Path, dok_nr: str = "") -> Path:
        vw, s = self.vw, self.s
        m = daten["mieter"][erg.mv.id]
        einheit = daten["einheiten"][erg.mv.einheit_id]
        objekt, vermieter = daten["objekt"], daten.get("vermieter") or {}
        objekt_text = f"{objekt['strasse']} {objekt['hausnr']}, {objekt['plz']} {objekt['ort']}"
        zeitraum = f"{fmt_datum(daten['beginn'])} bis {fmt_datum(daten['ende'])}"
        einheit_name = daten.get("sev_text") or einheit["bezeichnung"] or einheit["nr"]
        ctx = dict(m=m, objekt=objekt, vermieter=vermieter, heute=date.today(), dok_nr=dok_nr)
        buf = io.BytesIO()
        titel = f"Bescheinigung § 35a EStG {daten['ende'].year} – {m['name']}"
        doc = BaseDocTemplate(buf, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=20 * mm,
                              bottomMargin=30 * mm, title=titel, author=vw.get("firma", ""))
        unten, breite = 30 * mm, A4[0] - 40 * mm
        f1 = Frame(20 * mm, unten, breite, A4[1] - unten - 104 * mm, id="f1", leftPadding=0, rightPadding=0)
        f2 = Frame(20 * mm, unten, breite, A4[1] - unten - 44 * mm, id="f2", leftPadding=0, rightPadding=0)
        doc.addPageTemplates([
            PageTemplate("erste", [f1], onPage=lambda c, d: self._erste_seite(c, d, ctx)),
            PageTemplate("folge", [f2], onPage=lambda c, d: self._fuss(c, d, vermieter)),
        ])
        art = {k.id: k.kostenart for k in daten["kosten"]}
        abs2 = [z for z in erg.zeilen if z.haushaltsnah and art.get(z.kosten_id) in self.HAUSHALTSNAH_ABS2]
        abs3 = [z for z in erg.zeilen if z.haushaltsnah and art.get(z.kosten_id) not in self.HAUSHALTSNAH_ABS2]
        st = [NextPageTemplate("folge"),
              Paragraph(f"Bescheinigung über Aufwendungen nach § 35a EStG {daten['ende'].year}", s["b"]),
              Paragraph(_p(f"{objekt_text} · {einheit_name} · Zeitraum {zeitraum}"), s["k"]), Spacer(1, 6 * mm),
              Paragraph(_p(anrede(m)), s["n"]), Spacer(1, 2.5 * mm),
              Paragraph(_p(f"für Ihre Einkommensteuererklärung bescheinigen wir Ihnen die auf Ihre Mieteinheit "
                           f"{einheit_name} entfallenden Arbeitskosten aus der Betriebskostenabrechnung für den "
                           f"Zeitraum {zeitraum}. Die Beträge enthalten die Umsatzsteuer, Material- und "
                           "Warenkosten sind nicht enthalten. Alle Zahlungen sind unbar erfolgt."), s["n"]),
              Spacer(1, 5 * mm)]
        for titel_abschnitt, zeilen in (("Haushaltsnahe Dienstleistungen (§ 35a Abs. 2 EStG)", abs2),
                                        ("Handwerkerleistungen (§ 35a Abs. 3 EStG)", abs3)):
            if not zeilen:
                continue
            rows = [[Paragraph("Kostenart", s["th"]), Paragraph("Arbeitskosten gesamt", s["thr"]),
                     Paragraph("Ihr Anteil", s["thr"])]]
            for z in zeilen:
                gesamt_hn = next((k.haushaltsnah for k in daten["kosten"] if k.id == z.kosten_id), 0)
                rows.append([Paragraph(_p(z.bezeichnung), s["t"]), Paragraph(euro(gesamt_hn), s["tr"]),
                             Paragraph(euro(z.haushaltsnah), s["tr"])])
            rows.append([Paragraph("Summe", s["tb"]), "",
                         Paragraph(euro(sum((z.haushaltsnah for z in zeilen), 0)), s["tbr"])])
            st += [KeepTogether([Paragraph(titel_abschnitt, s["tb"]), Spacer(1, 2 * mm),
                                 self._tabelle(rows, [100 * mm, 40 * mm, 30 * mm])]), Spacer(1, 6 * mm)]
        st += [self._tabelle([[Paragraph("Ihre Arbeitskosten insgesamt", s["tb"]),
                               Paragraph(euro(erg.summe_haushaltsnah), s["tbr"])]], [140 * mm, 30 * mm], kopf=False),
               Spacer(1, 5 * mm),
               Paragraph("Die Aufteilung auf die Mieteinheiten erfolgt nach den Umlageschlüsseln der "
                         "Betriebskostenabrechnung. Ob und in welcher Höhe sich die Aufwendungen steuerlich auswirken, "
                         "klären Sie bitte mit Ihrem Finanzamt oder Ihrer steuerlichen Beratung.", s["k"]),
               Spacer(1, 8 * mm), Paragraph(_p(vw.get("text_gruss") or STANDARD_TEXTE["text_gruss"]), s["n"]),
               Spacer(1, 6 * mm), Paragraph(_p(vw.get("ansprechpartner") or vw.get("firma") or ""), s["tb"])]
        if vw.get("firma"):
            st.append(Paragraph(_p(f"{vw['firma']} im Auftrag von {vermieter.get('name', 'dem Vermieter')}"), s["k"]))
        doc.build(st)
        writer = PdfWriter()
        writer.append(PdfReader(io.BytesIO(buf.getvalue())))
        stempeln(writer, f"{dok_nr}-35a" if dok_nr else None)
        writer.add_metadata({"/Title": titel, "/Author": vw.get("firma", "")})
        ziel.parent.mkdir(parents=True, exist_ok=True)
        with open(ziel, "wb") as f:
            writer.write(f)
        return ziel


def Decimal_null():
    from decimal import Decimal
    return Decimal(0)


def _dz(x):
    try:
        return float(str(x).replace(",", ".")) if x not in (None, "") else 0
    except ValueError:
        return 0


def _datum(x):
    from .service import parse_datum
    return parse_datum(x)
