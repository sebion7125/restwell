#!/usr/bin/env python3
"""Einstellungen auf einen früheren Stand zurückdrehen.
Fünf Grundsätze: genau der gesicherte Zustand, der vorherige bleibt unverändert aufbewahrt, nie still mischen, Abweichungen vorher zeigen,
nichts Beiseitegelegtes ungefragt löschen.

Geholt wird im laufenden Betrieb, ausgetauscht erst beim nächsten Start vor der Anmeldung. Sonst überschriebe der laufende Desktop alles
gleich wieder. Jedes Zurückdrehen hat einen eigenen Ordner in der Ablage. Sie liegt auf demselben Dateisystem und gehört root, damit kein
Programm hineinkommt. Der Austausch läuft trotzdem mit den Rechten des Benutzers: root öffnet ihm nur diesen einen Ordner als
Arbeitsverzeichnis. Darin:
  plan.json       welche Pfade
  neu/            der Zustand von damals. Nach dem Rückgängigmachen das, was zuletzt daraus geworden war
  alt/            der Zustand von vor dem Zurückdrehen
  spaeter/        was während eines gescheiterten Austauschs im Weg war
  inhalt-neu.json, inhalt-alt.json   was darin lag, als es eingesetzt wurde. Daran sieht man später, was sich geändert hat
  beginn.json     nur während eines Austauschs: Ziel, Richtung und was es vorher gab
  ergebnis.json   welcher Zustand gerade gilt

Jeder Schritt ist ein Umbenennen, das ganz oder gar nicht geschieht. Aus dem, was da ist, geht hervor, was schon erledigt ist. Deshalb darf
der Austausch an jeder Stelle abbrechen, auch durch Stromausfall: Noch einmal starten setzt ihn fort."""
import contextlib
import ctypes
import errno
import fcntl
import fnmatch
import hashlib
import json
import os
import pwd
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from sprache import txt     # noqa: E402


class Problem(Exception):
    pass


# --- Austausch ----------------------------------------------------------------------------------------
def ordner_sichern(pfad):
    fd = os.open(pfad, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def schreiben(pfad, text):
    """Ganz oder gar nicht, und wirklich auf der Platte"""
    fd = os.open(pfad + ".neu", os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(pfad + ".neu", pfad)
    ordner_sichern(os.path.dirname(pfad))


def lesen(pfad, vorgabe=None):
    try:
        with open(pfad, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return vorgabe


def ordner_oeffnen(pfad, anlegen=False):
    """Schritt für Schritt, ohne je einer Verknüpfung zu folgen: Auch wer genau jetzt einen Ordner austauscht, lenkt nichts um"""
    fd = os.open("/" if pfad.startswith("/") else ".", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for teil in pfad.split("/"):
            if teil in ("", "."):
                continue
            if anlegen:
                with contextlib.suppress(FileExistsError):
                    os.mkdir(teil, 0o700, dir_fd=fd)
                    os.fsync(fd)
            neu = os.open(teil, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = neu
        return fd
    except OSError as x:
        os.close(fd)
        if x.errno in (errno.ELOOP, errno.ENOTDIR):
            raise Problem(txt("{0} ist eine Verknüpfung auf einen anderen Ordner. Das lässt sich so nicht zurückdrehen.").format(pfad)) from x
        raise


def umbenennen(von, nach):
    """Überschreibt nie etwas, auch nichts, das erst in diesem Augenblick entsteht (renameat2 mit RENAME_NOREPLACE). Danach steht es auf der
    Platte. Kann das Dateisystem das nicht, geht es gar nicht. Ein Ersatz mit vorherigem Nachsehen wäre nicht sicher"""
    a = b = -1
    try:
        a, b = ordner_oeffnen(os.path.dirname(von)), ordner_oeffnen(os.path.dirname(nach))
        try:
            nr = ctypes.get_errno() if ctypes.CDLL(None, use_errno=True).renameat2(a, os.fsencode(os.path.basename(von)), b, os.fsencode(os.path.basename(nach)), 1) else 0
        except AttributeError:
            nr = errno.ENOSYS
        if nr in (errno.ENOSYS, errno.EINVAL):
            raise Problem(txt("Auf diesem Dateisystem lassen sich Einstellungen nicht sicher austauschen."))
        if nr == errno.EEXIST:
            raise Problem(txt("{0} hat sich während des Austauschs geändert.").format(nach))
        if nr:
            raise OSError(nr, os.strerror(nr), von)
        os.fsync(b)
        os.fsync(a)
    finally:
        for fd in a, b:
            if fd >= 0:
                os.close(fd)


def verschieben(von, nach):
    os.close(ordner_oeffnen(os.path.dirname(nach), anlegen=True))
    umbenennen(von, nach)


def kopieren(paare):
    """[(von, nach)] mit allem darunter. Immer eine echte Kopie, nie ein zweiter Name für dieselbe Datei"""
    ordner, offen = [], list(paare)
    while offen:
        von, nach = offen.pop()
        s = os.lstat(von)
        if stat.S_ISDIR(s.st_mode):
            os.makedirs(nach, 0o700, exist_ok=True)
            ordner.append((von, nach, s))
            offen += [(os.path.join(von, n), os.path.join(nach, n)) for n in os.listdir(von)]
            continue
        os.makedirs(os.path.dirname(nach), 0o700, exist_ok=True)
        if stat.S_ISREG(s.st_mode):
            with open(von, "rb") as a, open(nach, "xb") as b:
                try:
                    fcntl.ioctl(b.fileno(), 0x40049409, a.fileno())      # ohne zusätzlichen Platz, wo das Dateisystem es kann (FICLONE)
                except OSError:
                    shutil.copyfileobj(a, b, 1 << 20)
            eigenschaften(von, nach, s)
        elif stat.S_ISLNK(s.st_mode):
            os.symlink(os.readlink(von), nach)
            eigenschaften(von, nach, s)
        # Anderes (Sockets, Pipes) legen Programme beim Start selbst an
    for von, nach, s in reversed(ordner):      # Rechte und Zeiten erst, wenn der Inhalt drin ist
        eigenschaften(von, nach, s)


def loeschen(pfad):
    if os.path.isdir(pfad) and not os.path.islink(pfad):
        shutil.rmtree(pfad)
    elif os.path.lexists(pfad):
        os.unlink(pfad)


def inhalt(pfad):
    """{Pfad darunter: Kennzeichen}, für Dateien Größe und Zeit. Leer = gibt es nicht"""
    aus, offen = {}, [""]
    while offen:
        rel = offen.pop()
        p = os.path.join(pfad, rel) if rel else pfad
        try:
            s = os.lstat(p)
            if stat.S_ISDIR(s.st_mode):
                aus[rel] = ["o"]
                offen += [os.path.join(rel, n) for n in os.listdir(p)]
            elif stat.S_ISLNK(s.st_mode):
                aus[rel] = ["v", os.readlink(p)]
            elif stat.S_ISREG(s.st_mode):
                aus[rel] = ["d", s.st_size, s.st_mtime_ns]
        except OSError:
            continue
    return aus


def eigenschaften(von, nach, s):
    if os.geteuid() == 0:
        os.chown(nach, s.st_uid, s.st_gid, follow_symlinks=False)
    shutil.copystat(von, nach, follow_symlinks=False)
    # Die Zeit von vor dem Kopieren: Schrieb währenddessen jemand, unterscheidet sich die Kopie und wird später erneuert
    os.utime(nach, ns=(s.st_atime_ns, s.st_mtime_ns), follow_symlinks=False)


def pfad_gut(p):
    return isinstance(p, str) and p and not p.startswith("/") and "\0" not in p and not {"", ".", ".."} & set(p.split("/"))


ANDERE = {"vor": "zurueck", "zurueck": "vor"}


class Austausch:
    """Zwei Zustände, einer aktiv, einer in der Ablage. Ziel "vor" setzt neu ein und legt das Aktive nach alt, "zurueck" umgekehrt"""
    def __init__(self, ort):
        self.ort = ort
        plan = lesen(os.path.join(ort, "plan.json"))
        if not isinstance(plan, dict) or not os.path.isabs(plan.get("basis", "")) or not all(pfad_gut(p.get("pfad")) for p in plan["punkte"]):
            raise Problem(txt("Der Plan zum Zurückdrehen ist unlesbar."))
        self.basis, self.pfade, self.behalten = plan["basis"], [p["pfad"] for p in plan["punkte"]], [k for k in plan.get("behalten", []) if pfad_gut(k)]
        self.muss = {p["pfad"] for p in plan["punkte"] if p["neu"]}

    def wo(self, art, p):
        return os.path.join(self.basis if art == "jetzt" else os.path.join(self.ort, art), p)

    def datei(self, name):
        return os.path.join(self.ort, name)

    def stand(self):
        """vor = es gilt der Zustand von damals"""
        return (lesen(self.datei("ergebnis.json")) or {}).get("richtung", "zurueck")

    def beginn(self):
        b = lesen(self.datei("beginn.json"))
        if b is not None and "ziel" not in b:      # von Testversion 31, damals stand hier nur, was es vorher gab
            if os.path.exists(self.datei("ergebnis.json")):
                return None
            b = {"ziel": "vor", "hin": not os.path.exists(self.datei("richtung")), "jetzt": b, "hinein": {p: p in self.muss for p in self.pfade}, "grund": ""}
        if b and self.stand() == b["ziel"]:      # war schon fertig, nur nicht mehr aufgeräumt
            os.unlink(self.datei("beginn.json"))
            return None
        return b

    def hin(self, b):
        rein, raus = ("neu", "alt") if b["ziel"] == "vor" else ("alt", "neu")
        for p in self.pfade:
            jetzt, von, nach = (self.wo(a, p) for a in ("jetzt", rein, raus))
            offen = b["hinein"][p] and os.path.lexists(von)
            if b["jetzt"][p] and not os.path.lexists(nach):
                verschieben(jetzt, nach)
            if offen:
                verschieben(von, jetzt)

    def her(self, b):
        rein, raus = ("neu", "alt") if b["ziel"] == "vor" else ("alt", "neu")
        for p in reversed(self.pfade):
            jetzt, von, nach = (self.wo(a, p) for a in ("jetzt", rein, raus))
            if b["hinein"][p] and not os.path.lexists(von) and os.path.lexists(jetzt):
                verschieben(jetzt, von)
            if b["jetzt"][p] and os.path.lexists(nach):
                if os.path.lexists(jetzt):      # entstand erst währenddessen
                    weg, i = self.wo("spaeter", p), 2
                    while os.path.lexists(weg):
                        weg, i = f"{self.wo('spaeter', p)}.{i}", i + 1
                    verschieben(jetzt, weg)
                verschieben(nach, jetzt)

    def wege_pruefen(self):
        """Führt ein Ordner auf dem Weg woandershin, träfe der Austausch fremde Dateien, zum Beispiel Dokumente"""
        if os.path.realpath(self.basis) != self.basis:
            raise Problem(txt("{0} ist eine Verknüpfung auf einen anderen Ordner. Das lässt sich so nicht zurückdrehen.").format(self.basis))
        for p in self.pfade:
            for art in ("jetzt", "neu", "alt", "spaeter"):
                # In der Ablage auch neu, alt und spaeter selbst
                o, tiefe = os.path.dirname(self.wo(art, p)), p.count("/") + (art != "jetzt")
                for _ in range(tiefe):
                    if os.path.islink(o):
                        raise Problem(txt("{0} ist eine Verknüpfung auf einen anderen Ordner. Das lässt sich so nicht zurückdrehen.").format(o))
                    o = os.path.dirname(o)

    def auffrischen(self):
        """Was auf Wunsch heutig bleibt, kann sich seit dem Holen geändert haben. Beliebig oft wiederholbar"""
        for k in self.behalten:
            ist, soll = self.wo("neu", k), self.wo("jetzt", k)
            a, b = inhalt(ist), inhalt(soll)
            for x in sorted(x for x in a.keys() | b.keys() if a.get(x) != b.get(x)):
                z = os.path.join(ist, x) if x else ist
                loeschen(z)
                if x in b:
                    kopieren([(os.path.join(soll, x) if x else soll, z)])
        if self.behalten:
            merk = lesen(self.datei("inhalt-neu.json"), {})
            for p in {p for p in self.pfade for k in self.behalten if (k + "/").startswith(p + "/")}:
                merk[p] = inhalt(self.wo("neu", p))
            schreiben(self.datei("inhalt-neu.json"), json.dumps(merk))
            os.sync()

    def laufen(self, ziel):
        """Bringt den gewünschten Zustand oder setzt es fort. Leer = Ziel erreicht, sonst der Grund, und alles ist wie vorher"""
        b = self.beginn()
        if b is None:
            if self.stand() == ziel:
                return ""
            self.wege_pruefen()      # unmittelbar vorher, denn seit dem Holen kann sich das geändert haben
            rein, raus = ("neu", "alt") if ziel == "vor" else ("alt", "neu")
            if ziel == "vor" and not os.path.exists(self.datei("ergebnis.json")):
                for p in self.pfade:
                    if p in self.muss and not os.path.lexists(self.wo("neu", p)):
                        raise Problem(txt("Im Zwischenordner fehlt {0}. Es wurde nichts ausgetauscht.").format(p))
                self.auffrischen()
            for p in self.pfade:
                if os.path.lexists(self.wo(raus, p)):
                    raise Problem(txt("{0} hat sich während des Austauschs geändert.").format(self.wo(raus, p)))
            b = {"ziel": ziel, "hin": True, "grund": "", "jetzt": {p: os.path.lexists(self.wo("jetzt", p)) for p in self.pfade}, "hinein": {p: os.path.lexists(self.wo(rein, p)) for p in self.pfade}}
            schreiben(self.datei("beginn.json"), json.dumps(b))
        else:
            self.wege_pruefen()
        if b["hin"] and b["ziel"] == ziel:
            try:
                self.hin(b)
                self.fertig(ziel)
                return ""
            except (OSError, Problem) as x:
                b["grund"] = str(x)
        b["hin"] = False
        schreiben(self.datei("beginn.json"), json.dumps(b))
        self.her(b)
        self.fertig(ANDERE[b["ziel"]])
        return b["grund"] if b["ziel"] == ziel else ""

    def fertig(self, stand):
        schreiben(self.datei("ergebnis.json"), json.dumps({"richtung": stand, "zeit": time.time()}))
        os.unlink(self.datei("beginn.json"))


def geaendert(basis, damals):
    """Was anders ist als beim Einsetzen: [(Pfad, neu | geändert | gelöscht)]. damals: {Pfad: inhalt(...)}. Zwischenspeicher zählen nicht, denn
    die baut jedes Programm von selbst neu"""
    aus = []
    for p, vorher in damals.items():
        jetzt, weg = inhalt(os.path.join(basis, p)), []
        for x in sorted(vorher.keys() | jetzt.keys()):
            k = os.path.join(p, x) if x else p
            if vorher.get(x) == jetzt.get(x) or any((k + "/").startswith(w + "/") for w in weg):
                continue
            if zwischenspeicher(basis, k) or any(zwischenspeicher(basis, "/".join(k.split("/")[:i])) for i in range(2, k.count("/") + 1)):
                continue
            if x not in jetzt or x not in vorher:      # ein ganzer Ordner wird nur einmal genannt
                weg.append(k)
            aus.append((k, "gelöscht" if x not in jetzt else "neu" if x not in vorher else "geändert"))
    return sorted(aus, key=lambda e: (not DATEN.search(e[0]), e[0]))      # Lesezeichen, Mails und Ähnliches zuerst


# --- Was sich zurückdrehen lässt ----------------------------------------------------------------------
# Nie: Schlüssel und Passwortspeicher (neuere Einträge wären weg), Papierkorb, eigene Dienste, Namen der Heimordner und Restwell selbst
NIE = [".ssh", ".gnupg", ".pki", ".cache", ".local/state", ".local/bin", ".config/kwallet*", ".config/systemd", ".config/session", ".config/user-dirs.*",
       ".config/sicherung*", ".config/environment.d", ".config/trashrc", ".local/share/kwallet*", ".local/share/keyrings", ".local/share/pki", ".local/share/Trash",
       ".local/share/containers", ".local/share/flatpak", ".local/share/sicherung*", ".local/share/baloo", ".local/share/recently-used*", ".*_history", ".Xauthority",
       ".ICEauthority", ".xsession-errors*", ".sudo_as_admin_successful"]
FEST = [      # Kennung, Name, Muster
    ("plasma", txt("KDE Plasma: Aussehen, Leisten, Fenster, Tastenkürzel, Bildschirme"),
     [".config/" + m for m in ("kdeglobals", "kdedefaults", "kwin*", "plasma*", "kglobalshortcutsrc", "khotkeysrc", "kscreen*", "ksmserverrc", "ksplashrc", "kcminputrc", "kxkbrc",
                               "kded*", "krunnerrc", "powerdevilrc", "powermanagementprofilesrc", "breezerc", "auroraerc", "klassyrc", "touchpad*", "gtkrc*", "gtk-3.0", "gtk-4.0",
                               "xsettingsd", "Trolltech.conf", "ktimezonedrc", "kmenueditrc")]
     + [".local/share/" + m for m in ("plasma*", "kwin", "kscreen", "aurorae", "color-schemes")] + [".gtkrc*"]),
    ("gnome", txt("GNOME und andere Desktops: Einstellungen (dconf)"), [".config/dconf"]),
    ("terminal", txt("Terminal: Bash, Zsh, Fish, Vim, Nano, Git"),
     [".bashrc", ".bash_aliases", ".bash_profile", ".bash_login", ".bash_logout", ".profile", ".zshrc", ".zprofile", ".inputrc", ".vimrc", ".nanorc", ".tmux.conf", ".gitconfig", ".config/fish", ".config/git",
      ".config/nano", ".config/starship.toml"])]
# Liegt so etwas im Ordner, stecken dort auch Daten und nicht nur Einstellungen
DATEN = re.compile(r"\.(sqlite|db|ldb|mbox|msf|kdbx|key|realm|leveldb)$|(^|/)(IndexedDB|Local Storage|Bookmarks|Login Data|Cookies|History|Mail|User Data)(/|$)", re.I)
GROSS = 20_000_000


def passt(pfad, muster):
    return any(fnmatch.fnmatchcase(pfad, m) for m in muster)


def einheit(pfad):
    """Zu welchem Eintrag ein Pfad im Home gehört, leer = zu keinem. Nur Verstecktes, also nie Dokumente oder Bilder"""
    t = pfad.split("/")
    for vorn in (".config", ".local/share", ".var/app"):
        n = vorn.count("/") + 1
        if "/".join(t[:n]) == vorn:
            return "/".join(t[:n + 1]) if len(t) > n else ""
    if t[0] == "snap":
        return "/".join(t[:2]) if len(t) > 1 and t[1] != "bin" else ""
    return t[0] if t[0].startswith(".") and t[0] not in (".local", ".var") else ""


def programm(eintrag):
    """katerc, katevirc und kate gehören zusammen"""
    name = eintrag.split("/")[-1]
    if eintrag.startswith(".config/"):
        name = re.sub(r"(state)?rc$|\.(conf|json|ini|cfg|xml|toml|yaml)$", "", name) or name
    return name.lstrip(".")


NAMEN = {"mozilla": "Firefox", "thunderbird": "Thunderbird", "google-chrome": "Google Chrome", "chromium": "Chromium", "bravesoftware": "Brave", "vlc": "VLC", "gimp": "GIMP",
         "libreoffice": "LibreOffice", "code": "Visual Studio Code", "okular": "Okular", "kate": "Kate", "dolphin": "Dolphin", "konsole": "Konsole", "gwenview": "Gwenview",
         "spectacle": "Spectacle", "keepassxc": "KeePassXC", "steam": "Steam", "obs-studio": "OBS Studio", "discord": "Discord", "signal": "Signal", "telegram-desktop": "Telegram"}


def anzeigename(name):
    """Wie das Programm im Startmenü heißt, soweit bekannt. Flatpaks heißen org.gimp.GIMP, davon zählt der letzte Teil"""
    if re.fullmatch(r"[A-Za-z][\w-]*(\.[\w-]+){2,}", name):
        name = name.split(".")[-1]
    return NAMEN.get(name.casefold(), name)


def gruppen(damals, jetzt=()):
    """damals und jetzt: [(Pfad im Home, Größe)], auch mit allem darunter. Ergebnis: [{id, name, art, pfade, groesse}]
    art: fest, einstellungen oder daten (dort liegen auch Lesezeichen, Mails oder Ähnliches, die mit zurückgedreht würden)"""
    e = {}
    for pfad, n in damals:
        k = einheit(pfad)
        if k and not passt(k, NIE):
            g = e.setdefault(k, [0, False])
            g[0] += n or 0
            g[1] = g[1] or bool(DATEN.search(pfad[len(k):]) or DATEN.search(k))
    heute = {}
    for pfad, n in jetzt:
        k = einheit(pfad)
        if k and not passt(k, NIE):
            g = heute.setdefault(k, [0, False])
            g[0] += n or 0
            g[1] = g[1] or bool(DATEN.search(pfad[len(k):]) or DATEN.search(k))
    aus, weg = [], set()
    for kennung, name, muster in FEST:
        da = sorted(k for k in e if passt(k, muster))
        weg |= set(da)
        # Was es damals nicht gab, gehört hier dazu: Sonst bliebe eine später angelegte Einstellung wirksam
        dazu = sorted(k for k in heute if passt(k, muster) and k not in e)
        if da:
            aus.append({"id": kennung, "name": name, "art": "fest", "pfade": da, "weg": dazu, "groesse": sum(e[k][0] for k in da)})
    prog = {}
    for k in sorted(set(e) - weg):
        # auch was erst seitdem dazukam, verschwände mit
        daten = not k.startswith(".config/") or any(x[1] or x[0] > GROSS for x in (e[k], heute.get(k, (0, False))))
        prog.setdefault((programm(k).casefold(), daten), []).append(k)
    for (name, daten), pfade in sorted(prog.items()):
        aus.append({"id": ("daten:" if daten else "prog:") + name, "name": anzeigename(programm(pfade[0])), "art": "daten" if daten else "einstellungen", "pfade": pfade, "weg": [],
                    "groesse": sum(e[k][0] for k in pfade)})
    return aus


SYSTEM = {      # Nur Unkritisches. sudo-Regeln, fstab, Dienste, Startvorgang und Anmeldung bleiben Handarbeit: Damit sperrt man sich aus
    "netz": (txt("WLAN- und VPN-Zugänge"), ["etc/NetworkManager/system-connections"]),
    "drucker": (txt("Drucker"), ["etc/cups"])}
MARKE_ORT, MARKE = "/etc/sicherung/zurueck", "/etc/sicherung/zurueck/wartet"
LAGE = "/etc/sicherung/zurueck-stand.json"      # was zuletzt geschah. Für alle lesbar, ohne Geheimnisse
REGISTER = "/etc/sicherung/zurueck-ablage.json"      # was in der Ablage liegt, ebenso
INHALT = "/etc/sicherung/zurueck-inhalt"      # je Eintrag, was beim Einsetzen in den Ordnern lag. Nur für den Benutzer lesbar
ID = re.compile(r"\d{4}-\d\d-\d\d_\d{6}")
KENNUNG = re.compile(r"[0-9a-f]{8,64}")
HIER = os.path.realpath(__file__)


def erlaubt(p):
    return pfad_gut(p) and einheit(p) == p and not passt(p, NIE)


def plan_pruefen(text):
    """Der Plan kommt aus der Oberfläche oder dem Terminal: {stand, zeit, systemstand, namen, pfade, weg, system, groesse, modus, behalten}
    modus: exakt oder behalten (dann bleibt, was in behalten steht, auf dem heutigen Stand)"""
    try:
        p = json.loads(text)
        alle = p["pfade"] + p["weg"]
        gut = (KENNUNG.fullmatch(p["stand"]) and isinstance(p["zeit"], str) and all(isinstance(n, str) and len(n) < 200 for n in p["namen"]) and len(p["namen"]) < 500
               and all(erlaubt(x) for x in alle) and not set(p["pfade"]) & set(p["weg"]) and set(p["system"]) <= set(SYSTEM)
               and (not p["system"] or KENNUNG.fullmatch(p["systemstand"])) and isinstance(p["groesse"], int) and (p["pfade"] or p["system"])
               and p["modus"] in ("exakt", "behalten") and (p["modus"] == "behalten" or not p["behalten"]) and all(pfad_gut(k) and einheit(k) in alle for k in p["behalten"]))
    except (ValueError, KeyError, TypeError):
        gut = False
    if not gut:
        raise Problem(txt("Der Plan zum Zurückdrehen ist unlesbar."))
    return p


# --- Ablage (root) ------------------------------------------------------------------------------------
def oeffnen(pfad, ab=None, wer=(0,)):
    """Ordner öffnen, ohne einer Verknüpfung zu folgen. wer: wem er gehören darf"""
    fd = os.open(pfad, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=ab)
    if os.fstat(fd).st_uid not in wer:
        os.close(fd)
        raise Problem(txt("{0} gehört jemand anderem als erwartet.").format(pfad))
    return fd


def ablage_oeffnen(benutzer, name="ablage", anlegen=False):
    """Der Ordner im Home, in dem alles Beiseitegelegte dieses Benutzers liegt. Er gehört root, kein Programm des Benutzers kommt hinein"""
    k = pwd.getpwnam(benutzer)
    fd = oeffnen(os.path.realpath(k.pw_dir), wer=(0, k.pw_uid))
    for teil in (".local", "state", "sicherung", name):
        eigen = teil == name and name == "ablage"
        angelegt = False
        if anlegen:
            with contextlib.suppress(FileExistsError):
                os.mkdir(teil, 0o700, dir_fd=fd)
                angelegt = not eigen
        neu = oeffnen(teil, fd, (0,) if eigen or angelegt else (k.pw_uid,))
        if angelegt:
            os.fchown(neu, k.pw_uid, k.pw_gid)
        os.close(fd)
        fd = neu
    if anlegen:
        os.fchmod(fd, 0o700)
        with contextlib.suppress(FileExistsError), os.fdopen(os.open("CACHEDIR.TAG", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=fd), "w", encoding="ascii") as f:
            f.write("Signature: 8a477f597d28d172789f06886806bc55\n")      # damit es nicht selbst gesichert wird
    return fd


def oben_oeffnen(benutzer, art, ort):
    """Ordner über dem Eintrag. Einträge von Testversion 31 liegen noch in "zurueck", das dem Benutzer gehört"""
    if art == "system":
        return oeffnen(MARKE_ORT)
    return ablage_oeffnen(benutzer, "zurueck" if os.path.basename(os.path.dirname(ort)) == "zurueck" else "ablage")


def im_ort(benutzer, art, ort, *befehl, **k):
    """Ruft dieses Programm im Ordner eines Eintrags auf, mit den Rechten dessen, dem dieser Teil gehört. Hinein kommt er nur, weil root den
    Ordner öffnet und als Arbeitsverzeichnis mitgibt"""
    oben = oben_oeffnen(benutzer, art, ort)
    wer = als(benutzer if art == "home" else "")
    fd = -1
    try:
        fd = oeffnen(os.path.basename(ort), oben, (wer.get("user", 0),))
        return subprocess.run([sys.executable, "-I", HIER, *befehl], **{"text": True, "check": False, **wer, "cwd": f"/proc/self/fd/{fd}", **k})
    finally:
        os.close(oben)
        if fd >= 0:
            os.close(fd)


def ort_loeschen(benutzer, art, ort, *, nur_geholtes=False):
    """nur_geholtes: Es kam nie zum Austausch, darin liegt nur, was auch im Archiv ist. Außer es war etwas im Weg, dann bleibt es"""
    try:
        oben = oben_oeffnen(benutzer, art, ort)
    except FileNotFoundError:
        return
    try:
        if nur_geholtes:
            fd = os.open(os.path.basename(ort), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=oben)
            namen = os.listdir(fd)
            os.close(fd)
            if {"alt", "spaeter"} & set(namen):
                return
        shutil.rmtree(os.path.basename(ort), dir_fd=oben)
    except FileNotFoundError:
        pass
    finally:
        os.close(oben)


def fertig_machen(basis, plan, pfade, weg, behalten):
    """Im neuen Ordner der Ablage: neu ist da, jetzt fehlen Plan und Kopien von dem, was heutig bleiben soll"""
    weg_bleibt = [x for x in weg if x in behalten]
    punkte = [{"pfad": x, "neu": True} for x in pfade + weg_bleibt] + [{"pfad": x, "neu": False} for x in weg if x not in weg_bleibt]
    schreiben("./plan.json", json.dumps({"basis": basis, "punkte": punkte, "behalten": behalten, "stand": plan["stand"]}))
    a = Austausch(".")
    a.wege_pruefen()
    kopieren([(a.wo("jetzt", k), a.wo("neu", k)) for k in behalten if os.path.lexists(a.wo("jetzt", k))])
    for x in punkte:
        if x["neu"] and not os.path.lexists(a.wo("neu", x["pfad"])):
            raise Problem(txt("Aus dem Archiv kam nicht alles an, es fehlt {0}.").format(x["pfad"]))
        da = os.path.dirname(a.wo("jetzt", x["pfad"]))      # Umbenennen geht nur innerhalb eines Dateisystems
        while not os.path.isdir(da):
            da = os.path.dirname(da)
        if os.stat(da).st_dev != os.stat(".").st_dev:
            raise Problem(txt("{0} liegt auf einem anderen Laufwerk. Das lässt sich so nicht zurückdrehen.").format(x["pfad"]))
    schreiben("./probe", "")      # Geht sicheres Umbenennen hier gar nicht, lieber jetzt scheitern als beim Start
    umbenennen("./probe", "./probe.weg")
    os.unlink("./probe.weg")
    print(merken("neu"))
    os.sync()      # Vorgemerkt wird erst, wenn die Daten wirklich auf der Platte sind


def merken(art):
    """Festhalten, was in neu oder alt liegt, bevor es aktiv wird. Rückgabe: wie viel Platz das jetzt Aktive in der Ablage brauchen wird"""
    a = Austausch(".")
    schreiben(f"./inhalt-{art}.json", json.dumps({p: inhalt(a.wo(art, p)) for p in a.pfade}))
    return sum(x[1] for p in a.pfade for x in inhalt(a.wo("jetzt", p)).values() if x[0] == "d")


def empfangen(text):
    """Läuft als der Benutzer selbst im neuen Ordner der Ablage: tar von stdin. Gibt aus, wie viel Platz das Bisherige braucht"""
    p, heim = plan_pruefen(text), os.path.realpath(os.path.expanduser("~"))
    dazu = sum(x[1] for k in p["behalten"] for x in inhalt(os.path.join(heim, k)).values() if x[0] == "d")
    frei = os.statvfs(".")
    if frei.f_bavail * frei.f_frsize < (p["groesse"] + dazu) * 1.1 + 1e9:
        raise Problem(txt("Im Home ist dafür nicht genug Platz frei."))
    os.mkdir("neu", 0o700)
    if subprocess.run(["tar", "-x", "-p", "--no-same-owner", "--delay-directory-restore"], cwd="neu", check=False).returncode:
        raise Problem(txt("Das Holen aus dem Archiv hat nicht geklappt."))
    fertig_machen(heim, p, p["pfade"], p["weg"], p["behalten"])


def system_empfangen(text):
    """Läuft als root im neuen Ordner: dateien.tar von stdin, benutzt wird nur Ausgewähltes. Auf demselben Dateisystem wie /etc"""
    p = plan_pruefen(text)
    pfade = [x for k in p["system"] for x in SYSTEM[k][1]]
    os.mkdir("neu", 0o700)
    # Drei tar lesen gleichzeitig mit: Eins prüft alles, eins entpackt das Gewählte, eins die eigenen Ausnahmen, die es nicht geben muss.
    # Eins allein könnte "fehlt" nicht von "beschädigt" unterscheiden, und alles abzulegen könnte die Systemplatte füllen
    regeln = "etc/sicherung/system-ausnahmen.txt"
    with open("liste", "xb") as f, open("eigene", "xb") as g, \
            subprocess.Popen(["tar", "-t", "-R"], stdin=subprocess.PIPE, stdout=f, stderr=subprocess.DEVNULL, env={**os.environ, "LC_ALL": "C"}) as pruefer, \
            subprocess.Popen(["tar", "-x", "-p", "--acls", "--xattrs", *pfade], cwd="neu", stdin=subprocess.PIPE, stderr=subprocess.DEVNULL) as auspacker, \
            subprocess.Popen(["tar", "-x", "-O", regeln], stdin=subprocess.PIPE, stdout=g, stderr=subprocess.DEVNULL) as leser:
        alle = [pruefer.stdin, auspacker.stdin, leser.stdin]
        offen = list(alle)
        while offen and (stueck := sys.stdin.buffer.read(1 << 20)):
            for x in list(offen):
                try:
                    x.write(stueck)
                except BrokenPipeError:
                    offen.remove(x)
        for x in alle:
            try:
                x.close()
            except BrokenPipeError:
                pass
    with open("liste", encoding="utf-8", errors="replace") as f:
        da = [re.sub(r"^block \d+: ", "", z.rstrip("\n")).rstrip("/") for z in f]
    with open("eigene", encoding="utf-8", errors="replace") as f:
        ausnahmen = [z for z in f if z.strip() and not z.startswith("#")]
    os.unlink("liste")
    os.unlink("eigene")
    # Endet das Archiv genau zwischen zwei Dateien, meldet tar keinen Fehler. Dann fehlt aber der Schluss aus Nullen
    if pruefer.returncode or not da or da[-1] != "** Block of NULs **":
        raise Problem(txt("Die gesicherten Systemeinstellungen sind beschädigt. Es wurde nichts geändert."))
    fehlt = [x for x in pfade if x not in da]
    if fehlt:
        raise Problem(txt("In diesem Stand gibt es {0} nicht. Es wurde nichts geändert.").format(", ".join("/" + x for x in fehlt)))
    if auspacker.returncode or leser.returncode and regeln in da:
        raise Problem(txt("Die gesicherten Systemeinstellungen ließen sich nicht entpacken. Es wurde nichts geändert."))
    behalten = []
    if p["modus"] == "behalten":
        behalten = [k for k, _ in zusaetzlich("/", pfade, set(da)) if ausgeschlossen("/" + k, wie_liste(ausnahmen))]
    fertig_machen("/", p, pfade, [], behalten)


# --- Vormerken und beim Start ausführen (root) --------------------------------------------------------
def als(name):
    if not name:
        return {}
    k = pwd.getpwnam(name)
    return {"user": k.pw_uid, "group": k.pw_gid, "extra_groups": [], "env": {"PATH": "/usr/bin:/bin", "HOME": k.pw_dir, "LC_ALL": "C.UTF-8", "RESTWELL_SPRACHE": os.environ.get("RESTWELL_SPRACHE", "de")}}


def holen(benutzer, nr, art, text):
    """Eintrag in der Ablage anlegen und füllen, tar kommt von stdin"""
    if not ID.fullmatch(nr):
        raise Problem(txt("ungültige Kennung"))
    if art == "home":
        k, oben = pwd.getpwnam(benutzer), ablage_oeffnen(benutzer, anlegen=True)
        os.mkdir(nr, 0o700, dir_fd=oben)
        os.chown(nr, k.pw_uid, k.pw_gid, dir_fd=oben, follow_symlinks=False)
        os.close(oben)
    else:
        os.makedirs(os.path.join(MARKE_ORT, nr), 0o700)
    ort = ort_von(benutzer, nr, art)
    p = im_ort(benutzer, art, ort, "empfangen" if art == "home" else "system-empfangen", text, stdout=subprocess.PIPE)
    if p.returncode:
        ort_loeschen(benutzer, art, ort, nur_geholtes=True)
        sys.exit(1)
    print(p.stdout.strip())


def ort_von(benutzer, nr, art):
    return os.path.join(MARKE_ORT, nr) if art == "system" else os.path.join(os.path.realpath(pwd.getpwnam(benutzer).pw_dir), ".local/state/sicherung/ablage", nr)


def offen_schreiben(pfad, daten):
    schreiben(pfad, json.dumps(daten))
    os.chmod(pfad, 0o644)


def lage_schreiben(lage, w, grund=""):
    offen_schreiben(LAGE, {"lage": lage, "grund": grund[-500:], "zeit": time.time(), **{k: w.get(k) for k in ("id", "namen", "stand", "richtung", "benutzer", "orte", "gemischt")}})


def vormerken(benutzer, nr, text, groesse_home, groesse_system):
    p = plan_pruefen(text)
    orte = {art: ort_von(benutzer, nr, art) for art, da in (("system", p["system"]), ("home", p["pfade"])) if da}
    w = {"id": nr, "benutzer": benutzer, "orte": orte, "versuche": 0, "richtung": "vor", "namen": p["namen"], "stand": p["zeit"], "gemischt": p["modus"] == "behalten",
         "pfade": p["pfade"] + p["weg"] + ["/" + x for k in p["system"] for x in SYSTEM[k][1]], "groesse": int(groesse_home or 0) + int(groesse_system or 0)}
    schreiben(MARKE, json.dumps(w))      # vor der Anzeige: Bricht es dazwischen ab, stimmt die Anzeige spätestens nach dem nächsten Start
    lage_schreiben("wartet", w)


def register(alles=False):
    try:
        return [e for e in lesen(REGISTER, []) if alles or e["lage"] != "loeschen"]
    except PermissionError:
        return []


def eintrag(nr):
    e = next((e for e in register() if e["id"] == nr), None)
    if not e:
        raise Problem(txt("Diesen Eintrag gibt es in der Ablage nicht."))
    return e


def eintragen(w, lage):
    alle = register(True)
    alt = next((e for e in alle if e["id"] == w["id"]), {})
    jetzt = time.time()
    e = {"angelegt": jetzt, **alt, **{k: w[k] for k in ("id", "benutzer", "orte", "namen", "stand", "pfade", "groesse", "gemischt") if k in w}, "lage": lage, "wechsel": jetzt}
    offen_schreiben(REGISTER, sorted([x for x in alle if x["id"] != w["id"]] + [e], key=lambda x: x["angelegt"]))


def betrifft(a, b):
    """Haben zwei Einträge gemeinsame Einstellungen?"""
    return a["benutzer"] == b["benutzer"] and any((x + "/").startswith(y + "/") or (y + "/").startswith(x + "/") for x in a["pfade"] for y in b["pfade"]) \
        or any(x.startswith("/") and x in b["pfade"] for x in a["pfade"])


def im_weg(e, alle):
    """Welcher Eintrag zuerst an der Reihe ist, None = dieser geht. Mehrmals zurückgedreht wird rückwärts aufgelöst, sonst käme etwas durcheinander"""
    andere = [x for x in alle if x["id"] != e["id"] and betrifft(x, e)]
    if e["lage"] == "eingespielt":
        zuerst = [x for x in andere if x["lage"] == "eingespielt" and x["wechsel"] > e["wechsel"]]
    else:      # wieder anwenden: nur, solange nicht neu zurückgedreht wurde, und das zuletzt Rückgängiggemachte zuerst
        zuerst = [x for x in andere if x["angelegt"] > e["wechsel"] or x["lage"] == "zurueck" and x["wechsel"] > e["wechsel"]]
    return max(zuerst, key=lambda x: x["wechsel"]) if zuerst else None


def aenderungen(e):
    """Als der Benutzer: was sich seit dem letzten Austausch geändert hat, wie geaendert(). None = lässt sich nicht feststellen"""
    try:
        damals = lesen(os.path.join(INHALT, e["id"] + ".json"))
    except (OSError, ValueError):
        return None
    return None if damals is None else geaendert(os.path.realpath(os.path.expanduser("~")), damals)


def wechseln(nr, gesehen):
    """Rückgängig machen oder wieder anwenden, beim nächsten Start. Änderungen am Systemteil kann der Benutzer nicht selbst sehen: Gibt es
    welche, die ihm noch nicht gezeigt wurden, endet das hier mit 4 und nennt sie. gesehen ist deren Prüfsumme aus der ersten Zeile"""
    heilen()
    e = eintrag(nr)
    if os.path.exists(MARKE):
        raise Problem(txt("Es ist schon etwas vorgemerkt. Bitte zuerst neu starten oder die Vormerkung verwerfen."))
    vorher = im_weg(e, register())
    if vorher:
        raise Problem(txt("Zuerst ist ein anderer Schritt an der Reihe, weil er dieselben Einstellungen betrifft: {0} (Stand vom {1})").format(", ".join(vorher["namen"]), vorher["stand"]))
    ziel = "zurueck" if e["lage"] == "eingespielt" else "vor"
    if "system" in e["orte"]:
        p = im_ort(e["benutzer"], "system", e["orte"]["system"], "geaendert", ANDERE[ziel], capture_output=True)
        summe = hashlib.sha256(p.stdout.encode()).hexdigest()[:16]
        if p.stdout.strip() and summe != gesehen:
            print(summe)
            print(p.stdout, end="")
            sys.exit(4)
    platz = 0
    for art, ort in e["orte"].items():
        p = im_ort(e["benutzer"], art, ort, "merken", "alt" if ziel == "zurueck" else "neu", stdout=subprocess.PIPE)
        if p.returncode:
            sys.exit(1)
        platz += int(p.stdout)
    w = {**{k: e.get(k) for k in ("id", "benutzer", "orte", "namen", "stand", "pfade", "gemischt")}, "versuche": 0, "richtung": ziel, "groesse": platz}
    schreiben(MARKE, json.dumps(w))
    lage_schreiben("wartet", w)


def verwerfen():
    """Vormerkung zurücknehmen, solange noch nichts ausgetauscht ist"""
    w = lesen(MARKE)
    if not w and heilen():
        raise Problem(txt("Es ist nichts mehr vorgemerkt, nur die Anzeige war veraltet. Jetzt stimmt sie wieder."))
    if not w:
        raise Problem(txt("Es ist nichts vorgemerkt."))
    if w["versuche"]:
        raise Problem(txt("Ein Austausch von Einstellungen ist noch nicht fertig. Bitte neu starten, damit Restwell ihn abschließt oder nach drei Versuchen aufgibt") + ".")
    os.unlink(MARKE)
    ordner_sichern(MARKE_ORT)
    lage_schreiben("verworfen", w)
    if w["richtung"] == "vor" and w.get("id") not in [e["id"] for e in register()]:
        for art, ort in w["orte"].items():
            ort_loeschen(w["benutzer"], art, ort, nur_geholtes=True)


def entfernen(nr):
    """Beiseitegelegtes endgültig löschen. Gefragt hat vorher die Oberfläche oder das Terminal"""
    e = eintrag(nr)
    if (lesen(MARKE) or {}).get("id") == nr:
        raise Problem(txt("Dieser Eintrag ist für den nächsten Neustart vorgemerkt. Bitte zuerst neu starten oder die Vormerkung verwerfen."))
    # Erst vermerken, dann löschen: Ein halb gelöschter Eintrag darf nie wieder angewendet werden
    offen_schreiben(REGISTER, [{**x, "lage": "loeschen"} if x["id"] == nr else x for x in register(True)])
    reste_weg(e["benutzer"])


def reste_weg(benutzer):
    """Bringt ein unterbrochenes Löschen zu Ende und räumt weg, was ein abgebrochenes Holen hinterließ"""
    for e in [e for e in register(True) if e["lage"] == "loeschen"]:
        for art, ort in e["orte"].items():
            ort_loeschen(e["benutzer"], art, ort)
        with contextlib.suppress(FileNotFoundError):
            os.unlink(os.path.join(INHALT, e["id"] + ".json"))
        offen_schreiben(REGISTER, [x for x in register(True) if x["id"] != e["id"]])
    bekannt = {e["id"] for e in register(True)} | {(lesen(MARKE) or {}).get("id")}
    for art in "home", "system":
        try:
            fd = oben_oeffnen(benutzer, art, "")
        except FileNotFoundError:
            continue
        namen = os.listdir(fd)
        os.close(fd)
        for n in namen:
            if ID.fullmatch(n) and n not in bekannt:
                ort_loeschen(benutzer, art, ort_von(benutzer, n, art), nur_geholtes=True)


def herausholen(nr):
    """Beiseitegelegtes aus dem Home in einen neuen Ordner kopieren, zum Nachsehen"""
    e = eintrag(nr)
    if "home" not in e["orte"]:
        raise Problem(txt("Dieser Eintrag enthält nur WLAN-, VPN- oder Druckereinstellungen. Sie lassen sich nur im Ganzen wieder anwenden."))
    if im_ort(e["benutzer"], "home", e["orte"]["home"], "kopieren", "alt" if e["lage"] == "eingespielt" else "neu").returncode:
        sys.exit(1)


def heraus_kopieren(art):
    oben = os.path.join(os.path.realpath(os.path.expanduser("~")), txt("Wiederhergestellt"))
    ziel, i = os.path.join(oben, time.strftime("%Y-%m-%d %H.%M")), 2
    while os.path.lexists(ziel):
        ziel, i = f"{os.path.join(oben, time.strftime('%Y-%m-%d %H.%M'))} ({i})", i + 1
    menge = sum(x[1] for x in inhalt(art).values() if x[0] == "d")
    frei = os.statvfs(os.path.expanduser("~"))
    if frei.f_bavail * frei.f_frsize < menge * 1.1 + 1e9:
        raise Problem(txt("Im Home ist dafür nicht genug Platz frei."))
    kopieren([(os.path.join(art, n), os.path.join(ziel, n.lstrip(".") or n)) for n in os.listdir(art)])      # ohne Punkt, sonst sähe der Ordner leer aus
    print(ziel)


def heilen():
    """Nach einem Update: Was Testversion 31 zurückgedreht hat, in die Liste aufnehmen. Steht in der Anzeige "vorgemerkt", obwohl es keine
    Vormerkung gibt, war damals der Strom genau dazwischen weg. Was wirklich geschah, steht beim Eintrag. True = die Anzeige war falsch"""
    w = lesen(LAGE)
    if os.path.exists(MARKE) or not w or w["lage"] in ("verworfen", "gescheitert") or not w.get("orte"):
        return False
    w.setdefault("id", os.path.basename(next(iter(w["orte"].values()))))
    bekannt = w["id"] in [e["id"] for e in register()]
    if bekannt and w["lage"] not in ("wartet", "unfertig"):
        return False
    aus, pfade = set(), []
    for art, ort in w["orte"].items():
        try:
            p = im_ort(w["benutzer"], art, ort, "ergebnis", capture_output=True)
            stand, *namen = p.stdout.splitlines() or [""]
        except (OSError, Problem):
            return False
        aus.add(stand)
        pfade += ["/" + n if art == "system" else n for n in namen]
    falsch = w["lage"] in ("wartet", "unfertig")
    if aus <= {""}:
        lage_schreiben("verworfen", w)
        return falsch
    w["pfade"], w["groesse"] = pfade, 0
    eintragen(w, "zurueck" if aus == {"zurueck"} else "eingespielt")
    if falsch:
        lage_schreiben("eingespielt" if aus == {"vor"} else "zurueck" if aus == {"zurueck"} else "aufgegeben", w)
    return falsch


def tauschen_lassen(w, ziel):
    """Jeder Teil mit den Rechten dessen, dem er gehört, und mit Zeitgrenze. Rückgabe: Fehlertext, leer = gut"""
    fehler = []
    for art, ort in w["orte"].items():
        try:
            p = im_ort(w["benutzer"], art, ort, "tauschen", ziel, capture_output=True, timeout=GRENZE)
            if p.returncode:
                fehler.append((p.stdout + p.stderr).strip()[-300:] or txt("Unbekannter Fehler."))
        except subprocess.TimeoutExpired:
            fehler.append(txt("Es hat länger als {0} Sekunden gedauert.").format(GRENZE))
        except (OSError, subprocess.SubprocessError, KeyError, Problem) as x:
            fehler.append(str(x))
        if fehler and ziel == w["richtung"]:
            break      # Es geht ohnehin alles zurück, und so lange wartet die Anmeldung
    return " ".join(dict.fromkeys(fehler))


GRENZE = 30


def inhalt_zeigen(w):
    """Damit der Benutzer später ohne Passwort sieht, was sich seit dem Austausch geändert hat"""
    ziel = os.path.join(INHALT, w["id"] + ".json")
    try:
        os.makedirs(INHALT, 0o755, exist_ok=True)
        p = im_ort(w["benutzer"], "home", w["orte"]["home"], "zeigen", "neu" if w["richtung"] == "vor" else "alt", capture_output=True, timeout=GRENZE) if "home" in w["orte"] else None
        if p is None or not p.returncode:
            schreiben(ziel, p.stdout if p else "{}")
            os.chown(ziel, 0, pwd.getpwnam(w["benutzer"]).pw_gid)
            os.chmod(ziel, 0o640)
            return
    except (OSError, subprocess.SubprocessError, KeyError, Problem):
        pass
    with contextlib.suppress(OSError):      # lieber "lässt sich nicht feststellen" als ein falscher Vergleich
        os.unlink(ziel)


def start():
    """Vom Dienst vor der Anmeldung. Ganz oder gar nicht: Scheitert ein Teil, geht auch der andere zurück"""
    w = lesen(MARKE)
    if not w:
        return
    if "id" not in w:      # noch von Testversion 31 vorgemerkt
        w["id"], w["groesse"], w["pfade"] = os.path.basename(next(iter(w["orte"].values()))), 0, []
        for art, ort in w["orte"].items():
            w["pfade"] += ["/" + n if art == "system" else n for n in im_ort(w["benutzer"], art, ort, "ergebnis", capture_output=True).stdout.splitlines()[1:]]
    ziel = w["richtung"]
    bisher = next((e["lage"] for e in register() if e["id"] == w["id"]), "")
    w["versuche"] += 1
    if w["versuche"] > 3:      # Die Anmeldung soll nicht bei jedem Start darauf warten
        if not bisher:
            eintragen(w, "eingespielt")      # Rückgängig bringt es in Ordnung, auch wenn nur ein Teil getauscht ist
        lage_schreiben("aufgegeben", w, w.get("grund", ""))
        os.unlink(MARKE)
        ordner_sichern(MARKE_ORT)
        return
    schreiben(MARKE, json.dumps(w))
    grund = "" if w.get("gescheitert") else tauschen_lassen(w, ziel)
    if grund:
        w.update(grund=grund, gescheitert=True)
        schreiben(MARKE, json.dumps(w))
    if w.get("gescheitert"):
        grund = tauschen_lassen(w, ANDERE[ziel])
        if grund:      # nicht einmal zurück: Der nächste Start versucht es noch einmal
            w["grund"] = grund
            schreiben(MARKE, json.dumps(w))
            lage_schreiben("unfertig", w, grund)
            sys.exit(1)
    else:
        inhalt_zeigen(w)
        eintragen(w, "eingespielt" if ziel == "vor" else "zurueck")
    # Erst das Ergebnis, dann die Vormerkung weg. Bricht es dazwischen ab, läuft der Austausch noch einmal und findet nichts mehr zu tun
    lage_schreiben("gescheitert" if w.get("gescheitert") else "eingespielt" if ziel == "vor" else "zurueck", w, w.get("grund", ""))
    os.unlink(MARKE)
    ordner_sichern(MARKE_ORT)
    if w.get("gescheitert") and not bisher:
        for art, ort in w["orte"].items():
            with contextlib.suppress(OSError, Problem):
                ort_loeschen(w["benutzer"], art, ort, nur_geholtes=True)


def tauschen(ziel):
    a = Austausch(".")
    grund = a.laufen(ziel)
    if shutil.which("restorecon", path="/usr/sbin:/sbin:/usr/bin"):      # SELinux: Kennzeichen des neuen Ortes
        da = [p for p in (a.wo("jetzt", x) for x in a.pfade) if os.path.lexists(p)]
        subprocess.run([shutil.which("restorecon", path="/usr/sbin:/sbin:/usr/bin"), "-R", *da], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if grund:
        sys.exit(grund)


# --- Anzeige und Auswahl (als der Benutzer selbst) ----------------------------------------------------
def lage():
    try:
        w = lesen(LAGE)
    except (OSError, ValueError):
        return None
    return w if isinstance(w, dict) else None


def lage_text(w):
    if not w or w["lage"] == "verworfen":
        return ""
    was = ", ".join(w["namen"])
    return {"wartet": txt("Vorgemerkt, wird beim nächsten Neustart ausgetauscht: {0} (Stand vom {1})") if w["richtung"] == "vor"
            else txt("Vorgemerkt, wird beim nächsten Neustart rückgängig gemacht: {0} (Stand vom {1})"),
            "eingespielt": txt("Zurückgedreht: {0} (Stand vom {1})"), "zurueck": txt("Rückgängig gemacht: {0} (Stand vom {1})"),
            "gescheitert": txt("Das Zurückdrehen hat nicht geklappt, es ist alles wie vorher: {0} (Stand vom {1})") if w["richtung"] == "vor"
            else txt("Das Rückgängigmachen hat nicht geklappt, es ist alles wie vorher: {0} (Stand vom {1})"),
            "aufgegeben": txt("Das Zurückdrehen wurde nach drei Versuchen aufgegeben, vielleicht ist nur ein Teil ausgetauscht. Mit „Rückgängig“ wird alles wie vorher: {0} (Stand vom {1})"),
            "unfertig": txt("Das Zurückdrehen ist nicht fertig, der nächste Neustart versucht es noch einmal: {0} (Stand vom {1})")}[w["lage"]].format(was, w["stand"]) \
        + (f"\n{w['grund']}" if w["grund"] else "") \
        + ("\n" + txt("Wie von dir gewählt, blieben Dateien, die in der Sicherung fehlen, auf dem heutigen Stand. Alt und Neu sind also gemischt.")
           if w.get("gemischt") and w["richtung"] == "vor" and w["lage"] in ("wartet", "eingespielt") else "")


def eintrag_text(e):
    """(was gerade gilt, was in der Ablage liegt)"""
    tag = datetime.fromtimestamp(e["angelegt"]).strftime(txt("%d.%m.%Y, %H:%M Uhr"))
    if e["lage"] == "eingespielt":
        return txt("Es gilt der Stand vom {0}").format(e["stand"]), txt("Zustand von vor dem Zurückdrehen am {0}").format(tag)
    return txt("Rückgängig gemacht"), txt("Stand vom {0} mit allem, was du daran bis zum Rückgängigmachen geändert hast").format(e["stand"])


ART = {"neu": txt("neu"), "geändert": txt("geändert"), "gelöscht": txt("gelöscht")}


def warnung(e, geaendertes):
    """Vor jedem Rückgängig: was danach nicht mehr da ist. geaendertes wie von aenderungen()"""
    if geaendertes is None:
        return txt("⚠️ Es lässt sich nicht feststellen, was sich seit dem letzten Austausch geändert hat. Alles Neuere an diesen Einstellungen und Daten ist danach nicht mehr da: {0}").format(", ".join(e["namen"]))
    if not geaendertes:
        return txt("Seit dem letzten Austausch hat sich an diesen Einstellungen nichts geändert.")
    return txt("⚠️ ACHTUNG, möglicher Datenverlust: Seit dem letzten Austausch hat sich etwas geändert (Dateien und Ordner: {0}). Danach gilt wieder der ältere Zustand, und diese Änderungen sind nicht mehr da, "
               "zum Beispiel neue Lesezeichen oder Mails.").format(len(geaendertes))


def hinweis_ablage():
    return txt("Sichere sie deshalb am besten zuerst. Restwell legt sie außerdem in die Ablage. Dort kommst du nur noch über Restwell heran, und eine Sicherung ist sie nicht. "
               "Was du bis zum Neustart noch änderst, kommt ebenfalls dorthin.")


def neues(gemeldet):
    """Für die Meldung nach der Anmeldung: erste Zeile Kennung und Art, dann der Text. Nichts, wenn es nichts Neues gibt"""
    w = lage()
    if w and w["lage"] not in ("wartet", "verworfen") and str(w["zeit"]) != gemeldet:
        print(w["zeit"], "info" if w["lage"] in ("eingespielt", "zurueck") else "fehler")
        print(lage_text(w))
        if w["lage"] == "eingespielt":
            print(txt("Rückgängig machen kannst du es in Restwell unter „Zurückholen“."))
        elif w["lage"] == "zurueck":
            print(txt("Was du zuletzt daran geändert hattest, liegt in Restwell unter „Zurückholen“ in der Ablage."))


def darin(pfad, name):
    """Alles in einem Ordner mit Größe, nur bis feststeht, dass dort auch Daten liegen. Sehr viele Dateien zählen als Daten"""
    summe, zahl = 0, 0
    for d, ordner, dateien in os.walk(pfad):
        for n in ordner + dateien:
            p = os.path.join(d, n)
            try:
                g = os.lstat(p).st_size if n in dateien else 0
            except OSError:
                g = 0
            summe, zahl, rel = summe + g, zahl + 1, name + p[len(pfad):]
            yield rel, g
            if DATEN.search(rel) or summe > GROSS:
                return
            if zahl >= 5000:
                yield rel, GROSS + 1
                return


def heute(heim):
    """Was es im Home gerade gibt: die oberste Ebene der Einstellungen, in .config auch, was darin liegt"""
    aus = []
    try:
        for n in os.listdir(os.path.join(heim, ".config")):
            p = os.path.join(heim, ".config", n)
            if os.path.isdir(p) and not os.path.islink(p) and not passt(".config/" + n, NIE):
                aus += darin(p, ".config/" + n)
            elif os.path.isfile(p):
                aus.append((".config/" + n, os.path.getsize(p)))
    except OSError:
        pass
    for o in ("", ".config", ".local/share"):
        try:
            aus += [(os.path.join(o, n), 0) for n in os.listdir(os.path.join(heim, o))]
        except OSError:
            pass
    return aus


def aus_ls(text, heim):
    """Ausgabe von "restic ls --json" als [(Pfad im Home, Größe)]"""
    aus = []
    for z in text.splitlines():
        try:
            d = json.loads(z)
        except ValueError:
            continue
        if isinstance(d, dict) and str(d.get("path", "")).startswith(heim + "/") and d.get("type") in ("file", "dir", "symlink"):
            aus.append((d["path"][len(heim) + 1:], d.get("size") or 0))
    return aus


def unvollstaendig(s, staende):
    """Jeder Stand ist zuerst unbestätigt, der Vermerk für die Cloud ist ein eigener Stand (dienst.sh)"""
    tags = s.get("tags") or []
    return "unvollstaendig" in tags or any(t.endswith("-teil") for t in tags) or "unbestaetigt" in tags and not any("vollstaendig-" + s["id"] in (x.get("tags") or []) for x in staende)


def ausgeschlossen(pfad, liste):
    """Könnte ein Muster aus ausschluss.txt diesen Pfad oder einen Ordner darüber treffen? Im Zweifel ja"""
    wege = [pfad.lower()]
    while wege[-1].count("/") > 1:
        wege.append(os.path.dirname(wege[-1]))
    for z in liste.splitlines():
        z = z.strip().lower()
        if not z or z.startswith("#"):
            continue
        z = re.sub(r"\$\{?\w+\}?", "*", z.replace("$$", "\0")).replace("\0", "$").replace("\\", "").replace("[^", "[!").lstrip("!").rstrip("/")
        if any(fnmatch.fnmatchcase(w, z if z.startswith("/") else "*/" + z) for w in wege):
            return True
    return False


def wie_liste(zeilen):
    """system-ausnahmen.txt nennt Pfade ohne oder mit Schrägstrich vorn. Dazu, was sammeln.sh immer auslässt"""
    return "\n".join(["/" + z.strip().strip("/") for z in zeilen] + ["*.gguf", "*.safetensors", "*.ckpt", "node_modules", ".venv", "__pycache__"])


CHROMIUM = {"Cache", "Code Cache", "GPUCache", "GPUPersistentCache", "Shared Dictionary", "DawnCache", "DawnGraphiteCache", "DawnWebGPUCache", "GrShaderCache", "ShaderCache", "GraphiteDawnCache"}


def zwischenspeicher(basis, k):
    """Nur, was sicher einer ist: vom Programm so gekennzeichnet, von Flatpak oder Snap so festgelegt oder der von Chromium und seinen Verwandten.
    Der Name allein genügt nicht"""
    p, t = os.path.join(basis, k), k.split("/")
    if os.path.islink(p) or not os.path.isdir(p):
        return False
    if t[:2] == [".var", "app"] and t[3:] == ["cache"] or t[0] == "snap" and t[3:] == [".cache"]:
        return True
    try:
        with open(os.path.join(p, "CACHEDIR.TAG"), "rb") as f:
            if f.read(43) == b"Signature: 8a477f597d28d172789f06886806bc55":
                return True
    except OSError:
        pass
    oben = os.path.dirname(p)
    if t[-1] == "CacheStorage" and len(t) > 1 and t[-2] == "Service Worker":
        oben = os.path.dirname(oben)
    elif t[-1] not in CHROMIUM:
        return False
    return any(os.path.isfile(os.path.join(oben, x)) for x in ("Preferences", "Local State"))


def zusaetzlich(basis, pfade, damals):
    """Was es heute gibt und im Stand nicht: [(Pfad, Ordner war im Stand leer)], jeweils nur das Oberste. damals: alle Pfade im Stand"""
    voll = {os.path.dirname(x) for x in damals}
    aus, offen = [], list(pfade)
    while offen:
        k = offen.pop()
        p = os.path.join(basis, k)
        if not os.path.lexists(p):
            continue
        if k not in damals:
            o = os.path.dirname(k)
            aus.append((k, bool(o) and o in damals and o not in voll))
        elif os.path.isdir(p) and not os.path.islink(p):
            with contextlib.suppress(OSError):
                offen += [os.path.join(k, n) for n in os.listdir(p)]
    return sorted(aus)


def abweichungen(heim, gruppen_, system, damals, listen, halb):
    """Vergleicht das Heutige mit dem Stand. Rückgabe {"fragen": [(Pfad, Grund)], "weg": [Pfad]}
    fragen: fehlt im Stand, war aber vielleicht nur nicht gesichert. Dann entscheidet der Benutzer. weg: kommt in die Ablage, weil es das damals
    noch nicht gab. listen: {"ausschluss.txt": [...], ...} von damals, None = unbekannt. halb: Der Stand ist unvollständig"""
    aus = {"fragen": [], "weg": []}
    for k, leer in zusaetzlich(heim, [p for g in gruppen_ for p in g["pfade"] + g["weg"]], damals):
        p = heim + "/" + k
        if zwischenspeicher(heim, k):
            continue
        if listen and (ausgeschlossen(p, "\n".join(listen["ausschluss.txt"])) or any((p + "/").startswith(c.rstrip("/") + "/") for c in listen["container.txt"])):
            aus["fragen"].append((k, txt("war von der Sicherung ausgeschlossen")))
        elif halb:
            aus["fragen"].append((k, txt("fehlt vielleicht nur, weil der Stand unvollständig ist")))
        elif not listen:
            aus["fragen"].append((k, txt("unklar, ob es das damals schon gab")))
        elif leer:
            aus["fragen"].append((k, txt("der Ordner war in der Sicherung leer, vielleicht lag er auf einem anderen Laufwerk")))
        else:
            aus["weg"].append(k)
    for z in (listen or {}).get("system-ausnahmen.txt", []):
        for x in (x for k in system for x in SYSTEM[k][1]):
            m = "/" + z.strip("/")
            if m.startswith("/" + x + "/") or fnmatch.fnmatchcase("/" + x + "/", m.rstrip("*") + "*") and "*" in m:
                aus["fragen"].append((m, txt("war von der Sicherung ausgeschlossen")))
    return aus


LISTEN = ("ausschluss.txt", "container.txt", "system-ausnahmen.txt")


def listen_lesen(strom):
    """Die Listen von damals aus dem Systemteil (tar), als JSON-Zeile. Sie stehen weit vorn, danach ist Schluss. Aus der Cloud käme sonst alles"""
    aus = {}
    try:
        with tarfile.open(fileobj=strom, mode="r|") as t:
            for i in t:
                n = i.name.removeprefix("./")
                if n.startswith("etc/sicherung/") and n[14:] in LISTEN and i.isfile():
                    aus[n[14:]] = [z.strip() for z in t.extractfile(i).read().decode("utf-8", "replace").splitlines() if z.strip() and not z.startswith("#")]
                elif n > "etc/sicherung0" and aus:      # sammeln.sh sortiert
                    break
    except (tarfile.TarError, OSError):
        return json.dumps({"listen": None})
    return json.dumps({"listen": {n: aus.get(n, []) for n in LISTEN} if "ausschluss.txt" in aus and "container.txt" in aus else None})


def listen_aus(text):
    for z in text.splitlines():
        if z.startswith('{"listen"'):
            return json.loads(z)["listen"]
    return None


def gleicher_lauf(staende, stand, systemstand_id):
    """Nur dann gelten die Listen aus dem Systemteil auch für diesen Stand"""
    s, y = (next((x for x in staende if x["id"] == i), None) for i in (stand, systemstand_id))
    return bool(s and y) and not unvollstaendig(y, staende) and 0 <= (zeitpunkt(y) - zeitpunkt(s)).total_seconds() < 86400


def rekursiv(text, heim):
    """Aus dem Inhalt des Homes: welche Ordner ganz durchgesehen werden"""
    oben = [k for k, _ in aus_ls(text, heim) if "/" not in k and einheit(k) == k and not passt(k, NIE)]
    da = {k for k, _ in aus_ls(text, heim)}
    return [o for o in (".config", ".local/share", ".var/app", "snap") if o.split("/")[0] in da] + sorted(oben)


def zeitpunkt(s):
    return datetime.fromisoformat(re.sub(r"\.\d+", "", s["time"]).replace("Z", "+00:00"))


def systemstand(staende, stand):
    """Der Systemteil aus demselben Lauf: der erste danach auf demselben Rechner, sonst der letzte davor"""
    s = next(x for x in staende if x["id"] == stand)
    alle = sorted((x for x in staende if "system" in (x.get("tags") or []) and x["hostname"] == s["hostname"]), key=zeitpunkt)
    danach = [x for x in alle if zeitpunkt(x) >= zeitpunkt(s) and (zeitpunkt(x) - zeitpunkt(s)).total_seconds() < 86400]
    davor = [x for x in alle if zeitpunkt(x) < zeitpunkt(s)]
    return danach[0]["id"] if danach else davor[-1]["id"] if davor else ""


def plan_machen(gewaehlt, system, stand, zeit, sysstand, modus="exakt", behalten=()):
    return {"modus": modus, "behalten": list(behalten), "stand": stand, "zeit": zeit, "systemstand": sysstand, "namen": [g["name"].split(":")[0] for g in gewaehlt] + [SYSTEM[k][0] for k in system],
            "pfade": [p for g in gewaehlt for p in g["pfade"]], "weg": [p for g in gewaehlt for p in g["weg"]], "system": system, "groesse": sum(g["groesse"] for g in gewaehlt)}


HALB = txt("⚠️ Dieser Stand ist unvollständig, zum Beispiel weil die Sicherung unterbrochen wurde. Einzelne Einstellungen können danach fehlen. Besser ist ein anderer Stand.")


def groesse(n):
    return f"{n / 1e6:.1f} MB" if n >= 1e5 else f"{n / 1e3:.0f} kB"


def fragen(ziel):
    """Im Terminal. Jede Abfrage des Archivs geht über sicherung.sh und verlangt das Linux-Passwort"""
    def hol(*a, **k):
        # Mit Plan auf der Eingabe muss die Ausgabe im Terminal bleiben, sonst hält sicherung.sh das für einen Aufruf ohne Terminal
        p = subprocess.run(["/usr/local/bin/sicherung.sh", *a], stdout=None if "input" in k else subprocess.PIPE, text=True, check=False, **k)
        if p.returncode:
            sys.exit(p.returncode)
        return p.stdout

    def zahlen(frage, bis):
        while True:
            t = input(frage + " ").replace(",", " ").split()
            if all(x.isdigit() and 1 <= int(x) <= bis for x in t):
                return [int(x) - 1 for x in dict.fromkeys(t)]
    heim = os.path.expanduser("~")
    alle = json.loads(hol("zurueckdrehen-liste", ziel) or "[]")
    quelle = "cloud" if ziel == "cloud" else "home"
    st = sorted((s for s in alle if quelle in (s.get("tags") or [])), key=zeitpunkt, reverse=True)[:60]
    if not st:
        sys.exit(txt("Hier gibt es noch keinen Stand von deinem Home."))
    for i, s in enumerate(st, 1):
        print(f"{i:4}  {zeitpunkt(s).astimezone().strftime(txt('%d.%m.%Y, %H:%M Uhr'))}  {s['hostname']}" + ("  ⚠️ " + txt("unvollständig") if unvollstaendig(s, alle) else ""))
    w = zahlen(txt("Welcher Stand? Nummer:"), len(st))
    if len(w) != 1:
        sys.exit(txt("Nichts geändert."))
    s = st[w[0]]
    if unvollstaendig(s, alle):
        print(HALB)
    sysstand = systemstand(alle, s["id"])
    text = hol("zurueckdrehen-liste", ziel, s["id"], sysstand)
    damals = aus_ls(text, heim)
    g = gruppen(damals, heute(heim))
    system = list(SYSTEM) if sysstand else []
    if not g and not system:
        sys.exit(txt("In diesem Stand sind keine Einstellungen enthalten."))
    for i, x in enumerate(g, 1):
        print(f"{i:4}  {x['name']}  ({groesse(x['groesse'])})" + ("  ⚠️ " + txt("mit Daten") if x["art"] == "daten" else ""))
    for i, k in enumerate(system, len(g) + 1):
        print(f"{i:4}  {txt('System')}: {SYSTEM[k][0]}")
    print(txt("⚠️ Bei „mit Daten“ werden auch Lesezeichen, Mails, Spielstände oder Ähnliches zurückgedreht. Was seitdem dazukam, fehlt dann."))
    w = zahlen(txt("Was zurückdrehen? Nummern mit Leerzeichen, leer = abbrechen:"), len(g) + len(system))
    if not w:
        sys.exit(txt("Nichts geändert."))
    zeit = zeitpunkt(s).astimezone().strftime("%d.%m.%Y %H:%M")
    wahl = [g[i] for i in w if i < len(g)], [system[i - len(g)] for i in w if i >= len(g)]
    print("\n" + txt("Sehe nach, was sich seitdem geändert hat ..."))
    ab = abweichungen(heim, *wahl, {k for k, _ in damals}, listen_aus(text) if gleicher_lauf(alle, s["id"], sysstand) else None, unvollstaendig(s, alle))
    modus, behalten = "exakt", []
    if ab["weg"]:
        print(txt("Das gab es damals noch nicht. Es kommt in die Ablage und ist danach nicht mehr aktiv:"))
        aufzaehlen(ab["weg"])
    if ab["fragen"]:
        print(txt("⚠️ Diese Dateien fehlen in der Sicherung:"))
        aufzaehlen([f"{k} ({grund})" for k, grund in ab["fragen"]])
        print("  1  " + txt("Genau wie gesichert (empfohlen): Sie kommen in die Ablage und fehlen dem Programm danach"))
        print("  2  " + txt("Auf dem heutigen Stand behalten: Das Programm bekommt eine Mischung aus Alt und Neu und kann damit Probleme haben"))
        w = zahlen(txt("1 oder 2, leer = abbrechen:"), 2)
        if len(w) != 1:
            sys.exit(txt("Nichts geändert."))
        if w[0] == 1:
            modus, behalten = "behalten", [k for k, _ in ab["fragen"] if not k.startswith("/")]
    plan = plan_machen(*wahl, s["id"], zeit, sysstand, modus, behalten)
    print("\n" + ", ".join(plan["namen"]))
    print(txt("Geholt wird jetzt, ausgetauscht beim nächsten Neustart vor der Anmeldung. Der jetzige Zustand kommt in die Ablage und bleibt dort, bis du ihn löschst."))
    if input(txt("Weiter?") + " [j/N] ")[:1].lower() not in ("j", "y"):
        sys.exit(txt("Nichts geändert."))
    sys.stdout.flush()
    hol("zurueckdrehen-holen", ziel, input=json.dumps(plan))


def aufzaehlen(namen, bis=30):
    for n in namen[:bis]:
        print("    " + n)
    if len(namen) > bis:
        print("    " + txt("und {0} weitere").format(len(namen) - bis))


def ja(frage):
    return input(frage + " [j/N] ")[:1].lower() in ("j", "y")


def ablage_zeigen():
    alle = register()
    if not alle:
        print(txt("In der Ablage liegt nichts."))
    for e in alle:
        gilt, liegt = eintrag_text(e)
        zuerst = im_weg(e, alle)
        print(f"{e['id']}  {', '.join(e['namen'])}\n    {gilt}\n    {txt('In der Ablage')}: {liegt}" + (f", {groesse(e['groesse'])}" if e["groesse"] else ""))
        if zuerst:
            print("    " + txt("Vorher ist {0} an der Reihe").format(zuerst["id"]))


def fragen_wechsel(nr):
    """Rückgängig oder wieder anwenden im Terminal: warnen, Betroffenes nennen, Sicherung anbieten"""
    alle = register()
    if not nr:
        geht = [e for e in alle if e["lage"] == "eingespielt" and not im_weg(e, alle)]
        if not geht:
            sys.exit(txt("Hier gibt es nichts rückgängig zu machen."))
        nr = max(geht, key=lambda e: e["wechsel"])["id"]
    e, gesehen = eintrag(nr), ""
    print(", ".join(e["namen"]) + "\n" + eintrag_text(e)[0])
    liste = aenderungen(e)
    while True:
        print("\n" + warnung(e, liste))
        if liste or liste is None:
            aufzaehlen([f"{k} ({ART[a]})" for k, a in liste or []])
            print(hinweis_ablage())
            if ja(txt("Jetzt zuerst sichern?")):
                if subprocess.run(["/usr/local/bin/sicherung.sh", "zurueckdrehen-sichern"], check=False).returncode:
                    sys.exit(txt("Die Sicherung hat nicht geklappt. Es wurde nichts geändert."))
                print(txt("Gesichert. Was von der Sicherung ausgeschlossen ist, liegt danach nur in der Ablage."))
        if not ja(txt("Beim nächsten Neustart den Zustand aus der Ablage wieder einsetzen?")):
            sys.exit(txt("Nichts geändert."))
        p = subprocess.run(["/usr/local/bin/sicherung.sh", "zurueckdrehen-wechseln", nr, gesehen], stdout=subprocess.PIPE, text=True, check=False)
        if p.returncode != 4:
            print(p.stdout, end="")
            sys.exit(p.returncode)
        gesehen, liste = systemteil_geaendert(p.stdout)


def systemteil_geaendert(text):
    """Antwort von wechseln(): (Prüfsumme, Liste wie von geaendert())"""
    summe, *zeilen = text.splitlines()
    return summe, [tuple(json.loads(z)) for z in zeilen]


def main():
    was, rest = (sys.argv[1:] + [""])[0], sys.argv[2:]
    try:
        # Im Ordner eines Eintrags, aufgerufen von im_ort()
        if was == "tauschen" and len(rest) == 1:
            tauschen(rest[0])
        elif was == "empfangen" and len(rest) == 1:
            empfangen(rest[0])
        elif was == "system-empfangen" and len(rest) == 1:
            system_empfangen(rest[0])
        elif was == "merken" and len(rest) == 1:
            print(merken(rest[0]))
            os.sync()
        elif was == "zeigen" and len(rest) == 1:
            print(json.dumps(lesen(f"./inhalt-{rest[0]}.json")))
        elif was == "geaendert" and len(rest) == 1:      # was seit dem Einsetzen anders ist
            damals = lesen("./inhalt-" + {"vor": "neu", "zurueck": "alt"}[rest[0]] + ".json")
            for k, art in geaendert("/", damals) if damals is not None else []:
                print(json.dumps(["/" + k, art]))
        elif was == "kopieren" and len(rest) == 1:
            heraus_kopieren(rest[0])
        elif was == "ergebnis":      # welcher Zustand gilt, leer = nie ausgetauscht, danach die Pfade
            print((lesen("./ergebnis.json") or {}).get("richtung", ""), *Austausch(".").pfade, sep="\n")
        # Als root, aus verwalten.sh, einrichten.sh und vom Dienst
        elif was == "start":
            start()
        elif was == "pruefen":      # Stand, Stand des Systemteils, dann die Pfade, mit NUL getrennt
            p = plan_pruefen(sys.stdin.read(2_000_000))
            sys.stdout.write("\0".join([p["stand"], p["systemstand"] if p["system"] else "", *p["pfade"]]) + "\0")
        elif was == "holen" and len(rest) == 4:
            holen(*rest)
        elif was == "vormerken" and len(rest) == 5:
            vormerken(*rest)
        elif was == "reste" and len(rest) == 1:
            reste_weg(rest[0])
        elif was == "heilen":
            heilen()
        elif was == "wechseln" and rest:
            wechseln(rest[0], (rest[1:] + [""])[0])
        elif was == "verwerfen":
            verwerfen()
        elif was == "entfernen" and len(rest) == 1:
            entfernen(rest[0])
        elif was == "herausholen" and len(rest) == 1:
            herausholen(rest[0])
        # Im Dienst
        elif was == "listen":
            print(listen_lesen(sys.stdin.buffer))
        elif was == "ordner" and len(rest) == 1:      # Ausgabe von restic ls auf stdin, gibt mit NUL getrennt die ganz zu lesenden Ordner
            sys.stdout.write("".join(f"{rest[0]}/{o}\0" for o in rekursiv(sys.stdin.read(), rest[0])))
        # Als der Benutzer selbst
        elif was == "fragen" and len(rest) == 1:
            fragen(rest[0])
        elif was == "rueckgaengig":
            fragen_wechsel((rest or [""])[0])
        elif was == "ablage":
            ablage_zeigen()
        elif was == "loeschen" and len(rest) == 1:
            e = eintrag(rest[0])
            print(", ".join(e["namen"]) + "\n" + txt("In der Ablage") + ": " + eintrag_text(e)[1])
            if not ja(txt("⚠️ Endgültig löschen? Dieser Zustand lässt sich danach nicht mehr zurückholen. Was gerade gilt, bleibt.")):
                sys.exit(txt("Nichts geändert."))
            sys.exit(subprocess.run(["/usr/local/bin/sicherung.sh", "zurueckdrehen-entfernen", rest[0]], check=False).returncode)
        elif was == "neues":
            neues((rest or [""])[0])
        elif was == "lage":
            print(lage_text(lage()) or txt("Es ist nichts zurückgedreht oder vorgemerkt."))
        else:
            sys.exit(__doc__)
    except (Problem, OSError) as x:
        sys.exit(str(x))


if __name__ == "__main__":
    main()
