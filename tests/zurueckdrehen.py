#!/usr/bin/env python3
"""Zurückdrehen von Einstellungen: der ganze Ablauf vom Archiv über Vormerken, Start, Rückgängig, Reparatur und Löschen, ohne root nachgestellt.
Den Austausch selbst prüft austausch.py, die Reihenfolge schritte.py, echte Neustarts tests/vm/zurueckdrehen.sh.  Aufruf: zurueckdrehen.py [ablauf | strom | auswahl | garantien NR/VON]"""
import errno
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
        rc = x.code if isinstance(x.code, int) else 1
        fehler.append(str(x.code))
    finally:
        sys.argv, sys.stdin = alt
        os.fchdir(hier)
        os.close(hier)
    return type("P", (), {"returncode": rc, "stdout": aus.getvalue(), "stderr": ""})


fehler = []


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
                    x.type, x.mode, x.gid = tarfile.DIRTYPE, 0o755, os.getgid()
                    t.addfile(x)
            x = tarfile.TarInfo(ort + p)
            x.size, x.mode, x.gid = len(w), 0o644, os.getgid()
            t.addfile(x, io.BytesIO(w.encode()))
    return b.getvalue()


def mit_gruppen(daten, name="", nr=None):
    """Davor die Zeile mit den Gruppen, wie sie der Dienst schickt"""
    with tarfile.open(fileobj=io.BytesIO(daten)) as t:
        return json.dumps({os.path.normpath(m.name): [name, os.getgid() if nr is None else nr] for m in t}).encode() + b"\n" + daten


def neu_anfangen(heute=None):
    global T, HOME, vor_arbeit
    vor_arbeit = lambda art, was: None      # noqa: E731
    os.chdir("/")
    with contextlib.suppress(NameError):
        shutil.rmtree(T, ignore_errors=True)
    T = tempfile.mkdtemp()
    HOME = T + "/heim"
    os.environ["HOME"] = HOME
    z.ABLAGE, z.FRUEHER, z.SYSTEM_BASIS, z.SYSTEM_HALB = T + "/ablage", T + "/frueher", T + "/wurzel/", T + "/system-halb"
    os.makedirs(z.ABLAGE)
    for p, w in (heute or HEUTE).items():
        leg(f"{HOME}/{p}", w)
    leg(T + "/wurzel/etc/cups/drucker", "drucker heute")
    z.pwd.getpwnam = lambda n: type("K", (), {"pw_dir": HOME, "pw_uid": os.getuid(), "pw_gid": os.getgid(), "pw_name": n})
    z.oeffnen = lambda pfad, ab=None, wer=(): os.open(pfad, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=ab)
    os.chown = lambda *a, **k: None
    z.im_ort = im_haus
    shutil.which = lambda *a, **k: None      # kein restorecon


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
        eingabe(mit_gruppen(paket("./", {k: w for k, w in home.items() if any((k + "/").startswith(x + "/") for x in d["pfade"])})))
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
    z.start()


def lagen():
    return [(s["nr"], s["lage"]) for s in z.register()], z.lage()["lage"], os.path.exists(z.datei("wartet"))


def aktiv():
    b = bild(HOME)
    return {k: w for k, w in b.items() if not k.startswith((".local", "Wiederhergestellt"))}, lies(T + "/wurzel/etc/cups/drucker")


def seitdem():
    """Zwischen Vormerken und Neustart entsteht etwas, das zu denselben Einstellungen gehört"""
    for neu, abgelehnt in ((".config/plasma-localerc", True), (".config/kate", True), (".local/share/vlc", True), (".config/okularrc", False), ("Dokumente/plasmarc", False)):
        neu_anfangen({".config/kwinrc": "heute", ".config/katerc": "heute", ".config/vlcrc": "heute", ".config/plasmarc": "heute"})
        gleich("Vormerken", holen(ein_plan((".config/kwinrc", ".config/katerc", ".config/vlcrc"), [".config/plasmarc"], (), gruppen=["plasma", "prog:kate", "prog:vlc"]),
                                  {".config/kwinrc": "damals", ".config/katerc": "damals", ".config/vlcrc": "damals"}), 0)
        leg(f"{HOME}/{neu}" + ("/x" if neu.endswith(("kate", "vlc")) else ""), "neu")
        neustart()
        w = z.lage()
        gleich(f"Seit dem Vormerken neu: {neu}", (w["lage"], lies(HOME + "/.config/kwinrc"), neu in w["grund"], w["nochmal"]),
               ("gescheitert", "heute", True, False) if abgelehnt else ("eingespielt", "damals", False, False))
        if abgelehnt:
            gleich("Noch einmal versuchen mischte nur", neu in still(z.nochmal)[1], True)
            z.verwerfen()
            gleich("Verworfen ist weg", (lagen(), orte()), (([], "verworfen", False), 0))


def sonderrechte():
    neu_anfangen()
    os.chmod(HOME + "/.config/kate", 0o2755)
    rc = holen()
    gleich("setgid: gleich beim Vormerken abgelehnt, nicht erst nach dem Neustart", (bool(rc), "setgid" in fehler[-1], os.path.exists(z.datei("wartet"))), (True, True, False))
    neu_anfangen()


def orte():
    """Was in der Ablage wirklich liegt"""
    aus = []
    for o in HOME + "/.local/state/sicherung/ablage", z.ABLAGE + "/system":
        aus += [n for n in (os.listdir(o) if os.path.isdir(o) else []) if n != "CACHEDIR.TAG"]
    return len(aus)


VORHER = {k: w for k, w in HEUTE.items()}


def ablauf():
    global vor_arbeit
    seitdem()
    sonderrechte()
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
    neustart()
    gleich("Von selbst löscht auch ein weiterer Neustart nichts, was einmal aktiv war", [os.path.exists(f"{HOME}/.local/state/sicherung/ablage/{s['wechsel'][0]['id']}/{x}") for x in ("tausch/.config/katerc", "getauscht", "sicher/.config/katerc")], [True] * 3)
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

    # Ist die Kopie in der Ablage nicht mehr ganz, kommt heraus, was noch da ist, und das steht dabei
    neu_anfangen()
    holen()
    neustart()
    gleich("Ganze Kopie: keine Warnung", len(still(z.herausholen, "1")[0].splitlines()), 1)
    sicher = f"{HOME}/.local/state/sicherung/ablage/{z.register()[0]['wechsel'][0]['id']}/sicher"
    os.unlink(sicher + "/.config/kate/x")
    aus, rc = still(z.herausholen, "1")
    da = bild(aus.splitlines()[0])
    gleich("Eine Datei fehlt: der Rest mit Warnung", (rc, da.get("config/katerc"), "config/kate/x" in da, "vielleicht nicht alles" in aus), (0, "heute", False, True))
    for datei in "kopie.json", "inhalt.json", "sicher.json":
        leg(f"{sicher}/../{datei}", '{".config/katerc": 7}')
        aus, rc = still(z.herausholen, "1")
        gleich(f"{datei} ist kein Verzeichnis mehr: der Rest mit Warnung", (rc, bild(aus.splitlines()[0]).get("config/katerc"), "vielleicht nicht alles" in aus), (0, "heute", True))
    shutil.rmtree(sicher)
    gleich("Die ganze Kopie fehlt: auch", "ist beschädigt" in str(still(z.herausholen, "1")), True)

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
    gleich("Gescheitertes verworfen", (lagen(), z.lage_text(z.lage())), (([(1, "verfallen")], "verworfen", False), ""))
    neustart()
    gleich("Was kurz aktiv gewesen sein kann, bleibt, bis der Benutzer es löscht", ([e["arten"] for e in z.eintraege(z.register()[0])], still(z.entfernen, "1", still(z.entfernen, "1", "")[0].split("\n")[0])[1], orte(), z.register()), ([["system", "home"]], 0, 0, []))
    vor_arbeit = lambda art, was: None      # noqa: E731
    # Mit dem schon eingesetzten Ziel wurde gearbeitet: Das bleibt in der Ablage

    def bearbeiten(art, was):
        if (art, was) == ("home", "vergleichen"):
            leg(HOME + "/.config/kate/x", "schon bearbeitet")
            raise z.Problem("Störung")
    neu_anfangen()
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

    # Ein Programm hat noch eine Datei des zurückgenommenen Ziels offen und schreibt weiter, während der Versuch verworfen oder ersetzt wird
    def nur_vergleichen(art, was):
        if (art, was) == ("home", "vergleichen"):
            for p in ".config/katerc", ".config/kate/x":
                offene.append(open(f"{HOME}/{p}", "a", encoding="utf-8"))      # noqa: SIM115
            raise z.Problem("klemmt")
    for danach in (lambda: still(z.verwerfen), lambda: holen(ein_plan([".config/vlc"], system=())), lambda: z.reste_weg(ICH)):
        neu_anfangen()
        offene = []
        holen()
        vor_arbeit = nur_vergleichen
        neustart()
        vor_arbeit = lambda art, was: None      # noqa: E731
        gleich("Zurückgenommen", (lagen()[1], aktiv()), ("gescheitert", (VORHER, "drucker heute")))
        danach()
        gleich("Was noch jemand offen hat, gibt es noch", [os.fstat(f.fileno()).st_nlink for f in offene], [1, 1])
        offene[0].write(" und neu")
        for f in offene:
            f.close()
        still(z.verwerfen)
        neustart()
        gleich("Nach dem Neustart liegt es sichtbar in der Ablage", [(s["lage"], z.eintrag_text(s)[0][:18]) for s in z.register()], [("verfallen", "Hat nicht geklappt")])
        raus = bild(still(z.herausholen, str(z.register()[0]["nr"]))[0].strip().split("\n")[0])
        gleich("und kommt heraus", {k: w for k, w in raus.items() if "neu" in w}, {"Später geändert/config/katerc": "damals und neu"})

    # Ein Rückgängigmachen ist gescheitert, in sein Ziel schrieb danach noch jemand. Wer den Eintrag löscht, wird auch davor gewarnt
    neu_anfangen()
    holen(ein_plan(system=()))
    neustart()
    still(z.wechseln, "1", "")
    offene = []
    vor_arbeit = nur_vergleichen
    neustart()
    vor_arbeit = lambda art, was: None      # noqa: E731
    offene[0].write(" und neu")
    for f in offene:
        f.close()
    gleich("Der Versuch gehört zum Eintrag", (z.lage()["lage"], z.dateien.lesen(z.datei("gescheitert"))["nr"]), ("gescheitert", 1))
    aus, rc = still(z.entfernen, "1", "")
    gleich("Löschen nennt auch, was im gescheiterten Versuch steckt", (rc, ".config/katerc" in aus, len(z.register())), (4, True, 1))
    gleich("Nach der Bestätigung ist alles weg", (still(z.entfernen, "1", aus.split("\n")[0])[1], orte()), (0, 0))

    # Nur der Systemteil war schon getauscht. Der Versuch bleibt trotzdem ganz, das Home kommt heraus, und Restwell sagt, wo der Systemteil liegt
    def nur_system(art, was):
        if (art, was) == ("home", "tauschen"):
            offene.append(open(T + "/wurzel/etc/cups/drucker", "a", encoding="utf-8"))      # noqa: SIM115
            raise z.Problem("klemmt")
    neu_anfangen()
    offene = []
    holen()
    vor_arbeit = nur_system
    neustart()
    vor_arbeit = lambda art, was: None      # noqa: E731
    still(z.verwerfen)
    offene[0].write(" und neu")
    offene[0].close()
    neustart()
    s = z.register()[0]
    gleich("Nur der Systemteil", ([e["arten"] for e in z.eintraege(s)], z.ABLAGE + "/system/" in z.sperrgrund(s), "damals" in bild(still(z.herausholen, str(s["nr"]))[0].strip()).values()), ([["system", "home"]], True, True))

    # Der Strom geht genau zwischen der Marke und dem ersten Schritt weg, danach verwirft der Benutzer
    neu_anfangen()
    holen()
    marke = z.offen_schreiben
    z.offen_schreiben = lambda name, daten: (marke(name, daten), (_ for _ in ()).throw(Strom()) if name == "unfertig" else None)
    with contextlib.suppress(Strom):
        z.start()
    z.offen_schreiben = marke
    gleich("Verworfen, und nichts gilt mehr als offen", (still(z.verwerfen)[1], os.path.exists(z.datei("unfertig")), aktiv()), (0, False, (VORHER, "drucker heute")))

    # Der Strom geht beim Verwerfen weg, die Vormerkung ist schon gelöscht, die Anzeige noch nicht geändert
    neu_anfangen()
    holen()
    anzeige, z.lage_schreiben = z.lage_schreiben, lambda *a: (_ for _ in ()).throw(Strom())
    with contextlib.suppress(Strom):
        z.verwerfen()
    z.lage_schreiben = anzeige
    gleich("Es steht nicht mehr „vorgemerkt“ da", (os.path.exists(z.datei("wartet")), z.lage()["lage"]), (False, "verworfen"))

    # Der Strom geht beim Verbuchen weg, der Schritt steht schon in der Liste. Bis er abgeschlossen ist, lässt er sich nicht löschen
    neu_anfangen()
    holen()
    anzeige, z.lage_schreiben = z.lage_schreiben, lambda *a: (_ for _ in ()).throw(Strom())
    with contextlib.suppress(Strom):
        z.start()
    z.lage_schreiben = anzeige
    gleich("Noch nicht abgeschlossen: nicht löschen", (len(z.register()), "noch etwas vorgemerkt" in str(still(z.entfernen, "1", "")[1])), (1, True))
    neustart()
    gleich("Danach ist alles da", (aktiv(), lagen()), ((ZURUECK, "drucker damals"), ([(1, "angewendet")], "eingespielt", False)))

    # Dasselbe mehrmals hintereinander, beim Verbuchen einer Reparatur
    neu_anfangen()
    holen()
    vor_arbeit = lambda art, was: (_ for _ in ()).throw(z.Problem("klemmt")) if was in ("vergleichen", "zuruecktauschen") else None      # noqa: E731
    neustart()
    vor_arbeit = lambda art, was: None      # noqa: E731
    still(z.reparieren, "")
    echt_weg = z.weg
    for _ in range(3):
        z.weg = lambda name: (_ for _ in ()).throw(Strom()) if name == "wartet" else echt_weg(name)
        with contextlib.suppress(Strom):
            z.start()
    z.weg = echt_weg
    neustart()
    gleich("Reparatur abgeschlossen", (aktiv(), lagen(), orte() > 0), ((VORHER, "drucker heute"), ([(1, "verfallen")], "repariert", False), True))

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
            gleich("und das steht da", "nicht ganz fertig" in z.lage_text(z.lage()), True)
            gleich("Bis zur Bestätigung geht nichts anderes, und der Dienst weiß es", ("bestätigen" in str(still(z.wechseln, "1", "")[1]), "bestätigen" in str(holen()), z.unklar(), dienst_fragen()), (True, True, True, "gesperrt offen"))
            neustart()
            gleich("Auch ein Neustart ändert daran nichts", (z.unklar(), aktiv()), (True, davor))
            still(z.bestaetigen, z.unklar_summe())
            gleich("Danach ist alles wieder gewöhnlich", (z.unklar(), dienst_fragen(), z.lage_text(z.lage()), still(z.bestaetigen, z.unklar_summe())[1] != 0), (False, "erlaubt gut", "", True))
            gleich(f"Nicht eindeutig ({art}): nur herausholen, beide Fassungen", ("herausholen" in str(still(z.wechseln, "1", "")[1]), aktiv()[1], any(k.startswith("Zurückgedreht") for k in da),
                   any(k.startswith("Von vor") for k in da)), (True, davor[1], True, art != "system"))
        elif soll:
            gleich("Herausholen", bild(still(z.herausholen, "1")[0].strip())["config/kate/x"], "heute")
            gleich("Warnung, dass es ungeprüft ist", "älteren Fassung" in z.warnung(z.register()[0], z.aenderungen(z.register()[0])), True)
            gleich("Rückgängig vormerken", still(z.wechseln, "1", "")[1], 0)
            neustart()
            gleich(f"Rückgängig ({art})", aktiv()[0], VORHER)

    # Die Übernahme bricht an jeder Stelle einmal ab. Solange sie nicht fertig ist, löscht der Dienst nichts, und jeder Start versucht es noch einmal
    def frueher():
        neu_anfangen()
        ort_ = f"{HOME}/.local/state/sicherung/zurueck/2026-12-01_100000"
        leg(ort_ + "/plan.json", json.dumps({"basis": HOME, "punkte": [{"pfad": p, "neu": True} for p in (".config/kate", ".config/katerc")], "ausschluss": "x"}))
        leg(ort_ + "/neu/.config/katerc", "damals")
        os.makedirs(ort_ + "/alt/.config")
        os.rename(HOME + "/.config/kate", ort_ + "/alt/.config/kate")
        leg(HOME + "/.config/kate/x", "damals")
        leg(ort_ + "/beginn.json", json.dumps({".config/kate": True, ".config/katerc": True}))
        leg(z.FRUEHER + "/zurueck/wartet", "{}")
        leg(z.FRUEHER + "/zurueck-stand.json", json.dumps({"lage": "unfertig", "grund": "", "namen": ["Kate"], "stand": "1.1.", "zeit": 1, "richtung": "vor", "benutzer": ICH, "orte": {"home": ort_}}))

    def abgebrochen(k):
        """Beim k-ten Mal, dass etwas umbenannt, gelöscht oder angelegt wird, ist Schluss. Gibt zurück, ob es so weit kam"""
        n, alt = [0], {x: getattr(os, x) for x in ("replace", "unlink", "mkdir", "rename")}

        def huelle(f):
            def neu(*a, **b):
                n[0] += 1
                if n[0] == k:
                    raise Strom
                return f(*a, **b)
            return neu
        for x, f in alt.items():
            setattr(os, x, huelle(f))
        try:
            z.uebernahme()
        except Strom:
            pass
        finally:
            for x, f in alt.items():
                setattr(os, x, f)
        return n[0] >= k
    frueher()
    gleich("Schon bevor die Übernahme anfängt, löscht der Dienst nichts", dienst_fragen(), "gesperrt offen")
    k = 1
    while True:
        frueher()
        davor = aktiv()
        if not abgebrochen(k):
            break
        gleich(f"Übernahme abgebrochen ({k}): geschützt", dienst_fragen(), "gesperrt offen")
        z.lage_text(z.lage())
        neustart()
        gleich(f"und der nächste Start holt sie nach ({k})", (os.path.exists(z.FRUEHER + "/zurueck-stand.json"), [s["lage"] for s in z.register()], dienst_fragen(), "nicht ganz fertig" in z.lage_text(z.lage()), aktiv()),
               (False, ["verfallen"], "gesperrt offen", True, davor))
        gleich("Erst die Bestätigung gibt frei", (still(z.bestaetigen, z.unklar_summe())[1], dienst_fragen()), (0, "erlaubt gut"))
        k += 1
    gleich("Es gab mehrere Stellen", k > 5, True)
    # Bestätigen, bevor beide Fassungen in der Ablage liegen, gilt noch nicht
    frueher()
    mit_stopp(z.uebernahme, 3)
    gleich("Zu früh bestätigt", ("weiß jetzt mehr" in str(still(z.bestaetigen, z.unklar_summe())[1]), dienst_fragen()), (True, "gesperrt offen"))
    gleich("Danach gilt es", (still(z.bestaetigen, z.unklar_summe())[1], dienst_fragen()), (0, "erlaubt gut"))
    # Zwischen Lesen und Bestätigen kam ein anderer Start dazwischen: Die alte Bestätigung gilt nicht
    frueher()
    mit_stopp(z.uebernahme, 3)
    alte = z.unklar_summe()
    neustart()
    gleich("Bestätigt wird nur, was gelesen wurde", ("weiß jetzt mehr" in str(still(z.bestaetigen, alte)[1]), "weiß jetzt mehr" in str(still(z.bestaetigen, "")[1]), dienst_fragen()), (True, True, "gesperrt offen"))
    gleich("Neu gelesen gilt es", (still(z.bestaetigen, z.unklar_summe())[1], dienst_fragen()), (0, "erlaubt gut"))
    # Unlesbar: nichts wird gelöscht, der Start geht weiter, und der Benutzer kann es trotzdem abschließen
    for kaputt in "{", "{}", '{"namen": ["Kate"], "stand": "1.1.", "zeit": 1, "richtung": "vor"}':
        frueher()
        leg(z.FRUEHER + "/zurueck-stand.json", kaputt)
        with contextlib.redirect_stderr(io.StringIO()):
            neustart()
        gleich(f"Unlesbar ({kaputt}): geschützt und genannt", (dienst_fragen(), "findet nicht alles" in z.lage_text(z.lage()), "ältere" in z.bestaetigen_frage()), ("gesperrt offen", True, True))
        gleich("Der Benutzer hat das letzte Wort", (still(z.bestaetigen, z.unklar_summe())[1], dienst_fragen()), (0, "erlaubt gut"))

    # Ein Teil von damals fehlt. Dann ist nichts bewiesen, auch wenn der andere fertig aussieht. Taucht er auf, zählt er wieder
    for fehlt, kommt in (("system", False), ("system", True), ("home", False), ("alles", False), ("alles", True)):
        neu_anfangen()
        nr = "2026-12-01_100000"
        ort_ = {"home": f"{HOME}/.local/state/sicherung/zurueck/{nr}", "system": f"{z.FRUEHER}/zurueck/{nr}"}
        for art, basis, pfad in (("home", HOME, ".config/katerc"), ("system", T + "/wurzel", "etc/cups")):
            leg(ort_[art] + "/plan.json", json.dumps({"basis": basis, "punkte": [{"pfad": pfad, "neu": True}], "ausschluss": "x"}))
            os.makedirs(os.path.dirname(f"{ort_[art]}/alt/{pfad}"))
            os.rename(f"{basis}/{pfad}", f"{ort_[art]}/alt/{pfad}")
            leg(f"{basis}/{pfad}" + ("/drucker" if art == "system" else ""), "damals")
            leg(ort_[art] + "/beginn.json", json.dumps({pfad: True}))
            leg(ort_[art] + "/ergebnis.json", json.dumps({"richtung": "vor", "zeit": 1}))
        leg(z.FRUEHER + "/zurueck-stand.json", json.dumps({"lage": "unfertig", "grund": "", "namen": ["Kate"], "stand": "1.1.", "zeit": 1, "richtung": "vor", "benutzer": ICH, "orte": ort_}))
        weg = [ort_[a] for a in ort_ if fehlt in (a, "alles")]
        for o in weg:
            os.rename(o, o + "-anderswo")
        for _ in range(2):
            neustart()
            gleich(f"Es fehlt {fehlt}: nichts gilt als fertig, und Restwell sagt, was fehlt", (dienst_fragen(), all(o in z.lage_text(z.lage()) for o in weg), "findet nicht alles" in z.lage_text(z.lage()), "älteren Sicherung" in z.bestaetigen_frage()), ("gesperrt offen", True, True, True))
            gleich("In der Ablage steht nur, was da ist", [(s["lage"], s["wechsel"][0]["arten"]) for s in z.register()], [] if fehlt == "alles" else [("verfallen", ["home" if fehlt == "system" else "system"])])
        if fehlt == "home":
            gleich("Restwell sagt, wo der Systemteil von damals liegt", (f"{z.FRUEHER}/zurueck/{nr}" in z.sperrgrund(z.register()[0]), f"{z.FRUEHER}/zurueck/{nr}" in str(still(z.herausholen, "1")[1])), (True, True))
        if fehlt == "system":
            gleich("und lässt sich herausholen", "heute" in bild(still(z.herausholen, "1")[0].strip()).values(), True)
        if kommt:
            for o in weg:
                os.rename(o + "-anderswo", o)
            neustart()
            gleich("Wieder da: jetzt ist es eindeutig", (dienst_fragen(), [(s["nr"], s["lage"], sorted(s["wechsel"][0]["arten"])) for s in z.register()]), ("erlaubt gut", [(1, "angewendet", ["home", "system"])]))
            aus, rc = still(z.wechseln, "1", "")
            gleich("Vormerken", (rc, still(z.wechseln, "1", aus.split("\n")[0])[1] if rc == 4 else rc), (rc, 0))
            neustart()
            gleich("und lässt sich rückgängig machen", aktiv(), (VORHER, "drucker heute"))
        else:
            gleich("Erst die Bestätigung gibt frei", (still(z.bestaetigen, z.unklar_summe())[1], dienst_fragen(), os.path.exists(z.FRUEHER + "/zurueck-stand.json")), (0, "erlaubt gut", False))

    # Ein zurückgenommenes Ziel kommt vollständig heraus, auch wenn es niemand geändert hat. Im Archiv kann es längst gelöscht sein
    neu_anfangen()
    holen(ein_plan(system=()))
    vor_arbeit = lambda art, was: (_ for _ in ()).throw(z.Problem("klemmt")) if was == "vergleichen" else None      # noqa: E731
    neustart()
    vor_arbeit = lambda art, was: None      # noqa: E731
    still(z.verwerfen)
    da = bild(still(z.herausholen, "1")[0].strip())
    gleich("Beide Fassungen kommen heraus", (da["config/katerc"], da.get("Nicht übernommen/config/katerc"), da.get("Nicht übernommen/config/kate/x")), ("heute", "damals", "damals"))
    aus, rc = still(z.entfernen, "1", "")
    gleich("und das Löschen nennt sie", (rc, ".config/katerc" in aus, "verworfen" in aus), (4, True, True))

    # Ein zurückgenommenes Ziel hat draußen einen zweiten Namen bekommen. Über ihn schreibt noch nach dem Neustart jemand hinein, und der Name verschwindet
    for wie in "verwerfen", "neuer Auftrag", "nochmal":
        neu_anfangen()
        holen(ein_plan(system=()))
        nr = z.dateien.lesen(z.datei("wartet"))["id"]

        def verbinden(art, was):
            if was == "vergleichen":
                if not os.path.exists(HOME + "/Dokumente/zweiter"):
                    os.link(HOME + "/.config/katerc", HOME + "/Dokumente/zweiter")
                raise z.Problem("klemmt")
        vor_arbeit = verbinden
        neustart()
        vor_arbeit = lambda art, was: None      # noqa: E731
        gleich("Zurückgenommen", (z.lage()["lage"], aktiv()[0][".config/katerc"]), ("gescheitert", "heute"))
        neustart()
        with open(HOME + "/Dokumente/zweiter", "a", encoding="utf-8") as offen:
            os.unlink(HOME + "/Dokumente/zweiter")
            if wie == "nochmal":
                still(z.nochmal)
            elif wie == "verwerfen":
                still(z.verwerfen)
            else:
                z.reste_weg(ICH)      # wie verwalten.sh
                gleich("Neuer Auftrag", holen(ein_plan([".config/vlc"], system=())), 0)
            neustart()
            neustart()
            gleich(f"Hat noch jemand offen, bleibt ({wie})", os.fstat(offen.fileno()).st_nlink, 1)
            offen.write(" und wichtig")
        gleich(f"Der Eintrag steht in der Ablage ({wie})", [e["id"] for s in z.register() for e in z.eintraege(s)].count(nr), 1)
        if wie == "nochmal":      # Der zweite Versuch gelang, dieselbe Datei ist jetzt wieder aktiv
            gleich("Es ist aktiv", aktiv()[0][".config/katerc"], "damals und wichtig")
            continue
        nr = next(str(s["nr"]) for s in z.register() for e in z.eintraege(s) if e["id"] == nr)
        texte = bild(still(z.herausholen, nr)[0].strip()).values()
        gleich(f"und es kommt heraus ({wie})", "damals und wichtig" in texte, True)
        aus, rc = still(z.entfernen, nr, "")
        gleich(f"Löschen warnt ({wie})", (rc, ".config/katerc" in aus), (4, True))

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
        for befehl in (["start"], ["uebernahme"], ["reste", ICH], ["verwerfen"], ["nochmal"], ["reparieren"], ["wechseln", "1"], ["entfernen", "1"], ["herausholen", "1"], ["holen", ICH, "x", "home", "{}"], ["vormerken", ICH, "x", "{}", "", ""]):
            leg(z.FRUEHER + "/zurueck-stand.json", "{}")
            sys.argv = ["x", *befehl]
            gleich(f"{befehl[0]} wartet auf den anderen Auftrag", ("schon ein anderer Auftrag" in str(still(z.main)[1]), aktiv()[0], os.path.exists(z.datei("wartet"))), (True, VORHER, True))
        code = f"import sys; sys.path.insert(0, {os.path.dirname(z.HIER)!r}); import zurueckdrehen as z; z.ABLAGE = {z.ABLAGE!r}; z.SPERRE_WARTEN = 0; z.sperren()"
        gleich("Mit weitergegebener Sperre geht es, ohne nicht", [subprocess.run(["bash", "-c", f'exec {a} "$0" -c "$1"', sys.executable, code], pass_fds=[f.fileno()], stderr=subprocess.DEVNULL, check=False).returncode
                                                                  for a in (f"8>&{f.fileno()}", "")], [0, 1])


def mit_stopp(tun, k, voll=""):
    """Beim k-ten Mal ist Schluss. Gibt zurück, wie oft es war. voll: Stattdessen scheitert dann das Schreiben, "einmal" oder von da an "immer" """
    global vor_arbeit
    n = [0]

    def stopp(*_):
        n[0] += 1
        if n[0] == k and not voll:
            raise Strom

    def schreiben(pfad, daten):
        stopp()
        if voll and (n[0] == k or voll == "immer" and n[0] > k):
            raise OSError(errno.ENOSPC, "voll")
        if pfad == z.datei("wartet") and daten["zustand"] != "vorbereitet":
            gleich("Ein begonnener Austausch wird nie ohne die Marke vermerkt, die alte Stände schützt", os.path.exists(z.datei("unfertig")), True)
        echt["schreiben"](pfad, daten)
    vor_arbeit = stopp
    z.dateien.schreiben = schreiben
    weg, z.weg = z.weg, lambda name: (stopp(), weg(name))[1]
    try:
        tun()
    except Strom:
        pass
    except OSError as x:      # So endet auch das echte Programm
        if x.errno != errno.ENOSPC or not voll:
            raise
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
        # Platte voll statt Strom weg: Danach gilt das Neue oder das Alte ganz, und Liste, Anzeige und Ablage sagen dasselbe
        for voll in "einmal", "immer":
            neu_anfangen()
            holen()
            mit_stopp(z.start, k, voll)
            neustart()
            gelungen = z.lage()["lage"] == "eingespielt"
            gleich(f"Start, Platte voll bei {k}, {voll}", (aktiv(), lagen(), lies(HOME + "/.config/katerc")),
                   ((ZURUECK, "drucker damals"), ([(1, "angewendet")], "eingespielt", False), "damals") if gelungen else ((VORHER, "drucker heute"), ([], "gescheitert", False), "heute"))
            if not gelungen:
                continue
            still(z.wechseln, "1", still(z.wechseln, "1", "")[0].split("\n")[0])
            mit_stopp(z.start, k, voll)
            neustart()
            gelungen = z.lage()["lage"] == "zurueck"
            gleich(f"Rückgängig, Platte voll bei {k}, {voll}", (aktiv(), lagen()),
                   ((VORHER, "drucker heute"), ([(1, "rueckgaengig")], "zurueck", False)) if gelungen else ((ZURUECK, "drucker damals"), ([(1, "angewendet")], "gescheitert", False)))
            zahl += 2
    # Hängt es am Platz, hilft Neustarten allein nicht. Das steht dabei
    leg(z.datei("unfertig"), "1")
    platz = os.statvfs
    for frei, soll in (10, True), (10**6, False):
        os.statvfs = lambda p, frei=frei: type("S", (), {"f_bavail": frei, "f_frsize": 4096, "f_files": 0, "f_favail": 0})
        leg(z.datei("wartet"), "{}")
        gleich(f"Unterbrochen, {frei} Blöcke frei", "fast kein Platz" in z.lage_text({"lage": "wartet", "namen": ["Kate"], "stand": "gestern", "richtung": "vor", "grund": ""}), soll)
    os.statvfs = platz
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


class Welt:
    """Eine zufällige, wiederholbare Abfolge. Was gelten muss, weiß dieses Modell nur aus dem, was der Test selbst hingelegt, geschrieben und vor jedem Start gesehen
    hat, nie aus der Ablage. Jeder Vorgang wird an allen Garantien gemessen:
      1. Jede offene Reparatur ist erreichbar, und ohne weitere Störung kommt alles in Ordnung
      2. Was Restwell meldet, gilt: jede Datei an ihrem Pfad, mit Inhalt, Rechten und Zeit. Nur wo gerade jemand schrieb, zählt auch dessen Fassung
      3. Zugesagte Kopien sind vollständig, liegen beim richtigen Eintrag und kommen beim Herausholen heraus. Jede Fassung eines Programms bleibt auffindbar
      4. Nichts verschwindet, solange es noch jemand offen hat, und nichts Zugesagtes ohne den Benutzer
      5. Ist nicht sicher, was gilt, sagt der Dienst das auch: keine alten Stände löschen, neue nicht als vollständig vermerken"""
    HEUTE = {".config/katerc": "heute", ".config/kate/x": "gleich", ".config/kate/y": "gleich", ".config/kate/Bookmarks.json": '{"heute": 1}', ".config/vlc/vlcrc": "vlc heute", "Dokumente/brief": "Brief"}
    ARCHIV = (".config/katerc", ".config/kate/x", ".config/kate/Bookmarks.json", ".config/kate/alt/z", ".config/vlc/vlcrc")
    dienst = {}

    def __init__(self, folge):
        self.folge, self.w, self.schwer, self.offenes = folge, random.Random(folge), folge % 3 == 0, folge % 3 == 1
        neu_anfangen(self.HEUTE)
        os.symlink("vlcrc", HOME + "/.config/vlc/verknuepft")
        leg(HOME + "/.config/vlc/eins", "zwei Namen")
        os.link(HOME + "/.config/vlc/eins", HOME + "/.config/vlc/zwei")
        self.zaehler, self.geschichte = 0, []
        self.quelle, self.kopie, self.letzter = {}, {}, {}      # je Vorgang: was aus dem Archiv kam, was zugesagt aufgehoben ist. Je Schritt: sein letzter Wechsel
        self.op = self.kaputt = None
        self.ziele = {}      # je zurückgenommenem Vorgang: was eingesetzt werden sollte. Auch das bleibt erreichbar
        self.beschrieben = set()      # (Vorgang, Pfad): Ein Programm schrieb dorthin, seit es dieses Ziel gibt. Vielleicht war es genau dessen Datei
        self.fassungen = set()      # (Pfad, Inhalt), die Programme schrieben, während Restwell arbeitete
        self.offen = []      # [Datei, Pfad beim Öffnen]
        self.soll, self.wartend = self.aktiv(), {}

    # --- sehen
    @staticmethod
    def lesen(ort, vorn=""):
        """{Pfad: (Inhalt, Rechte, Zeit, andere Namen derselben Datei)}, Verknüpfungen als "-> Ziel", Attribute und besondere Rechte von Ordnern unter Pfad/@"""
        aus, namen = {}, {}
        for o, ordner, d in os.walk(ort):
            for n in d:
                p = os.path.join(o, n)
                s, rel = os.lstat(p), vorn + os.path.relpath(p, ort)
                if os.path.islink(p):
                    aus[rel] = "-> " + os.readlink(p), 0, s.st_mtime_ns, ()
                else:
                    namen.setdefault(s.st_ino, []).append(rel)
                    aus[rel] = lies(p), s.st_mode & 0o777, s.st_mtime_ns, namen[s.st_ino]
            for n in ordner:
                p, marke = os.path.join(o, n), ""
                with contextlib.suppress(OSError):
                    marke = os.getxattr(p, "user.marke").decode()
                recht = os.stat(p).st_mode & 0o777
                if marke or recht == 0o711:
                    aus[vorn + os.path.relpath(p, ort) + "/@"] = marke, recht, 0, ()
        return {k: (*w[:3], tuple(sorted(set(w[3]) - {k}))) for k, w in aus.items()}

    def aktiv(self):
        return {**self.lesen(HOME + "/.config", ".config/"), **self.lesen(HOME + "/Dokumente", "Dokumente/"), **self.lesen(T + "/wurzel", "/")}

    def ort(self, art, nr):
        return f"{HOME}/.local/state/sicherung/ablage/{nr}" if art == "home" else f"{z.ABLAGE}/system/{nr}"

    def liegt(self, nr, was):
        return {**self.lesen(f"{self.ort('home', nr)}/{was}"), **self.lesen(f"{self.ort('system', nr)}/{was}", "/")}

    def inhalte(self, nr):
        """(Pfad, Inhalt) von allem, was in einem Eintrag liegt"""
        zusatz = {f"zusatz/{n}" for a in ("home", "system") if os.path.isdir(self.ort(a, nr) + "/zusatz") for n in os.listdir(self.ort(a, nr) + "/zusatz")}
        return {(p, w[0]) for was in ("sicher", "tausch", *zusatz) for p, w in self.liegt(nr, was).items()}

    def steht(self, name):
        return os.path.exists(z.datei(name))

    def mittendrin(self):
        """Der Austausch hat begonnen und ist noch nicht verbucht. Bis dahin zählt an Ordnern, was dieser Vorgang ergibt"""
        return self.steht("reparatur") or (z.dateien.lesen(z.datei("wartet")) or {"zustand": "vorbereitet"})["zustand"] != "vorbereitet"

    def neues(self):
        self.zaehler += 1
        return f"neu {self.zaehler}"

    def gut(self, was, ist, soll=True):
        gleich(f"Folge {self.folge}: {' > '.join(self.geschichte)}: {was}", ist, soll)

    @staticmethod
    def teil(alles_, pfade, drin=True):
        return {k: v for k, v in alles_.items() if any((k + "/").startswith(p + "/") for p in pfade) == drin}

    def gleicht(self, was, ist, soll, daneben):
        """daneben: {Pfad: Inhalte}, die dort jemand geschrieben hat, None für gelöscht. Dort zählt auch das, überall sonst nur genau das Erwartete"""
        falsch = {p: (ist.get(p), soll.get(p)) for p in ist.keys() | soll.keys() if ist.get(p) != soll.get(p) and (ist.get(p) or [None])[0] not in daneben.get(p, ())}
        self.gut(was + " (ist, soll)", falsch, {})

    # --- was andere währenddessen tun
    def geschrieben(self, pfad, inhalt):
        self.fassungen.add((pfad, inhalt))
        self.auch_recht(pfad, inhalt)
        self.wartend.setdefault(pfad, set()).add(inhalt)

    def auch_recht(self, pfad, inhalt):
        self.beschrieben |= {(nr, pfad) for nr in {*self.ziele, *(x["id"] for x in (self.op, self.kaputt) if x)}}
        for x in self.op, self.kaputt:
            if x:
                x["daneben"].setdefault(pfad, set()).add(inhalt)

    def programm(self):
        """Ein Programm öffnet eine aktive Datei, schreibt in eine längst geöffnete oder legt eine neue an"""
        tat = self.w.choice(["oeffnen", "oeffnen", "schreiben", "schreiben", "schreiben", "anlegen"])
        if tat == "oeffnen":
            da = sorted(p for p in self.aktiv() if not p.endswith("/@") and not p.startswith("Dok") and p not in (".config/vlc/verknuepft", ".config/vlc/eins", ".config/vlc/zwei"))
            if da:
                p = self.w.choice(da)
                self.offen.append((open(T + "/wurzel" + p if p[0] == "/" else f"{HOME}/{p}", "r+", encoding="utf-8"), p))      # noqa: SIM115
        elif tat == "anlegen":
            p = f".config/kate/dazwischen {self.zaehler}"
            leg(f"{HOME}/{p}", self.neues())
            self.geschrieben(p, lies(f"{HOME}/{p}"))
        elif self.offen:
            self.schreiben(*self.w.choice(self.offen))

    def schreiben(self, f, p):
        self.gut(f"{p} hat noch jemand offen, und Restwell hat es gelöscht", os.fstat(f.fileno()).st_nlink > 0)
        f.seek(0)
        self.fassungen.discard((p, f.read()))
        f.write(" " + self.neues())
        f.flush()
        f.seek(0)
        self.geschrieben(p, f.read())

    def schliessen(self, nur_geloeschte=False):
        for x in list(self.offen):
            if not nur_geloeschte or not os.fstat(x[0].fileno()).st_nlink:
                x[0].close()
                self.offen.remove(x)

    # --- Unterbrechen an jeder Stelle, an der etwas auf die Platte kommt oder verschwindet
    def laufen(self, tun, klemmt=(), strom=0, ab="", reden=0.0, voll=0, einmal=False):
        """voll: Ab dem wievielten Mal sich nichts mehr schreiben lässt, umbenennen und löschen aber schon. einmal: Gleich danach ist wieder Platz. klemmt: Aufgaben, die scheitern. strom: beim wievielten Mal Schluss ist, gezählt erst ab der Funktion ab. reden: wie oft Programme dazwischenkommen"""
        global vor_arbeit
        n, zaehlt, gescheitert = [0], [not ab], []
        alt = {(m, k): getattr(m, k) for m, k in ((z.dateien, "schreiben"), (z.dateien, "umbenennen"), (z.dateien, "loeschen"), (z.dateien, "loeschen_in"), (z, "weg"), (z, "verbuchen"))}

        def punkt():
            n[0] += zaehlt[0]
            if strom and n[0] == strom:
                raise Strom
            if self.w.random() < reden:
                self.programm()

        def huelle(f, name):
            def neu(*a, **k):
                zaehlt[0] = zaehlt[0] or name == ab
                punkt()
                if voll and n[0] >= voll and name == "schreiben" and not (einmal and gescheitert):
                    gescheitert.append(1)
                    raise OSError(errno.ENOSPC, "voll")
                return f(*a, **k)
            return neu

        def arbeit(art, was):
            punkt()
            if was in klemmt or voll and not einmal and n[0] >= voll and was == "vorbereiten":      # Nur das kopiert
                raise z.Problem("klemmt")
        for (m, k), f in alt.items():
            setattr(m, k, huelle(f, k))
        vor_arbeit = arbeit
        try:
            tun()
            return True
        except Strom:
            return False
        except OSError as x:      # So endet auch das echte Programm
            if x.errno != errno.ENOSPC or not voll:
                raise
            return False
        finally:
            for (m, k), f in alt.items():
                setattr(m, k, f)
            vor_arbeit = lambda art, was: None      # noqa: E731

    def stoerung(self):
        if self.offenes and self.w.random() < 0.6:      # Programme halten viele Dateien offen, und der Austausch wird zurückgenommen
            return {"klemmt": {"vergleichen"}, "reden": 0.3}
        if self.schwer:
            art = self.w.choice(["", "klemmt", "klemmt", "strom", "verbuchen"])
        else:
            art = self.w.choice(["", "", "klemmt", "strom", "verbuchen", "reden", "reden"])
        if self.w.random() < 0.15:
            ab = self.w.choice(["", "verbuchen", "umbenennen"])      # gezielt auch beim Eintragen des Ergebnisses und rund um den ersten Austausch
            return {"voll": self.w.randrange(1, 10 if ab else 60), "ab": ab, "einmal": self.w.random() < 0.7, "klemmt": self.w.choice([(), (), {"vergleichen"}]), "reden": self.w.choice([0, 0.1])}
        fest = {"vergleichen", "zuruecktauschen"}
        if art == "klemmt":
            alle = ["vorbereiten", "tauschen", "vergleichen", "ansehen", "zuruecktauschen", "aufheben_was", "aufheben", "abschliessen"]
            return {"klemmt": fest if self.schwer or self.w.random() < 0.4 else set(self.w.sample(alle, self.w.randrange(1, 4))), "reden": self.w.choice([0, 0.1])}
        if art == "strom":
            return {"strom": self.w.randrange(1, 90), "reden": self.w.choice([0, 0.05])}
        if art == "verbuchen":
            return {"strom": self.w.randrange(1, 14), "ab": art, "klemmt": self.w.choice([(), fest, {"vergleichen"}])}
        return {"reden": 0.15 if art else 0}

    # --- Neustart
    def neu_starten(self, **wie):
        self.schliessen()      # Einen Neustart überlebt keine offene Datei
        w, war = z.dateien.lesen(z.datei("wartet")), self.aktiv()
        if w and w["zustand"] == "vorbereitet":
            self.op = {"id": w["id"], "nr": w.get("nr"), "was": w["was"], "pfade": w["pfade"], "davor": war, "daneben": {}, "ziel": self.ziel(w)}
        elif w and w["was"] == "reparieren":
            self.op = {**self.kaputt, "was": "reparieren"} if not w.get("davor") else {"id": w["id"], "was": "teilreparatur", "pfade": w["pfade"], "davor": war, "daneben": {}, "ziel": {}}
        elif not w:
            self.op = None
        if not w or w["zustand"] == "vorbereitet":      # Sonst geht ein unterbrochener Austausch weiter, und was Programme dabei schrieben, ist noch da
            self.wartend = {}
        self.geschichte.append(f"start {wie}")

        self.angezeigt = z.lage()
        self.laufen(z.start, **wie)
        self.gestartet(war)
        self.pruefen()
        if self.w.random() < 0.5 and not self.schwer:      # Nach der Anmeldung ist manches noch offen
            for x in self.w.sample(self.offen, min(2, len(self.offen))):
                self.schreiben(*x)
                self.nachher()
            self.pruefen()

    def ziel(self, w):
        """Was nach dem Gelingen an den Pfaden gelten muss"""
        if w["was"] == "neu":
            return self.quelle[w["id"]]
        return self.kopie[self.kaputt["id"] if w["was"] == "ersatz" else self.letzter[w["nr"]]]

    def gestartet(self, war):
        """Was dieser Start laut Anzeige ergeben hat, und was deshalb gelten muss"""
        op, lage_ = self.op, (z.lage() or {}).get("lage", "")
        if not op:
            self.gleicht("Ein Start ohne Vormerkung ändert nichts", self.aktiv(), self.soll, self.wartend)
            self.gut("und auch nicht die Anzeige", z.lage(), self.angezeigt)
            return self.nachher()
        if self.steht("wartet"):
            if z.dateien.lesen(z.datei("wartet"))["zustand"] == "vorbereitet":
                self.gleicht("Noch ist nichts ausgetauscht", self.aktiv(), self.soll, self.wartend)
                self.nachher()
            return None      # unterbrochen, der nächste Start macht weiter. Bis dahin muss es gekennzeichnet sein
        wege[lage_] = wege.get(lage_, 0) + 1
        erlaubt = {"neu": ("eingespielt", "gescheitert", "reparatur"), "wechsel": ("eingespielt", "zurueck", "gescheitert", "reparatur"), "ersatz": ("repariert", "reparatur"),
                   "reparieren": ("repariert", "reparatur"), "teilreparatur": ("reparatur",)}[op["was"]]
        self.gut(f"Nach „{op['was']}“ gibt es nur diese Ergebnisse: {erlaubt}, gemeldet ist {lage_}", lage_ in erlaubt)
        davor, p = self.teil(op["davor"], op["pfade"]), op["pfade"]
        aussen, jetzt = self.teil(war, p, False), self.aktiv()
        if lage_ in ("eingespielt", "zurueck") or lage_ == "repariert" and op["was"] == "ersatz":
            self.gleicht(f"gemeldet ist {lage_}, dann gilt genau das Ziel", jetzt, {**aussen, **op["ziel"]}, {**op["daneben"], **self.wartend})
            self.kopie[op["id"]] = davor
            self.ziele.pop(op["id"], None)
            if op["was"] != "ersatz":
                self.letzter[z.lage()["nr"]] = op["id"]
            self.kaputt = None
        elif lage_ == "gescheitert" or lage_ == "repariert":
            self.gleicht(f"gemeldet ist {lage_}, dann gilt genau das Vorherige", jetzt, {**aussen, **davor}, op["daneben"])
            if op["was"] != "teilreparatur":
                self.ziele[op["id"]] = {p: x[0] for p, x in op["ziel"].items() if not p.endswith("/@")}
            self.kaputt = None
        elif lage_ == "reparatur":
            self.gut("Reparatur ist wirklich offen", self.steht("reparatur"))
            if op["was"] in ("neu", "wechsel"):
                self.kaputt = op
                self.ziele.pop(op["id"], None)      # Beim vorigen Versuch lag es in der Ablage, jetzt ist es vielleicht aktiv. Nach der Reparatur zählt es wieder
            if op["was"] in ("neu", "wechsel", "ersatz") and (z.dateien.lesen(z.datei("reparatur")) or {}).get("id") == op["id"]:
                self.kopie[op["id"]] = davor
        # Schrieb jemand währenddessen, steht in der Kopie seine Fassung oder die davor. Von hier an zählt, was wirklich darin liegt
        if op["id"] in self.kopie and os.path.isdir(self.ort("home", op["id"])) | os.path.isdir(self.ort("system", op["id"])) and op["was"] not in ("reparieren", "teilreparatur"):
            ist = self.liegt(op["id"], "sicher")
            self.gleicht("Die geschützte Kopie ist der Zustand von vorher", ist, self.kopie[op["id"]], op["daneben"])
            self.kopie[op["id"]] = ist
        self.soll = jetzt
        return None

    # --- die Garantien
    def nachher(self):
        """Jemand hat außerhalb von Restwell geschrieben. Mitten in einem offenen Vorgang ist beides recht, die alte Fassung und die neue"""
        self.soll = self.aktiv()

    def pruefen(self, heraus=False):
        global zahl
        zahl += 1
        b, w, r = z.buch(), z.dateien.lesen(z.datei("wartet")), z.dateien.lesen(z.datei("reparatur"))
        z.lage_text(z.lage())
        kaputt = [s["nr"] for s in b["liste"] if s["lage"] == "reparatur"]
        eintraege = {e["id"]: s for s in b["liste"] for e in z.eintraege(s)}
        unnoetig = bool(w)      # Ging der Strom weg, bevor etwas getauscht oder als alles verbucht war, ist die Vorsicht bis zum nächsten Start unnötig
        halb = bool(w and w["zustand"] in ("laeuft", "reparatur")) or bool(r)
        # 1
        if not w:
            self.gut("Reparatur ist erreichbar", kaputt, [r["nr"]] if r else [])
            self.gut("Anzeige passt", (z.lage() or {}).get("lage") == "reparatur", bool(r))
        self.gut("höchstens eine Reparatur", len(kaputt) <= 1)
        # 2 und 5: Entweder gilt genau das Erwartete, oder der Dienst weiß, dass es unklar ist
        marken = frozenset(x for x in os.listdir(z.ABLAGE) if x in ("unfertig", "reparatur", "unklar"))
        if marken not in self.dienst:
            self.dienst[marken] = dienst_fragen()
        if not (unnoetig and marken):
            self.gut("Der Dienst löscht nichts und nennt Neues unvollständig, genau wenn etwas offen ist", self.dienst[marken], "gesperrt offen" if halb else "erlaubt gut")
        if not halb and not w:
            self.gleicht("Es gilt, was gelten soll", self.aktiv(), self.soll, {})
        # 3 und 4
        for nr, soll in self.kopie.items():
            self.gut(f"Zugesagter Eintrag {nr} steht in der Liste", nr in eintraege)
            self.gleicht(f"Geschützte Kopie {nr}", self.liegt(nr, "sicher"), soll, {})
        jetzt = {(p, x[0]) for p, x in self.aktiv().items()}
        orte_ = {*eintraege, *(x["id"] for x in (w, r, z.dateien.lesen(z.datei("gescheitert"))) if x)}
        while r and r.get("davor"):
            r = r["davor"]
            orte_.add(r["id"])
        liegen = {x for nr in orte_ for x in self.inhalte(nr)}
        self.gut("Jede Fassung eines Programms ist noch da", self.fassungen - jetzt - liegen, set())
        if heraus and not w:      # nicht nur vorhanden, sondern für den Benutzer erreichbar, am richtigen Platz
            raus = {}
            for s in z.register():
                if any("system" in e["arten"] for e in z.eintraege(s)) and s["lage"] == "verfallen":
                    self.gut("Wo der Systemteil liegt, steht dabei", z.ABLAGE + "/system/" in z.sperrgrund(s))
                if not any("home" in e["arten"] for e in z.eintraege(s)):
                    continue
                aus = still(z.herausholen, str(s["nr"]))
                self.gut(f"Herausholen von {s['nr']}", aus[1], 0)
                ziel = aus[0].strip().split("\n")[0]
                raus[s["nr"]] = self.lesen(ziel)
                shutil.rmtree(ziel)
            for nr, soll in self.kopie.items():
                # Genau dieser Zustand liegt zusammen in einem Ordner: oben oder unter „Ältere Zustände“, mit Rechten, Zeiten, Verknüpfungen und gemeinsamen Namen
                da, soll = raus.get(eintraege[nr]["nr"], {}), {z.ohne_punkte(p): (*x[:3], tuple(sorted(map(z.ohne_punkte, x[3])))) for p, x in soll.items() if p[0] != "/"}
                staende = {"", *("/".join(k.split("/")[:2]) + "/" for k in da if k.startswith(z.txt("Ältere Zustände") + "/"))}
                fehlt = {o: {p: (da.get(o + p), x) for p, x in soll.items() if (w := da.get(o + p)) is None or (*w[:3], tuple(sorted(n[len(o):] for n in w[3]))) != x} for o in staende}
                self.gut(f"{nr} kommt genau so heraus", [] if not all(fehlt.values()) else fehlt, [])
            alle = [("/" + k, x[0]) for da in raus.values() for k, x in da.items()]
            for nr, soll in self.ziele.items():
                if nr in eintraege:      # Ein Versuch, von dem gar nichts aktiv war, verschwindet beim Verwerfen
                    self.gut(f"Auch das zurückgenommene Ziel von {nr} kommt heraus", {(p, i) for p, i in soll.items() if p[0] != "/" and (nr, p) not in self.beschrieben and not any(x == i and k.endswith("/" + z.ohne_punkte(p)) for k, x in alle)}, set())
            # Was in einem gescheiterten Versuch steckt, der sich noch wiederholen lässt, kommt erst danach in die Liste
            noch = {x for v in [z.dateien.lesen(z.datei("gescheitert"))] if v and v["id"] not in eintraege for x in self.inhalte(v["id"])}
            self.gut("Jede Fassung ist aktiv oder kommt heraus", {(p, x) for p, x in self.fassungen - jetzt - noch if p[0] != "/" and not any(i == x and k.endswith("/" + z.ohne_punkte(p.lstrip("/"))) for k, i in alle)}, set())

    # --- was der Benutzer tut
    def arbeiten(self):
        p = self.w.choice([".config/katerc", ".config/kate/x", ".config/kate/Bookmarks.json", ".config/kate/neu", ".config/vlc/vlcrc", "/etc/cups/drucker"])
        voll = T + "/wurzel" + p if p[0] == "/" else f"{HOME}/{p}"
        alt = lies(voll) if os.path.exists(voll) else None
        self.fassungen.discard((p, alt))
        neu = None
        if alt is not None and self.w.random() < 0.2:
            os.unlink(voll)
        else:
            neu = self.neues()
            if self.w.random() < 0.5 and alt is not None:
                leg(voll + ".tmp", neu)
                os.chmod(voll + ".tmp", 0o600)
                os.replace(voll + ".tmp", voll)
            else:
                leg(voll, neu)
        if self.steht("wartet") | self.steht("reparatur"):      # Ein Austausch steckt fest. Diese Fassung darf dadurch nicht verloren gehen
            self.auch_recht(p, neu)
            if neu:
                self.fassungen.add((p, neu))
        if self.w.random() < 0.3 and os.path.isdir(HOME + "/.config/kate") and not self.mittendrin():
            with contextlib.suppress(OSError):
                os.setxattr(HOME + "/.config/kate", "user.marke", self.neues().encode())
        if self.w.random() < 0.2 and os.path.isdir(HOME + "/.config/vlc") and not self.mittendrin():
            os.chmod(HOME + "/.config/vlc", self.w.choice([0o711, 0o755]))
        self.schliessen(nur_geloeschte=True)
        self.nachher()

    def holen(self):
        pfade = self.w.choice([(".config/katerc", ".config/kate"), (".config/kate",), (".config/vlc",), (".config/katerc", ".config/vlc")])
        system, archiv = self.w.choice([(), ("drucker",)]), {p: f"archiv {self.neues()}" for p in self.ARCHIV}
        z.reste_weg(ICH)      # wie verwalten.sh
        geraet = f"drucker {self.neues()}"
        rc = holen(ein_plan(pfade, system=system), archiv, paket("", {"etc/cups/drucker": geraet, "etc/hosts": "x"}))
        if rc == 0:
            nr = z.dateien.lesen(z.datei("wartet"))["id"]      # vielleicht in derselben Sekunde schon einmal vergeben und verworfen
            self.ziele.pop(nr, None)
            self.beschrieben = {x for x in self.beschrieben if x[0] != nr}
            self.quelle[z.dateien.lesen(z.datei("wartet"))["id"]] = {**{p: (x, 0o644, 0, ()) for p, x in self.teil(archiv, pfade).items()}, **({"/etc/cups/drucker": (geraet, 0o644, 0, ())} if system else {})}
        return f"{pfade} {system} {str(rc)[:20]}"

    def befehl(self, f, *a):
        """Auch ein Befehl kann mittendrin enden, wenn der Rechner ausgeht"""
        if self.w.random() < 0.15:
            aus = []
            if not self.laufen(lambda: aus.append(still(f, *a)), **{self.w.choice(["strom", "voll"]): self.w.randrange(1, 12)}, einmal=self.w.random() < 0.5):
                self.schliessen()
                return "", "Strom"
            return aus[0]
        return still(f, *a)

    def betrifft(self, s):
        """Was mit einem Eintrag gelöscht würde: seine Ordner, der gescheiterte Versuch dazu, ihr Inhalt, und was davon es nur dort gibt"""
        versuch = z.dateien.lesen(z.datei("gescheitert")) or {}
        ids = {e["id"] for e in [*z.eintraege(s), *s.get("offen", [])]} | ({versuch["id"]} if versuch.get("nr") == s["nr"] else set())
        vor = {x for nr in ids for x in self.inhalte(nr)}
        ziele = {(p, i) for nr in ids for p, i in self.ziele.get(nr, {}).items() if (nr, p) not in self.beschrieben}
        return ids, vor, (vor & (self.fassungen | ziele)) - {(p, x[0]) for p, x in self.aktiv().items()} - {(p, x[0]) for nr in ids for p, x in self.liegt(nr, "sicher").items()}

    def loeschen(self):
        s = self.w.choice([s for s in z.register() if self.w.random() < 0.8 and self.betrifft(s)[2]] or z.register())      # am liebsten, was Einmaliges enthält
        ids, vor, nur = self.betrifft(s)
        aus, rc = still(z.entfernen, str(s["nr"]), "")
        if nur:
            gewarnt[0] += rc == 4
            self.gut(f"Ohne Warnung darf Einmaliges nicht gelöscht werden: {nur}", rc != 0)
        if rc == 4:
            namen = [json.loads(x)[0] for x in aus.split("\n")[1:] if x]
            self.gut("Vor dem Löschen wird alles Einmalige genannt", {p for p, _ in nur if not any((p + "/").startswith(n + "/") for n in namen)}, set())
            aus, rc = self.befehl(z.entfernen, str(s["nr"]), aus.split("\n")[0])
        if rc in (0, "Strom") and (rc == 0 or s["nr"] not in [x["nr"] for x in z.buch()["liste"] if not x.get("geloescht")]):      # Das hat der Benutzer bestätigt
            self.fassungen -= vor
            self.kopie = {nr: x for nr, x in self.kopie.items() if nr not in ids}
            self.ziele = {nr: x for nr, x in self.ziele.items() if nr not in ids}
        self.schliessen(nur_geloeschte=True)
        return f"{s['nr']} {str(rc)[:20]}"

    def wechseln(self):
        s = self.w.choice(z.register())
        aus, rc = still(z.wechseln, str(s["nr"]), "")
        if rc == 4:
            aus, rc = self.befehl(z.wechseln, str(s["nr"]), aus.split("\n")[0])
        return f"{s['nr']} {str(rc)[:20]}"

    def handeln(self):
        tat = self.w.choice(["holen", "wechseln", "kopie", "kopie", "reparieren", "start", "start", "start"] if self.schwer and self.w.random() < 0.93 else
                            ["arbeiten", "arbeiten", "holen", "holen", "wechseln", "wechseln", "nochmal", "verwerfen", "reparieren", "kopie", "loeschen", "start", "start", "start", "start"])
        if self.offenes and self.w.random() < 0.7:
            tat = self.w.choice(["holen", "verwerfen", "nochmal", "schreiben", "schreiben", "start", "start", "loeschen"])
        if tat == "schreiben":
            if self.offen:
                self.geschichte.append("schreiben")
                if not (self.steht("wartet") or self.steht("reparatur")):
                    self.op = None
                self.schreiben(*self.w.choice(self.offen))
                self.nachher()
                self.pruefen()
            return None
        if tat == "start":
            return self.neu_starten(**self.stoerung())
        if tat in ("wechseln", "loeschen") and not z.register():
            return None
        self.geschichte.append(tat)
        if tat in ("arbeiten", "holen", "wechseln", "loeschen"):
            self.geschichte[-1] += f" {getattr(self, tat)()}"
        else:
            self.geschichte[-1] += f" {str(self.befehl(*((z.reparieren, 'kopie' if tat == 'kopie' else '') if tat in ('kopie', 'reparieren') else (getattr(z, tat),)))[1])[:20]}"
        return self.pruefen(self.w.random() < 0.1)

    def zu_ende(self):
        """1: Ohne weitere Störung kommt alles in Ordnung, auch nach mehreren gescheiterten Reparaturversuchen ineinander"""
        for _ in range(12):
            if self.steht("wartet"):
                self.neu_starten()
            elif self.steht("reparatur"):
                womit = self.w.choice(["", "kopie"])
                self.geschichte.append(f"reparieren {womit}")
                self.gut("Reparatur lässt sich vormerken", still(z.reparieren, womit)[1], 0)
                self.pruefen()
            else:
                break
        self.gut("am Ende ist alles in Ordnung", [n for n in ("wartet", "reparatur", "unfertig") if self.steht(n)], [])
        still(z.verwerfen)
        self.neu_starten()
        self.neu_starten()
        self.pruefen(heraus=True)
        self.schliessen()


wege, gewarnt = {}, [0]


def dienst_fragen():
    """Die echten Funktionen aus dienst.sh, zu genau dem Zustand, der gerade in der Ablage liegt"""
    ort_ = os.path.dirname(z.__file__)
    p = subprocess.run(["bash", "-c", '''source <(sed -n '/^zurueck_offen() /,/^}/p;/^loeschen_erlaubt() /,/^}/p;/^hinweis() /,/^}/p' "$1/dienst.sh")
        log() { :; }; txt() { printf "$@"; }; schaden_marke() { echo /fehlt; }; archiv_kurz() { echo x; }; archiv_ort() { echo /; }; unverglichen() { return 1; }; cloud_luecken() { :; }
        ALARM=/fehlt STATUS_DIR=/fehlt HINWEISE=() ZURUECK_ABLAGE="$2" ZURUECK_FRUEHER="$3" UNVERGLICHEN="" UNMARKIERT="" MERKEN_KAPUTT=""
        if loeschen_erlaubt; then echo -n "erlaubt "; else echo -n "gesperrt "; fi; if zurueck_offen; then echo offen; else echo gut; fi''', "x", ort_, z.ABLAGE, z.FRUEHER + "/zurueck-stand.json"], capture_output=True, text=True, check=False)
    return p.stdout.strip() or p.stderr


def garantien(nr, von):
    for folge in range(nr, int(os.environ.get("FOLGEN", "480")), von):
        x = Welt(folge)
        for _ in range(16):
            x.handeln()
        x.zu_ende()
    gleich("Alle Ausgänge kamen vor", {"eingespielt", "zurueck", "gescheitert", "reparatur", "repariert"} - wege.keys(), set())


def zustand(ziel):
    """Echte Zustände der Ablage für staende.sh, je einer in ziel/NAME"""
    global vor_arbeit

    def klemmen(art, was):
        if was in ("vergleichen", "zuruecktauschen"):
            raise z.Problem("klemmt")

    def ablegen(name):
        shutil.copytree(z.ABLAGE, f"{ziel}/{name}")
    neu_anfangen()
    holen()
    ablegen("vorgemerkt")
    vor_arbeit = lambda art, was: (_ for _ in ()).throw(Strom()) if was == "vergleichen" else None      # noqa: E731
    with contextlib.suppress(Strom):
        z.start()
    ablegen("unterbrochen")
    vor_arbeit = klemmen
    neustart()
    ablegen("reparatur")
    still(z.reparieren, "kopie")
    neustart()
    ablegen("reparatur-gescheitert")
    vor_arbeit = lambda art, was: None      # noqa: E731
    still(z.reparieren, "kopie")
    neustart()
    ablegen("repariert")
    leg(z.datei("unklar"), "{}")
    ablegen("unklar")


if TEIL in ("ablauf", "alles"):
    ablauf()
if TEIL == "zustand":
    zustand(sys.argv[2])
if TEIL in ("garantien", "alles"):
    garantien(*map(int, (sys.argv[2:] + ["0/1"])[0].split("/")))
if TEIL in ("strom", "alles"):
    strom()
if TEIL in ("ablauf", "strom", "garantien", "zustand", "alles"):
    os.chdir("/")
    shutil.rmtree(T)
    os.chown, shutil.which, z.pwd.getpwnam = echt["chown"], echt["which"], echt["getpwnam"]
if TEIL in ("ablauf", "strom", "garantien", "zustand"):
    print(f"alles in Ordnung, {f'{gewarnt[0]} Warnungen vor Einmaligem, ' if TEIL == 'garantien' else ''}{zahl} {'Vorgänge geprüft' if TEIL == 'garantien' else 'Unterbrechungen'}")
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
    "plasma": [".config/kwinrc", ".config/plasmashellrc", ".local/share/kscreen"], "terminal": [".bashrc"], "prog:kate": [".config/kate", ".config/katerc", ".config/katevirc"],
    "prog:vlc": [".config/vlc"], "daten:kate": [".local/share/kate"], "daten:mozilla": [".mozilla"], "daten:thunderbird": [".thunderbird"],
    "daten:chromium": [".config/chromium"], "daten:org.gimp.gimp": [".var/app/org.gimp.GIMP"], "daten:btop": ["snap/btop"], "daten:gross": [".config/gross"]})
gleich("Zusätzliche Dateien gehören zu ihrem Programm", [z.programm(".config/" + n) for n in ("katevirc", "kateschemarc", "katesyntaxhighlightingrc", "katestaterc", "virc", "katexyzrc")],
       ["kate", "kate", "kate", "kate", "vi", "katexyz"])
gleich("Namen wie im Startmenü", [g[k]["name"] for k in ("prog:kate", "daten:mozilla", "daten:org.gimp.gimp", "daten:btop")], ["Kate", "Firefox", "GIMP", "btop"])
gleich("Später Angelegtes gehört dazu", [x["weg"] for x in g.values() if x["weg"]], [[".config/kwinrulesrc"]])
# Auch bei Programmen. Daten verschwinden aber nicht, wenn nur Einstellungen gewählt sind, sie werden genannt
g = {x["id"]: x for x in z.gruppen([(".config/katerc", 1), (".config/vlc/vlcrc", 1), (".local/share/vlc/x", 1)],
                                   [(".config/kate", 1), (".config/kate/neu", 1), (".local/share/kate", 1), (".config/vlcrc", 1), (".local/share/vlc", 1), (".config/okularrc", 1), (".ssh", 1)])}
gleich("Programme: Neues dazu, Daten bleiben und werden genannt", {k: (x["weg"], x["bleibt"]) for k, x in g.items()},
       {"prog:kate": ([".config/kate"], [".local/share/kate"]), "prog:vlc": ([".config/vlcrc"], []), "daten:vlc": ([], [])})
p_ = z.plan_machen([g["prog:kate"]], [], "a" * 64, "1.1.", "")
z.plan_pruefen(json.dumps(p_))
gleich("Im Plan", (p_["gruppen"], p_["weg"], p_["bleibt"]), (["prog:kate"], [".config/kate"], [".local/share/kate"]))

# Bewusst nur die Einstellungen gewählt: Daten desselben Programms, die es schon gibt, sind beim Neustart nichts Neues. Wirklich Neues schon
T = tempfile.mkdtemp()
for p in (".config/katerc", ".local/share/kate/x"):
    leg(f"{T}/{p}", "x")
g = {x["id"]: x for x in z.gruppen([(".config/katerc", 1), (".local/share/kate", 1), (".local/share/kate/x", 1), (".config/kateschemarc", 1)], z.heute(T))}
p_ = z.plan_pruefen(json.dumps(z.plan_machen([g["prog:kate"]], [], "a" * 64, "1.1.", "")))
bekannt = p_["pfade"] + p_["weg"] + p_["bleibt"] + p_["daneben"]
gleich("Nicht gewählte Daten sind bekannt", (p_["daneben"], p_["bleibt"], z.spaeter(T, p_["gruppen"], bekannt)), ([".config/katerc", ".local/share/kate"], [], []))
leg(T + "/.config/katevirc", "x")
gleich("Neues wird erkannt", z.spaeter(T, p_["gruppen"], bekannt), [".config/katevirc"])
shutil.rmtree(T)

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
# Vollständige gehen vor, in der Cloud zählt der Vermerk. Gibt es nur einen unvollständigen, fragt Restwell eigens nach
for marke, bestaetigt, halb_ in (["unvollstaendig", "zurueckdrehen-unfertig"], False, True), (["unbestaetigt"], False, True), (["unbestaetigt"], True, False):
    alt_ = {"id": "s0", "time": "2026-12-10T04:59:00+01:00", "hostname": "a", "tags": ["system"]}
    neu_ = {"id": "s1", "time": "2026-12-10T05:01:00+01:00", "hostname": "a", "tags": ["system", *marke]}
    rest_ = [S[0]] + ([{"id": "v", "time": "2026-12-10T05:02:00+01:00", "hostname": "a", "tags": ["vollstaendig-s1"]}] if bestaetigt else [])
    gleich(f"Systemteil {marke}, bestätigt {bestaetigt}", (z.systemstand([alt_, neu_, *rest_], "h1"), z.systemstand([neu_, *rest_], "h1"), z.system_halb([neu_, *rest_], "s1")), ("s0" if halb_ else "s1", "s1", halb_))
print(f"alles in Ordnung, {zahl} Abbrüche und Fehler")
