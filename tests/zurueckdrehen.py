#!/usr/bin/env python3
"""Zurückdrehen von Einstellungen: der ganze Ablauf vom Archiv über Vormerken, Start, Rückgängig, Reparatur und Löschen, ohne root nachgestellt.
Den Austausch selbst prüft austausch.py, die Reihenfolge schritte.py, echte Neustarts tests/vm/zurueckdrehen.sh.  Aufruf: zurueckdrehen.py [ablauf | strom | auswahl | garantien NR/VON]"""
import contextlib
import io
import json
import os
import random
import shutil
import subprocess
import sys
import tarfile
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "paket"))
import zurueckdrehen as z      # noqa: E402

TEIL = (sys.argv[1:] + ["alles"])[0]
zahl = 0


def leg(pfad, text):
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    with open(pfad, "w", encoding="utf-8") as f:
        f.write(text)


def lies(pfad):
    with open(pfad, encoding="utf-8") as f:
        return f.read()


def gleich(was, ist, soll):
    if ist != soll:
        sys.exit(f"{was}:\n  {ist}\nstatt\n  {soll}")


def bild(ort):
    return {os.path.relpath(os.path.join(o, n), ort): lies(os.path.join(o, n)) for o, _, d in os.walk(ort) for n in d if not os.path.islink(os.path.join(o, n))}


# --- Der ganze Ablauf ---------------------------------------------------------------------------------
class Strom(BaseException):
    pass


ICH = z.pwd.getpwuid(os.getuid()).pw_name
HEUTE = {".config/katerc": "heute", ".config/kate/x": "heute", ".config/kate/dazu": "dazu", ".config/vlc/vlcrc": "vlc heute", "Dokumente/brief": "Brief"}
DAMALS = {".config/katerc": "damals", ".config/kate/x": "damals", ".config/vlc/vlcrc": "vlc damals"}
ZURUECK = {".config/katerc": "damals", ".config/kate/x": "damals", ".config/vlc/vlcrc": "vlc heute", "Dokumente/brief": "Brief"}
echt = {"chown": os.chown, "im_ort": z.im_ort, "oeffnen": z.oeffnen, "getpwnam": z.pwd.getpwnam, "arbeiten": z.arbeiten, "lesen": z.dateien.lesen, "schreiben": z.dateien.schreiben, "which": shutil.which}
vor_arbeit = lambda art, was: None      # noqa: E731


def im_haus(benutzer, art, nr, *befehl, frueher=False, dazu=(), **k):
    """Wie im_ort, aber im selben Prozess, damit sich alles unterbrechen lässt"""
    aus, rc, hier, alt = io.StringIO(), 0, os.open(".", os.O_RDONLY), (sys.argv, sys.stdin)
    fd = z.ort_oeffnen(benutzer, art, nr, frueher)
    if befehl[0] == "arbeiten":
        vor_arbeit(art, befehl[1])
    os.fchdir(fd)
    os.close(fd)
    sys.argv = ["x", *befehl]
    if "input" in k:
        sys.stdin = io.StringIO(k["input"])
    elif befehl[0] == "system-auspacken":
        sys.stdin = io.TextIOWrapper(io.BytesIO(os.read(0, 10_000_000)))
    try:
        with contextlib.redirect_stdout(aus):
            z.main()
    except SystemExit as x:
        rc = 1
        fehler.append(str(x.code))
    finally:
        sys.argv, sys.stdin = alt
        os.fchdir(hier)
        os.close(hier)
    return type("P", (), {"returncode": rc, "stdout": aus.getvalue(), "stderr": ""})


fehler, uhr = [], [0]


def paket(ort, was):
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w", format=tarfile.GNU_FORMAT) as t:
        ordner = set()
        for p, w in was.items():
            teile = p.split("/")
            for i in range(1, len(teile)):
                o = "/".join(teile[:i])
                if o not in ordner:
                    ordner.add(o)
                    x = tarfile.TarInfo(ort + o)
                    x.type, x.mode = tarfile.DIRTYPE, 0o755
                    t.addfile(x)
            x = tarfile.TarInfo(ort + p)
            x.size, x.mode = len(w), 0o644
            t.addfile(x, io.BytesIO(w.encode()))
    return b.getvalue()


def neu_anfangen():
    global T, HOME, vor_arbeit
    vor_arbeit = lambda art, was: None      # noqa: E731
    os.chdir("/")
    with contextlib.suppress(NameError):
        shutil.rmtree(T, ignore_errors=True)
    T = tempfile.mkdtemp()
    HOME = T + "/heim"
    os.environ["HOME"] = HOME
    z.ABLAGE, z.FRUEHER, z.SYSTEM_BASIS = T + "/ablage", T + "/frueher", T + "/wurzel/"
    os.makedirs(z.ABLAGE)
    for p, w in HEUTE.items():
        leg(f"{HOME}/{p}", w)
    leg(T + "/wurzel/etc/cups/drucker", "drucker heute")
    z.pwd.getpwnam = lambda n: type("K", (), {"pw_dir": HOME, "pw_uid": os.getuid(), "pw_gid": os.getgid(), "pw_name": n})
    z.oeffnen = lambda pfad, ab=None, wer=(): os.open(pfad, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=ab)
    os.chown = lambda *a, **k: None
    z.im_ort = im_haus
    shutil.which = lambda *a, **k: None      # kein restorecon
    z.boot = lambda: f"start-{uhr[0]}"


def ein_plan(pfade=(".config/katerc", ".config/kate"), weg=(), system=("drucker",), **mehr):
    return json.dumps({"stand": "a" * 64, "zeit": "1.1.", "systemstand": "b" * 64, "namen": ["Kate"], "pfade": list(pfade), "weg": list(weg), "system": list(system), "groesse": 1, "modus": "exakt", "behalten": [], **mehr})


def eingabe(daten):
    """Wie eine Pipe auf der Standardeingabe, auch für tar"""
    with tempfile.TemporaryFile() as f:
        f.write(daten)
        f.flush()
        f.seek(0)
        os.dup2(f.fileno(), 0)


def still(tun, *a):
    """(Ausgabe, 0 oder Fehlertext)"""
    aus, rc = io.StringIO(), 0
    try:
        with contextlib.redirect_stdout(aus):
            tun(*a)
    except SystemExit as x:
        rc = x.code
    except z.Problem as x:
        rc = str(x)
    return aus.getvalue(), rc


def holen(p=None, home=DAMALS, system=None):
    p = p or ein_plan()
    nr = z.neue_kennung()
    d = json.loads(p)
    if d["pfade"]:
        eingabe(paket("./", {k: w for k, w in home.items() if any((k + "/").startswith(x + "/") for x in d["pfade"])}))
        aus, rc = still(z.holen, ICH, nr, "home", p)
        if rc:
            return rc
    if d["system"]:
        eingabe(system or paket("", {"etc/cups/drucker": "drucker damals", "etc/hosts": "x"}))
        aus, rc = still(z.holen, ICH, nr, "system", p)
        if rc:
            return rc
    return still(z.vormerken, ICH, nr, p, "5", "")[1]


def neustart():
    uhr[0] += 1
    z.start()
    if os.path.exists(z.datei("originale")):
        z.originale()


def lagen():
    return [(s["nr"], s["lage"]) for s in z.register()], z.lage()["lage"], os.path.exists(z.datei("wartet"))


def aktiv():
    b = bild(HOME)
    return {k: w for k, w in b.items() if not k.startswith((".local", "Wiederhergestellt"))}, lies(T + "/wurzel/etc/cups/drucker")


def orte():
    """Was in der Ablage wirklich liegt"""
    aus = []
    for o in HOME + "/.local/state/sicherung/ablage", z.ABLAGE + "/system":
        aus += [n for n in (os.listdir(o) if os.path.isdir(o) else []) if n != "CACHEDIR.TAG"]
    return len(aus)


VORHER = {k: w for k, w in HEUTE.items()}


def ablauf():
    global vor_arbeit
    neu_anfangen()
    gleich("Holen und vormerken", holen(), 0)
    gleich("Noch nichts geändert", aktiv(), (VORHER, "drucker heute"))
    gleich("Vorgemerkt", lagen(), ([], "wartet", True))
    gleich("Zweimal vormerken geht nicht", "schon etwas vorgemerkt" in still(z.nichts_vorgemerkt)[1], True)
    z.verwerfen()
    gleich("Verworfen ist weg", (lagen(), orte()), (([], "verworfen", False), 0))
    holen()
    neustart()
    gleich("Ausgetauscht", (aktiv(), lagen()), ((ZURUECK, "drucker damals"), ([(1, "angewendet")], "eingespielt", False)))
    s = z.register()[0]
    gleich("Seitdem nichts geändert", (z.aenderungen(s), z.system_geaendert(s, s["wechsel"][-1])), ([], []))
    gleich("Originale liegen noch da", z.auftrag(ICH, "home", s["wechsel"][0]["id"], "einmalig"), [])
    neustart()
    gleich("Nach dem nächsten Neustart sind überzählige Originale weg", [os.path.exists(f"{HOME}/.local/state/sicherung/ablage/{s['wechsel'][0]['id']}/{x}") for x in ("tausch/.config/katerc", "getauscht", "sicher/.config/katerc")], [False, False, True])
    # Geändert, rückgängig, wieder angewendet
    leg(HOME + "/.config/katerc", "später")
    os.chmod(HOME + "/.config/kate", 0o700)
    leg(HOME + "/.config/kate/neu", "neu")
    leg(T + "/wurzel/etc/cups/drucker", "drucker später")
    gleich("Änderungen werden genannt, auch Rechte an Ordnern", z.aenderungen(s), [(".config/kate", "geändert"), (".config/kate/neu", "neu"), (".config/katerc", "geändert")])
    aus, rc = still(z.wechseln, "1", "")
    gleich("Systemteil wird zuerst genannt", (rc, "/etc/cups/drucker" in aus, os.path.exists(z.datei("wartet"))), (4, True, False))
    gleich("Danach geht es", still(z.wechseln, "1", aus.splitlines()[0])[1], 0)
    neustart()
    gleich("Rückgängig", (aktiv(), lagen()), ((VORHER, "drucker heute"), ([(1, "rueckgaengig")], "zurueck", False)))
    leg(HOME + "/.config/katerc", "heute, weiter bearbeitet")
    gleich("Wieder anwenden", still(z.wechseln, "1", "")[1], 0)
    neustart()
    gleich("Wieder angewendet, samt eigenen Änderungen", (aktiv()[0][".config/katerc"], aktiv()[0][".config/kate/neu"], aktiv()[1]), ("später", "neu", "drucker später"))
    still(z.wechseln, "1", "")
    neustart()
    gleich("Und zurück zu dem, was unmittelbar davor galt", aktiv()[0][".config/katerc"], "heute, weiter bearbeitet")
    aus, rc = still(z.herausholen, "1")
    da = bild(aus.strip())
    gleich("Herausholen: zuletzt Aktives oben, Älteres darunter", (rc, da["config/katerc"], sorted({w for k, w in da.items() if k.startswith("Ältere") and k.endswith("katerc")})), (0, "später", ["heute", "heute, weiter bearbeitet", "später"]))
    gleich("Löschen", still(z.entfernen, "1", "")[1], 0)
    gleich("Alles weg, Aktives bleibt", (z.buch()["liste"], orte(), aktiv()[0][".config/katerc"], os.listdir(z.datei("inhalt"))), ([], 0, "heute, weiter bearbeitet", []))

    # Ein später geändertes Original wird vor dem Löschen genannt und lässt sich herausholen
    neu_anfangen()
    os.link(HOME + "/.config/katerc", HOME + "/Dokumente/zweiter")
    holen()
    neustart()
    gleich("Hardlink wird genannt", z.hardlinks(z.register()[0]), [".config/katerc"])
    leg(HOME + "/Dokumente/zweiter", "woanders geändert")
    neustart()
    aus, rc = still(z.entfernen, "1", "")
    gleich("Löschen nennt Einmaliges", (rc, ".config/katerc" in aus, len(z.register())), (4, True, 1))
    da = bild(still(z.herausholen, "1")[0].strip())
    gleich("Beides kommt heraus", (da["config/katerc"], da["Später geändert/config/katerc"]), ("heute", "woanders geändert"))
    gleich("Bestätigt gelöscht", (still(z.entfernen, "1", aus.splitlines()[0])[1], z.register(), lies(HOME + "/Dokumente/zweiter")), (0, [], "woanders geändert"))

    # Zweimal zurückgedreht, das Letzte rückgängig: Der erste Schritt nennt nur, was sich wirklich geändert hat
    for zwischendurch in False, True:
        neu_anfangen()
        holen()
        neustart()
        if zwischendurch:
            leg(HOME + "/.config/kate/x", "geändert")
            leg(T + "/wurzel/etc/cups/drucker", "geändert")
        holen(home={**DAMALS, ".config/katerc": "ganz früher"})
        neustart()
        for _ in range(3):      # rückgängig, wieder anwenden, rückgängig
            still(z.wechseln, "2", still(z.wechseln, "2", "")[0].split("\n")[0])
            neustart()
        s = z.register()[0]
        gleich(f"Danach geändert {zwischendurch}", (z.aenderungen(s), z.system_geaendert(s, s["wechsel"][-1])),
               ([(".config/kate/x", "geändert")], [["etc/cups/drucker", "geändert"]]) if zwischendurch else ([], []))

    # Heutig behalten, mit Änderung vor dem Neustart
    neu_anfangen()
    holen(ein_plan(modus="behalten", behalten=[".config/kate/dazu"]))
    leg(HOME + "/.config/kate/dazu", "dazu, geändert")
    neustart()
    gleich("Heutig behalten", aktiv()[0], {**ZURUECK, ".config/kate/dazu": "dazu, geändert"})

    # Jemand schreibt immer dazwischen: alles wie vorher, noch einmal versuchen oder verwerfen
    def stoeren(art, was):
        if (art, was) == ("home", "tauschen"):
            with open(HOME + "/.config/katerc", "a", encoding="utf-8") as f:
                f.write("!")
    neu_anfangen()
    holen()
    vor_arbeit = stoeren
    neustart()
    gleich("Gescheitert", (aktiv(), lagen(), z.lage()["nochmal"]), (({**VORHER, ".config/katerc": "heute!!"}, "drucker heute"), ([], "gescheitert", False), True))
    vor_arbeit = lambda art, was: None      # noqa: E731
    neustart()
    gleich("Von selbst geschieht nichts", lagen()[1:], ("gescheitert", False))
    gleich("Noch einmal", still(z.nochmal)[1], 0)
    neustart()
    gleich("Gelingt", (aktiv()[0], lagen()), (ZURUECK, ([(1, "angewendet")], "eingespielt", False)))
    neu_anfangen()
    holen()
    vor_arbeit = stoeren
    neustart()
    z.verwerfen()
    gleich("Gescheitertes verworfen", (lagen(), orte(), z.lage_text(z.lage())), (([], "verworfen", False), 0, ""))
    vor_arbeit = lambda art, was: None      # noqa: E731
    # Mit dem schon eingesetzten Ziel wurde gearbeitet: Das bleibt in der Ablage

    def bearbeiten(art, was):
        if (art, was) == ("home", "vergleichen"):
            leg(HOME + "/.config/kate/x", "schon bearbeitet")
            raise z.Problem("Störung")
    holen()
    vor_arbeit = bearbeiten
    neustart()
    vor_arbeit = lambda art, was: None      # noqa: E731
    gleich("Zurückgenommen, Bearbeitetes liegt in der Ablage", (aktiv()[0][".config/kate/x"], lagen(), z.lage()["nochmal"]), ("heute", ([(1, "verfallen")], "gescheitert", False), False))
    gleich("und lässt sich herausholen", "schon bearbeitet" in bild(still(z.herausholen, "1")[0].strip()).values(), True)
    gleich("Löschen nennt es", still(z.entfernen, "1", "")[1], 4)

    # Reparatur: beide Wege, und bis dahin sind andere Schritte an denselben Einstellungen gesperrt
    for womit in "", "kopie":
        neu_anfangen()
        holen(ein_plan(system=()))
        neustart()
        holen(ein_plan(system=()), {**DAMALS, ".config/katerc": "ganz früher"})
        kaputt = [True]

        def klemmt(art, was, kaputt=kaputt):
            if kaputt[0] and was in ("vergleichen", "zuruecktauschen"):
                raise z.Problem("klemmt")
        vor_arbeit = klemmt
        neustart()
        gleich("Reparatur nötig", (lagen(), os.path.exists(z.datei("reparatur"))), (([(1, "angewendet"), (2, "reparatur")], "reparatur", False), True))
        gleich("Rückgängig ist gesperrt", ("Reparatur" in still(z.wechseln, "1", "")[1], "Reparatur" in (holen(ein_plan(system=())) or "")), (True, True))
        gleich("Herausholen geht trotzdem", bild(still(z.herausholen, "2")[0].strip())["config/katerc"], "damals")
        gleich("Löschen nicht", "reparieren" in still(z.entfernen, "2", "")[1], True)
        gleich("Vormerken der Reparatur", still(z.reparieren, womit)[1], 0)
        if not womit:      # klemmt noch immer
            neustart()
            gleich("Reparatur scheitert noch einmal", lagen()[1:], ("reparatur", False))
            z.reparieren(womit)
        kaputt[0] = False
        neustart()
        gleich(f"Repariert {womit}", (aktiv()[0], lagen()[1:], os.path.exists(z.datei("reparatur")), dict(lagen()[0])[1]), (ZURUECK, ("repariert", False), False, "angewendet"))
        gleich("Danach geht Rückgängig wieder", still(z.wechseln, "1", "")[1], 0)
        neustart()
        gleich("Alles wie am Anfang", aktiv()[0], VORHER)

    # Eine offene Reparatur sperrt auch alles an anderen Einstellungen
    def klemmen(art, was):
        if was in ("vergleichen", "zuruecktauschen"):
            raise z.Problem("klemmt")
    neu_anfangen()
    holen(ein_plan(system=()))
    vor_arbeit = klemmen
    neustart()
    gleich("Andere Einstellungen warten auf die Reparatur", "Reparatur" in str(holen(ein_plan([".config/vlc"], system=()))), True)
    # Auch der Reparaturversuch scheitert. Der nächste setzt trotzdem den ursprünglichen Zustand ein, nicht die Mischung davor
    still(z.reparieren, "kopie")
    neustart()
    gleich("Reparaturversuch gescheitert", lagen()[1:], ("reparatur", False))
    vor_arbeit = lambda art, was: None      # noqa: E731
    gleich("Noch einmal mit der Kopie", still(z.reparieren, "kopie")[1], 0)
    neustart()
    gleich("Wirklich repariert", (aktiv()[0], lagen()[1:], os.path.exists(z.datei("reparatur"))), (VORHER, ("repariert", False), False))

    # Beschädigte geschützte Kopie: nicht verwenden, statt Fehlendes für nie vorhanden zu halten
    neu_anfangen()
    holen()
    neustart()
    os.unlink(f"{HOME}/.local/state/sicherung/ablage/{z.register()[0]['wechsel'][0]['id']}/sicher/.config/katerc")
    vor_arbeit = lambda art, was: None      # noqa: E731
    gleich("Beschädigte Kopie wird abgelehnt", (still(z.wechseln, "1", "")[1], "beschädigt" in fehler[-1], os.path.exists(z.datei("wartet")), aktiv()[0]), (1, True, False, ZURUECK))

    # Löschen klappt nicht ganz: bleibt sichtbar, hält nichts auf, geht später
    neu_anfangen()
    holen(ein_plan(system=()))
    neustart()
    loeschen, z.dateien.loeschen_in = z.dateien.loeschen_in, lambda *a: (_ for _ in ()).throw(PermissionError(1, "gesperrt"))
    rc = still(z.entfernen, "1", "")[1]
    z.dateien.loeschen_in = loeschen
    gleich("Nicht vollständig gelöscht", ("Nicht alles" in rc, z.eintrag_text(z.register()[0])[0], z.sperrgrund(z.register()[0]) != ""), (True, "Nicht vollständig gelöscht", True))
    gleich("Neues Zurückdrehen geht trotzdem", holen(ein_plan([".config/vlc"], system=())), 0)
    gleich("Zweiter Versuch", (still(z.entfernen, "1", "")[1], z.register()), (0, []))
    z.verwerfen()
    gleich("nichts übrig", orte(), 0)

    # Verstellte Uhr und zweimal in derselben Sekunde
    neu_anfangen()
    z.time.strftime, alt = (lambda f, *a: "2020-01-01_000000" if f == "%Y-%m-%d_%H%M%S" else alt(f, *a)), z.time.strftime
    for soll in "damals", "ganz früher":
        holen(ein_plan(system=()), {**DAMALS, ".config/katerc": soll})
        neustart()
    z.time.strftime = alt
    gleich("Stehende Uhr: beide Schritte da, der spätere zuerst", ([s["nr"] for s in z.register()], z.sperrgrund(z.register()[0]) != "", z.sperrgrund(z.register()[1])), ([1, 2], True, ""))

    # Von Testversion 31, ganz fertig, halb fertig, nur vorgemerkt
    for art, soll in (("ganz", "angewendet"), ("halb", "verfallen"), ("undo", "verfallen"), ("undo-anfang", "verfallen"), ("system", "verfallen"), ("vorgemerkt", None)):
        neu_anfangen()
        nr = "2026-12-01_100000"
        alt_ort = f"{HOME}/.local/state/sicherung/zurueck/{nr}"
        punkte = [{"pfad": p, "neu": True} for p in (".config/kate", ".config/katerc")]
        leg(alt_ort + "/plan.json", json.dumps({"basis": HOME, "punkte": punkte, "ausschluss": "x"}))
        leg(alt_ort + "/neu/.config/katerc", "damals")
        if art != "vorgemerkt":
            os.makedirs(alt_ort + "/alt/.config")
            os.rename(HOME + "/.config/kate", alt_ort + "/alt/.config/kate")
            leg(HOME + "/.config/kate/x", "damals")
            leg(alt_ort + "/beginn.json", json.dumps({p["pfad"]: True for p in punkte}))
        if art == "system":      # System schon getauscht, das Home noch gar nicht
            for x in "beginn.json", "alt":
                (os.unlink if x.endswith("json") else shutil.rmtree)(f"{alt_ort}/{x}")
            s_ort = z.FRUEHER + "/zurueck/" + nr
            leg(s_ort + "/plan.json", json.dumps({"basis": T + "/wurzel", "punkte": [{"pfad": "etc/cups", "neu": True}]}))
            leg(s_ort + "/alt/etc/cups/drucker", "drucker heute")
            leg(s_ort + "/beginn.json", json.dumps({"etc/cups": True}))
            leg(s_ort + "/ergebnis.json", json.dumps({"richtung": "vor", "zeit": 1}))
        if art in ("ganz", "undo", "undo-anfang"):
            os.rename(HOME + "/.config/katerc", alt_ort + "/alt/.config/katerc")
            os.rename(alt_ort + "/neu/.config/katerc", HOME + "/.config/katerc")
            leg(alt_ort + "/ergebnis.json", json.dumps({"richtung": "vor", "zeit": 1}))
        if art == "undo":      # Rückgängig begonnen, Kate liegt schon wieder da, katerc noch nicht
            leg(alt_ort + "/richtung", "zurueck")
            os.rename(HOME + "/.config/kate", alt_ort + "/neu/.config/kate")
            os.rename(alt_ort + "/alt/.config/kate", HOME + "/.config/kate")
        if art == "undo-anfang":      # Kate ist weggeräumt, das Frühere noch nicht wieder da
            leg(alt_ort + "/richtung", "zurueck")
            os.rename(HOME + "/.config/kate", alt_ort + "/neu/.config/kate")
        if art != "ganz":
            leg(z.FRUEHER + "/zurueck/wartet", "{}")
        leg(z.FRUEHER + "/zurueck-stand.json", json.dumps({"lage": "eingespielt", "grund": "", "namen": ["Kate"], "stand": "1.1.", "zeit": 1, "richtung": "vor", "benutzer": ICH, "orte": {**({"system": s_ort} if art == "system" else {}), "home": alt_ort}}))
        davor = aktiv()
        z.uebernahme()
        z.uebernahme()
        gleich(f"Früheres übernommen ({art})", ([s["lage"] for s in z.register()], os.path.exists(z.FRUEHER + "/zurueck/wartet")), ([soll] if soll else [], False))
        gleich("Die Übernahme selbst ändert nichts", aktiv(), davor)
        if soll == "verfallen":
            da = bild(still(z.herausholen, "1")[0].strip())
            gleich(f"Nicht eindeutig ({art}): nur herausholen, beide Fassungen", ("nicht" in str(still(z.wechseln, "1", "")[1]) or "Nachsehen" in str(still(z.wechseln, "1", "")[1]), aktiv()[1], any(k.startswith("Zurückgedreht") for k in da),
                   any(k.startswith("Von vor") for k in da)), (True, davor[1], True, art != "system"))
            gleich("und das steht da", "nicht ganz fertig" in z.lage_text(z.lage()), True)
        elif soll:
            gleich("Herausholen", bild(still(z.herausholen, "1")[0].strip())["config/kate/x"], "heute")
            gleich("Warnung, dass es ungeprüft ist", "älteren Fassung" in z.warnung(z.register()[0], z.aenderungen(z.register()[0])), True)
            gleich("Rückgängig vormerken", still(z.wechseln, "1", "")[1], 0)
            neustart()
            gleich(f"Rückgängig ({art})", aktiv()[0], VORHER)

    # Kaputtes Systemarchiv: abgelehnt, nichts bleibt liegen
    ganzes = paket("", {"etc/hosts": "x" * 3000, "etc/cups/a": "y" * 3000, "etc/cups/b": "z" * 3000})
    ende = len(ganzes.rstrip(bytes(1)))
    ende += -ende % 512
    for was, daten, gut in (("gut", ganzes, True), ("abgeschnitten", ganzes[:5000], False), ("Kopf beschädigt", ganzes[:4100] + b"Z" * 1500 + ganzes[5600:], False), ("Drucker fehlen", paket("", {"etc/hosts": "x"}), False),
                            ("nach einer ganzen Datei abgeschnitten", ganzes[:ende], False), ("nur ein Block am Schluss", ganzes[:ende] + bytes(512), False), ("mit eigenen Ausnahmen", paket("", {"etc/cups/a": "x", "etc/sicherung/system-ausnahmen.txt": "x"}), True)):
        neu_anfangen()
        rc = holen(ein_plan(pfade=()), system=daten)
        gleich(f"Systemarchiv {was}", (rc == 0, orte()), (gut, 1 if gut else 0))

    # Eine Sperre für alles
    neu_anfangen()
    holen()
    z.SPERRE_WARTEN = 0
    with open(z.datei("sperre"), "w", encoding="ascii") as f:
        z.fcntl.flock(f, z.fcntl.LOCK_EX)
        for befehl in (["start"], ["uebernahme"], ["reste", ICH], ["verwerfen"], ["nochmal"], ["reparieren"], ["originale"], ["wechseln", "1"], ["entfernen", "1"], ["herausholen", "1"], ["holen", ICH, "x", "home", "{}"], ["vormerken", ICH, "x", "{}", "", ""]):
            leg(z.FRUEHER + "/zurueck-stand.json", "{}")
            sys.argv = ["x", *befehl]
            gleich(f"{befehl[0]} wartet auf den anderen Auftrag", ("schon ein anderer Auftrag" in str(still(z.main)[1]), aktiv()[0], os.path.exists(z.datei("wartet"))), (True, VORHER, True))
        code = f"import sys; sys.path.insert(0, {os.path.dirname(z.HIER)!r}); import zurueckdrehen as z; z.ABLAGE = {z.ABLAGE!r}; z.SPERRE_WARTEN = 0; z.sperren()"
        gleich("Mit weitergegebener Sperre geht es, ohne nicht", [subprocess.run(["bash", "-c", f'exec {a} "$0" -c "$1"', sys.executable, code], pass_fds=[f.fileno()], stderr=subprocess.DEVNULL, check=False).returncode
                                                                  for a in (f"8>&{f.fileno()}", "")], [0, 1])


def mit_stopp(tun, k):
    """Beim k-ten Mal ist Schluss. Gibt zurück, wie oft es war"""
    global vor_arbeit
    n = [0]

    def stopp(*_):
        n[0] += 1
        if n[0] == k:
            raise Strom

    def schreiben(pfad, daten):
        stopp()
        echt["schreiben"](pfad, daten)
    vor_arbeit = stopp
    z.dateien.schreiben = schreiben
    weg, z.weg = z.weg, lambda name: (stopp(), weg(name))[1]
    try:
        tun()
    except Strom:
        pass
    finally:
        z.dateien.schreiben, z.weg = echt["schreiben"], weg
        vor_arbeit = lambda art, was: None      # noqa: E731
    return n[0]


def strom():
    """Strom weg bei jedem Schreiben von Protokoll, Liste und Anzeige und vor jeder Arbeit in einem Eintrag. Alles passt danach zusammen"""
    global zahl
    neu_anfangen()
    holen()
    ganz = mit_stopp(z.start, 0)
    for k in range(1, ganz + 1):
        neu_anfangen()
        holen()
        mit_stopp(z.start, k)
        neustart()
        gleich(f"Start, Strom weg bei {k}", (aktiv(), lagen()), ((ZURUECK, "drucker damals"), ([(1, "angewendet")], "eingespielt", False)))
        still(z.wechseln, "1", still(z.wechseln, "1", "")[0].split("\n")[0])
        mit_stopp(z.start, k)
        neustart()
        gleich(f"Rückgängig, Strom weg bei {k}", (aktiv(), lagen(), len(z.register()[0]["wechsel"])), ((VORHER, "drucker heute"), ([(1, "rueckgaengig")], "zurueck", False), 2))
        mit_stopp(lambda: still(z.entfernen, "1", ""), k % 6 + 1)
        z.reste_weg(ICH)
        if z.register():
            still(z.entfernen, "1", "")
        gleich(f"Gelöscht, Strom weg bei {k}", (z.buch()["liste"], orte(), aktiv()), ([], 0, (VORHER, "drucker heute")))
        zahl += 3
    # Dreimal hintereinander aus: Es wird aufgegeben, ohne etwas zu beschönigen
    laeuft = 0
    for k in range(1, ganz + 1):      # ab wann steht im Protokoll, dass der Austausch läuft?
        neu_anfangen()
        holen()
        mit_stopp(z.start, k)
        if z.dateien.lesen(z.datei("wartet"))["zustand"] == "laeuft":
            laeuft = k
            break
    for wann, soll in (2, "gescheitert"), (laeuft, "reparatur"):
        neu_anfangen()
        holen()
        for _ in range(3):
            mit_stopp(z.start, wann)
            wann = 3 if soll == "reparatur" else wann
        neustart()
        gleich(f"Dreimal aus: {soll}", (lagen()[1:], aktiv()[0] == VORHER or soll == "reparatur"), ((soll, False), True))


def attribute(*orte_):
    aus = set()
    for ort in orte_:
        for o, ordner, d in os.walk(ort):
            for n in [*ordner, *d]:
                with contextlib.suppress(OSError):
                    aus.add(os.getxattr(os.path.join(o, n), "user.marke", follow_symlinks=False).decode())
    return aus


def garantien(nr, von):
    """Zufällige, wiederholbare Abfolgen: Der Benutzer arbeitet, dreht zurück, macht rückgängig, repariert und löscht, dazu Fehler, Stromausfälle und
    dazwischenschreibende Programme, auch viele hintereinander. Nach jedem Vorgang gelten alle Garantien:
      1. Jede offene Reparatur ist erreichbar und führt irgendwann zum Ziel      2. Keine gilt fälschlich als abgeschlossen
      3. Was es gab, gibt es noch, außer der Benutzer selbst hat es gelöscht     4. Von selbst verschwindet nur, was es doppelt gibt
      5. Ein halber Zustand ist immer als solcher gekennzeichnet"""
    wege = {}
    for folge in range(nr, 480, von):
        w_ = random.Random(folge)
        schwer = folge % 3 == 0      # Hier arbeitet der Benutzer kaum und repariert viel, dafür scheitert fast jeder Versuch
        neu_anfangen()
        zaehler, soll, geschichte = [0], None, []      # soll: was nach dem laufenden Vorgang gelten darf, wenn er nicht gelingt

        def alles():
            """Aktives und alles, was die Ablage dem Benutzer zusagt. Nur Vorbereitetes zählt nicht: Es ist bloß eine Kopie und darf jederzeit weg"""
            fest = {e["id"] for s in z.buch()["liste"] for e in z.eintraege(s)}
            for name in "wartet", "reparatur":
                w = z.dateien.lesen(z.datei(name))
                while w:
                    if w["zustand"] != "vorbereitet":
                        fest.add(w["id"])
                    w = w.get("davor")
            orte_ = [HOME + "/.config", HOME + "/Dokumente", T + "/wurzel", *(f"{o}/{n}" for n in fest for o in (HOME + "/.local/state/sicherung/ablage", z.ABLAGE + "/system"))]
            return texte_(*orte_) | attribute(*orte_)

        def neues():
            zaehler[0] += 1
            return f"neu {zaehler[0]}"

        def steht(name):
            return os.path.exists(z.datei(name))

        def pruefe(was, vorher, erlaubt=()):
            global zahl
            zahl += 1
            geschichte.append(was)
            wo = f"Folge {folge}: {' > '.join(geschichte)}"
            b, w = z.buch(), z.dateien.lesen(z.datei("wartet"))
            # 3 und 4
            fehlt = {x for x in vorher - alles() if not x.startswith(("archiv", "drucker damals", *erlaubt))}
            gleich(f"{wo}: nichts verschwindet", fehlt, set())
            # 1: Liste und Reparaturdatei passen zusammen, nie zwei zugleich, und es geht weiter
            kaputt = [s["nr"] for s in b["liste"] if s["lage"] == "reparatur"]
            if not w:
                gleich(f"{wo}: Reparatur ist erreichbar", kaputt, [z.dateien.lesen(z.datei("reparatur"))["nr"]] if steht("reparatur") else [])
                gleich(f"{wo}: Anzeige passt", z.lage() is not None and z.lage()["lage"] == "reparatur", steht("reparatur"))
            gleich(f"{wo}: höchstens eine Reparatur", len(kaputt) <= 1, True)
            # 5
            if w and w["zustand"] in ("laeuft", "reparatur") or kaputt:
                gleich(f"{wo}: halber Zustand ist gekennzeichnet", steht("unfertig") or steht("reparatur"), True)
            z.lage_text(z.lage())

        def fehler_waehlen():
            if schwer:      # Immer wieder bleibt es halb fertig stehen
                return w_.choice([("nichts", ""), ("klemmt", {"vergleichen", "zuruecktauschen"}), ("klemmt", {"vergleichen", "zuruecktauschen"}), ("strom", w_.randrange(1, 40))])
            art = w_.choice(["nichts", "nichts", "strom", "klemmt", "klemmt", "schreibt"])
            if art == "strom":
                return art, w_.randrange(1, 26)
            if art == "klemmt":
                return art, set(w_.sample(["vorbereiten", "tauschen", "vergleichen", "ansehen", "zuruecktauschen", "aufheben_was", "aufheben", "abschliessen"], w_.randrange(1, 4)))
            return art, w_.choice(["tauschen", "vergleichen"])

        def start(was_, wie):
            """Ein Neustart, bei dem etwas dazwischenkommt"""
            global vor_arbeit
            uhr[0] += 1

            def stoeren(art, was):
                if was_ == "klemmt" and was in wie:
                    raise z.Problem("klemmt")
                if was_ == "schreibt" and (art, was) == ("home", wie):
                    leg(f"{HOME}/.config/kate/dazwischen {zaehler[0]}", neues())
            if was_ == "strom":
                mit_stopp(z.start, wie)
            else:
                vor_arbeit = stoeren
                try:
                    z.start()
                finally:
                    vor_arbeit = lambda art, was: None      # noqa: E731
                if steht("originale"):
                    z.originale()

        def neu_starten(stoerung):
            """2: Danach gilt das Ziel ganz oder das Vorherige ganz, und genau das wird gemeldet"""
            nonlocal soll
            w, vorher, war = z.dateien.lesen(z.datei("wartet")), alles(), aktiv()
            if w and w["zustand"] == "vorbereitet":
                soll = {"davor": war, "ziel": ziel_von(w), "genau": True} if w["was"] in ("neu", "wechsel") else {**(soll or {}), "zwischen": war}
            if stoerung[0] == "schreibt" and soll:
                soll["genau"] = False
            start(*stoerung)
            pruefe(f"neustart {stoerung}", vorher)
            wege[z.lage()["lage"] if z.lage() else ""] = wege.get(z.lage()["lage"] if z.lage() else "", 0) + 1
            if w and soll and soll["genau"] and not steht("wartet") and not steht("reparatur"):
                erwartet = {"eingespielt": "ziel", "zurueck": "ziel", "gescheitert": "davor", "repariert": "davor"}[z.lage()["lage"]]
                gleich(f"Folge {folge}: {' > '.join(geschichte)}: gemeldet ist {z.lage()['lage']}, und genau das gilt", aktiv(), soll[erwartet])

        def ziel_von(w):
            """Was nach dem Gelingen gelten muss: das Heutige, an den betroffenen Pfaden ersetzt durch das Ziel in der Ablage"""
            home, system = aktiv()
            for art in w["teile"]:
                ort = f"{HOME}/.local/state/sicherung/ablage/{w['id']}" if art == "home" else f"{z.ABLAGE}/system/{w['id']}"
                t = bild(ort + "/tausch")
                if art == "system":
                    system = t["etc/cups/drucker"]
                else:
                    pfade = [p for p in w["pfade"] if not p.startswith("/")]
                    home = {**{k: v for k, v in home.items() if not any((k + "/").startswith(p + "/") for p in pfade)}, **t}
            return home, system
        for _ in range(14):
            vorher, tat = alles(), w_.choice(["holen", "wechseln", "kopie", "kopie", "reparieren", "start", "start", "start"] if schwer and w_.random() < 0.93 else ["arbeiten", "arbeiten", "holen", "holen", "wechseln", "wechseln", "nochmal", "verwerfen", "reparieren", "kopie", "loeschen", "original", "start", "start", "start"])
            if tat == "arbeiten":
                ort = w_.choice([HOME + "/.config/katerc", HOME + "/.config/kate/x", HOME + "/.config/kate/neu", HOME + "/.config/vlc/vlcrc", T + "/wurzel/etc/cups/drucker"])
                if os.path.lexists(ort) and w_.random() < 0.2 and not ort.endswith("drucker"):
                    weg_ = {lies(ort)}
                    os.unlink(ort)
                else:
                    weg_ = {lies(ort)} if os.path.exists(ort) else set()
                    leg(ort, neues())
                if w_.random() < 0.3 and os.path.isdir(HOME + "/.config/kate"):
                    with contextlib.suppress(OSError):
                        weg_ |= attribute(HOME + "/.config")
                        os.setxattr(HOME + "/.config/kate", "user.marke", neues().encode())
                if soll:
                    soll["genau"] = False      # mitten in einem offenen Vorgang bearbeitet: Dann zählt nur, dass nichts verloren geht
                vorher -= weg_
            elif tat == "holen":
                pfade = w_.choice([(".config/katerc", ".config/kate"), (".config/kate",), (".config/vlc",), (".config/katerc", ".config/vlc")])
                z.reste_weg(ICH)      # wie verwalten.sh
                tat = f"holen {pfade} {holen(ein_plan(pfade, system=w_.choice([(), ('drucker',)])), {k: f'archiv {folge} {k} {len(geschichte)}' for k in DAMALS})}"[:60]
            elif tat in ("wechseln", "loeschen") and z.register():
                s = w_.choice(z.register())
                vor = {x for e in z.eintraege(s) for x in texte_(f"{HOME}/.local/state/sicherung/ablage/{e['id']}", f"{z.ABLAGE}/system/{e['id']}") | attribute(f"{HOME}/.local/state/sicherung/ablage/{e['id']}")}
                f = z.wechseln if tat == "wechseln" else z.entfernen
                aus, rc = still(f, str(s["nr"]), "")
                if rc == 4:
                    aus, rc = still(f, str(s["nr"]), aus.split("\n")[0])
                if tat == "loeschen" and rc == 0:
                    vorher -= vor      # Das hat der Benutzer bestätigt
                tat += f" {s['nr']} {str(rc)[:20]}"
            elif tat == "original":      # Ein noch laufendes Programm ändert ein Original, über einen zweiten Namen oder eine offene Datei
                da = [os.path.join(o, n) for s in z.register() for e in s["wechsel"] for o, _, d in os.walk(f"{HOME}/.local/state/sicherung/ablage/{e['id']}/tausch") for n in d]
                if da and not steht("wartet"):
                    ort = w_.choice(sorted(da))
                    with open(ort, "a", encoding="utf-8") as g:
                        g.write(" " + neues())
                    with contextlib.suppress(OSError):
                        os.setxattr(os.path.dirname(ort), "user.marke", neues().encode())
                    vorher = alles()
            elif tat in ("nochmal", "verwerfen"):
                tat += f" {str(still(getattr(z, tat))[1])[:20]}"
            elif tat in ("reparieren", "kopie"):
                tat += f" {str(still(z.reparieren, 'kopie' if tat == 'kopie' else '')[1])[:20]}"
            elif tat == "start":
                neu_starten(fehler_waehlen())
                continue
            pruefe(tat, vorher)
        # Ohne weitere Störung kommt am Ende alles in Ordnung, auch nach mehreren gescheiterten Reparaturversuchen ineinander
        for _ in range(12):
            if steht("wartet"):
                neu_starten(("nichts", ""))
            elif steht("reparatur"):
                vorher = alles()
                womit = w_.choice(["", "kopie"])
                gleich(f"Folge {folge}: {' > '.join(geschichte)}: Reparatur lässt sich vormerken", still(z.reparieren, womit)[1], 0)
                pruefe(f"reparieren {womit}", vorher)
            else:
                break
        gleich(f"Folge {folge}: {' > '.join(geschichte)}: am Ende ist alles in Ordnung", (steht("wartet"), steht("reparatur"), steht("unfertig")), (False, False, False))
    gleich("Alle Ausgänge kamen vor", {"eingespielt", "zurueck", "gescheitert", "reparatur", "repariert"} - wege.keys(), set())


def texte_(*orte_):
    return {t for o in orte_ for p, t in bild(o).items() if not p.endswith((".json", "CACHEDIR.TAG", "getauscht"))}


if TEIL in ("ablauf", "alles"):
    ablauf()
if TEIL in ("garantien", "alles"):
    garantien(*map(int, (sys.argv[2:] + ["0/1"])[0].split("/")))
if TEIL in ("strom", "alles"):
    strom()
if TEIL in ("ablauf", "strom", "garantien", "alles"):
    os.chdir("/")
    shutil.rmtree(T)
    os.chown, shutil.which, z.pwd.getpwnam = echt["chown"], echt["which"], echt["getpwnam"]
if TEIL in ("ablauf", "strom", "garantien"):
    print(f"alles in Ordnung, {zahl} {'Vorgänge geprüft' if TEIL == 'garantien' else 'Unterbrechungen'}")
    sys.exit()

# --- Was im Stand fehlt -------------------------------------------------------------------------------
T = tempfile.mkdtemp()
HOME = T + "/heim"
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
vorher = {".config/chrom": z.dateien.verzeichnis(HOME + "/.config/chrom")}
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
# Systemteil passend zum Stand
S = [{"id": i, "time": f"2026-12-{t}+01:00", "hostname": h, "tags": [g]} for i, t, h, g in (
    ("h1", "10T05:00:00.123456789", "a", "home"), ("s1", "10T05:01:00", "a", "system"), ("s2", "10T05:00:30", "b", "system"), ("s3", "12T05:01:00", "a", "system"), ("h2", "14T05:00:00", "a", "home"),
    ("h0", "01T05:00:00", "a", "home"))]
gleich("Systemteil", [z.systemstand(S, i) for i in ("h1", "h2", "h0")], ["s1", "s3", ""])
print(f"alles in Ordnung, {zahl} Abbrüche und Fehler")
