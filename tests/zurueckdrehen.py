#!/usr/bin/env python3
"""Einstellungen zurückdrehen: Der Austausch wird an jeder einzelnen Stelle abgebrochen, wie bei einem Stromausfall, und danach fortgesetzt."""
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
os.environ["RESTWELL_SPRACHE"] = "de"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "paket"))
import zurueckdrehen as z  # noqa: E402

T = tempfile.mkdtemp()
PUNKTE = [{"pfad": ".config/a", "neu": True}, {"pfad": ".config/ordner", "neu": True}, {"pfad": ".config/spaeter-dazu", "neu": False}, {"pfad": ".neu/tief/b", "neu": True},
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


echt = {n: getattr(os, n) for n in ("rename", "replace", "fsync", "open", "makedirs")}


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
        setattr(os, n, ersatz(n))
    try:
        gut = z.Austausch(ort).laufen()
        return zahl[0], gut
    except Strom:
        return None, None
    finally:
        for n, f in echt.items():
            setattr(os, n, f)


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

# Gesperrt: Vorgemerktes wird nicht mehr ausgeführt, Angefangenes und Rückgängig dagegen schon
T = tempfile.mkdtemp()
z.MARKE_ORT, z.MARKE, z.LAGE = T, T + "/wartet", T + "/stand.json"
for richtung, versuche, getauscht, danach in (("vor", 0, [], "gesperrt"), ("vor", 1, ["vor"], "eingespielt"), ("zurueck", 0, ["zurueck"], "zurueck")):
    laeufe = []
    z.tauschen_lassen = lambda w, r, _l=laeufe: _l.append(r) or ""
    leg(z.MARKE, json.dumps({"benutzer": "x", "orte": {"home": "/x"}, "versuche": versuche, "richtung": richtung, "namen": ["Kate"], "stand": "1.1."}))
    z.start()
    gleich(f"Sperre: {richtung}, {versuche} Versuche", (laeufe, z.lage()["lage"], os.path.exists(z.MARKE)), (getauscht, danach, False))
    gleich("Meldung sagt es", "vorübergehend gesperrt" in z.lage_text(z.lage()), danach == "gesperrt")
shutil.rmtree(T)
aus = subprocess.run([sys.executable, z.HIER, "fragen", "x"], capture_output=True, text=True, check=False)
gleich("Im Terminal gesperrt", (aus.returncode, aus.stderr.strip()), (1, z.GESPERRT))
print(f"alles in Ordnung, {n} Abbrüche an jeder Stelle")
