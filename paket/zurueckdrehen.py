#!/usr/bin/env python3
"""Einstellungen auf einen früheren Stand zurückdrehen. Regeln: docs/zurueckdrehen.md

Geholt wird im laufenden Betrieb, ausgetauscht erst beim nächsten Start vor der Anmeldung. Sonst überschriebe der laufende Desktop alles gleich
wieder. Hier stehen Auswahl, Ablage, Vormerken und Anzeige. Den Austausch selbst macht austausch.py, die Reihenfolge der Schritte regelt
schritte.py, Dateien fasst nur dateien.py an.

Jeder Austausch hat je Teil (Home, System) einen eigenen Ordner in der Ablage. Sie liegt auf demselben Dateisystem wie das Ziel und gehört root,
damit kein Programm hineinkommt. Gearbeitet wird darin trotzdem mit den Rechten des Benutzers: root öffnet ihm nur diesen einen Ordner."""
import contextlib
import ctypes
import fcntl
import fnmatch
import grp
import hashlib
import hmac
import json
import os
import pwd
import re
import stat
import subprocess
import sys
import tarfile
import threading
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import austausch     # noqa: E402
import dateien     # noqa: E402
import schritte     # noqa: E402
from austausch import pfad_gut     # noqa: E402
from dateien import Problem     # noqa: E402
from sprache import txt     # noqa: E402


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


# Weitere Dateien desselben Programms, deren Name allein das nicht verrät
GEHOERT_ZU = {"katevi": "kate", "kateschema": "kate", "katesyntaxhighlighting": "kate", "okularpart": "okular", "konsolesshconfig": "konsole"}


def programm(eintrag):
    """katerc, katevirc und kate gehören zusammen"""
    name = eintrag.split("/")[-1]
    if eintrag.startswith(".config/"):
        name = re.sub(r"(state)?rc$|\.(conf|json|ini|cfg|xml|toml|yaml)$", "", name) or name
    name = name.lstrip(".")
    return GEHOERT_ZU.get(name, name)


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
    dazu, bleibt = {}, {}
    for k in sorted(set(heute) - set(e)):      # Auch bei Programmen: Was es damals nicht gab, bliebe sonst still wirksam
        if any(passt(k, m) for _, _, m in FEST):
            continue
        name = programm(k).casefold()
        daten = not k.startswith(".config/") or heute[k][1] or heute[k][0] > GROSS
        ziel = next((x for x in ((name, daten), (name, True)) if x in prog), None)
        if ziel:
            dazu.setdefault(ziel, []).append(k)
        elif (name, False) in prog:      # Daten verschwinden nicht ungefragt, wenn nur Einstellungen gewählt sind. Es wird aber gesagt
            bleibt.setdefault((name, False), []).append(k)
    for (name, daten), pfade in sorted(prog.items()):
        aus.append({"id": ("daten:" if daten else "prog:") + name, "name": anzeigename(programm(pfade[0])), "art": "daten" if daten else "einstellungen", "pfade": pfade,
                    "weg": dazu.get((name, daten), []), "bleibt": bleibt.get((name, daten), []),
                    "daneben": sorted(k for k in heute if programm(k).casefold() == name and not any(passt(k, m) for _, _, m in FEST)), "groesse": sum(e[k][0] for k in pfade)})
    return aus


SYSTEM = {      # Nur Unkritisches. sudo-Regeln, fstab, Dienste, Startvorgang und Anmeldung bleiben Handarbeit: Damit sperrt man sich aus
    "netz": (txt("WLAN- und VPN-Zugänge"), ["etc/NetworkManager/system-connections"]),
    "drucker": (txt("Drucker"), ["etc/cups"])}


def spaeter(heim, gewaehlt, bekannt):
    """Einträge im Home, die zu einer gewählten Gruppe gehören und beim Vormerken noch nicht da waren"""
    da = {einheit(k) for k, _ in heute(heim, False)} - {""} - set(bekannt)
    fest = {kennung: muster for kennung, _, muster in FEST}
    aus = []
    for k in sorted(da):
        if passt(k, NIE):
            continue
        wo = next((kennung for kennung, muster in fest.items() if passt(k, muster)), None)
        if wo in gewaehlt if wo else {"prog:" + programm(k).casefold(), "daten:" + programm(k).casefold()} & set(gewaehlt):
            aus.append(k)
    return aus


def erlaubt(p):
    return pfad_gut(p) and einheit(p) == p and not passt(p, NIE)


def plan_pruefen(text):
    """Der Plan kommt aus der Oberfläche oder dem Terminal: {stand, zeit, systemstand, namen, pfade, weg, system, groesse, modus, behalten}, dazu
    hardlinks und fremde_gruppen, wenn der Benutzer die Warnung von system_hardlinks() oder gruppen_setzen() gesehen hat, und {gruppen, bleibt, daneben} für spaeter(). daneben: alles, was es
    von diesen Programmen schon gab, auch bewusst nicht Ausgewähltes
    modus: exakt oder behalten (dann bleibt, was in behalten steht, auf dem heutigen Stand)"""
    try:
        p = json.loads(text)
        alle = p["pfade"] + p["weg"]
        gut = (KENNUNG.fullmatch(p["stand"]) and isinstance(p["zeit"], str) and all(isinstance(n, str) and len(n) < 200 for n in p["namen"]) and len(p["namen"]) < 500
               and all(erlaubt(x) for x in alle) and not set(p["pfade"]) & set(p["weg"]) and set(p["system"]) <= set(SYSTEM)
               and (not p["system"] or KENNUNG.fullmatch(p["systemstand"])) and isinstance(p["groesse"], int) and (p["pfade"] or p["system"])
               and p["modus"] in ("exakt", "behalten") and (p["modus"] == "behalten" or not p["behalten"]) and all(pfad_gut(k) and einheit(k) in alle for k in p["behalten"])
               and isinstance(p.get("hardlinks", False), bool) and isinstance(p.get("fremde_gruppen", False), bool) and all(isinstance(x, str) for x in p.get("gruppen", [])) and all(erlaubt(x) for x in p.get("bleibt", []) + p.get("daneben", [])))
    except (ValueError, KeyError, TypeError):
        gut = False
    if not gut:
        raise Problem(txt("Der Plan zum Zurückdrehen ist unlesbar."))
    return p


# --- Ablage (root) ------------------------------------------------------------------------------------
ABLAGE = "/etc/sicherung-ablage"      # Der Ordner selbst ist lesbar, damit die Anzeige ohne Passwort geht. Geheimes liegt in system/ (nur root)
SYSTEM_HALB = "/var/lib/sicherung-system/fertig/unvollstaendig"      # legt sammeln.sh dazu
FRUEHER = "/etc/sicherung"      # dort lag bis Testversion 32 der Systemteil
SYSTEM_BASIS = "/"
ID = re.compile(r"\d{4}-\d\d-\d\d_\d{6}(-\d+)?")
KENNUNG = re.compile(r"[0-9a-f]{8,64}")
HIER = os.path.realpath(__file__)
ARBEITEN = {"vorbereiten", "tauschen", "vergleichen", "ansehen", "zuruecktauschen", "aufheben_was", "aufheben", "abschliessen", "einmalig", "groesse"}
ZEIT, GRENZE = 120, 90      # Sekunden: für das Abgleichen vor der Anmeldung, für jeden einzelnen Schritt danach
SPERRE_WARTEN = 20      # Sekunden
GESPERRT = []


def datei(name):
    """wartet, gescheitert, reparatur: je ein Protokoll eines Austauschs, höchstens eins davon ist wartet. schritte.json, lage.json: für alle
    lesbar, ohne Geheimnisse. inhalt/: was seit einem Austausch aktiv ist"""
    return os.path.join(ABLAGE, name)


def sperren():
    """Holen, Vormerken, Austauschen, Aufräumen und Löschen dürfen sich nie überschneiden. Gilt, bis dieses Programm endet. verwalten.sh hält die
    Sperre schon für einen ganzen Ablauf und gibt sie als Nummer 8 weiter"""
    if GESPERRT:
        return
    os.makedirs(ABLAGE, 0o755, exist_ok=True)
    fd = os.open(datei("sperre"), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with contextlib.suppress(OSError):
        if os.path.sameopenfile(8, fd) and fd != 8:
            os.close(fd)
            fd = 8
    for i in range(SPERRE_WARTEN * 2 + 1):
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            GESPERRT.append(fd)
            return
        except BlockingIOError:
            if i < SPERRE_WARTEN * 2:
                time.sleep(0.5)
    if fd != 8:
        os.close(fd)
    raise Problem(txt("Es läuft schon ein anderer Auftrag zum Zurückdrehen. Bitte warte, bis er fertig ist."))


def rechte_ablegen(benutzer):
    """Ab hier mit den Rechten des Benutzers. Seine anderen Programme kommen trotzdem nicht über /proc an das Arbeitsverzeichnis dieses Prozesses
    in der Ablage: Er war nie mit ihren Rechten und zugleich einsehbar"""
    k = pwd.getpwnam(benutzer)
    os.initgroups(benutzer, k.pw_gid)      # auch seine weiteren Gruppen, sonst verlören Dateien, die einer davon gehören, diese Zugehörigkeit
    os.setresgid(k.pw_gid, k.pw_gid, k.pw_gid)
    os.setresuid(k.pw_uid, k.pw_uid, k.pw_uid)
    if ctypes.CDLL(None, use_errno=True).prctl(4, 0, 0, 0, 0):      # PR_SET_DUMPABLE
        raise OSError(ctypes.get_errno(), "prctl")


def oeffnen(pfad, ab=None, wer=(0,)):
    """Ordner öffnen, ohne einer Verknüpfung zu folgen. wer: wem er gehören darf"""
    fd = os.open(pfad, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=ab)
    if os.fstat(fd).st_uid not in wer:
        os.close(fd)
        raise Problem(txt("{0} gehört jemand anderem als erwartet.").format(pfad))
    return fd


def oben_oeffnen(benutzer, art, frueher=False, anlegen=False):
    """Der Ordner, in dem die Einträge liegen. Er gehört root, kein Programm des Benutzers kommt hinein, auch nicht in den Teil in seinem Home.
    frueher: die Orte von Testversion 31, damals gehörte der im Home noch dem Benutzer"""
    if art == "system":
        if anlegen:
            os.makedirs(datei("system"), 0o700, exist_ok=True)
        return oeffnen(os.path.join(FRUEHER, "zurueck") if frueher else datei("system"))
    k, name = pwd.getpwnam(benutzer), "zurueck" if frueher else "ablage"
    fd = oeffnen(os.path.realpath(k.pw_dir), wer=(0, k.pw_uid))
    for teil in (".local", "state", "sicherung", name):
        eigen, angelegt = teil == "ablage", False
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


def ort_oeffnen(benutzer, art, nr, frueher=False):
    oben = oben_oeffnen(benutzer, art, frueher)
    try:
        return oeffnen(nr, oben, (pwd.getpwnam(benutzer).pw_uid if art == "home" else 0,))
    finally:
        os.close(oben)


def ort_anlegen(benutzer, art, nr):
    oben = oben_oeffnen(benutzer, art, anlegen=True)
    try:
        os.mkdir(nr, 0o700, dir_fd=oben)
        if art == "home":
            k = pwd.getpwnam(benutzer)
            os.chown(nr, k.pw_uid, k.pw_gid, dir_fd=oben, follow_symlinks=False)
    finally:
        os.close(oben)


def im_ort(benutzer, art, nr, *befehl, frueher=False, dazu=(), **k):
    """Ruft dieses Programm im Ordner eines Eintrags auf, mit den Rechten dessen, dem dieser Teil gehört. Hinein kommt er nur, weil root den
    Ordner öffnet und als Arbeitsverzeichnis mitgibt. dazu: weitere geöffnete Ordner, die er benutzen darf"""
    wer = pwd.getpwnam(benutzer) if art == "home" else None
    env = {"env": {"PATH": "/usr/bin:/bin", "HOME": wer.pw_dir, "LC_ALL": "C.UTF-8", "RESTWELL_SPRACHE": os.environ.get("RESTWELL_SPRACHE", "de")}} if wer else {}
    fd = ort_oeffnen(benutzer, art, nr, frueher)
    try:
        return subprocess.run([sys.executable, "-I", HIER, "als", benutzer if wer else "", *befehl], **{"text": True, "check": False, "pass_fds": dazu, **env, "cwd": f"/proc/self/fd/{fd}", **k})
    finally:
        os.close(fd)


def auftrag(benutzer, art, nr, was, angabe=None, grenze=None):
    """Eine Arbeit aus austausch.Teil in einem Eintrag. Antwort und Fehler kommen als JSON zurück"""
    try:
        p = im_ort(benutzer, art, nr, "arbeiten", was, input=json.dumps(angabe), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=grenze)
        aus = json.loads(p.stdout)
    except subprocess.TimeoutExpired as x:
        raise Problem(txt("Es hat länger als {0} Sekunden gedauert.").format(grenze)) from x
    except ValueError as x:
        raise Problem(p.stderr.strip()[-300:] or txt("Unbekannter Fehler.")) from x
    if "fehler" in aus:
        raise (austausch.Abweichung if aus["abweichung"] else Problem)(aus["fehler"])
    return aus["aus"]


def arbeiten(was):
    """Die andere Seite von auftrag(), im Eintrag"""
    angabe = json.load(sys.stdin)
    try:
        aus = {"aus": getattr(austausch.Teil("."), was)(angabe)}
    except (Problem, OSError) as x:
        aus = {"fehler": dateien.fehlertext(x), "abweichung": isinstance(x, austausch.Abweichung)}
    print(json.dumps(aus))


def ort_loeschen(benutzer, art, nr, *, frueher=False, nur_geholtes=False):
    """nur_geholtes: Liegt darin etwas, das es sonst vielleicht nirgends gibt, bleibt alles"""
    try:
        oben = oben_oeffnen(benutzer, art, frueher)
    except FileNotFoundError:
        return
    try:
        if nur_geholtes:
            fd = os.open(nr, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=oben)
            try:
                if {"getauscht", "eingesetzt", "zusatz"} & set(os.listdir(fd)):
                    return
            finally:
                os.close(fd)
        dateien.loeschen_in(oben, nr, dateien.einhaengung(oben))
    except FileNotFoundError:
        pass
    finally:
        os.close(oben)


# --- Schritte und Anzeige -----------------------------------------------------------------------------
def offen_schreiben(name, daten):
    dateien.schreiben(datei(name), daten)
    os.chmod(datei(name), 0o644)


def buch():
    """{naechste, liste}. liste wie in schritte.py, dazu je Schritt {namen, stand, gemischt, angelegt, groesse, dazu, offen, loeschfehler}. Ein Wechsel ist
    {id, zeit, arten, frueher}. dazu: weitere Einträge, in denen etwas liegt, das aus gescheiterten Versuchen stammt. offen: beim Löschen noch übrig"""
    return dateien.lesen(datei("schritte.json")) or {"naechste": 1, "liste": []}


def buch_schreiben(b):
    b["liste"] = [s for s in b["liste"] if s.get("offen") or s in schritte.aufraeumen(b["liste"])]
    offen_schreiben("schritte.json", b)


def register():
    """Was der Benutzer in der Ablage sieht"""
    try:
        return [s for s in buch()["liste"] if not s.get("geloescht") or s.get("offen")]
    except (PermissionError, ValueError):
        return []


def eintrag(nr):
    s = next((s for s in register() if str(s["nr"]) == str(nr)), None)
    if not s:
        raise Problem(txt("Diesen Eintrag gibt es in der Ablage nicht."))
    return s


def eintraege(s):
    """Alle Ordner eines Schritts: [{id, arten, ...}]"""
    return s["wechsel"] + s.get("dazu", [])


def lage_schreiben(lage, w, grund=""):
    offen_schreiben("lage.json", {"lage": lage, "grund": grund[-500:], "zeit": time.time(), **{k: w.get(k) for k in ("nr", "namen", "stand", "richtung", "gemischt", "kennzeichen", "pfade")},
                                  "dazugekommen": bool(w.get("dazugekommen")),
                                  "nochmal": lage == "gescheitert" and not w.get("dazugekommen") and os.path.exists(datei("gescheitert"))})


def neue_kennung():
    """Nach der Uhrzeit benannt, aber eindeutig, auch wenn die Uhr verstellt ist"""
    name, i = time.strftime("%Y-%m-%d_%H%M%S"), 1
    bekannt = {e["id"] for s in buch()["liste"] for e in [*eintraege(s), *s.get("offen", [])]} | {(dateien.lesen(datei(n)) or {}).get("id") for n in ("wartet", "gescheitert", "reparatur")}
    nr = name
    while nr in bekannt:
        i += 1
        nr = f"{name}-{i}"
    return nr


def nichts_vorgemerkt():
    if os.path.exists(datei("wartet")):
        raise Problem(txt("Es ist schon etwas vorgemerkt. Bitte zuerst neu starten oder die Vormerkung verwerfen."))


# --- Holen und vormerken ------------------------------------------------------------------------------
def platz_pruefen(dazu):
    """dazu: was geholt oder kopiert wird. Zusätzlich braucht der heutige Zustand noch einmal so viel, wie er groß ist"""
    frei = os.statvfs(".")
    if frei.f_bavail * frei.f_frsize < dazu * 1.1 + 1e9:
        raise Problem(txt("Dafür ist nicht genug Platz frei. Gebraucht werden etwa {0}, frei sind {1}.").format(groesse(dazu * 1.1 + 1e9), groesse(frei.f_bavail * frei.f_frsize)))


def menge(pfade):
    return sum(s.st_blocks * 512 for p in pfade for _, s, _, _ in dateien.alles(p) if stat.S_ISREG(s.st_mode))


def auspacken(text):
    """Läuft als der Benutzer selbst in einem leeren Ordner neben den Einträgen: tar von stdin. Fremde Programme wie tar arbeiten nur hier, nie in einem Eintrag"""
    plan, heim = plan_pruefen(text), os.path.realpath(os.path.expanduser("~"))
    platz_pruefen(plan["groesse"] + menge(os.path.join(heim, x) for x in plan["pfade"] + plan["weg"]))
    os.mkdir("neu", 0o700)
    try:      # Vor dem tar steht eine Zeile mit den Gruppen, siehe gruppen_angabe()
        genannt = json.loads(sys.stdin.buffer.readline())
    except ValueError as x:
        raise Problem(txt("Das Holen aus dem Archiv hat nicht geklappt.")) from x
    lesen, schreiben = os.pipe()
    gruppen_ = {}
    leser = threading.Thread(target=gruppen_lesen, args=(lesen, gruppen_))
    leser.start()
    with subprocess.Popen(["tar", "-x", "-p", "--acls", "--xattrs", "--xattrs-include=user.*", "--no-same-owner", "--delay-directory-restore"], cwd="neu", stdin=subprocess.PIPE) as p, \
            open(schreiben, "wb") as daneben:
        with contextlib.suppress(BrokenPipeError):      # tar hört auf, sein Rückgabewert sagt es
            while stueck := sys.stdin.buffer.read(1 << 20):
                daneben.write(stueck)
                p.stdin.write(stueck)
        with contextlib.suppress(BrokenPipeError):
            p.stdin.close()
    leser.join()
    if p.returncode or "" in gruppen_:
        raise Problem(txt("Das Holen aus dem Archiv hat nicht geklappt."))
    gewaehlt = {k: w[2] for k, w in gruppen_.items() if any((k + "/").startswith(x + "/") for x in plan["pfade"])}      # die Ordner darüber gehören nicht dazu
    fehlt = sorted(k for k in gewaehlt if wie_json(k) not in genannt)
    if fehlt:
        raise Problem(txt("Restwell konnte nicht feststellen, zu welcher Gruppe {0} damals gehörte. Es wurde nichts geändert.").format(fehlt[0]))
    gruppen_setzen({k: (*genannt[wie_json(k)], rechte) for k, rechte in gewaehlt.items()}, bool(plan.get("fremde_gruppen")))
    print("[]")


def wie_json(pfad):
    """restic ersetzt in seinem JSON, was kein gültiger Text ist"""
    return os.fsencode(pfad).decode("utf-8", "replace")


def gruppen_angabe(text, heim):
    """Im Dienst: {Pfad im Home: [Name der Gruppe, Nummer]} aus restic find --json. Der Dienst packt ohne das Recht aus, Gruppen zu setzen. In seinem tar
    gehört deshalb alles ihm selbst"""
    vorn = heim.rstrip("/") + "/"
    return {m["path"][len(vorn):]: [m.get("group") or "", m.get("gid", 0)] for s in json.loads(text) or [] for m in s["matches"] if m["path"].startswith(vorn)}


def gruppen_lesen(fd, aus):
    """Liest dasselbe tar mit: {Pfad: (Name der Gruppe, Nummer, Rechte)}. Ein Fehler steht unter "". tar selbst könnte die Gruppe nur zusammen mit dem Besitzer
    übernehmen, und der hat auf einem anderen Rechner vielleicht eine andere Nummer"""
    with open(fd, "rb") as f:
        try:
            with tarfile.open(fileobj=f, mode="r|") as t:
                for m in t:
                    t.members = []
                    if not m.islnk():
                        aus[os.path.normpath(m.name.strip("/"))] = (m.gname, m.gid, None if m.issym() else m.mode)
        except (tarfile.TarError, OSError, ValueError):
            aus[""] = None
        while f.read(1 << 20):      # sonst bliebe die andere Seite stehen
            pass


def gruppen_setzen(alle, erlaubt_=False):
    """Stellt die Gruppen von damals her und sieht danach nach. Geht es bei einer nicht, entscheidet der Benutzer: Ende mit 5, bis er es erlaubt hat"""
    fremd, soll = [], {}
    for rel, (name, nr, rechte) in alle.items():
        if name:      # Gibt es den Namen nicht mehr, gehört die Nummer vielleicht längst einer anderen Gruppe
            try:
                nr = grp.getgrnam(name).gr_gid
            except KeyError:
                nr = -1
        soll[rel] = nr if nr in os.getgroups() else os.getgid()
        if nr == os.getgid():
            continue
        if nr not in os.getgroups():
            fremd.append(rel)
            continue
        with dateien.darueber(f"neu/{rel}") as (fd, n):
            os.chown(n, -1, nr, dir_fd=fd, follow_symlinks=False)
            if rechte is not None:      # Beim Wechsel der Gruppe nimmt der Kernel manche Rechte weg
                os.chmod(n, stat.S_IMODE(rechte), dir_fd=fd)
    for rel, nr in soll.items():
        with dateien.darueber(f"neu/{rel}") as (fd, n):
            s = os.stat(n, dir_fd=fd, follow_symlinks=False)
        # setuid und setgid lehnt eintrag_fertig() ab
        if s.st_gid != nr or alle[rel][2] is not None and (s.st_mode ^ alle[rel][2]) & 0o777:
            raise Problem(txt("Die Rechte oder die Gruppe von {0} ließen sich nicht wie damals herstellen. Es wurde nichts geändert.").format(rel))
    if fremd and not erlaubt_:
        print(txt("⚠️ {0} Dateien oder Ordner gehörten damals zu einer Gruppe, die es hier nicht gibt oder in der du nicht bist. Machst du weiter, gehören sie danach zu deiner eigenen Gruppe. "
                  "Für Einstellungen macht das meist nichts aus. Es kann aber sein, dass ein Programm oder ein anderer Benutzer sie dann nicht mehr lesen kann:").format(len(fremd)))
        aufzaehlen(sorted(fremd))
        sys.exit(5)


def system_auspacken(text):
    """Ebenso als root: dateien.tar von stdin, benutzt wird nur Ausgewähltes. Gibt aus, was heutig bleiben soll"""
    p = plan_pruefen(text)
    pfade = [x for k in p["system"] for x in SYSTEM[k][1]]
    platz_pruefen(2 * menge(SYSTEM_BASIS + x for x in pfade))
    os.mkdir("neu", 0o700)
    # Drei tar lesen gleichzeitig mit: Eins prüft alles, eins entpackt das Gewählte, eins die eigenen Ausnahmen, die es nicht geben muss.
    # Eins allein könnte "fehlt" nicht von "beschädigt" unterscheiden, und alles abzulegen könnte die Systemplatte füllen
    regeln, ende = "etc/sicherung/system-ausnahmen.txt", b""
    with open("liste", "xb") as f, open("eigene", "xb") as g, \
            subprocess.Popen(["tar", "-t", "-R"], stdin=subprocess.PIPE, stdout=f, stderr=subprocess.DEVNULL, env={**os.environ, "LC_ALL": "C"}) as pruefer, \
            subprocess.Popen(["tar", "-x", "-p", "--acls", "--xattrs", *pfade], cwd="neu", stdin=subprocess.PIPE, stderr=subprocess.DEVNULL) as auspacker, \
            subprocess.Popen(["tar", "-x", "-O", regeln], stdin=subprocess.PIPE, stdout=g, stderr=subprocess.DEVNULL) as leser:
        alle = [pruefer.stdin, auspacker.stdin, leser.stdin]
        offen = list(alle)
        while stueck := sys.stdin.buffer.read(1 << 20):
            ende = (ende + stueck)[-1024:]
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
    # Endet das Archiv genau zwischen zwei Dateien, meldet tar keinen Fehler. Dann fehlt aber der Schluss aus zwei Blöcken voller Nullen
    if pruefer.returncode or not da or da[-1] != "** Block of NULs **" or ende != bytes(1024):
        raise Problem(txt("Die gesicherten Systemeinstellungen sind beschädigt. Es wurde nichts geändert."))
    fehlt = [x for x in pfade if x not in da]
    if fehlt:
        raise Problem(txt("In diesem Stand gibt es {0} nicht. Es wurde nichts geändert.").format(", ".join("/" + x for x in fehlt)))
    if auspacker.returncode or leser.returncode and regeln in da:
        raise Problem(txt("Die gesicherten Systemeinstellungen ließen sich nicht entpacken. Es wurde nichts geändert."))
    behalten = []
    if p["modus"] == "behalten":
        behalten = [k for k, _ in zusaetzlich(SYSTEM_BASIS, pfade, set(da)) if ausgeschlossen("/" + k, wie_liste(ausnahmen))]
    print(json.dumps(behalten))


def einrichten(text, art, behalten):
    """Im neuen Eintrag: Das Ziel liegt in tausch/, jetzt fehlen Plan und geschützte Kopie. Gibt die Größe aus"""
    p = plan_pruefen(text)
    if art == "home":
        basis, behalten = os.path.realpath(os.path.expanduser("~")), p["behalten"]
        punkte = [{"pfad": x, "neu": True} for x in p["pfade"]] + [{"pfad": x, "neu": False} for x in p["weg"] if x not in behalten]
        behalten = [k for k in behalten if k not in p["weg"]]
    else:
        basis, behalten, punkte = os.path.realpath(SYSTEM_BASIS), json.loads(behalten), [{"pfad": x, "neu": True} for k in p["system"] for x in SYSTEM[k][1]]
    dateien.schreiben("./plan.json", {"basis": basis, "punkte": punkte, "behalten": behalten})
    eintrag_fertig()


def eintrag_fertig():
    for pfad, s, _, _ in dateien.alles("tausch"):      # Mit so einem Ziel ließe sich der Austausch später nicht mehr rückgängig machen
        dateien.ohne_sonderrechte(s, pfad)
    t = austausch.Teil(".")
    t.probe()
    t.ziel_merken()
    t.vorbereiten()
    print(t.groesse())


def im_quellordner(fd, tun):
    hier = os.open(".", os.O_PATH | os.O_DIRECTORY)
    try:
        os.fchdir(fd)
        tun()
    finally:
        os.fchdir(hier)
        os.close(hier)


def uebernehmen(quelle, ordner):
    """Im neuen Eintrag: Das Ziel ist eine Kopie aus einem früheren (geöffneter Ordner Nummer quelle). ordner: sicher, oder alt von Testversion 31"""
    vorn = f"fd:{quelle}"
    fd = os.open("plan.json", os.O_RDONLY | os.O_NOFOLLOW, dir_fd=int(quelle))
    with open(fd, encoding="utf-8") as f:
        plan = json.load(f)
    pfade = [p["pfad"] for p in plan["punkte"]]
    if ordner == "sicher":
        im_quellordner(int(quelle), lambda: austausch.Teil(".").sicher_pruefen())
    platz_pruefen(menge(f"{vorn}/{ordner}/{p}" for p in pfade) + menge(os.path.join(plan["basis"], p) for p in pfade))
    punkte, k = [], dateien.Kopierer()
    for p in pfade:
        da = dateien.kennung(f"{vorn}/{ordner}/{p}") is not None
        punkte.append({"pfad": p, "neu": da})
        if da:
            k.kopieren(f"{vorn}/{ordner}/{p}", f"tausch/{p}")
    dateien.schreiben("./plan.json", {"basis": plan["basis"], "punkte": punkte, "behalten": []})
    eintrag_fertig()


def holen(benutzer, nr, art, text):
    """Eintrag anlegen und füllen, tar kommt von stdin. Ausgepackt wird daneben, erst danach kommt es in den Eintrag"""
    if not ID.fullmatch(nr):
        raise Problem(txt("ungültige Kennung"))
    neu_erlaubt()      # lieber jetzt als nach dem Holen
    pack = nr + ".holen"
    try:
        ort_anlegen(benutzer, art, pack)
        p = im_ort(benutzer, art, pack, "auspacken" if art == "home" else "system-auspacken", text, stdout=subprocess.PIPE)
        if not p.returncode:
            ort_anlegen(benutzer, art, nr)
            von, nach = ort_oeffnen(benutzer, art, pack), ort_oeffnen(benutzer, art, nr)
            try:
                os.rename("neu", "tausch", src_dir_fd=von, dst_dir_fd=nach)
            finally:
                os.close(von)
                os.close(nach)
            p = im_ort(benutzer, art, nr, "einrichten", text, art, p.stdout, stdout=subprocess.PIPE)
        if p.returncode:
            if p.returncode == 5:      # siehe gruppen_setzen()
                print(p.stdout.rstrip())
            sys.exit(5 if p.returncode == 5 else 1)
        print(p.stdout.strip())
    except BaseException:
        ort_loeschen(benutzer, art, nr, nur_geholtes=True)
        raise
    finally:
        ort_loeschen(benutzer, art, pack)


def vormerken(benutzer, nr, text, groesse_home, groesse_system):
    nichts_vorgemerkt()
    p = plan_pruefen(text)
    pfade = plan_pfade(p)
    neu_erlaubt()
    vorgang_schreiben({"id": nr, "was": "neu", "richtung_schritt": "vor", "benutzer": benutzer, "namen": p["namen"], "stand": p["zeit"], "gemischt": p["modus"] == "behalten" or bool(p.get("bleibt")), "pfade": pfade,
                       "gruppen": p.get("gruppen", []), "bekannt": p["pfade"] + p["weg"] + p.get("bleibt", []) + p.get("daneben", []),
                       "groesse": int(groesse_home or 0) + int(groesse_system or 0)}, [art for art, da in (("system", p["system"]), ("home", p["pfade"])) if da])


def plan_pfade(p):
    return p["pfade"] + [x for x in p["weg"] if x not in p["behalten"]] + ["/" + x for k in p["system"] for x in SYSTEM[k][1]]


def neu_erlaubt():
    """Solange eine Reparatur offen ist, geht nichts anderes, auch nicht an anderen Einstellungen"""
    x = schritte.neu_moeglich(buch()["liste"]) or dateien.lesen(datei("reparatur"))
    if x:
        raise Problem(zuerst_reparieren(x))
    if unklar():
        raise Problem(ZUERST_BESTAETIGEN)


def unklar():
    """Ob ein früherer Austausch halb fertig ist, weiß nur der Benutzer. Bis er es bestätigt, gilt der Zustand nirgends als vollständig"""
    return os.path.exists(datei("unklar"))


def unklar_summe():
    """Prüfsumme dessen, was die Meldung gerade sagt, in jeder Sprache gleich. Wer bestätigt, gibt die der gelesenen Meldung mit"""
    w = dateien.lesen(datei("unklar")) or {}
    return hashlib.sha256(json.dumps([w.get(k) for k in ("namen", "stand", "fehlt")]).encode()).hexdigest()[:16]


def bestaetigen(gelesen):
    if not unklar():
        raise Problem(txt("Es gibt nichts zu bestätigen."))
    neues = Problem(txt("Restwell weiß jetzt mehr als vorhin. Bitte lies die Meldung unter „Zurückholen“ noch einmal, sieh nach und bestätige es dann erneut."))
    if unklar_summe() != gelesen:
        raise neues
    alt = os.path.join(FRUEHER, "zurueck-stand.json")
    if os.path.exists(alt):      # Die Übernahme ist nicht fertig. Bestätigen kann der Benutzer nur, was er schon gelesen hat
        with contextlib.suppress(Problem, OSError):      # Geht es nicht, hat trotzdem der Benutzer das letzte Wort. Was fehlt, stand schon da
            uebernahme()
        if not unklar():
            return
        if unklar_summe() != gelesen:
            raise neues
        if os.path.exists(alt):
            os.replace(alt, alt + ".uebernommen")
    lage_schreiben("verworfen", dateien.lesen(datei("unklar")))
    weg("unklar")
    system_auffrischen()


ZUERST_BESTAETIGEN = txt("Zuerst musst du bestätigen, dass deine Einstellungen in Ordnung sind: unter „Zurückholen“ mit „Einstellungen sind in Ordnung“ (im Terminal: sicherung.sh "
                         "zurueckdrehen-bestaetigen).")
def bestaetigen_frage():
    """Was der Benutzer mit der Bestätigung sagt, und was danach geschieht"""
    folgen = txt("Danach gelten neue Sicherungen wieder als vollständig, und alte Sicherungsstände werden wieder wie eingestellt gelöscht. Gelöscht wird jetzt nichts.")
    if unklar() and (dateien.lesen(datei("unklar")) or {}).get("fehlt"):
        return txt("⚠️ Hast du deine Einstellungen nachgesehen und, wenn nötig, von Hand in Ordnung gebracht? Restwell findet nicht alles, was damals beiseitegelegt wurde. "
                   "Fehlt dir etwas, hole es zuerst aus einer älteren Sicherung, solange es sie noch gibt.") + " " + folgen
    return txt("Hast du deine Einstellungen nachgesehen und, wenn nötig, von Hand in Ordnung gebracht? Beide Fassungen bekommst du unter „Ablage“ mit „Herausholen“.") + " " + folgen


def zuerst_reparieren(x):
    return txt("Zuerst ist noch eine Reparatur nötig: {0} (Stand vom {1}). Klicke dafür unter „Zurückholen“ auf „Reparieren“.").format(", ".join(x["namen"]), x["stand"])


def vorgang_schreiben(w, arten):
    gescheitertes_weg()      # Ein neuer Auftrag ersetzt einen gescheiterten. Darin liegt nichts, was es sonst nicht gibt
    w = {**w, "richtung": w["richtung_schritt"], "zustand": austausch.VORBEREITET, "teile": {art: {} for art in arten}, "versuche": 0}
    dateien.schreiben(datei("wartet"), w)      # vor der Anzeige: Bricht es dazwischen ab, stimmt die Anzeige spätestens nach dem nächsten Start
    lage_schreiben("wartet", w)


def gescheitertes_weg():
    w = dateien.lesen(datei("gescheitert"))
    if w:
        versuch_aufheben(w)
        os.unlink(datei("gescheitert"))
        versuch_loeschen(w)


def einmal_aktiv(w):
    """Liegt in einem Teil dieses Versuchs etwas, das schon einmal aktiv war?"""
    return any(liegt(w["benutzer"], art, w["id"], "getauscht", "eingesetzt", "zusatz") for art in w["teile"])


def versuch_aufheben(w):
    """Was einmal aktiv war, sind Daten des Benutzers. Es kommt sichtbar in die Ablage, bevor der Versuch vergessen wird, und nur der Benutzer löscht es.
    Der Versuch bleibt dabei ganz, auch der Teil, der nie aktiv war. Sonst läge der nach einem Stromausfall unsichtbar da"""
    if einmal_aktiv(w):
        b = buch()
        nr = w["nr"] if w["was"] != "neu" and any(s["nr"] == w["nr"] for s in b["liste"]) else scheitern_eintragen(b, w, schritte.VERFALLEN)
        dazu(b, nr, {"id": w["id"], "zeit": time.time(), "arten": list(w["teile"])})
        s = schritte.finden(b["liste"], nr)
        s["groesse"] = sum(platz(s["benutzer"], e) for e in eintraege(s))
        buch_schreiben(b)


def versuch_loeschen(w):
    """Was nur geholt oder kopiert wurde. War ein Teil davon aktiv, steht der ganze Versuch in der Ablage und bleibt"""
    for art in w["teile"] if not einmal_aktiv(w) else ():
        ort_loeschen(w["benutzer"], art, w["id"], nur_geholtes=True)


def wechseln(nr, gesehen):
    """Rückgängig machen oder wieder anwenden, beim nächsten Start. Änderungen am Systemteil kann der Benutzer nicht selbst sehen: Gibt es
    welche, die ihm noch nicht gezeigt wurden, endet das hier mit 4 und nennt sie. gesehen ist deren Prüfsumme aus der ersten Zeile"""
    s = eintrag(nr)
    nichts_vorgemerkt()
    neu_erlaubt()
    richtung = schritte.richtung(buch()["liste"], s["nr"])
    if not richtung:
        raise Problem(sperrgrund(s) or txt("Dieser Zustand lässt sich nur noch zum Nachsehen herausholen."))
    q = schritte.quelle(buch()["liste"], s["nr"])
    if "system" in q["arten"]:
        zeigen_oder_weiter([["/" + k, art] for k, art in system_geaendert(s, q)], gesehen)
    neu_aus(s, q, {"was": "wechsel", "richtung_schritt": richtung}, "alt" if q.get("frueher") else "sicher")


def zeigen_oder_weiter(liste, gesehen):
    if liste:
        text = "".join(json.dumps(x) + "\n" for x in liste)
        summe = hashlib.sha256(text.encode()).hexdigest()[:16]
        if summe != gesehen:
            print(summe)
            print(text, end="")
            sys.exit(4)


def neu_aus(s, q, wie, ordner):
    """Neuer Eintrag, dessen Ziel der Zustand aus dem Eintrag q ist"""
    reste_weg(s["benutzer"])
    nr, summe = neue_kennung(), 0
    try:
        for art in q["arten"]:
            ort_anlegen(s["benutzer"], art, nr)
            fd = ort_oeffnen(s["benutzer"], art, q["id"], q.get("frueher", False))
            try:
                p = im_ort(s["benutzer"], art, nr, "uebernehmen", str(fd), ordner, dazu=(fd,), stdout=subprocess.PIPE)
            finally:
                os.close(fd)
            if p.returncode:
                sys.exit(1)
            summe += int(p.stdout)
        vorgang_schreiben({"id": nr, **wie, "nr": s["nr"], "quelle": "" if q.get("frueher") else q["id"], "benutzer": s["benutzer"], "namen": s["namen"], "stand": s["stand"], "gemischt": s.get("gemischt"), "pfade": s["pfade"], "groesse": summe}, q["arten"])
    except BaseException:
        if not os.path.exists(datei("wartet")):
            for art in q["arten"]:
                ort_loeschen(s["benutzer"], art, nr, nur_geholtes=True)
        raise


def nochmal():
    """Ein gescheiterter Austausch, noch einmal beim nächsten Neustart, mit neuer geschützter Kopie"""
    nichts_vorgemerkt()
    w = dateien.lesen(datei("gescheitert"))
    if not w:
        raise Problem(txt("Es gibt keinen gescheiterten Austausch, der sich wiederholen lässt."))
    if w.get("dazugekommen"):
        raise Problem(w["grund"])
    neu_erlaubt()
    if w["was"] != "neu" and schritte.richtung(buch()["liste"], w["nr"]) != w["richtung_schritt"]:
        raise Problem(txt("Inzwischen ist ein anderer Schritt an der Reihe. Bitte verwirf diesen Versuch."))
    for k in "ergebnis", "zweiter", "abweichung", "grund":
        w.pop(k, None)
    w.update(zustand=austausch.VORBEREITET, versuche=0, richtung=w["richtung_schritt"], teile={art: {} for art in w["teile"]})
    dateien.schreiben(datei("gescheitert"), w)
    os.replace(datei("gescheitert"), datei("wartet"))
    dateien.schreiben(datei("wartet"), w)
    lage_schreiben("wartet", w)


def verwerfen():
    """Vormerkung oder gescheiterten Versuch zurücknehmen, solange nichts ausgetauscht ist"""
    w = dateien.lesen(datei("wartet"))
    if w and (w["zustand"] != austausch.VORBEREITET or w["was"] == "reparieren"):
        if w["was"] == "reparieren":
            raise Problem(txt("Vorgemerkt ist eine Reparatur. Sie lässt sich nicht verwerfen, bitte starte neu."))
        raise Problem(txt("Ein Austausch von Einstellungen ist noch nicht fertig. Bitte starte neu, damit Restwell ihn abschließt."))
    w = w or dateien.lesen(datei("gescheitert"))
    if not w:
        raise Problem(txt("Es ist nichts vorgemerkt."))
    versuch_aufheben(w)
    weg("unfertig")      # Ging der Strom genau zwischen dieser Marke und dem ersten Schritt weg, liegt sie noch da. Ausgetauscht ist nichts
    for n in "wartet", "gescheitert":
        with contextlib.suppress(FileNotFoundError):
            os.unlink(datei(n))
    ordner_sichern(ABLAGE)
    lage_schreiben("reparatur" if os.path.exists(datei("reparatur")) else "verworfen", dateien.lesen(datei("reparatur")) or w)
    versuch_loeschen(w)


def ordner_sichern(pfad):
    fd = os.open(pfad, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def reparieren(womit):
    """Reparatur vormerken. womit leer: noch einmal versuchen, alles wie vorher zu machen. kopie: den Zustand aus der geschützten Kopie einsetzen"""
    nichts_vorgemerkt()
    w = dateien.lesen(datei("reparatur"))
    if not w:
        raise Problem(txt("Es gibt nichts zu reparieren."))
    if womit == "kopie":
        # Immer der Zustand vor dem ersten Fehlschlag. Die Kopie eines gescheiterten Reparaturversuchs enthält vielleicht schon eine Mischung
        while w.get("davor"):
            w = w["davor"]
        s = schritte.finden(buch()["liste"], w["nr"])
        neu_aus(s, {"id": w["id"], "arten": list(w["teile"])}, {"was": "ersatz", "richtung_schritt": "zurueck"}, "sicher")
        return
    gescheitertes_weg()
    dateien.schreiben(datei("wartet"), {**w, "was": "reparieren", "eigentlich": w.get("eigentlich", w["was"]), "zustand": austausch.LAEUFT, "richtung": "zurueck", "zweiter": True, "versuche": 0})      # zweiter: Danach nie von selbst noch einmal vorwärts
    lage_schreiben("wartet", {**w, "richtung": "reparatur"})


# --- Beim Start, vor der Anmeldung --------------------------------------------------------------------
def start():
    # Der Dienst davor hat das Update vielleicht nicht zu Ende gebracht. Mit Programmen aus zwei Fassungen wird nichts ausgetauscht. Es bleibt vorgemerkt
    if os.path.exists(os.path.join(os.path.dirname(HIER), "unfertig")):
        print(txt("Ein Update von Restwell wurde unterbrochen. Der Austausch der Einstellungen wartet, bis es fertig ist."), file=sys.stderr)
        return
    try:
        uebernahme()      # falls sie beim Update nicht zu Ende kam
    except Exception as x:      # noqa: BLE001  Was hier auch schiefgeht, darf den Austausch darunter nicht aufhalten
        print(dateien.fehlertext(x), file=sys.stderr)
    w = dateien.lesen(datei("wartet"))
    if not w:
        return
    if w["zustand"] != austausch.FERTIG:
        w["versuche"] += 1
        if w["versuche"] > 3:      # Die Anmeldung soll nicht bei jedem Start darauf warten
            w["grund"] = w.get("grund") or txt("Der Rechner ging dreimal währenddessen aus, oder es hat zu lange gedauert.")
            w.update({"zustand": austausch.FERTIG, "ergebnis": austausch.ABGELEHNT} if w["zustand"] == austausch.VORBEREITET else {"zustand": austausch.REPARATUR, "reparatur": w["grund"]})
        merken(w)

        neu_da(w)

        def ruf(art, was, angabe):
            return auftrag(w["benutzer"], art, w["id"], was, angabe, ZEIT + 10 if was == "vorbereiten" else GRENZE)
        austausch.Vorgang(w, ruf, merken, ZEIT).laufen()
    verbuchen(w)
    system_auffrischen()


def neu_da(w):
    """Kam seit dem Vormerken etwas dazu, das zu denselben Einstellungen gehört? Es bliebe wirksam, und Alt und Neu wären still gemischt. Dann lieber ablehnen"""
    if w["zustand"] != austausch.VORBEREITET or w["was"] != "neu" or not w.get("gruppen"):
        return
    p = im_ort(w["benutzer"], "home", w["id"], "spaeter", json.dumps([w["gruppen"], w["bekannt"]]), stdout=subprocess.PIPE, timeout=GRENZE) if "home" in w["teile"] else None
    if not p:
        return
    try:
        neues_ = json.loads(p.stdout) if not p.returncode else None
    except ValueError:
        neues_ = None
    if neues_ == []:
        return
    grund = txt("Restwell konnte nicht nachsehen, ob seit dem Vormerken neue Einstellungen dazukamen.") if neues_ is None else \
        txt("Seit dem Vormerken kam etwas dazu, das zu diesen Einstellungen gehört: {0}. Alt und Neu wären sonst gemischt. Verwirf diesen Versuch und drehe noch einmal zurück, dann ist es mit dabei.").format(", ".join(neues_[:10]))
    w.update(zustand=austausch.FERTIG, ergebnis=austausch.ABGELEHNT, grund=grund, dazugekommen=bool(neues_))
    merken(w)


def system_auffrischen():
    """Der eingesammelte Systemteil stammt aus der Zeit, als etwas halb ausgetauscht war. Ist das vorbei, gleich neu einsammeln (sammeln.sh)"""
    if os.path.exists(SYSTEM_HALB) and not any(os.path.exists(datei(n)) for n in ("unfertig", "reparatur", "unklar")):
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            subprocess.run(["systemctl", "start", "--no-block", "sicherung-system.service"], check=False, timeout=20, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def merken(w):
    """unfertig liegt da, bevor die erste Datei den Platz wechselt, und bis das Ergebnis verbucht ist. So lange löscht der Dienst keine alten Stände und
    kennzeichnet neue, auch wenn hier etwas abgebrochen wird"""
    if w["zustand"] != austausch.VORBEREITET and not os.path.exists(datei("unfertig")):
        offen_schreiben("unfertig", 1)
    dateien.schreiben(datei("wartet"), w)


def verbuchen(w):
    """Das Ergebnis eintragen. Bricht es ab, wiederholt der nächste Start genau das, deshalb darf jeder Handgriff mehrmals geschehen. Erst ganz
    zum Schluss verschwindet die Vormerkung"""
    b, hier, was = buch(), {"id": w["id"], "zeit": time.time(), "arten": list(w["teile"])}, w["was"]
    bekannt = next((s["nr"] for s in b["liste"] if any(e["id"] == w["id"] for e in s["wechsel"])), 0)
    w["nr"] = w.get("nr") or bekannt
    rest = any(spuren(w["benutzer"], art, w["id"]) for art in w["teile"])
    # Nach einer Reparatur bleibt die geschützte Kopie immer. Bis dahin hat der Benutzer vielleicht weitergearbeitet, und ein Vergleich gälte schon einen
    # Augenblick später nicht mehr
    rest = rest or was == "reparieren" or was == "ersatz" and einmal_aktiv(w)
    ziel = ""
    if w["zustand"] == austausch.FERTIG and w["ergebnis"] == austausch.GELUNGEN:
        inhalt_zeigen(w)
        if not bekannt and was == "neu":
            neu = {"nr": b["naechste"], **{k: w[k] for k in ("benutzer", "pfade", "namen", "stand", "gemischt")}, "angelegt": time.time()}
            b.update(naechste=b["naechste"] + 1, liste=schritte.neu(b["liste"], neu, hier))
            w["nr"] = neu["nr"]
        elif not bekannt and was == "wechsel":
            b["liste"] = schritte.gewechselt(b["liste"], w["nr"], hier)
        elif was == "ersatz":
            if schritte.finden(b["liste"], w["nr"])["lage"] == schritte.REPARATUR:
                b["liste"] = schritte.repariert(b["liste"], w["nr"])
            dazu(b, w["nr"], hier)
            weg("reparatur")
        lage = "repariert" if was == "ersatz" else "eingespielt" if w["richtung_schritt"] == "vor" else "zurueck"
    elif w["zustand"] == austausch.FERTIG:
        lage = "gescheitert"
        if was == "reparieren":
            lage = "repariert"
            if w.get("davor"):      # Nur der Ersatz ist zurückgenommen, die eigentliche Reparatur steht noch aus
                dateien.schreiben(datei("reparatur"), w["davor"])
                lage = "reparatur"
            else:
                if schritte.finden(b["liste"], w["nr"])["lage"] == schritte.REPARATUR:
                    b["liste"] = schritte.repariert(b["liste"], w["nr"])
                weg("reparatur")
        elif rest:
            if was == "neu":
                w["nr"] = scheitern_eintragen(b, w, schritte.VERFALLEN)
            dazu(b, w["nr"], hier)
        elif was != "ersatz":
            ziel = "gescheitert"
        if was == "ersatz":      # An der offenen Reparatur hat sich nichts geändert
            lage = "reparatur"
    else:
        lage, ziel = "reparatur", "reparatur"
        if was == "ersatz":
            offen = dateien.lesen(datei("reparatur")) or {}
            w["davor"] = offen if offen.get("id") != w["id"] else offen.get("davor")
        if was == "neu":
            w["nr"] = scheitern_eintragen(b, w, schritte.REPARATUR)
        elif was == "wechsel" and schritte.finden(b["liste"], w["nr"])["lage"] != schritte.REPARATUR:
            b["liste"] = schritte.reparatur(b["liste"], w["nr"])
        dazu(b, w["nr"], hier)
    for s in b["liste"]:
        if s["nr"] == w.get("nr"):
            s["groesse"] = sum(platz(s["benutzer"], e) for e in eintraege(s))
    buch_schreiben(b)
    if ziel:
        if was == "reparieren":
            w["was"] = w["eigentlich"]
        dateien.schreiben(datei(ziel), w)
    lage_schreiben(lage, {**w, "richtung": w["richtung_schritt"]}, w.get("reparatur", "") if lage == "reparatur" else w.get("grund", "") if lage == "gescheitert" else "")
    weg("unfertig")      # Steht jetzt noch die Reparatur aus, liegt dafür schon deren eigene Datei da
    weg("wartet")
    if not ziel and not rest and w["zustand"] == austausch.FERTIG and w["ergebnis"] != austausch.GELUNGEN:
        for art in w["teile"]:
            ort_loeschen(w["benutzer"], art, w["id"], nur_geholtes=True)


def weg(name):
    with contextlib.suppress(FileNotFoundError):
        os.unlink(datei(name))
    ordner_sichern(ABLAGE)


def dazu(b, nr, eintrag_):
    s = schritte.finden(b["liste"], nr)
    if all(e["id"] != eintrag_["id"] for e in eintraege(s)):
        s["dazu"] = [*s.get("dazu", []), eintrag_]


def scheitern_eintragen(b, w, lage):
    """Ein neuer Schritt, der nicht gelungen ist, in dessen Eintrag aber etwas liegt, das bleiben muss. Gibt seine Nummer zurück"""
    alt = next((s for s in b["liste"] if any(e["id"] == w["id"] for e in eintraege(s))), None)
    if alt:
        return alt["nr"]
    s = {"nr": b["naechste"], **{k: w[k] for k in ("benutzer", "pfade", "namen", "stand", "gemischt")}, "angelegt": time.time(), "lage": lage, "vorher": schritte.VERFALLEN, "wechsel": []}
    b.update(naechste=b["naechste"] + 1, liste=[*b["liste"], s])
    return s["nr"]


def spuren(benutzer, art, nr):
    """Liegt in dem Eintrag etwas, das es sonst vielleicht nirgends gibt?"""
    return liegt(benutzer, art, nr, "getauscht", "zusatz")


def liegt(benutzer, art, nr, *namen):
    try:
        fd = ort_oeffnen(benutzer, art, nr)
    except FileNotFoundError:
        return False
    try:
        return bool(set(namen) & set(os.listdir(fd)))
    finally:
        os.close(fd)


def platz(benutzer, e):
    summe = 0
    for art in e["arten"] if not e.get("frueher") else ():
        with contextlib.suppress(Problem, OSError):
            summe += auftrag(benutzer, art, e["id"], "groesse", None, GRENZE)
    return summe


def inhalt_schreiben(benutzer, ziel, aus):
    os.makedirs(datei("inhalt"), 0o755, exist_ok=True)
    dateien.schreiben(ziel, aus)
    os.chown(ziel, pwd.getpwnam(benutzer).pw_uid, 0)
    os.chmod(ziel, 0o400)


def nachfuehren(w, art, jetzt):
    """Was gerade eingesetzt wurde, ist eine Kopie, für den Kernel also eine andere Datei. Damit frühere Schritte an denselben Einstellungen sie nicht
    für geändert halten, bekommen sie das neue Kennzeichen. Nur für das, was zwischen beiden Schritten nachweislich unverändert blieb"""
    fd = ort_oeffnen(w["benutzer"], art, w["quelle"])
    try:
        with open(os.open("sicher.json", os.O_RDONLY | os.O_NOFOLLOW, dir_fd=fd), encoding="utf-8") as f:
            davor = json.load(f)
    finally:
        os.close(fd)
    for s in buch()["liste"]:
        if s["nr"] == w["nr"] or s["benutzer"] != w["benutzer"] or s["lage"] != schritte.AN or not s["wechsel"] or art not in s["wechsel"][-1]["arten"]:
            continue
        nr = s["wechsel"][-1]["id"]
        ort = datei(f"inhalt/{nr}.json" if art == "home" else f"system/{nr}/aktiv.json")
        aus = dateien.lesen(ort)
        if not aus:
            continue
        inhalt, neu = aus["inhalt"] if art == "home" else aus, False
        for p in inhalt.keys() & davor.keys() & jetzt.keys():
            for x in inhalt[p].keys() & davor[p].keys() & jetzt[p].keys():
                if dateien.kennzeichen(inhalt[p][x]) == dateien.kennzeichen(davor[p][x]):
                    inhalt[p][x], neu = jetzt[p][x], True
        if neu and art == "home":
            inhalt_schreiben(w["benutzer"], ort, aus)
        elif neu:
            dateien.schreiben(ort, aus)


def inhalt_zeigen(w):
    """Damit der Benutzer später ohne Passwort sieht, was sich seit dem Austausch geändert hat. Lesen darf es nur er selbst"""
    for art in w["teile"]:
        ziel = datei(f"inhalt/{w['id']}.json")
        try:
            aus = auftrag(w["benutzer"], art, w["id"], "abschliessen", None, GRENZE)
            if aus.pop("kennzeichen", False):
                w["kennzeichen"] = True
            if art == "home":
                inhalt_schreiben(w["benutzer"], ziel, aus)
            if w.get("quelle"):
                nachfuehren(w, art, aus["inhalt"])
        except (OSError, subprocess.SubprocessError, KeyError, Problem):
            with contextlib.suppress(OSError):      # lieber "lässt sich nicht feststellen" als ein falscher Vergleich
                os.unlink(ziel)


# --- Aufräumen und löschen ----------------------------------------------------------------------------
def entfernen(nr, gesehen):
    """Einen Schritt endgültig aus der Ablage löschen. Enthält er etwas, das es vielleicht nur noch dort gibt, endet das hier zuerst mit 4 und
    nennt es, wie wechseln()"""
    s = eintrag(nr)
    for n in "wartet", "reparatur":
        w = dateien.lesen(datei(n)) or {}      # Bei einem neuen Schritt, der noch nicht fertig verbucht ist, fehlt im Protokoll die Nummer
        if w.get("nr") == s["nr"] or w.get("id") in [e["id"] for e in eintraege(s)]:
            raise Problem(txt("An diesem Eintrag ist noch etwas vorgemerkt oder zu reparieren. Bitte schließe das zuerst ab."))
    if (dateien.lesen(datei("gescheitert")) or {}).get("nr") == s["nr"]:
        gescheitertes_weg()
        s = eintrag(nr)      # Was davon einmal aktiv war, gehört jetzt mit zum Eintrag und in die Warnung
    if not s.get("geloescht"):
        zeigen_oder_weiter([x for e in eintraege(s) for x in einmaliges(s["benutzer"], e)], gesehen)
    b = buch()
    if not s.get("geloescht"):      # Erst vermerken, dann löschen: Ein halb gelöschter Eintrag darf nie wieder angewendet werden
        b["liste"] = schritte.geloescht(b["liste"], s["nr"])
        t = schritte.finden(b["liste"], s["nr"])
        t.update(offen=eintraege(t), wechsel=[], dazu=[])
        buch_schreiben(b)
    fehler = loeschen_fertig()
    if fehler:
        raise Problem(txt("Nicht alles ließ sich löschen, der Eintrag bleibt deshalb sichtbar: {0}").format(fehler))


def einmaliges(benutzer, e):
    if e.get("frueher"):
        return [[txt("alles darin, denn dieser Eintrag stammt von einer älteren Fassung"), "unklar"]]
    aus = []
    for art in e["arten"]:
        try:
            aus += [["/" + p if art == "system" else p, was] for p, was in auftrag(benutzer, art, e["id"], "einmalig", None, 1800)]
        except (Problem, OSError) as x:
            aus.append([dateien.fehlertext(x), "unklar"])
    return aus


def loeschen_fertig():
    """Bringt jedes begonnene Löschen zu Ende. Was nicht geht, bleibt mit seinem Grund sichtbar und hält nichts anderes auf"""
    b, fehler = buch(), ""
    for s in b["liste"]:
        for e in list(s.get("offen", [])):
            try:
                for art in e["arten"]:
                    ort_loeschen(s["benutzer"], art, e["id"], frueher=e.get("frueher", False))
                with contextlib.suppress(FileNotFoundError):
                    os.unlink(datei(f"inhalt/{e['id']}.json"))
                s["offen"].remove(e)
                s.pop("loeschfehler", None)
            except (Problem, OSError) as x:
                fehler = s["loeschfehler"] = dateien.fehlertext(x)
    buch_schreiben(b)
    return fehler


def reste_weg(benutzer):
    """Räumt weg, was ein abgebrochenes Holen hinterließ, und bringt unterbrochenes Löschen zu Ende"""
    loeschen_fertig()
    bekannt = {e["id"] for s in buch()["liste"] for e in [*eintraege(s), *s.get("offen", [])]} | {(dateien.lesen(datei(n)) or {}).get("id") for n in ("wartet", "gescheitert", "reparatur")}
    for art in "home", "system":
        try:
            fd = oben_oeffnen(benutzer, art)
        except FileNotFoundError:
            continue
        namen = os.listdir(fd)
        os.close(fd)
        for n in namen:
            if ID.fullmatch(n.removesuffix(".holen")) and n not in bekannt:
                with contextlib.suppress(Problem, OSError):
                    ort_loeschen(benutzer, art, n, nur_geholtes=not n.endswith(".holen"))


# --- Herausholen --------------------------------------------------------------------------------------
def herausholen(nr):
    """Beiseitegelegtes aus dem Home in einen neuen Ordner kopieren, zum Nachsehen. Geht in jeder Lage"""
    s = eintrag(nr)
    alle = [e for e in reversed(eintraege(s)) if "home" in e["arten"]]
    if not alle:
        raise Problem(txt("Dieser Eintrag enthält nur WLAN-, VPN- oder Druckereinstellungen. Sie lassen sich nur im Ganzen wieder anwenden.") + system_ort(s))
    ziel, geholt, ganz = "", 0, True
    for i, e in enumerate(alle):
        tag = "" if not i else os.path.join(txt("Ältere Zustände"), f"{len(alle) - i} ({datetime.fromtimestamp(e['zeit']).strftime('%Y-%m-%d %H.%M')})")
        p = im_ort(s["benutzer"], "home", e["id"], "kopieren", e.get("ordner", "alt") if e.get("frueher") else "sicher", ziel, tag, frueher=e.get("frueher", False), stdout=subprocess.PIPE)
        if p.returncode:
            sys.exit(1)
        ziel, da = p.stdout.rsplit("\n", 2)[0], p.stdout.rsplit("\n", 2)[1]
        geholt += int(da.split()[0])
        ganz = ganz and da.split()[1] == "ganz"
    if not geholt and not ganz:
        raise Problem(txt("⚠️ Die Kopie in der Ablage ist beschädigt oder fehlt, es ließ sich nichts herausholen. In deinen Sicherungen ist der Zustand von damals vielleicht noch: Restwell, „Zurückholen“."))
    if not geholt:
        raise Problem(txt("Darin liegt nichts, was sich herausholen lässt: Diese Einstellungen gab es damals nicht."))
    print(ziel)
    if not ganz:      # zweite Zeile, die Oberfläche zeigt sie als Warnung
        print(txt("⚠️ Das ist vielleicht nicht alles: Die Kopie in der Ablage ist beschädigt, unvollständig oder verändert. Herausgeholt wurde, was noch da ist. Vergleiche es mit einer Sicherung, bevor du dich darauf verlässt: Restwell, „Zurückholen“."))


def system_ort(s):
    """In das Home des Benutzers kommt davon nichts, denn darin können Passwörter stehen. Er soll aber wissen, wo es liegt"""
    orte = [(f"{FRUEHER}/zurueck/" if e.get("frueher") else f"{ABLAGE}/system/") + e["id"] for e in eintraege(s) if "system" in e["arten"]]
    return "\n" + txt("WLAN-, VPN- und Druckereinstellungen kopiert Restwell nicht in dein Home, weil Passwörter darin stehen können. Ansehen kannst du sie im Terminal mit sudo, sie liegen in: {0}").format(", ".join(orte)) if orte else ""


def ohne_punkte(rel):
    """Sonst sähen die Ordner leer aus"""
    return "/".join(t.lstrip(".") or t for t in rel.split("/"))


def heraus_kopieren(ordner, ziel, tag):
    """Im Eintrag: Der geschützte Zustand kommt nach ziel/tag. Was am Original später geändert wurde und was währenddessen entstand, liegt getrennt
    daneben. Gibt den Zielordner aus und in der nächsten Zeile, wie viel es war und ob die geschützte Kopie noch ganz ist"""
    ganz = True
    if not ziel:
        oben = os.path.realpath(os.path.join(os.path.expanduser("~"), txt("Wiederhergestellt")))
        name, i = os.path.join(oben, time.strftime("%Y-%m-%d %H.%M")), 2
        ziel = name
        while os.path.lexists(ziel):
            ziel, i = f"{name} ({i})", i + 1
    hin, paare = os.path.join(ziel, tag) if tag else ziel, []
    with open("plan.json", encoding="utf-8") as f:
        pfade = [p["pfad"] for p in json.load(f)["punkte"]]
    paare = [(f"{ordner}/{p}", os.path.join(hin, ohne_punkte(p))) for p in pfade if dateien.kennung(f"{ordner}/{p}")]
    if ordner == "sicher":
        if any(os.path.lexists(x) for x in ("sicher", "sicher.json", "kopie.json", "inhalt.json", "eingesetzt")):      # sonst entstand noch gar keine
            try:
                austausch.Teil(".").sicher_pruefen()
            except (Problem, OSError, ValueError, TypeError, KeyError, AttributeError):      # Auch die Verzeichnisse selbst können beschädigt sein
                ganz = False
        t, schon, wohin = austausch.Teil("."), [], {"geändert": txt("Später geändert"), "verworfen": txt("Nicht übernommen")}
        for p, was in t.einmalig():
            if was in wohin and not any(was == a and (p + "/").startswith(o + "/") for a, o in schon):      # ein Ordner kommt mit allem darin
                schon.append((was, p))
                paare.append((f"tausch/{p}", os.path.join(hin, wohin[was], ohne_punkte(p))))
        for nr in sorted(os.listdir("zusatz")) if os.path.isdir("zusatz") else []:
            paare += [(f"zusatz/{nr}/{p}", os.path.join(hin, txt("Währenddessen entstanden"), nr, ohne_punkte(p))) for p in pfade if dateien.kennung(f"zusatz/{nr}/{p}")]
        paare += [(f"vorige/{nr}/{x}", os.path.join(hin, txt("Vor einem früheren Versuch"), nr, ohne_punkte(x))) for nr, x in t.vorige()]
    if ordner == "beide":      # Von Testversion 31, mittendrin stehen geblieben: Was wovon noch aktiv ist, lässt sich nicht sicher sagen
        paare = [(f"{o}/{p}", os.path.join(hin, name, ohne_punkte(p))) for o, name in (("alt", txt("Von vor dem Zurückdrehen")), ("neu", txt("Zurückgedreht")))
                 for p in pfade if dateien.kennung(f"{o}/{p}")]
    if ordner != "sicher" and os.path.isdir("spaeter"):
        paare += [(f"spaeter/{n}", os.path.join(hin, txt("Währenddessen entstanden"), ohne_punkte(n))) for n in sorted(os.listdir("spaeter"))]
    frei = os.statvfs(os.path.expanduser("~"))
    if frei.f_bavail * frei.f_frsize < menge(von for von, _ in paare) * 1.1 + 1e9:
        raise Problem(txt("Im Home ist dafür nicht genug Platz frei."))
    k = dateien.Kopierer(egal=True)
    for von, nach in paare:
        frei_name, i = nach, 2      # .app und app hießen ohne Punkt gleich
        while os.path.lexists(frei_name):
            frei_name, i = f"{nach} ({i})", i + 1
        k.kopieren(von, frei_name)
    print(ziel)
    print(len(paare), "ganz" if ganz else "beschaedigt")


# --- Von Testversion 31 und 32 ------------------------------------------------------------------------
def uebernahme():
    """Was früher zurückgedreht wurde, in die neue Liste aufnehmen. Die Dateien bleiben, wo sie sind. Was damals nur vorgemerkt war, verfällt.
    Bis feststeht, was gilt, liegt schon die Datei unklar da: Bricht es ab, löscht der Dienst solange nichts, und der nächste Start versucht es noch einmal.
    Fehlt ein Teil, der da sein müsste, ist nichts bewiesen: Vielleicht ist er nur gerade nicht erreichbar. Dann bleibt alles unklar, mit fehlt: wo er liegen
    müsste, und jeder Start sieht wieder nach, bis der Benutzer bestätigt"""
    alt, marke = os.path.join(FRUEHER, "zurueck-stand.json"), os.path.join(FRUEHER, "zurueck/wartet")
    if not os.path.exists(alt):
        return
    if not unklar():
        offen_schreiben("unklar", {"namen": [], "stand": "?", "richtung": "vor", "zeit": time.time(), "fehlt": [alt]})
    try:
        w = dateien.lesen(alt)
        kurz = {k: w[k] for k in ("namen", "stand", "richtung", "zeit")}
        orte, benutzer, lage_ = dict(w["orte"]), w["benutzer"], w["lage"]
        nr = os.path.basename(next(iter(orte.values()), ""))
    except (ValueError, KeyError, TypeError) as x:
        raise Problem(txt("Früher Zurückgedrehtes ließ sich nicht übernehmen. Es bleibt unverändert liegen.")) from x
    lagen, pfade, arten, fehlt = set(), [], [], []
    for art, ort in orte.items():
        try:
            p = im_ort(benutzer, art, nr, "frueher", frueher=True, stdout=subprocess.PIPE)
        except FileNotFoundError:
            fehlt.append(ort)
            continue
        if p.returncode:
            raise Problem(txt("Früher Zurückgedrehtes ließ sich nicht übernehmen. Es bleibt unverändert liegen."))
        stand, *namen = p.stdout.splitlines()
        arten.append(art)
        lagen.add(stand)
        pfade += ["/" + n if art == "system" else n for n in namen]
    if lage_ == "verworfen" and not lagen - {""}:      # Da war nichts ausgetauscht, und Testversion 31 räumte beim Verwerfen selbst auf
        fehlt = []
    b, eindeutig = buch(), not fehlt and lagen in ({"vor"}, {"zurueck"})
    da = next((s for s in b["liste"] if any(e["id"] == nr for e in [*eintraege(s), *s.get("offen", [])])), None)
    if lagen - {""} and (not da or [e["arten"] for e in da["wechsel"]] != [arten] and not da.get("geloescht")):      # neu, oder inzwischen fand sich mehr davon
        an = eindeutig and lagen == {"vor"}
        neu = {"nr": da["nr"] if da else b["naechste"], "benutzer": benutzer, "pfade": pfade, "namen": w["namen"], "stand": w["stand"], "gemischt": bool(w.get("gemischt")), "angelegt": w["zeit"], "groesse": 0,
               "lage": schritte.AN if an else schritte.VERFALLEN, "dazu": [], "wechsel": [{"id": nr, "zeit": w["zeit"], "arten": arten, "frueher": True, "ordner": "alt" if an else "neu" if eindeutig else "beide"}]}
        if da:
            b["liste"][b["liste"].index(da)] = neu
        else:
            b["liste"].append(neu)
            b["naechste"] += 1
        buch_schreiben(b)
    if fehlt or lagen - {""} and not eindeutig:
        offen_schreiben("unklar", {**kurz, "fehlt": fehlt})
        lage_schreiben("uebernommen", {**w, "nr": None})
    else:
        if lage_ in ("wartet", "unfertig"):
            lage_schreiben("verfallen", {**w, "nr": None})
        weg("unklar")
    if os.path.exists(marke):
        os.unlink(marke)
    if not fehlt:
        os.replace(alt, alt + ".uebernommen")


def frueher_lage():
    """In einem Eintrag von Testversion 31: vor (es gilt der Stand von damals), zurueck (rückgängig gemacht), leer (nie ausgetauscht) oder unklar, danach die
    Pfade. Eindeutig ist nur, was abgeschlossen ist und zu dem passt, was da liegt. Beim Rückgängigmachen blieb das frühere Ergebnis bis zum Schluss
    stehen, begonnen war es aber schon mit der Datei richtung"""
    with open("plan.json", encoding="utf-8") as f:
        punkte = json.load(f)["punkte"]
    beginn, ergebnis, richtung = dateien.lesen("beginn.json"), (dateien.lesen("ergebnis.json") or {}).get("richtung", ""), ""
    with contextlib.suppress(FileNotFoundError), open("richtung", encoding="utf-8") as f:
        richtung = f.read().strip()
    da = {art: {p["pfad"] for p in punkte if dateien.kennung(f"{art}/{p['pfad']}")} for art in ("alt", "neu")}
    if beginn is None:
        stand = "" if not da["alt"] else "unklar"
    elif ergebnis == "zurueck":
        stand = "zurueck" if not da["alt"] else "unklar"
    else:
        stand = "vor" if ergebnis == "vor" and richtung != "zurueck" and not da["neu"] and da["alt"] == {p for p, w in beginn.items() if w} else "unklar"
    print(stand, *(p["pfad"] for p in punkte), sep="\n")


# --- Anzeige und Auswahl (als der Benutzer selbst) ----------------------------------------------------
def lage():
    try:
        w = dateien.lesen(datei("lage.json"))
    except (OSError, ValueError):
        w = None
    if not isinstance(w, dict):
        if not unklar():
            return None
        w = {"lage": ""}
    if unklar():
        w = {**w, **dateien.lesen(datei("unklar")), "lage": "uebernommen", "grund": "", "nochmal": False}
    if w["lage"] == "wartet" and not os.path.exists(datei("wartet")):      # Der Strom ging mitten im Verwerfen weg
        w.update(lage="reparatur" if os.path.exists(datei("reparatur")) else "verworfen", richtung="vor")
    return w


def kaum_platz(ort=None):
    """Weniger als 50 MB auf der Platte, auf der sich Restwell den Austausch merkt, oder auf der mit dem angegebenen Ordner. Eine Benutzerquote ist hier nicht zu sehen"""
    with contextlib.suppress(OSError):
        s = os.statvfs(ort or ABLAGE)
        return s.f_bavail * s.f_frsize < 50_000_000 or 0 < s.f_files and s.f_favail < 1000
    return False


def lage_text(w):
    if not w or w["lage"] == "verworfen":
        return ""
    was = ", ".join(w["namen"])
    if w["lage"] == "wartet" and os.path.exists(datei("unfertig")):
        return txt("⚠️ Der Austausch wurde unterbrochen, vielleicht ist nur ein Teil ausgetauscht. Bitte starte neu, damit Restwell ihn abschließt. Bis dahin löscht Restwell keine alten Sicherungsstände: {0} (Stand vom {1})").format(was, w["stand"]) + (
            "\n" + txt("Auf der Systemplatte ist fast kein Platz mehr frei. Lösche zuerst etwas oder leere den Papierkorb, sonst gelingt es auch nach dem Neustart nicht.") if kaum_platz()
            else "\n" + txt("Auf dem Laufwerk mit deinem Home ist fast kein Platz mehr frei. Lösche zuerst etwas oder leere den Papierkorb, sonst gelingt es auch nach dem Neustart nicht.")
            if kaum_platz(os.path.expanduser("~")) else "")
    if w["lage"] == "uebernommen" and w.get("fehlt"):
        return txt("⚠️ Mit einer älteren Fassung von Restwell wurde ein Austausch von Einstellungen vielleicht nicht ganz fertig. Restwell findet nicht alles, was dabei beiseitegelegt wurde. "
                   "Deine früheren Einstellungen lassen sich deshalb vielleicht nicht über die Ablage herausholen. Bitte sieh nach, ob deine Einstellungen stimmen. Fehlt etwas, hole es unter „Zurückholen“ aus einer älteren Sicherung. "
                   "Klicke danach auf „Einstellungen sind in Ordnung“ (im Terminal: sicherung.sh zurueckdrehen-bestaetigen). Bis dahin gelten neue Sicherungen als unvollständig, "
                   "Restwell löscht keine alten Sicherungsstände und sieht bei jedem Neustart wieder nach.") + "\n" + txt("Nicht gefunden oder nicht lesbar: {0}").format(", ".join(w["fehlt"]))
    vor = w["richtung"] == "vor"
    text = {"wartet": txt("Vorgemerkt, wird beim nächsten Neustart ausgetauscht: {0} (Stand vom {1})") if vor else txt("Vorgemerkt, wird beim nächsten Neustart repariert: {0} (Stand vom {1})")
            if w["richtung"] == "reparatur" else txt("Vorgemerkt, wird beim nächsten Neustart rückgängig gemacht: {0} (Stand vom {1})"),
            "eingespielt": txt("Zurückgedreht: {0} (Stand vom {1})"), "zurueck": txt("Rückgängig gemacht: {0} (Stand vom {1})"),
            "repariert": txt("Repariert, es gilt wieder der Zustand von vor dem gescheiterten Austausch: {0} (Stand vom {1})"),
            "gescheitert": txt("Das Zurückdrehen hat nicht geklappt, es ist alles wie vorher: {0} (Stand vom {1})") if vor
            else txt("Das Rückgängigmachen hat nicht geklappt, es ist alles wie vorher: {0} (Stand vom {1})"),
            "reparatur": txt("⚠️ Reparatur nötig: Beim Austausch ging etwas schief, vielleicht ist nur ein Teil ausgetauscht. Deine Daten sind noch da. Klicke unter „Zurückholen“ auf „Reparieren“ "
                             "(im Terminal: sicherung.sh zurueckdrehen-reparieren). Bis dahin löscht Restwell keine alten Sicherungsstände: {0} (Stand vom {1})"),
            "verfallen": txt("Das vorgemerkte Zurückdrehen stammte von einer älteren Fassung von Restwell und wurde verworfen. Es ist nichts geändert: {0} (Stand vom {1})"),
            "uebernommen": txt("⚠️ Mit einer älteren Fassung von Restwell wurde ein Austausch von Einstellungen nicht ganz fertig. Vielleicht gelten deshalb teils alte, teils neue. "
                               "Beide liegen in Restwell unter „Zurückholen“ in der Ablage. Von dort kannst du sie herausholen. Bitte sieh nach und klicke danach auf „Einstellungen sind in Ordnung“ (im Terminal: sicherung.sh zurueckdrehen-bestaetigen). Bis dahin gelten neue Sicherungen als unvollständig, und Restwell löscht keine alten Sicherungsstände: {0} (Stand vom {1})")}[w["lage"]].format(was, w["stand"])
    if w["grund"]:
        text += "\n" + w["grund"]
    if w["lage"] == "gescheitert":
        text += "\n" + (txt("Du kannst es noch einmal versuchen oder verwerfen.") if w.get("nochmal") else "" if w.get("dazugekommen") else txt("Was währenddessen geändert wurde, liegt in der Ablage. Zurückdrehen kannst du jederzeit neu."))
    if w.get("gemischt") and vor and w["lage"] in ("wartet", "eingespielt"):
        text += "\n" + txt("Wie vorher angezeigt, blieben Dateien, die in der Sicherung fehlen, auf dem heutigen Stand. Alt und Neu sind also gemischt.")
    if w.get("kennzeichen") and w["lage"] in ("eingespielt", "zurueck", "repariert"):
        orte = [p if p.startswith("/") else "~/" + p for p in w.get("pfade") or []]
        text += "\n" + txt("⚠️ Der Zugriffsschutz deines Systems (SELinux) ließ sich dabei nicht für alle Dateien einstellen. Manche Programme kommen deshalb vielleicht nicht an ihre "
                           "Einstellungen. Beheben kannst du das im Terminal mit: {0}").format("sudo restorecon -R " + " ".join(re.sub(r"[^\w/.~+,@%:-]", lambda m: "\\" + m[0], o) for o in orte))
    return text


def eintrag_text(s):
    """(was gerade gilt, was in der Ablage liegt)"""
    tag = datetime.fromtimestamp((s["wechsel"] or s.get("dazu") or [{"zeit": s["angelegt"]}])[-1]["zeit"]).strftime(txt("%d.%m.%Y, %H:%M Uhr"))
    if s.get("offen"):
        return txt("Nicht vollständig gelöscht"), s.get("loeschfehler") or txt("Das Löschen wurde unterbrochen. Versuche es noch einmal.")
    if s["lage"] == schritte.REPARATUR:
        return txt("⚠️ Reparatur nötig"), txt("Zustand von vor dem gescheiterten Austausch am {0}").format(tag)
    if not s["wechsel"]:
        return txt("Hat nicht geklappt, es gilt der Zustand von vorher"), txt("Zustand von vor dem Versuch am {0} und was dabei geändert wurde").format(tag)
    if s["lage"] == schritte.AN:
        return txt("Es gilt der Stand vom {0}").format(s["stand"]), txt("Zustand von vor dem Zurückdrehen am {0}").format(tag)
    return txt("Rückgängig gemacht") if s["lage"] == schritte.WEG else txt("Nur noch zum Herausholen"), txt("Stand vom {0} mit allem, was du daran bis zum Rückgängigmachen geändert hast").format(s["stand"])


def sperrgrund(s):
    """Warum sich ein Schritt gerade nicht wechseln lässt, leer = es geht"""
    if s.get("offen"):
        return txt("Dieser Eintrag ist nur halb gelöscht. Lösche ihn noch einmal.")
    alle = buch()["liste"]
    if s["lage"] == schritte.REPARATUR:
        return txt("Hier ist zuerst eine Reparatur nötig. Herausholen geht trotzdem.")
    if s["lage"] == schritte.VERFALLEN:
        return (txt("Seitdem wurde an denselben Einstellungen etwas zurückgedreht oder gelöscht. Wieder anwenden geht deshalb nicht, herausholen schon.") if s["wechsel"] \
            else txt("Hier liegt nur, was bei einem gescheiterten Versuch aufgehoben wurde. Das kannst du herausholen oder löschen.")) + system_ort(s)
    x = schritte.im_weg(alle, s["nr"])
    if not x:
        return ""
    was = ", ".join(x["namen"]), x["stand"]
    if x["lage"] == schritte.REPARATUR:
        return zuerst_reparieren(x)
    if x.get("geloescht"):
        return txt("Ein späterer Schritt an denselben Einstellungen wurde aus der Ablage gelöscht: {0} (Stand vom {1}). Deshalb geht das hier nicht mehr, herausholen schon.").format(*was)
    return txt("Zuerst ist ein anderer Schritt an der Reihe, weil er dieselben Einstellungen betrifft: {0} (Stand vom {1})").format(*was)


def loeschen_folgen(s):
    """Was außerdem nicht mehr geht, wenn der Benutzer diesen Schritt löscht. Leer = nichts"""
    fest = schritte.folgen(buch()["liste"], s["nr"]) if not s.get("geloescht") else []
    return txt("⚠️ Danach lassen sich auch andere Schritte an denselben Einstellungen nicht mehr rückgängig machen oder wieder anwenden, nur noch herausholen: {0}").format(
        ", ".join(dict.fromkeys(f"{', '.join(x['namen'])} ({txt('Stand vom {0}').format(x['stand'])})" for x in fest if x["nr"] != s["nr"]))) if [x for x in fest if x["nr"] != s["nr"]] else ""


def geaendert(basis, damals):
    """Was anders ist als beim Einsetzen: [(Pfad, neu | geändert | gelöscht | unklar)]. damals: {Pfad: dateien.verzeichnis(...)}. Zwischenspeicher zählen
    nicht, denn die baut jedes Programm von selbst neu. Was sich nicht lesen lässt, ist unklar und nie unverändert"""
    aus = []
    for p, vorher in damals.items():
        try:
            jetzt, weg_ = dateien.verzeichnis(os.path.join(basis, p)), []
        except (Problem, OSError):
            aus.append((p, "unklar"))
            continue
        for x in sorted(vorher.keys() | jetzt.keys()):
            k, a, b = dateien.unter(p, x), vorher.get(x), jetzt.get(x)
            if dateien.kennzeichen(a) == dateien.kennzeichen(b) or any((k + "/").startswith(o + "/") for o in weg_):
                continue
            if zwischenspeicher(basis, k) or any(zwischenspeicher(basis, "/".join(k.split("/")[:i])) for i in range(2, k.count("/") + 1)):
                continue
            if a is None or b is None or a[0] != b[0]:      # ein ganzer Ordner wird nur einmal genannt
                weg_.append(k)
            aus.append((k, "gelöscht" if b is None else "neu" if a is None else "geändert"))
    return sorted(aus, key=lambda e: (not DATEN.search(e[0]), e[0]))      # Lesezeichen, Mails und Ähnliches zuerst


def inhalt_lesen(s):
    try:
        return dateien.lesen(datei(f"inhalt/{s['wechsel'][-1]['id']}.json")) if s["wechsel"] else None
    except (OSError, ValueError):
        return None


def aenderungen(s):
    """Als der Benutzer: was sich seit dem letzten Austausch geändert hat, wie geaendert(). None = lässt sich nicht feststellen"""
    if s["wechsel"] and "home" not in s["wechsel"][-1]["arten"]:
        return []
    damals = inhalt_lesen(s)
    return geaendert(os.path.realpath(os.path.expanduser("~")), damals["inhalt"]) if damals else None


def zweite_namen(basis, pfade):
    """[Pfad]: Dateien, die außerhalb dieser Pfade noch einen zweiten Namen haben (Hardlink)"""
    zahl, doppelt = {}, []
    for p in dict.fromkeys(pfade):
        with contextlib.suppress(Problem, OSError):      # Unlesbares lehnt das Vormerken selbst ab
            for x, s, _, _ in dateien.alles(os.path.join(basis, p)):
                if stat.S_ISREG(s.st_mode) and s.st_nlink > 1:
                    zahl[s.st_dev, s.st_ino] = zahl.get((s.st_dev, s.st_ino), 0) + 1
                    doppelt.append((dateien.unter(p, x), s))
    return [p for p, s in doppelt if s.st_nlink > zahl[s.st_dev, s.st_ino]]


def hardlinks_heute(heim, pfade):
    return zweite_namen(heim, [p for p in pfade if not p.startswith("/")])


def hardlinks(s):
    """Als der Benutzer: Dateien dieses Schritts mit einem zweiten Namen außerhalb, die jetzt aktiven und die in der Ablage"""
    return sorted({*(inhalt_lesen(s) or {}).get("hardlinks", []), *hardlinks_heute(os.path.realpath(os.path.expanduser("~")), s["pfade"])})


def system_geaendert(s, q):
    """Als root: was am Systemteil seit dem letzten Austausch anders ist, und welche Dateien einen zweiten Namen haben oder hatten"""
    pfade = [p[1:] for p in s["pfade"] if p.startswith("/")]
    fd = -1
    try:
        fd = ort_oeffnen(s["benutzer"], "system", q["id"], q.get("frueher", False))
        with open(os.open("aktiv.json", os.O_RDONLY | os.O_NOFOLLOW, dir_fd=fd), encoding="utf-8") as f:
            aus = geaendert(SYSTEM_BASIS, json.load(f))
        with open(os.open("aussen.json", os.O_RDONLY | os.O_NOFOLLOW, dir_fd=fd), encoding="utf-8") as f:
            doppelt = set(json.load(f))
    except (OSError, ValueError):
        aus, doppelt = [(p, "unklar") for p in pfade], set()
    finally:
        if fd >= 0:
            os.close(fd)
    return [list(x) for x in aus] + [[k, "hardlink"] for k in sorted(doppelt | set(zweite_namen(SYSTEM_BASIS, pfade)))]


def system_hardlinks(text):
    """Als root vor dem Holen: Warnung samt Dateien, wenn etwas am Systemteil gemeinsam genutzt wird. Der Benutzer selbst kann das nicht sehen"""
    p = plan_pruefen(text)
    doppelt = zweite_namen(SYSTEM_BASIS, [x for k in p["system"] for x in SYSTEM[k][1]])
    return "" if p.get("hardlinks") or not doppelt else hardlink_warnung() + "\n" + "\n".join("    /" + x for x in doppelt)


ART = {"neu": txt("neu"), "geändert": txt("geändert"), "gelöscht": txt("gelöscht"), "unklar": txt("lässt sich nicht feststellen"), "entstanden": txt("bei einem Austausch entstanden"),
       "verworfen": txt("zurückgeholt, aber nicht übernommen"), "vorher": txt("von vor einem früheren Versuch")}
EXPERIMENTELL = txt("⚠️ Das Zurückdrehen ist noch experimentell. Es ist sorgfältig geprüft, trotzdem kann es Fehler geben, zum Beispiel wenn andere Programme gleichzeitig schreiben oder Dateien an "
                    "mehreren Stellen zugleich benutzt werden (Hardlinks).")
# Gilt dauerhaft, auch wenn es einmal nicht mehr experimentell ist: Ob ein Programm mit älteren Einstellungen zurechtkommt, kann Restwell nicht wissen
ABBILD = txt("⚠️ Benutze es nur, wenn du zusätzlich ein aktuelles und geprüftes Abbild deines ganzen Systems hast (Image), samt deiner Daten. Das ist eine vollständige Kopie der Platte, zum Beispiel mit Clonezilla. "
             "Eine Sicherung mit Restwell ist kein solches Abbild. Der Grund: Zurückdrehen greift in die Einstellungen von Programmen und System ein. Ob ein Programm, vor allem eine neuere Version, mit älteren Einstellungen "
             "zurechtkommt, lässt sich nie ganz sicher sagen.")
ZUORDNUNG = txt("ℹ️ Welche Dateien zu einem Programm gehören, erkennt Restwell an ihren Namen. Legt ein Programm Einstellungen unter einem ganz anderen Namen ab, stehen sie als eigener Eintrag in der Liste oder bleiben, "
                "wie sie heute sind. Sieh dir deshalb die ganze Liste an.")
VORHER_LESEN = EXPERIMENTELL + "\n\n" + ABBILD + "\n\n" + ZUORDNUNG


def einmalig_warnung():
    return txt("⚠️ ACHTUNG, möglicher Datenverlust: Diese Fassungen gibt es vielleicht nur noch in der Ablage. Hole sie vorher heraus, wenn du sie noch brauchst:")


def warnung(s, geaendertes, system_offen=True):
    """Vor jedem Rückgängig: was danach nicht mehr da ist. geaendertes wie von aenderungen(). system_offen: Nach dem Systemteil hat noch niemand gesehen"""
    frueher = txt("⚠️ Dieser Eintrag stammt von einer älteren Fassung. Restwell kann nicht bestätigen, ob der Zustand darin unverändert ist.") + "\n" if s["wechsel"] and s["wechsel"][-1].get("frueher") else ""
    if geaendertes is None:
        return frueher + txt("⚠️ Es lässt sich nicht feststellen, was sich seit dem letzten Austausch geändert hat. Alles Neuere an diesen Einstellungen und Daten ist danach nicht mehr da: {0}").format(", ".join(s["namen"]))
    if not geaendertes:
        return frueher + txt("Restwell hat keine Änderungen seit dem letzten Austausch gefunden. Was du bis zum Neustart noch änderst, ist danach nicht mehr aktiv, sondern liegt in der Ablage.") \
            + (" " + txt("Bei WLAN, VPN und Druckern sieht Restwell erst nach deinem Linux-Passwort nach.") if system_offen and any(p.startswith("/") for p in s["pfade"]) else "")
    return frueher + txt("⚠️ ACHTUNG, möglicher Datenverlust: Seit dem letzten Austausch hat sich etwas geändert (Dateien und Ordner: {0}). Danach gilt wieder der ältere Zustand, und diese Änderungen sind nicht mehr da, "
                         "zum Beispiel neue Lesezeichen oder Mails.").format(len(geaendertes))


def hardlink_warnung(rueckgaengig=False):
    """Steht über einer Liste von Dateien"""
    if rueckgaengig:
        return txt("⚠️ Achtung: Gemeinsam genutzte Dateien erkannt") + "\n" + txt(
            "Diese Dateien haben oder hatten an einem anderen Ort noch einen zweiten Namen (Hardlinks). Wurden sie dort seit dem letzten Austausch geändert, gilt hier trotzdem der ältere Inhalt. "
            "Restwell löst dann die Verbindung, und Programme, die beide Stellen nutzen, können sich anders verhalten. Sieh am besten vorher an dem anderen Ort nach:")
    return txt("⚠️ Achtung: Gemeinsam genutzte Dateien erkannt") + "\n" + txt(
        "Diese Dateien haben an einem anderen Ort noch einen zweiten Namen (Hardlinks). Bisher wirkt jede Änderung an beiden Stellen. Beim Zurückdrehen löst Restwell diese Verbindung: "
        "Der andere Ort behält den heutigen Inhalt, und Änderungen kommen dort nicht mehr an. Programme, die beide Stellen nutzen, können sich dadurch anders verhalten:")


def hinweis_ablage():
    return txt("Sichere sie deshalb am besten zuerst. Restwell legt sie außerdem in die Ablage. Dort kommst du nur noch über Restwell heran, und eine Sicherung ist sie nicht. "
               "Was du bis zum Neustart noch änderst, kommt ebenfalls dorthin.")


ANZEIGE = "/var/lib/sicherung/anzeige"
STATUS = "/var/lib/sicherung/status"
VORSICHERUNGEN_AM_TAG = 10      # Sie werden nie aufgeräumt, und der Auftrag dazu braucht kein Passwort


def vorsicherung_auftrag(pfade=()):
    """Was mit „Zuerst sichern“ gesichert sein soll. Die Zufallszahl verbindet es mit genau dieser einen Sicherung. Nur der Benutzer und der Dienst kennen sie"""
    return json.dumps({"zahl": os.urandom(32).hex(), "pfade": [p for p in pfade if not p.startswith("/")]})


def vorsicherung_pruefen(text):
    try:
        w = json.loads(text)
        if re.fullmatch("[0-9a-f]{64}", w["zahl"]) and len(w["pfade"]) < 1000 and all(erlaubt(p) for p in w["pfade"]):
            return {"zahl": w["zahl"], "pfade": w["pfade"]}
    except (ValueError, KeyError, TypeError):
        pass
    raise Problem(txt("Der Auftrag zum Sichern ist unlesbar."))


def vorsicherung_annehmen(ziel, text):
    """Als der Dienst. „weg“ davor nimmt den Auftrag zurück, aber nur diesen und nur, wenn ihn noch kein Lauf übernommen hat"""
    if not re.fullmatch(r"taeglich|cloud|extern-[A-Za-z0-9]+", ziel):
        raise Problem(txt("Der Auftrag zum Sichern ist unlesbar."))
    ort, weg = os.path.join(STATUS, "vorsicherung-" + ziel), text.startswith("weg ")
    w = vorsicherung_pruefen(text[4:] if weg else text)
    os.umask(0o077)
    with open(os.path.join(STATUS, "vorsicherungen"), "a+", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        if weg:
            if (dateien.lesen(ort) or {}).get("zahl") == w["zahl"]:
                with contextlib.suppress(FileNotFoundError):
                    os.unlink(ort)
            return
        f.seek(0)
        zeiten = [z for z in f.read().split() if abs(time.time() - float(z)) < 86400]
        if len(zeiten) >= VORSICHERUNGEN_AM_TAG:
            raise Problem(txt("Heute wurde schon {0}-mal vor einem Zurückdrehen gesichert. Mehr geht an einem Tag nicht, denn diese Sicherungen löscht Restwell nie von selbst. "
                              "Es wurde nichts geändert. Du kannst ohne neue Sicherung weitermachen oder es morgen noch einmal versuchen.").format(len(zeiten)))
        f.seek(0)
        f.truncate()
        f.write("\n".join([*zeiten, str(time.time())]) + "\n")
        with open(ort + ".neu", "w", encoding="utf-8") as g:
            json.dump(w, g)
        os.replace(ort + ".neu", ort)


def pruefwert(schluessel, *was):
    return hmac.new(schluessel.encode(), "\0".join(str(x) for x in was).encode("utf-8", "replace"), "sha256").hexdigest()[:20]


def nanosekunden(zeit):
    m = re.fullmatch(r"(.{19})(?:\.(\d{1,9}))?(Z|[+-]\d\d:\d\d)", zeit)
    return int(datetime.fromisoformat(m[1] + m[3].replace("Z", "+00:00")).timestamp()) * 10**9 + int((m[2] or "0").ljust(9, "0"))


def dateien_text(pfad):
    with open(pfad, encoding="utf-8") as f:
        return f.read()


def bestaetigte(datei_, staende):
    """Im Dienst: aus „NAME KENNUNG“ dieser Sicherung die Stände, die im Archiv als vollständig gelten und nie aufgeräumt werden, mit ihrer heutigen Kennung. Fehlt einer davon, gibt es keinen Vermerk"""
    aus = []
    with open(datei_, encoding="utf-8") as f:
        for z in f:
            name, nr = z.split()
            s = [x for x in staende if nr in (x["id"], x.get("original")) and "vor-zurueckdrehen" in (x.get("tags") or []) and not unvollstaendig(x, staende)]
            if not s:
                raise Problem("unbestaetigt: " + name)
            aus.append(name + " " + s[0]["id"])
    return aus


def rechte_aus(modus):
    """restic schreibt Rechte wie Go: setuid, setgid und Sticky stehen dort weiter oben"""
    return modus & 0o777 | (0o4000 if modus >> 23 & 1 else 0) | (0o2000 if modus >> 22 & 1 else 0) | (0o1000 if modus >> 20 & 1 else 0)


def summe(pfad, art):
    """Der Inhalt selbst: Prüfsumme einer Datei, Ziel einer Verknüpfung"""
    if art == "symlink":
        return os.fsencode(os.readlink(pfad)).hex()
    h = hashlib.sha256()
    with open(os.open(pfad, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        while stueck := f.read(1 << 20):
            h.update(stueck)
    return h.hexdigest()


def passt_hin(zeilen, ort):
    frei = os.statvfs(ort)
    if sum(json.loads(z).get("size") or 0 for z in zeilen if z.strip()) * 1.1 + 1e9 > frei.f_bavail * frei.f_frsize:
        sys.exit(1)


def inhalt_vermerken(auftrag_, heim, listen, geholt, staende):
    """Im Dienst. listen: je Stand KENNUNG.ls aus restic ls, geholt: je Stand ein Ordner mit dem, was wirklich aus dem Archiv kam. Ergebnis ohne Namen, siehe
    gesichert_vermerken in dienst.sh. Was sich nicht genau zuordnen lässt, fehlt darin und gilt damit als nicht gesichert"""
    schluessel, vorn, werte = auftrag_["zahl"], heim.rstrip("/") + "/", set()
    for name in sorted(os.listdir(listen)):
        with open(os.path.join(listen, name), encoding="utf-8") as f:
            for z in f:
                x = json.loads(z)
                if not x.get("path", "").startswith(vorn) or x["type"] not in ARTEN.values():
                    continue
                genau = []
                if x["type"] != "dir":
                    try:
                        genau = [nanosekunden(x["mtime"]), nanosekunden(x["ctime"]), summe(os.path.join(geholt, name[:-3]) + x["path"], x["type"])]
                    except OSError:
                        continue
                werte.add(pruefwert(schluessel, x["path"][len(vorn):], x["type"], rechte_aus(x["mode"]), x["uid"], x["gid"], *genau))
    return {"staende": dict(z.split() for z in staende.splitlines() if z.strip()), "inhalt": sorted(werte)}


ARTEN = {stat.S_IFREG: "file", stat.S_IFDIR: "dir", stat.S_IFLNK: "symlink"}


def nicht_gesichert(pfade, auftrag_):
    """Was davon steht so, wie es jetzt ist, nicht in der Sicherung zu diesem Auftrag? None = nicht feststellbar. Verglichen wird der Inhalt selbst, dazu Rechte, Besitzer,
    Gruppe und Zeiten, mit dem, was der Dienst aus dem Archiv geholt hat"""
    schluessel = auftrag_["zahl"]
    if not {p for p in pfade if not p.startswith("/")} <= set(auftrag_["pfade"]):
        return None
    try:
        with open(os.path.join(ANZEIGE, f"gesichert-{pruefwert(schluessel, 'auftrag')}.json"), encoding="utf-8") as f:
            g = json.load(f)
        da, staende = set(g["inhalt"]), g["staende"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    heim, aus = os.path.realpath(os.path.expanduser("~")), []

    def ansehen(k):
        try:
            s = os.lstat(os.path.join(heim, k))
        except FileNotFoundError:
            return
        art = ARTEN.get(stat.S_IFMT(s.st_mode))
        if not art or zwischenspeicher(heim, k):      # Sockel und Ähnliches haben keinen Inhalt
            return
        try:
            genau = [s.st_mtime_ns, s.st_ctime_ns, summe(os.path.join(heim, k), art)] if art != "dir" else []
        except OSError:
            aus.append(k)
            return
        if pruefwert(schluessel, wie_json(k), art, stat.S_IMODE(s.st_mode), s.st_uid, s.st_gid, *genau) not in da:
            aus.append(k)
        if art == "dir" and (not aus or aus[-1] != k):      # Fehlt schon der Ordner, genügt er
            try:
                namen = sorted(os.listdir(os.path.join(heim, k)))
            except OSError:
                aus.append(k)
                return
            for n in namen:
                ansehen(k + "/" + n)
    for k in pfade:
        if not k.startswith("/"):
            ansehen(k)
        elif "system" not in staende:
            aus.append(k)
    return aus


def gesichert_text(pfade, auftrag_):
    """(Überschrift, Text, alles gesichert?) nach dem Sichern vor einem Wechsel. „Gesichert“ steht dort nur, wenn alles nachweislich im Archiv ist"""
    fehlt = nicht_gesichert(pfade, auftrag_)
    if fehlt is None:
        return txt("Nicht bestätigt"), txt("⚠️ Restwell kann nicht bestätigen, dass deine jetzigen Einstellungen vollständig gesichert sind. Vielleicht lief gerade schon eine andere Sicherung. Versuche es noch einmal, oder sieh in der "
                                           "Übersicht nach, ob die Sicherung geklappt hat. Machst du trotzdem weiter, liegt der jetzige Zustand danach vielleicht nur in der Ablage."), False
    if fehlt:
        liste = "\n".join("    " + k for k in fehlt[:15]) + ("\n    " + txt("und {0} weitere").format(len(fehlt) - 15) if len(fehlt) > 15 else "")
        return txt("Nicht alles gesichert"), txt("⚠️ Das steht nicht so in der Sicherung, wie es jetzt ist. Entweder hat es sich seitdem geändert, es ist ausgeschlossen, oder dein Ziel bekommt nur einen Teil deiner Daten. "
                                                 "Es liegt danach vielleicht nur in der Ablage:") + "\n" + liste, False
    if any(p.startswith("/") for p in pfade):      # Lesen darf sie nur root, deshalb lässt sich hier nichts vergleichen
        return txt("Nicht alles bestätigt"), txt("⚠️ Die Sicherung enthält WLAN-, VPN- und Druckereinstellungen, aber so, wie Restwell sie zuletzt eingesammelt hat. Das geschieht einmal am Tag. Was du seitdem daran geändert hast, "
                                                 "liegt danach nur in der Ablage. Alles andere, was du ausgewählt hast, ist geprüft und vollständig in der Sicherung."), False
    return txt("Gesichert"), txt("Gesichert. Restwell hat deine Einstellungen gerade Datei für Datei mit dem Archiv verglichen: Sie sind vollständig darin. Diese Sicherung löscht Restwell nie von selbst. "
                                 "Was sich ab jetzt noch ändert, ist nicht dabei. Schließe deshalb am besten die Programme, um die es geht."), True


def neues(gemeldet):
    """Für die Meldung nach der Anmeldung: erste Zeile Kennung und Art, dann der Text. Nichts, wenn es nichts Neues gibt"""
    w = lage()
    if w and w["lage"] not in ("wartet", "verworfen") and str(w["zeit"]) != gemeldet:
        print(w["zeit"], "info" if w["lage"] in ("eingespielt", "zurueck", "repariert") else "fehler")
        print(lage_text(w))
        if w["lage"] == "eingespielt":
            print(txt("Rückgängig machen kannst du es in Restwell unter „Zurückholen“."))
        elif w["lage"] == "gescheitert" and w.get("nochmal"):
            print(txt("„Noch einmal versuchen“ und „Verwerfen“ findest du in Restwell unter „Zurückholen“."))
        elif w["lage"] == "zurueck":
            print(txt("Was du zuletzt daran geändert hattest, liegt in Restwell unter „Zurückholen“ in der Ablage."))


def darin(pfad, name):
    """Alles in einem Ordner mit Größe, nur bis feststeht, dass dort auch Daten liegen. Sehr viele Dateien zählen als Daten"""
    summe, zahl = 0, 0
    for d, ordner, namen in os.walk(pfad):
        for n in ordner + namen:
            p = os.path.join(d, n)
            try:
                g = os.lstat(p).st_size if n in namen else 0
            except OSError:
                g = 0
            summe, zahl, rel = summe + g, zahl + 1, name + p[len(pfad):]
            yield rel, g
            if DATEN.search(rel) or summe > GROSS:
                return
            if zahl >= 5000:
                yield rel, GROSS + 1
                return


def heute(heim, tief=True):
    """Was es im Home gerade gibt: die oberste Ebene der Einstellungen, in .config auch, was darin liegt (tief)"""
    aus = []
    try:
        for n in os.listdir(os.path.join(heim, ".config")) if tief else ():
            p = os.path.join(heim, ".config", n)
            if os.path.isdir(p) and not os.path.islink(p) and not passt(".config/" + n, NIE):
                aus += darin(p, ".config/" + n)
            elif os.path.isfile(p):
                aus.append((".config/" + n, os.path.getsize(p)))
    except OSError:
        pass
    for o in ("", ".config", ".local/share", ".var/app", "snap"):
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
    noch nicht gab. listen: {"ausschluss.txt": [...], ...} von damals, fehlt eine, ist sie unbekannt. halb: Der Stand ist unvollständig"""
    aus = {"fragen": [], "weg": []}
    bekannt = all(n in listen for n in LISTEN)
    for k, leer in zusaetzlich(heim, [p for g in gruppen_ for p in g["pfade"] + g["weg"]], damals):
        p = heim + "/" + k
        if zwischenspeicher(heim, k):
            continue
        if bekannt and (ausgeschlossen(p, "\n".join(listen["ausschluss.txt"])) or any((p + "/").startswith(c.rstrip("/") + "/") for c in listen["container.txt"])):
            aus["fragen"].append((k, txt("war von der Sicherung ausgeschlossen")))
        elif halb:
            aus["fragen"].append((k, txt("fehlt vielleicht nur, weil der Stand unvollständig ist")))
        elif not bekannt:
            aus["fragen"].append((k, txt("unklar, ob es das damals schon gab")))
        elif leer:
            aus["fragen"].append((k, txt("der Ordner war in der Sicherung leer, vielleicht lag er auf einem anderen Laufwerk")))
        else:
            aus["weg"].append(k)
    for z in listen.get("system-ausnahmen.txt", []):
        for x in (x for k in system for x in SYSTEM[k][1]):
            m = "/" + z.strip("/")
            if m.startswith("/" + x + "/") or fnmatch.fnmatchcase("/" + x + "/", m.rstrip("*") + "*") and "*" in m:
                aus["fragen"].append((m, txt("war von der Sicherung ausgeschlossen")))
    return aus


LISTEN = ("ausschluss.txt", "container.txt")


def liste_kurz(text):
    return [z.strip() for z in text.splitlines() if z.strip() and not z.startswith("#")]


def listen_lesen(strom, vermerk):
    """Die Listen von damals als JSON-Zeile. ausschluss.txt und container.txt nur aus dem Vermerk, den der Dienst beim Sichern zu genau diesem
    Stand macht: Welche Listen damals wirklich galten, lässt sich aus dem Systemteil nicht ablesen, der kann älter oder neuer sein.
    system-ausnahmen.txt aus dem Systemteil (tar) selbst, denn für den galt sie. Sie steht weit vorn, danach ist Schluss. Aus der Cloud käme
    sonst alles"""
    aus = {}
    with contextlib.suppress(OSError, ValueError):
        with open(vermerk, encoding="utf-8") as f:
            v = json.load(f)
        if isinstance(v, dict) and all(isinstance(v.get(n), list) for n in LISTEN):
            aus = {n: v[n] for n in LISTEN}
    with contextlib.suppress(tarfile.TarError, OSError), tarfile.open(fileobj=strom, mode="r|") as t:
        for i in t:
            n = i.name.removeprefix("./")
            if n == "etc/sicherung/system-ausnahmen.txt" and i.isfile():
                aus["system-ausnahmen.txt"] = liste_kurz(t.extractfile(i).read().decode("utf-8", "replace"))
            if n >= "etc/sicherung/system-ausnahmen.txt":      # sammeln.sh sortiert
                break
    return json.dumps({"listen": aus})


def listen_merken(*dateien):
    """Beim Sichern: die Listen, die gerade benutzt wurden"""
    aus = {}
    for n, pfad in zip(LISTEN, dateien):
        with open(pfad, encoding="utf-8", errors="replace") as f:
            aus[n] = liste_kurz(f.read())
    return json.dumps(aus)


def listen_aus(text):
    """Aus der Antwort des Dienstes. Fehlt eine Liste darin, steht nicht fest, was damals galt"""
    return next((json.loads(z)["listen"] or {} for z in text.splitlines() if z.startswith('{"listen"')), {})


def rekursiv(text, heim):
    """Aus dem Inhalt des Homes: welche Ordner ganz durchgesehen werden"""
    oben = [k for k, _ in aus_ls(text, heim) if "/" not in k and einheit(k) == k and not passt(k, NIE)]
    da = {k for k, _ in aus_ls(text, heim)}
    return [o for o in (".config", ".local/share", ".var/app", "snap") if o.split("/")[0] in da] + sorted(oben)


def zeitpunkt(s):
    return datetime.fromisoformat(re.sub(r"\.\d+", "", s["time"]).replace("Z", "+00:00"))


def systemstand(staende, stand):
    """Der Systemteil aus demselben Lauf: der erste danach auf demselben Rechner, sonst der letzte davor. Vollständige gehen immer vor"""
    s = next(x for x in staende if x["id"] == stand)
    alle = sorted((x for x in staende if "system" in (x.get("tags") or []) and x["hostname"] == s["hostname"]), key=zeitpunkt)
    for auswahl in [x for x in alle if not unvollstaendig(x, staende)], alle:
        danach = [x for x in auswahl if zeitpunkt(x) >= zeitpunkt(s) and (zeitpunkt(x) - zeitpunkt(s)).total_seconds() < 86400]
        davor = [x for x in auswahl if zeitpunkt(x) < zeitpunkt(s)]
        if danach or davor:
            return danach[0]["id"] if danach else davor[-1]["id"]
    return ""


def system_halb(staende, sysstand):
    """Ist der gewählte Systemteil unvollständig? Dann entscheidet der Benutzer eigens darüber"""
    return any(unvollstaendig(x, staende) for x in staende if x["id"] == sysstand)


def bleibendes(gewaehlt):
    """Was heute zu den gewählten Einstellungen gehört, aber auch Daten enthält und deshalb bleibt"""
    mit = {p for g in gewaehlt for p in g["pfade"] + g["weg"]}
    return sorted({p for g in gewaehlt for p in g.get("bleibt", [])} - mit)


BLEIBT = txt("⚠️ Das gab es damals noch nicht. Es bleibt trotzdem, wie es heute ist, weil auch Daten darin liegen können. Das Programm bekommt also alte Einstellungen und neue Daten:")


def plan_machen(gewaehlt, system, stand, zeit, sysstand, modus="exakt", behalten=()):
    return {"modus": modus, "behalten": list(behalten), "stand": stand, "zeit": zeit, "systemstand": sysstand, "namen": [g["name"].split(":")[0] for g in gewaehlt] + [SYSTEM[k][0] for k in system],
            "pfade": [p for g in gewaehlt for p in g["pfade"]], "weg": [p for g in gewaehlt for p in g["weg"]], "gruppen": [g["id"] for g in gewaehlt if "id" in g],
            "bleibt": bleibendes(gewaehlt), "daneben": sorted({p for g in gewaehlt for p in g.get("daneben", [])}), "system": system, "groesse": sum(g["groesse"] for g in gewaehlt)}


HALB = txt("⚠️ Dieser Stand ist unvollständig, zum Beispiel weil die Sicherung unterbrochen wurde. Einzelne Einstellungen können danach fehlen. Besser ist ein anderer Stand.")
HALB_SYSTEM = txt("⚠️ Die WLAN-, VPN- und Druckereinstellungen aus dieser Zeit sind nur unvollständig gesichert, zum Beispiel weil gerade ein Austausch von Einstellungen repariert werden musste. "
                  "Danach können alte und neue gemischt sein. Besser ist es, nur die anderen Einstellungen zurückzudrehen oder einen anderen Stand zu wählen.")


def groesse(n):
    return f"{n / 1e9:.1f} GB" if n >= 1e9 else f"{n / 1e6:.1f} MB" if n >= 1e5 else f"{n / 1e3:.0f} kB"


def fragen(ziel):
    """Im Terminal. Jede Abfrage des Archivs geht über sicherung.sh und verlangt das Linux-Passwort"""
    def hol(*a):
        p = subprocess.run(["/usr/local/bin/sicherung.sh", *a], stdout=subprocess.PIPE, text=True, check=False)
        if p.returncode:
            sys.exit(p.returncode)
        return p.stdout

    def zahlen(frage, bis):
        while True:
            t = input(frage + " ").replace(",", " ").split()
            if all(x.isdigit() and 1 <= int(x) <= bis for x in t):
                return [int(x) - 1 for x in dict.fromkeys(t)]
    heim = os.path.expanduser("~")
    print(VORHER_LESEN + "\n")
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
    if any(i >= len(g) for i in w) and system_halb(alle, sysstand):
        print("\n" + HALB_SYSTEM)
        if not ja(txt("Trotzdem weiter?")):
            sys.exit(txt("Nichts geändert."))
    zeit = zeitpunkt(s).astimezone().strftime("%d.%m.%Y %H:%M")
    wahl = [g[i] for i in w if i < len(g)], [system[i - len(g)] for i in w if i >= len(g)]
    print("\n" + txt("Sehe nach, was sich seitdem geändert hat ..."))
    ab = abweichungen(heim, *wahl, {k for k, _ in damals}, listen_aus(text), unvollstaendig(s, alle))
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
    if plan["bleibt"]:
        print(BLEIBT)
        aufzaehlen(plan["bleibt"])
    doppelt = hardlinks_heute(os.path.realpath(heim), plan["pfade"] + plan["weg"])
    if doppelt:
        print("\n" + hardlink_warnung())
        aufzaehlen(doppelt)
    print("\n" + ", ".join(plan["namen"]))
    print(txt("Geholt wird jetzt, ausgetauscht beim nächsten Neustart vor der Anmeldung. Der jetzige Zustand kommt in die Ablage und bleibt dort, bis du ihn löschst."))
    print(txt("Eine Sicherung ist die Ablage nicht. Sichere den jetzigen Zustand deshalb am besten zuerst."))
    zuerst_sichern(plan_pfade(plan))
    if input(txt("Weiter?") + " [j/N] ")[:1].lower() not in ("j", "y"):
        sys.exit(txt("Nichts geändert."))
    sys.stdout.flush()
    # Mit Plan auf der Eingabe muss die Ausgabe im Terminal bleiben, sonst hält sicherung.sh das für einen Aufruf ohne Terminal
    while True:
        p = subprocess.run(["/usr/local/bin/sicherung.sh", "zurueckdrehen-holen", ziel], input=json.dumps(plan), text=True, check=False)
        frage = {4: "hardlinks", 5: "fremde_gruppen"}.get(p.returncode)      # Die Warnung steht schon da
        if not frage or plan.get(frage):
            break
        if not ja(txt("Trotzdem weiter?")):
            sys.exit(txt("Nichts geändert."))
        plan[frage] = True
        sys.stdout.flush()
    sys.exit(p.returncode)


def aufzaehlen(namen, bis=30):
    for n in namen[:bis]:
        print("    " + n)
    if len(namen) > bis:
        print("    " + txt("und {0} weitere").format(len(namen) - bis))


def ja(frage):
    return input(frage + " [j/N] ")[:1].lower() in ("j", "y")


def platz_text(alle):
    """Was die ganze Ablage belegt"""
    if not alle:
        return ""
    return txt("Die Ablage belegt zusammen etwa {0}.").format(groesse(sum(s.get("groesse") or 0 for s in alle))) + " " + txt("Von selbst löscht Restwell dort nichts. Brauchst du den Platz, lösche Einträge, die du nicht mehr brauchst.") \
        + (" " + txt("Einträge ohne Angabe stammen von einer älteren Fassung, ihre Größe ist nicht mitgezählt.") if any(not s.get("groesse") for s in alle) else "")


def ablage_zeigen():
    alle = register()
    if not alle:
        print(txt("In der Ablage liegt nichts."))
    for s in alle:
        gilt, liegt = eintrag_text(s)
        grund = sperrgrund(s)
        print(f"{s['nr']:4}  {', '.join(s['namen'])}\n      {gilt}\n      {txt('In der Ablage')}: {liegt}" + (f", {groesse(s['groesse'])}" if s.get("groesse") else ""))
        if grund:
            print("      " + grund)
    if alle:
        print("\n" + platz_text(alle))


def zuerst_sichern(pfade):
    if ja(txt("Jetzt zuerst sichern?")):
        auftrag_ = vorsicherung_auftrag(pfade)
        sys.stdout.flush()
        if subprocess.run(["/usr/local/bin/sicherung.sh", "zurueckdrehen-sichern"], input=auftrag_ + "\n", text=True, check=False).returncode:
            sys.exit(txt("Die Sicherung hat nicht geklappt. Es wurde nichts geändert."))
        print("\n" + txt("Vergleiche deine jetzigen Einstellungen mit dem Archiv. Bei großen Programmordnern dauert das einige Minuten ..."))
        print("\n" + gesichert_text(pfade, json.loads(auftrag_))[1])


def fragen_wechsel(nr):
    """Rückgängig oder wieder anwenden im Terminal: warnen, Betroffenes nennen, Sicherung anbieten"""
    if not nr:
        geht = [s for s in register() if s["lage"] == schritte.AN and not sperrgrund(s)]
        if not geht:
            sys.exit(txt("Hier gibt es nichts rückgängig zu machen."))
        nr = max(s["nr"] for s in geht)
    e, gesehen = eintrag(nr), ""
    print(", ".join(e["namen"]) + "\n" + eintrag_text(e)[0])
    if sperrgrund(e):
        sys.exit(sperrgrund(e))
    print("\n" + VORHER_LESEN)
    liste, doppelt = aenderungen(e), hardlinks(e)
    while True:
        if doppelt:
            print("\n" + hardlink_warnung(True))
            aufzaehlen(doppelt)
        print("\n" + warnung(e, liste, not gesehen))
        if liste or liste is None:
            aufzaehlen([f"{k} ({ART[a]})" for k, a in liste or []])
            print(hinweis_ablage())
        zuerst_sichern(e["pfade"])
        if not ja(txt("Beim nächsten Neustart den Zustand aus der Ablage wieder einsetzen?")):
            sys.exit(txt("Nichts geändert."))
        p = subprocess.run(["/usr/local/bin/sicherung.sh", "zurueckdrehen-wechseln", str(e["nr"]), gesehen], stdout=subprocess.PIPE, text=True, check=False)
        if p.returncode != 4:
            print(p.stdout, end="")
            sys.exit(p.returncode)
        gesehen, liste, doppelt = systemteil_geaendert(p.stdout)


def fragen_loeschen(nr):
    e, gesehen = eintrag(nr), ""
    print(", ".join(e["namen"]) + "\n" + txt("In der Ablage") + ": " + eintrag_text(e)[1])
    if loeschen_folgen(e):
        print(loeschen_folgen(e))
    while True:
        if not ja(txt("⚠️ Endgültig löschen? Dieser Zustand lässt sich danach nicht mehr zurückholen. Was gerade gilt, bleibt.")):
            sys.exit(txt("Nichts geändert."))
        p = subprocess.run(["/usr/local/bin/sicherung.sh", "zurueckdrehen-entfernen", str(e["nr"]), gesehen], stdout=subprocess.PIPE, text=True, check=False)
        if p.returncode != 4:
            print(p.stdout, end="")
            sys.exit(p.returncode)
        gesehen, liste, _ = systemteil_geaendert(p.stdout)
        print("\n" + einmalig_warnung())
        aufzaehlen([f"{k} ({ART[a]})" for k, a in liste])


def fragen_reparatur():
    """Im Terminal: noch einmal versuchen oder die geschützte Kopie einsetzen"""
    if not os.path.exists(datei("reparatur")):
        sys.exit(txt("Es gibt nichts zu reparieren."))
    print(lage_text(lage()))
    for i, t in enumerate(REPARATUR_WAHL, 1):
        print(f"  {i}  {t}")
    w = input(txt("1 oder 2, leer = abbrechen:") + " ").strip()
    if w not in ("1", "2"):
        sys.exit(txt("Nichts geändert."))
    sys.exit(subprocess.run(["/usr/local/bin/sicherung.sh", "zurueckdrehen-reparatur", "" if w == "1" else "kopie"], check=False).returncode)


def fragen_bestaetigen():
    if not unklar():
        sys.exit(txt("Es gibt nichts zu bestätigen."))
    gelesen = unklar_summe()
    print(lage_text(lage()) + "\n\n" + bestaetigen_frage())
    if input(txt("Zum Bestätigen „ja“ eingeben, leer = abbrechen:") + " ").strip().lower() != txt("ja"):
        sys.exit(txt("Nichts geändert."))
    sys.exit(subprocess.run(["/usr/local/bin/sicherung.sh", "zurueckdrehen-inordnung", gelesen], check=False).returncode)


REPARATUR_WAHL = (txt("Noch einmal versuchen, alles wie vorher zu machen (empfohlen)"),
                  txt("Den Zustand von vorher aus der geschützten Kopie einsetzen. Was gerade gilt, kommt dabei in die Ablage"))


def systemteil_geaendert(text):
    """Antwort von wechseln(): (Prüfsumme, Liste wie von geaendert(), Dateien mit einem zweiten Namen)"""
    summe, *zeilen = text.splitlines()
    alle = [tuple(json.loads(z)) for z in zeilen]
    return summe, [x for x in alle if x[1] != "hardlink"], [k for k, art in alle if art == "hardlink"]


def main():
    was, rest = (sys.argv[1:] + [""])[0], sys.argv[2:]
    try:
        if was == "als" and len(rest) > 1:      # von im_ort()
            if rest[0]:
                rechte_ablegen(rest[0])
            was, rest = rest[1], rest[2:]
        if was == "uebernahme" and not os.path.exists(os.path.join(FRUEHER, "zurueck-stand.json")):
            return
        if was in ("start", "holen", "vormerken", "reste", "uebernahme", "wechseln", "nochmal", "reparieren", "bestaetigen", "verwerfen", "entfernen", "herausholen"):
            sperren()
        # Im Ordner eines Eintrags, aufgerufen von im_ort()
        if was == "arbeiten" and len(rest) == 1 and rest[0] in ARBEITEN:
            arbeiten(rest[0])
        elif was == "spaeter" and len(rest) == 1:
            print(json.dumps(spaeter(os.path.realpath(os.path.expanduser("~")), *json.loads(rest[0]))))
        elif was == "auspacken" and len(rest) == 1:
            auspacken(rest[0])
        elif was == "system-auspacken" and len(rest) == 1:
            system_auspacken(rest[0])
        elif was == "einrichten" and len(rest) == 3:
            einrichten(*rest)
        elif was == "uebernehmen" and len(rest) == 2:
            uebernehmen(*rest)
        elif was == "kopieren" and len(rest) == 3:
            heraus_kopieren(*rest)
        elif was == "frueher":
            frueher_lage()
        # Als root, aus verwalten.sh, einrichten.sh und vom Dienst
        elif was == "start":
            start()
        elif was == "system-hardlinks":
            print(system_hardlinks(sys.stdin.read(2_000_000)), end="")
        elif was == "pruefen":      # Stand, Stand des Systemteils, dann die Pfade, mit NUL getrennt
            p = plan_pruefen(sys.stdin.read(2_000_000))
            sys.stdout.write("\0".join([p["stand"], p["systemstand"] if p["system"] else "", *p["pfade"]]) + "\0")
        elif was == "kennung":
            nichts_vorgemerkt()
            print(neue_kennung())
        elif was == "holen" and len(rest) == 4:
            holen(*rest)
        elif was == "vormerken" and len(rest) == 5:
            vormerken(*rest)
        elif was == "reste" and len(rest) == 1:
            reste_weg(rest[0])
        elif was == "uebernahme":
            uebernahme()
        elif was == "wechseln" and rest:
            wechseln(rest[0], (rest[1:] + [""])[0])
        elif was == "nochmal":
            nochmal()
        elif was == "bestaetigen":
            bestaetigen(*rest[:1] or [""])
        elif was == "inordnung":
            fragen_bestaetigen()
        elif was == "reparieren":
            reparieren((rest or [""])[0])
        elif was == "verwerfen":
            verwerfen()
        elif was == "entfernen" and rest:
            entfernen(rest[0], (rest[1:] + [""])[0])
        elif was == "herausholen" and len(rest) == 1:
            herausholen(rest[0])
        # Im Dienst
        elif was == "listen" and len(rest) == 1:
            print(listen_lesen(sys.stdin.buffer, rest[0]))
        elif was == "gruppen" and len(rest) == 1:
            print(json.dumps(gruppen_angabe(sys.stdin.read(), rest[0])))
        elif was == "bestaetigte" and len(rest) == 1:
            print("\n".join(bestaetigte(rest[0], json.load(sys.stdin) or [])))
        elif was == "vorsicherung-annehmen" and len(rest) == 1:
            vorsicherung_annehmen(rest[0], sys.stdin.read())
        elif was == "vorsicherung-pfade" and len(rest) == 2:
            sys.stdout.write("".join(f"{rest[1].rstrip('/')}/{p}\0" for p in vorsicherung_pruefen(dateien_text(rest[0]))["pfade"]))
        elif was == "vorsicherung-name" and len(rest) == 1:
            print(pruefwert(vorsicherung_pruefen(dateien_text(rest[0]))["zahl"], "auftrag"))
        elif was == "passt-hin" and len(rest) == 1:
            passt_hin(sys.stdin, rest[0])
        elif was == "inhalt" and len(rest) == 4:
            json.dump(inhalt_vermerken(vorsicherung_pruefen(dateien_text(rest[0])), *rest[1:], sys.stdin.read()), sys.stdout)
        elif was == "listen-merken" and len(rest) == len(LISTEN):
            print(listen_merken(*rest))
        elif was == "ordner" and len(rest) == 1:      # Ausgabe von restic ls auf stdin, gibt mit NUL getrennt die ganz zu lesenden Ordner
            sys.stdout.write("".join(f"{rest[0]}/{o}\0" for o in rekursiv(sys.stdin.read(), rest[0])))
        # Als der Benutzer selbst
        elif was == "fragen" and len(rest) == 1:
            fragen(rest[0])
        elif was == "rueckgaengig":
            fragen_wechsel((rest or [""])[0])
        elif was == "vorsicherung-auftrag":
            print(vorsicherung_auftrag())
        elif was == "nachsehen":      # {pfade, auftrag} von stdin
            w = json.load(sys.stdin)
            print(json.dumps(gesichert_text(w["pfade"], w["auftrag"])))
        elif was == "ablage":
            ablage_zeigen()
        elif was == "loeschen" and len(rest) == 1:
            fragen_loeschen(rest[0])
        elif was == "reparatur":
            fragen_reparatur()
        elif was == "neues":
            neues((rest or [""])[0])
        elif was == "lage":
            print(lage_text(lage()) or txt("Es ist nichts zurückgedreht oder vorgemerkt."))
        else:
            sys.exit(__doc__)
    except (Problem, OSError) as x:
        sys.exit(dateien.fehlertext(x))


if __name__ == "__main__":
    main()
