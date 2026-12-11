"""Ruhiges Erscheinungsbild nach dem Stockhausen-Designsystem."""
from PySide6.QtGui import QFontDatabase, QFont

from .. import ressource

KOENIGSBLAU = "#1A2A80"
TIEFBLAU = "#050E3C"
ORANGE = "#F25E0D"
GRAU_050 = "#F5F5F7"
GRAU_100 = "#EEEFF2"
GRAU_200 = "#E3E5EA"
GRAU_300 = "#C8CCD4"
GRAU_500 = "#6B7280"
BLAU_050 = "#F2F3FA"
BLAU_100 = "#E4E7F3"
BLAU_300 = "#9AA3D6"

QSS = f"""
* {{ font-family: "Poppins"; font-size: 10pt; color: {TIEFBLAU}; }}
QMainWindow, QDialog {{ background: {GRAU_050}; }}
QWidget#Seitenleiste {{ background: #FFFFFF; border-right: 1px solid {GRAU_200}; }}
QWidget#Inhalt {{ background: {GRAU_050}; }}
QLabel#Titel {{ font-size: 16pt; font-weight: 600; color: {KOENIGSBLAU}; }}
QLabel#Untertitel {{ color: {GRAU_500}; font-size: 9pt; }}
QLabel#Abschnitt {{ font-size: 11pt; font-weight: 600; color: {KOENIGSBLAU}; padding-top: 4px; }}
QLabel#Hinweis {{ color: {GRAU_500}; font-size: 9pt; }}
QLabel#Warnung {{ background: #FEF1E6; border: 1px solid #FBC29D; border-radius: 6px; padding: 8px; }}

/* Karten der Einheiten: Hover und Auswahl deutlich sichtbar */
QFrame#Karte {{ background: #FFFFFF; border: 1px solid {GRAU_200}; border-radius: 10px; }}
QFrame#Karte:hover {{ background: {BLAU_050}; border: 1px solid {BLAU_300}; }}
QFrame#Karte[aktiv="true"] {{ background: {BLAU_100}; border: 2px solid {KOENIGSBLAU}; }}
QFrame#Panel {{ background: #FFFFFF; border: 1px solid {GRAU_200}; border-radius: 10px; }}

QLineEdit, QComboBox, QDateEdit, QSpinBox, QDoubleSpinBox, QPlainTextEdit {{
  background: #FFFFFF; border: 1px solid {GRAU_300}; border-radius: 6px; padding: 5px 8px; min-height: 20px; }}
QLineEdit:hover, QComboBox:hover, QDateEdit:hover, QDoubleSpinBox:hover, QPlainTextEdit:hover {{ border-color: {BLAU_300}; }}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QPlainTextEdit:focus, QDoubleSpinBox:focus {{
  border: 2px solid {KOENIGSBLAU}; padding: 4px 7px; }}
QLineEdit:read-only {{ background: {GRAU_050}; color: {GRAU_500}; }}
QComboBox QAbstractItemView {{ background: #FFFFFF; border: 1px solid {GRAU_300}; outline: 0; padding: 4px; }}
QComboBox QAbstractItemView::item {{ min-height: 28px; padding: 2px 8px; }}
QComboBox QAbstractItemView::item:hover {{ background: {BLAU_050}; color: {KOENIGSBLAU}; }}
QComboBox QAbstractItemView::item:selected {{ background: {KOENIGSBLAU}; color: #FFFFFF; }}

/* Buttons: gleiche Schriftstärke in allen Zuständen, damit nichts abgeschnitten wird */
QPushButton {{ background: #FFFFFF; border: 1px solid {GRAU_300}; border-radius: 6px; padding: 7px 14px;
  font-weight: 500; }}
QPushButton:hover {{ background: {BLAU_050}; border-color: {KOENIGSBLAU}; color: {KOENIGSBLAU}; }}
QPushButton:pressed {{ background: {BLAU_100}; }}
QPushButton:disabled {{ color: {GRAU_300}; border-color: {GRAU_200}; }}
QPushButton#Primaer {{ background: {KOENIGSBLAU}; color: #FFFFFF; border: 1px solid {KOENIGSBLAU}; }}
QPushButton#Primaer:hover {{ background: #0E1759; border-color: #0E1759; color: #FFFFFF; }}
QPushButton#Primaer:pressed {{ background: {TIEFBLAU}; }}
QPushButton#Leise {{ border: none; color: {KOENIGSBLAU}; background: transparent; padding: 6px 8px; }}
QPushButton#Leise:hover {{ background: {BLAU_050}; border-radius: 6px; }}

/* Reiter: ausgewählter Reiter mit Fläche und oranger Linie */
QPushButton#Reiter {{ border: none; border-bottom: 3px solid transparent; border-radius: 0;
  border-top-left-radius: 6px; border-top-right-radius: 6px; padding: 8px 16px; margin-right: 4px;
  background: transparent; color: {GRAU_500}; font-weight: 500; }}
QPushButton#Reiter:hover {{ background: {BLAU_050}; color: {KOENIGSBLAU}; }}
QPushButton#Reiter:checked {{ background: {BLAU_100}; color: {KOENIGSBLAU}; border-bottom: 3px solid {ORANGE}; }}

QListWidget {{ background: #FFFFFF; border: 1px solid {GRAU_200}; border-radius: 8px; padding: 4px; outline: 0; }}
QListWidget::item {{ padding: 8px; border-radius: 6px; border-left: 3px solid transparent; }}
QListWidget::item:hover {{ background: {BLAU_050}; color: {KOENIGSBLAU}; }}
QListWidget::item:selected {{ background: {BLAU_100}; color: {KOENIGSBLAU}; border-left: 3px solid {ORANGE}; }}
QTableWidget {{ background: #FFFFFF; border: 1px solid {GRAU_200}; border-radius: 8px; gridline-color: {GRAU_100};
  selection-background-color: {BLAU_100}; selection-color: {KOENIGSBLAU}; }}
QTableWidget::item:hover {{ background: {BLAU_050}; }}
QHeaderView::section {{ background: #FFFFFF; color: {GRAU_500}; border: none; border-bottom: 1px solid {GRAU_200};
  padding: 6px; font-size: 9pt; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox:hover {{ color: {KOENIGSBLAU}; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QToolTip {{ background: #FFFFFF; border: 1px solid {GRAU_300}; padding: 4px; }}
"""


def lade_schrift(app):
    for datei in ("Poppins-Regular.ttf", "Poppins-Medium.ttf", "Poppins-Bold.ttf"):
        QFontDatabase.addApplicationFont(str(ressource.pfad("fonts", datei)))
    f = QFont("Poppins", 10)
    app.setFont(f)
    app.setStyleSheet(QSS)
