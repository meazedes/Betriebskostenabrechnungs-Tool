"""Oberfläche für automatische Updates."""
from __future__ import annotations

from PySide6.QtCore import QThread, Signal, Qt
from PySide6.QtWidgets import QApplication, QMessageBox, QProgressDialog

from .. import updater


class _Arbeit(QThread):
    fertig = Signal(object)
    fehler = Signal(str)
    fortschritt = Signal(int)

    def __init__(self, fn, *args):
        super().__init__()
        self.fn, self.args = fn, args

    def run(self):
        try:
            self.fertig.emit(self.fn(*self.args))
        except updater.UpdateFehler as e:
            self.fehler.emit(str(e))
        except Exception as e:  # unerwartet, aber nie das Programm stören
            self.fehler.emit(f"Update nicht möglich: {e}")


class UpdatePruefer:
    def __init__(self, fenster, db):
        self.fenster, self.db = fenster, db
        self._threads = []

    def pruefen(self, still: bool):
        """still=True: beim Start, nur melden wenn es etwas Neues gibt."""
        token = updater.token_laden(self.db)
        if not token:
            if not still:
                QMessageBox.information(self.fenster, "Updates",
                                        "Bitte zuerst den Zugangsschlüssel in den Einstellungen eintragen.")
            return
        t = _Arbeit(updater.neueste_version, token)
        t.fertig.connect(lambda info: self._ergebnis(info, still, token))
        t.fehler.connect(lambda text: None if still else QMessageBox.warning(self.fenster, "Updates", text))
        self._start(t)

    def _start(self, t):
        self._threads.append(t)
        t.finished.connect(lambda: self._threads.remove(t) if t in self._threads else None)
        t.start()

    def _ergebnis(self, info, still, token):
        if not info:
            if not still:
                QMessageBox.information(self.fenster, "Updates", "Sie verwenden bereits die neueste Version.")
            return
        frage = (f"Version {updater.version_text(info['version'])} ist verfügbar.\n"
                 f"Installiert ist {updater.version_text(updater.aktuelle_version())}.\n\n"
                 "Jetzt aktualisieren? Das Programm startet danach neu. Ihre Daten bleiben erhalten und "
                 "werden vorher zusätzlich gesichert.")
        if QMessageBox.question(self.fenster, "Update verfügbar", frage) != QMessageBox.Yes:
            return
        dlg = QProgressDialog("Update wird heruntergeladen …", None, 0, 100, self.fenster)
        dlg.setWindowTitle("Update")
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(0)
        dlg.show()
        t = _Arbeit(lambda: updater.herunterladen(info, token, lambda p: t.fortschritt.emit(p)))
        t.fortschritt.connect(dlg.setValue)
        t.fertig.connect(lambda exe: self._installieren(exe, dlg))
        t.fehler.connect(lambda text: (dlg.close(), QMessageBox.warning(self.fenster, "Update", text)))
        self._start(t)

    def _installieren(self, exe, dlg):
        dlg.close()
        try:
            updater.datenbank_sichern(self.db.pfad)
            self.db.con.close()
            updater.installieren_und_neustarten(exe)
        except Exception as e:
            QMessageBox.warning(self.fenster, "Update", str(e))
            return
        QApplication.quit()
