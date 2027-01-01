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
        -> {"fortschritt": PROZENT, "teil": NR, "pruefen": BOOL} ..., {"fertig": {"ort", "wie": siehe urteil(), "teile"}}
Scheitert etwas, kommt {"fehler": TEXT}."""
import codecs
import contextlib
import ctypes
import errno
import fcntl
import json
import os
import pwd
import grp
import re
import secrets
import select
import signal
import stat
import struct
import subprocess
import sys
import tarfile
import threading
import time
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
FRIST_SPERREN = 15 * 60      # Sekunden. restic selbst wartet bis zu 10 Minuten, falls gerade jemand aufräumt
FRIST_LOESEN = 2 * 60      # bis restic nach dem Zurückholen seine Sperre weggeräumt hat
FRIST_ENDE = 10      # nach jedem Versuch, es zu beenden


class Abbruch(Exception):
    pass


def bei_abbruch(*signale):
    def ende(*_):
        for s in signale:
            signal.signal(s, signal.SIG_IGN)
        Aufschub.verlangt = True
        raise Abbruch
    for s in signale:
        signal.signal(s, ende)


class Aufschub:
    """Zwischen dem Start eines Programms und dem try, das es wieder aufräumt, wird ein Abbruch nur vorgemerkt. frei() holt ihn nach. Gesperrt (pthread_sigmask) wird er
    nicht: Das erbte das gestartete Programm und hörte dann selbst nicht mehr auf einen Abbruch"""
    verlangt = False      # Räumt Python gerade ein Objekt weg (__del__), verschluckt es die Ausnahme. Das nächste Programm läuft dann nicht mehr an

    def __init__(self, starten=True):
        self.alt, self.kam, self.starten = {}, None, starten

    def _merken(self, nr, _):
        self.kam = nr

    def __enter__(self):
        if Aufschub.verlangt and self.starten:
            raise Abbruch
        if threading.current_thread() is threading.main_thread():
            for s in signal.SIGTERM, signal.SIGINT, signal.SIGHUP:
                if callable(h := signal.getsignal(s)):
                    self.alt[s] = h
                    signal.signal(s, self._merken)
        return self

    def frei(self):
        alt, self.alt = self.alt, {}
        for s, h in alt.items():
            signal.signal(s, h)
        if self.kam:
            s, self.kam = self.kam, None
            alt[s](s, None)

    def __exit__(self, *_):
        self.frei()


class Restic:
    def __init__(self, zusatz=()):
        self.vorn = ["restic", *zusatz]
        self.hinweis = ""      # was der Benutzer am Ende wissen muss, auch wenn alles angekommen ist

    def aus(self, *a, frist=None):
        p = subprocess.run([*self.vorn, *a], stdin=subprocess.DEVNULL, capture_output=True, check=False, timeout=frist)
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
        with Aufschub() as warten, subprocess.Popen([*self.vorn, "--no-lock", "ls", "--json", *(["--recursive"] if pfade else []), stand, *pfade], stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE) as p:
            fehler = []
            leser = threading.Thread(target=lambda: fehler.append(p.stderr.read()))
            try:
                leser.start()
                warten.frei()
                for z in p.stdout:
                    d = json.loads(z)
                    if d.get("path") and d.get("type"):
                        yield d
            except BaseException:
                p.kill()
                raise
            finally:
                if leser.ident:
                    leser.join()
            if p.wait():
                raise Problem(txt("Der Sicherungsstand ließ sich nicht ganz lesen.") + "\n" + fehler[0].decode("utf-8", "replace").strip()[-500:])


    def eintraege(self, stand, pfade):
        """Dasselbe wie knoten, dazu Namen der Eigentümer, Ziel einer Verknüpfung und was ein Hardlink ist. Achtung: "restic find" verschweigt beschädigte Ordner
        (nachgemessen mit 0.16.4, 0.17.3 und 0.18.1). Wer das hier benutzt, vergleicht deshalb die Anzahl mit der von knoten"""
        muster = [x for p in pfade for x in (maskiert(p), maskiert(p.rstrip("/")) + "/**")]
        with Aufschub() as warten, subprocess.Popen([*self.vorn, "--no-lock", "find", "--json", "-s", stand, *muster], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as p:
            try:
                warten.frei()
                for d in treffer(p.stdout):
                    if any(darin(d["path"], o) for o in pfade):
                        yield d
            except BaseException:
                p.kill()
                raise
            if p.wait():
                raise Problem(txt("Der Sicherungsstand ließ sich nicht ganz lesen."))

    def ohne_sperre(self):
        """Nur auf einem schreibgeschützten Archiv lässt sich keine Sperre anlegen. Dann kann dort auch niemand aufräumen"""
        ort = os.environ.get("RESTIC_REPOSITORY", "").removeprefix("local:")
        return ort.startswith("/") and bool(os.statvfs(os.path.join(ort, "locks") if os.path.isdir(os.path.join(ort, "locks")) else ort).f_flag & os.ST_RDONLY)

    @contextlib.contextmanager
    def gesperrt(self):
        """Hält das Archiv vom Zählen bis zur letzten Prüfung gesperrt, damit niemand alte Stände aufräumt. restic hat dafür keinen Befehl. Deshalb läuft nebenher ein
        "restic snapshots", dessen Ausgabe niemand abnimmt: Es wartet darauf und hält und erneuert so lange seine eigene, gewöhnliche Sperre"""
        if self.ohne_sperre():
            yield
            return

        bis, gehalten = time.monotonic() + FRIST_SPERREN, False

        def aus_(*a):
            return self.aus("--no-lock", *a, frist=max(.1, bis - time.monotonic()))

        def sperren():
            rc, aus, _ = aus_("list", "locks")
            return set(aus.decode().split()) if rc == 0 else set()

        def meine(k):
            with contextlib.suppress(ValueError, OSError, KeyError):
                d = json.loads(aus_("cat", "lock", k)[1])
                return d["hostname"] == os.uname().nodename and os.getsid(d["pid"]) == os.getsid(0)
            return False

        def grund():
            return os.pread(fehler, 4000, max(0, os.fstat(fehler).st_size - 4000)).decode("utf-8", "replace").strip()[-500:]

        def nicht_geschuetzt():
            return txt("Das Archiv ließ sich nicht gegen Aufräumen schützen. Vielleicht räumt gerade ein anderer Rechner darin auf. Es wurde nichts zurückgeholt, versuche es "
                       "später noch einmal.")

        def abnehmen(frist):
            """Nimmt ab, was es noch sagt. Falsch: Es ist nach dieser Zeit noch nicht zu Ende"""
            ende, offen = time.monotonic() + frist, True
            while p.poll() is None and time.monotonic() < ende:
                if offen and select.select([lesen], [], [], .05)[0]:
                    offen = bool(os.read(lesen, 65536))
                elif not offen:
                    time.sleep(.02)
            return p.poll() is not None

        def ausreden():      # Jetzt darf es zu Ende schreiben und räumt seine Sperre selbst weg
            nonlocal lesen
            with Aufschub(starten=False):
                if lesen < 0:
                    return
                # Erst SIGINT: restic 0.16 räumt seine Sperre nur darauf weg, bei SIGTERM bleibt sie liegen (nachgemessen)
                if not abnehmen(FRIST_LOESEN if gehalten and not Aufschub.verlangt else min(5, FRIST_LOESEN)):
                    for s in signal.SIGINT, signal.SIGTERM, signal.SIGKILL:
                        p.send_signal(s)
                        if abnehmen(FRIST_ENDE):
                            break
                    if gehalten:
                        self.hinweis = txt("⚠️ Alte Sperren im Archiv ließen sich nicht entfernen. Aufräumen und Archivprüfung können deshalb scheitern: %s") % txt("Die Verbindung zum Archiv ist abgebrochen.")
                os.close(lesen)
                os.close(fehler)
                lesen = -1
        try:
            fremd = sperren()
        except subprocess.TimeoutExpired:
            raise Problem(txt("Die Verbindung zum Archiv ist abgebrochen.") + " " + nicht_geschuetzt()) from None
        with Aufschub() as warten:
            # Die Fehlermeldungen in eine Datei im Arbeitsspeicher: Eine Pipe liest solange niemand, und wäre sie voll, käme restic nicht mehr weiter
            (lesen, schreiben), fehler = os.pipe(), os.memfd_create("fehler")
            os.write(schreiben, b"\n" * fcntl.fcntl(schreiben, 1031, 4096))      # F_SETPIPE_SZ, der Name fehlt vor Python 3.10. Gibt die wirkliche Größe zurück
            try:
                p = subprocess.Popen([*self.vorn, "--retry-lock", "10m", "snapshots", "--json"], stdin=subprocess.DEVNULL, stdout=schreiben, stderr=fehler)
            except BaseException:
                os.close(lesen)
                os.close(fehler)
                raise
            finally:
                os.close(schreiben)
            try:
                try:
                    warten.frei()
                    while True:
                        neu = sperren() - fremd
                        if any(meine(k) for k in neu):
                            break
                        if p.poll() is not None:
                            if re.search("no space left|disk quota", grund(), re.I):
                                raise Problem(txt("Auf der Platte mit dem Archiv ist kein Platz mehr frei, nicht einmal für eine kleine Sperrdatei. Ohne sie könnte ein anderer Rechner während des Zurückholens "
                                                  "aufräumen. Es wurde nichts zurückgeholt. Schaffe dort etwas Platz und versuche es noch einmal.") + "\n" + grund())
                            raise Problem(nicht_geschuetzt() + "\n" + grund())
                        if time.monotonic() > bis:
                            raise subprocess.TimeoutExpired("restic", FRIST_SPERREN)
                        fremd |= neu
                        time.sleep(.5)
                    gehalten = True
                except subprocess.TimeoutExpired:
                    raise Problem(txt("Die Verbindung zum Archiv ist abgebrochen.") + " " + nicht_geschuetzt() + "\n" + grund()) from None
                try:
                    yield
                finally:
                    ausreden()
            finally:
                ausreden()      # Für alles, was nicht bis dorthin kam, auch einen Abbruch genau dazwischen. Ein zweiter kommt nicht

    def ohne_sonderangaben(self):
        """Die Angaben, die nur das System selbst setzen darf. Scheitert restic an einer davon, lässt es still auch alle weiteren der Datei weg, auch Zugriffslisten.
        Erst ab 0.18 lassen sie sich ausnehmen. None: geht hier nicht"""
        return ["--exclude-xattr", "security.*", "--exclude-xattr", "trusted.*"] if b"--exclude-xattr" in self.aus("restore", "--help")[1] else None


def treffer(datei):
    """Die Einträge aus "restic find --json", einer nach dem anderen. Es ist eine einzige, bei großen Ständen riesige Zeile"""
    lesen, klar, puffer, innen = json.JSONDecoder().raw_decode, codecs.getincrementaldecoder("utf-8")("replace"), "", False
    while roh := datei.read1(1 << 16):
        puffer += klar.decode(roh)
        ab = 0
        while True:
            if not innen:
                i = puffer.find('"matches":[', ab)
                if i < 0:
                    break
                innen, ab = True, i + 11
            while puffer[ab:ab + 1] in (",", " ", "\n"):
                ab += 1
            if puffer[ab:ab + 1] == "]":
                innen = False
                continue
            try:
                d, ab = lesen(puffer, ab)
            except ValueError:      # der Rest kommt noch
                break
            yield d
        puffer = puffer[ab:]
    if innen:
        raise Problem(txt("Der Sicherungsstand ließ sich nicht ganz lesen."))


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
    with Aufschub() as warten, subprocess.Popen([*restic.vorn, "--no-lock", "dump", stand, pfad], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as p:
        try:
            warten.frei()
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


def dateien_frei(fd):
    """Wie viele Dateien und Ordner noch hineinpassen. None: keine feste Grenze, zum Beispiel bei Btrfs"""
    f = os.fstatvfs(fd)
    return f.f_favail if f.f_files else None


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
    p, grund = os.open(n, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd), None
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
            grund = Problem(platz_oder(x, fd))      # jetzt, bevor das Aufräumen wieder etwas frei macht
            raise grund from x
        return False
    finally:
        os.close(p)
        try:
            dateien.loeschen_in(fd, n, dateien.einhaengung(fd))
        except OSError as x:
            raise grund or x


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
    except OSError as x:
        grund = platz_oder(x, fd)
        os.close(fd)
        raise Problem(grund) from x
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

    def lernen(self, restic, teil, gezaehlt):
        """Liest jeden Eintrag. Fehlt auch nur einer, gibt es einen Fehler: Nicht gelesen ist etwas anderes als hier nicht vorhanden"""
        namen, anzahl, menge = {("u", 0): "root", ("g", 0): "root"}, 0, 0
        for d in restic.eintraege(teil["stand"], teil["pfade"]):
            anzahl, menge = anzahl + 1, menge + (d.get("size") or 0)
            namen.setdefault(("u", d.get("uid") or 0), d.get("user") or "")
            namen.setdefault(("g", d.get("gid") or 0), d.get("group") or "")
        if (anzahl, menge) != gezaehlt:
            raise Problem(txt("Wem die Dateien gehörten, ließ sich nicht vollständig lesen. Davon wurde deshalb nichts zurückgeholt. Versuche es noch einmal. Bleibt es dabei, prüfe das Archiv."))
        self.karte, self.fremd = {}, {}
        for (art, nr), name in namen.items():
            try:
                self.karte[art, nr] = pwd.getpwnam(name)[2] if art == "u" else grp.getgrnam(name)[2]
            except KeyError:
                self.fremd[art, nr] = name or str(nr)      # Ohne Namen: Den Benutzer gab es schon beim Sichern nicht mehr

    def neu(self, art, nr):
        return self.karte[art, nr] if (art, nr) in self.karte else self.ich[art]


def glatt(t):
    return re.sub("\ufffd+", "\ufffd", t)


def ort_suchen(oben, teil):
    """Der wirkliche Name zu einem, in dem restic unlesbare Zeichen ersetzt hat (sehr alte Dateien, die nicht in UTF-8 benannt sind)"""
    if "\ufffd" in teil:
        for n in os.listdir(oben):
            if glatt(os.fsencode(n).decode("utf-8", "replace")) == glatt(teil):
                return n
    return teil


class Pruefer:
    """Vergleicht Datei für Datei mit dem Archiv, was wirklich angekommen ist, und ordnet Eigentümer zu. Den Inhalt vergleicht restic selbst (--verify), mehr aber
    nicht: Falsche Eigentümer, Rechte und Zeiten meldet es nicht (nachgemessen mit 0.16.4, 0.17.3 und 0.18.1). Ob Zusatzangaben (erweiterte Attribute) und
    Zugriffslisten fehlen, lässt sich hier nicht erkennen: restic nennt sie in keiner Liste"""

    def __init__(self, wurzel, weg, zuordnung, merken):
        self.merken, self.gesehen, self.paare, self.acl_fertig = merken, 0, {}, set()      # paare: welche Datei im Archiv welche auf der Platte ist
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

    def acl(self, pfad, name):
        for n in ACL:
            try:
                roh = os.getxattr(pfad, n, follow_symlinks=False)
            except OSError as x:
                if x.errno in (errno.ENODATA, errno.EOPNOTSUPP):      # Hat keine, oder dieses Dateisystem kennt keine
                    continue
                raise      # Nicht lesbar ist etwas anderes als nicht vorhanden. Dann ist der Ordner nicht geprüft
            neu, weg = roh[:4], []
            for art, darf, nr in struct.iter_unpack("<HHI", roh[4:]):
                k = {2: "u", 8: "g"}.get(art)
                if k and (k, nr) not in self.z.karte:      # Die Nummer könnte hier jemand anderem gehören
                    weg.append((k, nr, darf))
                    continue
                neu += struct.pack("<HHI", art, darf, self.z.karte[k, nr] if k else nr)
            for k, nr, darf in weg:
                self.acl_offen += 1
                self.merken(name, n == ACL[1], k, self.z.fremd.get((k, nr), str(nr)), "".join(b if darf & w else "-" for b, w in (("r", 4), ("w", 2), ("x", 1))))
            if neu != roh:
                os.setxattr(pfad, n, neu, follow_symlinks=False)
                if os.getxattr(pfad, n, follow_symlinks=False) != neu:
                    self.mangel(name, txt("hat andere Zugriffsrechte"))

    def knoten(self, d):
        rel = d["path"][len(self.weg):].strip("/")
        art, soll = d["type"], rechte(d)
        self.gesehen += 1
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
        if art == "symlink" and glatt(os.fsencode(os.readlink(n, dir_fd=oben)).decode("utf-8", "replace")) != glatt(d.get("linktarget") or ""):
            self.mangel(d["path"], txt("zeigt woandershin als in der Sicherung"))
        if art == "file" and ((d.get("links") or 1) > 1 or s.st_nlink > 1):      # Hardlink: mehrere Namen für dieselbe Datei
            hier, dort = (s.st_dev, s.st_ino), (d.get("device_id") or 0, d.get("inode") or 0)
            if self.paare.setdefault(("dort", dort), hier) != hier or self.paare.setdefault(("hier", hier), dort) != dort:
                self.mangel(d["path"], txt("ist anders mit anderen Dateien verbunden als in der Sicherung (Hardlink)"))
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
            if (s.st_dev, s.st_ino) not in self.acl_fertig:      # Unter einem zweiten Namen sind die Nummern schon die neuen
                self.acl(voll, d["path"])
                if s.st_nlink > 1 and art == "file":
                    self.acl_fertig.add((s.st_dev, s.st_ino))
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
    """Was kommt? Menge, Anzahl, und was hinter den gewählten Pfaden steckt"""
    menge = anzahl = 0
    arten = {}
    for d in restic.knoten(teil["stand"], *teil["pfade"]):
        if not any(darin(d["path"], p) for p in teil["pfade"]):
            continue
        if d["path"] in teil["pfade"]:
            arten[d["path"]] = d["type"]
        menge, anzahl = menge + (d.get("size") or 0), anzahl + 1
    fehlend = [p for p in teil["pfade"] if p not in arten]
    return menge, anzahl, arten, fehlend


def platz_oder(x, fd=-1):
    """Der Platz kann jederzeit ausgehen, auch wenn er am Anfang gereicht hat"""
    nr = None if isinstance(x, Problem) else getattr(x, "errno", None)
    if nr == errno.EDQUOT:
        return txt("Für dieses Laufwerk ist eine Obergrenze je Benutzer eingestellt, und deine ist erreicht. Wähle ein anderes Ziel, oder bitte den Verwalter des Rechners, sie zu erhöhen.")
    with contextlib.suppress(OSError):
        if nr == errno.ENOSPC and fd >= 0 and dateien_frei(fd) == 0:
            return txt("Auf der Platte lassen sich keine weiteren Dateien anlegen, auch wenn noch Platz frei ist: Sie fasst nur eine bestimmte Anzahl. Lösche dort welche, oder wähle ein anderes Ziel.")
    return dateien.fehlertext(x)


class Rechteliste:
    """Was aus Zugriffslisten nicht übernommen wurde, steht vollständig in einer Datei neben den Ordnern. Es gibt sie nur, wenn etwas darin steht"""

    def __init__(self, wurzel, ich):
        self.wurzel, self.ich, self.f = wurzel, ich, None

    def merken(self, pfad, vererbt, art, wer, darf):
        if not self.f:
            d = os.open(rechteliste(), os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600, dir_fd=self.wurzel)
            os.fchown(d, *self.ich.values())
            self.f = open(d, "a", encoding="utf-8", errors="replace")
            if not os.fstat(d).st_size:
                self.f.write(txt("Diese zusätzlichen Zugriffsrechte galten in der Sicherung für Benutzer oder Gruppen, die Restwell auf diesem Rechner nicht zuordnen kann.\n"
                                 "Sie wurden nicht übernommen. r: lesen, w: ändern, x: ausführen oder Ordner öffnen.") + "\n\n")
        wer = (txt("Benutzer {0}") if art == "u" else txt("Gruppe {0}")).format(wer)
        self.f.write(f"{pfad}: {wer}, {darf}" + (f" ({txt('für alles, was neu in diesen Ordner kommt')})" if vererbt else "") + "\n")

    def zu(self):
        if self.f:
            self.f, f = None, self.f
            with f:
                f.flush()
                os.fsync(f.fileno())


def rechteliste():
    return txt("Nicht übernommene Zugriffsrechte") + ".txt"


def zeilen(fd, n):
    """Was sammeln.sh in der Liste n festhielt. Gibt es sie nicht, war nichts. Nicht lesbar ist ein Fehler"""
    try:
        d = os.open(n, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    except FileNotFoundError:
        return []
    with open(d, encoding="utf-8", errors="replace") as f:
        return ["".join(c if c.isprintable() else "_" for c in z) for z in f.read().splitlines() if z.strip()]


def verschliessen(fd):
    """Nur noch root kommt hinein, und das steht auf der Platte. Falsch: ließ sich nicht sicherstellen"""
    for f, a in (os.fchown, (0, 0)), (os.fchmod, (0o700,)):      # Scheitert das eine, soll das andere trotzdem gelten
        with contextlib.suppress(OSError):
            f(fd, *a)
    try:
        os.fsync(fd)
        s = os.fstat(fd)
    except OSError:
        return False
    return (s.st_uid, s.st_gid, stat.S_IMODE(s.st_mode)) == (0, 0, 0o700)


def teil_holen(restic, wurzel, teil, gezaehlt, zuordnung, melden):
    menge, anzahl, arten, fehlend = gezaehlt
    erg = {"ordner": teil["ordner"], "ganz": False, "dateien": anzahl, "bytes": menge, "maengel": [f"{p}: {txt('fehlt')}" for p in fehlend[:MAX_NENNEN]],
           "maengel_zahl": len(fehlend), "sonder": [], "sonder_zahl": 0, "geraete": [], "fremd": [], "acl_offen": 0, "liste_ganz": True, "offen": False, "fehler": "",
           "halb": teil["halb"], "zusatz_unsicher": False, "vorher": {}}
    if not anzahl:
        erg["fehler"] = txt("Davon ist in diesem Sicherungsstand nichts enthalten.")
        return erg
    try:
        zuordnung.lernen(restic, teil, (anzahl, menge))
        os.mkdir(teil["ordner"], 0o700, dir_fd=wurzel)
    except (OSError, Problem) as x:      # Voll gelaufen bei einem Teil davor: Was schon da ist, zählt trotzdem
        erg["fehler"] = platz_oder(x, wurzel)
        return erg
    unten = os.open(teil["ordner"], os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=wurzel)
    pruefer, geprueft, liste = None, False, Rechteliste(wurzel, zuordnung.ich)
    try:
        # Ein einzelner Ordner kommt ohne den Pfad davor. restic schreibt über den geöffneten Ordner: Verschwindet das Laufwerk, landet nichts woanders
        einer = len(teil["pfade"]) == 1 and arten.get(teil["pfade"][0]) == "dir" and teil["pfade"][0] != "/"
        was = [f"{teil['stand']}:{teil['pfade'][0]}"] if einer else [teil["stand"], *(x for p in teil["pfade"] for x in ("--include", maskiert(p)))]
        sperre, angaben = ["--no-lock"] if restic.ohne_sperre() else ["--retry-lock", "10m"], restic.ohne_sonderangaben()
        erg["zusatz_unsicher"] = angaben is None
        vorher, fertig = platz(wurzel)[0], threading.Event()

        def zeigen():
            while not fertig.wait(1):
                with contextlib.suppress(OSError):
                    melden(min(99, max(0, int(100 * (vorher - platz(wurzel)[0]) / max(1, bedarf(menge, anzahl))))), False)
        f = threading.Thread(target=zeigen, daemon=True)      # Die Anzeige hält das Programm nie auf
        # Die Shell wartet auf eine Zeile und wird dann zu restic. Kam der Abbruch, bevor es sie gab, hat sie nichts davon erfahren: Dann fängt restic gar nicht erst an
        with Aufschub() as warten, subprocess.Popen(["/bin/sh", "-c", 'read -r _ && exec "$@" </dev/null', "sh", *restic.vorn, *sperre, "restore", *was, *(angaben or []), "--target",
                                                     f"/proc/self/fd/{wurzel}/{teil['ordner']}", "--verify"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, pass_fds=[wurzel]) as p:
            try:
                f.start()
                warten.frei()
                with contextlib.suppress(BrokenPipeError):
                    os.write(p.stdin.fileno(), b"\n")
                p.stdin.close()
                meldung = b""
                for z in p.stderr:
                    meldung = (meldung + z)[-3000:]
                rc = p.wait()
            except Abbruch:      # restic hat das Signal auch bekommen. Warten, bis es seine Sperre aus dem Archiv geräumt hat: Ein zweites Signal würde es hart beenden
                p.stdin.close()
                p.stderr.read()
                p.wait()
                raise
            finally:
                fertig.set()
                if f.ident:
                    f.join()
        if rc:
            text = meldung.decode("utf-8", "replace").strip()
            if voll := re.search("no space left|disk quota", text, re.I):
                erg["fehler"] = platz_oder(OSError(errno.EDQUOT if "uota" in voll[0] else errno.ENOSPC, ""), wurzel)
            else:
                erg["fehler"] = txt("restic konnte nicht alles zurückholen oder prüfen.")
            erg["einzelheiten"] = text[-1500:]
        melden(100, True)
        pruefer = Pruefer(unten, teil["pfade"][0] if einer else "", zuordnung, liste.merken)
        if not einer:      # Die Ordner über den gewählten Pfaden sind nur der Weg dorthin
            for o in sorted({"/".join(p.strip("/").split("/")[:i]) for p in teil["pfade"] for i in range(1, p.count("/"))} - {p.strip("/") for p in teil["pfade"]}):
                with contextlib.suppress(FileNotFoundError):
                    os.chown(o, *zuordnung.ich.values(), dir_fd=unten, follow_symlinks=False)
                    os.chmod(o, 0o700, dir_fd=unten)
        for d in restic.eintraege(teil["stand"], teil["pfade"]):
            pruefer.knoten(d)
        if pruefer.gesehen != anzahl:
            raise Problem(txt("Der Sicherungsstand ließ sich nicht ganz lesen."))
        if pruefer.anzahl == 0:
            erg["fehler"] = erg["fehler"] or txt("Davon ist in diesem Sicherungsstand nichts enthalten.")
        if teil["system"] and einer:
            erg["vorher"] = {n: z for n in ("luecken", "unstimmig") if (z := zeilen(unten, n))}
            erg["halb"] = erg["halb"] or bool(erg["vorher"])
        if not einer:
            os.chown(unten, *zuordnung.ich.values())
        if dateien.LIBC.syncfs(unten):
            nr = ctypes.get_errno() or errno.EIO
            raise OSError(nr, os.strerror(nr))
        liste.zu()
        geprueft = True
    except (OSError, Problem, subprocess.SubprocessError, ValueError) as x:
        erg["fehler"] = erg["fehler"] or platz_oder(x, wurzel)
    finally:
        if not geprueft:      # Was noch niemandem zugeordnet ist, könnte hier einem Falschen gehören
            erg["offen"] = not verschliessen(unten)
            erg["liste_ganz"] = False      # Was nicht geprüft wurde, steht auch nicht darin
            with contextlib.suppress(OSError):
                liste.zu()
            if erg["fehler"]:
                erg["fehler"] += "\n" + (txt("Dieser Ordner ist deshalb nicht zu Ende geprüft. Hole ihn noch einmal zurück.") if erg["offen"] else
                                         txt("Dieser Ordner ist deshalb nicht zu Ende geprüft und nur für den Verwalter des Rechners lesbar. Hole ihn noch einmal zurück."))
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
        with restic.gesperrt():
            erg = teile_holen(restic, wurzel, auftrag, antworten)
        antworten({"geholt": erg, "hinweis": restic.hinweis})
    finally:
        os.close(wurzel)


def teile_holen(restic, wurzel, auftrag, antworten):
    alle = staendewahl.Staende(restic.staende()[0], "")
    teile = []
    for t in auftrag["teile"]:
        s = next((s for s in alle.alle if s["id"].startswith(t["stand"])), None)
        if not s:
            raise Problem(txt("Den Sicherungsstand gibt es im Archiv nicht mehr. Es wurde nichts zurückgeholt."))
        teile.append({**t, "system": "system" in (s.get("tags") or []), "halb": alle.halb({**s, "tags": s.get("tags") or []}) or any(x.endswith("-teil") for x in s.get("tags") or [])})
    gezaehlt = [zaehlen(restic, t) for t in teile]
    brauche, (frei, reserve) = sum(bedarf(g[0], g[1]) for g in gezaehlt), platz(wurzel)
    if brauche + reserve > frei:
        raise Problem(txt("Der Platz reicht nicht: Nötig sind {0}, frei sind {1}. Wähle ein anderes Ziel, schaffe Platz oder hole weniger zurück.").format(
            groesse(brauche + reserve), groesse(frei)))
    anzahl, geht = sum(g[1] for g in gezaehlt) + 100, dateien_frei(wurzel)
    if geht is not None and anzahl > geht:
        raise Problem(txt("Auf die Platte passen nur noch {0} Dateien und Ordner, nötig sind {1}. Das ist eine feste Grenze dieses Laufwerks, auch wenn noch Platz frei ist. Wähle ein anderes Ziel oder "
                          "hole weniger zurück.").format(geht, anzahl))
    zuordnung, erg = Zuordnung(auftrag["uid"], auftrag["gid"]), []
    for i, t in enumerate(teile):
        erg.append(teil_holen(restic, wurzel, t, gezaehlt[i], zuordnung, lambda p, pruefen, i=i: antworten({"fortschritt": p, "teil": i, "pruefen": pruefen})))
    return erg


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
        # /run ausdrücklich: ProtectSystem=strict allein genügt nicht. Zusammen mit ProtectKernelTunables blieb es samt Archiv beschreibbar (nachgemessen, systemd 255)
        # Beim Anhalten bekommen alle im Dienst das Signal. SIGINT statt SIGTERM, denn nur darauf räumt auch restic 0.16 seine Sperre weg. Sperren lässt es sich nicht, restic hebt das wieder auf
        eig = [*self.eig, "KillSignal=SIGINT", "ReadOnlyPaths=/run", "ReadOnlyPaths=-/run/sicherung/h", "ReadOnlyPaths=-/run/sicherung/extern"]
        if ordner:
            os.makedirs(ZIEL, 0o700, exist_ok=True)
            if self.archivort:      # Im Archiv selbst darf er nur seine Sperre ablegen. Ohne sie könnte ein anderer Rechner gleichzeitig alte Stände aufräumen
                eig += [f"ReadWritePaths={verweis('archiv', self.archivort)}/locks"]
            eig += [f"BindPaths={verweis('ort', ordner)}:{ZIEL}", f"ReadWritePaths={ZIEL}", f"AmbientCapabilities={RECHTE}", f"CapabilityBoundingSet={RECHTE}"]
        argv = ["systemd-run", "--quiet", "--collect", "--wait", "--pipe", f"--unit={DIENST}", f"--description=Restwell: {txt('Abfrage des Archivs')}"]
        letzte = None
        warten, p = Aufschub(), None
        try:
            with warten:
                p = subprocess.Popen([*argv, *(x for e in eig for x in ("-p", e)), "--", *self.befehl], stdin=subprocess.PIPE, stdout=subprocess.PIPE, start_new_session=True)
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
            while p and p.poll() is None:      # Vielleicht gibt es den Dienst noch gar nicht, dann hielte ein einziges Mal nichts auf
                subprocess.run(["systemctl", "stop", DIENST + ".service"], check=False, capture_output=True)
                with contextlib.suppress(subprocess.TimeoutExpired):
                    p.wait(1)
            raise
        finally:
            if ordner:
                with contextlib.suppress(OSError):
                    for n in "ort", "archiv":
                        if os.path.islink(f"{ZIEL}-{n}"):
                            os.unlink(f"{ZIEL}-{n}")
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
            fest = os.path.join(a["wohin"], unfertig)
            # Ab hier steht auf der Platte, dass etwas unfertig ist. Alles Weitere darf scheitern, auch die Fehlerbehandlung: Erst der letzte Schritt nimmt das zurück
            os.fsync(fd)
            neu = os.open(unfertig, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            try:
                kennung = ist(neu)
                antwort = self.dienst({"was": "holen", "teile": teile, "ordner": kennung, "uid": self.b.pw_uid, "gid": self.b.pw_gid}, fest)
                erg = antwort["geholt"]
                wie, heisst, dazu, gespeichert = urteil(teile, erg), unfertig, "", True
                try:
                    if any(e["offen"] for e in erg):      # Nur der neue Ordner darum herum hält andere noch draußen, also bleibt er zu
                        raise Problem(txt("Was nicht zu Ende geprüft ist, ließ sich nicht einzeln sperren. Deshalb bleibt der ganze neue Ordner für andere verschlossen."))
                    self._zettel(neu, bericht(teile, erg, wie))
                    os.fchown(neu, self.b.pw_uid, self.b.pw_gid)
                    os.fsync(neu)
                    ziel = name if wie in ("ganz", "rechte") else halb
                    gespeichert = self._umbenennen(fd, unfertig, ziel, kennung)
                    heisst = ziel
                except (Problem, OSError) as x:
                    if wie != "teil":      # Nichts zu fehlen scheint, aber fertig ist es nicht
                        raise
                    dazu = platz_oder(x, neu) + "\n" + unfertig_text(fest)      # Was fehlt, soll der Benutzer trotzdem erfahren
            finally:
                os.close(neu)
            fest = ""
            self.antworten({"fertig": {"ort": os.path.join(a["wohin"], heisst), "wie": wie, "teile": erg, "dazu": dazu, "gespeichert": gespeichert, "hinweis": antwort.get("hinweis")}})
        except (Problem, OSError) as x:
            if fest and not self._leer_weg(fd, os.path.basename(fest)):
                raise Problem(platz_oder(x, fd) + "\n" + unfertig_text(fest)) from x
            raise Problem(platz_oder(x, fd)) from x
        except Abbruch:
            if fest and not self._leer_weg(fd, os.path.basename(fest)):
                self.antworten({"fehler": txt("Abgebrochen.") + "\n" + unfertig_text(fest)})
            raise
        finally:
            os.close(fd)

    @staticmethod
    def _umbenennen(fd, von, nach, kennung):
        """Der letzte Schritt. Falsch: Der Ordner heißt jetzt so, aber die Platte hat nicht bestätigt, dass das dauerhaft gespeichert ist"""
        try:
            dateien.umbenennen(f"fd:{fd}/{von}", f"fd:{fd}/{nach}")
            return True
        except OSError as x:
            try:
                if ist(nach, fd) != kennung:
                    raise x
            except FileNotFoundError:
                raise x from None
            # Dasselbe fsync noch einmal bewiese nichts: Linux meldet einen Fehler dort nur einmal. syncfs schreibt das ganze Dateisystem und meldet über diesen geöffneten Ordner
            # auch, was seit seinem Öffnen schiefging. Nach einem Schreibfehler der Platte verlässt sich Restwell auch darauf nicht
            return x.errno != errno.EIO and not dateien.LIBC.syncfs(fd)

    def _zettel(self, neu, text):
        n = txt("Was hier liegt") + ".txt"
        d = os.open(n, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=neu)
        try:
            with os.fdopen(d, "w", encoding="utf-8", errors="replace") as f:
                f.write(text)
                f.flush()
                os.fchown(d, self.b.pw_uid, self.b.pw_gid)
                os.fsync(d)
        except OSError:      # Ein halber Zettel hilft niemandem. Bleibt er doch liegen, sagt seine erste Zeile, dass er nicht gilt
            with contextlib.suppress(OSError):
                os.unlink(n, dir_fd=neu)
            raise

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


def ist(n, ab=None):
    """Woran ein Ordner zu erkennen ist, wie auch immer er heißt"""
    s = os.stat(n, dir_fd=ab, follow_symlinks=False) if ab is not None else os.fstat(n)
    return [s.st_dev, s.st_ino]


def fertig(erg):
    """Alles da, geprüft und dauerhaft gespeichert"""
    return erg["wie"] == "ganz" and erg["gespeichert"]


def name_gut(n):
    return isinstance(n, str) and n.strip() == n and n not in ("", ".", "..") and "/" not in n and n.isprintable() and len(os.fsencode(n)) < 200


def unfertig_text(ort):
    return txt("Was schon ankam, gilt nicht als geprüft. Es liegt in {0} und ist vielleicht nur für den Verwalter des Rechners lesbar. "
               "Löschen kannst du es im Terminal mit:\nsudo rm -r -- {1}").format(ort, "'" + ort.replace("'", "'\\''") + "'")


def urteil(teile, erg):
    """Drei Fragen: Kam alles an, was in der Sicherung war? War sie selbst vollständig? Sind alle Zugriffsrechte zugeordnet? Nur dreimal ja heißt "ganz" """
    if len(erg) != len(teile) or not all(e["ganz"] for e in erg):
        return "teil"
    return "halb" if any(e["halb"] for e in erg) else "rechte" if any(e["acl_offen"] for e in erg) else "ganz"


def satz(wie, erg):
    s = {"teil": txt("Nicht alles ist angekommen. Was fehlt, steht beim jeweiligen Ordner."),
         "halb": txt("Alles, was in der Sicherung war, ist da und wurde verglichen. Sie war aber selbst schon unvollständig: Einzelne Dateien fehlten darin von Anfang an."),
         "rechte": txt("Alle Dateien sind da und wurden mit der Sicherung verglichen. Einzelne Zugriffsrechte ließen sich aber nicht übernehmen."),
         "ganz": txt("Alles ist da und wurde mit der Sicherung verglichen.")}[wie]
    if any(e["zusatz_unsicher"] for e in erg):
        s += "\n" + txt("Nicht prüfbar: Ob zusätzliche Angaben an Dateien fehlen, zum Beispiel Markierungen oder Zugriffsrechte für einzelne Benutzer. Das Programm restic, mit dem Restwell "
                        "Sicherungen liest, meldet das vor Version 0.18 nicht, und hier ist eine ältere installiert.")
    return s


def schluss(erg):
    """Das Ergebnis für Terminal und Oberfläche"""
    unsicher = "" if erg["gespeichert"] else txt(
        "Die Platte hat aber nicht bestätigt, dass der Abschluss dauerhaft gespeichert ist. Fällt jetzt der Strom aus, kann der Ordner danach wieder „(unfertig)“ heißen. "
        "Schaffe Platz auf der Platte und starte den Rechner normal neu. Heißt der Ordner danach noch genauso, ist alles gut. Sonst hole alles noch einmal zurück.") + "\n"
    return (txt("Fertig.") if fertig(erg) else "⚠️") + " " + satz(erg["wie"], erg["teile"]) + "\n" + unsicher + (erg.get("dazu") or txt("Es liegt in {0}").format(erg["ort"])) \
        + ("\n" + erg["hinweis"] if erg.get("hinweis") else "")


def zeichen(e):
    return "❌" if not e["ganz"] else "⚠️" if e["halb"] or e["acl_offen"] else "✅"


def maengel_text(e):
    """Was bei einem Teil zu sagen ist, als Liste von Absätzen"""
    a = []
    if e["halb"]:
        a.append(txt("Diese Sicherung war schon selbst unvollständig: Einzelne Dateien fehlten darin von Anfang an. Vielleicht stehen sie in einem anderen Sicherungsstand."))
    for n, text in (("luecken", txt("Das ließ sich schon beim Einsammeln nicht richtig lesen oder aufheben ({0}):")), ("unstimmig", txt("Das änderte sich, während Restwell es las. Der Inhalt passt vielleicht nicht zusammen ({0}):"))):
        if z := e["vorher"].get(n):
            a.append(text.format(len(z)) + "".join(f"\n  {x}" for x in z[:MAX_NENNEN]) + (txt("\n  ... und weitere") if len(z) > MAX_NENNEN else "")
                     + ("\n" + txt("Steht dort ein Paket, ist das ein Programm, das es in keiner Paketquelle gab. Lade es beim Hersteller herunter. Vielleicht liegt in deb.tar noch eine ältere Fassung.")
                        if n == "luecken" else ""))
    if e["fehler"]:
        a.append(e["fehler"])
    if e["maengel_zahl"]:
        a.append(txt("Das stimmt nicht mit der Sicherung überein ({0}):").format(e["maengel_zahl"]) + "".join(f"\n  {m}" for m in e["maengel"])
                 + (txt("\n  ... und weitere") if e["maengel_zahl"] > len(e["maengel"]) else ""))
    for k, n, z in e["fremd"]:
        a.append((txt("Den Benutzer „{0}“ gibt es auf diesem Rechner nicht. Seine Dateien gehören jetzt dir ({1}).") if k == "u" else
                  txt("Die Gruppe „{0}“ gibt es auf diesem Rechner nicht. Ihre Dateien haben jetzt deine Gruppe ({1}).")).format(n, z))
    if e["acl_offen"]:
        a.append(txt("{0} zusätzliche Zugriffsrechte galten für Benutzer oder Gruppen, die Restwell auf diesem Rechner nicht zuordnen kann. Sie wurden weggelassen, damit niemand Falsches "
                     "Zugriff bekommt. Alle stehen in der Datei „{1}“.").format(e["acl_offen"], rechteliste()) if e["liste_ganz"] else
                 txt("Mindestens {0} zusätzliche Zugriffsrechte galten für Benutzer oder Gruppen, die Restwell auf diesem Rechner nicht zuordnen kann. Die Liste davon ist unvollständig: In der Datei "
                     "„{1}“ fehlen Einträge, oder es gibt sie gar nicht.").format(e["acl_offen"], rechteliste()))
    if e["sonder"]:
        a.append(txt("Diese Programme liefen mit den Rechten eines anderen Benutzers, oft des Verwalters. Dieses Sonderrecht hat Restwell zur Sicherheit entfernt ({0}):").format(e["sonder_zahl"])
                 + "".join(f"\n  {p}" for p in e["sonder"]))
    if e["geraete"]:
        a.append(txt("Gerätedateien wurden nicht angelegt, das System macht das selbst:") + "".join(f"\n  {p}" for p in e["geraete"]))
    return a


def bericht(teile, erg, wie):
    z = [txt("Dieser Zettel gilt nur, wenn im Namen des Ordners nicht „(unfertig)“ steht."), txt("Zurückgeholt von Restwell am {0}").format(datetime.now().strftime("%d.%m.%Y %H:%M")), "",
         ("" if wie == "ganz" else "⚠️ ") + satz(wie, erg), ""]
    for t, e in zip(teile, erg):
        z += [f"{zeichen(e)} {t['ordner']}", *("  " + x for x in t["text"].split("\n")), *("  " + x.replace("\n", "\n  ") for x in maengel_text(e))]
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
    plan, belegt = [], {(txt("Was hier liegt") + ".txt").lower(), rechteliste().lower()}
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
            nummern = a.replace(",", " ").split()
            if all(n.isdigit() and 0 < int(n) <= len(teile) for n in nummern):
                for n in nummern:
                    teile[int(n) - 1]["gewaehlt"] ^= True
            else:
                print("\n" + txt("„{0}“ passt hier nicht. Gib Nummern aus der Liste ein, zum Beispiel: 1 3. Oder drücke nur die Eingabetaste, um weiterzumachen.").format(a))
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
        print(f"{zeichen(e)} {e['ordner']}")
        for a in maengel_text(e):
            print("   " + a.replace("\n", "\n   "))
    print()
    print(schluss(erg))
    return 0 if fertig(erg) else 1 if erg["wie"] == "teil" else 3      # 3: alles angekommen, aber es gibt etwas zu beachten


def mit_terminal(befehl, auftrag, vorher=None):
    g = Gegenstelle(befehl, vorher)
    try:
        return terminal(g, auftrag)
    except Problem as x:
        print(f"\n{x}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\n" + txt("Abgebrochen."), file=sys.stderr)
        with contextlib.suppress(OSError):
            g.p.stdin.close()      # Sonst wartet die Gegenstelle auf die nächste Frage und wir auf ihre Antwort
        for z in g.p.stdout:      # sagt noch, was liegen blieb
            with contextlib.suppress(ValueError):
                if "fehler" in (d := json.loads(z)):
                    print(d["fehler"], file=sys.stderr)
        return 130
    finally:
        g.schliessen()


# --- Aufrufe --------------------------------------------------------------------------------------------
def haertung(ohne):
    with open(os.path.join(os.path.dirname(os.path.realpath(__file__)), "haertung.conf"), encoding="utf-8") as f:
        return [z.strip() for z in f if z.strip() and not z.startswith(ohne)]


def haertung_verwalter():
    """Wie beim Sichern, nur mit weniger Schreibrechten. Beschreibbar bleiben: der Zwischenspeicher von restic (sonst holt es aus der Cloud alles mehrmals), der
    Zugang von rclone (es erneuert ihn unterwegs) und die Meldungen an den Benutzer. Beim Holen kommen der neue Ordner und die Sperren im Archiv dazu, siehe dienst()"""
    b, eigen = pwd.getpwnam("sicherung"), "/var/lib/sicherung"
    for n in "cache", "rclone":      # Was es noch nicht gibt, ließe sich nicht freigeben
        with contextlib.suppress(FileExistsError):
            os.mkdir(f"{eigen}/{n}", 0o700)
            os.chown(f"{eigen}/{n}", b.pw_uid, b.pw_gid, follow_symlinks=False)
    return [*haertung(("ReadWritePaths=",)), f"ReadWritePaths={eigen}/cache", f"ReadWritePaths={eigen}/rclone", f"ReadWritePaths=-{eigen}/anzeige/meldungen"]


def haertung_frisch():
    """Ohne eingerichtetes Restwell. /tmp bleibt sichtbar, denn dort könnten Archiv oder Skript liegen, aber nur zum Lesen"""
    return haertung(("User=", "Group=", "UMask=", "AmbientCapabilities=", "CapabilityBoundingSet=", "ReadWritePaths=", "PrivateTmp=", "Environment=HOME=", "Nice=", "IOSchedulingClass="))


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
        return Verwalter(name, archivort, [lib + "/dienst.sh", "rechner", ziel], [*haertung_verwalter(), "ExecStartPre=+-/usr/local/sbin/sicherung-helfer bereit abfrage"]).schleife()
    if was == "verwalter-frisch":
        archiv, name = a
        b = pwd.getpwnam(name)
        umgebung = {k: w for k, w in (json.loads(sys.stdin.buffer.readline()).get("umgebung") or {}).items() if UMGEBUNG.fullmatch(k)}
        umgebung.update(RESTIC_REPOSITORY=archiv, HOME=b.pw_dir, PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin")
        ort = os.path.realpath(archiv) if archiv.startswith("/") else ""
        # Ohne eingerichtetes Restwell gibt es den Benutzer „sicherung“ nicht. Der Dienst läuft dann als der Benutzer selbst, mit dessen Zugängen zur Cloud
        eig = [f"User={name}", "AmbientCapabilities=CAP_DAC_READ_SEARCH CAP_DAC_OVERRIDE", "CapabilityBoundingSet=CAP_DAC_READ_SEARCH CAP_DAC_OVERRIDE", *haertung_frisch()]
        return Verwalter(name, ort, [sys.executable, "-I", os.path.realpath(__file__), "arbeiten", "--", "--no-cache"], eig, umgebung).schleife()
    print(__doc__)
    return 2


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    sys.exit(main(*sys.argv[1:]))
