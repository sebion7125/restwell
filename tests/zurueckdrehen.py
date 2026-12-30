#!/usr/bin/env python3
"""Einstellungen zurückdrehen (docs/zurueckdrehen.md). Zwei Zustände wechseln sich ab, jeder Handgriff wird einmal unterbrochen, wie bei einem
Stromausfall, und danach fortgesetzt. Dazu greift jemand genau zwischen Prüfen und Umbenennen ein. Danach muss immer einer der beiden Zustände
vollständig gelten und der andere vollständig in der Ablage liegen."""
import contextlib
import io
import json
import os
import shutil
import sys
import subprocess
import tarfile
import tempfile
import traceback

sys.dont_write_bytecode = True
os.environ["RESTWELL_SPRACHE"] = "de"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "paket"))
import zurueckdrehen as z  # noqa: E402

T = os.path.realpath(tempfile.mkdtemp())
HOME, ORT = T + "/home", T + "/home/.local/state/sicherung/ablage/2026-12-30_100000"
PUNKTE = [{"pfad": ".config/a", "neu": True}, {"pfad": ".config/ordner", "neu": True}, {"pfad": ".config/spaeter-dazu", "neu": False}, {"pfad": ".neu/tief/b", "neu": True},
          {"pfad": ".verweis", "neu": True}, {"pfad": ".gibtsnicht", "neu": False}, {"pfad": ".app", "neu": True}]
BEHALTEN = [".app/geheim", ".app/tief/nur-heute"]


class Strom(BaseException):
    pass


def leg(pfad, text):
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    with open(pfad, "w", encoding="utf-8") as f:
        f.write(text)


def gleich(was, ist, soll):
    if ist != soll:
        sys.exit(f"{was}:\n{str(ist)[:1500]}\nstatt\n{str(soll)[:1500]}")


def bild(home=""):
    aus, im_home = {}, not home
    home = home or HOME
    for d, _, dateien in os.walk(home):
        if im_home and "/.local" in d:
            continue
        for n in dateien:
            p = os.path.join(d, n)
            aus[os.path.relpath(p, home)] = os.readlink(p) if os.path.islink(p) else open(p, encoding="utf-8").read()
    return aus


def aufbau():
    """B = heute, A = damals. In .app bleibt auf Wunsch etwas heutig"""
    os.chdir("/")
    shutil.rmtree(T, ignore_errors=True)
    for n, t in {".config/a": "heute a", ".config/ordner/x": "heute x", ".config/ordner/nur-heute": "x", ".config/spaeter-dazu": "neuer als der Stand", "Dokumente/brief": "nie anfassen",
                 ".app/rc": "heute", ".app/geheim/1": "nur hier", ".app/geheim/2": "auch", ".app/tief/nur-heute": "da", ".app/dazu": "neu"}.items():
        leg(f"{HOME}/{n}", t)
    os.symlink("/etc/passwd", HOME + "/.verweis")
    for n, t in {".config/a": "damals a", ".config/ordner/x": "damals x", ".config/ordner/geloescht": "gab es", ".neu/tief/b": "damals b", ".app/rc": "damals", ".app/tief/c": "damals"}.items():
        leg(f"{ORT}/neu/{n}", t)
    os.symlink("/etc/hosts", ORT + "/neu/.verweis")
    leg(ORT + "/plan.json", json.dumps({"basis": HOME, "punkte": PUNKTE, "behalten": BEHALTEN}))
    os.chdir(ORT)
    leg("./behalten.json", json.dumps({k: z.inhalt(f"{HOME}/{k}") for k in BEHALTEN}))
    z.kopieren([(f"{HOME}/{k}", "./neu/" + k) for k in BEHALTEN])


WO = {n: os for n in ("replace", "fsync", "open", "mkdir", "unlink", "rmdir", "link", "symlink", "sync")} | {"umbenennen": z}
echt = {n: getattr(m, n) for n, m in WO.items()}


def mit_stopp(tun, stopp=0, vorher=True, art=Strom):
    """Bricht beim soundsovielten Handgriff ab, wahlweise davor oder direkt danach. Rückgabe: (Zahl der Handgriffe, Ergebnis) oder None"""
    zahl = [0]

    def ersatz(name):
        def f(*a, **k):
            if name == "open" and not a[1] & os.O_CREAT:      # Nur Lesen ändert nichts, ein Abbruch dort ist derselbe wie beim nächsten Handgriff
                return echt[name](*a, **k)
            zahl[0] += 1
            if zahl[0] == stopp and vorher:
                raise art("weg")
            r = echt[name](*a, **k)
            if zahl[0] == stopp:
                raise art("weg")
            return r
        return f
    for x in echt:
        setattr(WO[x], x, ersatz(x))
    try:
        return zahl, tun()
    except Strom:
        return None
    finally:
        for x, f in echt.items():
            setattr(WO[x], x, f)


def lauf(ziel, stopp=0, vorher=True, art=Strom):
    r = mit_stopp(lambda: z.Austausch(".").laufen(ziel), stopp, vorher, art)
    return (r[0][0], r[1]) if r else (0, None)


def nebeneinander(tun, *faelle):
    """Jeder Fall in einem eigenen Prozess mit eigenem Ordner. Jeder gibt seine Zahl von Abbrüchen zurück"""
    global T, HOME, ORT, n
    laeufe = []
    for fall in faelle:
        lesend, schreibend = os.pipe()
        pid = os.fork()
        if not pid:
            rc, n = 1, 0
            try:
                T = os.path.realpath(tempfile.mkdtemp())
                HOME, ORT = T + "/home", T + "/home/.local/state/sicherung/ablage/2026-12-30_100000"
                tun(*fall)
                os.write(schreibend, str(n).encode())
                rc = 0
            except SystemExit as x:
                print(x.code, flush=True)
            except BaseException:
                traceback.print_exc()
            finally:
                os.chdir("/")
                shutil.rmtree(T, ignore_errors=True)
                sys.stderr.flush()
                os._exit(rc)
        os.close(schreibend)
        laeufe.append((pid, lesend))
    schlecht = [1 for pid, _ in laeufe if os.waitpid(pid, 0)[1]]
    if schlecht:
        sys.exit(1)
    for _, lesend in laeufe:
        n += int(os.read(lesend, 20))
        os.close(lesend)


n = 0
aufbau()
B = bild()
A = {".config/a": "damals a", ".config/ordner/x": "damals x", ".config/ordner/geloescht": "gab es", ".neu/tief/b": "damals b", ".verweis": "/etc/hosts", "Dokumente/brief": "nie anfassen",
     ".app/rc": "damals", ".app/tief/c": "damals", ".app/geheim/1": "nur hier", ".app/geheim/2": "auch", ".app/tief/nur-heute": "da"}
OHNE = {k: v for k, v in B.items() if k != "Dokumente/brief"}
hin, grund = lauf("vor")
gleich("Zurückdrehen: genau der Stand von damals und das ausdrücklich Behaltene", (grund, bild()), ("", A))
gleich("Das Bisherige liegt vollständig in der Ablage", bild(ORT + "/alt"), OHNE)
gleich("Noch einmal ändert nichts", (lauf("vor")[1], bild()), ("", A))
z.zeigen("ja")


def benutzen():
    """Inzwischen wird gearbeitet: geändert, gelöscht, angelegt, in der Datei geschrieben"""
    leg(HOME + "/.config/a", "weiter a")
    os.unlink(HOME + "/.app/geheim/1")
    with open(HOME + "/.app/geheim/2", "r+", encoding="utf-8") as f:
        f.write("AUCH")
    leg(HOME + "/.config/spaeter-dazu", "wieder angelegt")
    leg(HOME + "/.app/neuer/ordner", "x")
    shutil.rmtree(HOME + "/.neu")


benutzen()
A2 = bild()
gleich("Was sich geändert hat, wird genannt", sorted(z.geaendert(HOME, z.lesen("./inhalt-jetzt.json"))), [
    (".app/geheim/1", "gelöscht"), (".app/geheim/2", "geändert"), (".app/neuer", "neu"), (".config/a", "geändert"), (".config/spaeter-dazu", "neu"), (".neu/tief/b", "gelöscht")])
her, grund = lauf("zurueck")
gleich("Rückgängig: genau wie vor dem Zurückdrehen, auch wenn etwas gelöscht oder in der Datei geändert wurde", (grund, bild()), ("", B))
gleich("Das zuletzt Benutzte liegt vollständig in der Ablage", bild(ORT + "/neu"), {k: v for k, v in A2.items() if k != "Dokumente/brief"})
z.zeigen("ja")
gleich("Seit dem Rückgängigmachen nichts geändert", z.geaendert(HOME, z.lesen("./inhalt-jetzt.json")), [])
wieder, grund = lauf("vor")
gleich("Wieder anwenden bringt das zuletzt Benutzte", (grund, bild(), bild(ORT + "/alt")), ("", A2, OHNE))
gleich("Und noch einmal zurück", (lauf("zurueck")[1], bild()), ("", B))


def beide(ziel):
    """Kein Zustand darf verloren gehen: Einer gilt, der andere liegt vollständig in der Ablage"""
    aktiv, fort = bild(), bild(ORT + ("/alt" if ziel == "vor" else "/neu"))
    return aktiv, {**fort, "Dokumente/brief": "nie anfassen"}


def zustand(welcher):
    aufbau()
    if welcher != "vor":
        lauf("vor")
        benutzen()
    if welcher == "wieder":
        lauf("zurueck")


def unterbrechen(weg, ziel, schritte, jetzt, dann, vorher):
    """Strom weg an jeder Stelle. Danach fortsetzen, zweimal, noch einmal unterbrochen oder lieber zurück"""
    global n
    for i in range(1, schritte + 2):
        for zweites in (0, 1, 5, 12):
            zustand(weg)
            lauf(ziel, i, vorher)
            if zweites:
                lauf(ziel, zweites, vorher)
            for _ in 1, 2:
                gleich(f"{weg}: Strom weg bei {i}, {zweites}, fortgesetzt", (lauf(ziel)[1], beide(ziel)), ("", (dann, jetzt)))
            n += 1
        zustand(weg)      # derselbe Abbruch, aber danach lieber zurück, auch das unterbrochen
        lauf(ziel, i, vorher)
        lauf(z.ANDERE[ziel], i % 7, vorher)
        gleich(f"{weg}: Strom weg bei {i}, zurück", (lauf(z.ANDERE[ziel])[1], bild()), ("", jetzt))
        gleich(f"{weg}: Strom weg bei {i}, zurück, danach geht es trotzdem", (lauf(ziel)[1], beide(ziel)), ("", (dann, jetzt)))
        zustand(weg)      # Fehler statt Stromausfall (Platte voll, keine Rechte)
        try:
            grund = lauf(ziel, i, vorher, OSError)[1]
        except (OSError, z.Problem):
            grund = lauf(ziel)[1]
        gleich(f"{weg}: Fehler bei {i}", bild(), jetzt if grund else dann)
        n += 2


nebeneinander(unterbrechen, *[(*fall, vorher) for fall in (("vor", "vor", hin, B, A), ("zurueck", "zurueck", her, A2, B), ("wieder", "vor", wieder, B, A2)) for vorher in (True, False)])

# Was heutig bleiben soll, ändert sich zwischen Holen und Neustart, auch während des Kopierens
for tun, soll in ((lambda: leg(HOME + "/.app/geheim/1", "neuer!!"), {".app/geheim/1": "neuer!!"}), (lambda: leg(HOME + "/.app/geheim/3/tief", "neu"), {".app/geheim/3/tief": "neu"}),
                  (lambda: os.unlink(HOME + "/.app/geheim/1"), {".app/geheim/1": None})):
    for i in range(0, 12):
        aufbau()
        tun()
        lauf("vor", i)
        lauf("vor")
        gleich("Behaltenes ist auf dem letzten Stand", bild(), {k: v for k, v in {**A, **soll}.items() if v is not None})
        n += 1
aufbau()
shutil.rmtree("neu/.app/geheim")
kopieren_echt = shutil.copyfileobj


def dazwischen_geschrieben(a, b, *rest):
    kopieren_echt(a, b, *rest)
    if os.readlink(f"/proc/self/fd/{a.fileno()}").endswith("/1"):
        leg(HOME + "/.app/geheim/1", "NUR HIER")      # gleich lang, erst nach dem Lesen


shutil.copyfileobj = dazwischen_geschrieben
fcntl_echt, z.fcntl.ioctl = z.fcntl.ioctl, lambda *a: (_ for _ in ()).throw(OSError())
leg("./behalten.json", json.dumps({k: z.inhalt(f"{HOME}/{k}") for k in BEHALTEN}))
z.kopieren([(HOME + "/.app/geheim", "./neu/.app/geheim")])
shutil.copyfileobj, z.fcntl.ioctl = kopieren_echt, fcntl_echt
gleich("Beim Kopieren geschrieben", (lauf("vor")[1], bild()), ("", {**A, ".app/geheim/1": "NUR HIER"}))

# Kopien: Rechte, Zeiten, Verknüpfungen, nie ein zweiter Name für dieselbe Datei
q = T + "/q"
leg(q + "/a", "a")
os.chmod(q + "/a", 0o640)
os.symlink("a", q + "/verweis")
os.mkfifo(q + "/pipe")
os.utime(q + "/a", (1000, 2000))
os.chmod(q, 0o500)
z.kopieren([(q, T + "/r")])
a, b = os.stat(q + "/a"), os.stat(T + "/r/a")
gleich("Kopie", (oct(b.st_mode), b.st_mtime, a.st_ino != b.st_ino and b.st_nlink == 1, os.readlink(T + "/r/verweis"), oct(os.stat(T + "/r").st_mode & 0o777), sorted(os.listdir(T + "/r"))),
       ("0o100640", 2000, True, "a", "0o500", ["a", "verweis"]))
for x in (q, T + "/r"):
    os.chmod(x, 0o700)


# --- Jemand greift genau zwischen Prüfen und Umbenennen ein -------------------------------------------
def eingriff(ziel, wann, tun):
    """tun() unmittelbar vor dem Umbenennen, dessen Quelle auf wann endet"""
    einmal = []

    def dazwischen(von, nach):
        if von.endswith(wann) and not einmal:
            einmal.append(1)
            tun(von, nach)
        echt["umbenennen"](von, nach)
    z.umbenennen = dazwischen
    try:
        return z.Austausch(".").laufen(ziel)
    finally:
        z.umbenennen = echt["umbenennen"]
        gleich("Der Eingriff fand statt", einmal, [1])


aufbau()
grund = eingriff("vor", "neu/.config/a", lambda von, nach: leg(nach, "gerade entstanden"))
gleich("Am Ziel entsteht eine Datei: nichts überschrieben, alles wie vorher", (bool(grund), bild(), open("spaeter/.config/a", encoding="utf-8").read()), (True, B, "gerade entstanden"))
gleich("Danach geht es", (lauf("vor")[1], beide("vor")), ("", (A, B)))


def umlenken(_, nach):
    """.config wird zur Verknüpfung auf die Dokumente"""
    os.rename(HOME + "/.config", HOME + "/Dokumente/echt")
    os.symlink("Dokumente/echt", HOME + "/.config")


aufbau()
try:
    eingriff("vor", "home/.config/ordner", umlenken)
    sys.exit("umgelenkt und nichts gemerkt")
except z.Problem as x:
    gleich("Umgelenkt: verständlicher Grund", "Verknüpfung" in str(x), True)
os.unlink(HOME + "/.config")
os.rename(HOME + "/Dokumente/echt", HOME + "/.config")
gleich("Umgelenkt und wieder gerade: nichts verloren, alles wie vorher", (lauf("zurueck")[1], bild()), ("", B))
aufbau()
eingriff("vor", "home/.config/a", lambda von, _: os.unlink(von))
gleich("Quelle verschwindet: der Rest ist wie vorher", bild(), {k: v for k, v in B.items() if k != ".config/a"})
for cdll in (z.ctypes.CDLL, lambda *a, **k: object()):      # Kann das Dateisystem es nicht, geht gar nichts. Kein unsicherer Ersatz
    alt_cdll, z.ctypes.CDLL = z.ctypes.CDLL, cdll
    leg("./p/a", "a")
    leg("./p/b", "b")
    try:
        z.umbenennen("./p/a", "./p/b")
        sys.exit("überschrieben")
    except z.Problem:
        gleich("Nichts überschrieben", bild(ORT + "/p"), {"a": "a", "b": "b"})
    z.ctypes.CDLL = alt_cdll

# Verknüpfungen, die schon vorher da sind, auch in der Ablage selbst
for art in ("home", "neu", "alt", "spaeter"):
    aufbau()
    if art == "home":
        umlenken(0, 0)
    else:
        if art == "neu":
            os.rename("neu", HOME + "/Dokumente/neu")
        os.symlink(HOME + "/Dokumente" + ("/neu" if art == "neu" else ""), art)
    davor = bild()
    try:
        z.Austausch(".").laufen("vor")
        sys.exit(f"Verknüpfung {art} wurde nicht bemerkt")
    except z.Problem as x:
        gleich(f"Verknüpfung {art}", ("Verknüpfung" in str(x), bild()), (True, davor))
aufbau()
shutil.rmtree("neu/.neu")
try:
    z.Austausch(".").laufen("vor")
    sys.exit("unvollständiger Eintrag wurde benutzt")
except z.Problem:
    gleich("unvollständig: nichts geändert", bild(), B)
for p in ("../x", "/etc/passwd", "a/../../b", "", "a//b"):
    leg("./plan.json", json.dumps({"basis": HOME, "punkte": [{"pfad": p, "neu": False}]}))
    try:
        z.Austausch(".")
        sys.exit(f"Pfad {p} angenommen")
    except z.Problem:
        pass


# --- Verknüpfungen erweitern nie, was sich ändert -----------------------------------------------------
def fremdes():
    """Alles außerhalb der ausgewählten Pfade, samt Zeiten"""
    return z.inhalt(HOME + "/Dokumente")


def ordner_zu_verweis(k, ziel):
    shutil.rmtree(f"{HOME}/{k}")
    os.symlink(ziel, f"{HOME}/{k}")


def verweis_zu_ordner(k):
    os.unlink(f"{HOME}/{k}")
    leg(f"{HOME}/{k}/unter/1", "wieder ein Ordner")


for ziel in (HOME + "/Dokumente", "../Dokumente", "gibt/es/nicht", "geheim", "/etc/hosts"):      # absolut, relativ, ins Leere, im Kreis, Datei
    for i in range(0, 40, 3):
        aufbau()
        for k in ("1", "2", "unter/tief"):
            leg(f"{HOME}/Dokumente/{k}", "einzige Kopie " + k)
        fremd = fremdes()
        ordner_zu_verweis(".app/geheim", ziel)
        lauf("vor", i)
        lauf("vor")
        gleich(f"Behaltener Ordner wird zum Verweis auf {ziel}", (os.readlink(HOME + "/.app/geheim"), fremdes()), (ziel, fremd))
        lauf("zurueck")
        gleich("Und zurück", (os.readlink(HOME + "/.app/geheim"), fremdes()), (ziel, fremd))
        n += 1
aufbau()      # mehrmals hin und her, und das Ziel wechselt jedes Mal
leg(HOME + "/Dokumente/1", "einzige Kopie")
fremd = fremdes()
for ziel in ("../Dokumente", HOME + "/Dokumente", "nirgends"):
    lauf("vor")
    if os.path.islink(HOME + "/.app/geheim"):
        os.unlink(HOME + "/.app/geheim")
    else:
        shutil.rmtree(HOME + "/.app/geheim")
    os.symlink(ziel, HOME + "/.app/geheim")
    lauf("zurueck")
    gleich("Wechselnde Ziele", (bild(), fremdes(), os.readlink("neu/.app/geheim")), ({**B, "Dokumente/1": "einzige Kopie"}, fremd, ziel))
lauf("vor")
verweis_zu_ordner(".app/geheim")
lauf("zurueck")
gleich("Aus einem Verweis wird ein Ordner", (fremdes(), open("neu/.app/geheim/unter/1", encoding="utf-8").read()), (fremd, "wieder ein Ordner"))
for tun in (lambda p: z.loeschen(p + "/1"), lambda p: z.kopieren([(T + "/q/a", p + "/neu")]), lambda p: z.kopieren([(p + "/1", "./heraus")]), lambda p: z.umbenennen(p + "/1", "./heraus")):
    aufbau()
    leg(T + "/q/a", "a")
    leg(HOME + "/Dokumente/1", "einzige Kopie")
    fremd = fremdes()
    ordner_zu_verweis(".app/geheim", HOME + "/Dokumente")
    try:
        tun(HOME + "/.app/geheim")
        sys.exit("einer Verknüpfung auf dem Weg gefolgt")
    except z.Problem:
        gleich("Keine der Dateifunktionen folgt einer Verknüpfung auf dem Weg", (fremdes(), os.path.lexists("heraus")), (fremd, False))
z.loeschen(HOME + "/.app/geheim")
gleich("Eine Verknüpfung löschen heißt nur sie selbst", (os.path.lexists(HOME + "/.app/geheim"), fremdes()), (False, fremd))

# Genau zwischen Nachsehen und Öffnen wird aus dem Ordner ein Verweis
for i in range(0, 25):      # Mitten im Erneuern abgebrochen, und beim nächsten Mal gibt es die neue Datei schon wieder nicht mehr
    aufbau()
    leg(HOME + "/.app/geheim/kurz", "x")
    lauf("vor", i)
    if not os.path.exists("beginn.json") and not os.path.exists("ergebnis.json"):
        os.unlink(HOME + "/.app/geheim/kurz")
        lauf("vor")
        gleich(f"Zweimal geändert, Strom weg bei {i}", bild(), A)
aufbau()
leg(HOME + "/Dokumente/1", "einzige Kopie")
fremd, open_echt, einmal = fremdes(), os.open, []


def oeffnen_dazwischen(pfad, *a, **k):
    if pfad == "geheim" and not einmal:
        einmal.append(1)
        ordner_zu_verweis(".app/geheim", HOME + "/Dokumente")
    return open_echt(pfad, *a, **k)


for tun in (lambda: z.loeschen(HOME + "/.app/geheim"), lambda: z.kopieren([(HOME + "/.app/geheim", "./heraus")])):
    einmal.clear()
    os.open = oeffnen_dazwischen
    try:
        tun()
        sys.exit("umgelenkt")
    except OSError:
        pass
    finally:
        os.open = open_echt
    gleich("Zwischen Nachsehen und Öffnen umgelenkt", (einmal, fremdes(), os.path.lexists("heraus/1")), ([1], fremd, False))
    os.unlink(HOME + "/.app/geheim")
    leg(HOME + "/.app/geheim/1", "x")


# --- Ein zweiter Name für dieselbe Datei (Hardlink) ---------------------------------------------------
def hardlinks():
    aufbau()
    os.link(HOME + "/.config/a", HOME + "/Dokumente/zweiter-name")
    os.link(HOME + "/.config/ordner/x", HOME + "/Dokumente/dritter-name")
    os.link(HOME + "/.config/ordner/x", HOME + "/.config/ordner/innen")
    os.link(HOME + "/.config/ordner/nur-heute", HOME + "/.app/partner")      # beide Namen im ausgewählten Bereich, in zwei Ordnern


hardlinks()
H = {**B, ".config/ordner/innen": "heute x", ".app/partner": "x"}
heute_nur = {k: v for k, v in H.items() if k != "Dokumente/brief"}
schritte = lauf("vor")[0]
gleich("Nur wo es nötig ist, gibt es eine eigene Kopie", sorted(bild(ORT + "/fest/alt")), [".config/a", ".config/ordner/innen", ".config/ordner/x"])
gleich("Vor dem Rückgängigmachen lassen sie sich nennen", json.loads(z.zeigen("ja"))["hardlinks"], [".config/a", ".config/ordner/innen", ".config/ordner/x"])
zurueck_schritte = lauf("zurueck")[0]
gleich("Vor dem Zurückdrehen auch, rein interne nicht", z.hardlinks_heute(HOME, [".config/a", ".config/ordner", ".app", "/etc/cups"]), [".config/a", ".config/ordner/innen", ".config/ordner/x"])
os.unlink(HOME + "/Dokumente/dritter-name")
gleich("Alle Namen im ausgewählten Bereich sind kein Anlass, erst wenn einer nicht ausgewählt ist", [z.hardlinks_heute(HOME, x) for x in ([".config/ordner", ".app"], [".config/ordner"])], [[], [".config/ordner/nur-heute"]])
gleich("Nichts geändert: Die Verbindungen bleiben, nach außen und untereinander", [os.path.samefile(f"{HOME}/{a}", f"{HOME}/{b}") for a, b in (
    (".config/a", "Dokumente/zweiter-name"), (".config/ordner/nur-heute", ".app/partner"))], [True, True])
for i in range(0, zurueck_schritte + 1):
    hardlinks()
    lauf("vor", i % (schritte + 1))
    lauf("vor")
    leg(HOME + "/Dokumente/zweiter-name", "über den anderen Namen geändert")
    leg(HOME + "/Dokumente/dritter-name", "auch")
    if i % 2:
        os.unlink(HOME + "/Dokumente/zweiter-name")
    lauf("zurueck", i)
    lauf("zurueck")
    ist = {k: v for k, v in bild().items() if not k.startswith("Dokumente/")}
    gleich(f"Über einen anderen Namen geändert, Strom weg bei {i}: trotzdem genau wie vorher", ist, heute_nur)
    gleich("Das Geänderte gibt es auch noch", "über den anderen Namen geändert" in [*bild(ORT + "/geteilt").values(), *bild(HOME + "/Dokumente").values()], True)
    n += 1

# Zwei Namen in der Auswahl, auch in verschiedenen Ordnern, und einer außerhalb: Nach dem Rückgängigmachen gehören die beiden wieder zusammen
def dreifach():
    aufbau()
    for k in ".config/ordner/innen", ".app/partner", "Dokumente/zweiter-name":
        os.link(HOME + "/.config/ordner/x", f"{HOME}/{k}")


dreifach()
vor_schritte = lauf("vor")[0]
gleich("Auch die Kopien gehören zusammen", {os.stat(f"{ORT}/fest/alt/{k}").st_nlink for k in (".config/ordner/x", ".config/ordner/innen", ".app/partner")}, {3})
leg(HOME + "/Dokumente/zweiter-name", "anderswo geändert")
dreifach_schritte = lauf("zurueck")[0]
for i in range(0, max(vor_schritte, dreifach_schritte) + 1):
    dreifach()
    lauf("vor", i)
    lauf("vor")
    leg(HOME + "/Dokumente/zweiter-name", "anderswo geändert")
    lauf("zurueck", i)
    lauf("zurueck")
    drei = [f"{HOME}/{k}" for k in (".config/ordner/x", ".config/ordner/innen", ".app/partner")]
    gleich(f"Drei Namen, Strom weg bei {i}: richtiger Inhalt, zusammen, nach außen getrennt", ({open(k).read() for k in drei}, len({os.stat(k).st_ino for k in drei}), os.stat(drei[0]).st_nlink), ({"heute x"}, 1, 3))
    n += 1

# Der andere Name verschwindet genau zwischen Nachsehen und Ersetzen
for wann in "verschieden", "verschieben":
    hardlinks()
    lauf("vor")
    leg(HOME + "/Dokumente/zweiter-name", "nur noch hier")
    vorher_so, einmal = (getattr(z.Austausch, wann) if wann == "verschieden" else z.verschieben), []

    def dazwischen(*a, _echt=vorher_so, _einmal=einmal, _wann=wann):
        aus = _echt(*a) if _wann == "verschieden" else None
        if not _einmal:
            _einmal.append(1)
            os.unlink(HOME + "/Dokumente/zweiter-name")
        return aus if _wann == "verschieden" else _echt(*a)
    setattr(z.Austausch if wann == "verschieden" else z, wann, dazwischen)
    try:
        lauf("zurueck")
    finally:
        setattr(z.Austausch if wann == "verschieden" else z, wann, vorher_so)
    gleich(f"Anderer Name verschwindet währenddessen ({wann}): richtiger Inhalt, und das Geänderte ist noch da",
           (open(HOME + "/.config/a").read(), "nur noch hier" in bild(ORT + "/geteilt").values()), (B[".config/a"], True))

# Geändert wird genau zwischen dem Vergleich des ersten und des zweiten Namens: Beide müssen trotzdem dieselbe Datei bleiben
dreifach()
lauf("vor")
vorher_so, einmal = z.gleiche_datei, []


def erst_danach(*a):
    aus = vorher_so(*a)
    if not einmal:
        einmal.append(1)
        leg(HOME + "/Dokumente/zweiter-name", "anderswo geändert")
    return aus


z.gleiche_datei = erst_danach
try:
    lauf("zurueck")
finally:
    z.gleiche_datei = vorher_so
drei = [f"{HOME}/{k}" for k in (".config/ordner/x", ".config/ordner/innen", ".app/partner")]
gleich("Während des Vergleichs geändert: richtiger Inhalt, weiter zusammen", ({open(k).read() for k in drei}, len({os.stat(k).st_ino for k in drei})), ({"heute x"}, 1))

# Herausholen: Es gilt die geschützte Kopie, das anderswo Geänderte liegt getrennt daneben
hardlinks()
lauf("vor")
leg(HOME + "/Dokumente/zweiter-name", "anderswo geändert")
umgebung, hier = os.environ["HOME"] if "HOME" in os.environ else None, os.getcwd()
os.environ["HOME"] = HOME
os.chdir(ORT)
try:
    with contextlib.redirect_stdout(io.StringIO()) as aus:
        z.heraus_kopieren("alt")
finally:
    os.chdir(hier)
    if umgebung is None:
        del os.environ["HOME"]
    else:
        os.environ["HOME"] = umgebung
geholt = bild(aus.getvalue().strip())
gleich("Herausgeholt: der bewahrte Inhalt, das Geänderte getrennt", (geholt.get("config/a"), geholt.get("Später geändert/0/config/a"), geholt.get("config/ordner/x"), [k for k in geholt if k.startswith("Später") and k.endswith("/x")]),
       (B[".config/a"], "anderswo geändert", "heute x", []))

# Am Systemteil sieht das nur root, deshalb eigene Wege
aufbau()
os.link(HOME + "/.config/a", HOME + "/Dokumente/zweiter-name")
sys_echt, z.SYSTEM = z.SYSTEM, {"netz": ("WLAN", [HOME[1:] + "/.config"])}
sysplan = {"stand": "a" * 64, "zeit": "1.1.", "systemstand": "b" * 64, "namen": ["x"], "pfade": [], "weg": [], "system": ["netz"], "groesse": 1, "modus": "exakt", "behalten": []}
aus = z.system_hardlinks(json.dumps(sysplan))
gleich("Systemteil: Warnung mit Namen, nach Bestätigung nicht noch einmal", ("Gemeinsam genutzte" in aus, HOME + "/.config/a" in aus, z.system_hardlinks(json.dumps({**sysplan, "hardlinks": True}))), (True, True, ""))
os.unlink(HOME + "/Dokumente/zweiter-name")
gleich("Systemteil: ohne zweiten Namen keine Warnung", z.system_hardlinks(json.dumps(sysplan)), "")
z.SYSTEM = sys_echt
os.link(HOME + "/.config/a", HOME + "/Dokumente/zweiter-name")
lauf("vor")
z.zeigen("ja")
gleich("Systemteil: auch vor dem Rückgängigmachen genannt, das Aufbewahrte", z.system_geaendert(), [(".config/a", "hardlink")])
os.link(HOME + "/.app/rc", HOME + "/Dokumente/neuer-name")
gleich("Und das Aktive", [k for k, art in z.system_geaendert() if art == "hardlink"], [".app/rc", ".config/a"])
gleich("Getrennt von den Änderungen", z.systemteil_geaendert('s\n["/a", "neu"]\n["/b", "hardlink"]\n'), ("s", [("/a", "neu")], ["/b"]))

# --- Änderungen erkennen ------------------------------------------------------------------------------
aufbau()
damals = {".app": z.inhalt(HOME + "/.app")}
s = os.stat(HOME + "/.app/rc")
leg(HOME + "/.app/rc", "HEUTE")
os.utime(HOME + "/.app/rc", ns=(s.st_atime_ns, s.st_mtime_ns))
gleich("Gleich lang und Zeit zurückgestellt: trotzdem erkannt", z.geaendert(HOME, damals), [(".app/rc", "geändert")])
stat_echt = os.stat


def nicht_lesbar(p, *a, **k):
    if p == "geheim":
        raise PermissionError(13, "x")
    return stat_echt(p, *a, **k)


os.stat = nicht_lesbar
gleich("Nicht lesbar heißt unklar, nie unverändert", ((".app/geheim", "unklar") in z.geaendert(HOME, damals), (".app/geheim", "unklar") in z.geaendert(HOME, {".app": z.inhalt(HOME + "/.app")})), (True, True))
os.stat = stat_echt


def anderes_laufwerk(p, *a, **k):
    s = stat_echt(p, *a, **k)
    return os.stat_result([*s[:2], s.st_dev + 1, *s[3:]]) if p == "tief" else s


os.stat = anderes_laufwerk
try:
    z.Austausch(".").laufen("vor")
    sys.exit("eingehängtes Laufwerk mitgenommen")
except z.Problem as x:
    gleich("Eingehängtes Laufwerk im Programmordner: abgelehnt", "anderen Laufwerk" in str(x), True)
os.stat = stat_echt

# --- Der ganze Start mit Liste, Anzeige und Vormerkung ------------------------------------------------
def einrichten():
    x = T + "/etc"
    z.MARKE_ORT, z.MARKE, z.LAGE, z.REGISTER, z.INHALT = x + "/zurueck", x + "/zurueck/wartet", x + "/stand.json", x + "/ablage.json", x + "/inhalt"
    os.environ["HOME"] = HOME


einrichten()
ICH = z.pwd.getpwuid(os.getuid()).pw_name
z.shutil.which = lambda *a, **k: None


def im_haus(benutzer, art, ort, *befehl, **k):
    """Wie im_ort, aber ohne anderen Prozess, damit sich jeder Handgriff unterbrechen lässt"""
    aus, rc, da = io.StringIO(), 0, os.getcwd()
    os.chdir(ort)
    alt_argv, sys.argv = sys.argv, ["x", *befehl]
    try:
        with contextlib.redirect_stdout(aus):
            z.main()
    except SystemExit as x:
        rc = 1
        aus.write(str(x.code))
    finally:
        sys.argv = alt_argv
        os.chdir(da)
    return type("P", (), {"returncode": rc, "stdout": aus.getvalue(), "stderr": ""})


im_ort_echt, chown_echt, z.im_ort = z.im_ort, os.chown, im_haus
os.chown = lambda p, u, g, **k: None
# Im Betrieb gehört die Ablage root (tests/vm/zurueckdrehen.sh)
z.oben_oeffnen = lambda benutzer, art, ort: os.open(z.MARKE_ORT if art == "system" else os.path.dirname(ORT), os.O_RDONLY)
z.ort_von = lambda benutzer, nr, art: os.path.join(z.MARKE_ORT if art == "system" else os.path.dirname(ORT), nr)


def vormerkung():
    aufbau()
    os.chdir("/")
    os.makedirs(z.MARKE_ORT)
    w = {"id": os.path.basename(ORT), "benutzer": ICH, "orte": {"home": ORT}, "versuche": 0, "richtung": "vor", "namen": ["x"], "stand": "damals", "pfade": [p["pfad"] for p in PUNKTE], "groesse": 5}
    z.schreiben(z.MARKE, json.dumps(w))
    z.lage_schreiben("wartet", w)


def wo_es_steht():
    e = z.register(True)
    return z.lage()["lage"], os.path.exists(z.MARKE), [x["lage"] for x in e]


def ende(tun):
    try:
        tun()
    except SystemExit:
        pass


def start_unterbrechen(vorher, rest):
    """Strom weg an jeder Stelle von Austausch, Vormerken, Rückgängig und Löschen. Liste, Anzeige und Dateien passen danach zusammen"""
    global n
    einrichten()
    for i in range(1 + rest, ganz + 1, 3):
        vormerkung()
        mit_stopp(z.start, i, vorher)
        ende(z.start)
        gleich(f"Start, Strom weg bei {i}", (wo_es_steht(), bild()), (("eingespielt", False, ["eingespielt"]), A))
        benutzen()
        e = z.eintrag(os.path.basename(ORT))
        aend = z.aenderungen(e)      # Nach einem zweiten Versuch war vielleicht schon jemand angemeldet, dann steht es nicht fest
        gleich(f"Strom weg bei {i}: Änderungen sind bekannt oder unklar, nie leer", aend is None or len(aend) == 6, True)
        mit_stopp(lambda: z.wechseln(e["id"], ""), i % 25, vorher)
        if not os.path.exists(z.MARKE):
            z.wechseln(e["id"], "")
        mit_stopp(z.start, i, vorher)
        ende(z.start)
        gleich(f"Rückgängig, Strom weg bei {i}", (wo_es_steht(), bild(), z.aenderungen(z.register()[0]) or []), (("zurueck", False, ["zurueck"]), B, []))
        mit_stopp(lambda: z.entfernen(e["id"]), i % 30, vorher)
        if z.register() and not os.path.exists(ORT + "/plan.json"):
            sys.exit("halb gelöschter Eintrag steht noch in der Liste")
        if z.register():
            z.entfernen(e["id"])
        else:
            z.reste_weg(ICH)
        gleich("Gelöscht, das Aktive bleibt", (z.register(True), os.path.exists(ORT), bild(), os.path.exists(z.INHALT + "/" + e["id"] + ".json")), ([], False, B, False))
        n += 4


vormerkung()
ganz = mit_stopp(z.start)[0][0]
nebeneinander(start_unterbrechen, *[(vorher, rest) for vorher in (True, False) for rest in range(3)])

# Scheitert es, ist alles wie vorher. Lag dabei schon etwas in der Ablage, steht es in der Liste und bleibt, bis der Benutzer es löscht
vormerkung()
leg(ORT + "/alt/.config/a", "im Weg")
z.start()
gleich("Gescheitert", (wo_es_steht(), bild()), (("gescheitert", False, ["zurueck"]), B))
gleich("Gescheitertes ist so benannt", ["nicht geklappt" in z.eintrag_text(e)[0] for e in z.register()], [True])
gleich("Was im Weg war, bleibt liegen", os.path.exists(ORT + "/alt/.config/a"), True)
vormerkung()
z.verwerfen()
gleich("Verworfen: Geholtes weg, sonst nichts", (wo_es_steht(), os.path.exists(ORT), bild()), (("verworfen", False, []), False, B))
vormerkung()
os.unlink(z.MARKE)
z.reste_weg(ICH)
gleich("Abgebrochenes Holen wird aufgeräumt", os.path.exists(ORT), False)

# Von Testversion 31: alter Ort, altes Format, auch mit hängender Anzeige
for anzeige, soll in (("eingespielt", "eingespielt"), ("wartet", "eingespielt")):
    vormerkung()
    alt_ort = ORT.replace("/ablage/", "/zurueck/")
    os.makedirs(os.path.dirname(alt_ort))
    os.rename(ORT, alt_ort)
    os.chdir(alt_ort)
    leg("./plan.json", json.dumps({"basis": HOME, "punkte": [{**p, "ganz": True} for p in PUNKTE], "ausschluss": "x"}))
    z.Austausch(".").laufen("vor")
    leg("./beginn.json", json.dumps({p["pfad"]: True for p in PUNKTE}))
    leg("./ergebnis.json", json.dumps({"richtung": "vor", "grund": "", "zeit": 1}))
    os.chdir("/")
    os.unlink(z.MARKE)
    leg(z.LAGE, json.dumps({"lage": anzeige, "grund": "", "namen": ["x"], "stand": "damals", "zeit": 1, "richtung": "vor", "benutzer": ICH, "orte": {"home": alt_ort}}))
    z.heilen()
    e = z.register()[0]
    gleich("Alter Eintrag übernommen", (z.lage()["lage"], e["lage"], e["pfade"], z.aenderungen(e)), (soll, "eingespielt", [p["pfad"] for p in PUNKTE], None))
    z.wechseln(e["id"], "")
    z.start()
    gleich("Alter Eintrag rückgängig", (z.lage()["lage"], bild()), ("zurueck", B))
vormerkung()      # Hängt der Austausch, kommt die Anmeldung trotzdem. Was dann geändert wird, darf das Aufräumen nicht löschen
z.Austausch(ORT).laufen("vor")
leg(HOME + "/.neu/tief/b", "nach der Anmeldung geschrieben")
z.schreiben(z.MARKE, json.dumps({**z.lesen(z.MARKE), "versuche": 1, "gescheitert": True, "grund": "hing"}))
z.start()
gleich("Gescheitert, aber dazwischen gearbeitet: alles wie vorher, das Neue liegt in der Ablage", (bild(), open(ORT + "/neu/.neu/tief/b", encoding="utf-8").read(), [x["id"] for x in z.register()]),
       (B, "nach der Anmeldung geschrieben", [os.path.basename(ORT)]))
z.herausholen(os.path.basename(ORT))
gleich("Und lässt sich herausholen", [t for t in bild(HOME + "/Wiederhergestellt").values() if "Anmeldung" in t], ["nach der Anmeldung geschrieben"])

# Nach einem zweiten Versuch steht nicht fest, ob schon jemand angemeldet war
for versuche, soll in ((0, True), (1, False)):
    vormerkung()
    os.link(HOME + "/.config/a", HOME + "/Dokumente/zweiter-name")
    z.schreiben(z.MARKE, json.dumps({**z.lesen(z.MARKE), "versuche": versuche}))
    z.start()
    gleich("Vergleich nur, wenn er sicher ist, Hardlinks immer", (z.aenderungen(z.register()[0]) == [], z.aenderungen(z.register()[0]) is None, z.hardlinks(z.register()[0])), (soll, not soll, [".config/a"]))

# Aufräumen und Austausch gleichzeitig: Selbst wenn der andere genau nach dem Prüfen tauscht, bleibt das Bisherige
vormerkung()
listdir_echt, einmal = os.listdir, []


def dazwischen_getauscht(*a):
    aus = listdir_echt(*a)
    if not einmal:
        einmal.append(1)
        z.Austausch(ORT).laufen("vor")
    return aus


os.listdir = dazwischen_getauscht
z.ort_loeschen(ICH, "home", ORT, nur_geholtes=True)
os.listdir = listdir_echt
gleich("Aufräumen löscht nie, was gerade in die Ablage kam", bild(ORT + "/alt"), OHNE)

# Eine Sperre für alles, auch für den Start
vormerkung()
z.SPERRE_WARTEN, vorher = 0, bild()
with open(z.MARKE_ORT + "/sperre", "w", encoding="ascii") as f:
    z.fcntl.flock(f, z.fcntl.LOCK_EX)
    for befehl in (["start"], ["heilen"], ["reste", ICH], ["verwerfen"], ["wechseln", "x"], ["entfernen", "x"], ["herausholen", "x"], ["holen", ICH, "x", "home", "{}"], ["vormerken", ICH, "x", "{}", "", ""]):
        sys.argv = ["x", *befehl]
        try:
            z.main()
            sys.exit(f"{befehl[0]} lief trotz Sperre")
        except SystemExit as x:
            gleich(f"{befehl[0]} wartet auf den anderen Auftrag", ("schon ein anderer Auftrag" in str(x.code), bild(), os.path.exists(z.MARKE)), (True, vorher, True))
    # verwalten.sh hält die Sperre als Nummer 8 und ruft damit mehrere Programme auf
    code = f"import sys; sys.path.insert(0, {os.path.dirname(z.HIER)!r}); import zurueckdrehen as z; z.MARKE_ORT = {z.MARKE_ORT!r}; z.SPERRE_WARTEN = 0; z.sperren()"
    gleich("Mit weitergegebener Sperre geht es, ohne nicht", [subprocess.run(["bash", "-c", f'exec {a} "$0" -c "$1"', sys.executable, code], pass_fds=[f.fileno()], stderr=subprocess.DEVNULL, check=False).returncode
                                                              for a in (f"8>&{f.fileno()}", "")], [0, 1])
sys.argv = ["x", "start"]
z.main()
gleich("Danach läuft der Start", (wo_es_steht(), bild()), (("eingespielt", False, ["eingespielt"]), A))
os.close(z.GESPERRT.pop())

# Gelöschtes zählt weiter für die Reihenfolge
kurz = {"benutzer": ICH, "orte": {}, "namen": ["Kate"], "stand": "1.1.", "groesse": 0}
for nr, pfade, t in (("1", ["a"], 1), ("2", ["a/b"], 2), ("3", ["c"], 3)):
    z.offen_schreiben(z.REGISTER, [*(z.register(True) if nr != "1" else []), {**kurz, "id": nr, "pfade": pfade, "lage": "eingespielt", "angelegt": t, "wechsel": t}])
e1, e2, e3 = z.register()
gleich("Vor dem Löschen", ["an der Reihe" in z.sperrgrund(e1), z.sperrgrund(e2), "nur noch herausholen" in z.loeschen_folgen(e2), z.loeschen_folgen(e3)], [True, "", True, ""])
z.entfernen("2")
gleich("Schritt dazwischen gelöscht: Der frühere bleibt gesperrt", (["wurde aus der Ablage gelöscht" in z.sperrgrund(e1), z.sperrgrund(e3)], [x["id"] for x in z.register()], [x["id"] for x in z.register(True)]),
       ([True, ""], ["1", "3"], ["1", "2", "3"]))
z.entfernen("1")
gleich("Ist auch der frühere weg, braucht es den Vermerk nicht mehr", [x["id"] for x in z.register(True)], ["3"])
os.chown, z.im_ort = chown_echt, im_ort_echt

# --- Mehrmals zurückgedreht ---------------------------------------------------------------------------
def e(nr, pfade, lage, angelegt, wechsel):
    return {"id": nr, "benutzer": "ich", "pfade": pfade, "lage": lage, "angelegt": angelegt, "wechsel": wechsel, "namen": [nr], "stand": "1.1."}


def frei(*alle):
    return [x["id"] for x in alle if not z.im_weg(x, alle)]


EIN, AUS = "eingespielt", "zurueck"
gleich("KDE, Firefox, noch einmal KDE: Firefox geht jederzeit, KDE nur rückwärts", frei(e("1", [".config/kwinrc"], EIN, 1, 1), e("2", [".mozilla"], EIN, 2, 2), e("3", [".config/kwinrc", ".gtkrc"], EIN, 3, 3)), ["2", "3"])
gleich("Zwei rückgängig gemacht: zuerst das zuletzt Rückgängiggemachte wieder", frei(e("1", ["a"], AUS, 1, 5), e("2", ["a"], AUS, 2, 4)), ["1"])
gleich("Danach das zweite", frei(e("1", ["a"], EIN, 1, 6), e("2", ["a"], AUS, 2, 4)), ["1", "2"])
gleich("Rückgängig, dann neu zurückgedreht: Das Alte lässt sich nicht mehr anwenden", frei(e("1", ["a"], AUS, 1, 2), e("2", ["a"], EIN, 3, 3)), ["2"])
gleich("Es zählen die Pfade, auch Ordner darüber", [z.betrifft(e("", x, "", 0, 0), e("", y, "", 0, 0)) for x, y in (
    ([".config/kate"], [".config/kate/x"]), ([".config/kate/x"], [".config/kate"]), ([".config/kate"], [".config/katerc"]), (["/etc/cups"], ["/etc/cups"]), (["/etc/cups"], [".etc"]))], [True, True, False, True, False])
gleich("Andere Benutzer stören nur beim Systemteil", [z.betrifft({**e("", x, "", 0, 0), "benutzer": "sie"}, e("", x, "", 0, 0)) for x in ([".mozilla"], ["/etc/cups"])], [False, True])

# Warnung vor dem Rückgängigmachen
x = e("1", ["a"], EIN, 1, 1)
gleich("Warnung", [("Datenverlust" in t, "nicht feststellen" in t) for t in (z.warnung(x, [("a", "neu")]), z.warnung(x, None), z.warnung(x, []))], [(True, False), (False, True), (False, False)])

# --- Was im Stand fehlt -------------------------------------------------------------------------------
shutil.rmtree(T)
for k in (".config/app/rc", ".config/app/neu", ".config/app/geheim.txt", ".config/app/box/x", ".config/app/leer/x", ".config/app/Cache/x", ".config/chrom/Preferences", ".config/chrom/Cache/x",
          ".config/chrom/Service Worker/CacheStorage/x", ".config/gemerkt/x", ".config/kwinrulesrc", ".var/app/org.x/cache/y"):
    leg(f"{HOME}/{k}", "x")
leg(HOME + "/.config/gemerkt/CACHEDIR.TAG", "Signature: 8a477f597d28d172789f06886806bc55\n")
damals = {".config", ".config/app", ".config/app/rc", ".config/app/leer", ".config/chrom", ".config/chrom/Preferences", ".config/chrom/Service Worker", ".config/kwinrc", ".var/app/org.x"}
LISTEN = {"ausschluss.txt": ["*.GGUF", HOME + "/.config/**/geheim*"], "container.txt": [HOME + "/.config/app/box"], "system-ausnahmen.txt": ["etc/cups/eigenes*", "/opt/x"]}
wahl = [{"pfade": [".config/app", ".config/chrom", ".var/app/org.x"], "weg": [".config/kwinrulesrc"]}]


def ab(listen=LISTEN, halb=False, system=()):
    a = z.abweichungen(HOME, wahl, system, damals, listen, halb)
    return [k for k, _ in a["fragen"]], a["weg"]


gleich("Nachgefragt wird bei Ausgeschlossenem, Containern und einem damals leeren Ordner. Ein Ordner namens Cache allein ist kein Zwischenspeicher", ab(),
       ([".config/app/box", ".config/app/geheim.txt", ".config/app/leer/x"], [".config/app/Cache", ".config/app/neu", ".config/kwinrulesrc"]))
alles = sorted([".config/app/box", ".config/app/geheim.txt", ".config/app/leer/x", ".config/app/Cache", ".config/app/neu", ".config/kwinrulesrc"])
gleich("Stand unvollständig oder Listen unbekannt: bei allem", (ab(halb=True), ab({"system-ausnahmen.txt": []})), ((alles, []), (alles, [])))
gleich("Ausnahmen am Systemteil", (ab(system=["drucker"])[0][-1], len(ab(system=["netz"])[0])), ("/etc/cups/eigenes*", 3))
for name, muster, soll in (("Name", "KWINrules*", True), ("Pfad", HOME + "/.config/kwin*", True), ("Ordner darüber", HOME + "/.config/", True), ("ohne Schrägstrich vorn", ".config/kwinrulesrc", True),
                           ("mit Variable", "$HOME/.config/kwinrulesrc", True), ("Zeichenauswahl", HOME + "/.config/[^a]winrulesrc", True), ("etwas anderes", HOME + "/.config/kate*", False)):
    gleich("Ausgeschlossen: " + name, z.ausgeschlossen(HOME + "/.config/kwinrulesrc", muster), soll)
vorher = {".config/chrom": z.inhalt(HOME + "/.config/chrom")}
leg(HOME + "/.config/chrom/Cache/neu", "x")
gleich("Zwischenspeicher gelten nicht als Änderung", z.geaendert(HOME, vorher), [])


# --- Aus dem Archiv -----------------------------------------------------------------------------------
def paket_tar(*namen, inhalt=b"x" * 3000):
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w") as t:
        for x in namen:
            i = tarfile.TarInfo(x.rstrip("/"))
            ordner = x.endswith("/")
            i.type, i.size, i.mode = tarfile.DIRTYPE if ordner else tarfile.REGTYPE, 0 if ordner else len(inhalt), 0o755
            t.addfile(i, None if ordner else io.BytesIO(inhalt))
    return b.getvalue()


ALLE_LISTEN = ("etc/sicherung/ausschluss.txt", "etc/sicherung/container.txt", "etc/sicherung/system-ausnahmen.txt")
leg(T + "/a.txt", "# Text\n/daten/x\n\n")
leg(T + "/c.txt", "/daten/c\n")
leg(T + "/vermerk", z.listen_merken(T + "/a.txt", T + "/c.txt"))
leg(T + "/kaputt", "{")
leg(T + "/halb", '{"ausschluss.txt": []}')
GANZ, NUR_HOME, NUR_SYSTEM = {"ausschluss.txt": ["/daten/x"], "container.txt": ["/daten/c"], "system-ausnahmen.txt": ["/x"]}, {"ausschluss.txt": ["/daten/x"], "container.txt": ["/daten/c"]}, {"system-ausnahmen.txt": ["/x"]}
tar_gut = paket_tar("etc/a", *ALLE_LISTEN, "etc/z", inhalt=b"# Text\n/x\n\n")
for was, daten, vermerk, soll in (("alles da", tar_gut, "vermerk", GANZ), ("kein Vermerk zu diesem Stand: die Listen aus dem Systemteil beweisen nichts", tar_gut, "fehlt", NUR_SYSTEM),
                                  ("Vermerk beschädigt", tar_gut, "kaputt", NUR_SYSTEM), ("Vermerk halb", tar_gut, "halb", NUR_SYSTEM), ("kein Systemteil", b"", "vermerk", NUR_HOME),
                                  ("abgeschnitten", tar_gut[:700], "vermerk", NUR_HOME), ("nichts", b"", "fehlt", {})):
    gleich("Listen von damals: " + was, z.listen_aus("{}\n" + z.listen_lesen(io.BytesIO(daten), f"{T}/{vermerk}") + "\n"), soll)

ganzes = paket_tar("etc/hosts", "etc/cups/", "etc/cups/drucker.conf", "etc/cups/zwei.conf")
ohne_schluss = ganzes.rstrip(b"\0")
ohne_schluss = ganzes[:-(-len(ohne_schluss) // 512) * 512]
plan_sys = json.dumps({"stand": "a" * 64, "zeit": "1.1.", "systemstand": "b" * 64, "namen": ["x"], "pfade": [], "weg": [], "system": ["drucker"], "groesse": 1, "modus": "exakt", "behalten": []})
for was, daten, gut in (("gut", ganzes, True), ("abgeschnitten", ganzes[:5000], False), ("Kopf beschädigt", ganzes[:4100] + b"Z" * 1500 + ganzes[5600:], False), ("fehlt", paket_tar("etc/hosts"), False),
                        ("nach einer ganzen Datei abgeschnitten", ohne_schluss, False), ("Auspacken scheitert, eigene Ausnahmen fehlen", paket_tar("etc/cups/", "etc/cups/x", "etc/cups/x/y"), False),
                        ("mit eigenen Ausnahmen", paket_tar("etc/cups/", "etc/cups/drucker.conf", "etc/sicherung/", "etc/sicherung/system-ausnahmen.txt"), True)):
    ort = tempfile.mkdtemp()
    os.chdir(ort)
    sys.stdin = io.TextIOWrapper(io.BytesIO(daten))
    fertig_machen, z.fertig_machen = z.fertig_machen, lambda *a: None
    try:
        z.system_empfangen(plan_sys)
        ist = True
    except z.Problem:
        ist = False
    finally:
        z.fertig_machen, sys.stdin = fertig_machen, sys.__stdin__
    gleich("Systemteil " + was, ist, gut)
    os.chdir("/")
    shutil.rmtree(ort)
shutil.rmtree(T)

# Einteilung
damals = [(p, 100) for p in (
    "Dokumente/brief", "Bilder/.versteckt/a", ".ssh/id", ".gnupg/x", ".config/kwalletrc", ".local/share/kwalletd/kdewallet.kwl", ".bash_history", ".config/systemd/user/x.service",
    ".config/kwinrc", ".config/plasmashellrc", ".local/share/kscreen/x", ".bashrc", ".config/katerc", ".config/katevirc", ".config/kate/x", ".config/vlc/vlcrc", ".mozilla/firefox/p/places.sqlite",
    ".thunderbird/x/Mail/Inbox", ".config/chromium/Default/Bookmarks", ".local/share/kate/x", ".var/app/org.gimp.GIMP/config/x", "snap/btop/1/x", ".local/share/Trash/x")] + [(".config/gross/x", 30_000_000)]
g = {x["id"]: x for x in z.gruppen(damals, [(".config/kwinrulesrc", 1), (".config/vlc/neu", 1), ("Dokumente/neu", 1)])}
gleich("Gruppen", {k: x["pfade"] for k, x in g.items()}, {
    "plasma": [".config/kwinrc", ".config/plasmashellrc", ".local/share/kscreen"], "terminal": [".bashrc"], "prog:kate": [".config/kate", ".config/katerc"],
    "prog:katevi": [".config/katevirc"], "prog:vlc": [".config/vlc"], "daten:kate": [".local/share/kate"], "daten:mozilla": [".mozilla"], "daten:thunderbird": [".thunderbird"],
    "daten:chromium": [".config/chromium"], "daten:org.gimp.gimp": [".var/app/org.gimp.GIMP"], "daten:btop": ["snap/btop"], "daten:gross": [".config/gross"]})
gleich("Namen wie im Startmenü", [g[k]["name"] for k in ("prog:kate", "daten:mozilla", "daten:org.gimp.gimp", "daten:btop")], ["Kate", "Firefox", "GIMP", "btop"])
gleich("Später Angelegtes gehört nur bei festen Gruppen dazu", [x["weg"] for x in g.values() if x["weg"]], [[".config/kwinrulesrc"]])

arten = [z.gruppen([(".config/vlc/vlcrc", 1)], j)[0]["art"] for j in ([], [(".config/vlc/neu", 1)], [(".config/vlc/x.sqlite", 1)], [(".config/vlc/film", 30_000_000)])]
gleich("Daten, die erst seitdem da sind, zählen auch", arten, ["einstellungen", "einstellungen", "daten", "daten"])
T = tempfile.mkdtemp()
leg(T + "/.config/vlc/tief/x.sqlite", "x")
leg(T + "/.config/kate/rc", "x")
for i in range(5100):
    leg(f"{T}/.config/viele/{i}", "")
gleich("Nachsehen, was heute in den Ordnern liegt", {g["name"]: g["art"] for g in z.gruppen([(".config/vlc/a", 1), (".config/kate/rc", 1), (".config/viele/1", 1)], z.heute(T))},
       {"VLC": "daten", "Kate": "einstellungen", "viele": "daten"})
shutil.rmtree(T)

# Pläne: nur Einstellungen im Home, nie Schlüssel, Dokumente oder Fremdes
plan = {"stand": "a" * 64, "zeit": "1.1.", "systemstand": "", "namen": ["x"], "pfade": [".config/katerc"], "weg": [], "system": [], "groesse": 1, "modus": "exakt", "behalten": []}
z.plan_pruefen(json.dumps(plan))
for schlecht in ({"pfade": ["Dokumente"]}, {"pfade": [".ssh"]}, {"pfade": [".config"]}, {"pfade": [".config/../.ssh"]}, {"pfade": ["/etc"]}, {"pfade": [".config/kwalletrc"]}, {"weg": [".config/katerc"]},
                 {"pfade": []}, {"system": ["sudo"]}, {"system": ["netz"]}, {"stand": "latest"}, {"stand": "--repo=x"}, {"pfade": [".local/share/keyrings"]}, {"weg": ["Bilder"]}, {"pfade": 3}, {"modus": "egal"}, {"behalten": [".config/katerc"]},
                 {"modus": "behalten", "behalten": [".ssh/id"]}, {"modus": "behalten", "behalten": [".config/katerc/../x"]}):
    try:
        z.plan_pruefen(json.dumps({**plan, **schlecht}))
        sys.exit(f"Plan angenommen: {schlecht}")
    except z.Problem:
        pass
gleich("Meldungen nennen den Desktop kurz", z.plan_machen([{"name": z.FEST[0][1], "pfade": [], "weg": [], "groesse": 0}], ["netz"], "", "", "")["namen"], ["KDE Plasma", "WLAN- und VPN-Zugänge"])
# Hängt ein Teil: verständlicher Grund, und der andere wird gar nicht erst angefangen
laeufe = []


def haengt(*a, **k):
    laeufe.append(a)
    raise z.subprocess.TimeoutExpired("x", 7)


z.GRENZE, z.im_ort = 7, haengt
w = {"orte": {"system": "/a", "home": "/b"}, "benutzer": "root", "richtung": "vor"}
gleich("Hängt", (z.tauschen_lassen(w, "vor"), len(laeufe)), ("Es hat länger als 7 Sekunden gedauert.", 1))
gleich("Hängt beim Zurück: beide versuchen", (z.tauschen_lassen(w, "zurueck"), len(laeufe)), ("Es hat länger als 7 Sekunden gedauert.", 3))
# Systemteil passend zum Stand
S = [{"id": i, "time": f"2026-12-{t}+01:00", "hostname": h, "tags": [g]} for i, t, h, g in (
    ("h1", "10T05:00:00.123456789", "a", "home"), ("s1", "10T05:01:00", "a", "system"), ("s2", "10T05:00:30", "b", "system"), ("s3", "12T05:01:00", "a", "system"), ("h2", "14T05:00:00", "a", "home"),
    ("h0", "01T05:00:00", "a", "home"))]
gleich("Systemteil", [z.systemstand(S, i) for i in ("h1", "h2", "h0")], ["s1", "s3", ""])
print(f"alles in Ordnung, {n} Abbrüche an jeder Stelle")
