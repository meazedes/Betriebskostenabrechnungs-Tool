# Betriebskostenabrechnung

Offline-Windows-Programm zur Erstellung von Betriebs- und Heizkostenabrechnungen (BetrKV/HeizkostenV)
im Design der Stockhausen Hausverwaltung. Python 3.13, PySide6, reportlab, pypdf.

- Bedienung: siehe [ANLEITUNG.md](ANLEITUNG.md)
- Entwicklung: `pip install -r requirements-dev.txt`, Start mit `python start.py`, Tests mit `pytest`
- Die .exe baut GitHub Actions bei jedem Push auf `main` (Artefakt) und bei einem Tag `v*` (Release).
