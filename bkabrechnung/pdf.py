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
                                TableStyle, NextPageTemplate, PageBreak, KeepTogether)
from xml.sax.saxutils import escape

from . import ressource
from .katalog import SCHLUESSEL
from .service import euro, fmt_datum, zahl

KOENIGSBLAU = colors.HexColor("#1A2A80")
TIEFBLAU = colors.HexColor("#050E3C")
ORANGE = colors.HexColor("#F25E0D")
GRAU = colors.HexColor("#6B7280")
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


def stempeln(writer: PdfWriter, dok_nr: str):
    """Setzt auf jede Seite links mittig senkrecht die Dokumentnummer mit Seitenzähler (…-01, …-02)."""
    from reportlab.pdfgen import canvas as rl_canvas
    for i, seite in enumerate(writer.pages, start=1):
        box = seite.mediabox
        b, h = float(box.width), float(box.height)
        puffer = io.BytesIO()
        c = rl_canvas.Canvas(puffer, pagesize=(b, h))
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
            ("Dokument-Nr.", [ctx.get("dok_nr") or ""]),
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
        if not self.mit_hk and not vw.get("text_einleitung"):
            tx["text_einleitung"] = ("anbei erhalten Sie die Abrechnung der Betriebskosten für den Zeitraum {zeitraum} "
                                     "für Ihre Mieteinheit {einheit}, {objekt}. Die Einzelaufstellung liegt bei.")
        konto = ", ".join(x for x in (vermieter.get("kontoinhaber") or vermieter.get("name"),
                                      f"IBAN {vermieter['iban']}" if vermieter.get("iban") else "",
                                      vermieter.get("bank")) if x)
        einheit_name = einheit["bezeichnung"] or einheit["nr"]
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
        f1 = Frame(20 * mm, unten, breite, A4[1] - unten - 100 * mm, id="f1", leftPadding=0, rightPadding=0)
        f2 = Frame(20 * mm, unten, breite, A4[1] - unten - 35 * mm, id="f2", leftPadding=0, rightPadding=0)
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
        st += [Spacer(1, 8 * mm), Paragraph("Hinweise zur Abrechnung", s["tb"]), Spacer(1, 1 * mm),
               Paragraph("Die Kosten werden nach dem angegebenen Umlageschlüssel auf die Einheiten verteilt. "
                         "Bei einem Mieterwechsel erfolgt die Aufteilung monatsweise. Kosten für Zeiten ohne "
                         "Vermietung trägt der Vermieter."
                         + (" Die Heiz- und Warmwasserkosten ermittelt der Messdienstleister nach der "
                            "Heizkostenverordnung. Seine Abrechnung liegt bei." if self.mit_hk else ""), s["k"])]
        doc.build(st)

        writer = PdfWriter()
        writer.append(PdfReader(io.BytesIO(buf.getvalue())))
        if hk_pdf and Path(hk_pdf).exists():
            writer.append(PdfReader(hk_pdf))
        if dok_nr:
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
            else:
                st = 1 if z.schluessel == "personen" else 2
                gesamt = f"{zahl(z.basis_gesamt, st)} {einh}".strip()
                anteil = f"{zahl(z.basis_anteil, st)} {einh}".strip()
                mon = f"{z.monate}/{z.monate_gesamt}"
            rows.append([Paragraph(_p(z.bezeichnung), s["t"]), Paragraph(euro(z.gesamtbetrag), s["tr"]),
                         Paragraph(_p(z.schluessel_text), s["t"]), Paragraph(gesamt, s["tr"]),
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
            rows.append([Paragraph("Heiz- und Warmwasserkosten laut Heizkostenabrechnung (Anlage)", s["t"]),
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
