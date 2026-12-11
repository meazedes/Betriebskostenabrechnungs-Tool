"""Erzeugt bkabrechnung/assets/plz_de.tsv aus GeoNames (DE.zip, Lizenz CC BY 4.0). Läuft im Build."""
import io
import sys
import urllib.request
import zipfile
from pathlib import Path

ziel = Path(__file__).resolve().parent.parent / "bkabrechnung" / "assets" / "plz_de.tsv"
daten = urllib.request.urlopen("https://download.geonames.org/export/zip/DE.zip", timeout=60).read()
text = zipfile.ZipFile(io.BytesIO(daten)).read("DE.txt").decode("utf-8")
paare = set()
for zeile in text.splitlines():
    t = zeile.split("\t")
    if len(t) > 2 and t[1] and t[2]:
        paare.add((t[1], t[2]))
ziel.write_text("\n".join(f"{p}\t{o}" for p, o in sorted(paare)), encoding="utf-8")
print(f"{len(paare)} PLZ/Ort-Paare geschrieben", file=sys.stderr)
