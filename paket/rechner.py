#!/usr/bin/env python3
"""Den ganzen Rechner zurückholen, Schritt 1: zeigen, was ein Archiv enthält, und es in einen neuen, leeren Ordner holen. Ersetzt nie etwas.
Regeln: docs/konzept-wiederherstellung.md

  rechner.py terminal BEFEHL...               Rückfragen im Terminal. BEFEHL startet den Verwalter, meist über sudo
  rechner.py frisch ARCHIV STAND QUELLE       für wiederherstellen.sh: was es selbst nicht holt. Passwort in RESTIC_PASSWORD
  rechner.py verwalter ZIEL ARCHIVORT NAME    (root) legt den Ordner an und startet den abgeschotteten Dienst. NAME ist der Benutzer, ARCHIVORT leer bei der Cloud
  rechner.py verwalter-frisch ARCHIV NAME     (root) dasselbe ohne eingerichtetes Restwell
  rechner.py arbeiten [-- ZUSATZ...]          im Dienst: ein Auftrag von stdin, benutzt restic

Verwalter und Dienst bekommen je Zeile einen Auftrag als JSON und antworten ebenso:
  {"was": "liste", "stand": KENNUNG oder "", "nur": [ARTEN]}     -> {"liste": ...}, siehe uebersicht()
  {"was": "ziel", "wohin": ORDNER}                               -> {"ziel": {"frei": BYTES, "reserve": BYTES, "gleich": liegt auf dem Laufwerk des Archivs}}
  {"was": "holen", "wohin": ORDNER, "name": NAME, "teile": [{"stand", "pfade", "ordner", "text"}]}
        -> {"fortschritt": PROZENT, "teil": NR, "pruefen": BOOL} ..., {"fertig": {"ort", "ganz", "teile"}}
Scheitert etwas, kommt {"fehler": TEXT}."""
import contextlib
import errno
import json
import os
import pwd
import grp
import re
import secrets
import signal
import stat
import struct
import subprocess
import sys
import tarfile
import threading
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import dateien     # noqa: E402
import staendewahl     # noqa: E402
from dateien import Problem     # noqa: E402
from sprache import txt     # noqa: E402

DIENST = "sicherung-abfrage"      # Diesen Namen kennen „abbrechen“ und der Helfer
ZIEL = "/run/restwell-ziel"      # Hier sieht der Dienst den neuen Ordner, und nur dort darf er außer im Archiv schreiben
RECHTE = "CAP_CHOWN CAP_FOWNER CAP_FSETID CAP_DAC_OVERRIDE CAP_DAC_READ_SEARCH"
KEINE_QUELLE = re.compile(r"(unvollstaendig|unbestaetigt|vor-zurueckdrehen|zurueckdrehen-unfertig|vollstaendig-.*|.*-teil)$")
KENNUNG = re.compile(r"[0-9a-f]{8,64}")
UMGEBUNG = re.compile(r"(AWS|B2|AZURE|GOOGLE|ST|OS|RCLONE|RESTIC)_[A-Z0-9_]+|SSH_AUTH_SOCK")
# Zugriffslisten (ACL): Fassung, dann je Eintrag Art, Rechte, Nummer. 2 und 8 sind benannte Benutzer und Gruppen
ACL = ("system.posix_acl_access", "system.posix_acl_default")
MAX_NENNEN = 50


# --- restic -----------------------------------------------------------------------------------------
class Abbruch(Exception):
    pass


def bei_abbruch(*signale):
    def ende(*_):
        for s in signale:
            signal.signal(s, signal.SIG_IGN)
        raise Abbruch
    for s in signale:
        signal.signal(s, ende)


class Restic:
    def __init__(self, zusatz=()):
        self.vorn = ["restic", *zusatz]

    def aus(self, *a):
        p = subprocess.run([*self.vorn, *a], stdin=subprocess.DEVNULL, capture_output=True, check=False)
        return p.returncode, p.stdout, p.stderr.decode("utf-8", "replace")

    def staende(self):
        """(Stände, ob welche fehlen). Ab restic 0.20 verhindert ein einziger beschädigter Eintrag die ganze Liste, dann werden sie einzeln gelesen"""
        rc, aus, fehler = self.aus("--no-lock", "snapshots", "--json")
        if rc == 0 and not re.search(r"^could not load snapshots", fehler, re.M):
            return json.loads(aus) or [], bool(re.search(r'^Ignoring "', fehler, re.M))
        rc, namen, _ = self.aus("--no-lock", "list", "snapshots")
        alle = []
        for k in namen.decode().split():
            r, aus, _ = self.aus("--no-lock", "snapshots", "--json", k)
            with contextlib.suppress(ValueError):
                alle += (json.loads(aus) or []) if r == 0 else []
        if not alle:
            raise Problem(txt("Die Liste der Sicherungsstände ließ sich nicht lesen. Prüfe die Platte oder die Verbindung und versuche es noch einmal.") + "\n" + fehler.strip()[-500:])
        return alle, True

    def knoten(self, stand, *pfade):
        """Jede Datei und jeder Ordner eines Standes, einer nach dem anderen. Bricht das Lesen ab, gibt es einen Fehler, nie eine kürzere Liste"""
        with subprocess.Popen([*self.vorn, "--no-lock", "ls", "--json", *(["--recursive"] if pfade else []), stand, *pfade], stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE) as p:
            fehler = []
            leser = threading.Thread(target=lambda: fehler.append(p.stderr.read()))
            leser.start()
            try:
                for z in p.stdout:
                    d = json.loads(z)
                    if d.get("path") and d.get("type"):
                        yield d
            except BaseException:
                p.kill()
                raise
            finally:
                leser.join()
            if p.wait():
                raise Problem(txt("Der Sicherungsstand ließ sich nicht ganz lesen.") + "\n" + fehler[0].decode("utf-8", "replace").strip()[-500:])


def maskiert(pfad):
    return re.sub(r"([][*?\\])", r"\\\1", pfad)


def darin(pfad, oben):
    return pfad == oben or pfad.startswith(oben.rstrip("/") + "/")


# --- Was ist zurückzuholen? ---------------------------------------------------------------------------
def quellen_aus(text):
    """{Name: Pfad} aus dem QUELLEN-Block einer sicherung.conf"""
    block = re.search(r"^QUELLEN=\((.*?)^\)", text, re.M | re.S)
    return {m[1]: m[2] for m in re.finditer(r'^\s*"([A-Za-z0-9]+)\|(/[^|"]*)\|', block[1] if block else "", re.M)}


def alte_einstellungen(restic, stand, pfad):
    """Die sicherung.conf von damals. Sie liegt weit vorn, nach 64 MB ist Schluss, sonst käme aus der Cloud vielleicht alles"""
    with subprocess.Popen([*restic.vorn, "--no-lock", "dump", stand, pfad], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as p:
        try:
            with tarfile.open(fileobj=p.stdout, mode="r|") as t:
                for m in t:
                    if m.name.removeprefix("./") == "etc/sicherung/sicherung.conf" and m.isfile():
                        return t.extractfile(m).read(1 << 20).decode("utf-8", "replace")
                    if m.offset > 64 << 20:
                        break
        except (tarfile.TarError, OSError, EOFError):
            pass
        finally:
            p.kill()
    return ""


def gruppiert(pfade, heim):
    """[(Art, Name, Pfade)]: das eigene Home, jeder andere Benutzer, jeder Ordner woanders"""
    teile = {}
    for p in pfade:
        m = re.match(r"/home/([^/]+)", p)
        if heim and darin(p, heim):
            teile.setdefault(("home", ""), []).append(p)
        elif m:
            teile.setdefault(("benutzer", m[1]), []).append(p)
        else:
            teile[("ordner", p)] = [p]
    return [(a, n, p) for (a, n), p in teile.items()]


def kuerzer(pfade):
    """Zwischenstände nennen vielleicht jede Datei einzeln"""
    if len(pfade) <= 200:
        return pfade
    oben = os.path.commonpath(pfade)
    return [oben] if oben != "/" else sorted({"/".join(p.split("/")[:3]) for p in pfade})


def uebersicht(restic, wahl="", nur=(), quelle=""):
    """Alle Teile, die zum gewählten Stand passen, mit Größe, und was damals eingetragen war, hier aber fehlt"""
    alle, luecke = restic.staende()
    tags = {t for s in alle for t in s.get("tags") or []}
    namen = sorted(t for t in tags if not KEINE_QUELLE.match(t))
    nur_teil = sorted(t[:-5] for t in tags if t.endswith("-teil") and t[:-5] not in namen)
    if not quelle:
        quelle = next((q for q in ("home", "cloud") if {q, q + "-teil"} & tags), None) or next(iter([n for n in namen if n not in ("system", "container", "ausnahmen")] + nur_teil + namen), "")
    if not quelle:
        raise Problem(txt("In diesem Archiv ist noch keine Sicherung von Restwell."))
    a = staendewahl.Staende(alle, quelle)
    try:
        haupt, neuer = a.haupt(wahl)
    except staendewahl.KeinStand as x:
        da = a.von(quelle) + a.von(quelle + "-teil")
        if x.args[0] != 3 or not da:
            raise Problem(txt("Diesen Sicherungsstand gibt es nicht.")) from x
        haupt, neuer = max(da, key=lambda s: s["z"]), None      # Nur Unvollständiges: lieber das als nichts, und es steht dabei
    stand = {quelle: (haupt, "haupt")}
    for n in namen:
        if n != quelle and (d := a.dazu(haupt, n)):
            stand[n] = d[:2]
    for n in nur_teil:
        s = [x for x in a.von(n + "-teil") if x["hostname"] == haupt["hostname"]]
        if n != quelle and s:
            stand[n] = s[-1], "zwischen"

    system, conf = stand.get("system"), {}
    knoten_system = list(restic.knoten(system[0]["id"])) if system else []
    for d in knoten_system:
        if d["path"].endswith("/dateien.tar"):
            conf = quellen_aus(alte_einstellungen(restic, system[0]["id"], d["path"]))
    heim = conf.get("home") or next(iter(stand["home"][0]["paths"] if "home" in stand else []), "")

    teile = []
    for n, (s, art) in stand.items():
        if n in ("system", "container", "ausnahmen"):
            gruppen = [(n, "", s["paths"])]
        else:
            gruppen = gruppiert(kuerzer(s["paths"]), heim)
        for was, name, pfade in gruppen:
            if nur and was not in nur:
                continue
            teile.append({"art": was, "name": name, "quelle": n, "pfade": pfade, "stand": s["id"], "zeit": int(s["t"].timestamp()), "passt": art,
                          "halb": art == "zwischen" or a.halb(s), "bytes": 0, "dateien": 0, "gewaehlt": art in ("haupt", "gleich", "davor")})
    for kennung in dict.fromkeys(t["stand"] for t in teile):
        dazu = [t for t in teile if t["stand"] == kennung]
        for d in knoten_system if system and kennung == system[0]["id"] else restic.knoten(kennung):
            for t in dazu:
                if any(darin(d["path"], p) for p in t["pfade"]):
                    t["bytes"] += d.get("size") or 0
                    t["dateien"] += 1
            if d["path"].endswith("/stand") and system and kennung == system[0]["id"]:
                for t in dazu:
                    t["gesammelt"] = int(zeitpunkt(d["mtime"]) // 10**9)
    fehlt = []
    for p in conf.values():
        if not any(darin(p, q) for t in teile for q in t["pfade"]) and not nur:
            fehlt.append({"pfad": p, "teilweise": any(darin(q, p) for t in teile for q in t["pfade"])})
    waehlbar = [{"id": s["id"], "zeit": int(s["t"].timestamp()), "rechner": s["hostname"], "halb": a.halb(s)} for s in a.von(quelle) + a.von(quelle + "-teil")]
    return {"staende": sorted(waehlbar, key=lambda s: -s["zeit"]), "stand": haupt["id"], "zeit": int(haupt["t"].timestamp()), "rechner": haupt["hostname"], "cloud": quelle == "cloud",
            "halb": a.halb(haupt), "neuer": int(neuer["t"].timestamp()) if neuer else 0, "teile": [t for t in teile if t["dateien"]], "fehlt": fehlt, "luecke": luecke}


# --- Platz und Ziel ---------------------------------------------------------------------------------
def bedarf(menge, anzahl):
    """Jede Datei und jeder Ordner belegt auch selbst Platz"""
    return menge + 4096 * anzahl


def platz(fd):
    """(frei, was davon frei bleiben soll)"""
    f = os.fstatvfs(fd)
    return f.f_bavail * f.f_frsize, min(1 << 30, f.f_blocks * f.f_frsize // 20)


def stelle(fd):
    """(Gerät, Ort innerhalb dieses Dateisystems), auch wenn derselbe Ordner an mehreren Stellen eingehängt ist"""
    nr, pfad = dateien.einhaengung(fd)[0], os.readlink(f"/proc/self/fd/{fd}")

    def klar(t):
        return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), t)
    with open("/proc/self/mountinfo", encoding="utf-8", errors="surrogateescape") as f:
        for z in f:
            t = z.split(" ")
            if int(t[0]) == nr and darin(pfad, klar(t[4])):
                art = t[t.index("-") + 1]
                return t[2], os.path.normpath(os.path.join(klar(t[3]), os.path.relpath(pfad, klar(t[4])))), art
    raise Problem(txt("Auf welchem Laufwerk dieser Ordner liegt, lässt sich nicht sicher feststellen. Bitte wähle einen anderen."))


def sieht_aus_wie_archiv(fd):
    return {"config", "data", "index", "keys", "snapshots"} <= set(os.listdir(fd))


def ziel_pruefen(fd, archivort):
    """Lehnt ab, was nicht sicher geht. True: Das Archiv liegt auf demselben Laufwerk"""
    wo = stelle(fd)
    if wo[2] in ("tmpfs", "ramfs", "proc", "sysfs", "devtmpfs", "devpts", "cgroup2"):
        raise Problem(txt("Dieser Ordner liegt nur im Arbeitsspeicher und wäre nach dem Ausschalten leer. Bitte wähle einen Ordner auf einer Platte."))
    gleich = False
    if archivort:
        a = dateien.ordner_oeffnen(archivort)
        try:
            da = stelle(a)
        finally:
            os.close(a)
        gleich = da[0] == wo[0]
        if gleich and darin(wo[1], da[1]):
            raise Problem(txt("Dieser Ordner liegt im Archiv deiner Sicherung. Dorthin schreibt Restwell nichts anderes. Bitte wähle einen anderen."))
    # Auch ein Archiv, von dem hier nichts bekannt ist, zum Beispiel über einen Zugang zum eigenen Rechner
    jetzt = os.dup(fd)
    try:
        while True:
            if sieht_aus_wie_archiv(jetzt):
                raise Problem(txt("Dieser Ordner liegt in einem Archiv von restic. Dorthin schreibt Restwell nichts anderes. Bitte wähle einen anderen."))
            oben = os.open("..", os.O_RDONLY | os.O_DIRECTORY, dir_fd=jetzt)
            ende = os.path.sameopenfile(oben, jetzt)
            os.close(jetzt)
            jetzt = oben
            if ende:
                break
    finally:
        os.close(jetzt)
    return gleich


def kann_alles(fd):
    """Probiert aus, ob sich hier Eigentümer, Rechte, Verknüpfungen, Zugriffslisten und alle Namen ablegen lassen"""
    n = f".restwell-probe-{secrets.token_hex(6)}"
    os.mkdir(n, 0o700, dir_fd=fd)
    p = os.open(n, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
    try:
        d = os.open("Aa: ?", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=p)
        try:
            os.fchown(d, 12345, 12346)
            os.fchmod(d, 0o640)
            s = os.fstat(d)
            os.setxattr(d, "user.restwell", b"1")
            os.setxattr(d, ACL[0], struct.pack("<I" + "HHI" * 5, 2, 1, 6, 0xffffffff, 2, 4, 12347, 4, 4, 0xffffffff, 16, 4, 0xffffffff, 32, 0, 0xffffffff))
            gut = (s.st_uid, s.st_gid, stat.S_IMODE(s.st_mode)) == (12345, 12346, 0o640) and os.getxattr(d, "user.restwell") == b"1"
        finally:
            os.close(d)
        os.link("Aa: ?", "b", src_dir_fd=p, dst_dir_fd=p)
        os.symlink("nirgends", "c", dir_fd=p)
        os.mkdir("aA: ?", dir_fd=p)      # Groß und klein ist zweierlei
        return gut
    except OSError as x:
        if x.errno in (errno.ENOSPC, errno.EDQUOT, errno.EROFS, errno.EIO):
            raise
        return False
    finally:
        os.close(p)
        dateien.loeschen_in(fd, n, dateien.einhaengung(fd))


def ordner_pruefen(wohin, archivort):
    """Öffnet den gewählten Ordner. (geöffneter Ordner, ob das Archiv auf demselben Laufwerk liegt)"""
    if not isinstance(wohin, str) or not wohin.startswith("/") or not wohin.isprintable():
        raise Problem(txt("Bitte den ganzen Pfad eines vorhandenen Ordners angeben, er beginnt mit einem Schrägstrich."))
    try:
        fd = dateien.ordner_oeffnen(wohin)
    except FileNotFoundError as x:
        raise Problem(txt("Den Ordner {0} gibt es nicht.").format(wohin)) from x
    except Problem as x:
        raise Problem(txt("{0} ist kein Ordner, oder eine Verknüpfung führt woandershin. Bitte wähle den Ordner selbst.").format(wohin)) from x
    try:
        gleich = ziel_pruefen(fd, archivort)
        if not kann_alles(fd):
            raise Problem(txt("Auf dem Laufwerk von {0} gingen Eigentümer, Zugriffsrechte oder Namen von Dateien verloren. Das ist bei Windows-Dateisystemen so (NTFS, exFAT, FAT32). "
                              "Bitte wähle einen Ordner auf einem Laufwerk mit ext4, Btrfs oder XFS.").format(wohin))
        return fd, gleich
    except BaseException:
        os.close(fd)
        raise


# --- Im Dienst: holen, zuordnen, prüfen ---------------------------------------------------------------
def zeitpunkt(text):
    """Nanosekunden seit 1970"""
    m = re.fullmatch(r"(.{19})(?:\.(\d+))?(.*)", text)
    return int(datetime.fromisoformat(m[1] + m[3].replace("Z", "+00:00")).timestamp()) * 10**9 + int((m[2] or "0").ljust(9, "0")[:9])


def rechte(d):
    """Die Zugriffsrechte eines Knotens wie bei chmod. restic schreibt sie in der Zählweise von Go"""
    m = d.get("mode") or 0
    return m & 0o777 | (stat.S_ISUID if m & 1 << 23 else 0) | (stat.S_ISGID if m & 1 << 22 else 0) | (stat.S_ISVTX if m & 1 << 20 else 0)


class Zuordnung:
    """Nummern von Benutzern und Gruppen können hier andere sein. Es zählt der Name. Gibt es ihn hier nicht, gehört die Datei dem, der zurückholt"""

    def __init__(self, uid, gid):
        self.ich, self.karte, self.fremd = {"u": uid, "g": gid}, {}, {}

    def lernen(self, restic, stand, proben):
        """proben: {("u" oder "g", Nummer): ein Pfad, dem sie gehört}"""
        self.karte, self.fremd = {}, {}
        offen = dict(proben)
        pfade = sorted(set(proben.values()))
        for i in range(0, len(pfade), 200):
            _, aus, _ = restic.aus("--no-lock", "find", "--json", "-s", stand, *map(maskiert, pfade[i:i + 200]))
            with contextlib.suppress(ValueError):
                for m in (m for s in json.loads(aus) or [] for m in s.get("matches") or []):
                    for art, feld, nr, suchen in ("u", "user", "uid", pwd.getpwnam), ("g", "group", "gid", grp.getgrnam):
                        k = art, m.get(nr) or 0
                        if offen.get(k) == m["path"]:
                            del offen[k]
                            name = m.get(feld) or ("root" if not k[1] else "")
                            try:
                                self.karte[k] = suchen(name)[2]
                            except KeyError:
                                self.fremd[k] = name or str(k[1])
        for k in offen:
            self.fremd[k] = str(k[1])

    def neu(self, art, nr):
        return self.karte.get((art, nr), self.ich[art])


def ort_suchen(oben, teil):
    """Der wirkliche Name zu einem, in dem restic unlesbare Zeichen ersetzt hat (sehr alte Dateien, die nicht in UTF-8 benannt sind)"""
    def glatt(t):
        return re.sub("\ufffd+", "\ufffd", t)
    if "\ufffd" in teil:
        for n in os.listdir(oben):
            if glatt(os.fsencode(n).decode("utf-8", "replace")) == glatt(teil):
                return n
    return teil


class Pruefer:
    """Vergleicht Datei für Datei mit dem Archiv, was wirklich angekommen ist, und ordnet Eigentümer zu. Den Inhalt vergleicht restic selbst (--verify), mehr aber
    nicht: Falsche Eigentümer, Rechte und Zeiten meldet es nicht (nachgemessen mit 0.16.4, 0.17.3 und 0.18.1)"""

    def __init__(self, wurzel, weg, zuordnung):
        self.wurzel, self.weg, self.z = wurzel, weg, zuordnung      # weg: Anfang des Pfads, der im Ziel fehlt
        self.ordner, self.offen = None, None
        self.maengel, self.maengel_zahl, self.sonder, self.geraete, self.acl_offen, self.anzahl = [], 0, [], [], 0, 0
        self.fremd = {}

    def mangel(self, pfad, was):
        self.maengel_zahl += 1
        if len(self.maengel) < MAX_NENNEN:
            self.maengel.append(f"{pfad}: {was}")

    def _oben(self, rel):
        if self.ordner != rel:
            self.zu()
            echt = []
            fd = os.dup(self.wurzel)
            try:
                for t in rel.split("/") if rel else []:
                    echt.append(ort_suchen(fd, t))
                    neu = os.open(echt[-1], os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                    os.close(fd)
                    fd = neu
            except BaseException:
                os.close(fd)
                raise
            self.ordner, self.offen = rel, fd
        return self.offen

    def zu(self):
        if self.offen is not None:
            os.close(self.offen)
        self.ordner = self.offen = None

    def acl(self, pfad):
        for n in ACL:
            try:
                roh = os.getxattr(pfad, n, follow_symlinks=False)
            except OSError:
                continue
            neu = roh[:4]
            for art, darf, nr in struct.iter_unpack("<HHI", roh[4:]):
                k = {2: "u", 8: "g"}.get(art)
                if k and (k, nr) in self.z.karte:
                    nr = self.z.karte[k, nr]
                elif k:
                    self.acl_offen += 1
                neu += struct.pack("<HHI", art, darf, nr)
            if neu != roh:
                os.setxattr(pfad, n, neu, follow_symlinks=False)

    def knoten(self, d):
        rel = d["path"][len(self.weg):].strip("/")
        art, soll = d["type"], rechte(d)
        if art == "socket":
            return      # entsteht beim Start eines Programms neu
        self.anzahl += 1
        try:
            oben = self._oben(os.path.dirname(rel))
            n = ort_suchen(oben, os.path.basename(rel)) if rel else "."
            s = os.stat(n, dir_fd=oben, follow_symlinks=False)
        except OSError as x:
            if x.errno not in (errno.ENOENT, errno.ENOTDIR, errno.ELOOP):
                raise
            if art in ("dev", "chardev"):
                self.geraete.append(d["path"])
            else:
                self.mangel(d["path"], txt("fehlt"))
            return
        voll = f"/proc/self/fd/{oben}/{n}"
        passt = {"file": stat.S_ISREG, "dir": stat.S_ISDIR, "symlink": stat.S_ISLNK, "fifo": stat.S_ISFIFO, "dev": stat.S_ISBLK, "chardev": stat.S_ISCHR}.get(art)
        if not passt or not passt(s.st_mode):
            self.mangel(d["path"], txt("ist etwas anderes als in der Sicherung"))
            return
        if art == "file" and s.st_size != (d.get("size") or 0):
            self.mangel(d["path"], txt("hat eine andere Größe"))
        if art == "file" and soll & (stat.S_ISUID | stat.S_ISGID):
            soll &= 0o1777
            self.sonder.append(d["path"])
        alt = {"u": d.get("uid") or 0, "g": d.get("gid") or 0}
        for k, nr in alt.items():
            if (k, nr) in self.z.fremd:
                w = k, self.z.fremd[k, nr]
                self.fremd[w] = self.fremd.get(w, 0) + 1
        neu = self.z.neu("u", alt["u"]), self.z.neu("g", alt["g"])
        if (s.st_uid, s.st_gid) != neu:
            os.chown(n, *neu, dir_fd=oben, follow_symlinks=False)
        if art != "symlink":
            self.acl(voll)
            if not rel or self.sonder[-1:] == [d["path"]] or stat.S_IMODE(os.stat(n, dir_fd=oben, follow_symlinks=False).st_mode) & 0o6000 != soll & 0o6000:
                os.chmod(n, soll, dir_fd=oben)
        zeit = zeitpunkt(d["mtime"])
        if not rel:      # den Ordner selbst legt restic nur an, ohne ihm etwas davon mitzugeben
            os.utime(n, ns=(zeit, zeit), dir_fd=oben)
        s = os.stat(n, dir_fd=oben, follow_symlinks=False)
        if (s.st_uid, s.st_gid) != neu:
            self.mangel(d["path"], txt("gehört nicht dem richtigen Benutzer"))
        if art != "symlink" and stat.S_IMODE(s.st_mode) != soll:
            self.mangel(d["path"], txt("hat andere Zugriffsrechte"))
        if abs(s.st_mtime_ns - zeit) > 1000:
            self.mangel(d["path"], txt("hat ein anderes Änderungsdatum"))


def zaehlen(restic, teil):
    """Was kommt? Menge, Anzahl, und zu jeder Nummer eines Benutzers oder einer Gruppe ein Beispiel"""
    menge = anzahl = 0
    proben, arten = {}, {}
    for d in restic.knoten(teil["stand"], *teil["pfade"]):
        if not any(darin(d["path"], p) for p in teil["pfade"]):
            continue
        if d["path"] in teil["pfade"]:
            arten[d["path"]] = d["type"]
        menge, anzahl = menge + (d.get("size") or 0), anzahl + 1
        for k in ("u", d.get("uid") or 0), ("g", d.get("gid") or 0):
            proben.setdefault(k, d["path"])
    fehlend = [p for p in teil["pfade"] if p not in arten]
    return menge, anzahl, proben, arten, fehlend


def platz_oder(x):
    return txt("Auf der Platte ist kein Platz mehr frei.") if getattr(x, "errno", 0) in (errno.ENOSPC, errno.EDQUOT) else dateien.fehlertext(x)


def teil_holen(restic, wurzel, teil, gezaehlt, zuordnung, melden):
    menge, anzahl, proben, arten, fehlend = gezaehlt
    erg = {"ordner": teil["ordner"], "ganz": False, "dateien": anzahl, "bytes": menge, "maengel": [f"{p}: {txt('fehlt')}" for p in fehlend[:MAX_NENNEN]],
           "maengel_zahl": len(fehlend), "sonder": [], "sonder_zahl": 0, "geraete": [], "fremd": [], "acl_offen": 0, "fehler": ""}
    if not anzahl:
        erg["fehler"] = txt("Davon ist in diesem Sicherungsstand nichts enthalten.")
        return erg
    try:
        os.mkdir(teil["ordner"], 0o700, dir_fd=wurzel)
    except OSError as x:      # Voll gelaufen bei einem Teil davor: Was schon da ist, zählt trotzdem
        erg["fehler"] = platz_oder(x)
        return erg
    unten = os.open(teil["ordner"], os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=wurzel)
    pruefer = None
    try:
        # Ein einzelner Ordner kommt ohne den Pfad davor. restic schreibt über den geöffneten Ordner: Verschwindet das Laufwerk, landet nichts woanders
        einer = len(teil["pfade"]) == 1 and arten.get(teil["pfade"][0]) == "dir" and teil["pfade"][0] != "/"
        was = [f"{teil['stand']}:{teil['pfade'][0]}"] if einer else [teil["stand"], *(x for p in teil["pfade"] for x in ("--include", maskiert(p)))]
        ort = os.environ.get("RESTIC_REPOSITORY", "")
        # Die Sperre verhindert, dass ein anderer Rechner gleichzeitig aufräumt. Nur auf einem schreibgeschützten Archiv lässt sie sich nicht anlegen
        sperre = ["--no-lock"] if ort.startswith("/") and os.statvfs(ort).f_flag & os.ST_RDONLY else ["--retry-lock", "10m"]
        vorher, fertig = platz(wurzel)[0], threading.Event()
        with subprocess.Popen([*restic.vorn, *sperre, "restore", *was, "--target", f"/proc/self/fd/{wurzel}/{teil['ordner']}", "--verify"], stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, pass_fds=[wurzel]) as p:
            def zeigen():
                while not fertig.wait(1):
                    with contextlib.suppress(OSError):
                        melden(min(99, max(0, int(100 * (vorher - platz(wurzel)[0]) / max(1, bedarf(menge, anzahl))))), False)
            f = threading.Thread(target=zeigen)
            f.start()
            try:
                meldung = b""
                for z in p.stderr:
                    meldung = (meldung + z)[-3000:]
                rc = p.wait()
            except Abbruch:      # restic hat das Signal auch bekommen. Warten, bis es seine Sperre aus dem Archiv geräumt hat: Ein zweites Signal würde es hart beenden
                p.stderr.read()
                p.wait()
                raise
            finally:
                fertig.set()
                f.join()
        if rc:
            text = meldung.decode("utf-8", "replace").strip()
            if re.search("no space left|disk quota", text, re.I):
                erg["fehler"] = platz_oder(OSError(errno.ENOSPC, ""))
            else:
                erg["fehler"] = txt("restic konnte nicht alles zurückholen oder prüfen.")
            erg["einzelheiten"] = text[-1500:]
        melden(100, True)
        pruefer = Pruefer(unten, teil["pfade"][0] if einer else "", zuordnung)
        zuordnung.lernen(restic, teil["stand"], proben)
        if not einer:      # Die Ordner über den gewählten Pfaden sind nur der Weg dorthin
            for o in sorted({"/".join(p.strip("/").split("/")[:i]) for p in teil["pfade"] for i in range(1, p.count("/"))} - {p.strip("/") for p in teil["pfade"]}):
                with contextlib.suppress(FileNotFoundError):
                    os.chown(o, *zuordnung.ich.values(), dir_fd=unten, follow_symlinks=False)
                    os.chmod(o, 0o700, dir_fd=unten)
        for d in restic.knoten(teil["stand"], *teil["pfade"]):
            if any(darin(d["path"], p) for p in teil["pfade"]):
                pruefer.knoten(d)
        if pruefer.anzahl == 0:
            erg["fehler"] = erg["fehler"] or txt("Davon ist in diesem Sicherungsstand nichts enthalten.")
        if not einer:
            os.chown(unten, *zuordnung.ich.values())
        if dateien.LIBC.syncfs(unten):
            raise OSError(errno.EIO, os.strerror(errno.EIO))
    except (OSError, Problem, subprocess.SubprocessError, ValueError) as x:
        erg["fehler"] = erg["fehler"] or platz_oder(x)
    finally:
        if pruefer:
            pruefer.zu()
            erg["maengel"] = (erg["maengel"] + pruefer.maengel)[:MAX_NENNEN]
            erg["maengel_zahl"] += pruefer.maengel_zahl
            erg.update(sonder=pruefer.sonder[:MAX_NENNEN], sonder_zahl=len(pruefer.sonder), geraete=pruefer.geraete[:MAX_NENNEN], acl_offen=pruefer.acl_offen,
                       fremd=[[k, n, z] for (k, n), z in pruefer.fremd.items()])
        os.close(unten)
    erg["ganz"] = not erg["fehler"] and not erg["maengel_zahl"]
    return erg


def holen(restic, auftrag, antworten):
    wurzel = os.open(ZIEL, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        s = os.fstat(wurzel)
        if [s.st_dev, s.st_ino] != auftrag["ordner"] or os.listdir(wurzel):
            raise Problem(txt("Der neue Ordner ist nicht der, den Restwell angelegt hat. Es wurde nichts zurückgeholt."))
        teile = auftrag["teile"]
        gezaehlt = [zaehlen(restic, t) for t in teile]
        brauche, (frei, reserve) = sum(bedarf(g[0], g[1]) for g in gezaehlt), platz(wurzel)
        if brauche + reserve > frei:
            raise Problem(txt("Der Platz reicht nicht: Nötig sind {0}, frei sind {1}. Wähle ein anderes Ziel, schaffe Platz oder hole weniger zurück.").format(
                groesse(brauche + reserve), groesse(frei)))
        zuordnung, erg = Zuordnung(auftrag["uid"], auftrag["gid"]), []
        for i, t in enumerate(teile):
            erg.append(teil_holen(restic, wurzel, t, gezaehlt[i], zuordnung, lambda p, pruefen, i=i: antworten({"fortschritt": p, "teil": i, "pruefen": pruefen})))
        antworten({"geholt": erg})
    finally:
        os.close(wurzel)


def arbeiten(zusatz):
    antworten = antworter()
    bei_abbruch(signal.SIGTERM, signal.SIGINT)
    try:
        auftrag = json.loads(sys.stdin.buffer.readline())
        os.environ.update(auftrag.get("umgebung") or {})
        restic = Restic(zusatz)
        if auftrag["was"] == "liste":
            antworten({"liste": uebersicht(restic, auftrag.get("stand") or "", auftrag.get("nur") or (), auftrag.get("quelle") or "")})
        else:
            holen(restic, auftrag, antworten)
    except (Problem, OSError, ValueError) as x:
        antworten({"fehler": dateien.fehlertext(x)})
        return 1
    except Abbruch:
        return 130
    return 0


# --- Als root: Ordner anlegen, Dienst starten, abschließen ----------------------------------------------
def antworter():
    schloss = threading.Lock()

    def antworten(d):
        with schloss, contextlib.suppress(BrokenPipeError):      # Ist die Anzeige weg, geht es trotzdem weiter
            sys.stdout.write(json.dumps(d) + "\n")
            sys.stdout.flush()
    return antworten


def verweis(name, pfad):
    """systemd verträgt nicht jedes Zeichen in einem Pfad, zum Beispiel keine Anführungszeichen. Es bekommt deshalb nur diese Verknüpfung mit festem Namen"""
    ort = f"{ZIEL}-{name}"
    with contextlib.suppress(FileNotFoundError):
        os.unlink(ort)
    os.symlink(pfad, ort)
    return ort


class Verwalter:
    def __init__(self, benutzer, archivort, befehl, eigenschaften, umgebung=None):
        self.b, self.archivort, self.befehl, self.eig, self.umgebung = pwd.getpwnam(benutzer), archivort, befehl, eigenschaften, umgebung or {}
        self.antworten = antworter()

    def dienst(self, auftrag, ordner=None):
        """Der abgeschottete Dienst. Ohne Ordner darf er nur lesen und hat keine zusätzlichen Rechte. Gibt seine letzte Antwort zurück"""
        if subprocess.run(["systemctl", "is-active", "--quiet", DIENST + ".service"], check=False).returncode == 0:
            raise Problem(txt("Gerade läuft schon eine andere Abfrage des Archivs. Bitte versuche es gleich noch einmal."))
        eig = [*self.eig]
        if ordner:
            os.makedirs(ZIEL, 0o700, exist_ok=True)
            eig += [f"BindPaths={verweis('ort', ordner)}:{ZIEL}", f"ReadWritePaths={ZIEL}", f"AmbientCapabilities={RECHTE}", f"CapabilityBoundingSet={RECHTE}"]
        argv = ["systemd-run", "--quiet", "--collect", "--wait", "--pipe", f"--unit={DIENST}", f"--description=Restwell: {txt('Abfrage des Archivs')}"]
        letzte = None
        p = subprocess.Popen([*argv, *(x for e in eig for x in ("-p", e)), "--", *self.befehl], stdin=subprocess.PIPE, stdout=subprocess.PIPE, start_new_session=True)
        try:
            with contextlib.suppress(BrokenPipeError):
                p.stdin.write(json.dumps({**auftrag, "umgebung": self.umgebung}).encode() + b"\n")
                p.stdin.close()
            for z in p.stdout:
                try:
                    d = json.loads(z)
                except ValueError:
                    continue
                if "fortschritt" in d:
                    self.antworten(d)
                elif isinstance(d, dict):
                    letzte = d
            p.wait()
        except BaseException:
            subprocess.run(["systemctl", "stop", DIENST + ".service"], check=False, capture_output=True)
            p.wait()
            raise
        finally:
            if ordner:
                with contextlib.suppress(OSError):
                    os.unlink(f"{ZIEL}-ort")
                    os.rmdir(ZIEL)
        if not letzte:
            raise Problem(txt("Der Auftrag wurde abgebrochen, oder Restwell konnte das Archiv nicht öffnen."))
        if "fehler" in letzte:
            raise Problem(letzte["fehler"])
        return letzte

    def pruefen(self, a):
        """Was hier ankommt, gibt root an andere Programme weiter"""
        teile = a.get("teile")
        gut = isinstance(teile, list) and 0 < len(teile) <= 500 and name_gut(a.get("name"))
        for t in teile if gut else []:
            gut = gut and isinstance(t, dict) and isinstance(t.get("stand"), str) and KENNUNG.fullmatch(t["stand"]) and name_gut(t.get("ordner")) and isinstance(t.get("text"), str) \
                and isinstance(t.get("pfade"), list) and t["pfade"] and all(isinstance(p, str) and p.startswith("/") and "\0" not in p for p in t["pfade"])
        if not gut or len({t["ordner"] for t in teile}) != len(teile):
            raise Problem(txt("Der Auftrag ist unlesbar."))
        return [{k: t[k] for k in ("stand", "pfade", "ordner", "text")} for t in teile]

    def holen(self, a):
        teile = self.pruefen(a)
        fd, _ = ordner_pruefen(a.get("wohin"), self.archivort)
        fest = ""
        try:
            # Ein ganz neuer Ordner. Bis alles geprüft ist, kommt nur root hinein, und der Name sagt, dass er nicht fertig ist
            name, i = a["name"], 2
            while any(os.path.lexists(f"/proc/self/fd/{fd}/{name}{z}") for z in ("", *ZUSAETZE())):
                name, i = f"{a['name']} ({i})", i + 1
            unfertig, halb = (name + z for z in ZUSAETZE())
            os.mkdir(unfertig, 0o700, dir_fd=fd)
            os.fsync(fd)
            fest = os.path.join(a["wohin"], unfertig)
            neu = os.open(unfertig, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            try:
                s = os.fstat(neu)
                erg = self.dienst({"was": "holen", "teile": teile, "ordner": [s.st_dev, s.st_ino], "uid": self.b.pw_uid, "gid": self.b.pw_gid}, fest)["geholt"]
                ganz = len(erg) == len(teile) and all(e["ganz"] for e in erg)
                try:
                    d = os.open(txt("Was hier liegt") + ".txt", os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=neu)
                    with os.fdopen(d, "w", encoding="utf-8", errors="replace") as f:
                        f.write(bericht(teile, erg, ganz))
                        f.flush()
                        os.fchown(d, self.b.pw_uid, self.b.pw_gid)
                        os.fsync(d)
                except OSError:      # Auf einer vollen Platte passt auch der Zettel nicht mehr. Dass etwas fehlt, zeigt dann die Anzeige
                    if ganz:
                        raise
                os.fchown(neu, self.b.pw_uid, self.b.pw_gid)
                os.fsync(neu)
            finally:
                os.close(neu)
            heisst = name if ganz else halb
            dateien.umbenennen(f"fd:{fd}/{unfertig}", f"fd:{fd}/{heisst}")
            fest = ""
            self.antworten({"fertig": {"ort": os.path.join(a["wohin"], heisst), "ganz": ganz, "teile": erg}})
        except (Problem, OSError) as x:
            if fest and not self._leer_weg(fd, os.path.basename(fest)):
                raise Problem(dateien.fehlertext(x) + "\n" + unfertig_text(fest)) from x
            raise
        except Abbruch:
            if fest and not self._leer_weg(fd, os.path.basename(fest)):
                self.antworten({"fehler": txt("Abgebrochen.") + "\n" + unfertig_text(fest)})
            raise
        finally:
            os.close(fd)

    @staticmethod
    def _leer_weg(fd, name):
        """Ein noch leerer Ordner verschwindet wieder. Liegt schon etwas darin, bleibt er"""
        try:
            os.rmdir(name, dir_fd=fd)
            return True
        except OSError:
            return False

    def schleife(self):
        bei_abbruch(signal.SIGTERM, signal.SIGINT, signal.SIGHUP)
        try:
            for zeile in sys.stdin.buffer:
                try:
                    a = json.loads(zeile)
                    was = a.get("was")
                    if was == "liste":
                        stand = a.get("stand") or ""
                        if stand and not KENNUNG.fullmatch(stand):
                            raise Problem(txt("Diesen Sicherungsstand gibt es nicht."))
                        self.antworten(self.dienst({"was": "liste", "stand": stand, "nur": a.get("nur") or [], "quelle": a.get("quelle") or ""}))
                    elif was == "ziel":
                        fd, gleich = ordner_pruefen(a.get("wohin"), self.archivort)
                        frei, reserve = platz(fd)
                        os.close(fd)
                        self.antworten({"ziel": {"frei": frei, "reserve": reserve, "gleich": gleich}})
                    elif was == "holen":
                        self.holen(a)
                    else:
                        raise Problem(txt("Der Auftrag ist unlesbar."))
                except (Problem, OSError, ValueError, AttributeError, TypeError) as x:
                    self.antworten({"fehler": dateien.fehlertext(x)})
        except Abbruch:
            return 130
        return 0


def ZUSAETZE():
    return " " + txt("(unfertig)"), " " + txt("(unvollständig)")


def name_gut(n):
    return isinstance(n, str) and n.strip() == n and n not in ("", ".", "..") and "/" not in n and n.isprintable() and len(os.fsencode(n)) < 200


def unfertig_text(ort):
    return txt("Was schon ankam, ist nicht geprüft. Es liegt in {0} und ist nur für den Verwalter des Rechners lesbar. "
               "Löschen kannst du es im Terminal mit:\nsudo rm -r -- {1}").format(ort, "'" + ort.replace("'", "'\\''") + "'")


def maengel_text(e):
    """Was bei einem Teil zu sagen ist, als Liste von Absätzen"""
    a = []
    if e["fehler"]:
        a.append(e["fehler"])
    if e["maengel_zahl"]:
        a.append(txt("Das stimmt nicht mit der Sicherung überein ({0}):").format(e["maengel_zahl"]) + "".join(f"\n  {m}" for m in e["maengel"])
                 + (txt("\n  ... und weitere") if e["maengel_zahl"] > len(e["maengel"]) else ""))
    for k, n, z in e["fremd"]:
        a.append((txt("Den Benutzer „{0}“ gibt es auf diesem Rechner nicht. Seine Dateien gehören jetzt dir ({1}).") if k == "u" else
                  txt("Die Gruppe „{0}“ gibt es auf diesem Rechner nicht. Ihre Dateien haben jetzt deine Gruppe ({1}).")).format(n, z))
    if e["acl_offen"]:
        a.append(txt("Bei {0} zusätzlichen Zugriffsrechten ließ sich nicht feststellen, für wen sie galten. Prüfe sie, bevor du diese Dateien mit anderen teilst.").format(e["acl_offen"]))
    if e["sonder"]:
        a.append(txt("Diese Programme liefen mit den Rechten eines anderen Benutzers, oft des Verwalters. Dieses Sonderrecht hat Restwell zur Sicherheit entfernt ({0}):").format(e["sonder_zahl"])
                 + "".join(f"\n  {p}" for p in e["sonder"]))
    if e["geraete"]:
        a.append(txt("Gerätedateien wurden nicht angelegt, das System macht das selbst:") + "".join(f"\n  {p}" for p in e["geraete"]))
    return a


def bericht(teile, erg, ganz):
    z = [txt("Zurückgeholt von Restwell am {0}").format(datetime.now().strftime("%d.%m.%Y %H:%M")), "",
         txt("Alles ist da und wurde mit der Sicherung verglichen.") if ganz else txt("ACHTUNG: Nicht alles ist angekommen. Was fehlt, steht beim jeweiligen Ordner."), ""]
    for t, e in zip(teile, erg):
        z += [f"{'✅' if e['ganz'] else '❌'} {t['ordner']}", *("  " + x for x in t["text"].split("\n")), *("  " + x.replace("\n", "\n  ") for x in maengel_text(e))]
        if e.get("einzelheiten"):
            z += ["  " + txt("Einzelheiten für die Fehlersuche:"), "    " + e["einzelheiten"].replace("\n", "\n    ")]
        z.append("")
    return "\n".join(z)


# --- Anzeige, für Terminal und Oberfläche ---------------------------------------------------------------
def groesse(n):
    for e in ("B", "KB", "MB", "GB", "TB"):
        if n < 1000 or e == "TB":
            return f"{n:.0f} {e}" if e == "B" or n >= 100 else f"{n:.1f} {e}".replace(".", txt(","))
        n /= 1000
    return ""


def wann(t):
    return datetime.fromtimestamp(t).strftime("%d.%m.%Y %H:%M")


def titel(t, cloud=False):
    a = t["art"]
    if a == "home":
        return txt("Dein Home (Auswahl für die Cloud)") if cloud else txt("Dein Home")
    return {"benutzer": txt("Home von {0}").format(t["name"]), "ordner": t["name"], "system": txt("Programme und Einstellungen"),
            "container": txt("VeraCrypt-Container"), "ausnahmen": txt("Trotz Ausschluss gesicherte Dateien")}[a]


def hinweise(t, haupt):
    """Was der Benutzer zu einem Teil wissen muss, bevor er ihn wählt"""
    h = []
    if t["passt"] == "zwischen":
        h.append(txt("Diese Sicherung wurde nie fertig. Es gibt nur den Anfang davon."))
    elif t["halb"]:
        h.append(txt("Dieser Sicherungsstand ist unvollständig, einzelne Dateien fehlen darin."))
    if t["passt"] == "vielleicht":
        h.append(txt("Entstand nach dem gewählten Stand. Ob beides zusammengehört, ist bei älteren Sicherungen nicht vermerkt."))
    elif t["passt"] == "neuer":
        h.append(txt("Hiervon gibt es nur einen neueren Stand. Nach einem Trojaner sind die Dateien darin vielleicht schon verschlüsselt."))
    elif t["passt"] == "davor":
        h.append(txt("Stammt aus einer früheren Sicherung als der gewählte Stand."))
    if t["art"] == "system":
        h.append(txt("Wird nur abgelegt, nicht installiert."))
        if t.get("gesammelt") and haupt - t["gesammelt"] > 93600:
            h.append(txt("Eingesammelt wurde das schon am {0}.").format(wann(t["gesammelt"])))
    return h


def auftrag_bauen(liste, teile, wohin):
    """Aus der Auswahl wird der Auftrag. Jeder Teil bekommt einen eigenen Ordner, gleiche Namen eine Nummer"""
    plan, belegt = [], {(txt("Was hier liegt") + ".txt").lower()}
    for t in teile:
        n = titel(t) if t["art"] != "ordner" else os.path.basename(t["name"].rstrip("/"))
        n = "".join(c if c.isprintable() and c != "/" else "_" for c in n).strip()
        while len(os.fsencode(n)) > 150:
            n = n[:-1].strip()
        n, ordner, i = n or "_", n or "_", 2
        while ordner.lower() in belegt or ordner in (".", ".."):
            ordner, i = f"{n} ({i})", i + 1
        belegt.add(ordner.lower())
        text = [txt("Lag unter: {0}").format(", ".join(t["pfade"][:5]) + (" ..." if len(t["pfade"]) > 5 else "")), txt("Sicherung vom {0}").format(wann(t["zeit"])), *hinweise(t, liste["zeit"])]
        plan.append({"stand": t["stand"], "pfade": t["pfade"], "ordner": ordner, "text": "\n".join(text)})
    return {"was": "holen", "wohin": wohin, "name": f"Restwell {datetime.fromtimestamp(liste['zeit']):%Y-%m-%d %H.%M}", "teile": plan}


def kopf(liste):
    z = [txt("Sicherung vom {0}, Rechner „{1}“").format(wann(liste["zeit"]), liste["rechner"])]
    if liste["halb"]:
        z.append(txt("⚠️ Dieser Sicherungsstand ist unvollständig, einzelne Dateien fehlen darin."))
    if liste["neuer"]:
        z.append(txt("Es gibt einen neueren vom {0}, er ist aber unvollständig.").format(wann(liste["neuer"])))
    if liste["luecke"]:
        z.append(txt("⚠️ Einzelne Sicherungsstände ließen sich nicht lesen. Womöglich gibt es einen neueren, der hier fehlt."))
    return z


def fehlt_text(f):
    return f["pfad"] + ": " + (txt("nur ein Teil davon ist in diesem Archiv") if f["teilweise"] else txt("nicht in diesem Archiv"))


# --- Terminal -----------------------------------------------------------------------------------------
class Gegenstelle:
    def __init__(self, befehl, vorher=None):
        self.p = subprocess.Popen(befehl, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        if vorher is not None:
            self._senden(vorher)

    def _senden(self, d):
        try:
            self.p.stdin.write(json.dumps(d).encode() + b"\n")
            self.p.stdin.flush()
        except BrokenPipeError as x:
            raise Problem(txt("Abgebrochen.")) from x

    def fragen(self, auftrag, zeigen=lambda d: None):
        self._senden(auftrag)
        for z in self.p.stdout:
            d = json.loads(z)
            if "fehler" in d:
                raise Problem(d["fehler"])
            if "fortschritt" not in d:
                return next(iter(d.values()))
            zeigen(d)
        raise Problem(txt("Abgebrochen."))

    def schliessen(self):
        with contextlib.suppress(OSError):
            self.p.stdin.close()
        self.p.wait()


def orte():
    """[(Ordner, frei)]: eingehängte Laufwerke, auf denen alles erhalten bleibt, das mit dem meisten Platz zuerst"""
    da = {}
    with open("/proc/self/mounts", encoding="utf-8", errors="surrogateescape") as f:
        for z in f:
            dev, ort, art, *_ = z.split(" ")
            ort = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), ort)
            if art in ("ext4", "ext3", "xfs", "btrfs") and dev not in da and not re.match(r"/(boot|run/sicherung|var|usr|etc|snap)(/|$)", ort):
                with contextlib.suppress(OSError):
                    v = os.statvfs(ort)
                    if not v.f_flag & os.ST_RDONLY:
                        da[dev] = os.path.join(os.path.expanduser("~"), txt("Wiederhergestellt")) if ort in ("/", "/home") else ort, v.f_bavail * v.f_frsize
    return sorted(da.values(), key=lambda x: -x[1])


def ort_vorbereiten(ort):
    """Den Ordner im Home, in dem auch sonst alles Zurückgeholte liegt, gibt es vielleicht noch nicht"""
    if os.path.basename(ort) == txt("Wiederhergestellt"):
        with contextlib.suppress(OSError):
            os.makedirs(ort, exist_ok=True)
    return os.path.realpath(ort)


def liste_zeigen(liste, teile):
    print()
    for z in kopf(liste):
        print(z)
    print()
    breit = max(len(titel(t, liste["cloud"])) for t in teile)
    for i, t in enumerate(teile, 1):
        print(f"{i:3} [{'x' if t['gewaehlt'] else ' '}] {titel(t, liste['cloud']):{breit}}  {groesse(t['bytes']):>8}  {wann(t['zeit'])}")
        for h in hinweise(t, liste["zeit"]):
            print("          " + h)
    for f in liste["fehlt"]:
        print("      – " + fehlt_text(f))
    print()


def eingabe(frage):
    return input(frage + " ").strip()


def wohin_fragen(g, brauche):
    while True:
        da = orte()
        print(txt("Wohin? Restwell legt dort einen neuen Ordner an. An deinen jetzigen Dateien ändert sich nichts."))
        for i, (o, frei) in enumerate(da, 1):
            print(f"{i:3} {o}  " + txt("({0} frei)").format(groesse(frei)))
        a = eingabe(txt("Nummer oder ganzer Pfad eines vorhandenen Ordners, leer = abbrechen:"))
        if not a:
            return None
        wohin = ort_vorbereiten(da[int(a) - 1][0]) if a.isdigit() and 0 < int(a) <= len(da) else os.path.realpath(os.path.expanduser(a))
        try:
            z = g.fragen({"was": "ziel", "wohin": wohin})
        except Problem as x:
            print(f"\n{x}\n")
            continue
        print(txt("Platz: {0} nötig, {1} frei").format(groesse(brauche), groesse(z["frei"])))
        if brauche + z["reserve"] > z["frei"]:
            print(txt("Das reicht nicht. Wähle ein anderes Ziel, schaffe Platz oder hole weniger zurück.") + "\n")
            continue
        if z["gleich"]:
            print(txt("⚠️ Das Archiv liegt auf demselben Laufwerk. Fällt es aus, sind beide weg."))
        return wohin


def terminal(g, auftrag):
    print(txt("Restwell sieht nach, was sich zurückholen lässt. Bei großen Archiven dauert das einige Minuten ..."), flush=True)
    liste = g.fragen({"was": "liste", **auftrag})
    while True:
        teile = liste["teile"]
        if not teile:
            if not auftrag.get("nur"):
                print(txt("In diesem Sicherungsstand ist nichts enthalten."))
            return 0
        liste_zeigen(liste, teile)
        frage = txt("Nummern wählen an oder ab, leer = weiter, q = abbrechen:") if auftrag.get("nur") else \
            txt("Nummern wählen an oder ab, s = anderer Sicherungsstand, leer = weiter, q = abbrechen:")
        a = eingabe(frage).lower()
        if a == "q":
            return 1
        if a == "s" and not auftrag.get("nur"):
            for i, s in enumerate(liste["staende"], 1):
                print(f"{i:3} {wann(s['zeit'])}  {s['rechner']}" + (f"  {txt('(unvollständig)')}" if s["halb"] else ""))
            n = eingabe(txt("Nummer, leer = beim bisherigen bleiben:"))
            if n.isdigit() and 0 < int(n) <= len(liste["staende"]):
                liste = g.fragen({"was": "liste", "stand": liste["staende"][int(n) - 1]["id"]})
            continue
        if a:
            for n in a.replace(",", " ").split():
                if n.isdigit() and 0 < int(n) <= len(teile):
                    teile[int(n) - 1]["gewaehlt"] ^= True
            continue
        wahl = [t for t in teile if t["gewaehlt"]]
        if not wahl:
            print(txt("Es ist nichts ausgewählt."))
            continue
        wohin = wohin_fragen(g, sum(bedarf(t["bytes"], t["dateien"]) for t in wahl))
        if not wohin:
            return 1
        if eingabe(txt("Jetzt zurückholen?") + " " + txt("[j/N]")).lower()[:1] != txt("j"):
            return 1
        break

    def zeigen(d):
        t = titel(wahl[d["teil"]])
        text = txt("prüfe") if d["pruefen"] else f"{d['fortschritt']} %"
        print(f"\r\033[K{d['teil'] + 1}/{len(wahl)} {t}: {text}", end="", flush=True)
    erg = g.fragen(auftrag_bauen(liste, wahl, wohin), zeigen)
    print("\n")
    return ergebnis_zeigen(erg)


def ergebnis_zeigen(erg):
    for e in erg["teile"]:
        print(f"{'✅' if e['ganz'] else '❌'} {e['ordner']}")
        for a in maengel_text(e):
            print("   " + a.replace("\n", "\n   "))
    print()
    print((txt("Fertig. Alles ist da und wurde mit der Sicherung verglichen: {0}") if erg["ganz"] else
           txt("⚠️ Nicht alles ist angekommen. Was da ist, liegt in {0}")).format(erg["ort"]))
    return 0 if erg["ganz"] else 1


def mit_terminal(befehl, auftrag, vorher=None):
    g = Gegenstelle(befehl, vorher)
    try:
        return terminal(g, auftrag)
    except Problem as x:
        print(f"\n{x}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\n" + txt("Abgebrochen."), file=sys.stderr)
        for z in g.p.stdout:      # sagt noch, was liegen blieb
            with contextlib.suppress(ValueError):
                if "fehler" in (d := json.loads(z)):
                    print(d["fehler"], file=sys.stderr)
        return 130
    finally:
        g.schliessen()


# --- Aufrufe --------------------------------------------------------------------------------------------
def haertung():
    with open(os.path.join(os.path.dirname(os.path.realpath(__file__)), "haertung.conf"), encoding="utf-8") as f:
        return [z.strip() for z in f if z.strip()]


def main(was, *a):
    if was == "arbeiten":
        return arbeiten(a[1:])
    if was == "terminal":
        return mit_terminal(list(a), {})
    if was == "frisch":
        archiv, stand, quelle = a
        if ":" not in archiv:
            archiv = os.path.abspath(archiv)      # Der Dienst startet in einem anderen Ordner
        return mit_terminal(["sudo", sys.executable, "-I", os.path.realpath(__file__), "verwalter-frisch", archiv, pwd.getpwuid(os.getuid()).pw_name],
                            {"stand": stand, "quelle": quelle, "nur": ["ordner", "container"]},
                            {"umgebung": {k: w for k, w in os.environ.items() if UMGEBUNG.fullmatch(k)}})
    if os.geteuid():
        sys.exit(txt("nur als root"))
    if was == "verwalter":
        ziel, archivort, name = a
        lib = os.path.dirname(os.path.realpath(__file__))
        return Verwalter(name, archivort, [lib + "/dienst.sh", "rechner", ziel], [*haertung(), "ExecStartPre=+-/usr/local/sbin/sicherung-helfer bereit abfrage"]).schleife()
    if was == "verwalter-frisch":
        archiv, name = a
        b = pwd.getpwnam(name)
        umgebung = {k: w for k, w in (json.loads(sys.stdin.buffer.readline()).get("umgebung") or {}).items() if UMGEBUNG.fullmatch(k)}
        umgebung.update(RESTIC_REPOSITORY=archiv, HOME=b.pw_dir, PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin")
        ort = os.path.realpath(archiv) if archiv.startswith("/") else ""
        # Ohne eingerichtetes Restwell gibt es den Benutzer „sicherung“ nicht. Der Dienst läuft dann als der Benutzer selbst, mit dessen Zugängen zur Cloud
        eig = [f"User={name}", "AmbientCapabilities=CAP_DAC_READ_SEARCH CAP_DAC_OVERRIDE", "CapabilityBoundingSet=CAP_DAC_READ_SEARCH CAP_DAC_OVERRIDE", "NoNewPrivileges=yes",
               "ProtectSystem=strict", "ProtectHome=read-only", *([f"ReadWritePaths={verweis('archiv', ort)}"] if ort else []),
               *haertung_frisch()]
        return Verwalter(name, ort, [sys.executable, "-I", os.path.realpath(__file__), "arbeiten", "--", "--no-cache"], eig, umgebung).schleife()
    print(__doc__)
    return 2


def haertung_frisch():
    return ["DevicePolicy=closed", "ProtectKernelTunables=yes", "ProtectKernelModules=yes", "ProtectKernelLogs=yes", "ProtectControlGroups=yes", "RestrictNamespaces=yes",
            "RestrictRealtime=yes", "SystemCallArchitectures=native", "Environment=LANG=C.UTF-8"]


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    sys.exit(main(*sys.argv[1:]))
