#!/usr/bin/python3
"""Oberfläche für die Datensicherung. Nur eine Fernbedienung: Gesichert wird allein von
dem Dienst und den Zeitgebern, auch wenn dieses Fenster nie geöffnet wird. Das Fenster hat
keine besonderen Rechte. Für alles Heikle fragt das System nach deinem Passwort."""
import datetime as dt
import glob
import html
import json
import os
import queue
import re
import shutil
import stat
import subprocess
import sys
import threading
import time

from PyQt6.QtCore import (
    QLibraryInfo, QLocale, QObject, QProcess, QProcessEnvironment, Qt, QTime, QTimer, QTranslator, QUrl, pyqtSignal)
from PyQt6.QtGui import QAction, QColor, QDesktopServices, QFont, QIcon, QPainter, QPixmap
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QFrame, QGridLayout, QHBoxLayout, QHeaderView,
    QInputDialog,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea,
    QRadioButton, QSpinBox, QStackedWidget, QSystemTrayIcon, QTabWidget, QTimeEdit, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

import benutzer as weitere_benutzer
import rechner
import schritte
import zurueckdrehen
from einrichtung import LEER_WARNUNG, Assistent, InternNeu, RcloneZugang, SftpDialog, blatt_drucken
from sprache import fassung as fassung_name, SPRACHE, namen, txt

HEIM = os.path.expanduser("~")
SKRIPT = os.environ.get("SICHERUNG_SKRIPT", "/usr/local/bin/sicherung.sh")
STATUS = os.environ.get("SICHERUNG_ANZEIGE", "/var/lib/sicherung/anzeige")
KONF = os.environ.get("SICHERUNG_KONF", "/etc/sicherung")
AUTOSTART = os.path.join(os.environ.get("XDG_CONFIG_HOME", HEIM + "/.config"), "autostart", "sicherung.desktop")
QUELLEN = {"home": txt("Home"), "cloud": txt("Auswahl für die Cloud"),
           "system": txt("Systemteil"), "container": txt("VeraCrypt-Container"), "ausnahmen": txt("Ausnahmen")}
LISTE_HALB = txt("Der Cloudspeicher antwortet, aber die Liste der Sicherungsstände ließ sich nicht ganz lesen. Bleibt das so, prüfe das Archiv: bei der Cloud auf „Mehr“, „Stichprobe prüfen“.")
GRUEN, GELB, ROT, GRAU, BLAU = "#2e9e5b", "#d99a1c", "#d64545", "#8a9199", "#3b82c4"
EXTERN_ORT = "/run/sicherung/extern"
LAGE_SICHERUNG = (BLAU, txt("eingehängt für die Sicherung, nicht abziehen"), True)
SCHADEN = txt("Im Archiv wurde ein Schaden festgestellt: {0}. Bitte nichts Altes löschen. Im Menü „Ganzes Archiv prüfen“ wählen, erst wenn das fehlerfrei ist, wird wieder aufgeräumt.")


def zeit(text):
    """Zeitangabe von restic oder aus unseren Statusdateien, immer als Ortszeit."""
    if not text:
        return None
    text = re.sub(r"(\.\d{6})\d+", r"\1", text.strip()).replace("Z", "+00:00")
    try:
        t = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    return t.astimezone().replace(tzinfo=None) if t.tzinfo else t


def zeit_kurz(t):
    if not t:
        return txt("noch nie")
    tage = (dt.date.today() - t.date()).days
    tag = {0: txt("heute"), 1: txt("gestern")}.get(tage, t.strftime(txt("%d.%m.%Y")))
    return txt("{0}, {1:%H:%M} Uhr").format(tag, t) + (txt(" (vor {0} Tagen)").format(tage) if tage > 1 else "")


def groesse(n):
    n = float(n or 0)
    for e in ("B", "KB", "MB", "GB"):
        if n < 1000:
            return f"{n:.0f} {e}" if e in ("B", "KB") else f"{n:.1f} {e}".replace(".", txt(","))
        n /= 1000
    return f"{n:.2f} TB".replace(".", txt(","))


def dauer(sek):
    m = int((sek or 0) // 60)
    if m >= 60:
        return txt("{0}:{1:02d} Stunden").format(m // 60, m % 60)
    return txt("{0} Minuten").format(m) if m > 1 else txt("1 Minute")


class Befehl(QObject):
    """Startet ein Programm im Hintergrund, das Fenster bleibt bedienbar."""
    fertig = pyqtSignal(int, str, str)
    zeile = pyqtSignal(str)
    nebenbei = pyqtSignal(str)      # was auf stderr kommt

    def __init__(self, eltern, programm, *args, zusammen=False, umgebung=None, eingabe=None):
        super().__init__(eltern)
        self.p = QProcess(self)
        if umgebung:
            u = QProcessEnvironment.systemEnvironment()
            for k, w in umgebung.items():
                u.insert(k, w)
            self.p.setProcessEnvironment(u)
        self.aus, self.fehler = b"", b""
        self.beendet = False
        if zusammen:
            self.p.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.p.readyReadStandardOutput.connect(self._aus)
        self.p.readyReadStandardError.connect(self._fehler)
        self.p.finished.connect(lambda rc, _=None: self._ende(rc))
        self.p.errorOccurred.connect(self._startfehler)
        self.p.start(programm, list(args))
        if eingabe is not None:
            self.p.write(eingabe.encode())
            self.p.closeWriteChannel()

    def _aus(self):
        d = bytes(self.p.readAllStandardOutput())
        self.aus += d
        self.zeile.emit(d.decode("utf-8", "replace"))

    def _fehler(self):
        if self.p.processChannelMode() != QProcess.ProcessChannelMode.MergedChannels:
            d = bytes(self.p.readAllStandardError())
            self.fehler += d
            if d:
                self.nebenbei.emit(d.decode("utf-8", "replace"))

    def _startfehler(self, art):
        if art == QProcess.ProcessError.FailedToStart:
            self.fehler += self.p.errorString().encode()
            self._ende(127)

    def _ende(self, rc):
        if self.beendet:
            return
        self.beendet = True
        try:
            self._aus()
            self._fehler()
        except RuntimeError:    # das Programm wird gerade beendet
            return
        self.fertig.emit(rc, self.aus.decode("utf-8", "replace"), self.fehler.decode("utf-8", "replace"))
        self.deleteLater()


def skript(eltern, *args, **kw):
    return Befehl(eltern, SKRIPT, *args, **kw)


class Sitzung(QObject):
    """Geöffnetes Archiv. Ein Passwort öffnet es, danach beantwortet der Sicherungsdienst Fragen
    dazu, bis geschlossen wird (Protokoll siehe sitzung.py). Läuft in eigenen Fäden, das Fenster
    bleibt bedienbar. Zurückgeholte Dateien schreibt tar mit deinen Rechten."""
    wartet = pyqtSignal()
    bereit = pyqtSignal()
    antwort = pyqtSignal(object, int, bytes, str)
    geholt = pyqtSignal(object)      # Bytes des laufenden Auftrags (object, weil int bei 2 GB endet)
    beendet = pyqtSignal(int, str)

    def __init__(self, eltern, ziel, *art):
        super().__init__(eltern)
        self.auftraege = queue.Queue()
        self.offen = False
        self.antwort.connect(lambda danach, rc, aus, fehler: danach(rc, aus, fehler))
        self.p = subprocess.Popen([SKRIPT, "sitzung", ziel, *art], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE)
        self.fehler = b""
        self.leser = threading.Thread(target=self._fehler, daemon=True)
        self.leser.start()
        threading.Thread(target=self._arbeiten, daemon=True).start()

    def _fehler(self):
        for z in self.p.stderr:
            self.fehler = (self.fehler + z)[-4000:]

    def fragen(self, args, danach, nach=None):
        """danach(rc, ausgabe, fehler). Mit nach=(zielordner, modus, zeit) wird die Ausgabe
        dort entpackt (modus None) oder als einzelne Datei geschrieben."""
        self.auftraege.put((args, danach, nach))

    def schliessen(self):
        self.auftraege.put(None)
        if not self.offen:      # wartet vielleicht noch auf die Platte: Eingabe zu heißt abbrechen
            try:
                self.p.stdin.close()
            except OSError:
                pass

    def _block(self):
        kopf = self.p.stdout.readline().split()
        if len(kopf) != 2:
            raise EOFError
        n = int(kopf[1])
        daten = self.p.stdout.read(n)
        if len(daten) != n:
            raise EOFError
        return kopf[0].decode(), daten

    def _arbeiten(self):
        offen = None
        try:
            while True:
                art, _ = self._block()
                if art == "W":
                    self.wartet.emit()
                elif art == "B":
                    break
            self.offen = True
            self.bereit.emit()
            while (offen := self.auftraege.get()) is not None:
                self._einer(*offen)
            offen = None
        except (EOFError, OSError, ValueError):
            pass
        try:
            self.p.stdin.close()
        except OSError:
            pass
        rc = self.p.wait()
        self.leser.join(5)
        text = self.fehler.decode("utf-8", "replace").strip()
        while offen is not None:      # nichts unbeantwortet lassen
            self.antwort.emit(offen[1], rc or 1, b"", text or txt("Die Verbindung wurde beendet."))
            try:
                offen = self.auftraege.get_nowait()
            except queue.Empty:
                offen = None
        self.beendet.emit(rc, text)

    def _einer(self, args, danach, nach):
        aus, fehler, tar, datei, ablage = [], b"", None, None, ""
        menge, gemeldet = 0, 0.0
        try:
            if nach:
                ordner, modus, geaendert = nach
                if modus is None:
                    befehl = ordner if isinstance(ordner, list) else None      # tar geht an einen anderen Benutzer, siehe benutzer-geben
                    if not befehl:
                        os.makedirs(ordner, exist_ok=True)
                    tar = subprocess.Popen(befehl or ["tar", "-x", "-C", ordner, "--no-same-owner", "--delay-directory-restore"],
                                           stdin=subprocess.PIPE, stdout=subprocess.PIPE if befehl else None, stderr=subprocess.PIPE)
                    datei = tar.stdin
                    if befehl and tar.stdout.readline() != b"bereit\n":      # Passwort abgebrochen: gar nicht erst laden
                        text = tar.stderr.read().decode("utf-8", "replace")
                        tar.communicate()
                        self.antwort.emit(danach, 1, b"", text or txt("Abgebrochen."))
                        return
                else:
                    os.makedirs(os.path.dirname(ordner), exist_ok=True)
                    datei = open(ordner, "xb")
        except OSError as x:
            ablage = str(x)
        self.p.stdin.write(json.dumps(args).encode() + b"\n")
        self.p.stdin.flush()
        while True:
            art, daten = self._block()
            if art == "E":
                rc = int(daten)
                break
            if art == "F":
                fehler += daten
            elif not nach:
                aus.append(daten)
            elif datei and not ablage:
                try:
                    datei.write(daten)
                except OSError as x:      # etwa Platte voll; den Rest trotzdem abholen
                    ablage = str(x)
            if art == "A" and nach:
                menge += len(daten)
                if time.monotonic() - gemeldet > 0.2:
                    gemeldet = time.monotonic()
                    self.geholt.emit(menge)
        try:
            if datei:
                datei.close()
            if nach and nach[1] is not None and not ablage:
                os.chmod(nach[0], nach[1])
                if nach[2]:
                    os.utime(nach[0], (nach[2], nach[2]))
        except OSError as x:
            ablage = ablage or str(x)
        if tar:
            text = tar.stderr.read().decode("utf-8", "replace")
            if tar.wait():
                ablage = text or ablage or txt("tar-Fehler")
        if ablage:
            rc, fehler = rc or 1, fehler + ablage.encode()
        self.antwort.emit(danach, rc, b"".join(aus), fehler.decode("utf-8", "replace"))


class Dialog(QDialog):
    """Dialog, der so groß aufgeht, dass umbrochene Texte ganz zu sehen sind."""
    BREITE = 560

    def showEvent(self, e):
        super().showEvent(e)
        self.passend()

    def passend(self):
        self.setMinimumWidth(min(self.BREITE, self.screen().availableGeometry().width() - 40))
        self.layout().activate()
        for w in self.findChildren(QLabel):
            if w.wordWrap() and w.isVisibleTo(self):
                # mindestens zwei Zeilen, auch wenn die Meldung erst später kommt
                w.setMinimumHeight(max(w.heightForWidth(max(w.width(), 100)), 2 * w.fontMetrics().lineSpacing()))
        self.adjustSize()


def einhaengungen():
    """{Gerätename: Einhängeort} aus der Mount-Tabelle, entschlüsselte Volumes unter ihrer Partition."""
    aus = {}

    def traeger(name):
        ort = f"/sys/class/block/{name}/slaves"
        unten = os.listdir(ort) if os.path.isdir(ort) else []
        return [x for u in unten for x in traeger(u)] or [name]
    try:
        with open("/proc/self/mountinfo", encoding="utf-8", errors="replace") as f:
            for z in f:
                teile, _, rest = z.partition(" - ")
                teile, quelle = teile.split(), rest.split()[1]
                if quelle.startswith("/dev/"):
                    ort = re.sub(r"\\(\d{3})", lambda m: chr(int(m[1], 8)), teile[4])
                    for g in traeger(os.path.basename(os.path.realpath(quelle))):
                        aus.setdefault(g, ort)
                        if ort == EXTERN_ORT:
                            aus[g] = ort
    except (OSError, IndexError):
        pass
    return aus


def lage(partuuid, orte):
    """(Farbe, Text, angesteckt) für eine externe Platte. Abgeschaltet und nicht eingesteckt sehen
    für den Rechner gleich aus, siehe zuletzt_drin."""
    geraet = f"/dev/disk/by-partuuid/{partuuid.lower()}"
    if not os.path.exists(geraet):
        return GRAU, txt("nicht verbunden"), False
    ort = orte.get(os.path.basename(os.path.realpath(geraet)))
    if ort == EXTERN_ORT:
        return LAGE_SICHERUNG
    if ort:
        return GELB, txt("eingehängt unter {0}, nicht abziehen").format(ort), True
    return GELB, txt("ausgehängt, aber noch eingeschaltet"), True


def zuletzt_drin(da):
    """(Name, Zeit) der Platte, die Restwell zuletzt abgeschaltet hat und die deshalb vermutlich noch steckt. da: Unixzeit,
    zu der zuletzt eine externe Platte dazukam. Danach und nach einem Neustart weiß es niemand mehr."""
    try:
        seit = os.stat(STATUS + "/extern-aus").st_mtime
        with open("/proc/stat", encoding="ascii") as f:
            start = next(int(z.split()[1]) for z in f if z.startswith("btime"))
        if seit <= max(da, start):
            return None, None
        with open(STATUS + "/extern-aus", encoding="utf-8") as f:
            return f.read().strip(), dt.datetime.fromtimestamp(seit)
    except (OSError, ValueError, StopIteration):
        return None, None


def symbol(farbe):
    """Festplatte mit Statuspunkt für Fenster und Kontrollleiste."""
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    m = QPainter(pix)
    m.setRenderHint(QPainter.RenderHint.Antialiasing)
    m.setPen(Qt.PenStyle.NoPen)
    m.setBrush(QColor("#5b6b7c"))
    m.drawRoundedRect(8, 6, 48, 52, 8, 8)
    m.setBrush(QColor("#dfe5ea"))
    m.drawEllipse(16, 12, 32, 32)
    m.setBrush(QColor("#5b6b7c"))
    m.drawEllipse(27, 23, 10, 10)
    m.setBrush(QColor("white"))
    m.drawEllipse(34, 34, 28, 28)
    m.setBrush(QColor(farbe))
    m.drawEllipse(37, 37, 22, 22)
    m.end()
    return QIcon(pix)


class Karte(QFrame):
    """Ein Sicherungsziel in der Übersicht."""

    def __init__(self, titel):
        super().__init__()
        self.setObjectName("karte")
        g = QGridLayout(self)
        g.setContentsMargins(16, 12, 16, 12)
        g.setColumnStretch(1, 1)
        g.setHorizontalSpacing(12)
        self.punkt = QLabel()
        self.punkt.setFixedSize(14, 14)
        self.titel = QLabel(titel)
        f = self.titel.font()
        f.setPointSizeF(f.pointSizeF() * 1.15)
        f.setBold(True)
        self.titel.setFont(f)
        self.urteil = QLabel()
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.knopf = QPushButton(txt("Jetzt sichern"))
        self.mehr = QToolButton()
        self.mehr.setText(txt("Mehr"))
        self.mehr.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.menue = QMenu(self)
        self.mehr.setMenu(self.menue)
        kopf = QHBoxLayout()
        kopf.setSpacing(12)
        kopf.addWidget(self.titel)
        kopf.addWidget(self.urteil)
        kopf.addStretch()
        g.addWidget(self.punkt, 0, 0)
        g.addLayout(kopf, 0, 1)
        g.addWidget(self.text, 1, 1)
        self.lage = QLabel()       # eingehängt oder nicht, wird jede Sekunde nachgesehen
        self.lage.setWordWrap(True)
        self.lage.hide()
        g.addWidget(self.lage, 2, 1)
        rechts = QHBoxLayout()
        rechts.addWidget(self.knopf)
        rechts.addWidget(self.mehr)
        g.addLayout(rechts, 0, 2, 3, 1, Qt.AlignmentFlag.AlignVCenter)
        self.setze(GRAU, "", txt("Wird geladen ..."))

    def setze_lage(self, farbe, text):
        neu = f"<span style='color:{farbe}'>●</span> {html.escape(text)}"
        if neu != self.lage.text():
            self.lage.setText(neu)
            self.lage.show()

    def setze(self, farbe, urteil, text):
        self.farbe = farbe
        self.punkt.setStyleSheet(f"background:{farbe};border-radius:7px")
        self.urteil.setText(urteil)
        self.urteil.setStyleSheet(f"color:{farbe};font-weight:600")
        self.text.setText(text)


class Ausgabe(QDialog):
    """Zeigt, was ein länger laufender Befehl meldet."""

    def __init__(self, eltern, titel, *args, stopp="abfrage", kopf="", gut=txt("Bestanden, alles in Ordnung."),
                 schlecht=txt("Nicht bestanden. Bitte die Ausgabe ansehen.")):
        super().__init__(eltern)
        self.stopp, self.gut, self.schlecht = stopp, gut, schlecht
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle(titel)
        self.resize(720, 420)
        v = QVBoxLayout(self)
        self.kopf = QLabel(kopf or txt("Läuft ... Du kannst das Fenster offen lassen und weiterarbeiten."))
        self.kopf.setWordWrap(True)
        self.feld = QPlainTextEdit(readOnly=True)
        self.feld.setFont(QFont("monospace"))
        self.knopf = QPushButton(txt("Abbrechen"))
        self.knopf.clicked.connect(self.close)
        v.addWidget(self.kopf)
        v.addWidget(self.feld)
        v.addWidget(self.knopf, alignment=Qt.AlignmentFlag.AlignRight)
        self.laeuft = True
        self.b = skript(self, *args, zusammen=True)
        self.b.zeile.connect(self._zeile)
        self.b.fertig.connect(self._fertig)

    def _zeile(self, t):
        self.feld.appendPlainText(re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", t).rstrip("\n"))

    def _fertig(self, rc, *_):
        self.laeuft = False
        self.kopf.setText(self.gut if rc == 0 else self.schlecht)
        self.kopf.setStyleSheet(f"font-weight:600;color:{GRUEN if rc == 0 else ROT}")
        self.knopf.setText(txt("Schließen"))

    def closeEvent(self, e):
        if self.laeuft:
            if QMessageBox.question(self, txt("Abbrechen?"), txt("Den laufenden Vorgang abbrechen?")) \
                    != QMessageBox.StandardButton.Yes:
                e.ignore()
                return
            skript(self.parent(), "abbrechen", self.stopp)
        e.accept()


def interne_lage(i, orte):
    """(Farbe, Text) für die interne Platte. orte wie von einhaengungen()"""
    if i["art"] == "system":
        return GELB, txt("liegt auf der Systemplatte, hilft nicht bei einem Plattendefekt")
    if i["art"] == "ort":
        return (GRUEN, txt("eingehängt")) if os.path.ismount(i["wo"]) else (ROT, txt("nicht eingehängt"))
    geraet = f"/dev/disk/by-partuuid/{i['wo'].lower()}"
    if not os.path.exists(geraet):
        return ROT, txt("nicht gefunden")
    ort = orte.get(os.path.basename(os.path.realpath(geraet)))
    return (GRUEN, txt("eingehängt")) if ort else (GRAU, txt("wird zum Sichern von selbst eingehängt"))


class Auswahl(QWidget):
    """Häkchen für alle Quellen, dazu eigene Ordner."""
    geaendert = pyqtSignal()

    def __init__(self, moeglich, gewaehlt):
        super().__init__()
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(0, 0, 0, 0)
        self.haken = {}
        for name, pfad in moeglich:
            self.dazu(name, pfad, name in gewaehlt)
        k = QPushButton(txt("Eigenen Ordner hinzufügen ..."))
        k.clicked.connect(self.ordner)
        self.v.addWidget(k, alignment=Qt.AlignmentFlag.AlignLeft)
        t = QLabel(txt("Systemteil, VeraCrypt-Container und Ausnahmen kommen immer mit."))
        t.setStyleSheet(f"color:{GRAU}")
        self.v.addWidget(t)

    def dazu(self, name, pfad, an):
        h = QCheckBox(f"{QUELLEN.get(name, name)}   ({pfad})")
        h.setChecked(an)
        h.toggled.connect(self.geaendert)
        self.haken[name] = h
        self.v.insertWidget(len(self.haken) - 1, h)

    def ordner(self):
        pfad = QFileDialog.getExistingDirectory(self, txt("Welcher Ordner soll gesichert werden?"), HEIM)
        if not pfad:
            return
        um = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"})
        basis = re.sub(r"[^A-Za-z0-9]", "", os.path.basename(pfad).translate(um)) or txt("Ordner")
        name, i = basis, 2
        while name in self.haken or name in ("h", "cloud", "container", "ausnahmen", "system"):
            name, i = f"{basis}{i}", i + 1

        def fertig(rc, _, fehler):
            if rc:
                QMessageBox.warning(self, txt("Nicht möglich"), fehler.strip())
            else:
                self.dazu(name, pfad, True)
                self.geaendert.emit()
        skript(self, "ordner-neu", name, pfad).fertig.connect(fertig)

    def namen(self):
        return [n for n, h in self.haken.items() if h.isChecked()]


class PlatteAendern(Dialog):
    def __init__(self, eltern, name, moeglich, gewaehlt, befehl=None):
        super().__init__(eltern)
        self.befehl = befehl or ("platte-quellen", name)
        self.setWindowTitle(txt("Was kommt auf „{0}“?").format(name))
        v = QVBoxLayout(self)
        self.wahl = Auswahl(moeglich, gewaehlt)
        v.addWidget(self.wahl)
        t = QLabel(txt("Wählst du etwas ab, wird es ab jetzt nicht mehr gesichert. Frühere Stände bleiben auf der Platte."))
        t.setWordWrap(True)
        v.addWidget(t)
        t = QLabel(txt("Das Sicherungsarchiv selbst wird automatisch von der Sicherung ausgeschlossen."))
        t.setWordWrap(True)
        v.addWidget(t)
        k = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        self.ok = k.button(QDialogButtonBox.StandardButton.Save)
        self.ok.setText(txt("Speichern"))
        k.button(QDialogButtonBox.StandardButton.Cancel).setText(txt("Abbrechen"))
        k.accepted.connect(self.speichern)
        k.rejected.connect(self.reject)
        self.wahl.geaendert.connect(lambda: self.ok.setEnabled(bool(self.wahl.namen())))
        v.addWidget(k)

    def speichern(self):
        def fertig(rc, _, fehler):
            if rc:
                QMessageBox.warning(self, txt("Nicht gespeichert"), fehler.strip())
            else:
                self.accept()
        skript(self, *self.befehl, *self.wahl.namen()).fertig.connect(fertig)


class PlatteNeu(Dialog):
    """Nimmt eine weitere Platte auf, leer gemacht oder so, wie sie ist."""
    BREITE = 800

    def __init__(self, eltern, moeglich, vergeben):
        super().__init__(eltern)
        self.vergeben = vergeben
        self.setWindowTitle(txt("Platte hinzufügen"))
        v = QVBoxLayout(self)
        f = QFormLayout()
        v.addLayout(f)
        z = QHBoxLayout()
        self.platte = QComboBox()
        neu = QPushButton(txt("Neu suchen"))
        neu.clicked.connect(self.suchen)
        z.addWidget(self.platte, 1)
        z.addWidget(neu)
        f.addRow(txt("Platte:"), z)
        self.inhalt = QLabel()
        self.inhalt.setWordWrap(True)
        f.addRow("", self.inhalt)
        self.name = QLineEdit()
        self.name.setPlaceholderText(txt("z. B. klein2 (nur Buchstaben und Ziffern)"))
        f.addRow(txt("Name:"), self.name)
        self.leeren = QRadioButton(txt("Leer machen und neu einrichten (alles darauf wird gelöscht)"))
        self.lassen = QRadioButton(txt("So verwenden, wie sie ist (nichts wird gelöscht)"))
        self.lassen.setChecked(True)
        f.addRow(txt("Vorgehen:"), self.leeren)
        f.addRow("", self.lassen)
        self.teil = QComboBox()
        f.addRow(txt("Partition:"), self.teil)
        self.wahl = Auswahl(moeglich, [n for n, _ in moeglich])
        f.addRow(txt("Sichern:"), self.wahl)
        self.sicher = QLineEdit()
        self.sicher.setPlaceholderText(txt("Zur Bestätigung LÖSCHEN eintippen"))
        f.addRow(txt("Bestätigung:"), self.sicher)
        self.meldung = QLabel()
        self.meldung.setWordWrap(True)
        v.addWidget(self.meldung)
        k = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.ok = k.button(QDialogButtonBox.StandardButton.Ok)
        self.ok.setText(txt("Hinzufügen"))
        k.button(QDialogButtonBox.StandardButton.Cancel).setText(txt("Abbrechen"))
        k.accepted.connect(self.los)
        k.rejected.connect(self.reject)
        v.addWidget(k)
        self.platte.currentIndexChanged.connect(self.gewechselt)
        for w in (self.name, self.sicher):
            w.textChanged.connect(self.pruefen)
        self.leeren.toggled.connect(self.pruefen)
        self.teil.currentIndexChanged.connect(self.pruefen)
        self.wahl.geaendert.connect(self.pruefen)
        self.suchen()

    def suchen(self):
        Befehl(self, "lsblk", "-J", "-b", "-o", "NAME,TYPE,SIZE,MODEL,SERIAL,FSTYPE,LABEL,PARTUUID,MOUNTPOINTS") \
            .fertig.connect(self._gefunden)

    def _gefunden(self, rc, aus, _):
        self.platte.clear()
        try:
            alle = json.loads(aus)["blockdevices"]
        except (ValueError, KeyError):
            alle = []

        def belegt(d):   # eingehängt, entschlüsselt oder in Benutzung
            return any(d.get("mountpoints") or []) or d["type"] not in ("disk", "part") or any(belegt(x) for x in d.get("children", []))
        for d in alle:
            if d["type"] != "disk" or not re.fullmatch(r"sd[a-z]+", d["name"]) or not d.get("serial") or belegt(d):
                continue
            if any((t.get("partuuid") or "").lower() in self.vergeben for t in d.get("children", [])):
                continue
            self.platte.addItem(f"{(d.get('model') or txt('Platte')).strip()}, {groesse(d['size'])}, Nr. {d['serial']}", d)
        if not self.platte.count():
            self.inhalt.setText(txt("Keine freie Platte gefunden. Angeboten werden nur Platten, auf denen nichts "
                                "eingehängt ist und die noch nicht eingetragen sind."))
        self.gewechselt()

    def gewechselt(self):
        self.teil.clear()
        d = self.platte.currentData()
        if d:
            zeilen = []
            for t in d.get("children", []):
                art = t.get("fstype") or txt("kein erkennbares Dateisystem, eventuell verschlüsselt")
                text = f"{t['name']}: {groesse(t['size'])}, {art}" + (", " + txt("„{0}“").format(t["label"]) if t.get("label") else "")
                zeilen.append(text)
                if t.get("partuuid") and t["size"] > 1e9:
                    self.teil.addItem(text, t["partuuid"])
            leer = not d.get("fstype") and not any(t.get("fstype") for t in d.get("children", []))
            self.inhalt.setText(txt("Darauf ist jetzt:<br>") + ("<br>".join(html.escape(z) for z in zeilen) or txt("keine Partition"))
                                + (f"<br>{LEER_WARNUNG}" if leer else ""))
        self.pruefen()

    def pruefen(self):
        weg = self.leeren.isChecked()
        self.teil.setEnabled(not weg)
        self.sicher.setEnabled(weg)
        n = self.name.text()
        fehlt = ""
        if not self.platte.currentData():
            fehlt = txt("Bitte eine Platte einstecken und neu suchen.")
        elif not re.fullmatch(r"[A-Za-z0-9]+", n):
            fehlt = txt("Bitte einen Namen aus Buchstaben und Ziffern eingeben.")
        elif not self.wahl.namen():
            fehlt = txt("Bitte mindestens eine Quelle ankreuzen.")
        elif weg and self.sicher.text() != txt("LÖSCHEN"):
            fehlt = txt("Zum Löschen bitte das Wort LÖSCHEN eintippen.")
        elif not weg and not self.teil.currentData():
            fehlt = txt("Auf dieser Platte gibt es keine brauchbare Partition.")
        self.meldung.setText(fehlt)
        self.ok.setEnabled(not fehlt)

    def los(self):
        d, quellen = self.platte.currentData(), self.wahl.namen()
        if self.leeren.isChecked():
            args = ("platte-neu", self.name.text(), d["serial"], *quellen)
            umgebung = {"BESTAETIGT": d["serial"]}
        else:
            args, umgebung = ("platte-aufnehmen", self.name.text(), self.teil.currentData(), *quellen), None
        self.setEnabled(False)
        self.meldung.setText(txt("Bitte dein Linux-Passwort eingeben, wenn danach gefragt wird ..."))

        def fertig(rc, aus, fehler):
            self.setEnabled(True)
            if rc:
                self.meldung.setText("")
                QMessageBox.warning(self, txt("Hat nicht geklappt"), (fehler or aus).strip()[-800:])
            else:
                self.accept()
        skript(self, *args, umgebung=umgebung).fertig.connect(fertig)


def nicht_dabei(ziel):
    """Eigene Laufwerke in den gesicherten Ordnern, die nirgends gesichert werden. Bewusst Abgewähltes und das eigene Archiv meldet der Dienst nicht"""
    orte = ziel.get("nicht_dabei") or []
    return "\n" + txt("Nicht dabei, weil eigenes Laufwerk oder abgetrennter Bereich: {0}. Ändern unter „Mehr“, „Was wird gesichert? ...“.").format(", ".join(orte)) if orte else ""


class Uebersicht(QWidget):
    def __init__(self, fenster):
        super().__init__()
        self.f = fenster
        self.externe = {}
        self.h_status, self.cloud_status = None, None
        self.cloud_wieder, self.cloud_versuche, self.cloud_prueft, self.cloud_rc = None, 0, False, 1      # siehe cloud_warten
        self.stand = {}      # wann der Dienst den Zustand zuletzt abgelegt hat
        self.intern, self.gefragt = None, False
        self.fort = {}
        self.startet = {}      # Name -> Kennung der Platten, die gerade eingeschaltet werden
        aussen = QVBoxLayout(self)
        aussen.setContentsMargins(0, 0, 0, 0)
        rolle = QScrollArea(widgetResizable=True, frameShape=QFrame.Shape.NoFrame)
        aussen.addWidget(rolle)
        innen = QWidget()
        rolle.setWidget(innen)
        self.v = QVBoxLayout(innen)
        self.v.setSpacing(10)

        self.alarm = QFrame(objectName="alarm")
        a = QHBoxLayout(self.alarm)
        self.alarmtext = QLabel(txt("<b>Auffällige Änderungen an deinen Dateien.</b><br>"
                                "Keine externe Platte einstecken, bevor du das geprüft hast."))
        self.alarmtext.setWordWrap(True)
        k = QPushButton(txt("Ansehen"))
        k.clicked.connect(self.alarm_zeigen)
        a.addWidget(self.alarmtext, 1)
        a.addWidget(k)
        self.alarm.hide()
        self.v.addWidget(self.alarm)

        self.laeufe = {}
        for art in ("lokal", "cloud", "bericht"):
            r = QFrame(objectName="karte")
            g = QGridLayout(r)
            g.setContentsMargins(16, 12, 16, 12)
            r.kopf, r.fein = QLabel(), QLabel()
            r.kopf.setStyleSheet("font-weight:600")
            r.fein.setTextFormat(Qt.TextFormat.PlainText)
            r.balken = QProgressBar()
            r.stopp = QPushButton(txt("Abbrechen"))
            r.stopp.clicked.connect(lambda _, x=art: self.abbrechen(x))
            g.addWidget(r.kopf, 0, 0)
            z = QHBoxLayout()
            if art == "cloud":
                r.pause = QToolButton()
                r.pause.setText(txt("Pause"))
                r.pause.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
                r.pause.setMenu(self.pausenmenue(r.pause))
                z.addWidget(r.pause)
            z.addWidget(r.stopp)
            g.addLayout(z, 0, 1, 3, 1, Qt.AlignmentFlag.AlignVCenter)
            g.addWidget(r.balken, 1, 0)
            g.addWidget(r.fein, 2, 0)
            g.setColumnStretch(0, 1)
            r.hide()
            self.laeufe[art] = r
            self.v.addWidget(r)

        self.erst = QFrame(objectName="karte")
        z = QHBoxLayout(self.erst)
        z.setContentsMargins(16, 12, 16, 12)
        self.erst_text = QLabel()
        self.erst_text.setWordWrap(True)
        self.erst_k = QPushButton(txt("Einrichten ..."))
        self.erst_k.clicked.connect(self.einrichten)
        z.addWidget(self.erst_text, 1)
        z.addWidget(self.erst_k)
        self.erst.hide()
        self.v.addWidget(self.erst)

        self.h = Karte(txt("Interne Platte"))
        self.h.knopf.clicked.connect(lambda: self.starten("taeglich"))
        self.h.hide()
        self.v.addWidget(self.h)
        self.ext_ort = QVBoxLayout()
        self.v.addLayout(self.ext_ort)
        self.cloud = Karte(txt("Cloud"))
        self.cloud.knopf.clicked.connect(lambda: self.cloud_befehl("cloud-weiter"))
        self.menue(self.cloud, "cloud")
        self.v.addWidget(self.cloud)
        self.neu = QPushButton(txt("Platte hinzufügen ..."))
        self.neu.clicked.connect(self.platte_neu)
        z = QHBoxLayout()
        z.addWidget(self.neu)
        self.intern_k = QPushButton(txt("Interne Platte einrichten ..."))
        self.intern_k.setToolTip(txt("Freiwillig: jeden Tag ein Stand auf eine Platte in diesem Rechner, mit täglicher Warnung vor Trojanern"))
        self.intern_k.clicked.connect(self.intern_neu)
        self.intern_k.hide()
        z.addWidget(self.intern_k)
        self.bericht_an = False
        self.extern_da, self.extern_vorher = 0, set()
        self.intern_lage, self.gestartet = None, time.monotonic()
        self.bericht_k = QPushButton(txt("Bericht jetzt erstellen"))
        self.bericht_k.setToolTip(txt("Prüft dabei 5 GiB des Archivs auf der internen Platte und dauert deshalb einen Moment"))
        self.bericht_k.clicked.connect(self.bericht)
        z.addWidget(self.bericht_k)
        z.addStretch()
        self.v.addLayout(z)
        self.fuss = QLabel()
        self.fuss.setWordWrap(True)
        self.fuss.setStyleSheet(f"color:{GRAU}")
        self.v.addWidget(self.fuss)
        self.v.addStretch()

        for ms, was in ((1000, self.fortschritt), (60000, self.laden), (1800000, self.cloud_laden)):
            t = QTimer(self)
            t.timeout.connect(was)
            t.start(ms)
        self.laden()
        self.cloud_laden()
        self.fortschritt()

    # --- Status ---
    def laden(self):
        skript(self, "status").fertig.connect(self._geladen)

    def cloud_laden(self):
        skript(self, "status", "cloud").fertig.connect(self._cloud_geladen)

    def _geladen(self, rc, aus, fehler):
        try:
            s = json.loads(aus)
        except ValueError:
            self.h.show()
            self.h.setze(ROT, txt("Status nicht lesbar"), (fehler or aus).strip()[-300:] or txt("Fehler {0}").format(rc))
            self.f.ampel()
            return
        self.h_status = s
        for n, pfad in s["moeglich"]:
            if len(n) == 1 and os.path.basename(pfad):       # ein Buchstabe sagt wenig: "D-Daten" statt "D"
                QUELLEN[n] = os.path.basename(pfad)
        self.alarm.setVisible(bool(s["alarm"]))
        i = s.get("intern")
        if "intern" not in s:      # Zustand noch von Fassung 18, der neue kommt gleich
            i = {"name": "h", "art": "ort", "wo": dict(s["moeglich"]).get("H", ""), "quellen": ["home", "D"]}
        if i != self.intern:
            self.intern = i
            self.h.menue.clear()
            if i:
                self.h.titel.setText(txt("Interne Platte") + ("" if i["name"] in ("h", "intern") else txt(" „{0}“").format(i["name"])))
                self.menue(self.h, i["name"])
        self.h.setVisible(bool(i))
        self.intern_k.setVisible(not i)
        fertig = bool(s.get("passwort", True) and (i or s["externe"] or not self.cloud_status or self.cloud_status["eingerichtet"]))
        self.erst.setVisible(not fertig)
        self.erst_text.setText(txt("<b>Noch wird nichts gesichert.</b><br>Der Assistent führt dich durch: Was, wohin, Passwort, fertig."))
        for w in (self.neu, self.intern_k):
            w.setEnabled(bool(s.get("passwort", True)))
        if not i:
            pass
        elif not s["erreichbar"] and time.monotonic() - self.gestartet < 180:      # nach der Anmeldung kommen die Laufwerke erst noch
            self.h.setze(GELB, txt("Noch nicht bereit"), txt("Nach dem Anmelden kann es etwas dauern, bis das Laufwerk eingehängt ist."))
        elif not s["erreichbar"]:
            self.h.setze(ROT, txt("Nicht erreichbar"), txt("Die Platte ist nicht eingehängt oder das Archiv nicht lesbar."))
        else:
            self._stand(self.h, s, i["quellen"] + [x for x in ("system", "container") if x in self._gesichert(s)], 2, nicht_dabei(i))
        gesehen = set()
        for e in s["externe"]:
            gesehen.add(e["name"])
            k = self.externe.get(e["name"])
            if not k:
                k = self.externe[e["name"]] = Karte(txt("Externe Platte „{0}“").format(e['name']))
                k.knopf.clicked.connect(lambda _, n=e["name"]: self.extern_starten(n))
                self.menue(k, e["name"])
                k.menue.addSeparator()
                k.menue.addAction(txt("Was wird gesichert? ..."), lambda n=e["name"]: self.platte_aendern(n))
                k.menue.addAction(txt("Platte austragen ..."), lambda n=e["name"]: self.platte_weg(n))
                self.ext_ort.addWidget(k)
            t = zeit(e["zuletzt"])
            alt = not t or (dt.datetime.now() - t).days >= s["erinnern_tage"]
            text = txt("Letzte Sicherung: {0}\nGesichert werden: ").format(zeit_kurz(t)) + ", ".join(QUELLEN.get(q, q) for q in e["quellen"]) + nicht_dabei(e)
            if e["platz"] and len(e["platz"]) == 2:
                text += txt("\nFrei: {0} von {1} (beim letzten Mal)").format(groesse(e['platz'][1]), groesse(e['platz'][0]))
            k.partuuid = e["partuuid"]
            halb = e.get("unvollstaendig") or []
            if t and halb:
                text += txt("\nBeim letzten Mal unvollständig: ") + ", ".join(QUELLEN.get(q, q) for q in halb)
            offen = e.get("ausstehend")
            if offen:
                text += "\n" + txt("Noch nicht als vollständig bestätigt. Das holt die nächste Sicherung nach.")
            kaputt = e.get("beschaedigt")
            if kaputt:
                text += "\n" + SCHADEN.format(zeit_kurz(zeit(kaputt)))
            k.setze(ROT if not t or kaputt else GELB if alt or halb or offen else GRUEN,
                    txt("Archiv beschädigt") if kaputt else txt("Noch nie gesichert") if not t else txt("Bitte einstecken") if alt else txt("Unvollständig") if halb
                    else txt("Bestätigung fehlt") if offen else txt("In Ordnung"), text)
        for n in set(self.externe) - gesehen:
            self.externe.pop(n).deleteLater()
        self.lagen()
        t = zeit(s["system"])
        alt = zeit(s.get("veraltet"))
        self.fuss.setText((txt("⚠️ Diese Übersicht ist von {0}. Restwell konnte sie seitdem nicht erneuern, meist weil die Systemplatte voll ist.").format(zeit_kurz(alt)) + "\n" if alt else "")
                          + txt("Systemeinstellungen eingesammelt: {0}.  ").format(zeit_kurz(t))
                          + (txt("Telegram ist eingerichtet.") if s["telegram"] else txt("Telegram ist nicht eingerichtet.")))
        self.f.ampel()
        self.f.einst.anzeigen()
        if not s.get("passwort", True) and not self.gefragt and self.f.isVisible():
            self.gefragt = True         # beim ersten Öffnen nach der Installation gleich loslegen
            QTimer.singleShot(0, self.einrichten)

    def einrichten(self):
        a = Assistent(self, self.h_status)
        a.exec()
        if a.eingerichtet:
            self.f.einst.laden()
        self.laden()
        self.cloud_laden()

    def _cloud_geladen(self, rc, aus, fehler):
        try:
            s = json.loads(aus)
        except ValueError:
            s = {"erreichbar": False, "eingerichtet": True}
        if not self.cloud_prueft and (self.cloud_status or {}).get("grund") != s.get("grund"):      # ein neuer Grund hat seinen eigenen Takt
            self.cloud_wieder, self.cloud_versuche = None, 0
        self.cloud_status = s
        self.cloud.mehr.setEnabled(s["eingerichtet"])
        if not s["eingerichtet"]:
            self.cloud.setze(GRAU, txt("Nicht eingerichtet"), txt("Einrichten unter „Einstellungen“, „Cloud“: Speicher auswählen und speichern."))
        elif not s["erreichbar"]:
            self.cloud.setze(GELB, txt("Nicht erreichbar"), "")
            self.cloud_warten()
        else:
            if not s["quellen"].get("cloud") and os.path.exists(STATUS + "/cloud-unfertig"):
                self.cloud.setze(GELB, txt("Erster Upload"), txt("Noch nicht vollständig.") + (f"\n{s['platz']}" if s["platz"] else ""))
                self.f.ampel()
                return
            self._stand(self.cloud, s, [x for x in ("cloud", "system", "container") if x == "cloud" or x in self._gesichert(s)], 3)
            if s.get("grund") == "liste":      # die lesbaren Stände stimmen, aber es kann weitere geben
                self.cloud.setze(GELB if self.cloud.farbe == GRUEN else self.cloud.farbe, txt("Nicht ganz lesbar") if self.cloud.farbe == GRUEN else self.cloud.urteil.text(),
                                 self.cloud.text.text() + "\n" + LISTE_HALB)
        alt = zeit(s.get("veraltet"))
        if alt and s["eingerichtet"]:
            self.cloud.setze(GELB if self.cloud.farbe == GRUEN else self.cloud.farbe, self.cloud.urteil.text(),
                             (self.cloud.text.text() + "\n" + txt("⚠️ Diese Angaben sind von {0}. Restwell konnte sie seitdem nicht erneuern.").format(zeit_kurz(alt))).strip())
        self.f.ampel()

    def cloud_warten(self):
        """Ist die Cloud nicht erreichbar, von selbst wieder nachsehen: dreimal nach 10, dann alle 30 Sekunden. Meist fehlt nur kurz das Netz. Läuft jede Sekunde"""
        s = self.cloud_status
        if not s or not s["eingerichtet"] or s["erreichbar"]:
            self.cloud_wieder, self.cloud_versuche, self.cloud_rc = None, 0, 1
            return
        grund = s.get("grund")
        if self.cloud_prueft:
            self.cloud.text.setText(txt("Restwell sieht gerade nach, ob der Cloudspeicher wieder erreichbar ist. Das dauert höchstens etwa drei Minuten, meist nur Sekunden."))
            return
        if self.cloud_wieder is None:
            self._cloud_naechstes()
        rest = self.cloud_wieder - time.monotonic()
        if rest <= 0:
            self.cloud_prueft = True
            # Die DNS-Frage kann irren. Fällt sie schlecht aus, trotzdem jedes vierte Mal den Speicher selbst fragen
            skript(self, "cloud-nachsehen", *([] if self.cloud_versuche % 4 == 3 else ["kurz"])).fertig.connect(self._cloud_nachgesehen)
            return
        warum = (txt("Die Internetverbindung ließ sich nicht bestätigen, vermutlich fehlt sie gerade. Deine bisherigen Sicherungen sind davon nicht betroffen.") if self.cloud_rc == 3
                 else txt("Der Cloudspeicher antwortet, aber das Archiv dort hat ein anderes Passwort. Genaueres zeigt der Test unter „Einstellungen“, „Cloud“.") if grund == "passwort"
                 else LISTE_HALB if grund == "liste" else txt("Der Cloudspeicher antwortet nicht. Oft liegt es nur an einer kurzen Unterbrechung. Testen kannst du ihn unter „Einstellungen“, „Cloud“."))
        self.cloud.text.setText(warum + "\n" + txt("Nächste Prüfung in {0}, um {1:%H:%M:%S} Uhr.").format(
            txt("{0} Sekunden").format(round(rest + .5)) if rest < 90 else dauer(rest), dt.datetime.now() + dt.timedelta(seconds=rest)))

    def _cloud_naechstes(self):
        # Steht die Verbindung, hilft häufiges Nachsehen nicht
        anders = self.cloud_rc != 3 and (self.cloud_status or {}).get("grund") in ("passwort", "liste")
        self.cloud_wieder = time.monotonic() + (900 if anders else 10 if self.cloud_versuche < 3 else 30)

    def _cloud_nachgesehen(self, rc, aus, fehler):
        def gelesen(rc_, aus_, fehler_):      # erst jetzt ist der neue Grund bekannt, und von ihm hängt der nächste Zeitpunkt ab
            self.cloud_prueft = False
            self.cloud_rc, self.cloud_wieder = rc, None
            self.cloud_versuche += 1
            self._cloud_geladen(rc_, aus_, fehler_)
        skript(self, "status", "cloud").fertig.connect(gelesen)

    @staticmethod
    def _gesichert(s):
        return {*s["quellen"], *s.get("unvollstaendig", {})}

    def _stand(self, karte, s, namen, tage, dazu=""):
        zeiten = {q: zeit(s["quellen"].get(q)) for q in namen}
        # Neuere Stände, denen Dateien fehlen. Sie zählen nicht als vollständig, aber auch nicht als ausgefallen.
        halb = {q: t for q in namen if (t := zeit(s.get("unvollstaendig", {}).get(q)))}
        alt = [q for q in namen if not (t := halb.get(q) or zeiten[q]) or (dt.datetime.now() - t).total_seconds() > tage * 86400]
        text = "\n".join(f"{QUELLEN.get(q, q)}: " + (txt("vollständig {0}, danach nur unvollständig: {1}").format(zeit_kurz(t), zeit_kurz(halb[q]))
                                                     if q in halb else zeit_kurz(t)) for q, t in zeiten.items()) + dazu
        # Nur dieser Rechner weiß, dass der Stand vollständig ist. Ginge er jetzt verloren, wählte ein neuer Rechner einen älteren
        offen = [q for q in namen if q in s.get("ausstehend", []) and q not in halb]
        if offen:
            text += "\n" + txt("In der Cloud noch nicht als vollständig bestätigt: {0}. Das holt der nächste Upload nach.").format(
                ", ".join(QUELLEN.get(q, q) for q in offen))
        if s["platz"]:
            text += "\n" + s["platz"]
        nie = not any(zeiten.values()) and not halb
        kaputt = s.get("beschaedigt")
        if kaputt:
            text += "\n" + SCHADEN.format(zeit_kurz(zeit(kaputt)))
        eng = s["platz"].startswith("⚠️")
        karte.setze(ROT if alt or kaputt else GELB if eng or halb or offen else GRUEN,
                    txt("Archiv beschädigt") if kaputt else txt("Noch keine Sicherung") if nie else txt("Veraltet") if alt else txt("Wenig Platz") if eng else txt("Unvollständig") if halb
                    else txt("Bestätigung fehlt") if offen else txt("In Ordnung"), text)

    # --- Fortschritt ---
    def lagen(self):
        orte = einhaengungen()
        if self.intern:
            farbe, text = interne_lage(self.intern, orte)
            self.h.setze_lage(farbe, text)
            # Ein- oder ausgehängt: sofort neu lesen, sonst widersprechen sich die beiden Zeilen bis zu einer Minute
            vorher, self.intern_lage = self.intern_lage, farbe
            if vorher not in (None, farbe):
                self.laden()
        lagen = {n: lage(k.partuuid, orte) for n, k in self.externe.items()}
        # Lässt sich das Volume keiner Partition zuordnen, aber nur eine Platte ist da, dann ist sie es
        da = [n for n, x in lagen.items() if x[2]]
        if EXTERN_ORT in orte.values() and len(da) == 1:
            lagen[da[0]] = LAGE_SICHERUNG
        if set(da) - self.extern_vorher:        # eine neue: Die abgeschaltete ist vermutlich heraus. Eine zweite, die noch steckt, sagt nichts
            self.extern_da = time.time()
        self.extern_vorher = set(da)
        aus, seit = zuletzt_drin(self.extern_da)
        if aus in lagen:
            lagen[aus] = (BLAU, txt("um {0:%H:%M} Uhr abgeschaltet, steckt vermutlich noch und kann heraus").format(seit), False)
        for n, k in self.externe.items():
            farbe, text, k.angesteckt = lagen[n]
            k.setze_lage(farbe, text)
            k.knopf.setText(txt("Startet ...") if n in self.startet else txt("Jetzt sichern") if k.angesteckt else txt("Einschalten und sichern"))
            k.knopf.setToolTip("" if k.angesteckt else
                               txt("Steckt die Platte noch, wird sie hiermit wieder eingeschaltet und gesichert."))

        # Cloud: Pause und unfertiger Upload, der Dienst legt dafür kleine Dateien ab
        bis = self.cloud_pause()
        eingerichtet = bool(self.cloud_status and self.cloud_status["eingerichtet"])
        laeuft = bool(self.fort.get("cloud"))
        if bis is not None:
            wann = dt.datetime.fromtimestamp(bis) if bis else None
            self.cloud.setze_lage(GELB, txt("Upload pausiert, ") + (
                txt("bis du ihn fortsetzt") if not wann else txt("geht weiter um {0:%H:%M} Uhr").format(wann) if wann.date() == dt.date.today()
                else txt("geht weiter am {0:%d.%m. um %H:%M} Uhr").format(wann)))
        elif laeuft:
            fort = self.fort["cloud"]
            if fort.get("lage") == "steht":
                self.cloud.setze_lage(GELB, txt("Upload steht seit {0:%H:%M} Uhr").format(dt.datetime.fromtimestamp(fort['seit'])))
            else:
                self.cloud.setze_lage(BLAU, txt("Upload läuft"))
        elif eingerichtet and (grund := self.cloud_wartet()):
            self.cloud.setze_lage(GELB, txt("Wartet: {0}. Geht danach von selbst weiter.").format(grund))
        elif os.path.exists(STATUS + "/cloud-unfertig"):
            self.cloud.setze_lage(GELB, txt("Upload unterbrochen, geht nach spätestens 20 Minuten von selbst weiter, wenn alle Laufwerke da sind"))
        else:
            self.cloud.lage.clear()
            self.cloud.lage.hide()
        self.cloud.knopf.setText(txt("Fortsetzen") if bis is not None else txt("Jetzt sichern"))
        self.cloud.knopf.setEnabled(eingerichtet and not laeuft)

    @staticmethod
    def cloud_pause():
        """None = keine Pause, 0 = bis auf Weiteres, sonst Unixzeit."""
        try:
            with open(STATUS + "/cloud-pause", encoding="ascii") as f:
                bis = int(f.read())
        except (OSError, ValueError):
            return None
        return bis if bis == 0 or bis > dt.datetime.now().timestamp() else None

    @staticmethod
    def cloud_wartet():
        """Akkubetrieb oder getaktetes Netz, der Helfer schreibt den Grund auf"""
        try:
            with open(STATUS + "/cloud-wartet", encoding="utf-8") as f:
                return f.read().strip()
        except OSError:
            return ""

    def pausenmenue(self, eltern):
        m = QMenu(eltern)

        def bis_uhr(stunde):
            jetzt = dt.datetime.now()
            ziel = jetzt.replace(hour=stunde, minute=0, second=0, microsecond=0)
            if ziel <= jetzt:
                ziel += dt.timedelta(days=1)
            return int((ziel - jetzt).total_seconds() // 60) + 1
        for t, minuten in ((txt("1 Stunde"), lambda: 60), (txt("3 Stunden"), lambda: 180), (txt("Bis 22 Uhr"), lambda: bis_uhr(22)),
                           (txt("Bis morgen früh (6 Uhr)"), lambda: bis_uhr(6)), (txt("Bis ich fortsetze"), lambda: 0)):
            m.addAction(t, lambda n=minuten: self.cloud_befehl("cloud-pause", str(n())))
        return m

    def cloud_befehl(self, *args):
        def fertig(rc, _, fehler):
            if rc:
                QMessageBox.warning(self, txt("Hat nicht geklappt"), fehler.strip() or txt("Fehler {0}").format(rc))
        skript(self, *args).fertig.connect(fertig)

    def fortschritt(self):
        self.neuer_zustand()
        self.laeufe_zeigen()
        self.lagen()
        self.cloud_warten()

    def neuer_zustand(self):
        """Der Dienst legt den Zustand erst einige Sekunden nach einem Lauf ab, bei der Cloud auch später. Dann neu lesen.
        Ein Alarm soll sofort zu sehen sein, sonst sucht man nach der Meldung vergeblich den Knopf zum Aufheben."""
        for datei, laden in (("status.json", self.laden), ("status-cloud.json", self.cloud_laden), ("alarm", self.laden)):
            try:
                stand = os.stat(f"{STATUS}/{datei}").st_mtime_ns
            except OSError:
                stand = 0        # noch nie abgelegt
            vorher = self.stand.get(datei)
            self.stand[datei] = stand
            if vorher not in (None, stand):
                laden()

    def laeufe_zeigen(self):
        for art, r in self.laeufe.items():
            try:
                with open(f"{STATUS}/fortschritt-{art}.json", encoding="utf-8") as f:
                    d = json.load(f)
                os.kill(int(d["pid"]), 0)
            except PermissionError:
                pass
            except (OSError, ValueError, KeyError):
                d = None
            vorher = self.fort.get(art)
            self.fort[art] = d
            r.setVisible(bool(d))
            if not d:
                if vorher:
                    (self.cloud_laden if art == "cloud" else self.laden)()
                    self.f.ampel()
                continue
            feste = {"h": txt("Interne Platte"), "taeglich": txt("Tägliche Prüfung"), "cloud": txt("Cloud"), "bericht": txt("Bericht")}
            if self.intern:
                feste[self.intern["name"]] = self.h.titel.text()
            ziel = feste.get(d["ziel"], txt("Externe Platte „{0}“").format(d["ziel"]))
            q = QUELLEN.get(d["quelle"], d["quelle"])
            r.kopf.setText(f"{ziel}: {txt('Sichere ') + q if q else d['text']}{', ' + d['teil'] if d.get('teil') else ''}")
            if d.get("cloud"):
                self.cloud_lauf(r, d)
            elif d.get("gesamt"):
                r.balken.setRange(0, 1000)
                r.balken.setValue(int(d["prozent"] * 10))
                r.balken.setFormat(f"{d['prozent']:.0f} %")
                rest = txt(", noch etwa {0}").format(dauer(d['rest'])) if d.get("rest") else ""
                datei = r.fein.fontMetrics().elidedText(d.get("datei") or "", Qt.TextElideMode.ElideMiddle,
                                                        max(200, r.balken.width()))
                r.fein.setText(txt("{0} von {1} dieser Quelle{2}\n{3}").format(groesse(d['bytes']), groesse(d['gesamt']), rest, datei))
            else:
                r.balken.setRange(0, 0)
                seit = d.get("schritt_seit")
                r.fein.setText(txt("Dieser Schritt läuft seit {0:%H:%M:%S} Uhr").format(dt.datetime.fromtimestamp(seit)) if seit else "")
            if not vorher:
                self.f.ampel()
        for k in (self.h, *self.externe.values()):   # nacheinander, nicht gleichzeitig
            k.knopf.setEnabled(not self.fort["lokal"] and getattr(k, "partuuid", None) not in self.startet.values())
        self.bericht_k.setEnabled(not self.fort["bericht"] and not self.bericht_an)

    @staticmethod
    def cloud_lauf(r, d):
        """Fortschritt des Uploads. Geschätztes heißt „etwa“ oder „mindestens“, der Rest ist gemessen."""
        komma = QLocale(SPRACHE)
        def mib(n): return komma.toString(n / 2**20, "f", 0 if n >= 100 * 2**20 else 1)
        def gib(n): return komma.toString(n / 2**30, "f", 2) + " GiB" if n >= 2**30 else mib(n) + " MiB"
        def kurz(n): return komma.toString(n / 1024, "f", 0) + " KiB/s"
        wie = txt("etwa") if d["messung"] else txt("mindestens")
        if d.get("gesamt"):
            r.balken.setRange(0, 10000)
            r.balken.setValue(int(d["prozent"] * 100))
            r.balken.setFormat(f"{wie} {komma.toString(d['prozent'], 'f', 2)} %")
        else:
            r.balken.setRange(0, 0)
        teile = []
        if d.get("gesamt"):
            teile.append(txt("{0} {1} von {2}").format(wie, gib(d['bytes']), gib(d['gesamt'])))
        if d["etappen"]:
            teile.append(txt("sicher abgeschlossen: {0}").format(gib(d['sicher'])))
        if d.get("etappe"):
            teile.append(txt("Etappe {0} von {1}").format(d['etappe'][0], d['etappe'][1]))
        z = [", ".join(teile)]
        lage = {"upload": txt("Lädt hoch"), "vorbereitung": txt("Bereitet vor: liest das Archivverzeichnis und vergleicht die Dateien"), "abschluss": txt("Schließt ab"),
                "lesen": txt("Liest Dateien ein, gerade gibt es nichts hochzuladen"),
                "unbekannt": txt("Vereinfachte Anzeige: Ob gerade etwas hochgeht, lässt sich nicht messen")}.get(d["lage"], "")
        if d["lage"] == "steht":
            lage = txt("Seit {0:%H:%M} Uhr geht nichts hoch").format(dt.datetime.fromtimestamp(d['seit']))
        elif d["lage"] == "upload" and "tempo" in d:
            lage += txt(" mit {0}").format(kurz(d['tempo']))
        if "lauf" in d:
            lage += txt(", in diesem Lauf {0}").format(gib(d['lauf']))
        z.append(lage)
        if d.get("rest"):
            grund = d["rest_grund"] or (txt("beim Schnitt der letzten Viertelstunde, {0}").format(kurz(d['schnitt'])) if d.get("schnitt") else "")
            z.append(txt("Noch etwa {0}").format(dauer(d['rest'])) + (f" ({grund})" if grund else ""))
        elif d["rest_grund"]:
            z.append(txt("Restzeit: {0}").format(d['rest_grund']))
        if d.get("hinweis"):
            z.append(d["hinweis"])
        m, breit = r.fein.fontMetrics(), max(300, r.balken.width())
        for o in d["offen"]:
            menge = txt("  ({0} von {1} MiB gelesen)").format(mib(o['pos']), mib(o['groesse'])) if "pos" in o else ""
            z.append(m.elidedText(o["name"], Qt.TextElideMode.ElideMiddle, breit - m.horizontalAdvance(menge)) + menge)
        r.fein.setWordWrap(True)
        r.fein.setText("\n".join(x for x in z if x))

    def abbrechen(self, art):
        d = self.fort.get(art)
        if d and art == "bericht":
            skript(self, "abbrechen", "bericht")
            return
        if not d or QMessageBox.question(
                self, txt("Sicherung abbrechen?"),
                txt("Die laufende Sicherung abbrechen? Frühere Stände bleiben erhalten, und beim nächsten "
                "Mal wird das schon Übertragene nicht noch einmal geschrieben.")
                + (txt(" Weiter geht es zur nächsten geplanten Zeit. Zum kurzen Anhalten gibt es „Pause“.") if art == "cloud" else "")) != QMessageBox.StandardButton.Yes:
            return
        skript(self, "abbrechen", d["ziel"])

    # --- Aktionen ---
    def menue(self, karte, ziel):
        m = karte.menue
        m.addAction(txt("Dateien zurückholen ..."), lambda: self.f.zurueck_zu(ziel))
        m.addSeparator()
        m.addAction(txt("Test-Wiederherstellung (Dokumente)"),
                    lambda: Ausgabe(self, txt("Test-Wiederherstellung: {0}").format(karte.titel.text()), "probe", ziel).show())
        m.addAction(txt("Test-Wiederherstellung (Ordner wählen) ..."), lambda: self.probe(karte, ziel))
        m.addAction(txt("Stichprobe prüfen"),
                    lambda: Ausgabe(self, txt("Stichprobe: {0}").format(karte.titel.text()), "pruefen", ziel).show())
        m.addAction(txt("Ganzes Archiv prüfen (dauert Stunden)"), lambda: self.ganz(karte, ziel))
        m.addSeparator()
        if ziel != "cloud":
            m.addAction(txt("Als Ordner im Dateimanager öffnen"), lambda: Ausgabe(
                self, txt("Stände als Ordner: {0}").format(karte.titel.text()), "oeffnen", ziel, stopp="staende",
                kopf=txt("Die Stände erscheinen gleich im Dateimanager, nach Datum benannt. Zum Beenden dieses Fenster schließen."),
                gut=txt("Geschlossen."), schlecht=txt("Hat nicht geklappt. Bitte die Ausgabe ansehen.")).show())
        m.addAction(txt("Passwörter verwalten ..."), lambda: ArchivPasswoerter(self, karte.titel.text(), ziel).exec())
        if karte is self.h:
            m.addSeparator()
            m.addAction(txt("Was wird gesichert? ..."), self.intern_aendern)
            m.addAction(txt("Zum Aushängen freigeben"), lambda: Ausgabe(
                self, txt("Interne Platte freigeben"), "intern-loesen", gut=txt("Freigegeben."), schlecht=txt("Hat nicht geklappt. Bitte die Ausgabe ansehen.")).show())
            m.addAction(txt("Interne Platte austragen ..."), self.intern_weg)

    def probe(self, karte, ziel):
        o = QFileDialog.getExistingDirectory(self, txt("Welcher Ordner soll testweise zurückgeholt werden?"), HEIM)
        if o:
            Ausgabe(self, txt("Test-Wiederherstellung: {0}").format(karte.titel.text()), "probe", ziel, o).show()

    def ganz(self, karte, ziel):
        if ziel == "cloud" and QMessageBox.question(
                self, txt("Alles herunterladen?"), txt("Dafür wird das ganze Cloud-Archiv heruntergeladen. Fortfahren?")) \
                != QMessageBox.StandardButton.Yes:
            return
        Ausgabe(self, txt("Vollprüfung: {0}").format(karte.titel.text()), "pruefen", ziel, "alles").show()

    def vergeben(self):
        s = self.h_status
        return {e["partuuid"].lower() for e in s["externe"]} | ({self.intern["wo"].lower()} if self.intern else set())

    def platte_neu(self):
        s = self.h_status
        if s and PlatteNeu(self, s["moeglich"], self.vergeben()).exec():
            self.laden()

    def intern_neu(self):
        s = self.h_status
        if s and InternNeu(self, s["moeglich"], {e["name"] for e in s["externe"]} | {n for n, _ in s["moeglich"]}, self.vergeben()).exec():
            self.laden()
            self.f.einst.laden()

    def intern_aendern(self):
        i = self.intern
        if PlatteAendern(self, i["name"], self.h_status["moeglich"], i["quellen"], ("intern-setzen", i["name"], i["wo"])).exec():
            self.laden()

    def intern_weg(self):
        if QMessageBox.question(
                self, txt("Interne Platte austragen?"), txt("Danach gibt es keine täglichen Stände mehr auf dieser Platte und keine tägliche Warnung vor "
                "Trojanern. Das vorhandene Archiv bleibt erhalten. Austragen?")) != QMessageBox.StandardButton.Yes:
            return

        def fertig(rc, aus, fehler):
            if rc:
                QMessageBox.warning(self, txt("Hat nicht geklappt"), (fehler or aus).strip()[-500:] or txt("Abgebrochen."))
            self.laden()
        skript(self, "intern-weg").fertig.connect(fertig)

    def platte_aendern(self, name):
        s = self.h_status
        e = next(x for x in s["externe"] if x["name"] == name)
        if PlatteAendern(self, name, s["moeglich"], e["quellen"]).exec():
            self.laden()

    def platte_weg(self, name):
        if QMessageBox.question(
                self, txt("Platte austragen?"), txt("„{0}“ wird beim Einstecken dann nicht mehr erkannt. Das Archiv auf der Platte bleibt erhalten. "
                                               "Austragen?").format(name)) == QMessageBox.StandardButton.Yes:
            skript(self, "platte-entfernen", name).fertig.connect(lambda *_: self.laden())

    def starten(self, *auftrag):
        # Ob ein Lauf klappt, meldet der Dienst selbst. Hier zählt nur, ob er überhaupt startet.
        def fertig(rc, _, fehler):
            if rc and "Job for" not in fehler:
                QMessageBox.warning(self, txt("Start fehlgeschlagen"), fehler.strip() or txt("Fehler {0}").format(rc))
        skript(self, "starten", *auftrag).fertig.connect(fertig)

    def bericht(self):
        self.bericht_an = True
        self.bericht_k.setEnabled(False)

        def fertig(rc, _, fehler):
            self.bericht_an = False
            if rc:
                QMessageBox.warning(self, txt("Bericht"), fehler.strip() or txt("Fehler {0}").format(rc))
            self.f.proto.wahl.setCurrentIndex(self.f.proto.wahl.findData("bericht"))
            self.f.tabs.setCurrentWidget(self.f.proto)
            self.f.proto.laden()
        skript(self, "bericht").fertig.connect(fertig)

    def extern_starten(self, name):
        self.startet[name] = self.externe[name].partuuid
        self.fortschritt()

        def fertig(rc, _aus, fehler):
            self.startet.pop(name, None)
            if rc:
                QMessageBox.warning(self, txt("Sicherung nicht gestartet"), fehler.strip()[-500:] or txt("Unbekannter Fehler."))
            self.laden()
        skript(self, "jetzt", name).fertig.connect(fertig)

    def alarm_zeigen(self):
        k = QMessageBox(self)
        k.setIcon(QMessageBox.Icon.Warning)
        k.setWindowTitle(txt("Auffällige Änderungen"))
        k.setTextFormat(Qt.TextFormat.PlainText)
        k.setText(txt("Kannst du dir diese Änderungen erklären, etwa weil du viel verschoben oder gelöscht hast?"))
        k.setInformativeText((self.h_status or {}).get("alarm", "")[:1500])
        ja = k.addButton(txt("Ja, Alarm aufheben"), QMessageBox.ButtonRole.DestructiveRole)
        nein = k.addButton(txt("Nein, Alarm behalten"), QMessageBox.ButtonRole.RejectRole)
        k.setDefaultButton(nein)
        k.exec()
        if k.clickedButton() is ja:
            skript(self, "entwarnung", "ja").fertig.connect(lambda *_: self.laden())


class Liste(Dialog):
    """Absätze, Listen von Dateien und Knöpfe. wahl ist danach die Kennung des Knopfs, leer = abgebrochen"""
    BREITE = 760

    def __init__(self, eltern, titel):
        super().__init__(eltern)
        self.setWindowTitle(titel)
        self.wahl = ""
        self.v = QVBoxLayout(self)
        self.knoepfe = QHBoxLayout()
        self.knoepfe.addStretch()
        self.v.addLayout(self.knoepfe)

    def absatz(self, text):
        t = QLabel()
        t.setTextFormat(Qt.TextFormat.PlainText)
        t.setText(text)
        t.setWordWrap(True)
        self.v.insertWidget(self.v.count() - 1, t)

    def liste(self, zeilen, kopf):
        b = QTreeWidget()
        b.setRootIsDecorated(False)
        b.setHeaderLabels(list(kopf))
        b.addTopLevelItems([QTreeWidgetItem(list(z)) for z in zeilen])
        b.header().setStretchLastSection(len(kopf) == 1)
        b.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for i in range(1, len(kopf)):
            b.header().setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        b.setMinimumHeight(min(200, 60 + 24 * len(zeilen)))
        self.v.insertWidget(self.v.count() - 1, b, 1)
        return b

    def knopf(self, text, wahl, vorgabe=False):
        k = QPushButton(text)
        k.setDefault(vorgabe)
        k.setAutoDefault(vorgabe)
        k.clicked.connect(lambda: self.waehlen(wahl))
        self.knoepfe.addWidget(k)
        return k

    def waehlen(self, wahl):
        self.wahl = wahl
        (self.accept if wahl else self.reject)()


class Ablage(Dialog):
    """Was beim Zurückdrehen beiseitegelegt wurde: ansehen, wieder einsetzen, herausholen, löschen"""
    BREITE = 960

    def __init__(self, eltern):
        super().__init__(eltern)
        self.setWindowTitle(txt("Ablage"))
        v = QVBoxLayout(self)
        t = QLabel(txt("Bei jedem Zurückdrehen und Rückgängigmachen kopiert Restwell den Zustand, der gerade galt, vollständig hierher. Diese Kopie löscht nur, wer hier auf „Löschen“ klickt."))
        t.setWordWrap(True)
        v.addWidget(t)
        self.liste = QTreeWidget()
        self.liste.setRootIsDecorated(False)
        self.liste.setHeaderLabels([txt("Was"), txt("Gilt gerade"), txt("In der Ablage"), txt("Größe")])
        self.liste.header().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.liste.header().setStretchLastSection(False)
        self.liste.header().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        for i, b in ((0, 190), (1, 260), (3, 80)):
            self.liste.setColumnWidth(i, b)
        self.liste.setMinimumHeight(240)
        self.liste.itemSelectionChanged.connect(self.zeigen)
        v.addWidget(self.liste, 1)
        self.warum = QLabel()
        self.warum.setWordWrap(True)
        v.addWidget(self.warum)
        self.platz = QLabel()
        self.platz.setWordWrap(True)
        v.addWidget(self.platz)
        z = QHBoxLayout()
        self.weg, self.heraus, self.tausch, zu = (QPushButton(x) for x in (txt("Löschen ..."), txt("Zum Nachsehen herausholen"), txt("Rückgängig ..."), txt("Schließen")))
        for k, tun in ((self.weg, self.loeschen), (self.heraus, self.herausholen), (self.tausch, self.tauschen), (zu, self.accept)):
            k.setAutoDefault(False)
            k.clicked.connect(tun)
        for k in (self.weg, self.heraus):
            z.addWidget(k)
        z.addStretch()
        for k in (self.tausch, zu):
            z.addWidget(k)
        v.addLayout(z)
        self.laden()

    def laden(self):
        self.liste.clear()
        self.alle = zurueckdrehen.register()
        for e in reversed(self.alle):
            i = QTreeWidgetItem([", ".join(e["namen"]), *zurueckdrehen.eintrag_text(e), groesse(e["groesse"]) if e.get("groesse") else ""])
            i.setData(0, Qt.ItemDataRole.UserRole, e["nr"])
            for n in range(3):
                i.setToolTip(n, i.text(n))
            self.liste.addTopLevelItem(i)
        self.platz.setText(zurueckdrehen.platz_text(self.alle))
        if self.alle:
            self.liste.setCurrentItem(self.liste.topLevelItem(0))
        self.zeigen()

    def gewaehlt(self):
        i = self.liste.currentItem()
        return next((e for e in self.alle if i and e["nr"] == i.data(0, Qt.ItemDataRole.UserRole)), None)

    def zeigen(self):
        e = self.gewaehlt()
        w = zurueckdrehen.lage()
        wartet = bool(w and w["lage"] == "wartet")
        grund = zurueckdrehen.sperrgrund(e) if e else ""
        self.weg.setEnabled(bool(e) and not wartet)
        self.heraus.setEnabled(bool(e) and not e.get("offen") and any(not p.startswith("/") for p in e["pfade"]))
        self.tausch.setEnabled(bool(e) and not grund and not wartet)
        self.tausch.setText(txt("Wieder anwenden ...") if e and e["lage"] == schritte.WEG else txt("Rückgängig ..."))
        if not e:
            text = txt("In der Ablage liegt nichts.")
        elif wartet:
            text = txt("Es ist schon etwas vorgemerkt. Bitte zuerst neu starten oder die Vormerkung verwerfen.")
        else:
            text = grund
        self.warum.setText(text)

    def rufen(self, *befehl, danach=None):
        self.setEnabled(False)

        def fertig(rc, aus, fehler):
            self.setEnabled(True)
            if rc:
                QMessageBox.warning(self, txt("Nicht möglich"), fehler.strip()[-1000:] or txt("Unbekannter Fehler."))
            elif danach:
                danach(aus.strip())
            self.laden()
        skript(self, *befehl).fertig.connect(fertig)

    def tauschen(self):
        if wechsel_fragen(self, self.gewaehlt(), self.laden):
            self.setEnabled(False)

    def herausholen(self):
        def fertig(aus):
            ort, _, warnung = aus.partition("\n")
            (QMessageBox.warning if warnung else QMessageBox.information)(self, txt("Ablage"), (warnung + "\n\n" if warnung else "") + txt(
                "Eine Kopie liegt jetzt in {0}. Punkte am Anfang der Ordnernamen fehlen dort, damit du sie siehst.").format(ort))
        self.rufen("zurueckdrehen-herausholen", str(self.gewaehlt()["nr"]), danach=fertig)

    def loeschen(self):
        e = self.gewaehlt()
        if QMessageBox.warning(self, txt("Endgültig löschen?"), f"{', '.join(e['namen'])}\n{zurueckdrehen.eintrag_text(e)[1]}\n\n" + txt(
                "Dieser Zustand lässt sich danach nicht mehr zurückholen. Was gerade gilt, bleibt.") + "\n\n" + zurueckdrehen.loeschen_folgen(e),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel) == QMessageBox.StandardButton.Yes:
            self.loeschen_lassen(e, "")

    def loeschen_lassen(self, e, gesehen):
        def fertig(rc, aus, fehler):
            self.setEnabled(True)
            if rc == 4:      # Darin liegt etwas, das es vielleicht sonst nirgends gibt. Das sieht nur root
                summe, liste, _ = zurueckdrehen.systemteil_geaendert(aus)
                k = Liste(self, txt("Endgültig löschen?"))
                k.absatz(zurueckdrehen.einmalig_warnung())
                k.liste([(p, zurueckdrehen.ART[a]) for p, a in liste], (txt("Datei oder Ordner"), txt("Warum")))
                k.knopf(txt("Abbrechen"), "", vorgabe=True)
                k.knopf(txt("Trotzdem löschen"), "los")
                k.exec()
                if k.wahl:
                    self.loeschen_lassen(e, summe)
                    return
            elif rc:
                QMessageBox.warning(self, txt("Nicht möglich"), fehler.strip()[-1000:] or txt("Unbekannter Fehler."))
            self.laden()
        self.setEnabled(False)
        skript(self, "zurueckdrehen-entfernen", str(e["nr"]), gesehen).fertig.connect(fertig)


def wechsel_fragen(eltern, e, danach, liste=False, gesehen="", doppelt=()):
    """Vor jedem Rückgängig oder Wiederanwenden: warnen, Betroffenes nennen, Sicherung anbieten. True = es läuft etwas, danach() folgt"""
    if liste is False:
        liste, doppelt = zurueckdrehen.aenderungen(e), zurueckdrehen.hardlinks(e)
    k = Liste(eltern, txt("Rückgängig machen") if e["lage"] == schritte.AN else txt("Wieder anwenden"))
    k.absatz(zurueckdrehen.VORHER_LESEN)
    k.absatz(", ".join(e["namen"]) + "\n" + txt("Beim nächsten Neustart gilt wieder: {0}").format(zurueckdrehen.eintrag_text(e)[1]))
    k.absatz(zurueckdrehen.warnung(e, liste, not gesehen))
    if liste:
        k.liste([(p, zurueckdrehen.ART[a]) for p, a in liste], (txt("Datei oder Ordner"), txt("Seitdem")))
    if doppelt:
        k.absatz(zurueckdrehen.hardlink_warnung(True))
        k.liste([(p,) for p in doppelt], (txt("Datei oder Ordner"),))
    k.knopf(txt("Abbrechen"), "", vorgabe=True)
    if liste or liste is None:
        k.absatz(zurueckdrehen.hinweis_ablage())
    k.knopf(txt("Ohne Sicherung vormerken"), "los")
    k.knopf(txt("Zuerst sichern (empfohlen)"), "sichern")
    k.exec()
    if not k.wahl:
        return False

    def fertig(rc, aus, fehler):
        eltern.setEnabled(True)
        if rc == 4 and k.wahl == "los":      # am Systemteil hat sich etwas geändert, das nur root sehen kann
            summe, neu, links = zurueckdrehen.systemteil_geaendert(aus)
            if not wechsel_fragen(eltern, e, danach, neu, summe, links):
                danach()
            return
        if rc:
            QMessageBox.warning(eltern, txt("Nicht möglich"), fehler.strip()[-1000:] or txt("Nichts geändert."))
        else:
            QMessageBox.information(eltern, txt("Vorgemerkt"), txt("Bereit. Ausgetauscht wird beim nächsten Neustart, vor der Anmeldung."))
        danach()

    def gesichert(fehler):
        eltern.setEnabled(True)
        if fehler:
            QMessageBox.warning(eltern, txt("Nicht möglich"), fehler)
        elif fehler is not None and wechsel_fragen(eltern, e, danach):
            return
        danach()
    eltern.setEnabled(False)
    if k.wahl == "sichern":
        sichern_und_nachsehen(eltern, e["pfade"], gesichert)
    else:
        skript(eltern, "zurueckdrehen-wechseln", str(e["nr"]), gesehen).fertig.connect(fertig)
    return True


def sichern_und_nachsehen(eltern, pfade, danach):
    """Vor dem Zurückdrehen sichern und danach im Archiv nachsehen. danach(Fehlertext), leer = weiter, None = der Benutzer hat abgebrochen"""
    auftrag = zurueckdrehen.vorsicherung_auftrag(pfade)

    def gesichert(rc, _, fehler):
        if rc:
            danach(fehler.strip()[-1000:] or txt("Die Sicherung hat nicht geklappt. Es wurde nichts geändert."))
            return

        def nachgesehen(rc, aus, _):      # in einem eigenen Programm, denn große Ordner zu lesen dauert
            try:
                titel, text, gut = json.loads(aus)
            except ValueError:
                titel, text, gut = zurueckdrehen.gesichert_text([], {"zahl": "", "pfade": []})
            if gut:
                QMessageBox.information(eltern, titel, text)
                danach("")
                return
            k = Liste(eltern, titel)      # Er wollte sichern, und das hat nicht ganz geklappt. Weiter geht es nur, wenn er es jetzt so will
            k.absatz(text)
            k.knopf(txt("Abbrechen"), "", vorgabe=True)
            k.knopf(txt("Trotzdem weiter"), "los")
            k.exec()
            danach("" if k.wahl else None)
        skript(eltern, "zurueckdrehen-nachsehen", eingabe=json.dumps({"pfade": pfade, "auftrag": json.loads(auftrag)})).fertig.connect(nachgesehen)
    skript(eltern, "zurueckdrehen-sichern", eingabe=auftrag + "\n").fertig.connect(gesichert)


class Zurueckdrehen(Dialog):
    """Auswählen, welche Einstellungen auf den Stand von damals zurückgehen, holen und für den nächsten Neustart vormerken."""
    BREITE = 720

    def __init__(self, eltern, gruppen, stand, sysstand, ziel, halb=False, damals=(), listen=None, system_halb=False):
        super().__init__(eltern)
        self.setWindowTitle(txt("Einstellungen zurückdrehen"))
        self.damals, self.listen, self.halb, self.system_halb = set(damals), listen, halb, system_halb
        self.ziel, self.stand, self.sysstand = ziel, stand["id"], sysstand
        self.zeit = zurueckdrehen.zeitpunkt(stand).astimezone().strftime("%d.%m.%Y %H:%M")
        v = QVBoxLayout(self)
        t = QLabel(txt("Auf den Stand vom {0}. Deine Dokumente und Bilder bleiben, wie sie sind. Ausgetauscht wird beim nächsten Neustart vor der Anmeldung. Der "
                       "jetzige Zustand kommt in die Ablage und bleibt dort, bis du ihn löschst.").format(self.zeit))
        t.setWordWrap(True)
        v.addWidget(t)
        t = QLabel(zurueckdrehen.VORHER_LESEN)
        t.setWordWrap(True)
        v.addWidget(t)
        if halb:
            h = QLabel(zurueckdrehen.HALB)
            h.setWordWrap(True)
            v.addWidget(h)
        self.liste = QTreeWidget()
        self.liste.setHeaderLabels([txt("Name"), txt("Größe")])
        self.liste.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.liste.header().setStretchLastSection(False)
        self.liste.setMinimumHeight(330)
        v.addWidget(self.liste, 1)
        self.eintraege = []
        for art, titel, auf in (("fest", txt("Desktop und Terminal"), True), ("einstellungen", txt("Einstellungen einzelner Programme"), True),
                                ("system", txt("System"), True), ("daten", txt("⚠️ Mit Daten: Auch Lesezeichen, Mails, Spielstände oder Ähnliches gehen zurück"), False)):
            hier = [(g["name"], g["groesse"], g) for g in gruppen if g["art"] == art] if art != "system" else \
                [(name, None, k) for k, (name, _) in zurueckdrehen.SYSTEM.items() if sysstand]
            if not hier:
                continue
            k = QTreeWidgetItem([titel, ""])
            self.liste.addTopLevelItem(k)
            k.setFirstColumnSpanned(True)
            for name, n, was in hier:
                e = QTreeWidgetItem([name, "" if n is None else groesse(n)])
                e.setFlags(e.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                e.setCheckState(0, Qt.CheckState.Unchecked)
                k.addChild(e)
                self.eintraege.append((e, art, was))
            k.setExpanded(auf)
        self.warnung = QLabel()
        self.warnung.setWordWrap(True)
        v.addWidget(self.warnung)
        z = QHBoxLayout()
        z.addStretch()
        self.ab, self.los = QPushButton(txt("Abbrechen")), QPushButton(txt("Holen und vormerken"))
        self.ab.clicked.connect(self.reject)
        self.los.clicked.connect(lambda: self.holen())
        z.addWidget(self.ab)
        z.addWidget(self.los)
        v.addLayout(z)
        self.laeuft = False
        self.liste.itemChanged.connect(self.zeigen)
        self.zeigen()

    def gewaehlt(self):
        an = [(art, was) for e, art, was in self.eintraege if e.checkState(0) == Qt.CheckState.Checked]
        return [w for art, w in an if art != "system"], [w for art, w in an if art == "system"]

    def zeigen(self, *_):
        g, system = self.gewaehlt()
        self.los.setEnabled(bool(g or system) and not self.laeuft)
        daten = [x["name"] for x in g if x["art"] == "daten"]
        self.warnung.setText(txt("⚠️ Bei {0} geht alles auf den {1} zurück. Was seitdem dazukam, liegt dann nur noch in der Ablage.").format(", ".join(daten), self.zeit) if daten else "")

    def modus(self):
        """Was fehlt im Stand? Ohne Antwort des Benutzers wird nie gemischt. Rückgabe (modus, behalten) oder None"""
        ab = zurueckdrehen.abweichungen(HEIM, *self.gewaehlt(), self.damals, self.listen, self.halb)
        doppelt = zurueckdrehen.hardlinks_heute(HEIM, [p for g in self.gewaehlt()[0] for p in g["pfade"] + g["weg"]])
        bleibt = zurueckdrehen.bleibendes(self.gewaehlt()[0])
        if not ab["fragen"] and not ab["weg"] and not doppelt and not bleibt:
            return "exakt", []
        k = Liste(self, txt("Bitte vorher ansehen"))
        if ab["fragen"]:
            k.absatz(txt("⚠️ Diese Dateien fehlen in der Sicherung. Genau wie damals wird es nur, wenn sie in die Ablage kommen. Bleiben sie, bekommt das Programm eine Mischung aus "
                         "Alt und Neu und kann damit Probleme haben."))
            k.liste([(a, b) for a, b in ab["fragen"]], (txt("Datei oder Ordner"), txt("Warum")))
        if ab["weg"]:
            k.absatz(txt("Das gab es damals noch nicht. Es kommt in die Ablage und ist danach nicht mehr aktiv:"))
            k.liste([(a,) for a in ab["weg"]], (txt("Datei oder Ordner"),))
        if bleibt:
            k.absatz(zurueckdrehen.BLEIBT)
            k.liste([(a,) for a in bleibt], (txt("Datei oder Ordner"),))
        if doppelt:
            k.absatz(zurueckdrehen.hardlink_warnung())
            k.liste([(a,) for a in doppelt], (txt("Datei oder Ordner"),))
        k.knopf(txt("Abbrechen"), "", vorgabe=True)
        if ab["fragen"]:
            k.knopf(txt("Auf dem heutigen Stand behalten"), "behalten")
        k.knopf(txt("Genau wie gesichert (empfohlen)") if ab["fragen"] else txt("Weiter"), "exakt")
        k.exec()
        return (k.wahl, [a for a, _ in ab["fragen"] if not a.startswith("/")] if k.wahl == "behalten" else []) if k.wahl else None

    def holen(self, gesichert=None):
        """gesichert: was der Benutzer gerade zuerst gesichert hat"""
        if self.gewaehlt()[1] and self.system_halb and gesichert is None:
            k = Liste(self, txt("Bitte vorher ansehen"))
            k.absatz(zurueckdrehen.HALB_SYSTEM)
            k.knopf(txt("Abbrechen"), "", vorgabe=True)
            k.knopf(txt("Trotzdem weiter"), "los")
            k.exec()
            if not k.wahl:
                return
        wie = self.modus()
        if not wie:
            return
        plan = zurueckdrehen.plan_machen(*self.gewaehlt(), self.stand, self.zeit, self.sysstand, *wie)
        if gesichert is None or not set(zurueckdrehen.plan_pfade(plan)) <= set(gesichert):      # auch, wenn inzwischen etwas dazukam
            k = Liste(self, txt("Zuerst sichern?"))
            k.absatz(txt("Der jetzige Zustand kommt in die Ablage. Eine Sicherung ist sie nicht. Sichere ihn deshalb am besten zuerst."))
            k.knopf(txt("Abbrechen"), "", vorgabe=True)
            k.knopf(txt("Ohne Sicherung weiter"), "los")
            if self.sichern_geht():
                k.knopf(txt("Zuerst sichern (empfohlen)"), "sichern")
            else:
                k.absatz(txt("Gerade ist deine externe Platte zum Ansehen geöffnet. Zum Sichern brich hier ab, schließe das Archiv und klicke in der Übersicht bei der Platte auf „Jetzt sichern“."))
            k.exec()
            if not k.wahl:
                return
            if k.wahl == "sichern":
                self.sichern(zurueckdrehen.plan_pfade(plan))
                return
        self.holen_lassen(plan)

    def sichern_geht(self):
        """Ist eine externe Platte geöffnet, kann sie nicht zugleich gesichert und danach ausgehängt werden"""
        intern = (getattr(getattr(self.parent(), "f", None), "ueber", None) and self.parent().f.ueber.h_status or {}).get("intern")
        return self.ziel == "cloud" or bool(intern)

    def sperren(self, zu, warum=""):
        self.laeuft = zu
        self.liste.setEnabled(not zu)
        self.ab.setEnabled(not zu)
        self.zeigen()
        if zu:
            self.warnung.setText(warum)

    def sichern(self, pfade):
        def fertig(fehler):
            self.sperren(False)
            if fehler:
                QMessageBox.warning(self, txt("Nicht möglich"), fehler)
            if fehler != "":
                return
            self.holen(pfade)      # noch einmal nachsehen, denn inzwischen kann sich etwas geändert haben
        self.sperren(True, txt("Sichere zuerst deinen jetzigen Zustand. Je nach Menge dauert das wenige Minuten bis Stunden. Danach vergleicht Restwell deine Einstellungen mit dem Archiv. Den Fortschritt zeigt die Übersicht."))
        sichern_und_nachsehen(self, pfade, fertig)

    def holen_lassen(self, plan):
        self.sperren(True, txt("Hole die Einstellungen aus dem Archiv. Vorher wirst du nach deinem Linux-Passwort gefragt."))

        def fertig(rc, aus, fehler):
            self.sperren(False)
            if rc in (4, 5):      # Hardlinks am Systemteil, die nur root sehen kann, oder Gruppen, die sich nicht herstellen lassen. Noch ist nichts vorgemerkt
                k = Liste(self, txt("Bitte vorher ansehen"))
                k.absatz(aus.strip())
                k.knopf(txt("Abbrechen"), "", vorgabe=True)
                k.knopf(txt("Weiter"), "los")
                k.exec()
                if k.wahl:
                    self.holen_lassen({**plan, "hardlinks" if rc == 4 else "fremde_gruppen": True})
                return
            if rc:
                QMessageBox.warning(self, txt("Nicht alles hat geklappt"), txt("Es wurde nichts geändert.") + "\n\n" + fehler.strip()[-1500:])
                return
            QMessageBox.information(self, txt("Einstellungen zurückdrehen"), txt("Bereit. Ausgetauscht wird beim nächsten Neustart, vor der Anmeldung."))
            self.accept()
        skript(self, "zurueckdrehen-holen", self.ziel, "offen", eingabe=json.dumps(plan)).fertig.connect(fertig)

    def reject(self):
        if not self.laeuft:
            super().reject()


class GanzerRechner(Dialog):
    """Alles zeigen, was zu einem Stand gehört, auswählen und in einen neuen Ordner holen. Das eigentliche macht rechner.py als root, hier wird nur gefragt"""
    BREITE = 820

    def __init__(self, eltern, ziel):
        super().__init__(eltern)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle(txt("Ganzen Rechner zurückholen"))
        self.liste, self.wahl, self.wohin, self.rest, self.danach, self.holt, self.zu, self.passt = None, [], "", "", None, False, False, False
        v = QVBoxLayout(self)
        z = QHBoxLayout()
        self.stand = QComboBox()
        self.stand.activated.connect(self.anderer_stand)
        z.addWidget(QLabel(txt("Stand vom:")))
        z.addWidget(self.stand, 1)
        v.addLayout(z)
        self.kopf = QLabel(txt("Einen Moment. Gleich wirst du nach deinem Linux-Passwort gefragt."))
        self.kopf.setTextFormat(Qt.TextFormat.PlainText)
        self.kopf.setWordWrap(True)
        v.addWidget(self.kopf)
        self.baum = QTreeWidget()
        self.baum.setRootIsDecorated(False)
        self.baum.setHeaderLabels([txt("Was"), txt("Größe"), txt("Stand vom")])
        self.baum.setMinimumHeight(260)
        self.baum.header().setStretchLastSection(False)
        self.baum.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for i in 1, 2:
            self.baum.header().setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        self.baum.itemChanged.connect(self.rechnen)
        v.addWidget(self.baum, 1)
        z = QHBoxLayout()
        self.ort = QLabel(txt("Noch kein Ziel gewählt."))
        self.ort.setTextFormat(Qt.TextFormat.PlainText)
        self.ort.setWordWrap(True)
        self.waehlen = QPushButton(txt("Ziel wählen ..."))
        self.waehlen.clicked.connect(self.ziel_waehlen)
        z.addWidget(self.ort, 1)
        z.addWidget(self.waehlen)
        v.addLayout(z)
        self.balken = QProgressBar()
        self.balken.setRange(0, 0)
        v.addWidget(self.balken)
        h = QLabel(txt("Restwell legt am Ziel einen neuen Ordner an. An deinen jetzigen Dateien ändert sich nichts. Programme werden dabei nicht installiert."))
        h.setWordWrap(True)
        v.addWidget(h)
        z = QHBoxLayout()
        z.addStretch()
        self.los = QPushButton(txt("Zurückholen"))
        self.los.clicked.connect(self.holen)
        self.ende = QPushButton(txt("Abbrechen"))
        self.ende.clicked.connect(self.close)
        z.addWidget(self.los)
        z.addWidget(self.ende)
        v.addLayout(z)
        self.b = skript(self, "rechner-sitzung", ziel)
        self.b.zeile.connect(self._zeile)
        self.b.fertig.connect(self._weg)
        self.fragen({"was": "liste"}, self.zeigen)

    # --- Gespräch mit rechner.py, immer nur eine Frage zugleich
    def fragen(self, auftrag, danach):
        self.danach = danach
        self.b.p.write(json.dumps(auftrag).encode() + b"\n")
        self.balken.setRange(0, 0)
        self.balken.show()
        self.sperren()

    def sperren(self):
        frei = self.danach is None and not self.zu
        for w in (self.stand, self.baum, self.waehlen):
            w.setEnabled(frei and self.liste is not None)
        self.los.setEnabled(frei and self.passt and bool(self.gewaehlt()))

    def _zeile(self, text):
        self.rest += text
        *ganze, self.rest = self.rest.split("\n")
        for z in ganze:
            try:
                d = json.loads(z)
            except ValueError:
                continue
            if "fortschritt" in d:
                self.fortschritt(d)
                continue
            danach, self.danach = self.danach, None
            self.balken.hide()
            if "fehler" in d:
                self.gescheitert(d["fehler"])
            elif danach:
                danach(next(iter(d.values())))
            self.sperren()

    def _weg(self, rc, _, fehler):
        """Das Gespräch ist zu Ende: Passwort abgebrochen, Platte nicht da, Vorgang beendet"""
        war_offen, self.danach, self.zu, self.holt = self.danach is not None, None, True, False
        self.balken.hide()
        if war_offen:
            self.kopf.setText(fehler.strip()[-600:] or txt("Abgebrochen."))
        self.ende.setText(txt("Schließen"))
        self.sperren()

    def gescheitert(self, text):
        self.holt = False
        self.ende.setText(txt("Schließen"))
        QMessageBox.warning(self, txt("Nicht möglich"), text[-3000:])
        if self.liste:
            self.stand.setCurrentIndex(self.stand.findData(self.liste["stand"]))
            self.kopf.setText("\n".join(rechner.kopf(self.liste)))
        else:
            self.kopf.setText(text[-600:])

    # --- Auswahl
    def zeigen(self, liste):
        self.liste = liste
        if not self.stand.count():
            for s in liste["staende"]:
                self.stand.addItem(f"{rechner.wann(s['zeit'])}, {s['rechner']}" + (" " + txt("(unvollständig)") if s["halb"] else ""), s["id"])
        self.stand.setCurrentIndex(self.stand.findData(liste["stand"]))
        self.kopf.setText("\n".join(rechner.kopf(liste)))
        self.baum.blockSignals(True)
        self.baum.clear()
        for t in liste["teile"]:
            k = QTreeWidgetItem([rechner.titel(t, liste["cloud"]), rechner.groesse(t["bytes"]), rechner.wann(t["zeit"])])
            k.setToolTip(0, "\n".join(t["pfade"][:20]))
            k.setCheckState(0, Qt.CheckState.Checked if t["gewaehlt"] else Qt.CheckState.Unchecked)
            self.baum.addTopLevelItem(k)
            for h in rechner.hinweise(t, liste["zeit"]):      # als eigene Zeile darunter, in einer Spalte wäre die Warnung abgeschnitten
                u = QTreeWidgetItem(k, [h])
                u.setToolTip(0, h)
                u.setFlags(Qt.ItemFlag.ItemIsEnabled)
                u.setFirstColumnSpanned(True)
            k.setExpanded(True)
        for f in liste["fehlt"]:
            k = QTreeWidgetItem([rechner.fehlt_text(f)])
            k.setDisabled(True)
            self.baum.addTopLevelItem(k)
            k.setFirstColumnSpanned(True)
        self.baum.blockSignals(False)
        self.rechnen()

    def anderer_stand(self):
        if self.stand.currentData() != self.liste["stand"]:
            self.kopf.setText(txt("Restwell sieht nach, was sich zurückholen lässt. Bei großen Archiven dauert das einige Minuten ..."))
            self.fragen({"was": "liste", "stand": self.stand.currentData()}, self.zeigen)

    def gewaehlt(self):
        return [t for i, t in enumerate(self.liste["teile"]) if self.baum.topLevelItem(i).checkState(0) == Qt.CheckState.Checked] if self.liste else []

    def rechnen(self, *_):
        brauche = sum(rechner.bedarf(t["bytes"], t["dateien"]) for t in self.gewaehlt())
        text, self.passt = [txt("Nötig: {0}").format(rechner.groesse(brauche))], False
        if self.wohin:
            self.passt = brauche + self.platz["reserve"] <= self.platz["frei"]
            text = [txt("Wohin: {0}").format(self.wohin), txt("Platz: {0} nötig, {1} frei").format(rechner.groesse(brauche), rechner.groesse(self.platz["frei"]))]
            if not self.passt:
                text.append(txt("Das reicht nicht. Wähle ein anderes Ziel, schaffe Platz oder hole weniger zurück."))
            elif self.platz["gleich"]:
                text.append(txt("⚠️ Das Archiv liegt auf demselben Laufwerk. Fällt es aus, sind beide weg."))
        self.ort.setText("\n".join(text))
        self.sperren()

    def ziel_waehlen(self):
        da = rechner.orte()
        basis = rechner.ort_vorbereiten(da[0][0]) if da else HEIM
        wohin = QFileDialog.getExistingDirectory(self, txt("Wohin soll es zurückgeholt werden?"), basis)
        if wohin:
            wohin = os.path.realpath(wohin)

            def geprueft(z):
                self.wohin, self.platz = wohin, z
                self.rechnen()
            self.fragen({"was": "ziel", "wohin": wohin}, geprueft)

    # --- Holen
    def holen(self):
        self.wahl, self.holt = self.gewaehlt(), True
        self.fragen(rechner.auftrag_bauen(self.liste, self.wahl, self.wohin), self.fertig)
        self.ende.setText(txt("Abbrechen"))
        self.kopf.setText(txt("Hole zurück ... Du kannst nebenher weiterarbeiten."))

    def fortschritt(self, d):
        t = rechner.titel(self.wahl[d["teil"]], self.liste["cloud"])
        self.balken.setRange(0, 0 if d["pruefen"] else 100)
        self.balken.setValue(d["fortschritt"])
        self.kopf.setText((txt("Prüfe ({0} von {1}): {2}") if d["pruefen"] else txt("Hole zurück ({0} von {1}): {2}")).format(d["teil"] + 1, len(self.wahl), t))

    def fertig(self, erg):
        self.holt = False
        self.ende.setText(txt("Schließen"))
        self.passt, self.wohin = False, ""      # Ein zweiter Klick soll nicht alles noch einmal holen
        text = rechner.schluss(erg)
        self.kopf.setText(text)
        self.ort.setText(txt("Einzelheiten stehen dort in der Datei „{0}“.").format(txt("Was hier liegt") + ".txt"))
        offen = [f"{e['ordner']}:\n" + "\n".join(a) for e in erg["teile"] if (a := rechner.maengel_text(e))]
        if offen:
            k = Liste(self, txt("Ganzen Rechner zurückholen"))
            k.absatz(text)
            f = QPlainTextEdit("\n\n".join(offen), readOnly=True)
            f.setMinimumHeight(260)
            k.v.insertWidget(k.v.count() - 1, f, 1)
            k.knopf(txt("Schließen"), "", vorgabe=True)
            k.exec()
        if rechner.fertig(erg):
            QDesktopServices.openUrl(QUrl.fromLocalFile(erg["ort"]))

    def closeEvent(self, e):
        if not self.zu:
            if self.holt and QMessageBox.question(self, txt("Abbrechen?"), txt("Das Zurückholen abbrechen? Was schon ankam, bleibt als „unfertig“ liegen.")) != QMessageBox.StandardButton.Yes:
                e.ignore()
                return
            if self.danach:
                skript(self.parent(), "abbrechen", "abfrage")
                if self.holt:      # Wo etwas liegen blieb, steht in der letzten Antwort
                    self.holt = False
                    e.ignore()
                    return
            self.b.p.closeWriteChannel()
            self.b.setParent(self.parent())      # läuft noch zu Ende: Platte abgeben
            self.b.zeile.disconnect()
            self.b.fertig.disconnect()
        e.accept()

    def reject(self):      # Esc
        self.close()


class Zurueckholen(QWidget):
    """Stand auswählen, Ordner durchsehen, Dateien in einen neuen Ordner zurückholen."""
    PFAD = Qt.ItemDataRole.UserRole
    ORDNER = Qt.ItemDataRole.UserRole + 1
    META = Qt.ItemDataRole.UserRole + 2
    GROESSE = Qt.ItemDataRole.UserRole + 3

    @staticmethod
    def modus(text):
        """"-rwxr-x---" als Zahl. Sonderrechte werden nicht übernommen."""
        m = 0o600
        if text and len(text) >= 10:
            m = sum(1 << (8 - i) for i, c in enumerate(text[-9:]) if c not in "-ST")
        return stat.S_IMODE(m) | 0o400

    def __init__(self, fenster):
        super().__init__()
        self.f = fenster
        self.offen, self.halter, self.staende, self.lauf = None, None, [], 0
        self.holt = False
        v = QVBoxLayout(self)
        z = QHBoxLayout()
        self.ziel = QComboBox()
        self.oeffnen = QPushButton(txt("Öffnen"))
        self.oeffnen.clicked.connect(self.umschalten)
        self.quelle, self.stand = QComboBox(), QComboBox()
        self.stand.setMinimumWidth(230)
        self.quelle.currentIndexChanged.connect(self.staende_zeigen)
        self.stand.currentIndexChanged.connect(self.baum_zeigen)
        for w in (QLabel(txt("Aus:")), self.ziel, self.oeffnen):
            z.addWidget(w)
        z.addSpacing(16)
        for w in (QLabel(txt("Was:")), self.quelle, QLabel(txt("Stand vom:")), self.stand):
            z.addWidget(w)
        z.addStretch()
        v.addLayout(z)
        self.hinweis = QLabel(txt("Wähle, aus welcher Sicherung du etwas zurückholen möchtest, und klicke auf Öffnen."))
        self.hinweis.setWordWrap(True)
        v.addWidget(self.hinweis)
        self.baum = QTreeWidget()
        self.baum.setHeaderLabels([txt("Name"), txt("Größe"), txt("Geändert")])
        self.baum.setSelectionMode(QTreeWidget.SelectionMode.ExtendedSelection)
        self.baum.setUniformRowHeights(True)
        self.baum.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.baum.header().setStretchLastSection(False)
        self.baum.setColumnWidth(1, 110)
        self.baum.setColumnWidth(2, 150)
        self.baum.itemExpanded.connect(self.aufklappen)
        self.baum.itemSelectionChanged.connect(self.knoepfe)
        v.addWidget(self.baum, 1)
        self.balken = QProgressBar()
        self.balken.hide()
        v.addWidget(self.balken)
        self.verlauf = QLabel()
        self.verlauf.hide()
        v.addWidget(self.verlauf)
        u = QHBoxLayout()
        u.addWidget(QLabel(txt("Deine jetzigen Dateien werden nie überschrieben, alles landet in einem neuen Ordner.")))
        u.addStretch()
        self.holen = QPushButton(txt("Ausgewähltes zurückholen ..."))
        self.holen.clicked.connect(self.zurueckholen)
        u.addWidget(self.holen)
        v.addLayout(u)
        u = QHBoxLayout()
        self.lage = QLabel()
        self.lage.setWordWrap(True)
        u.addWidget(self.lage, 1)
        self.zurueck_weg = QPushButton()
        self.zurueck_weg.clicked.connect(self.zurueck_aendern)
        self.nochmal = QPushButton()
        self.nochmal.clicked.connect(self.nochmal_versuchen)
        u.addWidget(self.nochmal)
        u.addWidget(self.zurueck_weg)
        self.ganz = QPushButton(txt("Ganzen Rechner zurückholen ..."))
        self.ganz.setToolTip(txt("Zeigt alles, was eine Sicherung enthält, auch von anderen Laufwerken, und holt es in einen neuen Ordner."))
        self.ganz.clicked.connect(lambda: GanzerRechner(self, self.ziel.currentData()).exec())
        u.addWidget(self.ganz)
        self.ablage = QPushButton(txt("Ablage ..."))
        self.ablage.clicked.connect(lambda: (Ablage(self).exec(), self.lage_zeigen()))
        u.addWidget(self.ablage)
        self.drehen = QPushButton(txt("Einstellungen zurückdrehen ..."))
        self.drehen.clicked.connect(self.zurueckdrehen)
        u.addWidget(self.drehen)
        v.addLayout(u)
        self.lage_zeigen()
        self.ziele(None, [])
        self.knoepfe()

    def ziele(self, intern, externe):
        jetzt = self.ziel.currentData()
        neu = ([(txt("Interne Platte"), intern["name"])] if intern else []) + [(txt("Externe Platte „{0}“").format(n), n) for n in externe] + [(txt("Cloud"), "cloud")]
        if [self.ziel.itemData(i) for i in range(self.ziel.count())] == [d for _, d in neu]:
            return
        self.ziel.clear()
        for t, d in neu:
            self.ziel.addItem(t, d)
        if jetzt:
            self.ziel.setCurrentIndex(max(0, self.ziel.findData(jetzt)))
        self.knoepfe()

    def knoepfe(self):
        for w in (self.quelle, self.stand):
            w.setEnabled(bool(self.offen) and not self.holt)
        self.baum.setEnabled(not self.holt)
        self.oeffnen.setEnabled(not self.holt)
        self.ziel.setEnabled(not self.halter)
        self.ganz.setEnabled(not self.halter and self.ziel.count() > 0)      # Es läuft immer nur eine Abfrage
        self.oeffnen.setText(txt("Schließen") if self.halter else txt("Öffnen"))
        self.holen.setEnabled(bool(self.offen and self.baum.selectedItems()) and not self.holt)
        self.drehen.setEnabled(bool(self.offen and self.stand.currentData()) and self.quelle.currentData() in ("home", "cloud") and not self.holt)
        self.drehen.setToolTip("" if self.drehen.isEnabled() else txt("Zuerst eine Sicherung öffnen und bei „Was“ das Home wählen."))

    def lage_zeigen(self):
        self.gelesen = zurueckdrehen.unklar_summe() if zurueckdrehen.unklar() else ""      # vor dem Text: Ändert sich dazwischen etwas, wird die Bestätigung abgelehnt
        w = zurueckdrehen.lage()
        self.lage.setText(zurueckdrehen.lage_text(w) or txt("Programme oder den Desktop auf die Einstellungen eines früheren Tages bringen:"))
        alle = zurueckdrehen.register()
        self.ablage.setVisible(bool(alle))
        geht = [e for e in alle if e["lage"] == schritte.AN and not zurueckdrehen.sperrgrund(e)]
        self.letztes = max(geht, key=lambda e: e["nr"]) if geht else None
        self.reparatur = bool(w and w["lage"] == "reparatur")
        self.wartet = bool(w and (w["lage"] == "wartet" and w["richtung"] != "reparatur" or w.get("nochmal")))      # noch zu verwerfen
        self.unklar = zurueckdrehen.unklar()
        self.nochmal.setText(txt("Reparieren ...") if self.reparatur else txt("Einstellungen sind in Ordnung ...") if self.unklar else txt("Noch einmal versuchen"))
        self.nochmal.setVisible(self.reparatur or self.unklar or bool(w and w.get("nochmal")))
        self.zurueck_weg.setText(txt("Verwerfen") if self.wartet else txt("Rückgängig ..."))
        self.zurueck_weg.setVisible(self.wartet or bool(self.letztes) and not (w and w["lage"] == "wartet") and not self.reparatur and not self.unklar)

    def nochmal_versuchen(self):
        def fertig(rc, _, fehler):
            if rc:
                QMessageBox.warning(self, txt("Nicht möglich"), fehler.strip()[-1000:])
            self.lage_zeigen()
        if self.unklar and not self.reparatur:
            k = Liste(self, txt("Einstellungen sind in Ordnung"))
            k.absatz(zurueckdrehen.bestaetigen_frage())
            k.knopf(txt("Abbrechen"), "", vorgabe=True)
            k.knopf(txt("Ja, alles in Ordnung"), "ja")
            k.exec()
            if k.wahl:
                skript(self, "zurueckdrehen-inordnung", self.gelesen).fertig.connect(fertig)
            return
        if not self.reparatur:
            skript(self, "zurueckdrehen-nochmal").fertig.connect(fertig)
            return
        k = Liste(self, txt("Reparieren"))
        k.absatz(txt("Beides geschieht beim nächsten Neustart, vor der Anmeldung. Gelöscht wird dabei nichts."))
        for t in zurueckdrehen.REPARATUR_WAHL:
            k.absatz("• " + t)
        k.knopf(txt("Abbrechen"), "", vorgabe=True)
        k.knopf(txt("Geschützte Kopie einsetzen"), "kopie")
        k.knopf(txt("Noch einmal versuchen"), "nochmal")
        k.exec()
        if k.wahl:
            skript(self, "zurueckdrehen-reparatur", "kopie" if k.wahl == "kopie" else "").fertig.connect(fertig)

    def zurueck_aendern(self):
        def fertig(rc, _, fehler):
            if rc:
                QMessageBox.warning(self, txt("Nicht möglich"), fehler.strip()[-1000:])
            self.lage_zeigen()
        if self.wartet:
            skript(self, "zurueckdrehen-verwerfen").fertig.connect(fertig)
        else:
            wechsel_fragen(self, self.letztes, self.lage_zeigen)

    def zurueckdrehen(self):
        """Alles, was der Stand an Einstellungen enthält, über die offene Sitzung lesen, dann auswählen lassen"""
        s, teile = self.stand.currentData(), []
        sysstand = zurueckdrehen.systemstand(self.staende, s["id"])
        orte = [("ls", "--json", s["id"], HEIM)]
        self.holt = True
        self.knoepfe()
        self.hinweis.setText(txt("Sehe nach, welche Einstellungen in diesem Stand sind ..."))

        def gelesen(rc, aus, fehler):
            teile.append(aus.decode("utf-8", "replace"))
            if rc:
                orte.clear()      # Mit einer lückenhaften Liste sähe alles Fehlende neu aus
                teile.clear()
            elif len(teile) == 1:
                orte.extend(("ls", "--json", "--recursive", s["id"], f"{HEIM}/{o}") for o in zurueckdrehen.rekursiv(teile[0], HEIM))
                orte.append(("listen", s.get("original") or s["id"], sysstand))
            if len(teile) < len(orte):
                self.halter.fragen(list(orte[len(teile)]), gelesen)
                return
            self.holt = False
            self.knoepfe()
            self.hinweis.setText(txt("Dateien oder Ordner markieren, mehrere mit gedrückter Strg-Taste."))
            text = "\n".join(teile)
            damals = zurueckdrehen.aus_ls(text, HEIM)
            gruppen = zurueckdrehen.gruppen(damals, zurueckdrehen.heute(HEIM))
            listen = zurueckdrehen.listen_aus(text)
            if not teile or not gruppen and not sysstand:
                QMessageBox.information(self, txt("Einstellungen zurückdrehen"), fehler.strip()[-500:] or txt("In diesem Stand sind keine Einstellungen enthalten."))
                return
            Zurueckdrehen(self, gruppen, s, sysstand, self.offen, zurueckdrehen.unvollstaendig(s, self.staende), [k for k, _ in damals], listen, zurueckdrehen.system_halb(self.staende, sysstand)).exec()
            self.lage_zeigen()
        self.halter.fragen(list(orte[0]), gelesen)

    def umschalten(self):
        if self.halter:
            self.schliessen()
            return
        ziel = self.ziel.currentData()
        self.hinweis.setText(txt("Einen Moment. Gleich wirst du nach deinem Linux-Passwort gefragt."))
        self.halter = Sitzung(self, ziel)
        self.halter.wartet.connect(lambda: self.hinweis.setText(
            txt("Bitte die Platte jetzt einstecken. Falls sie verschlüsselt ist, erscheint gleich die Passwortabfrage.")))
        self.halter.bereit.connect(lambda: self._bereit(ziel))
        self.halter.beendet.connect(self._zu)
        self.knoepfe()

    def _bereit(self, ziel):
        self.offen = ziel
        self.hinweis.setText(txt("Lade die Liste der Stände ..."))
        self.halter.fragen(["snapshots", "--json"], self._staende)
        self.knoepfe()

    def _staende(self, rc, aus, fehler):
        if not self.offen:
            return
        try:
            self.staende = sorted(json.loads(aus) or [], key=lambda s: s["time"], reverse=True)
        except ValueError:
            self.hinweis.setText(txt("Die Stände ließen sich nicht lesen: ") + fehler.strip()[-300:])
            return
        tags = {t for s in self.staende for t in s.get("tags") or []}
        self.gut = {t[13:] for t in tags if t.startswith("vollstaendig-")}         # Vermerke in der Cloud
        tags = {t for t in tags if t not in ("unvollstaendig", "unbestaetigt", "zurueckdrehen-unfertig", "vor-zurueckdrehen") and not t.startswith("vollstaendig-")}     # Kennzeichen, keine Quelle
        tags = {t.removesuffix("-teil") for t in tags}      # Zwischenstände erscheinen bei ihrer Quelle
        self.quelle.blockSignals(True)
        self.quelle.clear()
        for t in [q for q in QUELLEN if q in tags] + sorted(tags - set(QUELLEN)):
            self.quelle.addItem(QUELLEN.get(t, t), t)
        self.quelle.blockSignals(False)
        if not self.quelle.count():
            self.hinweis.setText(txt("In dieser Sicherung gibt es noch keinen fertigen Stand."))
        self.staende_zeigen()

    def staende_zeigen(self):
        self.stand.blockSignals(True)
        self.stand.clear()
        ganz = -1      # der neueste vollständige
        for s in self.staende:
            tags, q = s.get("tags") or [], self.quelle.currentData()
            if q in tags or f"{q}-teil" in tags:
                halb = "unvollstaendig" in tags or "unbestaetigt" in tags and s["id"] not in self.gut
                teil = txt(" (unvollständig)") if halb else "" if q in tags else txt(" (abgebrochen, unvollständig)")
                self.stand.addItem(zeit(s["time"]).strftime(txt("%d.%m.%Y, %H:%M Uhr")) + teil, s)
                if not teil and ganz < 0:
                    ganz = self.stand.count() - 1
        self.stand.setPlaceholderText(txt("Bitte wählen"))
        self.stand.setCurrentIndex(ganz)      # Einen unvollständigen wählt nur der Benutzer selbst
        self.stand.blockSignals(False)
        self.baum_zeigen()
        if self.stand.count() and ganz:
            self.hinweis.setText(txt("⚠️ Hier gibt es nur unvollständige Sicherungen, darin können Dateien fehlen. Wähle oben selbst eine aus.") if ganz < 0 else
                                 txt("Gewählt ist die neueste vollständige Sicherung. Es gibt neuere, aber darin können Dateien fehlen. Du findest sie oben in der Liste."))
        self.knoepfe()

    def baum_zeigen(self):
        self.lauf += 1
        self.baum.clear()
        s = self.stand.currentData()
        if not s:
            return
        self.hinweis.setText(txt("Dateien oder Ordner markieren, mehrere mit gedrückter Strg-Taste."))
        for p in s["paths"]:
            k = self.eintrag(p, p, True)
            self.baum.addTopLevelItem(k)
        if self.baum.topLevelItemCount() == 1:
            self.baum.topLevelItem(0).setExpanded(True)

    def eintrag(self, name, pfad, ordner, n=None, geaendert="", rechte=None):
        t = zeit(geaendert)
        k = QTreeWidgetItem([name, "" if ordner else groesse(n), t.strftime(txt("%d.%m.%Y %H:%M")) if t else ""])
        k.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        k.setIcon(0, self.style().standardIcon(self.style().StandardPixmap.SP_DirIcon if ordner
                                               else self.style().StandardPixmap.SP_FileIcon))
        k.setData(0, self.PFAD, pfad)
        k.setData(0, self.ORDNER, ordner)
        k.setData(0, self.META, (self.modus(rechte), t.timestamp() if t else None))
        k.setData(0, self.GROESSE, n)
        if ordner:
            k.addChild(QTreeWidgetItem([txt("Wird geladen ...")]))
        return k

    def aufklappen(self, k):
        if k.childCount() != 1 or k.child(0).data(0, self.PFAD):
            return
        lauf, pfad, stand = self.lauf, k.data(0, self.PFAD), self.stand.currentData()["id"]

        def fertig(rc, aus, fehler):
            if lauf != self.lauf:   # inzwischen wurde ein anderer Stand gewählt
                return
            eintraege, selbst = [], None
            for z in aus.decode("utf-8", "replace").splitlines():
                try:
                    d = json.loads(z)
                except ValueError:
                    continue
                if d.get("path") == pfad:
                    selbst = d
                elif d.get("path") and os.path.dirname(d["path"]) == pfad:
                    eintraege.append(d)
            k.takeChildren()
            if rc:
                k.addChild(QTreeWidgetItem([txt("Nicht lesbar: ") + fehler.strip()[-150:]]))
            elif selbst and selbst.get("type") != "dir":   # einzelne Datei als Quelle
                k.setData(0, self.ORDNER, False)
                k.setText(1, groesse(selbst.get("size")))
                k.setData(0, self.GROESSE, selbst.get("size"))
                t = zeit(selbst.get("mtime", ""))
                k.setData(0, self.META, (self.modus(selbst.get("permissions")), t.timestamp() if t else None))
            else:
                eintraege.sort(key=lambda d: (d["type"] != "dir", d["name"].casefold()))
                k.addChildren([self.eintrag(d["name"], d["path"], d["type"] == "dir", d.get("size"), d.get("mtime", ""), d.get("permissions"))
                               for d in eintraege])
        self.halter.fragen(["ls", "--json", stand, pfad], fertig)

    def zurueckholen(self):
        gewaehlt = {k.data(0, self.PFAD): (k.data(0, self.ORDNER), *k.data(0, self.META), k.data(0, self.GROESSE))
                    for k in self.baum.selectedItems() if k.data(0, self.PFAD)}
        pfade = list(gewaehlt)
        # Liegt ein Ordner darüber schon in der Auswahl, ist der Eintrag doppelt
        pfade = [p for p in pfade if not any(p != q and p.startswith(q.rstrip("/") + "/") for q in pfade)]
        if not pfade:
            return
        s = self.stand.currentData()
        # Alles aus dem Home eines anderen Benutzers? Dann kann es gleich wieder ihm gehören
        for b in weitere_benutzer.liste():
            if all((p + "/").startswith(b["heim"] + "/") for p in pfade):
                k = QMessageBox(QMessageBox.Icon.Question, txt("Wem sollen die Dateien gehören?"),
                                txt("Das sind Dateien von {0}. Sie können in einen neuen Ordner in seinem oder ihrem Home zurück und gehören dann wieder {0}. "
                                    "Vorhandenes wird nicht überschrieben.").format(b["name"]), parent=self)
                an = k.addButton(txt("An {0} zurückgeben").format(b["name"]), QMessageBox.ButtonRole.AcceptRole)
                k.addButton(txt("In meinen Ordner"), QMessageBox.ButtonRole.ActionRole)
                ab = k.addButton(txt("Abbrechen"), QMessageBox.ButtonRole.RejectRole)
                k.setEscapeButton(ab)
                k.exec()
                if k.clickedButton() is ab:
                    return
                if k.clickedButton() is an:
                    self.zurueckgeben(s["id"], pfade, b["name"])
                    return
                break
        basis = os.path.join(HEIM, txt("Wiederhergestellt"))
        os.makedirs(basis, exist_ok=True)
        wohin = QFileDialog.getExistingDirectory(self, txt("Wohin soll es zurückgeholt werden?"), basis)
        if not wohin:
            return
        name = txt("Stand {0:%Y-%m-%d %H.%M}").format(zeit(s['time']))
        ziel, i = os.path.join(wohin, name), 2
        while os.path.exists(ziel):
            ziel, i = os.path.join(wohin, f"{name} ({i})"), i + 1
        self.holen_starten(s["id"], [(p, *gewaehlt[p]) for p in pfade], ziel)

    def zurueckgeben(self, stand, pfade, name):
        self.holt = True
        self.knoepfe()
        self.balken.setRange(0, 0)
        self.balken.show()
        self.verlauf.setText(txt("Einen Moment. Gleich wirst du noch einmal nach deinem Linux-Passwort gefragt."))
        self.verlauf.show()

        def geholt(n):
            self.verlauf.setText(txt("{0} übertragen").format(groesse(n)))

        def fertig(rc, _, fehler):
            self.halter.geholt.disconnect(geholt)
            self.holt = False
            self.balken.hide()
            self.verlauf.hide()
            self.knoepfe()
            if rc:
                self.hinweis.setText(txt("Nicht alles hat geklappt."))
                QMessageBox.warning(self, txt("Nicht alles hat geklappt"), fehler.strip()[-2000:])
            else:
                self.hinweis.setText(txt("Fertig: Die Dateien liegen im Home von {0} im Ordner „{1}“.").format(name, txt("Wiederhergestellt")))
        self.halter.geholt.connect(geholt)
        self.halter.fragen(["tar", stand, *pfade], fertig, ([SKRIPT, "benutzer-geben", name], None, None))

    def holen_starten(self, stand, pfade, ziel):
        """pfade: (Pfad, Ordner?, Rechte, Zeit, Größe). Zuerst werden die Größen der Ordner ermittelt."""
        self.holt = True
        self.knoepfe()
        self.balken.setRange(0, 0)
        self.verlauf.setText(txt("Ermittle, wie viel es ist ..."))
        self.balken.show()
        self.verlauf.show()
        messen, summe = [p for p in pfade if p[1]], [sum(p[4] or 0 for p in pfade if not p[1]), 0]

        def gemessen(rc, aus, _f):
            if not rc:
                d = json.loads(aus)
                summe[0] += d["bytes"]
                summe[1] += d["eintraege"]
            naechster()

        def naechster():
            if messen:
                self.halter.fragen(["summe", stand, messen.pop(0)[0]], gemessen)
            else:
                # tar braucht je Eintrag einen Kopf und füllt auf ganze Blöcke auf, im Mittel rund 800 Bytes
                self._holen(stand, list(pfade), ziel, summe[0], summe[0] + 800 * summe[1])
        naechster()

    def _holen(self, stand, pfade, ziel, menge, gesamt):
        anzahl, fehler, vorher, jetzt, beginn = len(pfade), [], 0, 0, time.monotonic()
        halter = self.halter
        self.balken.setRange(0, 1000)
        self.balken.setValue(0)
        self.verlauf.setText(txt("0 von {0}").format(groesse(menge)))

        def geholt(n):
            nonlocal jetzt
            jetzt = n
            teil = min(1.0, (vorher + n) / gesamt) if gesamt else 0
            self.balken.setValue(int(teil * 1000))
            sek, text = time.monotonic() - beginn, txt("{0} von {1}").format(groesse(teil * menge), groesse(menge))
            if sek > 5 and teil > 0:
                text += f", {groesse(teil * menge / sek)}/s"
                rest = sek * (1 - teil) / teil
                text += txt(", noch etwa {0}").format(dauer(rest)) if rest >= 60 else txt(", gleich fertig")
            self.verlauf.setText(text)
        halter.geholt.connect(geholt)

        def naechster():
            nonlocal vorher, jetzt
            vorher, jetzt = vorher + jetzt, 0
            if pfade:
                p, ordner, modus, geaendert, n = pfade.pop(0)
                self.hinweis.setText(txt("Hole zurück ({0} von {1}): {2}").format(anzahl - len(pfade), anzahl, p))
                # gleichnamige Dateien aus verschiedenen Ordnern dürfen sich nicht in die Quere kommen
                wohin, i = os.path.join(ziel, os.path.basename(p.rstrip("/"))), 2
                while os.path.lexists(wohin):
                    wohin, i = os.path.join(ziel, f"{os.path.basename(p.rstrip('/'))} ({i})"), i + 1

                def eins(rc, _, f, p=p):
                    nonlocal jetzt
                    if rc:
                        fehler.append(f"{p}: {f.strip()[-200:]}")
                    elif not ordner:
                        jetzt = n or 0
                    naechster()
                halter.fragen(["dump", "--archive=tar", f"{stand}:{p}", "/"] if ordner else ["dump", stand, p], eins,
                              (wohin, None if ordner else modus, geaendert))
                return
            halter.geholt.disconnect(geholt)
            self.holt = False
            self.balken.hide()
            self.verlauf.hide()
            self.knoepfe()
            if fehler:
                self.hinweis.setText(txt("Nicht alles hat geklappt."))
                QMessageBox.warning(self, txt("Nicht alles hat geklappt"), "\n\n".join(fehler)[:2000])
            else:
                self.hinweis.setText(txt("Fertig: {0} in {1}").format(groesse(menge), ziel))
                QDesktopServices.openUrl(QUrl.fromLocalFile(ziel))
        naechster()

    def schliessen(self):
        if self.halter:
            self.hinweis.setText(txt("Wird geschlossen. Eine externe Platte bitte erst herausnehmen, "
                                 "wenn die Meldung „kann heraus“ kommt."))
            self.halter.schliessen()

    def _zu(self, rc, fehler):
        war_offen, self.halter, self.offen, self.staende = self.offen, None, None, []
        self.lauf += 1
        for w in (self.quelle, self.stand):
            w.blockSignals(True)
            w.clear()
            w.blockSignals(False)
        self.baum.clear()
        if war_offen:
            self.hinweis.setText(txt("Geschlossen."))
        else:
            letzte = re.sub(r"^\S+ \S+  ", "", (fehler.splitlines() or [""])[-1])
            self.hinweis.setText(txt("Nicht geöffnet. ") + letzte)
        self.knoepfe()


class Protokoll(QWidget):
    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        z = QHBoxLayout()
        self.wahl = QComboBox()
        for t, d in ((txt("Alle"), "alle"), (txt("Tägliche Sicherung"), "taeglich"), (txt("Externe Platten"), "extern"),
                     (txt("Cloud"), "cloud"), (txt("Bericht"), "bericht")):
            self.wahl.addItem(t, d)
        self.wahl.currentIndexChanged.connect(self.laden)
        k = QPushButton(txt("Aktualisieren"))
        k.clicked.connect(self.laden)
        self.genau = QCheckBox(txt("Ausführlich"))
        self.genau.setToolTip(txt("Zeigt auch jeden einzelnen Schritt, zum Beispiel beim Vorbereiten"))
        self.genau.toggled.connect(self.laden)
        z.addWidget(self.wahl)
        z.addWidget(self.genau)
        z.addWidget(k)
        z.addStretch()
        v.addLayout(z)
        self.feld = QPlainTextEdit(readOnly=True)
        self.feld.setFont(QFont("monospace"))
        self.feld.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        v.addWidget(self.feld)

    def laden(self):
        skript(self, "protokoll", self.wahl.currentData(), *(["ausfuehrlich"] if self.genau.isChecked() else [])).fertig.connect(self._fertig)

    def _fertig(self, rc, aus, fehler):
        self.feld.setPlainText(aus or fehler or txt("Noch keine Einträge."))
        b = self.feld.verticalScrollBar()
        b.setValue(b.maximum())


class ArchivPasswoerter(Dialog):
    """Zeigt die Passwörter eines Archivs, legt neue an, erkennt und entfernt sie.
    Eine Sitzung mit einmal Linux-Passwort; danach wird die Platte wieder abgeschaltet."""
    BREITE = 680

    def __init__(self, eltern, titel, ziel):
        super().__init__(eltern)
        self.ziel, self.offen = ziel, False
        self.setWindowTitle(txt("Passwörter: {0}").format(titel))
        v = QVBoxLayout(self)
        t = QLabel(txt("Jedes dieser Passwörter öffnet das ganze Archiv. Die Passwörter selbst kann niemand anzeigen, "
                   "nur ihre Bezeichnung."))
        t.setWordWrap(True)
        v.addWidget(t)
        self.liste = QTreeWidget()
        self.liste.setHeaderLabels([txt("Bezeichnung"), txt("Angelegt"), txt("Kennung"), ""])
        self.liste.setRootIsDecorated(False)
        self.liste.setMinimumHeight(150)
        self.liste.itemSelectionChanged.connect(self.knoepfe)
        v.addWidget(self.liste)
        z = QHBoxLayout()
        self.neu_k, self.erkennen_k, self.weg_k = (
            QPushButton(txt("Hinzufügen ...")), QPushButton(txt("Welches ist es? ...")), QPushButton(txt("Entfernen ...")))
        self.erkennen_k.setToolTip(txt("Passwort eintippen und sehen, zu welchem Eintrag es gehört"))
        for k, was in ((self.neu_k, self.neu), (self.erkennen_k, self.erkennen), (self.weg_k, self.weg)):
            k.clicked.connect(was)
            k.setAutoDefault(False)
            z.addWidget(k)
        z.addStretch()
        zu = QPushButton(txt("Schließen"))
        zu.clicked.connect(self.close)
        z.addWidget(zu)
        v.addLayout(z)
        self.meldung = QLabel(txt("Gleich wirst du nach deinem Linux-Passwort gefragt ..."))
        self.meldung.setWordWrap(True)
        v.addWidget(self.meldung)
        # gehört dem Hauptfenster, damit das Aushängen auch nach dem Schließen noch zu Ende läuft
        self.s = Sitzung(eltern, ziel, "schluessel")
        self.s.wartet.connect(self._wartet)
        self.s.bereit.connect(self._bereit)
        self.s.beendet.connect(self._beendet)
        self.finished.connect(lambda *_: self.s.schliessen())
        self.knoepfe()

    def _wartet(self):
        self.meldung.setText(txt("Die Platte wird eingeschaltet. Steckt sie nicht, bitte jetzt einstecken. "
                             "Es wird dabei nichts gesichert."))

    def _bereit(self):
        self.offen = True
        self.laden("")

    def _beendet(self, rc, fehler):
        self.offen = False
        self.knoepfe()
        self.meldung.setText(txt("Geschlossen. ") + (fehler.splitlines() or [""])[-1])

    def fragen(self, auftrag, danach):
        self.offen = False
        self.knoepfe()
        self.meldung.setText(txt("Einen Moment ..."))

        def fertig(rc, aus, fehler):
            self.offen = True
            self.knoepfe()
            danach(rc, aus.decode("utf-8", "replace"), fehler)
        self.s.fragen(auftrag, fertig)

    def laden(self, meldung):
        def fertig(rc, aus, fehler):
            self.liste.clear()
            if rc:
                self.meldung.setText(fehler.strip()[-300:])
                return
            for k in sorted(json.loads(aus), key=lambda k: k["created"]):
                e = QTreeWidgetItem(self.liste, [k["userName"], k["created"][:16], k["id"][:8],
                                                 txt("benutzt der Dienst") if k["current"] else ""])
                e.setData(0, Qt.ItemDataRole.UserRole, (k["id"], k["current"]))
            for i in range(4):
                self.liste.resizeColumnToContents(i)
            self.meldung.setText(meldung)
            self.knoepfe()
        self.fragen({"was": "liste"}, fertig)

    def knoepfe(self):
        w = self.liste.selectedItems()
        self.neu_k.setEnabled(self.offen)
        self.erkennen_k.setEnabled(self.offen)
        # mit dem Passwort des Dienstes wird gesichert, das muss bleiben
        self.weg_k.setEnabled(self.offen and bool(w) and not w[0].data(0, Qt.ItemDataRole.UserRole)[1])

    def neu(self):
        d = NeuesPasswort(self, self.ziel == "cloud", [self.liste.topLevelItem(i).text(0) for i in range(self.liste.topLevelItemCount())])
        if not d.exec():
            return

        def fertig(rc, aus, fehler):
            if rc:
                self.meldung.setText(self.klartext(fehler))
            else:
                self.laden(txt("Hinzugefügt. Es gilt ab sofort zusätzlich."))
        self.fragen({"was": "neu", "passwort": d.a.text(), "name": d.name.text().strip()}, fertig)

    def erkennen(self):
        pw, ok = QInputDialog.getText(self, txt("Welches ist es?"), txt("Passwort:"), QLineEdit.EchoMode.Password)
        if not ok or not pw:
            return

        def fertig(rc, aus, fehler):
            if rc:
                self.meldung.setText(txt("Dieses Passwort gehört nicht zum Archiv.") if rc == 12 or "wrong password" in fehler
                                     else self.klartext(fehler))
                return
            kennung = next(k["id"] for k in json.loads(aus) if k["current"])
            for i in range(self.liste.topLevelItemCount()):
                e = self.liste.topLevelItem(i)
                if e.data(0, Qt.ItemDataRole.UserRole)[0] == kennung:
                    self.liste.setCurrentItem(e)
                    self.meldung.setText(txt("Es ist „{0}“ vom {1}, oben markiert.").format(e.text(0), e.text(1)))
        self.fragen({"was": "erkennen", "passwort": pw}, fertig)

    def weg(self):
        e = self.liste.selectedItems()[0]
        letztes = self.liste.topLevelItemCount() == 2
        text = txt("„{0}“ vom {1} entfernen? Dieses Passwort öffnet das Archiv dann nicht mehr.").format(e.text(0), e.text(1))
        if letztes:
            text += (txt("\n\nDanach bleibt nur noch das Passwort des Dienstes. Hast du es außerhalb dieses Rechners "
                     "aufbewahrt? Ohne ein gültiges Passwort ist das Archiv verloren."))
        if QMessageBox.warning(self, txt("Passwort entfernen?"), text,
                               QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                               QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return

        def fertig(rc, aus, fehler):
            if rc:
                self.meldung.setText(self.klartext(fehler))
            else:
                self.laden(txt("Entfernt."))
        self.fragen({"was": "weg", "id": e.data(0, Qt.ItemDataRole.UserRole)[0]}, fertig)

    @staticmethod
    def klartext(fehler):
        if "already locked" in fehler or "unable to create lock" in fehler:
            return txt("Das Archiv wird gerade benutzt, wahrscheinlich läuft eine Sicherung. Bitte danach noch einmal versuchen.")
        return txt("Hat nicht geklappt: ") + fehler.strip()[-300:]


class NeuesPasswort(Dialog):
    def __init__(self, eltern, cloud, vergeben):
        super().__init__(eltern)
        self.vergeben = vergeben
        self.setWindowTitle(txt("Passwort hinzufügen"))
        v = QVBoxLayout(self)
        t = QLabel(txt("Es öffnet das Archiv zusätzlich, die anderen bleiben gültig. Gespeichert wird es nirgends.")
                   + (txt("\n\nDas Cloud-Archiv liegt bei einem fremden Anbieter. Nimm hier kein Passwort, mit dem du "
                      "auch deine Festplatten verschlüsselst.") if cloud else ""))
        t.setWordWrap(True)
        v.addWidget(t)
        f = QFormLayout()
        v.addLayout(f)
        self.name, self.a, self.b = QLineEdit(), QLineEdit(), QLineEdit()
        self.name.setPlaceholderText(txt("nur zum Wiedererkennen, für jeden mit Zugang lesbar"))
        self.name.textChanged.connect(self.pruefen)
        f.addRow(txt("Bezeichnung:"), self.name)
        for w, n in ((self.a, txt("Neues Passwort:")), (self.b, txt("Wiederholen:"))):
            w.setEchoMode(QLineEdit.EchoMode.Password)
            w.textChanged.connect(self.pruefen)
            f.addRow(n, w)
        self.meldung = QLabel()
        self.meldung.setWordWrap(True)
        v.addWidget(self.meldung)
        k = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.ok = k.button(QDialogButtonBox.StandardButton.Ok)
        self.ok.setText(txt("Hinzufügen"))
        k.button(QDialogButtonBox.StandardButton.Cancel).setText(txt("Abbrechen"))
        k.accepted.connect(self.accept)
        k.rejected.connect(self.reject)
        v.addWidget(k)
        self.pruefen()

    def pruefen(self):
        n, a, b = self.name.text().strip(), self.a.text(), self.b.text()
        fehlt = (txt("Bitte eine Bezeichnung aus Buchstaben und Ziffern eingeben.") if not re.fullmatch(r"\w[\w .-]{0,39}", n)
                 else txt("Diese Bezeichnung gibt es schon.") if n in self.vergeben
                 else txt("Mindestens 12 Zeichen.") if len(a) < 12 else txt("Die beiden Eingaben sind verschieden.") if a != b else "")
        self.meldung.setText(fehlt)
        self.ok.setEnabled(not fehlt)


class Telegram(Dialog):
    """Bot verbinden: Token prüfen, auf eine Nachricht warten, Absender bestätigen lassen."""

    def __init__(self, eltern):
        super().__init__(eltern)
        self.setWindowTitle(txt("Telegram einrichten"))
        v = QVBoxLayout(self)
        t = QLabel(txt("1. In Telegram den Bot <b>@BotFather</b> öffnen (mit blauem Haken) und <b>/newbot</b> schicken. "
                   "Er fragt nach einem Namen und antwortet mit einem Schlüssel, dem Token.<br>"
                   "2. Den Token hier einfügen und auf „Verbinden“ klicken.<br>"
                   "3. Deinen neuen Bot in Telegram öffnen und ihm „Hallo“ schicken."))
        t.setWordWrap(True)
        v.addWidget(t)
        self.token = QLineEdit()
        self.token.setEchoMode(QLineEdit.EchoMode.Password)
        self.token.setPlaceholderText(txt("Token"))
        v.addWidget(self.token)
        self.meldung = QLabel()
        self.meldung.setWordWrap(True)
        v.addWidget(self.meldung)
        self.k = QPushButton(txt("Verbinden"))
        self.k.clicked.connect(self.los)
        v.addWidget(self.k, alignment=Qt.AlignmentFlag.AlignRight)

    def fehlschlag(self, text):
        self.k.setEnabled(True)
        self.meldung.setText(text.strip()[-400:] or txt("Hat nicht geklappt."))

    def los(self):
        token = self.token.text().strip()
        self.k.setEnabled(False)
        self.meldung.setText(txt("Jetzt dem Bot in Telegram „Hallo“ schicken. Ich warte bis zu drei Minuten ..."))

        def gefunden(rc, aus, fehler):
            if rc or not aus.strip():
                self.fehlschlag(fehler)
                return
            chat, _, wer = aus.strip().partition(" ")
            if QMessageBox.question(self, txt("Bist du das?"), txt("Nachricht von „{0}“ erhalten. Bist du das?").format(wer.strip())) \
                    != QMessageBox.StandardButton.Yes:
                self.fehlschlag(txt("Nicht eingerichtet."))
                return

            def gespeichert(rc, _, fehler):
                if rc:
                    self.fehlschlag(fehler)
                else:
                    QMessageBox.information(self, txt("Fertig"), txt("Die Testnachricht müsste angekommen sein."))
                    self.accept()
            skript(self, "telegram-speichern", eingabe=f"{token}\n{chat}\n").fertig.connect(gespeichert)
        skript(self, "telegram-suchen", eingabe=token + "\n").fertig.connect(gefunden)


class Pfadliste(QWidget):
    """Liste aus einer Textdatei: ein Pfad pro Zeile, Haken weg = mit # ausgeschaltet. Kommentare bleiben."""
    geaendert = pyqtSignal()

    def __init__(self, dateien=True):
        super().__init__()
        self.zeilen = []
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        self.liste = QListWidget()
        self.liste.itemChanged.connect(lambda *_: self.geaendert.emit())
        v.addWidget(self.liste)
        z = QHBoxLayout()
        knoepfe = [(txt("Ordner hinzufügen ..."), self.ordner)]
        if dateien:
            knoepfe.append((txt("Datei hinzufügen ..."), self.datei))
        for t, was in [*knoepfe, (txt("Entfernen"), self.weg)]:
            k = QPushButton(t)
            k.clicked.connect(was)
            z.addWidget(k)
        z.addStretch()
        v.addLayout(z)

    def setze(self, text):
        self.zeilen = text.rstrip("\n").split("\n")
        self.liste.blockSignals(True)
        self.liste.clear()
        for i, z in enumerate(self.zeilen):
            m = re.fullmatch(r"(#?)\s*(/.*)", z)
            if m:
                self._eintrag(m[2], not m[1], i)
        self.liste.blockSignals(False)

    def _eintrag(self, pfad, an, nr):
        e = QListWidgetItem(pfad)
        e.setFlags(e.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        e.setCheckState(Qt.CheckState.Checked if an else Qt.CheckState.Unchecked)
        e.setData(Qt.ItemDataRole.UserRole, nr)
        self.liste.addItem(e)

    def dazu(self, pfad):
        if not pfad or "\n" in pfad:
            return
        treffer = [self.liste.item(i) for i in range(self.liste.count()) if self.liste.item(i).text() == pfad]
        if treffer:
            treffer[0].setCheckState(Qt.CheckState.Checked)
        else:
            self._eintrag(pfad, True, -1)
        self.geaendert.emit()

    def ordner(self):
        self.dazu(QFileDialog.getExistingDirectory(self, txt("Ordner auswählen"), HEIM))

    def datei(self):
        self.dazu(QFileDialog.getOpenFileName(self, txt("Datei auswählen"), HEIM)[0])

    def weg(self):
        if self.liste.currentRow() >= 0:
            self.liste.takeItem(self.liste.currentRow())
            self.geaendert.emit()

    def text(self):
        alt = {}
        dazu = []
        for i in range(self.liste.count()):
            e = self.liste.item(i)
            z = ("" if e.checkState() == Qt.CheckState.Checked else "#") + e.text()
            nr = e.data(Qt.ItemDataRole.UserRole)
            if nr < 0:
                dazu.append(z)
            else:
                alt[nr] = z
        # Kommentare behalten, entfernte Pfade weglassen
        aus = [alt.get(i, z) for i, z in enumerate(self.zeilen) if i in alt or not re.fullmatch(r"#?\s*/.*", z)]
        return "\n".join(aus + dazu).strip("\n") + "\n"


class Entfernen(Dialog):
    """Restwell deinstallieren. Archive bleiben immer, Einstellungen und Passwort auf Wunsch auch."""

    def __init__(self, eltern, fenster):
        super().__init__(eltern)
        self.f = fenster
        self.laeuft = False
        self.setWindowTitle(txt("Restwell entfernen"))
        self.setMinimumWidth(520)
        v = QVBoxLayout(self)
        self.text = QLabel(txt("Entfernt werden Programme, Dienste, Zeitplan und diese Oberfläche. Alle Archive bleiben liegen, auf Platten "
                               "und in der Cloud. Es wird aber nichts mehr gesichert."))
        self.hinweise = QLabel()
        self.behalten = QRadioButton(txt("Einstellungen und Passwort behalten.\nNach einer neuen Installation geht es damit weiter."))
        self.behalten.setChecked(True)
        self.alles = QRadioButton(txt("Auch Einstellungen und Passwort löschen"))
        self.warnung = QLabel(txt("Ohne das restic-Passwort lassen sich deine Archive nie wieder öffnen. Gib es zur Sicherheit ein, "
                                  "am besten von deinem Notfallblatt."))
        self.passwort = QLineEdit()
        self.passwort.setEchoMode(QLineEdit.EchoMode.Password)
        self.passwort.setPlaceholderText(txt("restic-Passwort"))
        self.meldung = QLabel()
        for w in (self.text, self.hinweise, self.behalten, self.alles, self.warnung, self.passwort, self.meldung):
            if isinstance(w, QLabel):
                w.setWordWrap(True)
            v.addWidget(w)
        z = QHBoxLayout()
        z.addStretch()
        self.k = QPushButton(txt("Entfernen"))
        self.k.setAutoDefault(False)
        self.k.clicked.connect(self.los)
        self.zu = QPushButton(txt("Abbrechen"))
        self.zu.setDefault(True)
        self.zu.clicked.connect(self.reject)
        z.addWidget(self.k)
        z.addWidget(self.zu)
        v.addLayout(z)
        self.alles.toggled.connect(self.stand)
        self.passwort.textChanged.connect(self.stand)
        self.stand()
        skript(self, "deinstallieren-hinweise").fertig.connect(lambda _rc, aus, _f: self.hinweise.setText(aus.strip()))

    def stand(self, *_):
        geheim = self.alles.isChecked() and os.path.exists(KONF + "/passwort")
        self.warnung.setVisible(geheim)
        self.passwort.setVisible(geheim)
        self.k.setEnabled(not self.laeuft and (not geheim or bool(self.passwort.text())))
        for w in (self.behalten, self.alles, self.passwort, self.zu):
            w.setEnabled(not self.laeuft)

    def reject(self):
        if not self.laeuft:
            super().reject()

    def los(self):
        if self.f.zurueck.halter:
            self.meldung.setText(txt("Unter „Zurückholen“ ist noch ein Archiv geöffnet. Bitte zuerst schließen."))
            return
        self.laeuft = True
        self.stand()
        self.meldung.setText(txt("Restwell wird entfernt ..."))
        skript(self, "deinstallieren", "alles" if self.alles.isChecked() else "behalten",
               eingabe=self.passwort.text() + "\n").fertig.connect(self.fertig)

    def fertig(self, rc, aus, fehler):
        self.laeuft = False
        if os.path.exists(SKRIPT):       # abgelehnt oder abgebrochen, alles ist noch da
            self.stand()
            self.meldung.setText(fehler.strip()[-400:] or txt("Abgebrochen."))
            return
        text = aus.strip().split("\n\n")[-1]
        if rc:
            text += "\n\n" + fehler.strip()[-400:]
        QMessageBox.information(self, txt("Restwell entfernen"), text)
        QApplication.quit()


class Einstellungen(QWidget):
    """Alles, was sonst in /etc/sicherung von Hand geändert wird. Lesen darf das jeder,
    gespeichert wird in einem Rutsch mit deinem Linux-Passwort."""
    TAGE = (("Mon", txt("Montag")), ("Tue", txt("Dienstag")), ("Wed", txt("Mittwoch")), ("Thu", txt("Donnerstag")), ("Fri", txt("Freitag")),
            ("Sat", txt("Samstag")), ("Sun", txt("Sonntag")))

    def __init__(self, fenster):
        super().__init__()
        self.f = fenster
        self.alt = None
        aussen = QVBoxLayout(self)
        mitte = QHBoxLayout()
        aussen.addLayout(mitte, 1)
        self.nav = QListWidget()
        self.nav.setFixedWidth(170)
        self.seiten = QStackedWidget()
        mitte.addWidget(self.nav)
        mitte.addWidget(self.seiten, 1)
        for titel, bauen in ((txt("Zeitplan"), self._zeitplan), (txt("Cloud"), self._cloud), (txt("Cloud-Auswahl"), self._cloudliste),
                             (txt("Aufbewahrung"), self._aufbewahrung), (txt("Warnungen"), self._warnungen),
                             (txt("Ausschlüsse"), self._ausschluss), (txt("Weitere Benutzer"), self._benutzer), (txt("Zusätzlich sichern"), self._zusatz),
                             (txt("Sicherheit"), self._sicherheit), (txt("Sprache / Language"), self._sprache), (txt("Update"), self._update),
                             (txt("Entfernen"), self._entfernen)):
            seite = QWidget()
            v = QVBoxLayout(seite)
            v.setAlignment(Qt.AlignmentFlag.AlignTop)
            bauen(v)
            rolle = QScrollArea(widgetResizable=True, frameShape=QFrame.Shape.NoFrame)
            rolle.setWidget(seite)
            self.seiten.addWidget(rolle)
            self.nav.addItem(titel)
        self.nav.currentRowChanged.connect(self.seiten.setCurrentIndex)
        self.nav.setCurrentRow(0)
        z = QHBoxLayout()
        self.meldung = QLabel()
        self.meldung.setWordWrap(True)
        self.verwerfen = QPushButton(txt("Verwerfen"))
        self.verwerfen.clicked.connect(self.laden)
        self.speichern_k = QPushButton(txt("Speichern"))
        self.speichern_k.clicked.connect(self.speichern)
        z.addWidget(self.meldung, 1)
        z.addWidget(self.verwerfen)
        z.addWidget(self.speichern_k)
        aussen.addLayout(z)
        for w in self.findChildren(QCheckBox):
            w.toggled.connect(self.anzeigen)
        for w in self.findChildren(QTimeEdit):
            w.timeChanged.connect(self.anzeigen)
        for w in self.findChildren(QSpinBox):
            w.valueChanged.connect(self.anzeigen)
        for w in self.findChildren(QComboBox):
            w.currentIndexChanged.connect(self.anzeigen)
        for w in self.findChildren(QLineEdit):
            w.textChanged.connect(self.anzeigen)
        for w in self.findChildren(Pfadliste):
            w.geaendert.connect(self.anzeigen)
        self.ausschluss.textChanged.connect(self.anzeigen)
        self.sysaus.textChanged.connect(self.anzeigen)
        self.laden()

    # --- Seiten ---
    @staticmethod
    def _text(v, t):
        w = QLabel(t)
        w.setWordWrap(True)
        w.setStyleSheet(f"color:{GRAU}")
        v.addWidget(w)
        return w

    @staticmethod
    def _zahl(von, bis, einheit=""):
        w = QSpinBox()
        w.setRange(von, bis)
        w.setSuffix(einheit)
        w.setGroupSeparatorShown(True)
        return w

    def _uhr(self):
        w = QTimeEdit()
        w.setDisplayFormat("HH:mm")
        return w

    def _sprache(self, v):
        self.sprache = QComboBox()
        for k, n in namen().items():
            self.sprache.addItem(n, k)
        self.sprache.setCurrentIndex(self.sprache.findData(SPRACHE))
        self.sprache.activated.connect(self.sprache_stellen)
        z = QHBoxLayout()
        z.addWidget(QLabel(txt("Sprache:")))
        z.addWidget(self.sprache)
        z.addStretch()
        v.addLayout(z)
        self._text(v, txt("Gilt für Oberfläche, Terminal und Berichte. Zum Umstellen wird dein Linux-Passwort gebraucht."))

    def sprache_stellen(self):
        k = self.sprache.currentData()
        if k != SPRACHE:
            self.sprache.setEnabled(False)
            skript(self, "sprache", k).fertig.connect(self._sprache_da)

    def _sprache_da(self, rc, _aus, fehler):
        self.sprache.setEnabled(True)
        if rc:
            self.sprache.setCurrentIndex(self.sprache.findData(SPRACHE))
            QMessageBox.warning(self, txt("Hat nicht geklappt"), fehler.strip()[-300:] or txt("Abgebrochen."))
        else:
            QMessageBox.information(self, txt("Sprache"), txt("Die Sprache ist umgestellt. Bitte die Oberfläche einmal beenden "
                                                              "(Symbol in der Leiste) und neu öffnen."))

    def _update(self, v):
        try:
            with open("/usr/local/lib/sicherung/paket/fassung", encoding="utf-8") as g:
                fassung = fassung_name(g.read().strip())
        except OSError:
            fassung = txt("unbekannt")
        v.addWidget(QLabel(txt("Installiert: {0}").format(fassung)))
        self.update_k = QPushButton(txt("Nach Update suchen"))
        self.update_k.clicked.connect(self.update_suchen)
        v.addWidget(self.update_k, alignment=Qt.AlignmentFlag.AlignLeft)
        self.update_text = QLabel()
        self.update_text.setWordWrap(True)
        self.update_text.setTextFormat(Qt.TextFormat.MarkdownText)
        v.addWidget(self.update_text)
        self.update_los = QPushButton(txt("Installieren ..."))
        self.update_los.clicked.connect(self.update_installieren)
        self.update_los.hide()
        v.addWidget(self.update_los, alignment=Qt.AlignmentFlag.AlignLeft)
        self._text(v, txt("Gesucht wird nur, wenn du es anstößt. Einstellungen, Listen und Archive bleiben, ein laufender Upload in die "
                      "Cloud läuft weiter. Zum Installieren öffnet sich ein Terminal und fragt nach deinem Linux-Passwort."))

    def update_suchen(self):
        self.update_k.setEnabled(False)
        self.update_los.hide()
        self.update_text.setText(txt("Suche ..."))
        b = skript(self, "update-suchen")
        b.nebenbei.connect(self._update_schritt)
        b.fertig.connect(self._update_da)

    def _update_schritt(self, text):
        schritte = [z[2:] for z in text.splitlines() if z.startswith("» ")]
        if schritte:
            self.update_text.setText(schritte[-1])

    def _update_da(self, rc, aus, fehler):
        self.update_k.setEnabled(True)
        try:
            d = json.loads(aus) if rc == 0 else None
        except ValueError:
            d = None
        if d is None:
            self.update_text.setText("\n".join(z for z in fehler.splitlines() if not z.startswith("» ")).strip()[-300:] or txt("Die Suche ist fehlgeschlagen."))
        elif not d["vorhanden"] and d.get("unfertig"):
            self.update_text.setText(txt("Die letzte Installation wurde nicht ganz fertig. Vielleicht startet deshalb noch nicht jede Sicherung von selbst. Mit „Fertigstellen“ holt Restwell den Rest nach."))
            self.update_los.setText(txt("Fertigstellen ..."))
            self.update_los.show()
        elif not d["vorhanden"]:
            self.update_text.setText(txt("Es gibt nichts Neueres."))
        else:
            self.update_text.setText(txt("**Neu: {0}**\n\n{1}").format(d['neu'], d['aenderungen']))
            self.update_los.setText(txt("Installieren ..."))
            self.update_los.show()

    def update_installieren(self):
        for prog, vor in (("konsole", ["-e"]), ("ptyxis", ["--"]), ("gnome-terminal", ["--"]), ("x-terminal-emulator", ["-e"])):
            if shutil.which(prog):
                # eigene Sitzung: Der Installer startet diese Oberfläche neu, das Fenster muss dabei offen bleiben
                subprocess.Popen([prog, *vor, "/usr/local/bin/sicherung.sh", "update-fenster"], start_new_session=True,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return
        QMessageBox.information(self, txt("Installieren"), txt("Bitte in einem Terminal ausführen:\n\nsicherung.sh update"))

    def _zeitplan(self, v):
        f = QFormLayout()
        v.addLayout(f)
        self.taeglich, self.zeit = QCheckBox(txt("tägliche Sicherung um")), self._uhr()
        self.wecken = QCheckBox(txt("dafür aus dem Standby aufwachen und danach wieder schlafen"))
        self.cloud_an, self.cloudzeit = QCheckBox(txt("jeden Tag in die Cloud sichern, um")), self._uhr()
        self.bericht, self.berichtstag, self.berichtszeit = QCheckBox(txt("Wochenbericht erstellen am")), QComboBox(), self._uhr()
        for k, t in self.TAGE:
            self.berichtstag.addItem(t, k)
        self.einstecken = QCheckBox(txt("externe Platten beim Einstecken automatisch sichern"))
        self.umfrage = QCheckBox(txt("vorher fragen, wenn ich die Platte gerade geöffnet habe"))
        self.abschalten = QCheckBox(txt("externe Platten nach der Sicherung abschalten (empfohlen)"))
        self.abschalten.setToolTip(txt("Abgeschaltet kommt auch ein Trojaner nicht an die Sicherung. Ohne Haken bleibt die Platte angeschlossen und\n"
                                   "wird wieder für dich eingehängt, wenn sie es vorher war. Vor dem Abziehen dann selbst auswerfen."))
        for teile in ((self.taeglich, self.zeit), (self.wecken,), (self.cloud_an, self.cloudzeit),
                      (self.bericht, self.berichtstag, self.berichtszeit), (self.einstecken,), (self.umfrage,), (self.abschalten,)):
            z = QHBoxLayout()
            for w in teile:
                z.addWidget(w)
            z.addStretch()
            f.addRow(z)
        self._text(v, txt("Während der Sicherung gehört eine externe Platte allein dem Programm, in Dolphin ist sie solange weg. Ist darauf "
                      "noch eine Datei geöffnet, wird nicht gesichert, und du bekommst eine Meldung."))
        self._text(v, txt("Hat der Rechner zur eingestellten Zeit geschlafen oder war aus, wird die Sicherung nachgeholt, sobald er "
                      "läuft und du angemeldet bist. Die tägliche Sicherung schreibt auf die interne Platte. Gibt es keine, prüft sie "
                      "nur die Köder und erinnert dich an die externe Platte. Steht die Cloud später als die tägliche Sicherung, wartet sie, "
                      "bis diese fertig ist."))

    def _cloud(self, v):
        f = QFormLayout()
        v.addLayout(f)
        self.art = QComboBox()
        for t, d in ((txt("Keine Cloud"), ""), (txt("Hetzner Storage Box oder eigener Server (SFTP)"), "sftp"),
                     (txt("S3-Speicher"), "s3"), (txt("Backblaze B2"), "b2"), (txt("Google Drive (über rclone)"), "rclone")):
            self.art.addItem(t, d)
        f.addRow(txt("Speicher:"), self.art)
        self.zugang = QLabel()
        self.zugang_k = QPushButton(txt("Zugang einrichten ..."))
        self.zugang_k.clicked.connect(self.zugang_neu)
        z = QHBoxLayout()
        z.addWidget(self.zugang, 1)
        z.addWidget(self.zugang_k)
        self.zeile_zugang = QWidget()
        self.zeile_zugang.setLayout(z)
        z.setContentsMargins(0, 0, 0, 0)
        f.addRow(txt("Zugang:"), self.zeile_zugang)
        self.ort = QLineEdit()
        f.addRow(txt("Ordner:"), self.ort)
        self.s1, self.s2 = QLineEdit(), QLineEdit()
        self.s2.setEchoMode(QLineEdit.EchoMode.Password)
        for w in (self.s1, self.s2):
            w.setPlaceholderText(txt("leer lassen = unverändert"))
        f.addRow(txt("Schlüssel-ID:"), self.s1)
        f.addRow(txt("Geheimer Schlüssel:"), self.s2)
        self.limit = self._zahl(0, 9999999, " KiB/s")
        self.limit.setSpecialValueText(txt("unbegrenzt"))
        f.addRow(txt("Höchstens hochladen:"), self.limit)
        self.zwei, self.limit2 = QCheckBox(txt("von")), self._zahl(0, 9999999, " KiB/s")
        self.limit2.setSpecialValueText(txt("unbegrenzt"))
        self.von, self.bis = self._uhr(), self._uhr()
        z = QHBoxLayout()
        z.setContentsMargins(0, 0, 0, 0)
        for w in (self.zwei, self.von, QLabel(txt("bis")), self.bis, QLabel(txt("stattdessen")), self.limit2):
            z.addWidget(w)
        z.addStretch()
        self.zeile_zwei = QWidget()
        self.zeile_zwei.setLayout(z)
        f.addRow(txt("Zu anderer Zeit:"), self.zeile_zwei)
        self.umrechnung = QLabel()
        self.umrechnung.setStyleSheet(f"color:{GRAU}")
        f.addRow("", self.umrechnung)
        self.cloud_container = QCheckBox(txt("auch die VeraCrypt-Container"))
        f.addRow(txt("Inhalt:"), self.cloud_container)
        self.akku = QCheckBox(txt("auch im Akkubetrieb"))
        self.getaktet = QCheckBox(txt("auch in getakteten Netzen, zum Beispiel über das Handy"))
        f.addRow(txt("Hochladen:"), self.akku)
        f.addRow("", self.getaktet)
        self.cform = f
        z = QHBoxLayout()
        self.test_k = QPushButton(txt("Verbindung testen"))
        self.test_k.clicked.connect(lambda: Ausgabe(
            self, txt("Verbindung zur Cloud"), "cloud-test", gut=txt("In Ordnung."), schlecht=txt("Hat nicht geklappt.")).show())
        z.addWidget(self.test_k)
        z.addStretch()
        v.addLayout(z)
        self._text(v, txt("Alles wird schon auf diesem Rechner verschlüsselt. Der Anbieter sieht nur unlesbare Daten. In der Cloud "
                      "wird nie etwas gelöscht, außer du stellst es unter „Aufbewahrung“ ein. Was hochgeladen wird, steht unter „Cloud-Auswahl“, wann unter „Zeitplan“."))

    def _cloudliste(self, v):
        self._text(v, txt("Diese Ordner und Dateien gehen in die Cloud. Ohne Haken bleibt der Eintrag stehen, wird aber "
                      "nicht hochgeladen. Der Systemteil kommt immer mit."))
        self.cloudpfade = Pfadliste()
        self.cloudpfade.liste.setMinimumHeight(330)
        v.addWidget(self.cloudpfade, 1)
        k = QPushButton(txt("Gesamtgröße berechnen (gespeicherter Stand)"))
        k.clicked.connect(lambda: Ausgabe(
            self, txt("Größe der Cloud-Auswahl"), "cloud-groesse", gut=txt("Fertig."), schlecht=txt("Fertig. Einzelne Einträge waren nicht lesbar.")).show())
        v.addWidget(k, alignment=Qt.AlignmentFlag.AlignLeft)

    def _aufbewahrung(self, v):
        f = QFormLayout()
        v.addLayout(f)
        self.tage, self.monate = self._zahl(1, 9999, txt(" Tage")), self._zahl(0, 9999, txt(" Monate"))
        self.monate.setSpecialValueText(txt("unbegrenzt"))
        self.aufraeumen = self._zahl(1, 999, txt(" Tage"))
        f.addRow(txt("Interne Platte, jeden Tag behalten:"), self.tage)
        f.addRow(txt("Danach einen Stand pro Monat:"), self.monate)
        f.addRow(txt("Freien Platz zurückgewinnen alle:"), self.aufraeumen)
        self._text(v, txt("Verkürzt du die Zeiten, löscht der nächste Lauf ältere Stände auf der internen Platte endgültig. Auf "
                      "externen Platten bleibt jeder Tag für immer erhalten."))
        self.wolke_weg = QCheckBox(txt("In der Cloud alte Stände löschen"))
        self.wolke_tage, self.wolke_monate = self._zahl(1, 9999, txt(" Tage")), self._zahl(0, 9999, txt(" Monate"))
        self.wolke_monate.setSpecialValueText(txt("unbegrenzt"))
        f = QFormLayout()
        v.addLayout(f)
        f.addRow(self.wolke_weg)
        f.addRow(txt("In der Cloud jeden Tag behalten:"), self.wolke_tage)
        f.addRow(txt("Danach einen Stand pro Monat:"), self.wolke_monate)
        self._text(v, txt("Ohne Haken bleibt in der Cloud alles für immer erhalten, und der Platzbedarf wächst. Das ist die sicherste Einstellung. "
                      "Bei offenem Trojaner-Alarm wird nirgends etwas gelöscht."))

    def _warnungen(self, v):
        f = QFormLayout()
        v.addLayout(f)
        z = QHBoxLayout()
        self.tg = QLabel()
        k = QPushButton(txt("Einrichten ..."))
        k.clicked.connect(self.telegram)
        z.addWidget(self.tg, 1)
        z.addWidget(k)
        f.addRow(txt("Telegram:"), z)
        self.bot = QCheckBox(txt("Befehle „Bericht“, „Sichern“ und „Cloud“ annehmen"))
        self.bot.setToolTip(txt("Schick deinem Bot /bericht, /sichern (interne Platte) oder /cloud. Er reagiert nur auf deinen Chat und kann "
                            "sonst nichts. Im Standby antwortet der Rechner erst nach dem Aufwachen."))
        f.addRow("", self.bot)
        self.erinnern = self._zahl(1, 999, txt(" Tagen"))
        f.addRow(txt("An externe Platte erinnern nach:"), self.erinnern)
        self.grenzen = {}           # je Quelle, wird beim Laden gefüllt
        self.gform = QFormLayout()
        v.addLayout(self.gform)
        self.kaputt = self._zahl(1, 9999999, txt(" Dateien"))
        f.addRow(txt("Alarm bei unlesbar gewordenen ab:"), self.kaputt)
        self._text(v, txt("Gezählt werden Dateien, die seit dem letzten Stand geändert wurden oder verschwunden sind. „Unlesbar "
                      "geworden“ sind Dateien, deren Inhalt nicht mehr zu ihrer Endung passt, wie nach einem "
                      "Verschlüsselungstrojaner."))

    def _benutzer(self, v):
        self._text(v, txt("Andere Benutzer dieses Rechners. Gesichert werden ihre Dateien nur, wenn du sie hier dazunimmst. Wer das restic-Passwort kennt, "
                      "kann alle gesicherten Dateien lesen, auch die der anderen. Sprich es am besten vorher ab."))
        self.benutzer_ort = QVBoxLayout()
        v.addLayout(self.benutzer_ort)
        self._text(v, txt("Welche Ordner von ihnen in die Cloud gehen, legst du unter „Cloud“ fest. Auf welche Platten sie kommen, stellst du bei der jeweiligen Platte ein."))
        self.benutzer_zeigen()

    def benutzer_zeigen(self):
        while self.benutzer_ort.count():
            w = self.benutzer_ort.takeAt(0).widget()
            if w:
                w.deleteLater()
        alle = weitere_benutzer.liste()
        if not alle:
            self.benutzer_ort.addWidget(QLabel(txt("Auf diesem Rechner gibt es keine weiteren Benutzer.")))
        for b in alle:
            zeile = QWidget()
            z = QHBoxLayout(zeile)
            z.setContentsMargins(0, 0, 0, 0)
            lage = {"dabei": txt("wird mitgesichert. Ziele: {0}").format(weitere_benutzer.zielnamen(b)),
                    "ziellos": txt("⚠️ ist eingetragen, wird aber noch nirgends gesichert. Wähle bei einer Platte die Quelle „{0}“ aus").format(b["quelle"]), "ohne": txt("wird nicht gesichert"),
                    "offen": txt("wird nicht gesichert, noch nicht entschieden")}[b["lage"]]
            name = QLabel(f"{b['voll'] or b['name']} ({b['heim']}): {lage}")
            name.setWordWrap(True)
            z.addWidget(name, 1)
            for wann, titel, befehl in ((("offen", "ohne"), txt("Mitsichern"), "benutzer-neu"), (("offen",), txt("Nicht mitsichern"), "benutzer-ohne"), (("dabei", "ziellos"), txt("Nicht mehr mitsichern"), "benutzer-ohne")):
                if b["lage"] in wann:
                    k = QPushButton(titel)
                    k.clicked.connect(lambda _, was=befehl, n=b["name"]: self.benutzer_setzen(was, n))
                    z.addWidget(k)
            self.benutzer_ort.addWidget(zeile)

    def benutzer_setzen(self, was, name):
        if self.speichern_k.isEnabled():
            QMessageBox.information(self, txt("Weitere Benutzer"), txt("Bitte zuerst deine anderen Änderungen speichern oder verwerfen."))
            return

        def fertig(rc, aus, fehler):
            if rc:
                QMessageBox.warning(self, txt("Nicht möglich"), fehler.strip()[-1000:])
            elif aus.strip():
                QMessageBox.information(self, txt("Weitere Benutzer"), aus.strip()[-1000:])
            self.laden()      # auch die Auswahl für die Cloud kann sich geändert haben
            self.benutzer_zeigen()
        skript(self, was, name).fertig.connect(fertig)

    def _ausschluss(self, v):
        self._text(v, txt("Was nie gesichert wird: ein Muster pro Zeile, # leitet einen Kommentar ein. Ein Stern steht für "
                      "beliebige Zeichen, zwei Sterne für beliebig viele Ordner. Beispiel: *.gguf"))
        self.ausschluss = QPlainTextEdit()
        self.ausschluss.setFont(QFont("monospace"))
        self.ausschluss.setMinimumHeight(380)
        v.addWidget(self.ausschluss, 1)

        self._text(v, txt("Aus dem Systemteil weglassen: ein vollständiger Pfad pro Zeile, zum Beispiel /etc/firma"))
        self.sysaus = QPlainTextEdit()
        self.sysaus.setFont(QFont("monospace"))
        self.sysaus.setFixedHeight(110)
        v.addWidget(self.sysaus)

    def _zusatz(self, v):
        self._text(v, txt("Trotzdem sichern: Dateien, die sonst durch die Ausschlüsse fallen würden."))
        self.trotzdem = Pfadliste()
        self.trotzdem.liste.setMinimumHeight(140)
        v.addWidget(self.trotzdem)
        self._text(v, txt("VeraCrypt-Container und Ordner damit. Sie werden jedes Mal ganz gelesen, weil Datum und Größe bei "
                      "ihnen nichts über Änderungen aussagen."))
        self.container = Pfadliste()
        self.container.liste.setMinimumHeight(140)
        v.addWidget(self.container)

    def _entfernen(self, v):
        self._text(v, txt("Entfernt Restwell von diesem Rechner. Alle Archive bleiben liegen, auf Platten und in der Cloud."))
        k = QPushButton(txt("Restwell entfernen ..."))
        k.clicked.connect(lambda: Entfernen(self, self.f).exec())
        v.addWidget(k, alignment=Qt.AlignmentFlag.AlignLeft)

    def _sicherheit(self, v):
        self._text(v, txt("Prüft, ob Skripte, Passwörter und Archive vor deinen eigenen Programmen geschützt sind."))
        k = QPushButton(txt("Schutz prüfen"))
        k.clicked.connect(lambda: Ausgabe(self, txt("Schutz prüfen"), "schutz", gut=txt("Alles geschützt."),
                                          schlecht=txt("Mindestens ein Punkt ist offen. Bitte die Zeilen mit ❌ ansehen.")).show())
        v.addWidget(k, alignment=Qt.AlignmentFlag.AlignLeft)
        self._text(v, txt("Notfallblatt: Passwort, Orte der Sicherungen und Anleitung zum Zurückholen auf einer Seite, für deine wichtigen Papiere."))
        self.blatt_k = QPushButton(txt("Notfallblatt drucken ..."))
        self.blatt_k.clicked.connect(self.notfallblatt)
        v.addWidget(self.blatt_k, alignment=Qt.AlignmentFlag.AlignLeft)
        self._text(v, txt("Dein eingerichtetes Passwort kommt automatisch darauf, dafür wird dein Linux-Passwort gebraucht. "
                      "Netzwerkdrucker und der Druckdienst können eine Kopie behalten."))

    def notfallblatt(self):
        self.blatt_k.setEnabled(False)

        def fertig(rc, aus, fehler):
            self.blatt_k.setEnabled(True)
            passwort = aus.rstrip("\n")
            if rc == 0 and passwort:
                blatt_drucken(self, passwort, self.ziele())
            elif rc not in (126, 127) or not fehler.strip():       # 126: im Passwortfenster abgebrochen
                QMessageBox.warning(self, txt("Notfallblatt"), txt("Das Passwort ließ sich nicht lesen. ") + fehler.strip()[-300:])
        skript(self, "passwort-zeigen").fertig.connect(fertig)

    def ziele(self):
        s = self.f.ueber.h_status or {}
        z = [txt("Externe Platte „{0}“, Ordner restic-archiv").format(e['name']) for e in s.get("externe") or []]
        if s.get("intern"):
            z.append(txt("Interne Platte „{0}“ in diesem Rechner, Ordner restic-archiv").format(s['intern']['name']))
        cloud = self.alt["conf"]["CLOUD_ARCHIV"]
        return z + ([txt("Cloud: {0}. Konto: ______________________________").format(cloud)] if cloud else [])

    # --- Lesen ---
    @staticmethod
    def _datei(name):
        try:
            with open(os.path.join(KONF, name), encoding="utf-8") as f:
                return f.read()
        except OSError:
            return ""

    def laden(self):
        conf = dict(re.findall(r'^([A-Za-z_]+)=("[^"\n]*"|\([^)\n]*\)|[^\s#]*)', self._datei("sicherung.conf"), re.M))
        c = {k: w.strip('"') for k, w in conf.items()}
        p = dict(z.split("=", 1) for z in self._datei("zeitplan").splitlines() if "=" in z)
        self.lade = True
        zahl = lambda w, vorgabe: int(w) if re.fullmatch(r"\d+", w or "") else vorgabe
        for w, k in ((self.taeglich, "TAEGLICH"), (self.wecken, "WECKEN"), (self.cloud_an, "CLOUD"), (self.bericht, "BERICHT"), (self.bot, "BOT")):
            w.setChecked(p.get(k) == "ja")
        for w, k in ((self.zeit, "ZEIT"), (self.cloudzeit, "CLOUDZEIT"), (self.berichtszeit, "BERICHTSZEIT")):
            w.setTime(QTime.fromString(p.get(k, "05:00"), "HH:mm"))
        self.berichtstag.setCurrentIndex(max(0, self.berichtstag.findData(p.get("BERICHTSTAG", "Sun"))))
        self.einstecken.setChecked(bool(glob.glob(HEIM + "/.config/systemd/user/dev-disk-*.wants/sicherung-extern-*.service")))
        ziel = c.get("CLOUD_ARCHIV", "")
        art = ziel.split(":", 1)[0]
        self.fremd = bool(ziel) and not (ziel.startswith("sftp:storagebox:") or art in ("s3", "b2", "rclone"))
        self.art.setCurrentIndex(max(0, self.art.findData(art)))
        self.rclone_name = ziel.split(":")[1] if art == "rclone" and ziel.count(":") == 2 else ""
        self.ort.setText({"sftp": ziel.split(":", 2)[-1], "rclone": ziel.split(":", 2)[-1], "s3": ziel[3:], "b2": ziel[3:]}.get(art, "restic-archiv"))
        self.s1.clear()
        self.s2.clear()
        self.limit.setValue(zahl(c.get("CLOUD_LIMIT"), 700))
        self.zwei.setChecked(bool(c.get("CLOUD_LIMIT_ZWEI")))
        self.limit2.setValue(zahl(c.get("CLOUD_LIMIT_ZWEI"), 0))
        for w, k, vorgabe in ((self.von, "CLOUD_ZWEI_VON", "22:00"), (self.bis, "CLOUD_ZWEI_BIS", "06:00")):
            w.setTime(QTime.fromString(c.get(k) or vorgabe, "HH:mm"))
        self.cloud_container.setChecked(c.get("CLOUD_CONTAINER") == "ja")
        self.akku.setChecked(c.get("CLOUD_AKKU") != "nein")
        self.getaktet.setChecked(c.get("CLOUD_GETAKTET") != "nein")
        self.umfrage.setChecked(c.get("EXTERN_FRAGEN") == "ja")
        self.abschalten.setChecked(c.get("EXTERN_ABSCHALTEN") != "nein")
        wolke = c.get("CLOUD_BEHALTEN", "()")
        m = re.fullmatch(r"\(--keep-daily (\d+) --keep-monthly (\d+|unlimited)\)", wolke)
        self.wolke_eigen = "" if m or wolke == "()" else wolke      # von Hand anders eingestellt: hier nicht anfassen
        self.wolke_weg.setChecked(wolke != "()")
        self.wolke_tage.setValue(int(m[1]) if m else 90)
        self.wolke_monate.setValue(int(m[2]) if m and m[2] != "unlimited" else 0)
        m = re.fullmatch(r"\(--keep-daily (\d+) --keep-monthly (\d+|unlimited)\)", c.get("BEHALTEN_TAEGLICH", ""))
        for w in (self.tage, self.monate):
            w.setEnabled(bool(m))       # von Hand anders eingestellt: hier nicht anfassen
        if m:
            self.tage.setValue(int(m[1]))
            self.monate.setValue(0 if m[2] == "unlimited" else int(m[2]))
        self.aufraeumen.setValue(zahl(c.get("AUFRAEUMEN_TAGE"), 30))
        self.erinnern.setValue(zahl(c.get("ERINNERN_TAGE"), 14))
        self.kaputt.setValue(zahl(c.get("GRENZE_KAPUTT"), 20))
        block = re.search(r"^QUELLEN=\(\n(.*?)^\)", self._datei("sicherung.conf"), re.M | re.S)
        quellen = [z.split("|") for z in re.findall(r'^\s*"([^"]+)"', block[1] if block else "", re.M)]
        while self.gform.rowCount():
            self.gform.removeRow(0)
        self.grenzen = {}
        for q in quellen:
            w = self.grenzen[q[0]] = self._zahl(1, 9999999, txt(" Dateien"))
            w.setValue(zahl(q[3] if len(q) > 3 else "", 2000))
            w.valueChanged.connect(self.anzeigen)
            self.gform.addRow(txt("Alarm bei „{0}“ ab:").format(QUELLEN.get(q[0], q[0])), w)
        self.cloudpfade.setze(self._datei("cloud.txt"))
        self.trotzdem.setze(self._datei("trotzdem-sichern.txt"))
        self.container.setze(self._datei("container.txt"))
        self.ausschluss.setPlainText(self._datei("ausschluss.txt"))
        self.sysaus.setPlainText(self._datei("system-ausnahmen.txt"))
        self.lade = False
        self.alt = self.werte()
        self.meldung.setText("")
        self.anzeigen()

    def werte(self):
        jn = lambda w: "ja" if w.isChecked() else "nein"
        uhr = lambda w: w.time().toString("HH:mm")
        art, ort = self.art.currentData(), self.ort.text().strip()
        conf = {"CLOUD_ARCHIV": {"": "", "sftp": "sftp:storagebox:" + ort, "s3": "s3:" + ort, "b2": "b2:" + ort,
                                 "rclone": f"rclone:{self.rclone_name}:{ort}"}[art],
                "CLOUD_LIMIT": str(self.limit.value()),
                "CLOUD_LIMIT_ZWEI": str(self.limit2.value()) if self.zwei.isChecked() else "",
                "CLOUD_ZWEI_VON": uhr(self.von), "CLOUD_ZWEI_BIS": uhr(self.bis), "CLOUD_CONTAINER": jn(self.cloud_container),
                "CLOUD_AKKU": jn(self.akku), "CLOUD_GETAKTET": jn(self.getaktet),
                "EXTERN_FRAGEN": jn(self.umfrage), "EXTERN_ABSCHALTEN": jn(self.abschalten),
                "CLOUD_BEHALTEN": "()" if not self.wolke_weg.isChecked() else self.wolke_eigen or
                f"(--keep-daily {self.wolke_tage.value()} --keep-monthly {self.wolke_monate.value() or 'unlimited'})",
                "AUFRAEUMEN_TAGE": str(self.aufraeumen.value()), "ERINNERN_TAGE": str(self.erinnern.value()),
                "BEHALTEN_TAEGLICH": f"(--keep-daily {self.tage.value()} --keep-monthly {self.monate.value() or 'unlimited'})",
                "GRENZE_KAPUTT": str(self.kaputt.value())}
        namen = {"s3": ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"), "b2": ("B2_ACCOUNT_ID", "B2_ACCOUNT_KEY")}.get(art, ())
        return {"conf": conf, "grenzen": {k: str(w.value()) for k, w in self.grenzen.items()},
                "zeitplan": {"TAEGLICH": jn(self.taeglich), "ZEIT": uhr(self.zeit), "WECKEN": jn(self.wecken),
                             "CLOUD": jn(self.cloud_an), "CLOUDZEIT": uhr(self.cloudzeit), "BERICHT": jn(self.bericht),
                             "BERICHTSTAG": self.berichtstag.currentData(), "BERICHTSZEIT": uhr(self.berichtszeit), "BOT": jn(self.bot)},
                "listen": {"cloud.txt": self.cloudpfade.text(), "trotzdem-sichern.txt": self.trotzdem.text(),
                           "container.txt": self.container.text(),
                           "ausschluss.txt": self.ausschluss.toPlainText().rstrip("\n") + "\n",
                           "system-ausnahmen.txt": self.sysaus.toPlainText().rstrip("\n") + "\n"},
                "zugang": {n: w.text().strip() for n, w in zip(namen, (self.s1, self.s2)) if w.text().strip()},
                "einstecken": self.einstecken.isChecked()}

    def aenderungen(self):
        neu, aus = self.werte(), {}
        for teil in ("conf", "grenzen", "zeitplan", "listen", "zugang"):
            d = {k: w for k, w in neu[teil].items() if self.alt[teil].get(k) != w}
            if d:
                aus[teil] = d
        return aus

    def geaendert(self):
        return bool(self.alt) and (bool(self.aenderungen()) or self.einstecken.isChecked() != self.alt["einstecken"])

    # --- Anzeigen und Speichern ---
    def anzeigen(self, *_):
        if self.alt is None or self.lade:
            return
        art = self.art.currentData()
        s = (self.f.ueber.h_status if hasattr(self.f, "ueber") else None) or {}
        z = s.get("zugang") or []
        self.zugang.setText(txt("{0}@{1}, Port {2}").format(z[0], z[1], z[2]) if art == "sftp" and len(z) == 3 else
                            txt("rclone-Zugang „{0}“").format(self.rclone_name) if art == "rclone" and self.rclone_name else txt("noch keiner"))
        self.tg.setText(txt("eingerichtet") if s.get("telegram") else txt("nicht eingerichtet"))
        self.bot.setEnabled(bool(s.get("telegram")) or self.bot.isChecked())
        for w, an in ((self.zeile_zugang, art in ("sftp", "rclone")), (self.ort, bool(art)), (self.s1, art in ("s3", "b2")),
                      (self.s2, art in ("s3", "b2")), (self.limit, bool(art)),
                      (self.zeile_zwei, bool(art)), (self.umrechnung, bool(art)), (self.cloud_container, bool(art)),
                      (self.akku, bool(art)), (self.getaktet, bool(art))):
            self.cform.setRowVisible(w, an)
        self.cform.labelForField(self.ort).setText({"s3": txt("Adresse:"), "b2": txt("Bucket und Ordner:")}.get(art, txt("Ordner:")))
        self.ort.setPlaceholderText({"s3": txt("https://s3.anbieter.de/bucket"), "b2": txt("bucket:ordner")}.get(art, "restic-archiv"))
        for w in (self.von, self.bis, self.limit2):
            w.setEnabled(self.zwei.isChecked())
        mbit = lambda w: txt("{0:.1f} Mbit/s").format(w.value() * 8192 / 1e6).replace(".", txt(",")) if w.value() else txt("unbegrenzt")
        self.umrechnung.setText(txt("entspricht {0}").format(mbit(self.limit)) + (txt(", im Zeitfenster {0}").format(mbit(self.limit2)) if self.zwei.isChecked() else "")
                                + txt(". Gilt auch für einen laufenden Upload."))
        for w in (self.wolke_tage, self.wolke_monate):
            w.setEnabled(self.wolke_weg.isChecked() and not self.wolke_eigen)
        self.zeit.setEnabled(self.taeglich.isChecked())
        self.wecken.setEnabled(self.taeglich.isChecked())
        for w in (self.berichtstag, self.berichtszeit):
            w.setEnabled(self.bericht.isChecked())
        for w in (self.cloud_an, self.cloudzeit):
            w.setEnabled(bool(art) and (w is self.cloud_an or self.cloud_an.isChecked()))
        neu = self.geaendert()
        self.speichern_k.setEnabled(neu)
        self.verwerfen.setEnabled(neu)
        # Getestet wird der gespeicherte Stand
        self.test_k.setEnabled(bool(art) and not neu)
        if neu:
            self.meldung.setText(txt("Nicht gespeicherte Änderungen"))
        elif self.meldung.text() == txt("Nicht gespeicherte Änderungen"):
            self.meldung.setText("")

    def speichern(self):
        d = self.aenderungen()
        conf = d.get("conf", {})
        if self.fremd and "CLOUD_ARCHIV" in conf and QMessageBox.question(
                self, txt("Cloudziel ersetzen?"), txt("Bisher ist von Hand ein anderes Ziel eingetragen. Ersetzen?")) \
                != QMessageBox.StandardButton.Yes:
            return
        if self.zwei.isChecked() and self.von.time() == self.bis.time():
            QMessageBox.information(self, txt("Zeitfenster"), txt("Anfang und Ende des Zeitfensters sind gleich."))
            return
        if conf.get("CLOUD_ARCHIV", "").startswith("sftp:") and not (self.f.ueber.h_status or {}).get("zugang"):
            QMessageBox.information(self, txt("Zugang fehlt"), txt("Bitte zuerst unter „Cloud“ den Zugang einrichten."))
            return
        if self.art.currentData() == "rclone" and not self.rclone_name:
            QMessageBox.information(self, txt("Zugang fehlt"), txt("Bitte zuerst unter „Cloud“ den Zugang einrichten."))
            return
        if conf.get("CLOUD_BEHALTEN", "()") != "()" and QMessageBox.warning(
                self, txt("In der Cloud löschen?"), txt("Ab jetzt löscht jeder Upload Stände, die älter sind, endgültig aus der Cloud. "
                "Das lässt sich nicht rückgängig machen. Fortfahren?"), QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        if "BEHALTEN_TAEGLICH" in conf:
            a = re.findall(r"\d+|unlimited", self.alt["conf"]["BEHALTEN_TAEGLICH"])
            viel = lambda w: 10 ** 9 if w == "unlimited" else int(w)
            n = re.findall(r"\d+|unlimited", conf["BEHALTEN_TAEGLICH"])
            if any(viel(x) < viel(y) for x, y in zip(n, a)) and QMessageBox.warning(
                    self, txt("Ältere Stände löschen?"), txt("Mit den kürzeren Zeiten löscht der nächste Lauf ältere Stände auf der internen Platte. "
                    "Das lässt sich nicht rückgängig machen. Fortfahren?"),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                return
        if self.einstecken.isChecked() != self.alt["einstecken"]:
            skript(self, "dienste", "an" if self.einstecken.isChecked() else "aus")
        if not d:
            self.alt = self.werte()
            self.anzeigen()
            self.meldung.setText(txt("Gespeichert."))
            return
        self.setEnabled(False)
        self.meldung.setText(txt("Bitte dein Linux-Passwort eingeben, wenn danach gefragt wird ..."))

        def fertig(rc, _, fehler):
            self.setEnabled(True)
            schon = txt("Die Einstellungen sind gespeichert, aber der Zeitplan ließ sich nicht ganz umstellen.")      # aus verwalten.sh
            if rc:
                if schon in fehler:
                    self.laden()
                self.anzeigen()
                QMessageBox.warning(self, txt("Bitte ansehen") if schon in fehler else txt("Nicht gespeichert"),
                                    fehler.strip()[-600:] or txt("Abgebrochen."))
                return
            self.laden()
            self.meldung.setText(txt("Gespeichert."))
            self.f.ueber.laden()
            if "CLOUD_ARCHIV" in conf:
                self.f.ueber.cloud_laden()
        skript(self, "einstellen", eingabe=json.dumps(d)).fertig.connect(fertig)

    def _nachladen(self):
        """Nach Telegram oder Zugang: der Dienst hat den angezeigten Zustand schon aufgefrischt."""
        b = skript(self, "status")

        def fertig(rc, aus, _):
            if not rc:
                try:
                    self.f.ueber.h_status = json.loads(aus)
                except ValueError:
                    pass
            self.anzeigen()
        b.fertig.connect(fertig)

    def telegram(self):
        if Telegram(self).exec():
            self._nachladen()

    def zugang_neu(self):
        if self.art.currentData() == "rclone":
            d = RcloneZugang(self)
            if d.exec():        # ist schon gespeichert; andere offene Änderungen hier bleiben stehen
                _, self.rclone_name, ort = d.zugang.plan()[1].split(":", 2)
                self.ort.setText(ort)
                self.cloud_an.setChecked(True)
                self.alt["conf"]["CLOUD_ARCHIV"] = self.werte()["conf"]["CLOUD_ARCHIV"]
                self.alt["zeitplan"]["CLOUD"] = "ja"
                self.anzeigen()
                self.f.ueber.cloud_laden()
            return
        if SftpDialog(self, (self.f.ueber.h_status or {}).get("zugang") or []).exec():
            self._nachladen()
            self.f.ueber.cloud_laden()


class Fenster(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Restwell")
        self.resize(860, 680)
        self.beenden_echt = False
        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)
        self.leiste = None
        self.zurueck = Zurueckholen(self)
        self.proto = Protokoll()
        self.ueber = Uebersicht(self)
        self.einst = Einstellungen(self)
        for w, t in ((self.ueber, txt("Übersicht")), (self.zurueck, txt("Zurückholen")), (self.proto, txt("Protokoll")),
                     (self.einst, txt("Einstellungen"))):
            self.tabs.addTab(w, t)
        self.tabs.currentChanged.connect(self.gewechselt)
        self.setStyleSheet("#karte{border:1px solid rgba(128,128,128,90);border-radius:8px;}"
                           "#alarm{background:rgba(214,69,69,45);border:1px solid #d64545;border-radius:8px;}")
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.leiste = QSystemTrayIcon(self)
            m = QMenu(self)
            m.addAction(txt("Öffnen"), self.zeigen)
            self.auto = QAction(txt("Beim Anmelden starten"), m, checkable=True, checked=os.path.exists(AUTOSTART))
            self.auto.toggled.connect(self.autostart)
            m.addAction(self.auto)
            m.addSeparator()
            m.addAction(txt("Beenden"), self.beenden)
            self.leiste.setContextMenu(m)
            self.leiste.activated.connect(
                lambda g: self.zeigen() if g == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.ampel()
        if self.leiste:
            self.leiste.show()

    def gewechselt(self, i):
        if self.tabs.widget(i) is self.proto:
            self.proto.laden()
        elif self.tabs.widget(i) is self.einst and not self.einst.geaendert():
            self.einst.laden()

    def ampel(self):
        u = getattr(self, "ueber", None)
        if not u:
            return
        self.zurueck.ziele(u.intern, list(u.externe))
        farben = [k.farbe for k in (*([u.h] if u.intern else []), u.cloud, *u.externe.values())]
        farbe = ROT if u.h_status and u.h_status.get("alarm") else next((f for f in (ROT, GELB, GRUEN) if f in farben), GRAU)
        text = {ROT: txt("Bitte nachsehen"), GELB: txt("Hinweis vorhanden"), GRUEN: txt("Alles in Ordnung")}.get(farbe, "")
        if any(u.fort.values()):
            text = txt("Sicherung läuft")
        self.setWindowIcon(symbol(farbe))
        if self.leiste:
            self.leiste.setIcon(symbol(farbe))
            self.leiste.setToolTip(txt("Restwell: {0}").format(text))

    def autostart(self, an):
        if an:
            os.makedirs(os.path.dirname(AUTOSTART), exist_ok=True)
            with open(AUTOSTART, "w", encoding="utf-8") as f:
                f.write("[Desktop Entry]\nType=Application\nName=Restwell\n"
                        f"Exec={os.path.abspath(__file__)} --leiste\nIcon=drive-harddisk\n")
        elif os.path.exists(AUTOSTART):
            os.unlink(AUTOSTART)

    def zurueck_zu(self, ziel):
        self.tabs.setCurrentWidget(self.zurueck)
        if not self.zurueck.halter:
            self.zurueck.ziel.setCurrentIndex(max(0, self.zurueck.ziel.findData(ziel)))

    def zeigen(self):
        self.show()
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.raise_()
        self.activateWindow()

    def beenden(self):
        self.beenden_echt = True
        self.zurueck.schliessen()
        if self.zurueck.halter:   # Platte erst sauber aushängen lassen
            self.zurueck.halter.beendet.connect(lambda *_: QApplication.quit())
            self.hide()
        else:
            QApplication.quit()

    def closeEvent(self, e):
        if self.leiste and not self.beenden_echt:
            e.ignore()
            self.hide()
        else:
            e.ignore()
            self.beenden()


def neustart_erbitten(name):
    """Für den Installer: bittet ein laufendes Fenster, sich mit der neuen Fassung neu zu starten."""
    s = QLocalSocket()
    s.connectToServer(name)
    if not s.waitForConnected(500):
        return 0
    s.write(b"neustart")
    s.waitForBytesWritten(1000)
    antwort = bytes(s.readAll()) if s.waitForReadyRead(5000) else b""
    if antwort == b"ja":
        print(txt("Die Oberfläche startet sich mit der neuen Fassung neu."))
    elif antwort == b"spaeter":
        print(txt("Die Oberfläche ist gerade beschäftigt (offener Dialog oder Zurückholen). Bitte danach beenden und neu öffnen."))
    else:   # Fassungen vor dieser kennen die Bitte noch nicht
        print(txt("Die Oberfläche läuft noch in der alten Fassung. Bitte einmal beenden (Symbol in der Leiste) und neu öffnen."))
    return 0


def ende_erbitten(name):
    """Vor dem Entfernen: bittet ein laufendes Fenster, sich zu beenden. 3 = es ist noch beschäftigt."""
    s = QLocalSocket()
    s.connectToServer(name)
    if not s.waitForConnected(500):
        return 0
    s.write(b"ende")
    s.waitForBytesWritten(1000)
    if s.waitForReadyRead(5000) and bytes(s.readAll()) == b"spaeter":
        print(txt("Die Oberfläche ist gerade beschäftigt (offener Dialog oder Zurückholen). Bitte zuerst beenden."))
        return 3
    return 0


def main():
    if "--ende" in sys.argv:
        return ende_erbitten(f"sicherung-oberflaeche-{os.getuid()}")
    if "--neustart" in sys.argv:
        return neustart_erbitten(f"sicherung-oberflaeche-{os.getuid()}")
    app = QApplication(sys.argv)
    app.setApplicationName("Restwell")
    deutsch = QTranslator(app)   # Ja/Nein in den Rückfragen
    if deutsch.load(QLocale(SPRACHE), "qtbase", "_", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(deutsch)
    app.setDesktopFileName("sicherung")
    app.setQuitOnLastWindowClosed(False)
    # Nur ein Fenster: ein zweiter Start holt das erste nach vorn
    name = f"sicherung-oberflaeche-{os.getuid()}"
    s = QLocalSocket()
    s.connectToServer(name)
    if s.waitForConnected(300):
        return 0
    QLocalServer.removeServer(name)
    server = QLocalServer(app)
    server.listen(name)
    f = Fenster()

    def anfrage():
        c = server.nextPendingConnection()

        def lesen():
            bitte = bytes(c.readAll())
            if bitte not in (b"neustart", b"ende"):
                return
            c.setProperty("erledigt", True)
            # Nicht mitten in einem Dialog und nicht, solange ein Archiv zum Zurückholen offen ist
            frei = not (f.zurueck.halter or QApplication.activeModalWidget() or f.einst.geaendert())
            c.write(b"ja" if frei else b"spaeter")
            c.waitForBytesWritten(1000)
            if frei and bitte == b"ende":
                QTimer.singleShot(300, f.beenden)
            elif frei:
                # Offen bleibt offen, in der Leiste bleibt in der Leiste
                leise = ["--leiste"] if f.leiste and not f.isVisible() else []
                QTimer.singleShot(300, lambda: os.execv(os.path.abspath(__file__), [os.path.abspath(__file__), *leise]))
        c.readyRead.connect(lesen)
        c.disconnected.connect(lambda: None if c.property("erledigt") else f.zeigen())
        if c.bytesAvailable():
            lesen()
        if c.state() == QLocalSocket.LocalSocketState.UnconnectedState and not c.property("erledigt"):
            f.zeigen()
    server.newConnection.connect(anfrage)
    if "--leiste" not in sys.argv or not f.leiste:
        f.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
