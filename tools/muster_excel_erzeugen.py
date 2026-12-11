from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.comments import Comment

F="Arial"
H=Font(name=F,bold=True,color="FFFFFF",size=10); HF=PatternFill("solid",fgColor="4A4F55")
N=Font(name=F,size=10); B=Font(name=F,size=10,bold=True); EX=Font(name=F,size=10,color="0000FF")
INP=PatternFill("solid",fgColor="FFF9DB"); GR=Font(name=F,size=9,color="6B6F75")
thin=Side(style="thin",color="D0D3D6"); BD=Border(top=thin,bottom=thin,left=thin,right=thin)
wb=Workbook()

# Anleitung
a=wb.active; a.title="Anleitung"
lines=[("Muster-Import: Objektstammdaten für die Betriebskostenabrechnung",Font(name=F,size=14,bold=True)),
("Version 1.2 · Stand 10.12.2026",GR),("",N),
("So wird die Datei verwendet",B),
("1. Pro Objekt (Wirtschaftseinheit) eine Datei. Blattnamen und Spaltenüberschriften NICHT ändern – das Programm erkennt sie daran.",N),
("2. Blatt „Objekt“: nur Spalte B (gelb) ausfüllen. Pflichtfelder sind in Spalte C mit „ja“ gekennzeichnet.",N),
("3. Blatt „Einheiten“: eine Zeile pro Einheit (Wohnung, Gewerbe, Garage, Stellplatz …), ab Zeile 2. Die blauen Beispielzeilen löschen bzw. überschreiben.",N),
("4. Auswahlfelder (Einheitsart, ja/nein usw.) nur mit den Werten aus Blatt „Listen“ füllen.",N),
("5. Eine Datei je Objekt. Der Vermieter (Eigentümer) wird über seinen Namen wiedererkannt; Bankverbindung und Kontaktdaten werden dabei aktualisiert.",N),
("6. Zahlen ohne Einheit eintragen (z. B. 72,5 statt „72,5 m²“). Datum als TT.MM.JJJJ.",N),
("7. Mieter, Vorauszahlungen und Kosten werden NICHT hier, sondern im Programm erfasst.",N),
("",N),
("Farben",B),
("Gelb hinterlegt = Eingabefeld · Blaue Schrift = Beispielwert (ersetzen)",N),
("",N),
("Vorlage für den KI-Export aus der Verwaltungssoftware (kopieren und anpassen)",B),
("„Exportiere die Stammdaten des Objekts [Objektname] als Excel-Datei exakt im Aufbau dieser Musterdatei: "
 "Blatt ‚Objekt‘ mit den Feldern in Spalte A und den Werten in Spalte B, Blatt ‚Einheiten‘ mit genau diesen Spaltenüberschriften "
 "in Zeile 1 und einer Zeile pro Einheit. Flächen in m² als Zahl, Datumsangaben als TT.MM.JJJJ. Keine weiteren Blätter oder Spalten hinzufügen.“",N),
]
for i,(t,f) in enumerate(lines,1):
    c=a.cell(row=i,column=1,value=t); c.font=f; c.alignment=Alignment(wrap_text=True,vertical="top")
a.column_dimensions["A"].width=120
a.row_dimensions[17].height=60

# Objekt
o=wb.create_sheet("Objekt")
hdr=["Feld","Wert","Pflicht","Erläuterung"]
for j,h in enumerate(hdr,1):
    c=o.cell(row=1,column=j,value=h); c.font=H; c.fill=HF; c.border=BD
fields=[
("Objekt-Nr","1042","ja","Interne Objektnummer aus der Verwaltungssoftware"),
("Objektbezeichnung","Lindenstraße 12","nein","Anzeigename. Leer = wird aus der Adresse gebildet"),
("Straße","Lindenstraße","ja",""),
("Hausnummer","12","ja",""),
("PLZ","50667","ja","Als Text, damit führende Nullen erhalten bleiben"),
("Ort","Köln","ja",""),
("Ortsteil","Altstadt-Nord","nein",""),
("Objektart","MFH","ja","MFH = Mehrfamilienhaus, EFH = Einfamilienhaus"),
("Baujahr","1965","nein",""),
("Anzahl Einheiten","4","ja","Muss zur Zeilenanzahl im Blatt „Einheiten“ passen (Kontrolle beim Import)"),
("Anzahl Gebäude","1","nein","Bei mehreren Häusern in einer Wirtschaftseinheit"),
("Grundstücksfläche m²","640","nein",""),
("Vermieter Name","Müller Grundbesitz GmbH","ja","Eigentümer/Vermieter, in dessen Namen abgerechnet wird. Erscheint im Briefkopf"),
("Vermieter Namenszusatz","z. Hd. Herrn Peter Müller","nein","Zweite Namenszeile, z. B. Ehepartner oder Ansprechpartner"),
("Vermieter Straße + Nr.","Domplatz 3","ja",""),
("Vermieter PLZ","50667","ja",""),
("Vermieter Ort","Köln","ja",""),
("Vermieter Telefon","0221 123456","nein",""),
("Vermieter E-Mail","info@mueller-grundbesitz.de","nein",""),
("Kontoinhaber","Müller Grundbesitz GmbH","ja","Konto für Nachzahlungen der Mieter"),
("IBAN","DE12 3705 0198 0012 3456 78","ja",""),
("BIC","COLSDE33XXX","nein",""),
("Bank","Sparkasse KölnBonn","nein",""),
("Heizungsart","Zentralheizung Gas","ja","Siehe Blatt „Listen“"),
("Warmwasser zentral","ja","ja","ja = Warmwasserkosten nach HeizkostenV"),
("Heizkostendienstleister","ista","ja","Messdienstleister laut Blatt „Listen“, oder „Kein Messdienstleister“"),
("Liegenschafts-Nr. Dienstleister","123456789","nein","Für die Zuordnung der Heizkostenabrechnung"),
("Grundsteuer-Aktenzeichen","214/123/45678","nein",""),
("Abrechnungszeitraum Beginn","01.01.2025","ja","TT.MM.JJJJ"),
("Abrechnungszeitraum Ende","31.12.2025","ja","TT.MM.JJJJ, max. 12 Monate (§ 556 Abs. 3 BGB)"),
("Bemerkung","","nein",""),
]
for i,(k,v,p,e) in enumerate(fields,2):
    o.cell(row=i,column=1,value=k).font=B
    c=o.cell(row=i,column=2,value=v); c.font=EX; c.fill=INP; c.number_format="@"
    o.cell(row=i,column=3,value=p).font=N
    o.cell(row=i,column=4,value=e).font=GR
    for j in range(1,5): o.cell(row=i,column=j).border=BD
for col,w in zip("ABCD",[32,30,9,70]): o.column_dimensions[col].width=w
o.freeze_panes="A2"

# Listen
l=wb.create_sheet("Listen")
lists={
"Einheitsart":["Wohnung","Gewerbe","Büro","Praxis","Laden","Garage","Stellplatz","Tiefgaragenstellplatz","Keller","Lager","Hausmeisterwohnung","Sonstiges"],
"Objektart":["MFH","EFH"],
"Messdienstleister":["Kein Messdienstleister","ista","Techem","Brunata-Metrona","Minol","Kalorimeta","KALO","Sonstiger"],
"Heizungsart":["Zentralheizung Gas","Zentralheizung Öl","Fernwärme","Wärmepumpe","Pellets/Holz","Etagenheizung","Wärmecontracting","Keine Zentralheizung"],
"Geschoss":["UG","EG","1. OG","2. OG","3. OG","4. OG","5. OG","6. OG","DG","Spitzboden","Außen"],
"Lage":["links","mitte","rechts","vorne","hinten","vorne links","vorne rechts","hinten links","hinten rechts"],
"ja_nein":["ja","nein"],
}
for j,(k,vals) in enumerate(lists.items(),1):
    c=l.cell(row=1,column=j,value=k); c.font=H; c.fill=HF
    for i,v in enumerate(vals,2): l.cell(row=i,column=j,value=v).font=N
    l.column_dimensions[chr(64+j)].width=26
def rng(name):
    j=list(lists).index(name)+1; col=chr(64+j); return f"=Listen!${col}$2:${col}${len(lists[name])+1}"

# Einheiten
e=wb.create_sheet("Einheiten",2)
cols=[("Einheit-Nr",10,"Eindeutige Nummer innerhalb des Objekts, z. B. 01"),
("Bezeichnung",18,"z. B. „Whg. 01“ oder „Laden EG“"),
("Einheitsart",18,"Siehe Blatt „Listen“"),
("Gebäude",10,"Nur bei mehreren Gebäuden, sonst leer"),
("Geschoss",10,"Siehe Blatt „Listen“"),
("Lage",12,"Siehe Blatt „Listen“"),
("Zimmer",8,"Anzahl Zimmer"),
("Wohnfläche m²",13,"Wohnfläche nach WoFlV, Standard-Umlageschlüssel (§ 556a Abs. 1 BGB)"),
("Nutzfläche m²",13,"Bei Gewerbe/Garage/Keller, falls keine Wohnfläche"),
("Beheizte Fläche m²",14,"Fläche für Heizkosten-Grundkosten, falls abweichend; sonst leer"),
("MEA",9,"Miteigentumsanteile (optional, z. B. für Kosten nach MEA)"),
("Nutzer-Nr. Heizkostendienstleister",20,"Nutzernummer laut ista/Techem o. ä. – für die automatische Zuordnung der Heizkosten-PDF"),
("Kaltwasserzähler-Nr.",18,"Mehrere Zähler mit ; trennen"),
("Warmwasserzähler-Nr.",18,"Mehrere Zähler mit ; trennen"),
("Stromzähler-Nr.",16,"Optional"),
("Umsatzsteuerpflichtig",13,"ja = Gewerbe mit USt-Option"),
("Bemerkung",30,""),
]
for j,(h,w,cm) in enumerate(cols,1):
    c=e.cell(row=1,column=j,value=h); c.font=H; c.fill=HF; c.border=BD
    c.alignment=Alignment(wrap_text=True,vertical="center")
    if cm: c.comment=Comment(cm,"Muster")
    e.column_dimensions[c.column_letter].width=w
e.row_dimensions[1].height=42
ex=[["01","Whg. 01","Wohnung","","EG","links",3,72.5,None,None,180,"001","KW-11223;KW-11224","WW-33445","","nein",""],
    ["02","Whg. 02","Wohnung","","EG","rechts",2,54.0,None,None,135,"002","KW-11225","WW-33446","","nein",""],
    ["03","Laden EG","Gewerbe","","EG","mitte",None,None,95.0,95.0,240,"003","KW-11226","","","ja","Bäckerei"],
    ["G1","Garage 1","Garage","","Außen","",None,None,18.0,None,10,"","","","","nein","Keine Heizkosten"]]
for i,row in enumerate(ex,2):
    for j,v in enumerate(row,1):
        c=e.cell(row=i,column=j,value=v); c.font=EX; c.border=BD
        if j in (1,12,13,14,15): c.number_format="@"
        if j in (8,9,10): c.number_format="#,##0.00"
for i in range(len(ex)+2,202):
    for j in range(1,len(cols)+1):
        c=e.cell(row=i,column=j); c.fill=INP; c.font=N; c.border=BD
        if j in (1,12,13,14,15): c.number_format="@"
        if j in (8,9,10): c.number_format="#,##0.00"
e.freeze_panes="C2"
def dv(sheet,formula,ref):
    d=DataValidation(type="list",formula1=formula,allow_blank=True); sheet.add_data_validation(d); d.add(ref)
dv(e,rng("Einheitsart"),"C2:C201"); dv(e,rng("Geschoss"),"E2:E201"); dv(e,rng("Lage"),"F2:F201"); dv(e,rng("ja_nein"),"P2:P201")
d=DataValidation(type="decimal",operator="greaterThanOrEqual",formula1="0",allow_blank=True); e.add_data_validation(d); d.add("H2:K201")
rows={o.cell(row=i,column=1).value:i for i in range(2,o.max_row+1)}
dv(o,rng("Objektart"),f"B{rows['Objektart']}"); dv(o,rng("Heizungsart"),f"B{rows['Heizungsart']}"); dv(o,rng("Messdienstleister"),f"B{rows['Heizkostendienstleister']}"); dv(o,rng("ja_nein"),f"B{rows['Warmwasser zentral']}")
wb.save("vorlagen/Muster_Stammdaten_Import.xlsx")
