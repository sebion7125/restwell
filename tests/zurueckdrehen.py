#!/usr/bin/env python3
"""Einstellungen zurückdrehen: Der Austausch wird an jeder einzelnen Stelle abgebrochen, wie bei einem Stromausfall, und danach fortgesetzt."""
import contextlib
import json
import os
import shutil
import sys
import tempfile

sys.dont_write_bytecode = True
os.environ["RESTWELL_SPRACHE"] = "de"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "paket"))
import zurueckdrehen as z  # noqa: E402

T = tempfile.mkdtemp()
PUNKTE = [{"pfad": ".config/a", "neu": True, "ganz": True}, {"pfad": ".config/ordner", "neu": True, "ganz": True}, {"pfad": ".config/spaeter-dazu", "neu": False}, {"pfad": ".neu/tief/b", "neu": True},
          {"pfad": ".verweis", "neu": True}, {"pfad": ".gibtsnicht", "neu": False}]


class Strom(BaseException):
    pass


def leg(pfad, text):
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    with open(pfad, "w", encoding="utf-8") as f:
        f.write(text)


def aufbau():
    shutil.rmtree(T, ignore_errors=True)
    home, ort = T + "/home", T + "/home/.local/state/z"
    leg(home + "/.config/a", "alt a")
    leg(home + "/.config/ordner/x", "alt x")
    leg(home + "/.config/ordner/nur-alt", "bleibt")
    leg(home + "/.config/spaeter-dazu", "neuer als der Stand")
    leg(home + "/Dokumente/brief", "nie anfassen")
    os.symlink("/etc/passwd", home + "/.verweis")
    leg(ort + "/neu/.config/a", "neu a")
    leg(ort + "/neu/.config/ordner/x", "neu x")
    leg(ort + "/neu/.neu/tief/b", "neu b")
    os.symlink("/etc/hosts", ort + "/neu/.verweis")
    leg(ort + "/plan.json", json.dumps({"basis": home, "punkte": PUNKTE}))
    return home, ort


def bild(home):
    aus = {}
    for d, _, dateien in os.walk(home):
        if "/.local" in d:
            continue
        for n in dateien:
            p = os.path.join(d, n)
            aus[os.path.relpath(p, home)] = os.readlink(p) if os.path.islink(p) else open(p, encoding="utf-8").read()
    return aus


WO = {n: os for n in ("replace", "fsync", "open", "makedirs", "mkdir", "link", "symlink", "sync")} | {"umbenennen": z}
echt = {n: getattr(m, n) for n, m in WO.items()}


def lauf(ort, stopp=None, art=Strom, vorher=True):
    """Bricht beim soundsovielten Handgriff ab, wahlweise davor oder direkt danach. Rückgabe: Zahl der Handgriffe oder None"""
    zahl = [0]

    def ersatz(name):
        def f(*a, **k):
            zahl[0] += 1
            if zahl[0] == stopp and vorher:
                raise art("weg")
            r = echt[name](*a, **k)
            if zahl[0] == stopp:
                raise art("weg")
            return r
        return f
    for n in echt:
        setattr(WO[n], n, ersatz(n))
    try:
        gut = z.Austausch(ort).laufen()
        return zahl[0], gut
    except Strom:
        return None, None
    finally:
        for n, f in echt.items():
            setattr(WO[n], n, f)


def gleich(was, ist, soll):
    if ist != soll:
        sys.exit(f"{was}: {ist} statt {soll}")


home, ort = aufbau()
ALT = bild(home)
NEU = {".config/a": "neu a", ".config/ordner/x": "neu x", ".neu/tief/b": "neu b", ".verweis": "/etc/hosts", "Dokumente/brief": "nie anfassen"}
schritte, gut = lauf(ort)
gleich("Austausch", (gut, bild(home)), (True, NEU))
gleich("noch einmal ändert nichts", (lauf(ort)[1], bild(home)), (True, NEU))
z.rueckgaengig_vormerken(ort)
zurueck, gut = lauf(ort)
gleich("Rückgängig", (gut, bild(home)), (True, ALT))

n = 0
for vorher in (True, False):
    for i in range(1, schritte + 1):      # Strom weg beim Austausch, einmal und gleich noch einmal beim Fortsetzen
        for zweites in (None, 1, 4, 9):
            home, ort = aufbau()
            lauf(ort, i, vorher=vorher)
            if zweites:
                lauf(ort, zweites, vorher=vorher)
            gleich(f"Strom weg bei {i}, {zweites}, fortgesetzt", (lauf(ort)[1], bild(home)), (True, NEU))
            n += 1
        home, ort = aufbau()      # derselbe Abbruch, aber danach lieber zurück
        lauf(ort, i, vorher=vorher)
        z.schreiben(ort + "/richtung", "zurueck")
        gleich(f"Strom weg bei {i}, zurück", (lauf(ort)[1], bild(home)), (True, ALT))
        n += 1
    for i in range(1, zurueck + 1):      # Strom weg beim Rückgängigmachen
        home, ort = aufbau()
        lauf(ort)
        z.rueckgaengig_vormerken(ort)
        lauf(ort, i, vorher=vorher)
        gleich(f"Strom weg beim Zurück bei {i}", (lauf(ort)[1], bild(home)), (True, ALT))
        n += 1

# Fehler statt Stromausfall (Platte voll, keine Rechte): von selbst alles wieder wie vorher, oder der nächste Start holt es nach
for i in range(1, schritte + 1):
    home, ort = aufbau()
    try:
        gut = lauf(ort, i, OSError)[1]
    except (OSError, z.Problem):
        gut = None
    if gut is None:
        gut = lauf(ort)[1]
    gleich(f"Fehler bei {i}", bild(home), NEU if gut else ALT)
    n += 1

# Ein Programm hat danach etwas gelöscht oder angelegt, dann Rückgängig mit Stromausfall an jeder Stelle, auch nach dem Ergebnis noch einmal
def geloescht(h):
    os.unlink(h + "/.config/a")
    shutil.rmtree(h + "/.config/ordner")


def angelegt(h):
    leg(h + "/.config/spaeter-dazu", "neu angelegt")
    shutil.rmtree(h + "/.neu")


for aendern in (geloescht, angelegt):
    for vorher in (True, False):
        for i in range(1, zurueck + 8):
            home, ort = aufbau()
            lauf(ort)
            aendern(home)
            z.rueckgaengig_vormerken(ort)
            lauf(ort, i, vorher=vorher)
            for _ in 1, 2:
                gleich(f"{aendern.__name__}, Strom weg beim Zurück bei {i}", (lauf(ort)[1], bild(home)), (True, ALT))
            n += 1

# Verknüpfungen auf dem Weg: fremde Dateien bleiben unberührt, schon beim Holen und noch einmal unmittelbar vor dem Austausch
def umgelenkt(home):
    os.rename(home + "/.config", home + "/Dokumente/echt")
    os.symlink("Dokumente/echt", home + "/.config")


home, ort = aufbau()
umgelenkt(home)
vor_bild = bild(home + "/Dokumente")
for tun in (lambda: z.fertig_machen(ort, home, [".config/a"], []), lambda: z.Austausch(ort).laufen()):
    try:
        tun()
        sys.exit("Verknüpfung wurde nicht bemerkt")
    except z.Problem as x:
        gleich("Verknüpfung: Grund und nichts geändert", ("Verknüpfung" in str(x), bild(home + "/Dokumente")), (True, vor_bild))
z.schreiben(ort + "/richtung", "zurueck")
gleich("Verknüpfung: danach sauber beendet", (z.Austausch(ort).laufen(), bild(home + "/Dokumente")), (True, vor_bild))
home, ort = aufbau()
shutil.move(ort + "/neu/.config", ort + "/neu/anders")
os.symlink("anders", ort + "/neu/.config")
try:
    z.Austausch(ort).laufen()
    sys.exit("Verknüpfung aus dem Archiv wurde nicht bemerkt")
except z.Problem:
    gleich("Verknüpfung aus dem Archiv", bild(home), ALT)

for art in ("neu", "alt", "spaeter"):      # auch die Ablage selbst
    home, ort = aufbau()
    if art == "neu":
        os.rename(ort + "/neu", home + "/Dokumente/neu")
    os.symlink(home + "/Dokumente" + ("/neu" if art == "neu" else ""), ort + "/" + art)
    davor = bild(home)
    try:
        z.Austausch(ort).laufen()
        sys.exit(f"Verknüpfung {art} wurde nicht bemerkt")
    except z.Problem:
        gleich(f"Verknüpfung {art}", bild(home), davor)

# Was in einem Ordner fehlt, ohne dass feststeht, warum, bleibt an seinem Platz. Strom weg an jeder Stelle, hin und zurück
def ordner_aufbau(ganz):
    shutil.rmtree(T, ignore_errors=True)
    home, ort = T + "/home", T + "/home/.local/state/z"
    for n, t in (("rc", "heute"), ("wichtig", "nur hier"), ("Cache/x", "ausgeschlossen"), ("tief/a", "heute"), ("tief/b", "nur hier"), ("dazu/neu", "nur hier"), ("zwischen/CACHEDIR.TAG", "x"), ("zwischen/y", "nur hier")):
        leg(f"{home}/.config/app/{n}", t)
    for n, t in (("rc", "damals"), ("tief/a", "damals"), ("tief/weg", "damals"), ("zwischen/CACHEDIR.TAG", "x")):
        leg(f"{ort}/neu/.config/app/{n}", t)
    leg(ort + "/plan.json", json.dumps({"basis": home, "ausschluss": home + "/.config/**/Cache", "punkte": [{"pfad": ".config/app", "neu": True, "ganz": ganz}]}))
    return home, ort


for ganz in (False, True):
    home, ort = ordner_aufbau(ganz)
    VOR = bild(home)
    if not ganz:
        VOR_OFFEN = VOR
    SOLL = {".config/app/" + k: v for k, v in {"rc": "damals", "tief/a": "damals", "tief/weg": "damals", "Cache/x": "ausgeschlossen", "zwischen/CACHEDIR.TAG": "x", "zwischen/y": "nur hier",
                                              **({} if ganz else {"wichtig": "nur hier", "tief/b": "nur hier", "dazu/neu": "nur hier"})}.items()}
    hin, gut = lauf(ort)
    gleich("Unklares bleibt", (gut, bild(home)), (True, SOLL))
    z.rueckgaengig_vormerken(ort)
    her, gut = lauf(ort)
    gleich("Unklares bleibt, rückgängig", (gut, bild(home)), (True, VOR))
    for vorher in (True, False):
        for i in range(1, max(hin, her) + 1):
            home, ort = ordner_aufbau(ganz)
            lauf(ort, i, vorher=vorher)
            gleich(f"Unklares, Strom weg bei {i}", (lauf(ort)[1], bild(home)), (True, SOLL))
            z.rueckgaengig_vormerken(ort)
            lauf(ort, i, vorher=vorher)
            for _ in 1, 2:
                gleich(f"Unklares, Strom weg beim Zurück bei {i}", (lauf(ort)[1], bild(home)), (True, VOR))
            home, ort = ordner_aufbau(ganz)
            lauf(ort, i, vorher=vorher)
            z.schreiben(ort + "/richtung", "zurueck")
            gleich(f"Unklares, Strom weg bei {i}, zurück", (lauf(ort)[1], bild(home)), (True, VOR))
            home, ort = ordner_aufbau(ganz)      # Fehler statt Stromausfall
            try:
                gut = lauf(ort, i, OSError, vorher)[1]
            except (OSError, z.Problem):
                gut = lauf(ort)[1]
            gleich(f"Unklares, Fehler bei {i}", bild(home), SOLL if gut else VOR)
            n += 4
home, ort = ordner_aufbau(False)      # Das Programm löscht, ändert und lenkt um. Rückgängig bringt trotzdem alles wie vorher, das Geänderte liegt in neu
lauf(ort)
os.unlink(home + "/.config/app/wichtig")
with open(home + "/.config/app/dazu/neu", "r+", encoding="utf-8") as f:
    f.write("ANDERS")
shutil.rmtree(home + "/.config/app/tief")
leg(home + "/Dokumente/b", "fremd")
os.symlink(home + "/Dokumente", home + "/.config/app/tief")
z.rueckgaengig_vormerken(ort)
lauf(ort)
gleich("Danach Gelöschtes und Geändertes ist wieder wie vorher", bild(home), {**VOR_OFFEN, "Dokumente/b": "fremd"})
gleich("Geändertes liegt im Zwischenordner", open(ort + "/neu/.config/app/dazu/neu", encoding="utf-8").read(), "ANDERSer")

# Kopien: Inhalt, Rechte, Zeiten, Verknüpfungen. Über der Grenze ein zweiter Name, damit es schnell geht und kein Platz fehlt
for grenze, geteilt in ((z.KOPIE_MAX, False), (3, True)):
    home, ort = ordner_aufbau(False)
    q = home + "/.config/app/dazu"
    os.chmod(q + "/neu", 0o640)
    os.symlink("neu", q + "/verweis")
    os.mkfifo(q + "/pipe")
    os.utime(q + "/neu", (1000, 2000))
    os.chmod(q, 0o500)
    alte_grenze, z.KOPIE_MAX, teilen, z.teilen = z.KOPIE_MAX, grenze, z.teilen, lambda *a: False
    gleich("Kopieren", lauf(ort)[1], True)
    z.KOPIE_MAX, z.teilen = alte_grenze, teilen
    a, b = os.stat(ort + "/alt/.config/app/dazu/neu"), os.stat(q + "/neu")
    gleich("Kopie", (oct(b.st_mode), b.st_mtime, a.st_ino == b.st_ino, os.readlink(q + "/verweis"), oct(os.stat(q).st_mode & 0o777), sorted(os.listdir(q))),
           ("0o100640", 2000, geteilt, "neu", "0o500", ["neu", "verweis"]))
    for x in (q, ort + "/alt/.config/app/dazu"):
        os.chmod(x, 0o700)

# Im letzten Augenblick entsteht am Ziel eine Datei: nie überschreiben, sondern alles zurück
home, ort = aufbau()
umbenennen = z.umbenennen


def dazwischen(von, nach):
    if von.endswith("/neu/.config/a"):
        leg(nach, "gerade entstanden")
    umbenennen(von, nach)


z.umbenennen = dazwischen
gleich("Dazwischen entstanden: gescheitert", z.Austausch(ort).laufen(), False)
z.umbenennen = umbenennen
gleich("Dazwischen entstanden: alles wie vorher, das Neue aufgehoben", (bild(home), open(ort + "/spaeter/.config/a", encoding="utf-8").read()), (ALT, "gerade entstanden"))
CDLL = z.ctypes.CDLL
for ersatz_cdll in (CDLL, lambda *a, **k: object()):      # auch wo der Kern oder das Dateisystem das nicht kann
    z.ctypes.CDLL = ersatz_cdll
    leg(T + "/r/a", "a")
    leg(T + "/r/b", "b")
    try:
        z.umbenennen(T + "/r/a", T + "/r/b")
        sys.exit("überschrieben")
    except z.Problem:
        gleich("Nichts überschrieben", open(T + "/r/b", encoding="utf-8").read(), "b")
    z.umbenennen(T + "/r/a", T + "/r/c")
    gleich("Umbenannt", sorted(os.listdir(T + "/r")), ["b", "c"])
    shutil.rmtree(T + "/r")
z.ctypes.CDLL = CDLL

# Vormerkung und Anzeige: Strom weg an jeder Stelle des ganzen Startvorgangs. Danach stimmt die Anzeige, und Rückgängig geht
z.MARKE_ORT, z.MARKE, z.LAGE = T + "/marke", T + "/marke/wartet", T + "/lage"
echt_lassen, echt_run0 = z.tauschen_lassen, z.subprocess.run


def im_haus(w, richtung):
    for o in w["orte"].values():
        try:
            z.tauschen(o, richtung)
        except (OSError, z.Problem) as x:
            return str(x)
    return ""


z.tauschen_lassen, z.shutil.which = im_haus, lambda *a, **k: None
echt["unlink"], WO["unlink"] = os.unlink, os


def mit_stopp(tun, stopp, vorher):
    zahl = [0]

    def ersatz(name):
        def f(*a, **k):
            zahl[0] += 1
            if zahl[0] == stopp and vorher:
                raise Strom
            r = echt[name](*a, **k)
            if zahl[0] == stopp:
                raise Strom
            return r
        return f
    for x in echt:
        setattr(WO[x], x, ersatz(x))
    try:
        tun()
        return zahl[0]
    except Strom:
        return 0
    finally:
        for x, f in echt.items():
            setattr(WO[x], x, f)


def vormerkung():
    home, ort = aufbau()
    os.makedirs(z.MARKE_ORT)
    w = {"benutzer": "", "orte": {"system": ort}, "versuche": 0, "richtung": "vor", "namen": ["x"], "stand": "damals"}
    z.schreiben(z.MARKE, json.dumps(w))
    z.lage_schreiben("wartet", w)
    return home


vormerkung()
ganz = mit_stopp(z.start, 0, True)
for vorher in (True, False):
    for i in range(1, ganz + 1):
        home = vormerkung()
        mit_stopp(z.start, i, vorher)
        z.start()
        gleich(f"Start, Strom weg bei {i}", (z.lage()["lage"], os.path.exists(z.MARKE), bild(home)), ("eingespielt", False, NEU))
        geloescht(home)
        mit_stopp(z.rueckgaengig, i % 9, vorher)
        if not os.path.exists(z.MARKE):
            z.rueckgaengig()
        mit_stopp(z.start, i, vorher)
        z.start()
        gleich(f"Rückgängig, Strom weg bei {i}", (z.lage()["lage"], os.path.exists(z.MARKE), bild(home)), ("zurueck", False, ALT))
        n += 1
# Falsche Anzeige aus Testversion 31: Vormerkung weg, Anzeige noch "wartet"
for fertig in (True, False):
    home = vormerkung()
    w = z.lage()
    if fertig:
        z.start()
    else:
        os.unlink(z.MARKE)
    z.lage_schreiben("wartet", w)
    try:
        z.verwerfen()
        sys.exit("veraltete Anzeige nicht bemerkt")
    except z.Problem as x:
        gleich("Anzeige geheilt", (z.lage()["lage"], "veraltet" in str(x)), ("eingespielt" if fertig else "verworfen", True))
home = vormerkung()
w = z.lage()
z.start()
z.lage_schreiben("wartet", w)
z.rueckgaengig()
z.start()
gleich("Rückgängig trotz falscher Anzeige", (z.lage()["lage"], bild(home)), ("zurueck", ALT))
z.tauschen_lassen = echt_lassen

# Systemteil: beschädigt, unvollständig oder gut
import io  # noqa: E402
import tarfile  # noqa: E402


def paket_tar(*namen):
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w") as t:
        for x in namen:
            i = tarfile.TarInfo(x)
            i.type, i.size = (tarfile.DIRTYPE, 0) if x.endswith("/") else (tarfile.REGTYPE, 3000)
            i.name, i.mode = x.rstrip("/"), 0o755
            t.addfile(i, None if x.endswith("/") else io.BytesIO(b"x" * 3000))
    return b.getvalue()


ganzes = paket_tar("etc/hosts", "etc/cups/", "etc/cups/drucker.conf", "etc/cups/zwei.conf")
ohne_schluss = ganzes.rstrip(b"\0")
ohne_schluss = ganzes[:-(-len(ohne_schluss) // 512) * 512]
plan_sys = json.dumps({"stand": "a" * 64, "zeit": "1.1.", "systemstand": "b" * 64, "namen": ["x"], "pfade": [], "weg": [], "system": ["drucker"], "groesse": 1})
for was, daten, gut in (("gut", ganzes, True), ("abgeschnitten", ganzes[:5000], False), ("Kopf beschädigt", ganzes[:4100] + b"Z" * 1500 + ganzes[5600:], False), ("fehlt", paket_tar("etc/hosts"), False),
                        ("nach einer ganzen Datei abgeschnitten", ohne_schluss, False), ("Auspacken scheitert, eigene Ausnahmen fehlen", paket_tar("etc/cups/", "etc/cups/x", "etc/cups/x/y"), False),
                        ("mit eigenen Ausnahmen", paket_tar("etc/cups/", "etc/cups/drucker.conf", "etc/sicherung/", "etc/sicherung/system-ausnahmen.txt"), True)):
    shutil.rmtree(z.MARKE_ORT)
    os.makedirs(z.MARKE_ORT)
    sys.stdin = io.TextIOWrapper(io.BytesIO(daten))
    try:
        fertig_machen, z.fertig_machen = z.fertig_machen, lambda *a: None
        with open(os.devnull, "w", encoding="ascii") as still, contextlib.redirect_stdout(still):
            z.system_empfangen(plan_sys)
        ist = True
    except z.Problem:
        ist = False
    finally:
        z.fertig_machen, sys.stdin = fertig_machen, sys.__stdin__
    gleich("Systemteil " + was, (ist, len(os.listdir(z.MARKE_ORT))), (gut, int(gut)))

# Inzwischen Geändertes geht beim Rückgängigmachen nicht verloren
home, ort = aufbau()
lauf(ort)
leg(home + "/.config/a", "danach geändert")
leg(home + "/.config/spaeter-dazu", "neu angelegt")
z.rueckgaengig_vormerken(ort)
lauf(ort)
gleich("Rückgängig nach Änderungen", bild(home), ALT)
gleich("Änderungen aufgehoben", (open(ort + "/neu/.config/a", encoding="utf-8").read(), open(ort + "/spaeter/.config/spaeter-dazu", encoding="utf-8").read()), ("danach geändert", "neu angelegt"))
home, ort = aufbau()
shutil.rmtree(ort + "/neu/.neu")
try:
    z.Austausch(ort).laufen()
    sys.exit("unvollständiger Zwischenordner wurde benutzt")
except z.Problem:
    gleich("unvollständig: nichts geändert", bild(home), ALT)
for p in ("../x", "/etc/passwd", "a/../../b", "", "a//b"):
    leg(ort + "/plan.json", json.dumps({"basis": home, "punkte": [{"pfad": p, "neu": False}]}))
    try:
        z.Austausch(ort)
        sys.exit(f"Pfad {p} angenommen")
    except z.Problem:
        pass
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

# Fehlt etwas im Stand, geht es nur weg, wenn es das damals nachweislich nicht gab
H, ST = "/home" + "/x", [{"id": "h", "time": "2026-12-10T05:00:00+01:00", "tags": ["home"], "paths": ["/home" + "/x"]}, {"id": "s", "time": "2026-12-10T05:01:00+01:00", "tags": ["system"]}]
LISTE = "# nichts\n*.gguf\n" + H + "/.cache\n" + H + "/.config/**/Cache\n"


def beleg(aus=LISTE, damals=(), sys_id="s", container=(), da=("/.config/kwinrc",), system=(), **k):
    return z.belegt(H, "h", sys_id, [{**ST[0], **k}, {**ST[1], **dict(system)}], {H + "/.config", *(H + x for x in da), *damals}, aus, container, [".config/kwinrulesrc"])


JA = [".config/kwinrulesrc"]
gleich("Vollständiger Stand: war damals nicht da", beleg(), JA)
for was, ist in {"unvollständig": beleg(tags=["home", "unvollstaendig"]), "unbestätigt": beleg(tags=["home", "unbestaetigt"]), "nur ein Ordner in der Cloud": beleg(paths=[H + "/.config/kwinrc"]),
                 "einzeln ausgewählt": beleg(paths=[H + "/.config/kwinrulesrc"]), "doch vorhanden": beleg(damals=[H + "/.config/kwinrulesrc"]), "Container": beleg(container=[H + "/.config/kwinrulesrc"]), "in einem Container-Ordner": beleg(container=[H + "/.config/"]),
                 "Ordner war leer, vielleicht ein Laufwerk": beleg(da=()), "nur die Marke gesichert": beleg(da=("/.config/CACHEDIR.TAG",)), "Systemteil unvollständig": beleg(system={"tags": ["system", "unvollstaendig"]}),
                 "kein Systemteil": beleg(sys_id=""), "Systemteil von früher": beleg(time="2026-12-11T05:00:00+01:00"), "Name ausgeschlossen": beleg(aus="KWINrules*"),
                 "Pfad ausgeschlossen": beleg(aus=H + "/.config/kwin*"), "Ordner darüber": beleg(aus=H + "/.config/"), "ohne Schrägstrich vorn": beleg(aus=".config/kwinrulesrc"),
                 "mit Variable": beleg(aus="$HOME/.config/kwinrulesrc"), "Zeichenauswahl": beleg(aus=H + "/.config/[^a]winrulesrc")}.items():
    gleich("Bleibt: " + was, ist, [])
gleich("Bestätigt durch Vermerk", z.belegt(H, "h", "s", [{**ST[0], "tags": ["home", "unbestaetigt"]}, ST[1], {"id": "v", "time": ST[1]["time"], "tags": ["vollstaendig-h"]}],
                                           {H + "/.config/kwinrc"}, LISTE, [], JA), JA)

# Pläne: nur Einstellungen im Home, nie Schlüssel, Dokumente oder Fremdes
plan = {"stand": "a" * 64, "zeit": "1.1.", "systemstand": "", "namen": ["x"], "pfade": [".config/katerc"], "weg": [], "system": [], "groesse": 1}
z.plan_pruefen(json.dumps(plan))
for schlecht in ({"pfade": ["Dokumente"]}, {"pfade": [".ssh"]}, {"pfade": [".config"]}, {"pfade": [".config/../.ssh"]}, {"pfade": ["/etc"]}, {"pfade": [".config/kwalletrc"]}, {"weg": [".config/katerc"]},
                 {"pfade": []}, {"system": ["sudo"]}, {"system": ["netz"]}, {"stand": "latest"}, {"stand": "--repo=x"}, {"pfade": [".local/share/keyrings"]}, {"weg": ["Bilder"]}, {"pfade": 3}):
    try:
        z.plan_pruefen(json.dumps({**plan, **schlecht}))
        sys.exit(f"Plan angenommen: {schlecht}")
    except z.Problem:
        pass
gleich("Meldungen nennen den Desktop kurz", z.plan_machen([{"name": z.FEST[0][1], "pfade": [], "weg": [], "groesse": 0}], ["netz"], "", "", "")["namen"], ["KDE Plasma", "WLAN- und VPN-Zugänge"])
# Hängt ein Teil: verständlicher Grund, und der andere wird gar nicht erst angefangen
z.GRENZE, laeufe, echt_run = 7, [], z.subprocess.run
def haengt(a, **k):
    laeufe.append(a[-1])
    raise z.subprocess.TimeoutExpired(a, 7)
z.subprocess.run = haengt
gleich("Hängt", (z.tauschen_lassen({"orte": {"system": "/a", "home": "/b"}, "benutzer": "root"}, "vor"), len(laeufe)), ("Es hat länger als 7 Sekunden gedauert.", 1))
gleich("Hängt beim Zurück: beide versuchen", (z.tauschen_lassen({"orte": {"system": "/a", "home": "/b"}, "benutzer": "root"}, "zurueck"), len(laeufe)), ("Es hat länger als 7 Sekunden gedauert.", 3))
z.subprocess.run = echt_run
# Systemteil passend zum Stand
S = [{"id": i, "time": f"2026-12-{t}+01:00", "hostname": h, "tags": [g]} for i, t, h, g in (
    ("h1", "10T05:00:00.123456789", "a", "home"), ("s1", "10T05:01:00", "a", "system"), ("s2", "10T05:00:30", "b", "system"), ("s3", "12T05:01:00", "a", "system"), ("h2", "14T05:00:00", "a", "home"),
    ("h0", "01T05:00:00", "a", "home"))]
gleich("Systemteil", [z.systemstand(S, i) for i in ("h1", "h2", "h0")], ["s1", "s3", ""])
print(f"alles in Ordnung, {n} Abbrüche an jeder Stelle")
