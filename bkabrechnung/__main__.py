import sys

from PySide6.QtWidgets import QApplication

from bkabrechnung import APP_NAME
from bkabrechnung.db import DB
from bkabrechnung.ui.hauptfenster import Hauptfenster
from bkabrechnung.ui.stil import lade_schrift


def main():
    from PySide6.QtCore import QLocale
    QLocale.setDefault(QLocale(QLocale.German, QLocale.Germany))
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    lade_schrift(app)
    from PySide6.QtGui import QIcon
    from bkabrechnung import ressource
    app.setWindowIcon(QIcon(str(ressource.pfad("app.png"))))
    fenster = Hauptfenster(DB())
    fenster.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
