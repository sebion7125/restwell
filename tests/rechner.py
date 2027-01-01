#!/usr/bin/env python3
"""Ganzen Rechner zurückholen (paket/rechner.py) mit echtem restic und künstlichen Daten. Nur der Dienst selbst fehlt, den prüft tests/vm/rechner.sh.
  tests/rechner.py [GRUPPE]   ohne Angabe alle nebeneinander. Was fremde Eigentümer braucht, läuft nur als root."""
import contextlib
import ctypes
import io
import json
import os
import pwd
import re
import shutil
import signal
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
import time

os.environ["RESTWELL_SPRACHE"] = "de"
HIER = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "paket"))
import rechner  # noqa: E402

ROOT = os.geteuid() == 0
ECHT = shutil.which("restic")
T = ""


def soll(was, ist, erwartet=True):
    if ist != erwartet:
        sys.exit(f"FEHLER: {was}: {ist!r} statt {erwartet!r}")
    print("ok:", was)


def lehnt_ab(was, f, teil):
    try:
        f()
    except rechner.Problem as x:
        soll(was, teil in str(x))
    else:
        sys.exit(f"FEHLER: {was}: nicht abgelehnt")


def schreibe(pfad, inhalt="x", zeit=1500000000):
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    with open(pfad, "w", encoding="utf-8") as f:
        f.write(inhalt)
    os.utime(pfad, (zeit, zeit))
    return pfad


def restic(*a):
    return subprocess.run([ECHT, *a], check=True, capture_output=True, text=True).stdout


def sichern(tag, *pfade, rechner_="eins", zeit="2026-01-01 10:00:00", lauf="A", mehr=()):
    opt = [x for t in (tag, *mehr) for x in ("--tag", t)] + (["--exclude", f"/restwell-lauf-{lauf}"] if lauf else [])
    restic("backup", "-q", "--host", rechner_, "--time", zeit, *opt, *pfade)
    return max(json.loads(restic("snapshots", "--json", "--tag", tag)), key=lambda s: s["time"])["id"]


def archiv():
    os.environ.update(RESTIC_REPOSITORY=f"{T}/archiv", RESTIC_PASSWORD="test", RESTIC_CACHE_DIR=f"{T}/cache")
    restic("init", "-q")


def falle():
    """Ein restic davor, das mitschreibt und nach dem Zurückholen etwas verändert, was restic selbst nicht melden würde"""
    os.makedirs(f"{T}/bin")
    with open(f"{T}/bin/restic", "w", encoding="utf-8") as f:
        f.write(f'#!/bin/bash\nprintf "%s\\n" "$*" >> "{T}/aufrufe"\nprintf "%s %s\\n" "$*" "$(ls "{T}/archiv/locks" | wc -l)" >> "{T}/gesperrt"\n"{ECHT}" "$@"; rc=$?\n'
                'if [[ " $* " == *" restore "* && " $* " != *" --help "* && -n "$SABOTAGE" ]]; then while [ $# -gt 0 ] && [ "$1" != --target ]; do shift; done; cd "$2" && eval "$SABOTAGE"; fi\nexit $rc\n')
    os.chmod(f"{T}/bin/restic", 0o755)
    os.environ["PATH"] = f"{T}/bin:" + os.environ["PATH"]


class Verwalter(rechner.Verwalter):
    """Ohne systemd: Der Auftrag läuft hier im selben Programm"""

    def __init__(self, archivort=""):
        super().__init__(pwd.getpwuid(os.getuid()).pw_name, archivort, [], [])
        self.gesagt, self.antworten, self.davor = [], lambda d: self.gesagt.append(d), lambda: None

    def dienst(self, auftrag, ordner=None):
        rechner.ZIEL = ordner
        self.davor()
        aus = []
        rechner.holen(rechner.Restic(), json.loads(json.dumps(auftrag)), aus.append)
        return aus[-1]

    def los(self, teile, wohin, name="Restwell Probe"):
        self.holen({"was": "holen", "wohin": wohin, "name": name, "teile": teile})
        return self.gesagt[-1]["fertig"]


def teil(stand, ordner, *pfade):
    return {"stand": stand, "pfade": list(pfade), "ordner": ordner, "text": "Probe"}


def neuer_ort(n):
    os.makedirs(f"{T}/{n}")
    return f"{T}/{n}"


def hol(teile, n, **umgebung):
    """Nur der Teil im Dienst. Gibt die Ergebnisse und den Ordner zurück"""
    rechner.ZIEL = neuer_ort(n)
    s, aus = os.stat(rechner.ZIEL), []
    os.environ.update(umgebung)
    try:
        rechner.holen(rechner.Restic(), {"ordner": [s.st_dev, s.st_ino], "teile": teile, "uid": os.getuid(), "gid": os.getgid()}, aus.append)
    finally:
        for k in umgebung:
            del os.environ[k]
    return aus[-1]["geholt"], rechner.ZIEL


# --- Was wird gezeigt? ----------------------------------------------------------------------------------
def zeigen():
    archiv()
    heim, d, e = f"{T}/heim", f"{T}/platte/Fotos", f"{T}/platte/Musik"
    schreibe(f"{heim}/a", "1234")
    schreibe(f"{d}/b", "123456")
    schreibe(f"{e}/c")
    system = f"{T}/system/fertig"
    conf = schreibe(f"{T}/conf", f'BENUTZER="x"\nQUELLEN=(\n  "home|{heim}||5000|auto"\n  #"alt|/alt||1|auto"\n  "D|{d}||1|auto"\n  "weg|{T}/platte/Filme||1|auto"\n  "E|{e}||1|auto"\n)\nINTERN=""\n')
    schreibe(f"{system}/stand", "x")
    with tarfile.open(f"{system}/dateien.tar", "w") as t:
        t.add(conf, "etc/sicherung/sicherung.conf")
    sichern("home", heim)
    sichern("D", d, zeit="2026-01-01 10:05:00")
    sichern("system", system, zeit="2026-01-01 10:06:00")
    sichern("E", e, zeit="2026-01-05 10:00:00", lauf="B")      # erst viel später dazugekommen
    sichern("fremd", d, rechner_="zwei")
    sichern("gross-teil", e, zeit="2026-01-01 10:07:00", lauf="")
    u = rechner.uebersicht(rechner.Restic())
    je = {t["quelle"]: t for t in u["teile"]}
    soll("jede Quelle ist dabei, auch außerhalb des Homes, aber nichts von einem anderen Rechner", sorted(je), ["D", "E", "gross", "home", "system"])
    soll("Größe", je["D"]["bytes"], 6)
    soll("dasselbe Mal gesichert: vorgewählt", [je[q]["gewaehlt"] for q in ("home", "D", "system")], [True] * 3)
    soll("sicher neuer: gezeigt, aber nie von selbst gewählt", (je["E"]["passt"], je["E"]["gewaehlt"]), ("neuer", False))
    soll("nie fertig geworden: gezeigt, nicht gewählt", (je["gross"]["passt"], je["gross"]["halb"], je["gross"]["gewaehlt"]), ("zwischen", True, False))
    soll("eingetragen, aber nicht im Archiv: wird genannt", u["fehlt"], [{"pfad": f"{T}/platte/Filme", "teilweise": False}])
    soll("eigenes Home erkannt", je["home"]["art"], "home")
    soll("wann der Systemteil eingesammelt wurde", je["system"]["gesammelt"], 1500000000)
    soll("nur das Übrige, für wiederherstellen.sh", sorted(t["quelle"] for t in rechner.uebersicht(rechner.Restic(), nur=["ordner", "container"])["teile"]), ["D", "E", "gross"])
    spaet = sichern("home", heim, zeit="2026-01-06 10:00:00", lauf="C", mehr=["unvollstaendig"])
    u = rechner.uebersicht(rechner.Restic())
    soll("unvollständiger neuerer: nicht gewählt, aber genannt", u["stand"] != spaet and u["neuer"] > u["zeit"])
    soll("ausdrücklich gewählt: mit Hinweis", rechner.uebersicht(rechner.Restic(), spaet)["halb"])
    lehnt_ab("unbekannter Stand", lambda: rechner.uebersicht(rechner.Restic(), "0" * 64), "gibt es nicht")
    g = rechner.gruppiert(["/home/" + "otto/Bilder", "/home/" + "otto/Dokumente", "/home/" + "anna/x", "/mnt/daten/y", "/home/" + "otto2/z"], "/home/" + "otto")
    soll("Cloud: nach Benutzern und Ordnern getrennt", [(a, n, len(p)) for a, n, p in g], [("home", "", 2), ("benutzer", "anna", 1), ("ordner", "/mnt/daten/y", 1), ("benutzer", "otto2", 1)])
    # Bricht das Lesen ab, darf keine kürzere Liste als ganze gelten
    falle()
    with open(f"{T}/bin/restic", "w", encoding="utf-8") as f:
        f.write(f'#!/bin/bash\nif [[ " $* " == *" ls "* ]]; then "{ECHT}" "$@" | head -n 2; exit 1; fi\nexec "{ECHT}" "$@"\n')
    lehnt_ab("Liste bricht ab: Fehler statt einer Lücke", lambda: rechner.uebersicht(rechner.Restic()), "nicht ganz lesen")


# --- Kommt alles richtig an? ------------------------------------------------------------------------------
def inhalt():
    archiv()
    q = f"{T}/platte/Mein [1]* Ordner"
    schreibe(f"{q}/a", "eins")
    schreibe(f"{q}/Unter Ordner/ü ß", "zwei")
    schreibe(f"{q}/lauf.sh", "x")
    os.chmod(f"{q}/lauf.sh", 0o4755)
    os.link(f"{q}/a", f"{q}/hart")
    os.link(schreibe(f"{q}/leer", ""), f"{q}/Unter Ordner/leer2")
    os.symlink("/nirgends", f"{q}/verweis")
    os.mkfifo(f"{q}/rohr")
    alt = os.path.join(os.fsencode(q), b"M\xfcller")      # aus Zeiten vor UTF-8
    with open(alt, "w", encoding="utf-8") as f:
        f.write("alt")
    os.setxattr(f"{q}/a", "user.farbe", b"rot")
    os.chmod(f"{q}/Unter Ordner", 0o2750)
    for p in f"{q}/Unter Ordner", q:
        os.utime(p, (1400000000, 1400000000))
    einzeln, daneben = schreibe(f"{T}/container/tresor.hc", "geheim"), schreibe(f"{T}/container/tresor.hc2", "nicht")
    os.link(einzeln, f"{T}/container/verbunden")
    s, c = sichern("D", q), sichern("container", einzeln, daneben)
    def staende():
        return sorted((x["id"], x["tree"], x["tags"]) for x in json.loads(restic("snapshots", "--json")))
    vorher = staende()
    falle()
    erg, z = hol([teil(s, "Ordner", q), teil(c, "Container", einzeln)], "ziel")
    soll("geprüft und ganz", [(e["ganz"], e["fehler"], e["maengel"], e.get("einzelheiten")) for e in erg], [(True, "", [], None)] * 2)
    o = f"{z}/Ordner"
    with open(f"{o}/Unter Ordner/ü ß", encoding="utf-8") as f:
        soll("Inhalt", f.read(), "zwei")
    soll("Zeiten, auch vom Ordner selbst", [os.stat(p).st_mtime for p in (f"{o}/a", f"{o}/Unter Ordner", o)], [1500000000, 1400000000, 1400000000])
    soll("Hardlink, Verknüpfung, Zusatzangabe", (os.stat(f"{o}/a").st_ino == os.stat(f"{o}/hart").st_ino, os.readlink(f"{o}/verweis"), os.getxattr(f"{o}/a", "user.farbe")), (True, "/nirgends", b"rot"))
    soll("Name ohne UTF-8", os.path.exists(os.path.join(os.fsencode(o), b"M\xfcller")))
    soll("Sonderrecht bei Programmen entfernt und genannt", (stat.S_IMODE(os.stat(f"{o}/lauf.sh").st_mode), erg[0]["sonder"]), (0o755, [f"{q}/lauf.sh"]))
    soll("bei Ordnern bleibt es, dort ist es harmlos", stat.S_IMODE(os.stat(f"{o}/Unter Ordner").st_mode), 0o2750)
    da = [os.path.join(w, n) for w, _, d in os.walk(f"{z}/Container") for n in d]
    soll("einzelne Datei, ohne die daneben", da, [f"{z}/Container{einzeln}"])
    soll("Archiv unverändert, keine Sperre übrig", (staende() == vorher, os.listdir(f"{T}/archiv/locks")), (True, []))
    with open(f"{T}/aufrufe", encoding="utf-8") as f:
        alle = f.read().splitlines()
    holt = [a for a in alle if " restore " in f" {a}" and "--help" not in a]
    soll("beim Holen bleibt die Sperre an, und restic prüft den Inhalt", [("--no-lock" in a, "--verify" in a) for a in holt], [(False, True)] * 2)
    # Woran restic ohne ein Wort scheitern würde, nimmt Restwell aus. Geht das mit einer alten Fassung nicht, sagt es das
    kann = "--exclude-xattr" in restic("restore", "--help")
    soll("was nur das System setzen darf, bleibt weg, oder es gibt einen Hinweis", ([("security.*" in a) for a in holt], erg[0]["zusatz_unsicher"], "Nicht prüfbar" in rechner.satz("ganz", erg)),
         ([kann] * 2, not kann, not kann))
    # Die Sperre hält von der ersten Zählung bis nach dem letzten Vergleich: Davor und danach gibt es keinen Aufruf, der den Stand liest
    with open(f"{T}/gesperrt", encoding="utf-8") as f:
        je = dict(z.rsplit(" ", 1) for z in f.read().splitlines())
    liest = [a for a in je if re.search(r" (ls|find|restore) (?!--help)", f" {a}")]
    soll("alles, was den Stand liest, läuft unter einer Sperre", (len(liest) > 5, [a for a in liest if je[a] == "0"]), (True, []))
    os.chmod(f"{T}/archiv/config", 0o600)
    p = subprocess.Popen([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import rechner\nwith rechner.Restic().gesperrt():\n    print('hab', flush=True); sys.stdin.read()",
                          os.path.dirname(rechner.__file__)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, start_new_session=True)
    p.stdout.readline()
    weg = subprocess.run([ECHT, "forget", "--prune", "--keep-last", "1", "--group-by", ""], capture_output=True, text=True, check=False)
    soll("solange kann niemand aufräumen", (weg.returncode != 0, "locked" in weg.stderr, staende() == vorher), (True, True, True))
    p.stdin.close()
    soll("  danach ist das Archiv wieder frei", (p.wait(), os.listdir(f"{T}/archiv/locks")), (0, []))


# --- Was restic nicht meldet --------------------------------------------------------------------------------
def maengel():
    archiv()
    q = f"{T}/platte/D"
    for n in "abc":
        schreibe(f"{q}/{n}", "1234")
    os.link(schreibe(f"{q}/g"), f"{q}/h")
    os.symlink("/ziel", f"{q}/v")
    os.utime(f"{q}/v", (1500000000, 1500000000), follow_symlinks=False)
    os.utime(q, (1500000000, 1500000000))
    s, gut = sichern("D", q), sichern("E", schreibe(f"{T}/platte/E/x") and f"{T}/platte/E")
    falle()
    faelle = {"fehlt": "rm -f b", "andere Zugriffsrechte": "[ ! -e b ] || chmod 666 b", "anderes Änderungsdatum": "[ ! -e b ] || touch b",
              "andere Größe": "[ ! -e b ] || { echo mehr >> b; touch -d @1500000000 b; }", "etwas anderes": "[ ! -e b ] || { rm b; mkdir b; }",
              "zeigt woandershin": "[ ! -L v ] || { ln -sfn /falsch v; touch -hd @1500000000 v; touch -d @1500000000 .; }",
              "(Hardlink)": "[ ! -e h ] || { cp -p h h2; mv h2 h; touch -d @1500000000 .; }"}
    for i, (text, tun) in enumerate(faelle.items()):
        erg, _ = hol([teil(s, "D", q), teil(gut, "E", f"{T}/platte/E")], f"z{i}", SABOTAGE=tun)
        soll(f"{text}: genannt, und der andere Teil gilt trotzdem", (erg[0]["ganz"], erg[0]["maengel_zahl"], text in erg[0]["maengel"][0], erg[1]["ganz"]), (False, 1, True, True))
    erg, _ = hol([teil(s, "D", q, f"{q}-gibt-es-nicht")], "z8")
    soll("Pfad nicht im Stand: nicht ganz", (erg[0]["ganz"], erg[0]["maengel_zahl"]), (False, 1))
    # Die Liste mit den Eigentümern ist kürzer als der Stand. "restic find" meldet das nicht, auch nicht bei einem beschädigten Archiv
    echt = rechner.Restic.eintraege
    rechner.Restic.eintraege = lambda self, *a: (d for d in echt(self, *a) if not d["path"].endswith("/b"))
    erg, z = hol([teil(s, "D", q), teil(gut, "E", f"{T}/platte/E")], "luecke")
    rechner.Restic.eintraege = echt
    soll("Eigentümer nicht ganz lesbar: ein Fehler, kein fehlender Benutzer", (erg[0]["ganz"], "Wem die Dateien gehörten" in erg[0]["fehler"], erg[0]["fremd"], os.listdir(z), erg[1]["ganz"]), (False, True, [], ["E"], True))
    knoten = rechner.Pruefer.knoten

    def stolpert(self, d):
        if d["path"].endswith("/b"):
            raise OSError(5, "Lesefehler")
        return knoten(self, d)
    rechner.Pruefer.knoten = stolpert
    erg, z = hol([teil(s, "D", q)], "mitten")
    rechner.Pruefer.knoten = knoten
    soll("Prüfung bricht ab: nicht ganz, und niemand anderes kommt hinein", (erg[0]["ganz"], "nicht zu Ende geprüft" in erg[0]["fehler"], stat.S_IMODE(os.stat(f"{z}/D").st_mode)), (False, True, 0o700))
    # restic selbst scheitert: beschädigtes Archiv
    for w, _, d in os.walk(f"{T}/archiv/data"):
        for n in d:
            p = os.path.join(w, n)
            os.chmod(p, 0o600)
            with open(p, "r+b") as f:
                f.write(b"\0" * 40)
    try:
        erg, _ = hol([teil(s, "D", q)], "z9")
        ganz = erg[0]["ganz"]
    except rechner.Problem:
        ganz = False
    soll("beschädigtes Archiv: nie ganz", ganz, False)


def eigentuemer():
    if not ROOT:
        print("ok: Eigentümer: übersprungen, braucht root")
        return
    archiv()
    q = f"{T}/platte/D"
    for n, u, g in ("daemon", 1, 1), ("niemand", 54321, 54321), ("root", 0, 0):
        os.chown(schreibe(f"{q}/{n}"), u, g)
    liste = struct.pack("<I" + "HHI" * 6, 2, 1, 6, 0xffffffff, 2, 4, 1, 2, 4, 55555, 4, 4, 0xffffffff, 16, 4, 0xffffffff, 32, 0, 0xffffffff)
    os.setxattr(f"{q}/root", "system.posix_acl_access", liste)
    os.chmod(f"{q}/niemand", 0o6755)
    os.link(f"{q}/root", f"{q}/zweitname")      # Seine Zugriffsliste darf nicht zweimal übersetzt werden
    schreibe(f"{q}/gehoert-4242")
    os.chown(f"{q}/gehoert-4242", 4242, 0)
    s = sichern("D", q)
    echt = pwd.getpwnam
    rechner.pwd.getpwnam = lambda n: pwd.struct_passwd((n, "x", 4242, 1, "", "/", "")) if n == "daemon" else echt(n)
    rechner.ZIEL = neuer_ort("ziel")
    o, aus = os.stat(rechner.ZIEL), []
    rechner.holen(rechner.Restic(), {"ordner": [o.st_dev, o.st_ino], "teile": [teil(s, "D", q)], "uid": 1234, "gid": 1235}, aus.append)
    erg, z = aus[-1]["geholt"][0], f"{rechner.ZIEL}/D"

    def wem(n):
        x = os.stat(f"{z}/{n}")
        return x.st_uid, x.st_gid
    soll("es zählt der Name, nicht die Nummer", wem("daemon"), (4242, 1))
    soll("unbekannt: gehört dir, und es wird gesagt", (wem("niemand"), sorted(erg["fremd"])), ((1234, 1235), [["g", "54321", 1], ["u", "4242", 1], ["u", "54321", 1]]))
    soll("und kein Sonderrecht", stat.S_IMODE(os.stat(f"{z}/niemand").st_mode), 0o755)
    soll("root bleibt root", wem("root"), (0, 0))
    nrn = [nr for art, _, nr in struct.iter_unpack("<HHI", os.getxattr(f"{z}/root", "system.posix_acl_access")[4:]) if art == 2]
    soll("Zugriffslisten ebenso, nur einmal übersetzt. Unklares wird nicht wirksam, aber gezählt", (sorted(nrn), erg["acl_offen"]), ([4242], 1))
    with open(f"{rechner.ZIEL}/Nicht übernommene Zugriffsrechte.txt", encoding="utf-8") as f:
        soll("  und steht vollständig in einer eigenen Datei", (f"{q}/root: Benutzer 55555, r--" in f.read(), os.fstat(f.fileno()).st_uid), (True, 1234))
    soll("  und heißt nicht einfach fertig", rechner.urteil([1], [erg]), "rechte")
    soll("ganz", erg["ganz"])
    # Nicht lesbar ist etwas anderes als nicht vorhanden
    lesen, gestoert = os.getxattr, {5: "Lesefehler", 13: "kein Zugriff"}
    for nummer, was in gestoert.items():
        def unlesbar(p, n, *a, nummer=nummer, **k):
            if n == "system.posix_acl_access" and str(p).endswith("/daemon"):
                raise OSError(nummer, was)
            return lesen(p, n, *a, **k)
        rechner.os.getxattr = unlesbar
        try:
            erg, ort = hol([teil(s, "D", q)], f"unlesbar{nummer}")
        finally:
            rechner.os.getxattr = lesen
        o = os.stat(f"{ort}/D")
        soll(f"Zugriffsliste nicht lesbar, {was}: nicht geprüft, verschlossen, und es wird gesagt",
             (erg[0]["ganz"], "nicht zu Ende geprüft und nur für den Verwalter" in erg[0]["fehler"], erg[0]["offen"], o.st_uid, stat.S_IMODE(o.st_mode)), (False, True, False, 0, 0o700))
    # Lässt sich das Ungeprüfte nicht einmal sperren, bleibt der ganze neue Ordner zu
    rechten, wohin, v = (os.fchown, os.fchmod), neuer_ort("offen"), Verwalter()
    v.b = ICH
    rechner.kann_alles, kann = lambda fd: True, rechner.kann_alles

    def verboten(*_):
        raise OSError(5, "x")
    v.davor, rechner.os.getxattr = lambda: (setattr(os, "fchown", verboten), setattr(os, "fchmod", verboten)), unlesbar
    try:
        f = v.los([teil(s, "D", q)], wohin)
    finally:
        os.fchown, os.fchmod = rechten
        rechner.os.getxattr, rechner.kann_alles = lesen, kann
    o = os.stat(f"{wohin}/Restwell Probe (unfertig)")
    soll("Ungeprüftes lässt sich nicht sperren: alles bleibt zu und unfertig, mit Grund",
         (f["wie"], f["ort"], o.st_uid, stat.S_IMODE(o.st_mode), "bleibt der ganze neue Ordner für andere verschlossen" in rechner.schluss(f), "nur für den Verwalter" in f["teile"][0]["fehler"]),
         ("teil", f"{wohin}/Restwell Probe (unfertig)", 0, 0o700, True, False))
    # Ohne das Recht, Eigentümer zu setzen, meldet restic Erfolg
    chown, rechner.os.chown = os.chown, lambda *a, **k: None
    try:
        falle()
        erg, _ = hol([teil(s, "D", q)], "zwei", SABOTAGE="chown 7:7 daemon")
    finally:
        rechner.os.chown = chown
    soll("falscher Eigentümer fällt auf", (erg[0]["ganz"], any("daemon: gehört nicht" in m for m in erg[0]["maengel"])), (False, True))


# --- Wohin? -------------------------------------------------------------------------------------------------
def ziele():
    archiv()
    frei = neuer_ort("frei")
    if not ROOT:
        rechner.kann_alles = lambda fd: True
    fd, gleich = rechner.ordner_pruefen(frei, f"{T}/archiv")
    os.close(fd)
    soll("getrennter Ordner auf demselben Laufwerk: geht, mit Hinweis", (gleich, os.listdir(frei)), (True, []))
    lehnt_ab("das Archiv selbst", lambda: rechner.ordner_pruefen(f"{T}/archiv", f"{T}/archiv"), "im Archiv")
    lehnt_ab("ein Ordner darin", lambda: rechner.ordner_pruefen(f"{T}/archiv/data", f"{T}/archiv"), "im Archiv")
    lehnt_ab("auch ein Archiv, das Restwell nicht kennt", lambda: rechner.ordner_pruefen(f"{T}/archiv/data", ""), "Archiv von restic")
    os.symlink(frei, f"{T}/verweis")
    lehnt_ab("Verknüpfung", lambda: rechner.ordner_pruefen(f"{T}/verweis", ""), "Verknüpfung")
    lehnt_ab("gibt es nicht", lambda: rechner.ordner_pruefen(f"{T}/nichts", ""), "gibt es nicht")
    lehnt_ab("kein ganzer Pfad", lambda: rechner.ordner_pruefen("frei", ""), "ganzen Pfad")
    if os.path.ismount("/dev/shm"):
        lehnt_ab("Arbeitsspeicher", lambda: rechner.ordner_pruefen("/dev/shm", ""), "Arbeitsspeicher")
    echt = rechner.kann_alles
    rechner.kann_alles = lambda fd: False
    lehnt_ab("Windows-Dateisystem", lambda: rechner.ordner_pruefen(frei, ""), "NTFS")
    rechner.kann_alles = echt
    if ROOT:
        setxattr = os.setxattr

        def ohne(*a, **k):
            raise OSError(95, "geht nicht")
        rechner.os.setxattr = ohne
        fd = os.open(frei, os.O_RDONLY)
        soll("Probe erkennt fehlende Zusatzangaben und räumt auf", (rechner.kann_alles(fd), os.listdir(frei)), (False, []))
        rechner.os.setxattr = setxattr
        os.close(fd)
        # Dasselbe Archiv an anderer Stelle eingehängt: Der Pfad verrät nichts, der Ort auf der Platte schon
        os.makedirs(f"{T}/zweiter")
        if subprocess.run(["mount", "--bind", f"{T}/archiv/data", f"{T}/zweiter"], check=False, capture_output=True).returncode == 0:
            try:
                lehnt_ab("Archiv auf einem zweiten Weg", lambda: rechner.ordner_pruefen(f"{T}/zweiter", f"{T}/archiv"), "im Archiv")
            finally:
                subprocess.run(["umount", f"{T}/zweiter"], check=True)
    q = schreibe(f"{T}/platte/D/a", "1234")
    s = sichern("D", os.path.dirname(q))
    platz = rechner.platz
    rechner.platz = lambda fd: (9000, 1000)
    lehnt_ab("zu wenig Platz", lambda: hol([teil(s, "D", os.path.dirname(q))], "voll"), "Platz reicht nicht")
    soll("  nichts angelegt", os.listdir(f"{T}/voll"), [])
    rechner.platz = platz
    schreibe(f"{T}/belegt/alt")
    rechner.ZIEL, o = f"{T}/belegt", os.stat(f"{T}/belegt")
    lehnt_ab("nicht leer", lambda: rechner.holen(rechner.Restic(), {"ordner": [o.st_dev, o.st_ino], "teile": []}, print), "nicht der")
    rechner.ZIEL = frei
    lehnt_ab("ein anderer Ordner als angelegt", lambda: rechner.holen(rechner.Restic(), {"ordner": [o.st_dev, o.st_ino], "teile": []}, print), "nicht der")


def laufwerke():
    """Echte kleine Laufwerke: eines läuft voll, eines kennt weder Eigentümer noch Rechte"""
    os.makedirs(f"{T}/lw")

    def einhaengen(art, groesse, *mkfs):
        with open(f"{T}/{art}.img", "wb") as f:
            f.truncate(groesse)
        return shutil.which(mkfs[0]) and subprocess.run([*mkfs, f"{T}/{art}.img"], check=False, capture_output=True).returncode == 0 \
            and subprocess.run(["mount", "-o", "loop", f"{T}/{art}.img", f"{T}/lw"], check=False, capture_output=True).returncode == 0
    if not ROOT or not einhaengen("ext4", 30 << 20, "mkfs.ext4", "-q"):
        print("ok: echte Laufwerke: übersprungen, hier lässt sich keines einhängen")
        return
    archiv()
    os.makedirs(f"{T}/platte/D")
    with open(f"{T}/platte/D/gross", "wb") as f:
        f.write(os.urandom(50 << 20))
    s, c = sichern("D", f"{T}/platte/D"), sichern("klein", schreibe(f"{T}/platte/klein/x"))
    platz = rechner.platz
    try:
        os.mkdir(f"{T}/lw/neu")
        rechner.ZIEL, aus = f"{T}/lw/neu", []
        o = os.stat(rechner.ZIEL)
        auftrag = {"ordner": [o.st_dev, o.st_ino], "teile": [teil(s, "D", f"{T}/platte/D"), teil(c, "klein", f"{T}/platte/klein/x")], "uid": 0, "gid": 0}
        lehnt_ab("zu klein: vorher abgelehnt", lambda: rechner.holen(rechner.Restic(), auftrag, aus.append), "Platz reicht nicht")
        rechner.platz = lambda fd: (10**12, 0)      # Ein anderes Programm füllt die Platte, während geholt wird
        rechner.holen(rechner.Restic(), auftrag, aus.append)
        e = aus[-1]["geholt"][0]
        soll("läuft unterwegs voll: nie ganz, mit verständlichem Grund", (e["ganz"], e["fehler"]), (False, "Auf der Platte ist kein Platz mehr frei."))
        soll("  auch der nächste Teil bekommt ein Ergebnis", len(aus[-1]["geholt"]), 2)
        soll("  Archiv: keine Sperre übrig", os.listdir(f"{T}/archiv/locks"), [])
    finally:
        rechner.platz = platz
        subprocess.run(["umount", f"{T}/lw"], check=True)
    if einhaengen("vfat", 30 << 20, "mkfs.vfat"):
        try:
            lehnt_ab("FAT32: abgelehnt", lambda: rechner.ordner_pruefen(f"{T}/lw", ""), "NTFS")
            soll("  die Probe hinterlässt nichts", os.listdir(f"{T}/lw"), [])
        finally:
            subprocess.run(["umount", f"{T}/lw"], check=True)
    else:
        print("ok: FAT32: übersprungen, lässt sich hier nicht einhängen")


# --- Der Platz geht erst unterwegs aus --------------------------------------------------------------------------
def laufwerk(name, *mkfs, opt="loop"):
    """Ein kleines echtes ext4. None: geht hier nicht"""
    bild, ort = f"{T}/{name}.img", f"{T}/{name}"
    os.makedirs(ort)
    with open(bild, "wb") as f:
        f.truncate(24 << 20)
    gut = subprocess.run(["mkfs.ext4", "-q", "-m", "0", *mkfs, bild], check=False, capture_output=True).returncode == 0 \
        and subprocess.run(["mount", "-o", opt, bild, ort], check=False, capture_output=True).returncode == 0
    return ort if gut else None


def ab(ort):
    subprocess.run(["umount", "-l", ort], check=True)


ICH = pwd.struct_passwd(("x", "x", 1234, 1235, "", "/", ""))
LISTE_OFFEN = struct.pack("<I" + "HHI" * 5, 2, 1, 6, 0xffffffff, 2, 4, 55555, 4, 4, 0xffffffff, 16, 4, 0xffffffff, 32, 0, 0xffffffff)
LISTE_DANACH = struct.pack("<I" + "HHI" * 4, 2, 1, 6, 0xffffffff, 4, 4, 0xffffffff, 16, 4, 0xffffffff, 32, 0, 0xffffffff)


def abbild(ordner):
    """Alles, was einen Ordner ausmacht, unabhängig vom Programm gelesen: {Pfad: Art, Rechte, Eigentümer, Gruppe, Zeit, Inhalt, Attribute, unter welchen Namen es dieselbe Datei gibt}"""
    aus, gleich = {}, {}
    for w, o, d in os.walk(ordner):
        for p in [w] + [os.path.join(w, x) for x in d + o]:
            rel, s = os.path.relpath(p, ordner), os.lstat(p)
            if rel in aus:
                continue
            inhalt_ = os.readlink(p) if stat.S_ISLNK(s.st_mode) else ""
            if stat.S_ISREG(s.st_mode):
                with open(p, encoding="utf-8") as f:
                    inhalt_ = f.read()
                gleich.setdefault(s.st_ino, []).append(rel)
            aus[rel] = [s.st_mode, s.st_uid, s.st_gid, s.st_mtime, inhalt_, {a: os.getxattr(p, a, follow_symlinks=False) for a in os.listxattr(p, follow_symlinks=False)}, s.st_ino]
    return {n: (*x[:-1], sorted(gleich.get(x[-1], []))) for n, x in aus.items()}


def gilt_als(ort, soll_):
    """Was sagt allein das, was auf der Platte liegt? abgebrochen: gilt nicht. Alles andere ist ein abgeschlossener Vorgang, dann gilt der Zettel: Was er als da bezeichnet, muss genau so da sein"""
    urteile = []
    for n in sorted(os.listdir(ort)):
        if n in ("lost+found", "ballast"):
            continue
        zettel = ""
        with contextlib.suppress(FileNotFoundError), open(f"{ort}/{n}/Was hier liegt.txt", encoding="utf-8") as f:
            zettel = f.read()
        if n.endswith(" (unfertig)"):
            if zettel and zettel != "halb" and "(unfertig)" not in zettel.split("\n")[0]:
                sys.exit(f"FEHLER: {n} ist nicht fertig, aber der Zettel sagt es nicht")
            if os.stat(f"{ort}/{n}").st_uid and any(e[0] == "❌" and (s := os.stat(f"{ort}/{n}/{e[2:]}")) and (s.st_uid, s.st_mode & 0o77) != (0, 0)
                                                    for e in zettel.split("\n") if e[2:] in soll_ and os.path.exists(f"{ort}/{n}/{e[2:]}")):
                sys.exit(f"FEHLER: {n}: Ungeprüftes ist für andere offen")
            urteile.append("abgebrochen")
            continue
        je = dict(reversed(z.split(" ", 1)) for z in zettel.split("\n") if z[2:] in soll_ or z[3:] in soll_)
        if sorted(je) != sorted(soll_):
            sys.exit(f"FEHLER: {n} gilt als abgeschlossen, aber der Zettel fehlt oder ist nicht ganz: {zettel!r}")
        for o, z in je.items():
            if z != "❌" and (da := abbild(f"{ort}/{n}/{o}")) != soll_[o]:
                sys.exit(f"FEHLER: {n}: {o} gilt als da, aber es stimmt nicht: {[(k, str(da.get(k))[:300], str(soll_[o].get(k))[:300]) for k in {*da, *soll_[o]} if da.get(k) != soll_[o].get(k)]}")
            s = os.stat(f"{ort}/{n}/{o}") if z == "❌" and os.path.exists(f"{ort}/{n}/{o}") else None
            if s and (s.st_uid, s.st_mode & 0o77) != (0, 0):
                sys.exit(f"FEHLER: {n}: {o} ist ungeprüft, aber für andere offen")
        offen = not n.endswith(" (unvollständig)")
        if offen and "❌" in je.values():
            sys.exit(f"FEHLER: {n} heißt fertig, aber es fehlt etwas")
        urteile.append("fertig" if offen else "unvollständig")
    return urteile


def platzmangel():
    if not ROOT:
        print("ok: Platz geht unterwegs aus: übersprungen, braucht root")
        return
    if os.environ.get("OHNE_RESSOURCEN") != "ja":      # Sonst gelten Quoten für root nicht
        ende = subprocess.run(["setpriv", "--bounding-set", "-sys_resource", "--inh-caps", "-sys_resource", sys.executable, __file__, "platzmangel"], check=False, env={**os.environ, "OHNE_RESSOURCEN": "ja"})
        sys.exit(ende.returncode)
    lw = laufwerk("lw")
    if not lw:
        print("ok: Platz geht unterwegs aus: übersprungen, hier lässt sich kein Laufwerk einhängen")
        return
    archiv()
    q = f"{T}/platte"
    for n in "abc":
        schreibe(f"{q}/D/{n}", n * 300000)
    os.setxattr(f"{q}/D/a", "system.posix_acl_access", LISTE_OFFEN)
    os.chown(schreibe(f"{q}/H/Unter Ordner/eins", "eins"), 55556, 55557)
    os.chmod(f"{q}/H/Unter Ordner/eins", 0o604)
    os.link(f"{q}/H/Unter Ordner/eins", f"{q}/H/hart")
    os.symlink("/nirgends", f"{q}/H/verweis")
    os.setxattr(schreibe(f"{q}/H/farbig", "f" * 200000), "user.farbe", b"rot")
    os.chmod(f"{q}/H/Unter Ordner", 0o2750)
    os.utime(f"{q}/H/Unter Ordner", (1400000000, 1400000000))
    schreibe(f"{q}/F/f", "f" * 300000)
    soll_ = {o: abbild(f"{q}/{o}") for o in "DHF"}
    # Was hier mit Absicht anders ankommt: Nummern, die es hier nicht gibt
    soll_["D"]["a"][5]["system.posix_acl_access"] = LISTE_DANACH
    for n in "hart", "Unter Ordner/eins":
        soll_["H"][n] = (soll_["H"][n][0], 1234, 1235, *soll_["H"][n][3:])
    s = {o: sichern(o, f"{q}/{o}") for o in "DHF"}
    ganz = [teil(s[o], o, f"{q}/{o}") for o in "DHF"]
    halb = [*ganz[:2], teil(sichern("F", f"{q}/F", mehr=["unvollstaendig"], zeit="2026-02-01 10:00:00"), "F", f"{q}/F")]
    try:
        jeder_schritt(lw, ganz, halb, soll_)
    finally:
        ab(lw)
    unterwegs(ganz, soll_)


def jeder_schritt(lw, ganz, halb, soll_):
    """Ab dem n-ten Schreiben geht nichts mehr, auch nicht in der Fehlerbehandlung, oder nur dieses eine Mal. Danach fällt der Strom aus: Geprüft wird eine Kopie des
    Laufwerks, wie sie in diesem Augenblick ist. restic antwortet dabei aus dem Gedächtnis, sonst dauerte das Stunden"""
    echt = rechner.Restic
    wissen = {}
    with open(f"{T}/kopie", "w", encoding="utf-8") as f:
        f.write('#!/bin/bash\nwhile [ "$1" != --target ]; do [[ $1 != *:/* ]] || von=${1#*:}; shift; done\ncp -a "$von/." "$2/"\n')
    os.chmod(f"{T}/kopie", 0o755)

    class Gedaechtnis(echt):
        def __init__(self):
            super().__init__()
            self.vorn = [f"{T}/kopie"]

        def merke(self, was, *a):
            if (was, str(a)) not in wissen:
                e = getattr(echt(), was)(*a)
                wissen[was, str(a)] = json.dumps(list(e)) if was in ("knoten", "eintraege") else json.dumps(e)
            return json.loads(wissen[was, str(a)])

        def staende(self):
            return self.merke("staende")

        def knoten(self, *a):
            return self.merke("knoten", *a)

        def eintraege(self, *a):
            return self.merke("eintraege", *a)

        def ohne_sonderangaben(self):
            return []

        def gesperrt(self):
            return contextlib.nullcontext()
    zahl, grenze, dauernd, bilder, nummer, auftrag = 0, 0, True, None, 28, ganz
    os.makedirs(f"{T}/strom")

    def schritt():
        nonlocal zahl
        zahl += 1
        if bilder is not None:
            bilder.append(strom_weg())
        return bool(grenze) and (zahl >= grenze if dauernd else zahl == grenze)

    def strom_weg():
        shutil.copyfile(f"{T}/lw.img", f"{T}/strom.img")
        subprocess.run(["mount", "-o", "loop", f"{T}/strom.img", f"{T}/strom"], check=True)
        try:
            return gilt_als(f"{T}/strom", soll_)
        finally:
            ab(f"{T}/strom")
    alt = {n: getattr(os, n) for n in ("mkdir", "open", "chown", "fchown", "chmod", "fchmod", "setxattr", "utime", "fsync", "fdopen")}

    def stoerbar(n):
        def f(*a, **k):
            if (n != "open" or a[1] & os.O_CREAT) and schritt():
                raise OSError(nummer, "kein Platz")
            return alt[n](*a, **k)
        return f

    class Datei:      # was erst beim Hinausschreiben auffällt
        def __init__(self, f):
            self.f = f

        def __getattr__(self, n):
            return getattr(self.f, n)

        def __enter__(self):
            return self

        def __exit__(self, *_):
            self.f.close()

        def flush(self):
            if schritt():
                self.f.write("halb")
                self.f.flush()
                raise OSError(nummer, "kein Platz")
            self.f.flush()
    libc = rechner.dateien.LIBC

    class Libc:
        def __getattr__(self, n):
            def f(*a):
                if n in ("renameat2", "syncfs") and schritt():
                    ctypes.set_errno(nummer)
                    return -1
                return getattr(libc, n)(*a)
            return f

    def lauf():
        nonlocal zahl
        zahl = 0
        for n in os.listdir(lw):
            if n != "lost+found":
                shutil.rmtree(f"{lw}/{n}")
        subprocess.run(["sync", "-f", lw], check=True)
        v = Verwalter()
        v.b = ICH
        v.dienst = lambda auftrag_, ordner: dienst(v, auftrag_, ordner)
        aus = None
        for n in alt:
            setattr(os, n, (lambda *a, **k: Datei(alt["fdopen"](*a, **k))) if n == "fdopen" else stoerbar(n))
        rechner.open, rechner.dateien.LIBC = lambda d, *a, **k: Datei(open(d, *a, **k)) if isinstance(d, int) else open(d, *a, **k), Libc()      # pylint: disable=consider-using-with
        try:
            aus = v.los(auftrag, lw)
        except (rechner.Problem, OSError) as x:
            aus = rechner.dateien.fehlertext(x)
        finally:
            for n, f in alt.items():
                setattr(os, n, f)
            del rechner.open
            rechner.dateien.LIBC = libc
        return aus

    def dienst(_, auftrag_, ordner):
        rechner.ZIEL, aus = ordner, []
        rechner.holen(Gedaechtnis(), json.loads(json.dumps(auftrag_)), aus.append)
        return aus[-1]
    rechner.kann_alles, kann = lambda fd: True, rechner.kann_alles
    try:
        for auftrag, wie, heisst in (ganz, "rechte", "fertig"), (halb, "halb", "unvollständig"):
            art = "vollständige Sicherungen" if auftrag is ganz else "eine war schon selbst unvollständig"
            grenze, bilder = 0, None
            aus = lauf()
            soll(f"{art}, ohne Störung: alles kommt an", (aus["wie"], aus["gespeichert"], gilt_als(lw, soll_), strom_weg()), (wie, True, [heisst], [heisst]))
            anzahl, bilder = zahl, []
            lauf()
            soll(f"  Strom weg vor jedem der {anzahl} Schreibschritte: erst nichts, dann abgebrochen, dann abgeschlossen", (len(bilder), [b for i, b in enumerate(bilder) if not i or b != bilder[i - 1]]),
                 (anzahl, [[], ["abgebrochen"], [heisst]] if bilder[-1] == [heisst] else [[], ["abgebrochen"]]))
            bilder, schlecht, gesehen = None, [], set()
            for dauernd, nummer in ((True, 28), (False, 28), (True, 122), (False, 5)) if auftrag is ganz else ((True, 28), (False, 28)):      # Platz, Quote erreicht, Lesefehler. Nachgestellt
                for grenze in range(1, anzahl + 1):
                    aus = lauf()
                    jetzt, danach = gilt_als(lw, soll_), strom_weg()
                    if grund := stimmt(aus, jetzt, danach, heisst, {28: "kein Platz mehr frei", 122: "Obergrenze", 5: "nicht richtig lesen"}[nummer], gesehen):
                        schlecht.append((grund, grenze, dauernd, nummer, jetzt, danach, aus if isinstance(aus, str) else (aus["wie"], aus["gespeichert"], aus["ort"], rechner.schluss(aus))))
            soll("  ein Fehler ab jedem dieser Schritte oder nur bei einem: Ergebnis, Meldung und Platte sagen dasselbe, auch nach Stromausfall", schlecht[:5], [])
            dauernd, grenze, je = False, anzahl, []
            for nummer in 28, 5:
                je.append(lauf()["gespeichert"])
            soll("  letztes Speichern scheitert einmal: Bei Platzmangel gilt, was syncfs sagt, nach einem Schreibfehler beweist er nichts", je, [True, False])
            soll("  dabei kam alles vor: der erste Ordner ganz und ein späterer nicht, abgebrochen, abgeschlossen mit Lücke, nicht bestätigt, unvollständige Liste",
                 {"erst ganz, dann nicht", "abgebrochen", "Lücke", "nicht bestätigt", "Liste"} - gesehen, set())
    finally:
        rechner.kann_alles = kann


def stimmt(aus, jetzt, danach, heisst, grund, gesehen):
    """Sagen Ergebnis, Meldung und Platte dasselbe? Gibt den Widerspruch zurück"""
    if isinstance(aus, str):
        gesehen.add("abgebrochen" if jetzt else "gar nichts")
        return "nur ein Abbruch darf ohne Ergebnis enden" if jetzt not in ([], ["abgebrochen"]) or danach not in ([], ["abgebrochen"]) else \
            "der Rest wird nicht genannt" if ("(unfertig) und" in aus) != bool(jetzt) else "" if grund in aus else "der Grund fehlt"
    text = rechner.schluss(aus) + "\n".join("\n".join(rechner.maengel_text(e)) for e in aus["teile"])
    je = [e["ganz"] for e in aus["teile"]]
    abgebrochen = jetzt == ["abgebrochen"]
    gesehen |= {n for n, b in (("erst ganz, dann nicht", je[0] and not all(je)), ("abgebrochen", abgebrochen), ("Lücke", not abgebrochen and not all(je)), ("nicht bestätigt", not aus["gespeichert"]),
                               ("Liste", "Liste davon ist unvollständig" in text)) if b}
    if not os.path.isdir(aus["ort"]):
        return "den genannten Ordner gibt es nicht"
    if (aus["wie"] == "teil") == all(je) or all(je) and jetzt != [heisst] or not all(je) and "fertig" in jetzt:
        return "Ergebnis und Name passen nicht"
    if abgebrochen != ("Was schon ankam" in text) or rechner.fertig(aus) and "⚠️" in text:
        return "Meldung und Name passen nicht"
    if aus["gespeichert"] == ("nicht bestätigt" in text) or danach != jetzt and (abgebrochen and danach or not abgebrochen and (aus["gespeichert"] or danach != ["abgebrochen"])):
        return "dauerhaft gespeichert ist etwas anderes, als gemeldet wurde"
    if not all(je) and grund not in text:
        return "der Grund fehlt"
    if "Alle stehen in der Datei" in text:
        if not os.path.exists(aus["ort"] + "/Nicht übernommene Zugriffsrechte.txt"):
            return "die Liste der Zugriffsrechte gibt es nicht"
        with open(aus["ort"] + "/Nicht übernommene Zugriffsrechte.txt", encoding="utf-8") as f:
            if not f.read().endswith("/D/a: Benutzer 55555, r--\n"):
                return "die Liste der Zugriffsrechte ist nicht vollständig"
    return ""


def unterwegs(auftrag, soll_):
    """Echte kleine Laufwerke, echtes restic. Die Prüfung am Anfang besteht, dann belegt ein anderes Programm den Rest"""
    def quote(ort, mehr):
        geraet = subprocess.run(["findmnt", "-no", "SOURCE", ort], check=True, capture_output=True, text=True).stdout.strip()
        q = struct.pack("<8QI4x", mehr, mehr, 0, 0, 0, 0, 0, 0, 5)      # Grenzen in KB, gültig sind Platz und Grenzen
        return ctypes.CDLL(None, use_errno=True).quotactl(ctypes.c_int(0x800008 << 8 & 0xffffffff).value, geraet.encode(), 1234, q)
    arten = {"Platz": ([], f'cat /dev/zero > "{T}/{{0}}/ballast" 2>/dev/null; dd if=/dev/zero of="{T}/{{0}}/ballast" bs=512 oflag=append conv=notrunc 2>/dev/null', "kein Platz mehr frei"),
             "Dateien": (["-N", "304"], f'mkdir "{T}/{{0}}/ballast" 2>/dev/null; for i in {{{{1..400}}}}; do : > "{T}/{{0}}/ballast/$i" || break; done 2>/dev/null', "keine weiteren Dateien"),
             "Quote": (["-O", "quota"], "", "Obergrenze")}
    falle()
    echt = rechner.teil_holen
    for art, (mkfs, fuellen, grund) in arten.items():
        for wann in ("nach der Prüfung", "vor dem zweiten Ordner", "nach dem Holen", "vor dem Zettel") if art != "Quote" else ("beim Übergeben an den Benutzer",):
            name = f"u{art}{wann}".replace(" ", "")
            ort = laufwerk(name, *mkfs, opt="loop,usrquota" if art == "Quote" else "loop")
            if ort and art == "Quote" and quote(ort, 8):
                ab(ort)
                ort = None
            if not ort:
                print(f"ok: {art} auf einem echten Laufwerk: übersprungen, geht hier nicht")
                continue
            los = fuellen.format(name)
            v = Verwalter()
            v.b = ICH
            if art != "Quote":
                zaehlen, dienst = rechner.zaehlen, v.dienst

                def gezaehlt(*a, z=zaehlen, los=los, wann=wann):
                    e = z(*a)
                    if rechner.teil_holen is echt and wann in ("nach der Prüfung", "vor dem zweiten Ordner"):
                        def spaet(*b):
                            if b[2]["ordner"] == ("D" if wann == "nach der Prüfung" else "H"):
                                subprocess.run(["bash", "-c", los], check=False)
                            return echt(*b)
                        rechner.teil_holen = spaet
                    return e

                def voll(*a, d=dienst, los=los, wann=wann):
                    e = d(*a)
                    if wann == "vor dem Zettel":
                        subprocess.run(["bash", "-c", los], check=False)
                    return e
                rechner.zaehlen, v.dienst = gezaehlt, voll
                os.environ["SABOTAGE"] = los if wann == "nach dem Holen" else ""
            try:
                aus = v.los(auftrag, ort)
                text = rechner.schluss(aus) + "\n".join(rechner.maengel_text(e)[0] for e in aus["teile"] if rechner.maengel_text(e))
            except (rechner.Problem, OSError) as x:
                aus, text = None, rechner.dateien.fehlertext(x)
            finally:
                if art != "Quote":
                    rechner.zaehlen, rechner.teil_holen = zaehlen, echt
                os.environ.pop("SABOTAGE", None)
            try:
                heisst = gilt_als(ort, soll_)
                # Manches geht auch mit voller Platte noch. Dann muss aber wirklich alles da sein
                fertig = heisst == ["fertig"]
                if wann == "vor dem zweiten Ordner":
                    o = next(f"{ort}/{n}" for n in os.listdir(ort) if n.startswith("Restwell"))
                    soll(f"{art} geht beim zweiten Ordner aus: der erste ist trotzdem ganz da", ([e["ganz"] for e in aus["teile"]][:2], abbild(f"{o}/D") == soll_["D"]), ([True, False], True))
                soll(f"{art} geht aus, {wann}: {'es ging trotzdem' if fertig else 'nicht fertig, mit Grund'}", (bool(aus) and aus["wie"] != "teil") == fertig and (fertig or grund in text) or text)
            finally:
                ab(ort)
    # Genau beim Schreiben des Ergebnisses ist nichts mehr frei, kein Byte. Alles Zurückgeholte liegt dann schon da und darf nicht leiden
    for was, kaputt in ("alles angekommen", ""), ("dabei fehlt schon etwas", "[ ! -e b ] || rm b"):
        name = "ergebnis" + str(len(kaputt))
        ort = laufwerk(name)
        v, schreiben, kam = Verwalter(), rechner.Verwalter._zettel, []      # pylint: disable=protected-access
        v.b = ICH

        def knapp(neu, text, los=arten["Platz"][1].format(name), ort=ort, v=v, kam=kam):
            subprocess.run(["bash", "-c", los], check=False)
            kam.append((os.statvfs(ort).f_bavail, text.split("\n")[3][:2]))
            schreiben(v, neu, text)
        v._zettel, os.environ["SABOTAGE"] = knapp, kaputt      # pylint: disable=protected-access
        try:
            aus = v.los(auftrag, ort)
            text = rechner.schluss(aus)
        except (rechner.Problem, OSError) as x:
            aus, text = None, rechner.dateien.fehlertext(x)
        finally:
            os.environ.pop("SABOTAGE")
        try:
            da = [n for n in os.listdir(ort) if n not in ("lost+found", "ballast")]
            o = f"{ort}/{da[0]}"
            soll(f"Platz geht genau beim Speichern des Ergebnisses aus, {was}: nichts frei, der Ordner bleibt unfertig", ([k[0] for k in kam], da), ([0], ["Restwell Probe (unfertig)"]))
            q_, erwartet = f"{T}/platte", {n: dict(soll_[n]) for n in "DHF"}
            if kaputt:
                del erwartet["D"]["b"]
            jetzt = {n: abbild(f"{o}/{n}") for n in "DHF"}
            if kaputt:      # Der Ordner selbst bekam beim Löschen ein neues Datum
                del jetzt["D"]["."], erwartet["D"]["."]
            soll("  jede zurückgeholte Datei ist unversehrt", jetzt, erwartet)
            soll("  kein halbes Ergebnis auf der Platte", [n for n in os.listdir(o) if n not in ("D", "H", "F", "Nicht übernommene Zugriffsrechte.txt")], [])
            soll("  die Meldung nennt Grund und Ordner", ("kein Platz mehr frei" in text, "(unfertig)" in text), (True, True))
            soll("  und behauptet nicht, es sei fertig", ("Fertig." in text, aus and (aus["wie"], [e["ganz"] for e in aus["teile"]], [m for e in aus["teile"] for m in e["maengel"]])),
                 (False, ("teil", [False, True, True], [f"{q_}/D/b: fehlt"]) if kaputt else None))
        finally:
            ab(ort)
    soll("Archiv: keine Sperre übrig", os.listdir(f"{T}/archiv/locks"), [])
    # Schon das Ausprobieren des Ziels schreibt etwas. Auch da muss der Grund stimmen, und es bleibt nichts liegen
    ort = laufwerk("probe", "-N", "16")
    try:
        for i in range(40):
            try:
                open(f"{ort}/{i}", "x", encoding="utf-8").close()
            except OSError:
                break
        for frei in range(3):      # Kein einziger Eintrag frei, einer, zwei
            if frei:
                os.unlink(f"{ort}/{frei - 1}")
            da = os.listdir(ort)
            lehnt_ab(f"Ziel prüfen, nur noch {frei} Dateien möglich: mit dem richtigen Grund", lambda: rechner.ordner_pruefen(ort, ""), "keine weiteren Dateien")
            soll("  und nichts bleibt liegen", os.listdir(ort), da)
    finally:
        ab(ort)
    echt = os.setxattr
    try:
        def obergrenze(*_, **__):
            raise OSError(122, "x")
        os.setxattr = obergrenze
        lehnt_ab("Ziel prüfen, Obergrenze erreicht (nachgestellt)", lambda: rechner.ordner_pruefen(neuer_ort("obergrenze"), ""), "Obergrenze")
    finally:
        os.setxattr = echt
    with open(f"{T}/bin/restic", "w", encoding="utf-8") as f:
        f.write(f'#!/bin/bash\nif [[ "$*" == *"--retry-lock"*snapshots* ]]; then echo "unable to create lock in backend: no space left on device" >&2; exit 1; fi\nexec "{ECHT}" "$@"\n')
    lehnt_ab("Platte mit dem Archiv voll: gar nicht erst anfangen, mit dem richtigen Grund", lambda: hol(auftrag, "ohnesperre"), "Platte mit dem Archiv ist kein Platz")
    soll("  und nichts angelegt", os.listdir(f"{T}/ohnesperre"), [])


# --- Anlegen und abschließen -----------------------------------------------------------------------------------
def abschluss():
    archiv()
    if not ROOT:
        rechner.kann_alles = lambda fd: True
    q = f"{T}/platte/D"
    schreibe(f"{q}/a", "1234")
    s, wohin = sichern("D", q), neuer_ort("wohin")
    falle()
    v = Verwalter()
    namen = []
    v.davor = lambda: namen.append((os.listdir(wohin), stat.S_IMODE(os.stat(rechner.ZIEL).st_mode)))
    f = v.los([teil(s, "D", q)], wohin)
    soll("bis alles geprüft ist, heißt es unfertig und ist verschlossen", namen, [(["Restwell Probe (unfertig)"], 0o700)])
    soll("danach nicht mehr", (f["wie"], os.listdir(wohin)), ("ganz", ["Restwell Probe"]))
    with open(f"{wohin}/Restwell Probe/Was hier liegt.txt", encoding="utf-8") as d:
        soll("Zettel liegt bei", "✅ D" in d.read())
    vorher = os.stat(f"{wohin}/Restwell Probe/D/a")
    f = v.los([teil(s, "D", q)], wohin)
    soll("noch einmal: neuer Ordner, der erste bleibt unberührt", (sorted(os.listdir(wohin)), os.stat(f"{wohin}/Restwell Probe/D/a").st_ctime_ns == vorher.st_ctime_ns), (["Restwell Probe", "Restwell Probe (2)"], True))
    os.environ["SABOTAGE"] = "rm a"
    f = v.los([teil(s, "D", q)], wohin, "Kaputt")
    del os.environ["SABOTAGE"]
    soll("etwas fehlt: steht im Namen und auf dem Zettel", (f["wie"], os.path.basename(f["ort"])), ("teil", "Kaputt (unvollständig)"))
    with open(f"{f['ort']}/Was hier liegt.txt", encoding="utf-8") as d:
        soll("  mit der Datei", f"{q}/a: fehlt" in d.read())

    # Was schon beim Einsammeln fehlte, steht im Ergebnis
    sy = f"{T}/system/fertig"
    schreibe(f"{sy}/stand")
    schreibe(f"{sy}/luecken", "/srv/x\nPaket meinprogramm\n")
    schreibe(f"{sy}/unstimmig", "")
    f = v.los([teil(sichern("system", sy), "System", sy), teil(s, "D", q)], wohin, "System")
    with open(f"{f['ort']}/Was hier liegt.txt", encoding="utf-8") as d:
        zettel = d.read()
    soll("Lücken im Systemteil: genannt, mit Paketen, und nirgends fertig", (f["wie"], f["teile"][0]["vorher"], f["teile"][1]["vorher"], "  Paket meinprogramm" in zettel, "beim Hersteller" in zettel, "änderte sich" in zettel),
         ("halb", {"luecken": ["/srv/x", "Paket meinprogramm"]}, {}, True, True, False))
    for wie in "unvollstaendig", "unbestaetigt":
        h = sichern("D", q, mehr=[wie], zeit="2026-02-01 10:00:00")
        f = v.los([teil(s, "D", q), teil(h, "H", q)], wohin, f"Halb {wie}")
        with open(f"{f['ort']}/Was hier liegt.txt", encoding="utf-8") as d:
            zettel = d.read()
        soll(f"Sicherung selbst {wie}: alles kam an, aber es heißt nirgends fertig", (f["wie"], [e["ganz"] for e in f["teile"]], os.path.basename(f["ort"]), "Alles ist da" in zettel + rechner.schluss(f),
             "schon unvollständig" in zettel, "schon unvollständig" in rechner.schluss(f), "✅ D" in zettel, "✅ H" in zettel), ("halb", [True, True], f"Halb {wie} (unvollständig)", False, True, True, True, False))

    def weg():
        raise rechner.Abbruch
    v.davor = weg
    with contextlib.suppress(rechner.Abbruch):
        v.los([teil(s, "D", q)], wohin, "Ab")
    soll("Abbruch, bevor etwas ankam: kein leerer Rest", [n for n in os.listdir(wohin) if n.startswith("Ab")], [])

    def mitten():
        schreibe(f"{rechner.ZIEL}/D/halb")
        raise rechner.Abbruch
    v.davor = mitten
    with contextlib.suppress(rechner.Abbruch):
        v.los([teil(s, "D", q)], wohin, "Ab")
    soll("Abbruch mittendrin: bleibt als unfertig liegen, mit Hinweis", ([n for n in os.listdir(wohin) if n.startswith("Ab")], "sudo rm -r" in v.gesagt[-1]["fehler"]), (["Ab (unfertig)"], True))
    v.davor = lambda: None
    # systemd beendet erst alle im Dienst gemeinsam. Ist das Hauptprogramm vor restic weg, kommt ein zweites Signal, und die Sperre bliebe im Archiv
    with open(f"{T}/bin/restic", "w", encoding="utf-8") as d:
        d.write(f"""#!/bin/bash
if [[ " $* " != *" restore "* || " $* " == *" --help "* ]]; then exec "{ECHT}" "$@"; fi
trap 'echo raeume auf >&2; sleep 1; echo noch >&2; touch "{T}/aufgeraeumt"; exit 130' INT; touch "{T}/laeuft"; while :; do sleep .05; done
""")
    ort = neuer_ort("signal")
    o = os.stat(ort)
    p = subprocess.Popen([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import rechner; rechner.ZIEL = sys.argv[2]; sys.exit(rechner.arbeiten([]))",
                          os.path.dirname(rechner.__file__), ort], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, start_new_session=True)
    p.stdin.write(json.dumps({"was": "holen", "ordner": [o.st_dev, o.st_ino], "teile": [teil(s, "D", q)], "uid": os.getuid(), "gid": os.getgid()}).encode() + b"\n")
    p.stdin.flush()
    for _ in range(400):
        if os.path.exists(f"{T}/laeuft") or p.poll() is not None:
            break
        time.sleep(.05)
    os.killpg(p.pid, signal.SIGINT)
    p.wait()
    soll("beim Abbrechen wird gewartet, bis restic seine Sperre weggeräumt hat", os.path.exists(f"{T}/aufgeraeumt"))
    for was, t, name in (("Ordner nach außen", teil(s, "../weg", q), "x"), ("Name nach außen", teil(s, "D", q), "../x"), ("Kennung", teil("--help", "D", q), "x"), ("Pfad", teil(s, "D", "-x"), "x")):
        lehnt_ab(f"unsinniger Auftrag: {was}", lambda t=t, name=name: v.los([t], wohin, name), "unlesbar")
    lehnt_ab("zweimal derselbe Ordner", lambda: v.los([teil(s, "D", q)] * 2, wohin), "unlesbar")


# --- Die Sperre im Archiv -----------------------------------------------------------------------------------
SPERRE_ATTRAPPE = """#!/bin/bash
# Hält eine Sperre wie restic. ART sagt, was dabei schiefgeht
S="$T/locks"; ich="$S/$BASHPID"
case " $* " in
  *" list locks "*) if [ "$ART" = tot ]; then exec sleep 100; fi; ls "$S" ;;
  *" cat lock "*) printf '{"hostname":"%s","pid":%s}' "$(uname -n)" "${@: -1}" ;;
  *) echo "$BASHPID" > "$T/pid"
    case "$ART" in
      laut) : > "$ich"; head -c 2000000 /dev/zero | tr '\\0' x >&2; printf '%05000d\\n' 0; rm "$ich" ;;
      laut-gescheitert) head -c 2000000 /dev/zero | tr '\\0' x >&2; echo "no space left" >&2; exit 1 ;;
      nie) exec sleep 100 ;;
      haengt) trap 'echo INT >> "$T/signale"; rm "$ich"; exit 130' INT; trap 'echo TERM >> "$T/signale"' TERM; : > "$ich"; while :; do sleep .05; done ;;
      taub) trap 'echo INT >> "$T/signale"' INT; trap 'echo TERM >> "$T/signale"' TERM; : > "$ich"; while :; do sleep .05; done ;;
    esac ;;
esac
"""
HALTEN = """import json, signal, sys
sys.path.insert(0, sys.argv[1])
import rechner
rechner.FRIST_SPERREN, rechner.FRIST_LOESEN, rechner.FRIST_ENDE = json.loads(sys.argv[2])
rechner.bei_abbruch(signal.SIGTERM, signal.SIGINT)
r = rechner.Restic()
try:
    with r.gesperrt():
        print("hab", flush=True)
        sys.stdin.read()
    print(r.hinweis)
except rechner.Problem as x:
    print(x)
except rechner.Abbruch:
    sys.exit(130)
"""


def sperre():
    """Was mit dem restic schiefgehen kann, das nebenher die Sperre hält"""
    os.makedirs(f"{T}/falsch")
    with open(f"{T}/falsch/restic", "w", encoding="utf-8") as f:
        f.write(SPERRE_ATTRAPPE)
    os.chmod(f"{T}/falsch/restic", 0o755)

    def halten(art, fristen=(2, 1, 1), abbrechen=False):
        """(Ausgabe, Rückgabewert, übrige Sperren, Signale, läuft restic noch?), ohne eingeschobenes restic mit dem echten"""
        ort = f"{T}/s{art}{abbrechen}"
        os.makedirs(f"{ort}/locks")
        um = {**os.environ, **({"T": ort, "ART": art, "PATH": f"{T}/falsch:" + os.environ["PATH"]} if art != "echt" else {})}
        p = subprocess.Popen([sys.executable, "-c", HALTEN, os.path.dirname(rechner.__file__), json.dumps(fristen)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=um, start_new_session=True)
        try:
            if abbrechen:
                p.stdout.readline()
                os.killpg(p.pid, signal.SIGINT)
            aus = p.communicate("", timeout=40)[0]
        except subprocess.TimeoutExpired:
            aus = "hängt"
        laeuft = os.path.exists(f"{ort}/pid") and os.path.exists("/proc/" + open(f"{ort}/pid", encoding="utf-8").read().strip())      # pylint: disable=consider-using-with
        with contextlib.suppress(ProcessLookupError):
            os.killpg(p.pid, signal.SIGKILL)
        p.communicate()
        signale = open(f"{ort}/signale", encoding="utf-8").read().split() if os.path.exists(f"{ort}/signale") else []      # pylint: disable=consider-using-with
        return aus, p.returncode, len(os.listdir(f"{ort}/locks" if art != "echt" else f"{T}/archiv/locks")), signale, laeuft
    soll("restic schreibt 2 MB Fehlertext, während es die Sperre hält: geht zu Ende", halten("laut", (20, 15, 5)), ("hab\n\n", 0, 0, [], False))
    aus = halten("laut-gescheitert", (20, 15, 5))
    soll("  und wenn es danach scheitert: der Grund steht am Ende", ("kein Platz mehr frei" in aus[0], len(aus[0]) < 2000, aus[1:]), (True, True, (0, 0, [], False)))
    for art in "tot", "nie":
        aus = halten(art)
        soll(f"Archiv antwortet beim Sperren nicht ({art}): nach der Frist Schluss, mit Grund", ("Verbindung zum Archiv ist abgebrochen" in aus[0] and "nichts zurückgeholt" in aus[0], aus[1:]), (True, (0, 0, [], False)))
    for art, liegt, signale in ("haengt", 0, ["INT"]), ("taub", 1, ["INT", "TERM"]):
        aus = halten(art)
        soll(f"Archiv antwortet beim Lösen nicht ({art}): erst bitten, zuletzt hart, mit Hinweis", (aus[0][:4], "Sperren im Archiv ließen sich nicht entfernen" in aus[0], aus[1:]), ("hab\n", True, (0, liegt, signale, False)))
    archiv()
    s = sichern("D", os.path.dirname(schreibe(f"{T}/platte/D/a")))
    soll("echtes restic: nach einem Abbruch keine Sperre übrig", halten("echt", (900, 120, 10), abbrechen=True)[1:3], (130, 0))
    # Der Hinweis kommt beim Benutzer an, und das Ergebnis bleibt
    v, ort = Verwalter(), neuer_ort("hinweis")
    dienst = v.dienst
    v.dienst = lambda *a: {**dienst(*a), "hinweis": "Achtung, Sperre"}
    kann, rechner.kann_alles = rechner.kann_alles, lambda fd: True
    try:
        aus = v.los([teil(s, "D", f"{T}/platte/D")], ort)
    finally:
        rechner.kann_alles = kann
    soll("  Hinweis und Ergebnis stehen beide da", (aus["wie"], "Achtung, Sperre" in rechner.schluss(aus), aus["ort"] in rechner.schluss(aus)), ("ganz", True, True))
    gestartet, echt = [], subprocess.Popen

    def start(a, *x, **y):
        if a[0] == "systemctl":
            return echt(["false"], *x, **y)
        gestartet.append(a)
        raise OSError("x")
    subprocess.Popen = start
    try:
        rechner.Verwalter(pwd.getpwuid(os.getuid()).pw_name, "", ["x"], []).dienst({"was": "liste"})
    except OSError:
        pass
    finally:
        subprocess.Popen = echt
    soll("  der Dienst wird mit dem Signal angehalten, auf das jedes restic aufräumt", [a[a.index("KillSignal=SIGINT") - 1] for a in gestartet if "KillSignal=SIGINT" in a], ["-p"])


# --- Abbruch in jedem Augenblick -------------------------------------------------------------------------------
RESTIC_ATTRAPPE = """#!/bin/bash
# Sperrt wie restic und räumt die Sperre beim Abbruch weg, außer jemand würgt es dabei ab
S="$T/locks"; ich="$S/$BASHPID"
case " $* " in
  *" list locks "*) ls "$S" ;;
  *" cat lock "*) printf '{"hostname":"%s","pid":%s}' "$(uname -n)" "${@: -1}" ;;
  *" --help "*) echo "--exclude-xattr" ;;
  *" --no-lock snapshots "*) cat "$T/antwort-staende" ;;
  *" ls "*) cat "$T/antwort-ls" ;;
  *" find "*) cat "$T/antwort-find" ;;
  *" snapshots "*) trap 'rm -f "$ich"; exit 130' INT; : > "$ich"; printf '%05000d\\n' 0 | sed ''; rm -f "$ich" ;;      # nicht cat: Das von Ubuntu 26.04 vergrößert die volle Pipe und wartet nicht
  *" restore "*) trap 'echo raeume >&2; sleep .1; echo auf >&2; rm "$ich"; exit 130' INT; : > "$ich"
    while [ "$1" != --target ]; do shift; done; cp -a "$T/platte/D/." "$2/"; for _ in {1..6}; do sleep .05; done; rm "$ich" ;;
esac
"""
DIENST_ATTRAPPE = {"systemd-run": """#!/bin/bash
# Den Dienst gibt es erst nach einem Augenblick. Ein Anhalten davor trifft ihn nicht
sleep .2; trap 'rm "$T/dienst"; exit 1' TERM; echo $$ > "$T/dienst"; read -r z || { rm "$T/dienst"; exit 1; }
for _ in {1..1200}; do sleep .05; done; rm "$T/dienst"
""", "systemctl": """#!/bin/bash
[ "$1" = stop ] && [ -s "$T/dienst" ] && kill "$(cat "$T/dienst")" && while [ -e "$T/dienst" ]; do sleep .02; done
exit 3
"""}


def im_augenblick(was, stelle):
    """Läuft in einem eigenen Programm. Bei der genannten Zeile kommt der Abbruch, bei allen im Dienst zugleich wie von systemd. Ohne Stelle: nennt alle Zeilen, die vorkommen"""
    gesehen, pid = {}, os.getpid()

    def spur(rahmen, art, _):
        datei = os.path.basename(rahmen.f_code.co_filename)
        if os.getpid() != pid or rahmen.f_code.co_name in ("ende", "_merken") or datei not in ("rechner.py", "subprocess.py", "contextlib.py"):
            return None
        if art == "line":
            z = f"{datei}:{rahmen.f_code.co_name}:{rahmen.f_lineno}"
            if datei != "rechner.py":      # dieselbe Zeile zählt für jedes gestartete Programm neu
                r, weg = rahmen, ""
                while os.path.basename(r.f_code.co_filename) != "rechner.py" and r.f_back:
                    weg = ":__del__:" if r.f_code.co_name == "__del__" else weg
                    r = r.f_back
                z += f":{r.f_code.co_name}{weg}"
                if r.f_code.co_name not in ("holen", "teil_holen", "gesperrt", "dienst") and not weg and not os.environ.get("ALLE_STELLEN"):
                    return None      # Der Ablauf darin ist immer derselbe
            if z not in gesehen:
                gesehen[z] = True
                if z == stelle:
                    sys.settrace(None)
                    with open(f"{os.environ['T']}/getroffen", "w", encoding="utf-8"):
                        pass
                    os.killpg(0, signal.SIGINT)
        return spur
    rc = 0
    if was == "holen":
        arbeiten = rechner.holen

        def verfolgt(*a):
            sys.settrace(spur)
            try:
                return arbeiten(*a)
            finally:
                sys.settrace(None)
        rechner.holen, rechner.ZIEL = verfolgt, f"{os.environ['T']}/ziel"
        rc = rechner.arbeiten([])
    else:
        rechner.bei_abbruch(signal.SIGTERM, signal.SIGINT, signal.SIGHUP)
        v = rechner.Verwalter(pwd.getpwuid(os.getuid()).pw_name, "", ["x"], [])
        signal.signal(signal.SIGALRM, lambda *_: os.killpg(0, signal.SIGINT))
        signal.alarm(1)      # Der Dienst liefe sonst weiter. An Stellen, die erst beim Aufräumen kommen, ist die genannte dann ein zweiter Abbruch
        sys.settrace(spur)
        try:
            v.dienst({"was": "liste"})
        except (rechner.Abbruch, rechner.Problem):
            rc = 130
        finally:
            sys.settrace(None)
    if not stelle:
        with open(f"{os.environ['T']}/stellen", "w", encoding="utf-8") as f:
            f.write("\n".join(gesehen))
    sys.exit(rc)


def abbruchstellen():
    os.makedirs(f"{T}/vorlage/bin")
    for n, x in {"restic": RESTIC_ATTRAPPE, **DIENST_ATTRAPPE}.items():
        with open(f"{T}/vorlage/bin/{n}", "w", encoding="utf-8") as f:
            f.write(x)
        os.chmod(f"{T}/vorlage/bin/{n}", 0o755)
    archiv()
    q = f"{T}/platte/D"
    schreibe(f"{q}/a", "1234")
    s = sichern("D", q)
    for n, a in ("staende", ("snapshots", "--json")), ("ls", ("ls", "--json", "--recursive", s, q)), ("find", ("find", "--json", "-s", s, q, f"{q}/**")):
        with open(f"{T}/vorlage/antwort-{n}", "w", encoding="utf-8") as f:
            f.write(restic("--no-lock", *a))

    def zustand():
        return [signal.getsignal(x) for x in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)], signal.pthread_sigmask(signal.SIG_BLOCK, ()), len(os.listdir("/proc/self/fd"))

    def scheitert(wort, tu):
        """Startet das Programm gar nicht erst, muss danach alles sein wie vorher"""
        echt, r, vorher = subprocess.Popen, rechner.Restic(), zustand()

        def start(a, *x, **y):
            if wort in a:
                raise OSError("x")
            return echt(a, *x, **y)
        subprocess.Popen = start
        try:
            tu(r)
            kam = False
        except OSError:
            kam = True
        finally:
            subprocess.Popen = echt
        danach = zustand()
        signal.pthread_sigmask(signal.SIG_SETMASK, vorher[1])
        soll(f"Start von „{wort}“ scheitert: Abbrechen geht danach wie vorher", (kam, danach), (True, vorher))
    alt = [(x, signal.signal(x, lambda *_: None)) for x in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)]
    scheitert("ls", lambda r: list(r.knoten(s, q)))
    scheitert("find", lambda r: list(r.eintraege(s, [q])))
    scheitert("dump", lambda r: rechner.alte_einstellungen(r, s, q))
    scheitert("--retry-lock", lambda r: r.gesperrt().__enter__())
    for x, h in alt:
        signal.signal(x, h)

    def anfangen(was, stelle, nr):
        ort = f"{T}/lauf{was}{nr}"
        shutil.copytree(f"{T}/vorlage", ort)
        os.makedirs(f"{ort}/ziel")
        os.makedirs(f"{ort}/locks")
        os.symlink(f"{T}/platte", f"{ort}/platte")
        o = os.stat(f"{ort}/ziel")
        p = subprocess.Popen([sys.executable, __file__, "--im-augenblick", was, stelle], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, start_new_session=True,
                             env={**os.environ, "T": ort, "PATH": f"{ort}/bin:" + os.environ["PATH"]})
        p.stdin.write(json.dumps({"was": "holen", "ordner": [o.st_dev, o.st_ino], "teile": [teil(s, "D", q)], "uid": os.getuid(), "gid": os.getgid()}).encode() + b"\n")
        p.stdin.flush()
        return p, ort, stelle, time.monotonic()

    def zu_ende(p, ort, stelle, seit):
        """Gibt zurück, was nicht stimmt"""
        schlecht = ""
        try:
            p.wait(max(.1, seit + 60 - time.monotonic()))
        except subprocess.TimeoutExpired:
            schlecht = "hängt"
        liegt = os.listdir(f"{ort}/locks") + [n for n in ("dienst",) if os.path.exists(f"{ort}/{n}")]
        for _ in range(60):      # Nichts davon darf weiterlaufen. Beendet, aber noch nicht abgeholt (Z), zählt nicht
            da = [z for z in subprocess.run(["ps", "-eo", "pgid=,stat=,args="], check=True, capture_output=True, text=True).stdout.splitlines() if z.split()[0] == str(p.pid) and z.split()[1][0] != "Z"]
            if not da or schlecht:
                break
            time.sleep(.05)
        if da:
            schlecht = schlecht or f"läuft weiter: {da}"
            with contextlib.suppress(ProcessLookupError):
                os.killpg(p.pid, signal.SIGKILL)
        fehler = p.communicate()[1].decode()
        nie = was == "holen" and not os.path.exists(f"{ort}/getroffen")      # Je nach Tempo kommt nicht jeder Lauf an jeder Warteschleife vorbei
        verfehlt.extend([stelle] if nie and stelle else [])
        fertig = p.returncode == 0 and (nie or ":__del__:" in stelle)      # Kam er erst nach dem letzten Programm, ist ohnehin alles getan
        if not schlecht and stelle and p.returncode != 130 and not fertig:
            schlecht = f"endet mit {p.returncode}: {fehler[-300:]}"
        if liegt:
            schlecht += " Sperre oder Dienst bleibt liegen"
        return (stelle, schlecht) if schlecht else None
    for was in "holen", "dienst":
        verfehlt = []
        lauf = anfangen(was, "", "x")
        soll(f"{was}: ohne Störung", zu_ende(*lauf), None)
        with open(f"{lauf[1]}/stellen", encoding="utf-8") as f:
            stellen = f.read().split("\n")
        soll(f"{was}: auch mitten in jedem Start", {x.split(":")[3] for x in stellen if ":_execute_child:" in x} >= ({"teil_holen", "gesperrt"} if was == "holen" else {"dienst"}), True)
        offen, schlecht, rest = [], [], list(enumerate(stellen))
        while rest or offen:
            while rest and len(offen) < 2 * (os.cpu_count() or 1):
                nr, stelle = rest.pop(0)
                offen.append(anfangen(was, stelle, nr))
            schlecht.append(zu_ende(*offen.pop(0)))
        soll(f"{was}: Abbruch an jeder von {len(stellen)} Stellen: endet, nichts läuft weiter, keine Sperre bleibt", [x for x in schlecht if x], [])
        soll("  dabei kam fast jeder Abbruch auch wirklich an", len(verfehlt) * 50 < len(stellen) or verfehlt)


# --- Terminal ------------------------------------------------------------------------------------------------
def terminal():
    def t(art, name, stand, gewaehlt, passt="gleich"):
        return {"art": art, "name": name, "quelle": "x", "pfade": [name or "/h"], "stand": stand, "zeit": 1767258000, "passt": passt, "halb": False, "bytes": 2 * 10**9, "dateien": 5, "gewaehlt": gewaehlt}
    liste = {"staende": [{"id": "a" * 64, "zeit": 1767258000, "rechner": "eins", "halb": False}], "stand": "a" * 64, "zeit": 1767258000, "rechner": "eins", "cloud": False, "halb": False, "neuer": 0, "luecke": False,
             "teile": [t("home", "", "a" * 64, True), t("ordner", "/mnt/x/Fotos", "b" * 64, True), t("ordner", "/mnt/y/Fotos", "c" * 64, False, "neuer")], "fehlt": [{"pfad": "/mnt/x/Filme", "teilweise": False}]}

    class Gegen:
        def __init__(self):
            self.a = []

        def fragen(self, a, zeigen=None):
            self.a.append(a)
            if a["was"] == "ziel" and a["wohin"] == "/eng":
                return {"frei": 10**9, "reserve": 0, "gleich": False}
            return {"liste": liste, "ziel": {"frei": 10**12, "reserve": 0, "gleich": True}, "holen": {"ort": "/da", "wie": "ganz", "gespeichert": True, "teile": []}}[a["was"]]

    def spiele(*eingaben):
        g, e, aus = Gegen(), iter(eingaben), io.StringIO()
        for x, w in zip(liste["teile"], (True, True, False)):
            x["gewaehlt"] = w
        rechner.input = lambda _: next(e)
        with contextlib.redirect_stdout(aus):
            rc = rechner.terminal(g, {})
        return rc, g.a, aus.getvalue()
    rc, a, aus = spiele("2 3", "", "/eng", "/gross", "j")
    soll("gewählt, zu kleines Ziel abgelehnt, geholt", (rc, [x["was"] for x in a], a[-1]["wohin"], [x["stand"][0] for x in a[-1]["teile"]]), (0, ["liste", "ziel", "ziel", "holen"], "/gross", ["a", "c"]))
    soll("gezeigt werden Fehlendes, Warnung vor Neuerem und das gemeinsame Laufwerk", ("/mnt/x/Filme: nicht in diesem Archiv" in aus, "Trojaner" in aus, "demselben Laufwerk" in aus), (True,) * 3)
    soll("gleiche Namen bekommen eine Nummer", [x["ordner"] for x in spiele("3", "", "/gross", "j")[1][-1]["teile"]], ["Dein Home", "Fotos", "Fotos (2)"])
    rc, a, aus = spiele("2 ja", "", "/gross", "j")
    soll("unpassende Eingabe: wird gesagt und ändert nichts", ("„2 ja“ passt hier nicht" in aus, [x["ordner"] for x in a[-1]["teile"]]), (True, ["Dein Home", "Fotos"]))
    # Strg+D: Die Gegenstelle hört erst auf, wenn niemand mehr fragt. Ohne das warteten beide für immer
    gegen = [sys.executable, "-c", f"import sys; sys.stdin.readline(); print({json.dumps({'liste': liste})!r}, flush=True); sys.stdin.read()"]
    signal.alarm(20)

    def strg_d(_):
        raise EOFError
    rechner.input = strg_d
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        rc = rechner.mit_terminal(gegen, {})
    signal.alarm(0)
    soll("Eingabe endet: hört auf, statt zu hängen", rc, 130)
    for was, e in ("bei der Auswahl", ["q"]), ("beim Ziel", ["", ""]), ("am Schluss", ["", "/gross", "n"]):
        rc, a, _ = spiele(*e)
        soll(f"Abbruch {was}: nichts geholt", (rc, "holen" in [x["was"] for x in a]), (1, False))


GRUPPEN = {f.__name__: f for f in (zeigen, inhalt, maengel, eigentuemer, ziele, laufwerke, platzmangel, abschluss, sperre, abbruchstellen, terminal)}

def auf_platte():
    """Ein Ordner für Testdaten auf einem echten Laufwerk. /tmp liegt oft nur im Arbeitsspeicher, und dorthin holt Restwell zu Recht nichts zurück"""
    for ort in tempfile.gettempdir(), "/var/tmp":
        if os.access(ort, os.W_OK) and subprocess.run(["stat", "-f", "-c", "%T", ort], check=True, capture_output=True, text=True).stdout.strip() not in ("tmpfs", "ramfs"):
            return ort
    return sys.exit("FEHLER: /tmp und /var/tmp liegen nur im Arbeitsspeicher. Bitte TMPDIR auf einen Ordner auf einer Platte setzen.")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--im-augenblick"]:
        im_augenblick(*sys.argv[2:])
    elif not ECHT:
        print("übersprungen, restic fehlt")
    elif len(sys.argv) > 1:
        with tempfile.TemporaryDirectory(dir=auf_platte()) as T:
            T = os.path.realpath(T)
            GRUPPEN[sys.argv[1]]()
    else:
        laeufe = [(g, subprocess.Popen([sys.executable, __file__, g], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)) for g in GRUPPEN]
        schlecht = 0
        for g, p in laeufe:
            print(f"--- {g}\n{p.communicate()[0]}", end="")
            schlecht |= p.returncode
        print("alles in Ordnung" if not schlecht else "FEHLER")
        sys.exit(1 if schlecht else 0)
