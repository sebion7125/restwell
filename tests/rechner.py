#!/usr/bin/env python3
"""Ganzen Rechner zurückholen (paket/rechner.py) mit echtem restic und künstlichen Daten. Nur der Dienst selbst fehlt, den prüft tests/vm/rechner.sh.
  tests/rechner.py [GRUPPE]   ohne Angabe alle nebeneinander. Was fremde Eigentümer braucht, läuft nur als root."""
import contextlib
import io
import json
import os
import pwd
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
        f.write(f'#!/bin/bash\nprintf "%s\\n" "$*" >> "{T}/aufrufe"\n"{ECHT}" "$@"; rc=$?\n'
                'if [[ " $* " == *" restore "* && -n "$SABOTAGE" ]]; then while [ $# -gt 0 ] && [ "$1" != --target ]; do shift; done; cd "$2" && eval "$SABOTAGE"; fi\nexit $rc\n')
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
        holt = [a for a in f if " restore " in f" {a}"]
    soll("beim Holen bleibt die Sperre an, und restic prüft den Inhalt", [("--no-lock" in a, "--verify" in a) for a in holt], [(False, True)] * 2)


# --- Was restic nicht meldet --------------------------------------------------------------------------------
def maengel():
    archiv()
    q = f"{T}/platte/D"
    for n in "abc":
        schreibe(f"{q}/{n}", "1234")
    s, gut = sichern("D", q), sichern("E", schreibe(f"{T}/platte/E/x") and f"{T}/platte/E")
    falle()
    faelle = {"fehlt": "rm -f b", "andere Zugriffsrechte": "[ ! -e b ] || chmod 666 b", "anderes Änderungsdatum": "[ ! -e b ] || touch b",
              "andere Größe": "[ ! -e b ] || { echo mehr >> b; touch -d @1500000000 b; }", "etwas anderes": "[ ! -e b ] || { rm b; mkdir b; }"}
    for i, (text, tun) in enumerate(faelle.items()):
        erg, _ = hol([teil(s, "D", q), teil(gut, "E", f"{T}/platte/E")], f"z{i}", SABOTAGE=tun)
        soll(f"{text}: genannt, und der andere Teil gilt trotzdem", (erg[0]["ganz"], erg[0]["maengel_zahl"], text in erg[0]["maengel"][0], erg[1]["ganz"]), (False, 1, True, True))
    erg, _ = hol([teil(s, "D", q, f"{q}-gibt-es-nicht")], "z8")
    soll("Pfad nicht im Stand: nicht ganz", (erg[0]["ganz"], erg[0]["maengel_zahl"]), (False, 1))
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
    soll("unbekannt: gehört dir, und es wird gesagt", (wem("niemand"), erg["fremd"]), ((1234, 1235), [["u", "54321", 1], ["g", "54321", 1]]))
    soll("und kein Sonderrecht", stat.S_IMODE(os.stat(f"{z}/niemand").st_mode), 0o755)
    soll("root bleibt root", wem("root"), (0, 0))
    nrn = [nr for art, _, nr in struct.iter_unpack("<HHI", os.getxattr(f"{z}/root", "system.posix_acl_access")[4:]) if art == 2]
    soll("Zugriffslisten ebenso, Unklares gezählt", (sorted(nrn), erg["acl_offen"]), ([4242, 55555], 1))
    soll("ganz", erg["ganz"])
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
    soll("danach nicht mehr", (f["ganz"], os.listdir(wohin)), (True, ["Restwell Probe"]))
    with open(f"{wohin}/Restwell Probe/Was hier liegt.txt", encoding="utf-8") as d:
        soll("Zettel liegt bei", "✅ D" in d.read())
    vorher = os.stat(f"{wohin}/Restwell Probe/D/a")
    f = v.los([teil(s, "D", q)], wohin)
    soll("noch einmal: neuer Ordner, der erste bleibt unberührt", (sorted(os.listdir(wohin)), os.stat(f"{wohin}/Restwell Probe/D/a").st_ctime_ns == vorher.st_ctime_ns), (["Restwell Probe", "Restwell Probe (2)"], True))
    os.environ["SABOTAGE"] = "rm a"
    f = v.los([teil(s, "D", q)], wohin, "Kaputt")
    del os.environ["SABOTAGE"]
    soll("etwas fehlt: steht im Namen und auf dem Zettel", (f["ganz"], os.path.basename(f["ort"])), (False, "Kaputt (unvollständig)"))
    with open(f"{f['ort']}/Was hier liegt.txt", encoding="utf-8") as d:
        soll("  mit der Datei", f"{q}/a: fehlt" in d.read())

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
if [[ " $* " != *" restore "* ]]; then exec "{ECHT}" "$@"; fi
trap 'echo raeume auf >&2; sleep 1; echo noch >&2; touch "{T}/aufgeraeumt"; exit 130' TERM; touch "{T}/laeuft"; while :; do sleep .05; done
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
    os.killpg(p.pid, signal.SIGTERM)
    p.wait()
    soll("beim Abbrechen wird gewartet, bis restic seine Sperre weggeräumt hat", os.path.exists(f"{T}/aufgeraeumt"))
    for was, t, name in (("Ordner nach außen", teil(s, "../weg", q), "x"), ("Name nach außen", teil(s, "D", q), "../x"), ("Kennung", teil("--help", "D", q), "x"), ("Pfad", teil(s, "D", "-x"), "x")):
        lehnt_ab(f"unsinniger Auftrag: {was}", lambda t=t, name=name: v.los([t], wohin, name), "unlesbar")
    lehnt_ab("zweimal derselbe Ordner", lambda: v.los([teil(s, "D", q)] * 2, wohin), "unlesbar")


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
            return {"liste": liste, "ziel": {"frei": 10**12, "reserve": 0, "gleich": True}, "holen": {"ort": "/da", "ganz": True, "teile": []}}[a["was"]]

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
    for was, e in ("bei der Auswahl", ["q"]), ("beim Ziel", ["", ""]), ("am Schluss", ["", "/gross", "n"]):
        rc, a, _ = spiele(*e)
        soll(f"Abbruch {was}: nichts geholt", (rc, "holen" in [x["was"] for x in a]), (1, False))


GRUPPEN = {f.__name__: f for f in (zeigen, inhalt, maengel, eigentuemer, ziele, laufwerke, abschluss, terminal)}

if __name__ == "__main__":
    if not ECHT:
        print("übersprungen, restic fehlt")
    elif len(sys.argv) > 1:
        with tempfile.TemporaryDirectory() as T:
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
