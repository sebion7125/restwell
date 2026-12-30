#!/usr/bin/env python3
"""Einstellungen auf einen früheren Stand zurückdrehen.
Geholt wird im laufenden Betrieb in einen Zwischenordner, ausgetauscht erst beim nächsten Start vor der Anmeldung. Sonst überschriebe der
laufende Desktop alles gleich wieder. Der Zwischenordner liegt auf demselben Dateisystem und enthält:
  plan.json       welche Pfade, mit dem Stand, aus dem sie kommen
  neu/            was aus dem Archiv kommt
  alt/            wohin das Bisherige beim Austausch wandert
  spaeter/        was erst nach dem Austausch entstand und beim Rückgängigmachen im Weg war
  beginn.json     was es vor dem Austausch gab. Entsteht unmittelbar davor
  behalten.json   was im Archiv fehlt, ohne dass feststeht, warum. Davon kommt vor dem Austausch eine Kopie nach neu
  richtung        vor oder zurueck
  ergebnis.json   steht erst da, wenn alles fertig ist

Jeder Schritt ist ein Umbenennen, das ganz oder gar nicht geschieht. Aus dem, was da ist, geht hervor, was schon erledigt ist. Deshalb darf
der Austausch an jeder Stelle abbrechen, auch durch Stromausfall: Noch einmal starten setzt ihn fort."""
import ctypes
import errno
import fcntl
import fnmatch
import json
import os
import pwd
import re
import shutil
import stat
import subprocess
import sys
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


def umbenennen(von, nach):
    """Wie os.rename, überschreibt aber nie etwas, auch nichts, das erst in diesem Augenblick entsteht (renameat2 mit RENAME_NOREPLACE)"""
    try:
        if not ctypes.CDLL(None, use_errno=True).renameat2(-100, os.fsencode(von), -100, os.fsencode(nach), 1):
            return
        nr = ctypes.get_errno()
    except AttributeError:
        nr = errno.ENOSYS
    if nr in (errno.ENOSYS, errno.EINVAL) and not os.path.lexists(nach):      # Das Dateisystem kann es nicht, zum Beispiel NFS
        os.rename(von, nach)
    elif nr in (errno.ENOSYS, errno.EINVAL, errno.EEXIST):
        raise Problem(txt("{0} hat sich während des Austauschs geändert.").format(nach))
    else:
        raise OSError(nr, os.strerror(nr), von)


def verschieben(von, nach):
    os.makedirs(os.path.dirname(nach), mode=0o700, exist_ok=True)
    umbenennen(von, nach)
    ordner_sichern(os.path.dirname(nach))
    ordner_sichern(os.path.dirname(von))


KOPIE_MAX, KOPIE_ZEIT = 200_000_000, 8      # Bytes und Sekunden, denn so lange wartet die Anmeldung


def kopieren(paare):
    """[(von, nach)] mit allem darunter. Kleines zuerst als echte Kopie. Was die Grenzen sprengt, wird ein zweiter Name für dieselbe Datei
    (Hardlink): Das schützt noch vor dem Löschen, nicht mehr vor dem Ändern"""
    dateien, ordner, offen = [], [], list(paare)
    while offen:
        von, nach = offen.pop()
        s = os.lstat(von)
        if stat.S_ISDIR(s.st_mode):
            os.mkdir(nach, 0o700)
            ordner.append((von, nach, s))
            offen += [(os.path.join(von, n), os.path.join(nach, n)) for n in os.listdir(von)]
        elif stat.S_ISREG(s.st_mode):
            dateien.append((von, nach, s))
        elif stat.S_ISLNK(s.st_mode):
            os.symlink(os.readlink(von), nach)
            eigenschaften(von, nach, s)
        # Anderes (Sockets, Pipes) legen Programme beim Start selbst an
    ende, rest = time.monotonic() + KOPIE_ZEIT, KOPIE_MAX
    for von, nach, s in sorted(dateien, key=lambda d: d[2].st_size):
        zeit = time.monotonic() < ende
        if zeit and teilen(von, nach):
            eigenschaften(von, nach, s)
        elif zeit and s.st_size <= rest:
            shutil.copyfile(von, nach, follow_symlinks=False)
            eigenschaften(von, nach, s)
            rest -= s.st_size
        else:
            os.link(von, nach, follow_symlinks=False)
    for von, nach, s in reversed(ordner):      # Rechte und Zeiten erst, wenn der Inhalt drin ist
        eigenschaften(von, nach, s)


def teilen(von, nach):
    """Kopie ohne zusätzlichen Platz, das können zum Beispiel btrfs und XFS (FICLONE)"""
    with open(von, "rb") as a, open(nach, "xb") as b:
        try:
            fcntl.ioctl(b.fileno(), 0x40049409, a.fileno())
            return True
        except OSError:
            pass
    os.unlink(nach)
    return False


def eigenschaften(von, nach, s):
    if os.geteuid() == 0:
        os.chown(nach, s.st_uid, s.st_gid, follow_symlinks=False)
    shutil.copystat(von, nach, follow_symlinks=False)


def pfad_gut(p):
    return isinstance(p, str) and p and not p.startswith("/") and "\0" not in p and not {"", ".", ".."} & set(p.split("/"))


class Austausch:
    def __init__(self, ort):
        self.ort = ort
        plan = lesen(os.path.join(ort, "plan.json"))
        if not isinstance(plan, dict) or not os.path.isabs(plan.get("basis", "")) or not all(pfad_gut(p.get("pfad")) for p in plan["punkte"]):
            raise Problem(txt("Der Plan zum Zurückdrehen ist unlesbar."))
        self.basis, self.punkte, self.ausschluss = plan["basis"], plan["punkte"], plan.get("ausschluss", "")

    def wo(self, art, p):
        return os.path.join(self.basis if art == "jetzt" else os.path.join(self.ort, art), p["pfad"])

    def richtung(self):
        try:
            with open(os.path.join(self.ort, "richtung"), encoding="utf-8") as f:
                return f.read().strip()
        except FileNotFoundError:
            return "vor"

    def vor(self, p):
        jetzt, neu, alt = (self.wo(a, p) for a in ("jetzt", "neu", "alt"))
        if p["neu"] and not os.path.lexists(neu) or not p["neu"] and (os.path.lexists(alt) or not self.vorher[p["pfad"]]):
            return      # schon erledigt
        # Was vorher da war, liegt jetzt entweder noch dort oder schon in alt. Alles andere wäre beim Zurück nicht zuzuordnen
        if os.path.lexists(jetzt) == os.path.lexists(alt) and self.vorher[p["pfad"]] or os.path.lexists(jetzt) and not self.vorher[p["pfad"]]:
            raise Problem(txt("{0} hat sich während des Austauschs geändert.").format(jetzt))
        if os.path.lexists(jetzt):
            verschieben(jetzt, alt)
        if p["neu"]:
            verschieben(neu, jetzt)

    def zu_behalten(self, p):
        """Was heute in einem Ordner liegt, im Archiv aber fehlt: nur weg, wenn es das damals nachweislich nicht gab. Sonst war es vielleicht
        ausgeschlossen oder nicht lesbar und existiert nirgends sonst. Genannt wird jeweils nur das Oberste"""
        aus, offen = [], [""]
        jetzt, neu = self.wo("jetzt", p), self.wo("neu", p)
        while offen:
            o = offen.pop()
            j, n = os.path.join(jetzt, o), os.path.join(neu, o)
            if any(os.path.islink(x) or not os.path.isdir(x) for x in (j, n)):
                continue
            namen = os.listdir(j)
            sicher = p.get("ganz") and "CACHEDIR.TAG" not in namen      # davon sichert restic nur die Marke
            for name in namen:
                k = os.path.join(o, name)
                if os.path.lexists(os.path.join(neu, k)):
                    offen.append(k)
                elif not sicher or ausgeschlossen(os.path.join(jetzt, k), self.ausschluss):
                    aus.append(k)
        return aus

    def ergaenzen(self):
        """Kopien von dem, was bleibt, in das Neue legen, solange noch nichts ausgetauscht ist. Das Bisherige behält alles und kommt beim
        Rückgängigmachen genau so wieder"""
        merk = os.path.join(self.ort, "behalten.json")
        for pfad, namen in lesen(merk, {}).items():      # angefangene Kopien von einem Abbruch
            for k in namen:
                rest = os.path.join(self.ort, "neu", pfad, k)
                if os.path.isdir(rest) and not os.path.islink(rest):
                    shutil.rmtree(rest)
                elif os.path.lexists(rest):
                    os.unlink(rest)
        behalten = {p["pfad"]: self.zu_behalten(p) for p in self.punkte if p["neu"]}
        schreiben(merk, json.dumps(behalten))
        kopieren([(os.path.join(self.basis, pfad, k), os.path.join(self.ort, "neu", pfad, k)) for pfad, namen in behalten.items() for k in namen])
        os.sync()

    def zurueck(self, p):
        jetzt, neu, alt = (self.wo(a, p) for a in ("jetzt", "neu", "alt"))
        if self.vorher[p["pfad"]] and not os.path.lexists(alt):
            return      # Das Bisherige ist schon zurück oder war nie weg. Ohne diese Prüfung ginge es beim Fortsetzen wieder weg
        if p["neu"] and not os.path.lexists(neu) and os.path.lexists(jetzt):
            verschieben(jetzt, neu)      # samt allem, was seitdem geändert wurde
        if os.path.lexists(alt):
            if os.path.lexists(jetzt):
                weg, i = self.wo("spaeter", p), 2
                while os.path.lexists(weg):
                    weg, i = f"{self.wo('spaeter', p)}.{i}", i + 1
                verschieben(jetzt, weg)
            verschieben(alt, jetzt)

    def wege_pruefen(self):
        """Führt ein Ordner auf dem Weg woandershin, träfe der Austausch fremde Dateien, zum Beispiel Dokumente"""
        if os.path.realpath(self.basis) != self.basis:
            raise Problem(txt("{0} ist eine Verknüpfung auf einen anderen Ordner. Das lässt sich so nicht zurückdrehen.").format(self.basis))
        for p in self.punkte:
            for art in ("jetzt", "neu", "alt", "spaeter"):
                # In der Ablage auch neu, alt und spaeter selbst
                o, tiefe = os.path.dirname(self.wo(art, p)), p["pfad"].count("/") + (art != "jetzt")
                for _ in range(tiefe):
                    if os.path.islink(o):
                        raise Problem(txt("{0} ist eine Verknüpfung auf einen anderen Ordner. Das lässt sich so nicht zurückdrehen.").format(o))
                    o = os.path.dirname(o)

    def laufen(self):
        """Führt aus, was vorgemerkt ist, oder setzt es fort. True = Ziel erreicht, False = gescheitert und alles wieder wie vorher"""
        beginn = os.path.join(self.ort, "beginn.json")
        self.vorher = lesen(beginn)
        if self.vorher is None and self.richtung() != "vor":      # noch gar nichts ausgetauscht
            self.fertig("zurueck")
            return True
        self.wege_pruefen()      # unmittelbar vorher, denn seit dem Holen kann sich das geändert haben
        if self.vorher is None:
            for p in self.punkte:
                if p["neu"] and not os.path.lexists(self.wo("neu", p)):
                    raise Problem(txt("Im Zwischenordner fehlt {0}. Es wurde nichts ausgetauscht.").format(p["pfad"]))
            self.vorher = {p["pfad"]: os.path.lexists(self.wo("jetzt", p)) for p in self.punkte}
            try:
                self.ergaenzen()
            except PermissionError as x:
                raise Problem(txt("{0} fehlt in diesem Sicherungsstand und lässt sich nicht kopieren, vermutlich gehört es einem anderen Benutzer. Es wurde nichts ausgetauscht.")
                              .format(x.filename)) from x
            schreiben(beginn, json.dumps(self.vorher))
        grund = ""
        if self.richtung() == "vor":
            try:
                for p in self.punkte:
                    self.vor(p)
                self.fertig("vor")
                return True
            except (OSError, Problem) as x:
                grund = str(x)
                schreiben(os.path.join(self.ort, "grund"), grund)
                schreiben(os.path.join(self.ort, "richtung"), "zurueck")
        for p in reversed(self.punkte):
            self.zurueck(p)
        try:
            with open(os.path.join(self.ort, "grund"), encoding="utf-8") as f:
                grund = f.read()
        except FileNotFoundError:
            pass
        self.fertig("zurueck", grund)
        return not grund

    def bleibt(self):
        return any(lesen(os.path.join(self.ort, "behalten.json"), {}).values())

    def fertig(self, richtung, grund=""):
        schreiben(os.path.join(self.ort, "ergebnis.json"), json.dumps({"richtung": richtung, "grund": grund, "zeit": time.time()}))


def rueckgaengig_vormerken(ort):
    """Danach macht der nächste Start den Austausch rückgängig"""
    e = lesen(os.path.join(ort, "ergebnis.json"))
    if not e or e["richtung"] != "vor":
        raise Problem(txt("Hier gibt es nichts rückgängig zu machen."))
    schreiben(os.path.join(ort, "richtung"), "zurueck")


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
LAGE = "/etc/sicherung/zurueck-stand.json"      # für alle lesbar, ohne Geheimnisse
KENNUNG = re.compile(r"[0-9a-f]{8,64}")
HIER = os.path.realpath(__file__)


def erlaubt(p):
    return pfad_gut(p) and einheit(p) == p and not passt(p, NIE)


def plan_pruefen(text):
    """Der Plan kommt aus der Oberfläche oder dem Terminal: {stand, zeit, systemstand, namen, pfade, weg, system, groesse}"""
    try:
        p = json.loads(text)
        gut = (KENNUNG.fullmatch(p["stand"]) and isinstance(p["zeit"], str) and all(isinstance(n, str) and len(n) < 200 for n in p["namen"]) and len(p["namen"]) < 500
               and all(erlaubt(x) for x in p["pfade"] + p["weg"]) and not set(p["pfade"]) & set(p["weg"]) and set(p["system"]) <= set(SYSTEM)
               and isinstance(p.get("bleibt", False), bool) and (not p["system"] or KENNUNG.fullmatch(p["systemstand"])) and isinstance(p["groesse"], int) and (p["pfade"] or p["system"]))
    except (ValueError, KeyError, TypeError):
        gut = False
    if not gut:
        raise Problem(txt("Der Plan zum Zurückdrehen ist unlesbar."))
    return p


def ablage(heim):
    return os.path.join(heim, ".local/state/sicherung/zurueck")


def empfangen(text):
    """Läuft als der Benutzer selbst: tar von stdin in einen neuen Zwischenordner legen. Gibt dessen Namen aus"""
    p, heim = plan_pruefen(text), os.path.realpath(os.path.expanduser("~"))
    oben = ablage(heim)
    os.makedirs(oben, mode=0o700, exist_ok=True)
    frei = os.statvfs(oben)
    if frei.f_bavail * frei.f_frsize < p["groesse"] * 1.1 + 1e9:
        raise Problem(txt("Im Home ist dafür nicht genug Platz frei."))
    ort = os.path.join(oben, time.strftime("%Y-%m-%d_%H%M%S"))
    os.makedirs(ort + "/neu", mode=0o700)
    with open(ort + "/CACHEDIR.TAG", "w", encoding="ascii") as f:      # damit es nicht selbst gesichert wird
        f.write("Signature: 8a477f597d28d172789f06886806bc55\n")
    try:
        if subprocess.run(["tar", "-x", "-p", "-C", ort + "/neu", "--no-same-owner", "--delay-directory-restore"], check=False).returncode:
            raise Problem(txt("Das Holen aus dem Archiv hat nicht geklappt."))
        fertig_machen(ort, heim, p["pfade"], p["weg"])
    except (OSError, Problem):
        shutil.rmtree(ort, ignore_errors=True)      # nur das eben Geholte, das vorige "Rückgängig" bleibt möglich
        raise
    print(ort)


def aufraeumen(ort):
    """Nur das letzte Zurückdrehen lässt sich rückgängig machen. Ältere Zwischenordner gehen erst weg, wenn der neue ganz da ist"""
    oben = os.path.dirname(ort)
    for alt in os.listdir(oben):
        if alt != os.path.basename(ort) and re.fullmatch(r"\d{4}-\d\d-\d\d_\d{6}", alt):
            shutil.rmtree(os.path.join(oben, alt), ignore_errors=True)


def fertig_machen(ort, basis, pfade, weg, ganz=(), ausschluss=""):
    """ganz: Pfade, von denen damals nachweislich alles gesichert wurde, was nicht in ausschluss steht. Das geht nur beim Systemteil. Im Home
    fehlt auch, was in eingehängten Laufwerken lag oder in Containern, und welche es damals gab, steht in keinem Stand"""
    punkte = [{"pfad": x, "neu": True, "ganz": x in ganz} for x in pfade] + [{"pfad": x, "neu": False} for x in weg]
    schreiben(os.path.join(ort, "plan.json"), json.dumps({"basis": basis, "punkte": punkte, "ausschluss": ausschluss}))
    Austausch(ort).wege_pruefen()
    for x in punkte:
        if x["neu"] and not os.path.lexists(os.path.join(ort, "neu", x["pfad"])):
            raise Problem(txt("Aus dem Archiv kam nicht alles an, es fehlt {0}.").format(x["pfad"]))
        da = os.path.dirname(os.path.join(basis, x["pfad"]))      # Umbenennen geht nur innerhalb eines Dateisystems
        while not os.path.isdir(da):
            da = os.path.dirname(da)
        if os.stat(da).st_dev != os.stat(ort).st_dev:
            raise Problem(txt("{0} liegt auf einem anderen Laufwerk. Das lässt sich so nicht zurückdrehen.").format(x["pfad"]))
    os.sync()      # Vorgemerkt wird erst, wenn die Daten wirklich auf der Platte sind


def system_empfangen(text):
    """Läuft als root: dateien.tar von stdin, benutzt wird nur Ausgewähltes. Auf demselben Dateisystem wie /etc"""
    p = plan_pruefen(text)
    ort = os.path.join(MARKE_ORT, time.strftime("%Y-%m-%d_%H%M%S"))
    os.makedirs(ort + "/neu", mode=0o700)
    pfade = [x for k in p["system"] for x in SYSTEM[k][1]]
    try:
        # Drei tar lesen gleichzeitig mit: Eins prüft alles, eins entpackt das Gewählte, eins die eigenen Ausnahmen, die es nicht geben muss.
        # Eins allein könnte "fehlt" nicht von "beschädigt" unterscheiden, und alles abzulegen könnte die Systemplatte füllen
        liste, regeln, eigene = ort + "/liste", "etc/sicherung/system-ausnahmen.txt", ort + "/eigene"
        with open(liste, "xb") as f, open(eigene, "xb") as g, \
                subprocess.Popen(["tar", "-t", "-R"], stdin=subprocess.PIPE, stdout=f, stderr=subprocess.DEVNULL, env={**os.environ, "LC_ALL": "C"}) as pruefer, \
                subprocess.Popen(["tar", "-x", "-p", "-C", ort + "/neu", "--acls", "--xattrs", *pfade], stdin=subprocess.PIPE, stderr=subprocess.DEVNULL) as auspacker, \
                subprocess.Popen(["tar", "-x", "-O", regeln], stdin=subprocess.PIPE, stdout=g, stderr=subprocess.DEVNULL) as leser:
            alle = [pruefer.stdin, auspacker.stdin, leser.stdin]
            offen = list(alle)
            while offen and (stueck := sys.stdin.buffer.read(1 << 20)):
                for g in list(offen):
                    try:
                        g.write(stueck)
                    except BrokenPipeError:
                        offen.remove(g)
            for g in alle:
                try:
                    g.close()
                except BrokenPipeError:
                    pass
        with open(liste, encoding="utf-8", errors="replace") as f:
            da = [re.sub(r"^block \d+: ", "", z.rstrip("\n")).rstrip("/") for z in f]
        with open(eigene, encoding="utf-8", errors="replace") as f:
            ausnahmen = ["/" + z.strip().lstrip("/") for z in f if z.strip() and not z.startswith("#")]
        os.unlink(liste)
        os.unlink(eigene)
        # Endet das Archiv genau zwischen zwei Dateien, meldet tar keinen Fehler. Dann fehlt aber der Schluss aus Nullen
        if pruefer.returncode or not da or da[-1] != "** Block of NULs **":
            raise Problem(txt("Die gesicherten Systemeinstellungen sind beschädigt. Es wurde nichts geändert."))
        fehlt = [x for x in pfade if x not in da]
        if fehlt:
            raise Problem(txt("In diesem Stand gibt es {0} nicht. Es wurde nichts geändert.").format(", ".join("/" + x for x in fehlt)))
        if auspacker.returncode or leser.returncode and regeln in da:
            raise Problem(txt("Die gesicherten Systemeinstellungen ließen sich nicht entpacken. Es wurde nichts geändert."))
        # Hier steht fest, was fehlen darf: die eigenen Ausnahmen und was sammeln.sh immer auslässt
        ausnahmen = "\n".join(ausnahmen + ["*.gguf", "*.safetensors", "*.ckpt", "node_modules", ".venv", "__pycache__"])
        fertig_machen(ort, "/", pfade, [], pfade, ausnahmen)
    except (OSError, Problem):
        shutil.rmtree(ort, ignore_errors=True)
        raise
    print(ort)


# --- Vormerken und beim Start ausführen (root) --------------------------------------------------------
def als(name):
    if not name:
        return {}
    k = pwd.getpwnam(name)
    return {"user": k.pw_uid, "group": k.pw_gid, "extra_groups": [], "env": {"PATH": "/usr/bin:/bin", "HOME": k.pw_dir, "LC_ALL": "C.UTF-8"}, "cwd": "/"}


def lage_schreiben(lage, w, grund=""):
    schreiben(LAGE, json.dumps({"lage": lage, "grund": grund[-500:], "namen": w["namen"], "stand": w["stand"], "zeit": time.time(), "richtung": w["richtung"],
                                "benutzer": w["benutzer"], "orte": w["orte"], "bleibt": bool(w.get("bleibt"))}))
    os.chmod(LAGE, 0o644)


def vormerken(benutzer, text, ort_home, ort_system):
    p = plan_pruefen(text)
    w = {"benutzer": benutzer, "orte": {k: o for k, o in (("system", ort_system), ("home", ort_home)) if o}, "versuche": 0, "richtung": "vor", "namen": p["namen"], "stand": p["zeit"],
         "bleibt": p.get("bleibt", False)}
    schreiben(MARKE, json.dumps(w))      # vor der Anzeige: Bricht es dazwischen ab, stimmt die Anzeige spätestens nach dem nächsten Start
    lage_schreiben("wartet", w)
    for art in ("system", "home"):
        # auch wenn dieser Teil diesmal nicht dabei ist: Sein altes "Rückgängig" gibt es nicht mehr
        leer = os.path.join(MARKE_ORT if art == "system" else ablage(pwd.getpwnam(benutzer).pw_dir), "-")
        subprocess.run([sys.executable, "-I", HIER, "aufraeumen", w["orte"].get(art, leer)], check=False, stderr=subprocess.DEVNULL, **als(benutzer if art == "home" else ""))


def heilen():
    """Steht in der Anzeige "vorgemerkt", obwohl es keine Vormerkung gibt, war der Strom genau dazwischen weg (bis Testversion 31 möglich).
    Was wirklich geschah, steht in den Zwischenordnern. True = die Anzeige war falsch"""
    w = lesen(LAGE)
    if os.path.exists(MARKE) or not w or w["lage"] not in ("wartet", "unfertig"):
        return False
    aus = set()
    for art, ort in w["orte"].items():
        p = subprocess.run([sys.executable, "-I", HIER, "ergebnis", ort], capture_output=True, text=True, check=False, **als(w["benutzer"] if art == "home" else ""))
        aus.add(p.stdout.strip() if not p.returncode else "")
    lage_schreiben("verworfen" if aus <= {""} else "eingespielt" if aus == {"vor"} else "zurueck" if aus == {"zurueck"} else "aufgegeben", w)
    return True


def rueckgaengig():
    heilen()
    w = lesen(LAGE)
    if os.path.exists(MARKE) or not w or w["lage"] not in ("eingespielt", "aufgegeben"):
        raise Problem(txt("Hier gibt es nichts rückgängig zu machen."))
    w = {**{k: w[k] for k in ("benutzer", "orte", "namen", "stand")}, "versuche": 0, "richtung": "zurueck"}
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
    lage_schreiben("eingespielt" if w["richtung"] == "zurueck" else "verworfen", w)


def tauschen_lassen(w, richtung):
    """Jeder Teil mit den Rechten dessen, dem er gehört, und mit Zeitgrenze. Rückgabe: Fehlertext, leer = gut"""
    fehler = []
    for art, ort in w["orte"].items():
        try:
            p = subprocess.run([sys.executable, "-I", HIER, "tauschen", ort, richtung], capture_output=True, text=True, timeout=GRENZE, check=False,
                               **als(w["benutzer"] if art == "home" else ""))
            if p.returncode:
                fehler.append((p.stdout + p.stderr).strip()[-300:] or txt("Unbekannter Fehler."))
            elif p.stdout.strip() == "bleibt":
                w["bleibt"] = True
        except subprocess.TimeoutExpired:
            fehler.append(txt("Es hat länger als {0} Sekunden gedauert.").format(GRENZE))
        except (OSError, subprocess.SubprocessError, KeyError) as x:
            fehler.append(str(x))
        if fehler and richtung == "vor":
            break      # Es geht ohnehin alles zurück, und so lange wartet die Anmeldung
    return " ".join(dict.fromkeys(fehler))


GRENZE = 30


def start():
    """Vom Dienst vor der Anmeldung. Ganz oder gar nicht: Scheitert ein Teil, geht auch der andere zurück"""
    w = lesen(MARKE)
    if not w:
        return
    w["versuche"] += 1
    if w["versuche"] > 3:      # Die Anmeldung soll nicht bei jedem Start darauf warten
        lage_schreiben("aufgegeben", w, w.get("grund", ""))
        os.unlink(MARKE)
        ordner_sichern(MARKE_ORT)
        return
    schreiben(MARKE, json.dumps(w))
    grund = tauschen_lassen(w, w["richtung"])
    if grund and w["richtung"] == "vor":
        w.update(richtung="zurueck", grund=grund, gescheitert=True)
        schreiben(MARKE, json.dumps(w))
        grund = tauschen_lassen(w, "zurueck")
    if grund:      # nicht einmal zurück: Der nächste Start versucht es noch einmal
        w["grund"] = grund
        schreiben(MARKE, json.dumps(w))
        lage_schreiben("unfertig", w, grund)
        sys.exit(1)
    # Erst das Ergebnis, dann die Vormerkung weg. Bricht es dazwischen ab, läuft der Austausch noch einmal und findet nichts mehr zu tun
    lage_schreiben("gescheitert" if w.get("gescheitert") else "eingespielt" if w["richtung"] == "vor" else "zurueck", w, w.get("grund", ""))
    os.unlink(MARKE)
    ordner_sichern(MARKE_ORT)


def tauschen(ort, richtung):
    a = Austausch(ort)
    if richtung == "zurueck":
        schreiben(os.path.join(ort, "richtung"), "zurueck")
        if os.path.exists(os.path.join(ort, "grund")):
            os.unlink(os.path.join(ort, "grund"))
    gut = a.laufen()
    if shutil.which("restorecon", path="/usr/sbin:/sbin:/usr/bin"):      # SELinux: Kennzeichen des neuen Ortes
        da = [p for p in (a.wo("jetzt", x) for x in a.punkte) if os.path.lexists(p)]
        subprocess.run([shutil.which("restorecon", path="/usr/sbin:/sbin:/usr/bin"), "-R", *da], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if not gut:
        sys.exit(lesen(os.path.join(ort, "ergebnis.json"))["grund"] or 1)
    if richtung == "vor" and a.bleibt():
        print("bleibt")      # für tauschen_lassen


# --- Auswahl ------------------------------------------------------------------------------------------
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
            "gescheitert": txt("Das Zurückdrehen hat nicht geklappt, es ist alles wie vorher: {0} (Stand vom {1})"),
            "aufgegeben": txt("Das Zurückdrehen wurde nach drei Versuchen aufgegeben, vielleicht ist nur ein Teil ausgetauscht. Mit „Rückgängig“ wird alles wie vorher: {0} (Stand vom {1})"),
            "unfertig": txt("Das Zurückdrehen ist nicht fertig, der nächste Neustart versucht es noch einmal: {0} (Stand vom {1})")}[w["lage"]].format(was, w["stand"]) \
        + (f"\n{w['grund']}" if w["grund"] else "") \
        + ("\n" + txt("Einige Einstellungen, die in diesem Stand fehlen, bleiben wie sie sind: Es ist nicht sicher, dass es sie damals noch nicht gab.")
           if w.get("bleibt") and w["richtung"] == "vor" and w["lage"] in ("wartet", "eingespielt") else "")


def neues(gemeldet):
    """Für die Meldung nach der Anmeldung: erste Zeile Kennung und Art, dann der Text. Nichts, wenn es nichts Neues gibt"""
    w = lage()
    if w and w["lage"] not in ("wartet", "verworfen") and str(w["zeit"]) != gemeldet:
        print(w["zeit"], "info" if w["lage"] in ("eingespielt", "zurueck") else "fehler")
        print(lage_text(w))
        if w["lage"] == "eingespielt":
            print(txt("Rückgängig machen kannst du es in Restwell unter „Zurückholen“."))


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


def belegt(heim, stand, systemstand_id, staende, damals, ausschluss, container, weg):
    """Welche der heute vorhandenen, im Stand fehlenden Einträge es damals wirklich nicht gab. Fehlen können sie auch, weil der Stand
    unvollständig ist, weil sie ausgeschlossen waren oder weil nur ein Teil des Homes gesichert wurde. Dann bleiben sie, wie sie sind.
    damals: Inhalt des Standes. ausschluss und container: die Listen von damals, aus dem Systemteil desselben Laufs"""
    s = next((x for x in staende if x["id"] == stand), None)
    y = next((x for x in staende if x["id"] == systemstand_id), None)
    if not s or not y or not damals or unvollstaendig(s, staende) or unvollstaendig(y, staende) or not 0 <= (zeitpunkt(y) - zeitpunkt(s)).total_seconds() < 86400:
        return []
    orte = [p.rstrip("/") + "/" for p in s.get("paths") or []]
    voll = {os.path.dirname(p) for p in damals}      # Ein leerer Ordner könnte ein eingehängtes Laufwerk gewesen sein
    aus = []
    for k in weg:
        p = heim + "/" + k
        o = os.path.dirname(p)
        if (p not in damals and o in voll and o + "/CACHEDIR.TAG" not in damals and any(p.startswith(x) for x in orte)
                and not ausgeschlossen(p, ausschluss) and not any((p + "/").startswith(c.rstrip("/") + "/") for c in container)):
            aus.append(k)
    return aus


def zeitpunkt(s):
    return datetime.fromisoformat(re.sub(r"\.\d+", "", s["time"]).replace("Z", "+00:00"))


def systemstand(staende, stand):
    """Der Systemteil aus demselben Lauf: der erste danach auf demselben Rechner, sonst der letzte davor"""
    s = next(x for x in staende if x["id"] == stand)
    alle = sorted((x for x in staende if "system" in (x.get("tags") or []) and x["hostname"] == s["hostname"]), key=zeitpunkt)
    danach = [x for x in alle if zeitpunkt(x) >= zeitpunkt(s) and (zeitpunkt(x) - zeitpunkt(s)).total_seconds() < 86400]
    davor = [x for x in alle if zeitpunkt(x) < zeitpunkt(s)]
    return danach[0]["id"] if danach else davor[-1]["id"] if davor else ""


def plan_machen(gewaehlt, system, stand, zeit, sysstand):
    return {"stand": stand, "zeit": zeit, "systemstand": sysstand, "namen": [g["name"].split(":")[0] for g in gewaehlt] + [SYSTEM[k][0] for k in system],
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
    g = gruppen(aus_ls(hol("zurueckdrehen-liste", ziel, s["id"]), heim), heute(heim))
    sysstand = systemstand(alle, s["id"])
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
    plan = plan_machen([g[i] for i in w if i < len(g)], [system[i - len(g)] for i in w if i >= len(g)], s["id"], zeit, sysstand)
    print("\n" + ", ".join(plan["namen"]))
    print(txt("Geholt wird jetzt, ausgetauscht beim nächsten Neustart vor der Anmeldung. Das Bisherige bleibt aufgehoben, bis du das nächste Mal etwas zurückdrehst."))
    if input(txt("Weiter?") + " [j/N] ")[:1].lower() not in ("j", "y"):
        sys.exit(txt("Nichts geändert."))
    sys.stdout.flush()
    hol("zurueckdrehen-holen", ziel, input=json.dumps(plan))


def main():
    was, rest = (sys.argv[1:] + [""])[0], sys.argv[2:]
    try:
        if was == "tauschen" and len(rest) == 2:
            tauschen(*rest)
        elif was == "start":
            start()
        elif was == "pruefen":      # für verwalten.sh: Stand, Stand des Systemteils, dann Systemteile und Pfade, mit NUL getrennt
            p = plan_pruefen(sys.stdin.read(2_000_000))
            sys.stdout.write("\0".join([p["stand"], p["systemstand"] if p["system"] else "", *p["pfade"]]) + "\0")
        elif was == "fehlend":      # für verwalten.sh: Stand, Stand des Systemteils, dann was es heute gibt und damals nicht
            p = plan_pruefen(sys.stdin.read(2_000_000))
            sys.stdout.write("\0".join([p["stand"], p["systemstand"], *p["weg"]]) + "\0" if p["weg"] else "")
        elif was == "belegt" and len(rest) > 4:      # im Dienst: HOME STAND SYSTEMSTAND ORDNER_MIT_ABFRAGEN WEG...
            o = rest[3] + "/"
            with open(o + "inhalt", encoding="utf-8") as f:
                damals = {d["path"] for d in map(json.loads, f) if d.get("path")}
            listen = []
            for n in ("ausschluss.txt", "container.txt"):
                with open(o + "damals/etc/sicherung/" + n, encoding="utf-8", errors="replace") as f:
                    listen.append([z.strip() for z in f if z.strip() and not z.startswith("#")])
            print(json.dumps(belegt(rest[0], rest[1], rest[2], lesen(o + "staende"), damals, "\n".join(listen[0]), listen[1], rest[4:])))
        elif was == "nur-belegt" and len(rest) == 2:      # HOME und Plan, das Belegte von stdin
            p, da = plan_pruefen(rest[1]), json.loads(sys.stdin.read().strip() or "[]")
            # Ein Ordner könnte damals ein eingehängtes Laufwerk gewesen sein, die lässt die Sicherung zum Teil aus. Also nur einzelne Dateien
            weg = [k for k in p["weg"] if k in da and (os.path.islink(x := os.path.join(rest[0], k)) or not os.path.isdir(x))]
            print(json.dumps({**p, "weg": weg, "bleibt": len(weg) < len(p["weg"])}))
        elif was == "ergebnis" and len(rest) == 1:
            print((lesen(os.path.join(rest[0], "ergebnis.json")) or {}).get("richtung", ""))
        elif was == "heilen":
            heilen()
        elif was == "empfangen" and len(rest) == 1:
            empfangen(rest[0])
        elif was == "system-empfangen" and len(rest) == 1:
            system_empfangen(rest[0])
        elif was == "aufraeumen" and len(rest) == 1:
            aufraeumen(rest[0])
        elif was == "vormerken" and len(rest) == 4:
            vormerken(*rest)
        elif was == "rueckgaengig":
            rueckgaengig()
        elif was == "verwerfen":
            verwerfen()
        elif was == "fragen" and len(rest) == 1:
            fragen(rest[0])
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
