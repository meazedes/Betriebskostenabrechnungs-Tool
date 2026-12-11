"""Automatische Updates aus den GitHub-Releases des privaten Repositorys.

Der Zugangsschlüssel (fine-grained Token, nur Lesezugriff auf dieses Repository) liegt ausschließlich
lokal in der Datenbank, unter Windows zusätzlich mit DPAPI für das Benutzerkonto verschlüsselt.
Abgefragt werden nur die Release-Informationen. Es werden keine Daten aus dem Programm gesendet.
Vor jeder Installation wird die Datenbank gesichert; die Daten in %APPDATA% bleiben unverändert.
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

from . import __version__

REPO = "meazedes/Betriebskostenabrechnungs-Tool"
API = f"https://api.github.com/repos/{REPO}"
ASSET = "Betriebskostenabrechnung-Windows.zip"

try:
    from ._build import BUILD  # wird im Build erzeugt
except ImportError:  # Entwicklung
    BUILD = 0


def aktuelle_version() -> tuple[tuple[int, ...], int]:
    return tuple(int(x) for x in __version__.split(".")), int(BUILD)


def version_aus_tag(tag: str):
    m = re.match(r"v(\d+(?:\.\d+)*)-build(\d+)", tag or "")
    if not m:
        return None
    return tuple(int(x) for x in m.group(1).split(".")), int(m.group(2))


def version_text(v) -> str:
    return ".".join(map(str, v[0])) + (f" (Build {v[1]})" if v[1] else "")


# --- Token sicher ablegen (Windows DPAPI, sonst Base64)
def _dpapi(daten: bytes, schuetzen: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    ein = BLOB(len(daten), ctypes.create_string_buffer(daten, len(daten)))
    aus = BLOB()
    crypt = ctypes.windll.crypt32
    fn = crypt.CryptProtectData if schuetzen else crypt.CryptUnprotectData
    if not fn(ctypes.byref(ein), None, None, None, None, 0, ctypes.byref(aus)):
        raise OSError("DPAPI fehlgeschlagen")
    try:
        return ctypes.string_at(aus.pbData, aus.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(aus.pbData)


def token_speichern(db, token: str):
    token = (token or "").strip()
    if not token:
        db.setze_einstellung("update_token", "")
        return
    if sys.platform == "win32":
        wert = "dpapi:" + base64.b64encode(_dpapi(token.encode(), True)).decode()
    else:
        wert = "b64:" + base64.b64encode(token.encode()).decode()
    db.setze_einstellung("update_token", wert)


def token_laden(db) -> str:
    wert = db.einstellung("update_token", "")
    try:
        if wert.startswith("dpapi:"):
            return _dpapi(base64.b64decode(wert[6:]), False).decode()
        if wert.startswith("b64:"):
            return base64.b64decode(wert[4:]).decode()
    except Exception:
        return ""
    return ""


# --- GitHub
class UpdateFehler(Exception):
    pass


def _anfrage(url: str, token: str, accept="application/vnd.github+json"):
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {token}", "Accept": accept, "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "Betriebskostenabrechnung-Updater"})
    return req


def neueste_version(token: str) -> dict | None:
    """Liefert {"version", "tag", "asset_url", "notiz"} wenn eine neuere Version vorliegt, sonst None."""
    try:
        with urllib.request.urlopen(_anfrage(f"{API}/releases/latest", token), timeout=10) as r:
            rel = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise UpdateFehler("Der Zugangsschlüssel ist ungültig oder abgelaufen. Bitte in den Einstellungen erneuern.")
        if e.code == 404:
            raise UpdateFehler("Das Repository ist mit diesem Zugangsschlüssel nicht erreichbar. "
                               "Bitte prüfen, ob der Schlüssel für dieses Repository freigegeben ist.")
        raise UpdateFehler(f"GitHub antwortet mit Fehler {e.code}.")
    except OSError:
        raise UpdateFehler("Keine Verbindung zu GitHub. Bitte Internetverbindung prüfen.")
    v = version_aus_tag(rel.get("tag_name", ""))
    asset = next((a for a in rel.get("assets", []) if a.get("name") == ASSET), None)
    if not v or not asset or v <= aktuelle_version():
        return None
    return {"version": v, "tag": rel["tag_name"], "asset_url": asset["url"], "groesse": asset.get("size", 0),
            "notiz": rel.get("body") or ""}


class _KeinRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def herunterladen(info: dict, token: str, fortschritt=None) -> Path:
    """Lädt die ZIP, entpackt sie in einen temporären Ordner und gibt den Pfad der neuen .exe zurück."""
    opener = urllib.request.build_opener(_KeinRedirect)
    try:
        r = opener.open(_anfrage(info["asset_url"], token, "application/octet-stream"), timeout=30)
        ziel_url = None
    except urllib.error.HTTPError as e:
        if e.code in (301, 302, 303, 307, 308):
            ziel_url = e.headers.get("Location")
            r = None
        else:
            raise UpdateFehler(f"Download fehlgeschlagen (Fehler {e.code}).")
    if ziel_url:  # Weiterleitung zum Dateispeicher: ohne Zugangsschlüssel abrufen
        r = urllib.request.urlopen(urllib.request.Request(ziel_url, headers={"User-Agent": "Betriebskostenabrechnung"}),
                                   timeout=30)
    puffer = io.BytesIO()
    gesamt = int(r.headers.get("Content-Length") or info.get("groesse") or 0)
    while True:
        block = r.read(256 * 1024)
        if not block:
            break
        puffer.write(block)
        if fortschritt and gesamt:
            fortschritt(int(puffer.tell() * 100 / gesamt))
    ordner = Path(tempfile.mkdtemp(prefix="bk_update_"))
    with zipfile.ZipFile(puffer) as z:
        z.extractall(ordner)
    exe = ordner / "Betriebskostenabrechnung.exe"
    if not exe.exists():
        raise UpdateFehler("Im Download wurde keine Programmdatei gefunden.")
    return exe


def datenbank_sichern(db_pfad: Path) -> Path:
    ordner = db_pfad.parent / "Sicherungen"
    ordner.mkdir(exist_ok=True)
    ziel = ordner / f"daten_vor_update_{__version__}_{datetime.now():%Y-%m-%d_%H%M}.sqlite"
    shutil.copy2(db_pfad, ziel)
    return ziel


def installieren_und_neustarten(neue_exe: Path):
    """Ersetzt die laufende .exe nach dem Beenden und startet neu (nur in der gebauten Version)."""
    if not getattr(sys, "frozen", False):
        raise UpdateFehler("Updates lassen sich nur in der installierten .exe einspielen.")
    alt = Path(sys.executable)
    skript = Path(tempfile.gettempdir()) / "bk_update.cmd"
    skript.write_text(
        "@echo off\r\n"
        ":warte\r\n"
        "timeout /t 1 /nobreak >nul\r\n"
        f'copy /y "{neue_exe}" "{alt}" >nul 2>&1 || goto warte\r\n'
        f'start "" "{alt}"\r\n'
        f'rmdir /s /q "{neue_exe.parent}"\r\n'
        'del "%~f0"\r\n', encoding="cp1252")
    subprocess.Popen(["cmd", "/c", str(skript)], creationflags=0x08000000, close_fds=True)  # ohne Fenster
