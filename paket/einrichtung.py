"""Teil der Oberfläche: Einrichtungsassistent, interne Platte und Zugang zur Cloud.
Läuft ohne besondere Rechte. Am Ende geht ein Plan an "sicherung.sh assistent", mit einmal
deinem Linux-Passwort. Was der Plan enthalten darf, steht in assistent.py."""
import json
import os
import re
import shutil
import subprocess
import tempfile

from PyQt6.QtCore import QProcess, Qt, QTime
from PyQt6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton, QRadioButton, QSpinBox, QTimeEdit, QVBoxLayout, QWidget, QWizard, QWizardPage)

import assistent as plan_werkzeug
import benutzer as weitere_benutzer
import etappen
import passwort as pw
from sprache import txt

SKRIPT = os.environ.get("SICHERUNG_SKRIPT", "/usr/local/bin/sicherung.sh")
HEIM = os.path.expanduser("~")
BELEGT = {"h", "home", "intern", "cloud", "container", "ausnahmen", "system", "bericht"}
LEER_WARNUNG = (txt("<b>Achtung:</b> Auf dieser Platte ist kein Dateisystem zu erkennen. Sie kann leer sein. Genauso sieht aber "
                "eine mit VeraCrypt verschlüsselte Platte voller Daten aus!"))
CLIENT_HILFE = (
    txt("Es geht auch ohne. Mit einer eigenen Client-ID ist der Upload aber zuverlässiger, weil du Googles Grenzen nicht mit allen "
    "anderen rclone-Benutzern teilst. Einmalig etwa zehn Minuten:<ol>"
    "<li><a href='https://console.cloud.google.com/projectcreate'>Neues Projekt anlegen</a>, Name beliebig</li>"
    "<li><a href='https://console.cloud.google.com/apis/library/drive.googleapis.com'>Google Drive API</a> öffnen, „Aktivieren“</li>"
    "<li><a href='https://console.cloud.google.com/auth/overview'>Zustimmungsbildschirm</a> einrichten: App-Name und deine "
    "E-Mail-Adresse, Zielgruppe „Extern“. Danach unter „Zielgruppe“ auf „App veröffentlichen“, sonst läuft der Zugang nach einer "
    "Woche ab</li>"
    "<li><a href='https://console.cloud.google.com/auth/clients'>Client erstellen</a>, Anwendungstyp „Desktop-App“</li>"
    "<li>Client-ID und Clientschlüssel hier eintragen</li></ol>"
    "Google warnt bei der Anmeldung, die App sei nicht überprüft. Das ist deine eigene: „Erweitert“, dann weiter."))


def text(t, klein=False):
    w = QLabel(t)
    w.setWordWrap(True)
    w.setOpenExternalLinks(True)
    if klein:
        w.setStyleSheet("color:#8a9199")
    return w


def starten(eltern, args, danach, eingabe="", zeile=None):
    """sicherung.sh im Hintergrund: danach(rc, ausgabe). Geheimes nur über eingabe."""
    p = QProcess(eltern)
    p.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
    p.aus, p.fertig = "", False

    def lesen():
        t = bytes(p.readAll()).decode("utf-8", "replace")
        p.aus += t
        if zeile and t:
            zeile(t)

    def ende(rc, *_):
        if not p.fertig:
            p.fertig = True
            lesen()
            danach(rc if p.exitStatus() == QProcess.ExitStatus.NormalExit else 1, p.aus)
    p.readyRead.connect(lesen)
    p.finished.connect(ende)
    p.errorOccurred.connect(lambda f: ende(127) if f == QProcess.ProcessError.FailedToStart else None)
    p.start(SKRIPT, args)
    p.write(eingabe.encode())
    p.closeWriteChannel()
    return p


class PlattenWahl(QWidget):
    """Eine Platte oder Partition auswählen. Formatiert wird nur nach dem Eintippen von LÖSCHEN."""

    def __init__(self, intern, geaendert):
        super().__init__()
        self.intern, self.geaendert = intern, geaendert
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        self.liste = QListWidget()
        self.liste.setWordWrap(True)
        self.liste.setSpacing(3)
        self.liste.setMinimumHeight(170)
        self.liste.currentRowChanged.connect(self._gewaehlt)
        v.addWidget(self.liste)
        k = QPushButton(txt("Neu suchen"))
        k.clicked.connect(lambda: self.suchen())
        v.addWidget(k, alignment=Qt.AlignmentFlag.AlignLeft)
        self.hinweis = text("")
        v.addWidget(self.hinweis)
        f = QFormLayout()
        v.addLayout(f)
        self.name = QLineEdit("intern" if intern else "extern")
        self.name.textChanged.connect(geaendert)
        f.addRow(txt("Name:"), self.name)
        self.sicher = QLineEdit()
        self.sicher.setPlaceholderText(txt("Zur Bestätigung LÖSCHEN eintippen"))
        self.sicher.textChanged.connect(geaendert)
        f.addRow(txt("Bestätigung:"), self.sicher)
        self.f = f
        self.vergeben, self.andere = set(), None

    def suchen(self, vergeben=None, andere=None):
        """vergeben: PARTUUIDs, die schon eingetragen sind. andere: was im Assistenten schon gewählt ist."""
        self.vergeben = self.vergeben if vergeben is None else vergeben
        self.andere = andere if andere is not None else self.andere
        self.liste.clear()
        passt, menge = plan_werkzeug.PASST, plan_werkzeug.menge
        for d in plan_werkzeug.platten():
            if d["system"] or any(t["partuuid"].lower() in self.vergeben for t in d["teile"]):
                continue
            einsteckbar = re.fullmatch(r"/dev/sd[a-z]+", d["pfad"])
            for t in d["teile"] if self.intern or einsteckbar else ():
                if not t["partuuid"] or t["groesse"] < 1e9 or (t["art"] and t["art"] not in passt) or (self.intern and not t["art"]):
                    continue
                if any(not o.startswith(("/run/media/", "/media/")) for o in t["orte"]):
                    continue        # fest eingehängt: für intern steht sie unten mit ihrem Ort
                was = t["art"] or txt("kein Dateisystem zu erkennen, zum Beispiel VeraCrypt")
                self._dazu(txt("{0}, Partition mit {1} {2} ({3})\nSo verwenden, wie sie ist. Nichts wird gelöscht.").format(d['name'], menge(t['groesse']), t['name'], was), ("setzen" if self.intern else "aufnehmen", t["partuuid"], d))
            grund = plan_werkzeug.warum_nicht(d) if self.intern or einsteckbar else ""
            if grund:
                self._dazu(txt("{0}, {1}\nNicht so verwendbar, wie sie ist: {2}.").format(d['name'], menge(d['groesse']), grund), None)
            if d["serie"] and not d["benutzt"] and (self.intern or einsteckbar):
                self._dazu(txt("{0}, {1}, Nr. {2}\nLeer machen und neu einrichten. ALLES darauf wird gelöscht.").format(d['name'], menge(d['groesse']), d['serie']),
                           ("neu", d["serie"], d))
        if self.intern:
            for m in plan_werkzeug.eigene_laufwerke():
                self._dazu(txt("Laufwerk unter {0}, {1} frei\nSo verwenden (auch für VeraCrypt).").format(m['target'], menge(m['avail'])), ("setzen", m["target"], None))
            self._dazu(txt("Auf der Systemplatte selbst\nOhne zweite Platte. Hilft, wenn du etwas versehentlich löschst oder überschreibst, "
                       "aber nicht, wenn die Platte ausfällt."), ("setzen", "system", None))
        if not self.liste.count():
            self.hinweis.setText(txt("Keine passende Platte gefunden. Bitte einstecken und „Neu suchen“. Platten, auf denen gerade etwas "
                                 "geöffnet oder fest eingehängt ist, werden nicht angeboten."))
        self._gewaehlt()

    def _dazu(self, t, daten):
        if daten and self.andere and daten[1] == self.andere:
            return
        e = QListWidgetItem(t)
        if not daten:       # nur ein Hinweis, nicht auswählbar
            e.setFlags(Qt.ItemFlag.NoItemFlags)
        e.setData(Qt.ItemDataRole.UserRole, daten)
        self.liste.addItem(e)

    def daten(self):
        e = self.liste.currentItem()
        return e.data(Qt.ItemDataRole.UserRole) if e else None

    def _gewaehlt(self, *_):
        d = self.daten()
        self.f.setRowVisible(self.sicher, bool(d) and d[0] == "neu")
        self.sicher.clear()
        if d:
            teile = d[2]["teile"] if d[2] else []
            inhalt = ", ".join(f"{plan_werkzeug.menge(t['groesse'])} {t['art'] or txt('nicht erkennbar')} {t['name']}".strip() for t in teile)
            self.hinweis.setText("" if d[0] != "neu" else (LEER_WARNUNG if d[2]["leer"] else txt("Darauf ist jetzt: {0}").format(inhalt)))
            if self.intern and d[0] == "setzen" and d[2]:
                self.hinweis.setText(txt("Es wird nichts gelöscht. Eigene Dateien darauf bleiben für dich erreichbar, danach unter /mnt. "
                                     "Gesperrt ist nur der Ordner mit dem Archiv."))
        self.geaendert()

    def fehlt(self, namen=()):
        d = self.daten()
        if not d:
            return txt("Bitte eine Platte auswählen.")
        if not re.fullmatch(r"[A-Za-z0-9]+", self.name.text()) or self.name.text() in (BELEGT - {"intern"} if self.intern else BELEGT) | set(namen):
            return txt("Der Name darf nur aus Buchstaben und Ziffern bestehen und nicht schon vergeben sein.")
        if d[0] == "neu" and self.sicher.text() != txt("LÖSCHEN"):
            return txt("Zum Löschen bitte das Wort LÖSCHEN eintippen.")
        return ""

    def plan(self, quellen):
        art, wo, _ = self.daten()
        return {"art": art, "name": self.name.text(), "wo": wo, "quellen": quellen}


class GoogleZugang(QWidget):
    """Vorhandenen rclone-Zugang übernehmen oder sich neu bei Google anmelden."""

    def __init__(self, geaendert):
        super().__init__()
        self.geaendert, self.neu_text, self.lauf = geaendert, "", None
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        self.f = f = QFormLayout()
        v.addLayout(f)
        self.wahl = QComboBox()
        for n, art in plan_werkzeug.rclone_zugaenge():
            self.wahl.addItem(txt("Vorhandener Zugang „{0}“ ({1})").format(n, txt('Google Drive') if art == 'drive' else art), n)
        self.wahl.addItem(txt("Neu bei Google Drive anmelden"), "")
        f.addRow(txt("Zugang:"), self.wahl)
        self.id, self.geheim = QLineEdit(), QLineEdit()
        self.id.setPlaceholderText(txt("leer = die eingebaute von rclone"))
        self.geheim.setEchoMode(QLineEdit.EchoMode.Password)
        f.addRow(txt("Client-ID:"), self.id)
        f.addRow(txt("Clientschlüssel:"), self.geheim)
        self.knopf = QPushButton(txt("Im Browser anmelden ..."))
        self.knopf.clicked.connect(self.anmelden)
        f.addRow("", self.knopf)
        self.hilfe = text(CLIENT_HILFE, True)
        self.stand = text("")
        v.addWidget(self.stand)
        v.addWidget(self.hilfe)
        self.ordner = QLineEdit("restic-archiv")
        f.addRow(txt("Ordner in der Cloud:"), self.ordner)
        self.wahl.currentIndexChanged.connect(self._zeigen)
        self.ordner.textChanged.connect(geaendert)
        self._zeigen()

    def _zeigen(self, *_):
        neu = not self.wahl.currentData()
        for w in (self.id, self.geheim, self.knopf):
            self.f.setRowVisible(w, neu)
        self.hilfe.setVisible(neu)
        self.stand.setText(txt("Es wird eine Kopie des Zugangs gemacht. Eine neue Anmeldung bei Google ist nicht nötig.") if not neu else
                           txt("Der neue Zugang sieht nur, was er selbst angelegt hat, nicht den Rest deines Google Drive."))
        self.geaendert()

    def anmelden(self):
        if self.lauf:       # noch einmal gedrückt: abbrechen
            self.lauf.terminate()
            return
        self.ordner_tmp = tempfile.mkdtemp(prefix="sicherung-")
        datei = os.path.join(self.ordner_tmp, "rclone.conf")
        self.stand.setText(txt("Der Browser öffnet sich. Bitte dort anmelden und zustimmen ..."))
        self.knopf.setText(txt("Anmeldung abbrechen"))

        def fertig(rc, aus):
            self.lauf = None
            self.knopf.setText(txt("Im Browser anmelden ..."))
            try:
                if rc:
                    raise OSError(aus.strip()[-400:])
                with open(datei, encoding="utf-8") as f:
                    self.neu_text = f.read()
                self.stand.setText(txt("✅ Angemeldet."))
            except OSError as x:
                self.neu_text = ""
                self.stand.setText(txt("Die Anmeldung hat nicht geklappt. {0}").format(x))
            shutil.rmtree(self.ordner_tmp, ignore_errors=True)
            self.geaendert()
        self.lauf = starten(self, ["rclone-anmelden", datei], fertig, f"{self.id.text().strip()}\n{self.geheim.text().strip()}\n")

    def fehlt(self):
        if not shutil.which("rclone"):
            return txt("Dafür fehlt das Programm rclone. Im Terminal installieren, zum Beispiel mit: sudo apt install rclone")
        if not self.wahl.currentData() and not self.neu_text:
            return txt("Bitte zuerst im Browser anmelden.")
        if not re.fullmatch(r"[\w./ -]+", self.ordner.text(), re.A):
            return txt("Bitte einen einfachen Ordnernamen eingeben.")
        return ""

    @staticmethod
    def blatt():
        return txt("Cloud: Google Drive, Ordner restic-archiv. Konto: ______________________________")

    def plan(self):
        """(Teil des Plans, CLOUD_ARCHIV)"""
        n = self.wahl.currentData() or "google"
        t = self.neu_text
        if self.wahl.currentData():
            p = subprocess.run(["rclone", "config", "show", n], capture_output=True, text=True, check=False, stdin=subprocess.DEVNULL)
            t = "" if p.returncode else p.stdout      # halb gelesen wäre er unbrauchbar
        return {"rclone": {"name": n, "text": t}}, f"rclone:{n}:{self.ordner.text().strip()}"


class KleinerDialog(QDialog):
    """Ein Bedienteil mit Speichern und Abbrechen, schickt am Ende einen Plan."""

    def __init__(self, eltern, titel, knopf):
        super().__init__(eltern)
        self.setWindowTitle(titel)
        self.setMinimumWidth(680)
        self.v = QVBoxLayout(self)
        self.meldung = text("")
        k = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.ok = k.button(QDialogButtonBox.StandardButton.Ok)
        self.ok.setText(knopf)
        k.button(QDialogButtonBox.StandardButton.Cancel).setText(txt("Abbrechen"))
        k.accepted.connect(self.los)
        k.rejected.connect(self.reject)
        self.fuss = k

    def fertigbauen(self):
        self.v.addWidget(self.meldung)
        self.v.addWidget(self.fuss)
        self.pruefen()

    def pruefen(self, *_):
        if self.v.indexOf(self.fuss) >= 0:
            self.meldung.setText(self.fehlt())
            self.ok.setEnabled(not self.fehlt())

    def los(self):
        self.setEnabled(False)
        self.meldung.setText(txt("Bitte dein Linux-Passwort eingeben, wenn danach gefragt wird ..."))

        def fertig(rc, aus):
            self.setEnabled(True)
            if rc:
                self.pruefen()
                QMessageBox.warning(self, txt("Hat nicht geklappt"), aus.strip()[-800:] or txt("Abgebrochen."))
            else:
                self.accept()
        starten(self, ["assistent"], fertig, json.dumps(self.plan()))


class InternNeu(KleinerDialog):
    def __init__(self, eltern, quellen, namen, vergeben):
        super().__init__(eltern, txt("Interne Platte einrichten"), txt("Einrichten"))
        self.namen = namen
        self.v.addWidget(text(
            txt("Jeden Tag ein Stand auf eine Platte in diesem Rechner. Frühere Fassungen deiner Dateien bleiben erhalten, wie bei einer "
            "Zeitmaschine. Das ist mehr als eine Spiegelung, die auch jeden Fehler mitmacht. Außerdem wird jeden Tag mit dem Vortag "
            "verglichen und bei Spuren eines Trojaners gewarnt.<br><b>Ersetzt keine externe Platte und keine Cloud:</b> Bei Diebstahl, "
            "Brand oder Defekt des Rechners ist auch die interne Platte weg.")))
        self.wahl = PlattenWahl(True, self.pruefen)
        self.v.addWidget(self.wahl)
        self.haken = {}
        self.v.addWidget(text(txt("Was kommt darauf?")))
        for n, pfad in quellen:
            h = self.haken[n] = QCheckBox(f"{n}   ({pfad})")
            h.setChecked(n == "home")
            h.toggled.connect(self.pruefen)
            self.v.addWidget(h)
        self.wahl.suchen(vergeben)
        self.fertigbauen()

    def _quellen(self):
        return [n for n, h in self.haken.items() if h.isChecked()]

    def fehlt(self):
        return self.wahl.fehlt(self.namen) or ("" if self._quellen() else txt("Bitte mindestens eine Quelle ankreuzen."))

    def plan(self):
        return {"intern": self.wahl.plan(self._quellen())}


class SftpZugang(QWidget):
    """Storage Box von Hetzner oder eigener Server: Server erkennen, den Rest macht verwalten.sh."""

    def __init__(self, geaendert, bisher=()):
        super().__init__()
        self.geaendert, self.hetzner, self.finger, self.lauf = geaendert, None, "", None
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        self.f = f = QFormLayout()
        v.addLayout(f)
        self.benutzer, self.host, self.port = QLineEdit(), QLineEdit(), QSpinBox()
        self.port.setRange(1, 65535)
        self.passwort = QLineEdit()
        self.passwort.setEchoMode(QLineEdit.EchoMode.Password)
        self.passwort.setPlaceholderText(txt("leer = der Schlüssel der Sicherung ist dort schon hinterlegt"))
        self.ordner = QLineEdit("restic-archiv")
        self.knopf = QPushButton(txt("Server prüfen"))
        self.knopf.clicked.connect(self.pruefen)
        self.wort_text = text("")
        for t, w in ((txt("Benutzer:"), self.benutzer), (txt("Server:"), self.host), (txt("Port:"), self.port),
                     (self.wort_text, self.passwort), (txt("Ordner in der Cloud:"), self.ordner), ("", self.knopf)):
            f.addRow(t, w)
        self.stand = text("")
        self.stimmt = QCheckBox(txt("Ich habe den Fingerabdruck verglichen, er stimmt"))
        self.stimmt.hide()
        self.hilfe = text("", True)
        for w in (self.stand, self.stimmt, self.hilfe):
            v.addWidget(w)
        self.setze(not bisher or plan_werkzeug.ist_hetzner(bisher[1]))
        if bisher:
            self.benutzer.setText(bisher[0])
            self.host.setText(bisher[1])
            self.port.setValue(int(bisher[2] or 22))
        self.benutzer.textChanged.connect(self._benutzer)
        self.host.textChanged.connect(self._neu)
        self.port.valueChanged.connect(self._neu)
        self.ordner.textChanged.connect(geaendert)
        self.stimmt.toggled.connect(geaendert)

    def setze(self, hetzner):
        """Hetzner (Adresse und Port ergeben sich) oder eigener Server"""
        if hetzner == self.hetzner:
            return
        self.hetzner = hetzner
        self.port.setValue(23 if hetzner else 22)
        self.benutzer.setPlaceholderText("u123456" if hetzner else "")
        self.host.setPlaceholderText("u123456" + plan_werkzeug.HETZNER if hetzner else "")
        self.wort_text.setText(txt("Passwort der Storage Box:") if hetzner else txt("Passwort auf dem Server:"))
        self.hilfe.setText((txt("In der Hetzner-Konsole müssen für die Storage Box SSH und die externe Erreichbarkeit eingeschaltet sein. ") if hetzner else "") +
                           txt("Das Passwort wird einmal gebraucht, um den Schlüssel der Sicherung dort zu hinterlegen, und nicht gespeichert."))
        self.host.clear()
        self._benutzer()

    def _benutzer(self, *_):
        if self.hetzner:
            n = self.benutzer.text().strip()
            self.host.setText(n + plan_werkzeug.HETZNER if n else "")
        self.geaendert()

    def _neu(self, *_):
        """Andere Adresse: Was über den Server bekannt war, gilt nicht mehr"""
        self.finger = ""
        self.stand.setText("")
        self.stimmt.setChecked(False)
        self.stimmt.hide()
        self.geaendert()

    def _wer(self):
        return self.host.text().strip(), self.benutzer.text().strip(), str(self.port.value())

    def pruefen(self):
        host, benutzer, port = self._wer()
        if plan_werkzeug.sftp_fehlt(host, benutzer):
            self.stand.setText(plan_werkzeug.sftp_fehlt(host, benutzer))
            return
        self._neu()
        self.knopf.setEnabled(False)
        self.stand.setText(txt("Frage den Server ..."))

        def fertig(rc, aus):
            self.knopf.setEnabled(True)
            if (host, port) != (self._wer()[0], self._wer()[2]):       # inzwischen geändert
                self._neu()
                return
            m = re.search(r"SHA256:\S+", aus)
            if rc or not m:
                self.stand.setText("❌ " + (aus.strip()[-400:] or txt("Der Server antwortet nicht.")))
            else:
                self.finger = m[0]
                if plan_werkzeug.sftp_bekannt(host, self.finger):
                    self.stand.setText(txt("✅ Der Server ist eine echte Storage Box von Hetzner."))
                else:
                    self.stand.setText((txt("⚠️ Das ist NICHT der Fingerabdruck, den Hetzner veröffentlicht. Bitte nur weitermachen, wenn er in Hetzners Anleitung steht.") + "\n"
                                        if plan_werkzeug.ist_hetzner(host) else "") +
                                       txt("Der Server meldet sich mit dem Fingerabdruck\n{0}\nVergleiche ihn mit dem, den dein Anbieter nennt oder der auf dem "
                                           "Server angezeigt wird.").format(self.finger))
                    self.stimmt.show()
            self.geaendert()
        starten(self, ["sftp-finger", host, port], fertig)

    def fehlt(self):
        host, benutzer, _ = self._wer()
        if plan_werkzeug.sftp_fehlt(host, benutzer):
            return plan_werkzeug.sftp_fehlt(host, benutzer)
        if not re.fullmatch(r"[\w./-]+", self.ordner.text().strip(), re.A):
            return txt("Bitte einen einfachen Ordnernamen ohne Leerzeichen eingeben.")
        if not self.finger:
            return txt("Bitte zuerst „Server prüfen“ anklicken.")
        if not plan_werkzeug.sftp_bekannt(host, self.finger) and not self.stimmt.isChecked():
            return txt("Bitte den Fingerabdruck vergleichen und bestätigen.")
        return ""

    def blatt(self):
        host, benutzer, port = self._wer()
        return txt("Cloud: {0}@{1}, Port {2}, Ordner {3}").format(benutzer, host, port, self.ordner.text().strip())

    def plan(self):
        """(Teil des Plans, CLOUD_ARCHIV)"""
        host, benutzer, port = self._wer()
        return ({"sftp": {"host": host, "benutzer": benutzer, "port": port, "finger": self.finger, "passwort": self.passwort.text()}},
                "sftp:storagebox:" + self.ordner.text().strip())


class SftpDialog(KleinerDialog):
    """Nur der Zugang. Der Ordner steht in den Einstellungen daneben."""

    def __init__(self, eltern, bisher):
        super().__init__(eltern, txt("Zugang zum Speicher einrichten"), txt("Übernehmen"))
        self.art = QComboBox()
        for t in (txt("Hetzner Storage Box"), txt("Eigener Server (SFTP)")):
            self.art.addItem(t)
        self.zugang = SftpZugang(self.pruefen, bisher)
        self.zugang.f.setRowVisible(self.zugang.ordner, False)
        self.art.setCurrentIndex(0 if self.zugang.hetzner else 1)
        self.art.currentIndexChanged.connect(lambda i: self.zugang.setze(i == 0))
        self.v.addWidget(self.art)
        self.v.addWidget(self.zugang)
        self.fertigbauen()

    def fehlt(self):
        return self.zugang.fehlt()

    def plan(self):
        return self.zugang.plan()[0]


class RcloneZugang(KleinerDialog):
    def __init__(self, eltern):
        super().__init__(eltern, txt("Google Drive einrichten"), txt("Übernehmen"))
        self.zugang = GoogleZugang(self.pruefen)
        self.v.addWidget(self.zugang)
        self.fertigbauen()

    def fehlt(self):
        return self.zugang.fehlt()

    def plan(self):
        teil, ziel = self.zugang.plan()
        return {**teil, "einstellen": {"conf": {"CLOUD_ARCHIV": ziel}, "zeitplan": {"CLOUD": "ja"}}}


# --- Der Assistent -------------------------------------------------------------------------------------
class Seite(QWizardPage):
    def __init__(self, a, titel, unter=""):
        super().__init__()
        self.a = a
        self.setTitle(titel)
        if unter:
            self.setSubTitle(unter)
        self.v = QVBoxLayout(self)
        self.warum = text("")

    def geaendert(self, *_):
        self.warum.setText(self.fehlt())
        self.completeChanged.emit()

    def fehlt(self):
        return ""

    def isComplete(self):
        return not self.fehlt()


class Was(Seite):
    def __init__(self, a):
        super().__init__(a, txt("Was sichern?"), txt("Dein Home-Ordner ist immer dabei: Dokumente, Bilder und die Einstellungen deiner Programme. "
                         "Systemeinstellungen und die Liste deiner Programme kommen von selbst mit."))
        self.v.addWidget(text(txt("Weitere Ordner außerhalb davon, zum Beispiel auf einem zweiten Laufwerk:")))
        self.liste = QListWidget()
        self.v.addWidget(self.liste)
        z = QHBoxLayout()
        for t, was in ((txt("Ordner hinzufügen ..."), self.dazu), (txt("Entfernen"), lambda: self.liste.takeItem(self.liste.currentRow()))):
            k = QPushButton(t)
            k.clicked.connect(lambda _, w=was: w())
            z.addWidget(k)
        z.addStretch()
        self.v.addLayout(z)
        anders = etappen.abgetrennt(HEIM)
        if anders:
            self.v.addWidget(text(txt("⚠️ Diese Ordner in deinem Home sind eigene Laufwerke oder abgetrennte Bereiche (Btrfs-Unterlaufwerke). Sie werden nur gesichert, wenn du sie hier hinzufügst: {0}").format(", ".join(anders))))
            k = QPushButton(txt("Alle davon hinzufügen"))
            k.clicked.connect(lambda: [self.dazu(p) for p in anders if p not in {q["pfad"] for q in self.ordner()}])
            self.v.addWidget(k, alignment=Qt.AlignmentFlag.AlignLeft)
        self.benutzer = {}
        offen = [b for b in weitere_benutzer.liste() if b["lage"] == "offen"]
        if offen:
            self.v.addWidget(text(txt("Andere Benutzer dieses Rechners. Wer das restic-Passwort kennt, kann alle gesicherten Dateien lesen, auch die der "
                                      "anderen. Sprich es am besten vorher ab. Wen du nicht ankreuzt, dessen Dateien werden nicht gesichert:")))
        for b in offen:
            h = self.benutzer[b["name"]] = QCheckBox(txt("{0} mitsichern").format(f"{b['voll']} ({b['name']})" if b["voll"] else b["name"]))
            self.v.addWidget(h)

    def dazu(self, pfad=None):
        pfad = pfad or QFileDialog.getExistingDirectory(self, txt("Welcher Ordner soll gesichert werden?"), "/mnt" if os.path.isdir("/mnt") else HEIM)
        if not pfad:
            return
        pfad = os.path.realpath(pfad)
        if (pfad + "/").startswith(HEIM + "/") and os.stat(pfad).st_dev == os.stat(HEIM).st_dev:      # sonst ein eigenes Laufwerk, das nicht von selbst mitkommt
            QMessageBox.information(self, txt("Schon dabei"), txt("Dieser Ordner liegt in deinem Home und wird ohnehin gesichert."))
            return
        um = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"})
        basis = re.sub(r"[^A-Za-z0-9]", "", os.path.basename(pfad).translate(um)) or txt("Ordner")
        vergeben = BELEGT | {n for n, _ in self.a.vorhanden} | {q["name"] for q in self.ordner()}
        name, i = basis, 2
        while name in vergeben:
            name, i = f"{basis}{i}", i + 1
        e = QListWidgetItem(f"{name}   ({pfad})")
        e.setData(Qt.ItemDataRole.UserRole, {"name": name, "pfad": pfad})
        self.liste.addItem(e)

    def ordner(self):
        return [self.liste.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.liste.count())]


class Wohin(Seite):
    def __init__(self, a):
        super().__init__(a, txt("Wohin sichern?"), txt("Eins genügt, zwei verschiedene sind am sichersten. Alles davon lässt sich später "
                         "hinzufügen oder wieder entfernen."))
        self.haken = {}
        for k, t, u in (
                ("extern", txt("Externe Platte"), txt("Eine USB-Platte, die du ab und zu ansteckst. Schützt auch bei Defekt und Diebstahl des Rechners "
                                             "und vor Trojanern, wenn sie danach wieder abgezogen wird.")),
                ("cloud", txt("Cloud"), txt("Zum Beispiel Google Drive oder eine Hetzner Storage Box. Läuft von selbst und schützt auch bei Brand und Diebstahl. Alles wird vorher auf "
                                   "diesem Rechner verschlüsselt.")),
                ("intern", txt("Interne Platte"), txt("Eine zweite Platte in diesem Rechner. Jeden Tag ein Stand, wie eine Zeitmaschine, und täglich eine "
                                             "Warnung vor Trojanern. Nur zusammen mit einem der beiden anderen richtig sicher."))):
            h = self.haken[k] = QCheckBox(t)
            h.setStyleSheet("font-weight:600")
            h.toggled.connect(self.geaendert)
            self.v.addWidget(h)
            self.v.addWidget(text(u, True))
        self.haken["extern"].setChecked(True)
        self.v.addStretch()
        self.v.addWidget(self.warum)

    def fehlt(self):
        return "" if any(h.isChecked() for h in self.haken.values()) or self.a.hat_ziel else txt("Bitte mindestens ein Ziel ankreuzen.")


class Platte(Seite):
    def __init__(self, a, intern):
        super().__init__(a, txt("Interne Platte") if intern else txt("Externe Platte"),
                         txt("Welche Platte in diesem Rechner?") if intern else txt("Bitte die Platte jetzt einstecken und auswählen."))
        self.intern = intern
        self.wahl = PlattenWahl(intern, self.geaendert)
        self.v.addWidget(self.wahl)
        self.v.addWidget(self.warum)

    def initializePage(self):
        andere = None
        if self.intern and self.a.will("extern"):
            d = self.a.s_extern.wahl.daten()
            andere = d[1] if d else None
        self.wahl.suchen(self.a.vergeben, andere)
        self.geaendert()

    def fehlt(self):
        namen = {n for n, _ in self.a.quellen()} | self.a.platten
        if self.intern and self.a.will("extern"):
            namen.add(self.a.s_extern.wahl.name.text())
        return self.wahl.fehlt(namen)


class Cloud(Seite):
    def __init__(self, a):
        super().__init__(a, txt("Cloud"), txt("Der Anbieter sieht nur verschlüsselte Daten."))
        self.anbieter = QComboBox()
        for t in (txt("Google Drive"), txt("Hetzner Storage Box"), txt("Eigener Server (SFTP)"), txt("S3-Speicher oder Backblaze B2")):
            self.anbieter.addItem(t)
        z = QFormLayout()
        z.addRow(txt("Anbieter:"), self.anbieter)
        self.v.addLayout(z)
        self.google, self.sftp = GoogleZugang(self.geaendert), SftpZugang(self.geaendert)
        self.v.addWidget(self.google)
        self.v.addWidget(self.sftp)
        self.sftp.hide()
        self.anbieter.currentIndexChanged.connect(self._anbieter)
        self.v.addWidget(text(txt("Was hochladen? Genauer geht es später unter „Einstellungen“, „Cloud-Auswahl“."), True))
        self.auswahl = QRadioButton(txt("Dokumente, Bilder und Schreibtisch"))
        self.alles = QRadioButton(txt("das ganze Home (kann lange dauern und viel Platz brauchen)"))
        self.auswahl.setChecked(True)
        g = QButtonGroup(self)
        for w in (self.auswahl, self.alles):
            g.addButton(w)
            self.v.addWidget(w)
        self.akku = QCheckBox(txt("auch im Akkubetrieb hochladen"))
        self.akku.setVisible(a.akku)
        self.getaktet = QCheckBox(txt("auch in getakteten Netzen hochladen, zum Beispiel über das Handy"))
        self.getaktet.setChecked(not a.akku)
        self.v.addWidget(self.akku)
        self.v.addWidget(self.getaktet)
        self.v.addWidget(self.warum)
        self.geaendert()

    def fehlt(self):
        if not hasattr(self, "sftp"):
            return "…"
        if self.anbieter.currentIndex() == 3:
            return txt("Bitte hier zurück, ohne Cloud weiter, und danach unter „Einstellungen“, „Cloud“ einrichten.")
        return self.zugang().fehlt()

    def zugang(self):
        return self.sftp if self.anbieter.currentIndex() else self.google

    def _anbieter(self, i):
        self.google.setVisible(i == 0)
        self.sftp.setVisible(i in (1, 2))
        if i in (1, 2):
            self.sftp.setze(i == 1)
        self.geaendert()


class Wann(Seite):
    def __init__(self, a):
        super().__init__(a, txt("Wann sichern?"))
        z = QHBoxLayout()
        self.zeit = QTimeEdit(QTime(12, 0) if a.akku else QTime(5, 0))
        self.zeit.setDisplayFormat("HH:mm")
        z.addWidget(QLabel(txt("Jeden Tag um")))
        z.addWidget(self.zeit)
        z.addWidget(QLabel(txt("Uhr")))
        z.addStretch()
        self.v.addLayout(z)
        self.v.addWidget(text(txt("War der Rechner da aus oder im Standby, wird die Sicherung nachgeholt, sobald er wieder läuft. Auch eine "
                              "unterbrochene Sicherung geht von selbst weiter.")))
        self.einstecken = QCheckBox(txt("eine externe Platte beim Einstecken sofort sichern"))
        self.einstecken.setChecked(True)
        self.v.addWidget(self.einstecken)
        self.wecken = QCheckBox(txt("nachts dafür aus dem Standby aufwachen und danach wieder schlafen"))
        self.wecken.setVisible(not a.akku)
        self.v.addWidget(self.wecken)
        if a.akku:
            self.v.addWidget(text(txt("Dein Gerät hat einen Akku. Es wird deshalb nicht zum Sichern geweckt, es könnte ja in der Tasche stecken."), True))
        self.v.addStretch()


def blatt_drucken(eltern, passwort, ziele):
    """Notfallblatt über den Druckdialog. Eine PDF-Datei gibt es nur, wenn man sie dort selbst wählt."""
    try:
        from PyQt6.QtGui import QTextDocument
        from PyQt6.QtPrintSupport import QPrintDialog, QPrinter
    except ImportError:
        QMessageBox.warning(eltern, txt("Drucken"), txt("Drucken geht auf diesem System nicht. Bitte schreib das Passwort ab."))
        return False
    drucker = QPrinter(QPrinter.PrinterMode.HighResolution)
    drucker.setDocName(txt("Notfallblatt"))
    d = QPrintDialog(drucker, eltern)
    d.setWindowTitle(txt("Notfallblatt drucken"))
    d.setOption(QPrintDialog.PrintDialogOption.PrintToFile, True)        # sonst ginge es ohne Drucker gar nicht
    if d.exec() != QPrintDialog.DialogCode.Accepted:
        return False
    t = QTextDocument()
    t.setHtml(pw.blatt_html(passwort, ziele))
    t.print(drucker)
    if drucker.printerState() == QPrinter.PrinterState.Error:
        QMessageBox.warning(eltern, txt("Drucken"), txt("Das hat nicht geklappt. Bitte schreib das Passwort ab."))
        return False
    datei = drucker.outputFileName()
    if datei and os.path.exists(datei):
        os.chmod(datei, 0o600)
        QMessageBox.information(eltern, txt("Notfallblatt"), txt("Gespeichert: {0}\n\nIn dieser Datei steht dein Passwort lesbar. Druck sie aus oder leg sie auf "
                                                            "einen USB-Stick, und lösche sie danach von diesem Rechner. Sie hilft dir nicht, wenn der "
                                                            "Rechner kaputt ist.").format(datei))
    return True


class Passwort(Seite):
    def __init__(self, a):
        super().__init__(a, txt("Passwort für die Sicherungen"))
        self.v.addWidget(text(txt("<b>Ohne dieses Passwort sind alle Sicherungen verloren.</b> Niemand kann es zurücksetzen. Schreib es auf und bewahre "
                              "es <b>außerhalb dieses Rechners</b> auf, zum Beispiel bei deinen wichtigen Papieren. Im Alltag brauchst du es nicht.")))
        z = QHBoxLayout()
        self.vorschlag_k = QPushButton(txt("Sicheres Passwort vorschlagen"))
        self.vorschlag_k.clicked.connect(self.vorschlagen)
        self.drucken_k = QPushButton(txt("Notfallblatt drucken ..."))
        self.drucken_k.setToolTip(pw.DRUCK_HINWEIS)
        self.drucken_k.clicked.connect(lambda: blatt_drucken(self, self.eins.text(), self.a.ziele()))
        z.addWidget(self.vorschlag_k)
        z.addWidget(self.drucken_k)
        z.addStretch()
        self.v.addLayout(z)
        self.gross = QLabel()
        self.gross.setWordWrap(True)
        self.gross.setStyleSheet("font-family:monospace; font-size:17pt; padding:8px")
        self.gross.hide()
        self.v.addWidget(self.gross)
        self.tipp = text(txt("Schreib es ab oder drucke es aus. Tippe es dann unten <b>vom Zettel</b> ein, so fällt ein Schreibfehler sofort auf. "
                         "Beim Tippen verschwindet es hier. ") + pw.DRUCK_HINWEIS, True)
        self.tipp.hide()
        self.v.addWidget(self.tipp)
        f = QFormLayout()
        self.v.addLayout(f)
        self.eins, self.zwei = QLineEdit(), QLineEdit()
        for w, t in ((self.eins, txt("Passwort:")), (self.zwei, txt("Wiederholen:"))):
            w.setEchoMode(QLineEdit.EchoMode.Password)
            w.textChanged.connect(self.geaendert)
            f.addRow(t, w)
        zeigen = QCheckBox(txt("anzeigen"))
        zeigen.toggled.connect(lambda an: [w.setEchoMode(QLineEdit.EchoMode.Normal if an else QLineEdit.EchoMode.Password) for w in (self.eins, self.zwei)])
        f.addRow("", zeigen)
        self.notiert = QCheckBox(txt("Ich habe es außerhalb dieses Rechners notiert"))
        self.notiert.toggled.connect(self.geaendert)
        self.v.addWidget(self.notiert)
        self.v.addStretch()
        self.v.addWidget(self.warum)
        self.vorgeschlagen = ""
        self.eins.textChanged.connect(self.zeigen)
        self.zwei.textChanged.connect(self.zeigen)
        self.zeigen()

    def vorschlagen(self):
        self.vorgeschlagen = pw.vorschlag()
        self.zwei.clear()
        self.notiert.setChecked(False)
        self.eins.setText(self.vorgeschlagen)
        self.gross.setText(self.vorgeschlagen)
        self.zeigen()

    def zeigen(self, *_):
        neu = bool(self.vorgeschlagen) and self.eins.text() == self.vorgeschlagen
        self.gross.setVisible(neu and not self.zwei.text())      # wer abtippt, soll vom Zettel lesen
        self.tipp.setVisible(neu)
        self.drucken_k.setEnabled(len(self.eins.text()) >= 8)

    def fehlt(self):
        if len(self.eins.text()) < 8:
            return txt("Bitte mindestens acht Zeichen, besser vier zufällige Wörter.")
        if self.eins.text() != self.zwei.text():
            return txt("Die beiden Eingaben sind nicht gleich.")
        return "" if self.notiert.isChecked() else txt("Bitte notiere das Passwort zuerst.")


class Los(Seite):
    def __init__(self, a):
        super().__init__(a, txt("Zusammenfassung"), txt("Bis hierhin ist noch nichts geändert."))
        self.inhalt = text("")
        self.v.addWidget(self.inhalt)
        self.knopf = QPushButton(txt("Jetzt einrichten"))
        self.knopf.clicked.connect(self.los)
        self.v.addWidget(self.knopf, alignment=Qt.AlignmentFlag.AlignLeft)
        self.aus = QPlainTextEdit(readOnly=True)
        self.aus.hide()
        self.v.addWidget(self.aus)
        self.v.addStretch()
        self.v.addWidget(self.warum)
        self.fertig = False

    def initializePage(self):
        self.inhalt.setText("<ul>" + "".join(f"<li>{z}</li>" for z in self.a.zusammenfassung()) + "</ul>")

    def fehlt(self):
        return "" if getattr(self, "fertig", False) else txt("Mit „Jetzt einrichten“ geht es los. Dein Linux-Passwort wird einmal gebraucht.")

    def los(self):
        self.knopf.setEnabled(False)
        self.a.button(QWizard.WizardButton.BackButton).setEnabled(False)
        self.aus.clear()
        self.aus.show()

        def ende(rc, _):
            self.fertig = rc == 0
            self.knopf.setEnabled(rc != 0)
            self.a.button(QWizard.WizardButton.BackButton).setEnabled(rc != 0)
            if rc:
                self.aus.appendPlainText(txt("Hat nicht geklappt."))
                self.a.stand_lesen()       # was schon erledigt ist, beim nächsten Versuch auslassen
            elif self.a.will("extern") and not self.a.s_wann.einstecken.isChecked():
                starten(self, ["dienste", "aus"], lambda *_: None)
            self.geaendert()
            if self.fertig:
                self.a.eingerichtet = True
                self.a.next()
        starten(self, ["assistent"], ende, json.dumps(self.a.plan()), lambda t: self.aus.appendPlainText(t.strip("\n")))


class Probe(Seite):
    def __init__(self, a):
        super().__init__(a, txt("Eingerichtet. Jetzt ausprobieren?"),
                         txt("Eine Sicherung ist erst dann eine, wenn das Zurückholen geklappt hat. Beides geht hier gleich."))
        self.eins = QPushButton(txt("1. Jetzt zum ersten Mal sichern"))
        self.eins.clicked.connect(lambda: self.lauf([*self.a.erster_auftrag()], self.zwei, txt("Gesichert.")))
        self.zwei = QPushButton(txt("2. Probeweise zurückholen und vergleichen"))
        self.zwei.clicked.connect(lambda: self.lauf(["probe", self.a.erstes_ziel(), self.a.probe_ordner()], None, txt("Das Zurückholen klappt.")))
        self.zwei.setEnabled(False)
        self.v.addWidget(self.eins, alignment=Qt.AlignmentFlag.AlignLeft)
        self.v.addWidget(self.zwei, alignment=Qt.AlignmentFlag.AlignLeft)
        self.stand = text(txt("Das erste Mal dauert länger, je nach Datenmenge auch Stunden. Du kannst das Fenster schließen, die Sicherung läuft "
                          "weiter. In der Übersicht siehst du, wie weit sie ist."))
        self.v.addWidget(self.stand)
        self.aus = QPlainTextEdit(readOnly=True)
        self.v.addWidget(self.aus, 1)

    def lauf(self, args, danach, gut):
        self.eins.setEnabled(False)
        self.zwei.setEnabled(False)
        self.stand.setText(txt("Läuft ..."))

        def ende(rc, _):
            self.stand.setText(f"✅ {gut}" if rc == 0 else txt("❌ Das hat nicht geklappt. Bitte die Ausgabe ansehen."))
            self.eins.setEnabled(rc != 0)
            if danach and rc == 0:
                danach.setEnabled(True)
        starten(self, args, ende, "", lambda t: self.aus.appendPlainText(t.strip("\n")))


class Assistent(QWizard):
    """Was, wohin, Passwort, fertig."""
    WAS, WOHIN, EXTERN, INTERN, CLOUD, WANN, PASSWORT, LOS, PROBE = range(9)

    def __init__(self, eltern, status):
        super().__init__(eltern)
        self.setWindowTitle(txt("Restwell einrichten"))
        self.setWizardStyle(QWizard.WizardStyle.ModernStyle)
        self.setOption(QWizard.WizardOption.NoBackButtonOnLastPage)
        self.setOption(QWizard.WizardOption.NoCancelButtonOnLastPage)
        self.setMinimumSize(760, 650)
        for k, t in ((QWizard.WizardButton.NextButton, txt("Weiter")), (QWizard.WizardButton.BackButton, txt("Zurück")),
                     (QWizard.WizardButton.CancelButton, txt("Abbrechen")), (QWizard.WizardButton.FinishButton, txt("Fertig"))):
            self.setButtonText(k, t)
        self.akku = plan_werkzeug.hat_akku()
        self.eingerichtet = False
        self.uebernehmen(status)
        self.s_was, self.s_wohin = Was(self), Wohin(self)
        self.s_extern, self.s_intern = Platte(self, False), Platte(self, True)
        self.s_cloud, self.s_wann, self.s_passwort = Cloud(self), Wann(self), Passwort(self)
        self.s_los, self.s_probe = Los(self), Probe(self)
        for i, s in enumerate((self.s_was, self.s_wohin, self.s_extern, self.s_intern, self.s_cloud, self.s_wann, self.s_passwort, self.s_los, self.s_probe)):
            self.setPage(i, s)

    def uebernehmen(self, s):
        """Was es schon gibt (der Assistent lässt sich später noch einmal benutzen)"""
        s = s or {}
        self.vorhanden = [tuple(x[:2]) for x in s.get("moeglich") or [("home", HEIM)]]
        self.vergeben = {e["partuuid"].lower() for e in s.get("externe") or []}
        self.platten = {e["name"] for e in s.get("externe") or []}
        self.hat_intern = bool(s.get("intern"))
        if self.hat_intern:
            self.vergeben.add(s["intern"]["wo"].lower())
            self.platten.add(s["intern"]["name"])
        self.hat_ziel = bool(self.platten)
        self.hat_passwort = os.path.exists("/etc/sicherung/passwort")

    def stand_lesen(self):
        def fertig(rc, aus):
            try:
                self.uebernehmen(json.loads(aus[aus.index("{"):]))
            except ValueError:
                pass
        starten(self, ["status"], fertig)

    def will(self, was):
        return self.s_wohin.haken[was].isChecked()

    def nextId(self):
        reihe = [self.WAS, self.WOHIN, *([self.EXTERN] if self.will("extern") else []), *([self.INTERN] if self.will("intern") else []),
                 *([self.CLOUD] if self.will("cloud") else []), self.WANN, *([] if self.hat_passwort and not self.eingerichtet else [self.PASSWORT]),
                 self.LOS, self.PROBE]
        jetzt = self.currentId()
        i = reihe.index(jetzt) if jetzt in reihe else -1
        return reihe[i + 1] if i + 1 < len(reihe) else -1

    def ziele(self):
        """Wo die Archive liegen werden, fürs Notfallblatt"""
        z = []
        if self.will("extern"):
            z.append(txt("Externe Platte „{0}“, Ordner restic-archiv").format(self.s_extern.wahl.name.text()))
        if self.will("intern"):
            z.append(txt("Interne Platte „{0}“ in diesem Rechner, Ordner restic-archiv").format(self.s_intern.wahl.name.text()))
        if self.will("cloud"):
            z.append(self.s_cloud.zugang().blatt())
        return z

    def quellen(self):
        neu = [(q["name"], q["pfad"]) for q in self.s_was.ordner()]
        return self.vorhanden + [q for q in neu if q[0] not in {n for n, _ in self.vorhanden}]

    def plan(self):
        namen = [n for n, _ in self.quellen()]
        schon = {n for n, _ in self.vorhanden}
        p = {"quellen": [q for q in self.s_was.ordner() if q["name"] not in schon]}
        if not self.hat_passwort:
            p["passwort"] = self.s_passwort.eins.text()
        if self.will("extern") and self.s_extern.wahl.name.text() not in self.platten:
            p["extern"] = self.s_extern.wahl.plan(namen)
        if self.will("intern") and self.s_intern.wahl.name.text() not in self.platten:
            innen = self.s_intern.wahl.plan(namen)
            # eine Quelle, die selbst auf der Sicherungsplatte liegt, dort nicht noch einmal ablegen
            innen["quellen"] = [n for n, pfad in self.quellen() if not innen["wo"].startswith("/") or not (pfad + "/").startswith(innen["wo"] + "/")]
            p["intern"] = innen
        conf, listen = {}, {}
        zeitplan = {"TAEGLICH": "ja", "ZEIT": self.s_wann.zeit.time().toString("HH:mm"),
                    "WECKEN": "ja" if self.s_wann.wecken.isChecked() and not self.akku else "nein"}
        if self.will("cloud"):
            teil, conf["CLOUD_ARCHIV"] = self.s_cloud.zugang().plan()
            p.update(teil)
            zeitplan["CLOUD"], zeitplan["CLOUDZEIT"] = "ja", self.s_wann.zeit.time().addSecs(600).toString("HH:mm")
            conf["CLOUD_GETAKTET"] = "ja" if self.s_cloud.getaktet.isChecked() else "nein"
            if self.akku:
                conf["CLOUD_AKKU"] = "ja" if self.s_cloud.akku.isChecked() else "nein"
            if self.s_cloud.alles.isChecked():
                listen["cloud.txt"] = HEIM + "\n"
        p["einstellen"] = {"conf": conf, "zeitplan": zeitplan, "listen": listen}
        for k, an in (("benutzer", True), ("ohne_benutzer", False)):
            namen = [n for n, h in self.s_was.benutzer.items() if h.isChecked() == an]
            if namen:
                p[k] = namen
        return p

    def zusammenfassung(self):
        z = [txt("Gesichert werden: ") + ", ".join(pfad for _, pfad in self.quellen())]
        for k, t in ((True, txt("Mitgesichert werden auch die Dateien von: ")), (False, txt("Nicht gesichert werden die Dateien von: "))):
            namen = [n for n, h in self.s_was.benutzer.items() if h.isChecked() == k]
            if namen:
                z.append(t + ", ".join(namen))
        for k, s, t in (("extern", self.s_extern, txt("Externe Platte")), ("intern", self.s_intern, txt("Interne Platte"))):
            if self.will(k):
                art, wo, d = s.wahl.daten()
                z.append(txt("{0} „{1}“: ").format(t, s.wahl.name.text()) + (txt("<b>{0}, Nr. {1}, wird jetzt formatiert, alles darauf geht verloren</b>").format(d['name'], wo) if art == "neu" else
                         txt("auf der Systemplatte") if wo == "system" else d["name"] if d else wo))
        if self.will("cloud"):
            z.append(txt("Cloud: {0}, Ordner „{1}“, {2}").format(self.s_cloud.anbieter.currentText(), self.s_cloud.zugang().ordner.text(), txt("das ganze Home") if self.s_cloud.alles.isChecked() else txt("Dokumente, Bilder und Schreibtisch")))
        z.append(txt("Jeden Tag um {0} Uhr").format(self.s_wann.zeit.time().toString('HH:mm')))
        return z

    def erstes_ziel(self):
        return self.s_intern.wahl.name.text() if self.will("intern") else self.s_extern.wahl.name.text() if self.will("extern") else "cloud"

    def erster_auftrag(self):
        if self.will("intern"):
            return ["taeglich"]
        return ["extern", self.s_extern.wahl.name.text()] if self.will("extern") else ["cloud"]

    @staticmethod
    def probe_ordner():
        """Dokumente, falls vorhanden, sonst der erste sichtbare Ordner im Home"""
        for o in ("Dokumente", "Documents", *sorted(x for x in os.listdir(HEIM) if not x.startswith("."))):
            if os.path.isdir(os.path.join(HEIM, o)):
                return os.path.join(HEIM, o)
        return HEIM
