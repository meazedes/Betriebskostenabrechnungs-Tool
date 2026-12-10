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
QFrame#Karte {{ background: #FFFFFF; border: 1px solid {GRAU_200}; border-radius: 10px; }}
QFrame#Karte:hover {{ border-color: {GRAU_300}; }}
QFrame#Karte[aktiv="true"] {{ border: 2px solid {KOENIGSBLAU}; }}
QFrame#Panel {{ background: #FFFFFF; border: 1px solid {GRAU_200}; border-radius: 10px; }}
QLineEdit, QComboBox, QDateEdit, QSpinBox, QDoubleSpinBox, QPlainTextEdit {{
  background: #FFFFFF; border: 1px solid {GRAU_300}; border-radius: 6px; padding: 5px 8px; min-height: 20px; }}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QPlainTextEdit:focus, QDoubleSpinBox:focus {{
  border: 1px solid {KOENIGSBLAU}; }}
QLineEdit:read-only {{ background: {GRAU_050}; color: {GRAU_500}; }}
QPushButton {{ background: #FFFFFF; border: 1px solid {GRAU_300}; border-radius: 6px; padding: 6px 14px; }}
QPushButton:hover {{ background: {GRAU_050}; border-color: {GRAU_500}; }}
QPushButton:disabled {{ color: {GRAU_300}; }}
QPushButton#Primaer {{ background: {KOENIGSBLAU}; color: #FFFFFF; border: 1px solid {KOENIGSBLAU}; font-weight: 600; }}
QPushButton#Primaer:hover {{ background: #141F6D; }}
QPushButton#Leise {{ border: none; color: {KOENIGSBLAU}; background: transparent; padding: 4px 6px; }}
QPushButton#Leise:hover {{ text-decoration: underline; }}
QPushButton#Nav {{ border: none; border-radius: 6px; text-align: left; padding: 8px 12px; background: transparent; }}
QPushButton#Nav:hover {{ background: {GRAU_050}; }}
QPushButton#Nav:checked {{ background: {BLAU_050}; color: {KOENIGSBLAU}; font-weight: 600; }}
QPushButton#Reiter {{ border: none; border-bottom: 2px solid transparent; border-radius: 0; padding: 8px 4px;
  margin-right: 18px; background: transparent; color: {GRAU_500}; }}
QPushButton#Reiter:checked {{ color: {KOENIGSBLAU}; border-bottom: 2px solid {ORANGE}; font-weight: 600; }}
QListWidget {{ background: #FFFFFF; border: 1px solid {GRAU_200}; border-radius: 8px; padding: 4px; outline: 0; }}
QListWidget::item {{ padding: 8px; border-radius: 6px; }}
QListWidget::item:selected {{ background: {BLAU_050}; color: {KOENIGSBLAU}; }}
QListWidget::item:hover {{ background: {GRAU_050}; }}
QTableWidget {{ background: #FFFFFF; border: 1px solid {GRAU_200}; border-radius: 8px; gridline-color: {GRAU_100};
  selection-background-color: {BLAU_050}; selection-color: {TIEFBLAU}; }}
QHeaderView::section {{ background: #FFFFFF; color: {GRAU_500}; border: none; border-bottom: 1px solid {GRAU_200};
  padding: 6px; font-size: 9pt; }}
QCheckBox {{ spacing: 8px; }}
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
