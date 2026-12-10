"""Pfade zu mitgelieferten Dateien, auch in der gebauten .exe (PyInstaller)."""
import sys
from pathlib import Path


def pfad(*teile) -> Path:
    basis = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return basis / "bkabrechnung" / "assets" / Path(*teile)
