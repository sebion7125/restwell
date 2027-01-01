#!/usr/bin/env python3
"""Der Austausch beim Zurückdrehen: Abbruch und Fehler an jeder schreibenden Stelle, Programme, die dazwischenschreiben, Hardlinks und Sonderfälle."""
import errno
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "paket"))
import austausch as a      # noqa: E402
import dateien as d      # noqa: E402

WURZEL = tempfile.mkdtemp(prefix="austausch-")
echt = {n: getattr(os, n) for n in ("mkdir", "link", "symlink", "unlink", "rmdir", "replace", "write", "utime", "sync", "ftruncate")}
umbenannt = d.umbenennen


def umbenennen(von, nach, wie=d.NICHT_ERSETZEN):
    """Wie auf XFS: Beim Tauschen zwischen verschiedenen Ordnern bekommen Ordner eine neue Änderungszeit, innerhalb desselben nicht (in einer VM nachgemessen)"""
    umbenannt(von, nach, wie)
    if wie == d.TAUSCHEN and os.path.dirname(von) != os.path.dirname(nach):
        for p in von, nach:
            with d.contextlib.suppress(FileNotFoundError):
                if os.path.isdir(p) and not os.path.islink(p):
                    echt["utime"](p)


zahl = {"Stelle": 0, "Fall": 0}
stelle = lambda name: None      # noqa: E731


class Strom(BaseException):
    pass


def huelle(f, name):
    def neu(*x, **k):
        stelle(name)
        return f(*x, **k)
    return neu


for n_, f_ in echt.items():
    setattr(os, n_, huelle(f_, n_))
d.umbenennen = huelle(umbenennen, "umbenennen")
geoeffnet = os.open


def oeffnen(pfad, flags, *x, **k):
    if flags & os.O_CREAT:
        stelle("anlegen")
    return geoeffnet(pfad, flags, *x, **k)


os.open = oeffnen
BRAUCHT_PLATZ = {"anlegen", "write", "mkdir", "link", "symlink"}


def gleich(was, ist, soll):
    if ist != soll:
        sys.exit(f"{was}:\n  {ist}\nstatt\n  {soll}")


def bau(ort, was):
    """{Pfad: Text | None (Ordner) | ("->", Ziel) | ("=", Pfad derselben Datei)}"""
    for p, w in was.items():
        voll = os.path.join(ort, p)
        os.makedirs(voll if w is None else os.path.dirname(voll), exist_ok=True)
        if isinstance(w, tuple):
            (os.symlink if w[0] == "->" else os.link)(w[1] if w[0] == "->" else os.path.join(ort, w[1]), voll)
        elif w is not None:
            with open(voll, "w", encoding="utf-8") as f:
                f.write(w)


def bild(ort):
    """Alles darunter mit Inhalt, Rechten, Zeit und den Namen derselben Datei"""
    aus, namen = {}, {}
    for o, ordner, dateien_ in os.walk(ort):
        for n in ordner + dateien_:
            p = os.path.join(o, n)
            s, rel = os.lstat(p), os.path.relpath(p, ort)
            if os.path.islink(p):
                aus[rel] = os.readlink(p)
            elif os.path.isdir(p):
                aus[rel] = oct(s.st_mode)
            else:
                with open(p, encoding="utf-8") as f:
                    aus[rel] = [f.read(), oct(s.st_mode), s.st_mtime_ns, namen.setdefault(s.st_ino, rel)]
    return aus


def texte(*orte):
    return {w[0] for o in orte for w in bild(o).values() if isinstance(w, list)}


HEUTE = {".config/a/x": "a heute", ".config/a/tief/y": "y heute", ".config/a/link": ("->", "x"), ".config/a/zwei": ("=", ".config/a/x"), ".config/brc": "b heute", ".config/nurneu": "gab es damals nicht",
         ".config/a/bleibt": "heutig", ".config/unbeteiligt": "u", ".ordner/z": "z heute", "Dokumente/brief": "Brief"}
DAMALS = {".config/a/x": "a damals", ".config/a/neben": "neben damals", ".config/brc": "b damals", ".config/nuralt/n": "gibt es heute nicht", ".ordner": "war damals eine Datei"}
PFADE = {".config/a": True, ".config/brc": True, ".config/nurneu": False, ".config/nuralt": True, ".ordner": True}
SYS_HEUTE, SYS_DAMALS = {"cups/drucker": "drucker heute"}, {"cups/drucker": "drucker damals"}


class Fall:
    def __init__(self, behalten=(".config/a/bleibt",)):
        zahl["Fall"] += 1
        self.o = tempfile.mkdtemp(dir=WURZEL)
        self.basis = {"home": os.path.join(self.o, "heim"), "system": os.path.join(self.o, "etc")}
        self.ort = {n: os.path.join(self.o, "ablage-" + n) for n in self.basis}
        bau(self.basis["home"], HEUTE)
        bau(self.basis["system"], SYS_HEUTE)
        for n, ziel, punkte, bleibt in (("home", DAMALS, PFADE, behalten), ("system", SYS_DAMALS, {"cups": True}, ())):
            bau(os.path.join(self.ort[n], "tausch"), ziel)
            with open(os.path.join(self.ort[n], "plan.json"), "w", encoding="utf-8") as f:
                json.dump({"basis": self.basis[n], "punkte": [{"pfad": p, "neu": w} for p, w in punkte.items()], "behalten": list(bleibt)}, f)
            a.Teil(self.ort[n]).ziel_merken()
        self.vorher = {n: bild(b) for n, b in self.basis.items()}
        self.zeiten = [self.zeit("home", ".config/a"), self.zeit("system", "cups")], [os.stat(os.path.join(self.ort[n], "tausch", p)).st_mtime_ns for n, p in (("home", ".config/a"), ("system", "cups"))]
        self.datei = os.path.join(self.o, "protokoll.json")
        d.schreiben(self.datei, {"zustand": a.VORBEREITET, "teile": {"home": {}, "system": {}}})
        self.vor_ruf = lambda n, was: None

    def ruf(self, n, was, angabe):
        self.vor_ruf(n, was)
        if was in ("zuruecktauschen", "aufheben"):
            gleich("Vor jedem Schritt zurück steht die Richtung im Protokoll", d.lesen(self.datei)["richtung"], "zurueck")
        aus = getattr(a.Teil(self.ort[n]), was)(*([] if was == "probe" else [angabe]))
        return json.loads(json.dumps(aus))      # wie zwischen zwei Prozessen

    def vorgang(self):
        return a.Vorgang(d.lesen(self.datei), self.ruf, lambda p: d.schreiben(self.datei, p))

    def laufen(self):
        return self.vorgang().laufen()

    def aktiv(self):
        return {n: bild(b) for n, b in self.basis.items()}

    def ablage(self, art, n="home"):
        return bild(os.path.join(self.ort[n], art))

    def zeit(self, n, p):
        return os.stat(os.path.join(self.basis[n], p)).st_mtime_ns

    def ist_vorher(self, was):
        gleich(f"{was}: Zeiten der Ordner wie vorher", [self.zeit("home", ".config/a"), self.zeit("system", "cups")], self.zeiten[0])
        aktiv = self.aktiv()
        for n in self.vorher:
            gleich(f"{was}: alles wie vorher ({n})", {k: v for k, v in aktiv[n].items()}, self.vorher[n])

    def ist_damals(self, was, bleibt="heutig"):
        h, s = self.aktiv().values()
        soll = {".config/a/x": "a damals", ".config/a/neben": "neben damals", ".config/brc": "b damals", ".config/nuralt/n": "gibt es heute nicht", ".ordner": "war damals eine Datei",
                ".config/unbeteiligt": "u", "Dokumente/brief": "Brief", **({".config/a/bleibt": bleibt} if bleibt else {})}
        gleich(f"{was}: genau wie damals", {k: v[0] for k, v in h.items() if isinstance(v, list)}, soll)
        gleich(f"{was}: System", s["cups/drucker"][0], "drucker damals")
        gleich(f"{was}: Zeit des Ordners wie damals", self.zeit("system", "cups"), self.zeiten[1][1])
        for n, p in (("home", list(PFADE)), ("system", ["cups"])):      # die geschützte Kopie ist genau der Zustand davor
            soll = {k: v for k, v in self.vorher[n].items() if any((k + "/").startswith(x + "/") for x in p)}
            for art in "sicher", "tausch":
                ist = {k: v for k, v in self.ablage(art, n).items() if k != ".config"}
                gleich(f"{was}: {art} enthält den Zustand davor ({n})", ist, soll)
        innen = {os.lstat(os.path.join(o, x)).st_ino for o, _, y in os.walk(os.path.join(self.ort["home"], "sicher")) for x in y if not os.path.islink(os.path.join(o, x))}
        aussen = {os.lstat(os.path.join(o, x)).st_ino for q in (self.basis["home"], os.path.join(self.ort["home"], "tausch")) for o, _, y in os.walk(q) for x in y}
        gleich(f"{was}: sicher ist mit nichts verbunden", innen & aussen, set())

    def weg(self):
        shutil.rmtree(self.o)


def bei(k, was):
    """Beim k-ten Schreiben: was(name)"""
    global stelle
    n = 0

    def neu(name):
        nonlocal n
        n += 1
        if n == k:
            zahl["Stelle"] += 1
        was(n - k, name)
    stelle = neu
    return lambda: n


def platte_voll(k, strom):
    """Ab der k-ten Stelle scheitert alles, was Platz braucht. strom: Beim nächsten Umbenennen danach ist ganz Schluss"""
    def was(diff, name):
        if diff >= 0 and name in BRAUCHT_PLATZ:
            raise OSError(errno.ENOSPC, "voll")
        if diff >= 0 and strom and name == "umbenennen":
            raise Strom
    bei(k, was)


def anteil(stellen):
    """Mit "NR/VON" als zweitem Argument nur jede VON-te Stelle. Alle Teile zusammen prüfen alles, nebeneinander geht es schneller"""
    nr, von = map(int, (sys.argv[2:] + ["0/1"])[0].split("/"))
    return [k for i, k in enumerate(stellen) if i % von == nr]


def ruhe():
    global stelle
    stelle = lambda name: None      # noqa: E731


def abbrueche():
    f = Fall()
    zaehler = bei(-1, lambda diff, name: None)
    gleich("Ohne Störung gelingt es", f.laufen()["ergebnis"], a.GELUNGEN)
    ruhe()
    f.ist_damals("ohne Störung")
    f.weg()
    gesamt = zaehler()

    def strom(diff, name):
        if diff == 0:
            raise Strom

    def einmal(diff, name):
        if diff == 0:
            raise OSError(errno.ENOSPC, "voll")

    def immer(diff, name):
        if diff >= 0:
            raise OSError(errno.EIO, "kaputt")
    for k in anteil(range(1, gesamt + 1)):
        f = Fall()
        bei(k, strom)
        try:
            f.laufen()
        except Strom:
            pass
        ruhe()
        p = f.laufen()
        gleich(f"Stromausfall an Stelle {k}: geht von selbst weiter", (p["zustand"], p.get("ergebnis")), (a.FERTIG, a.GELUNGEN))
        f.ist_damals(f"Stromausfall an Stelle {k}")
        f.weg()
        for art, was in (("einmal", einmal), ("dauerhaft", immer)):
            f = Fall()
            bei(k, was)
            try:
                f.laufen()
            except OSError:
                pass      # Schon das Protokoll ließ sich nicht schreiben
            ruhe()
            p = f.laufen()
            if p["zustand"] == a.REPARATUR:
                p = f.vorgang().reparieren()
            gleich(f"Fehler {art} an Stelle {k}: kommt zu einem Ende", p["zustand"], a.FERTIG)
            if p["ergebnis"] == a.GELUNGEN:
                f.ist_damals(f"Fehler {art} an Stelle {k}")
            else:
                f.ist_vorher(f"Fehler {art} an Stelle {k}")
            f.weg()
        # Platte voll: Ab hier lässt sich nichts mehr schreiben, umbenennen und löschen aber schon. Auch mehrere Anläufe ändern daran nichts, und dazwischen geht vielleicht der Strom weg
        for dazu in False, True:
            f = Fall()
            for versuch in range(3):
                platte_voll(k if not versuch else 1, dazu and versuch == 1)
                try:
                    p = f.laufen()
                    gleich(f"Platte voll ab Stelle {k}: Was gemeldet wird, steht auch auf der Platte", [d.lesen(f.datei).get(x) for x in ("zustand", "ergebnis")], [p.get(x) for x in ("zustand", "ergebnis")])
                except (Strom, OSError):
                    pass
                ruhe()
                gleich(f"Platte voll ab Stelle {k}: nichts verloren", {"a heute", "y heute", "b heute", "z heute", "gab es damals nicht"} <= texte(f.basis["home"], f.ort["home"]), True)
            p = f.laufen()
            if p["zustand"] == a.REPARATUR:
                p = f.vorgang().reparieren()
            gleich(f"Platte voll ab Stelle {k}: kommt mit wieder freiem Platz zu einem Ende", p["zustand"], a.FERTIG)
            (f.ist_damals if p["ergebnis"] == a.GELUNGEN else f.ist_vorher)(f"Platte voll ab Stelle {k}")
            f.weg()
    # Auch der Rückweg selbst darf überall abbrechen
    def stoeren(f, mal=1):
        offen = [mal]

        def vor(n, was):
            if was == "vergleichen" and offen[0]:
                offen[0] -= 1
                with open(os.path.join(f.basis["home"], ".config/a/x"), "a", encoding="utf-8") as g:
                    g.write(" und bearbeitet")
                raise a.Problem("Störung")
        f.vor_ruf = vor
    f = Fall()
    stoeren(f)
    zaehler = bei(-1, lambda diff, name: None)
    p = f.laufen()
    ruhe()
    gleich("Störung beim Vergleich", p["ergebnis"], a.ZURUECK)
    f.ist_vorher("Störung beim Vergleich")
    gleich("Bearbeitetes ist aufgehoben", "a damals und bearbeitet" in texte(os.path.join(f.ort["home"], "zusatz")), True)
    f.weg()
    for k in anteil(range(gesamt - 20, zaehler() + 1)):
        for was in strom, immer, None:
            f = Fall()
            stoeren(f)
            if was:
                bei(k, was)
            else:
                platte_voll(k, False)
            try:
                f.laufen()
            except (Strom, OSError):
                pass
            ruhe()
            p = f.laufen()
            if p["zustand"] == a.REPARATUR:
                p = f.vorgang().reparieren()
            gleich(f"Rückweg, Stelle {k}: kommt zu einem Ende", p["zustand"], a.FERTIG)
            if p["ergebnis"] == a.ZURUECK:
                f.ist_vorher(f"Rückweg, Stelle {k}")
            alles = texte(f.basis["home"], f.ort["home"])
            gleich(f"Rückweg, Stelle {k}: nichts verloren", {"a heute", "y heute", "b heute", "z heute", "gab es damals nicht"} <= alles and ("a damals und bearbeitet" in alles or "a damals" in alles), True)
            f.weg()


def dazwischen():
    """Ein Programm schreibt genau bei einem der Umbenennungen, davor oder gleich danach. Nichts davon darf verloren gehen"""
    def ersetzen(p):
        with open(p + ".tmp", "w", encoding="utf-8") as g:
            g.write("vom Dienst")
        echt["replace"](p + ".tmp", p)

    def anhaengen(p):
        with open(p, "a", encoding="utf-8") as g:
            g.write("vom Dienst")

    def neu(p):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        anhaengen(p)

    def loeschen(p):
        with d.contextlib.suppress(FileNotFoundError):
            echt["unlink"](p)
    for tat in ersetzen, anhaengen, neu, loeschen:
        for ziel in ".config/brc", ".config/a/x", ".config/nuralt/n", ".config/nurneu", ".ordner":
            for k in anteil(range(1, 10)):
                for danach in False, True:
                    f, n = Fall(), [0]

                    def um(*x, f=f, n=n, k=k, danach=danach, tat=tat, ziel=ziel):
                        if x[0].endswith(".neu"):
                            return umbenennen(*x)
                        n[0] += 1
                        if n[0] == k and not danach:
                            with d.contextlib.suppress(OSError):
                                tat(os.path.join(f.basis["home"], ziel))
                        umbenennen(*x)
                        if n[0] == k and danach:
                            with d.contextlib.suppress(OSError):
                                tat(os.path.join(f.basis["home"], ziel))
                    d.umbenennen = um
                    p = f.laufen()
                    d.umbenennen = huelle(umbenennen, "umbenennen")
                    was = f"{tat.__name__} {ziel} bei {k}{' danach' if danach else ''}"
                    gleich(f"{was}: kommt zu einem Ende", p["zustand"], a.FERTIG)
                    zahl["Stelle"] += 1
                    alles = texte(f.basis["home"], f.ort["home"])
                    fehlt = {"a heute", "y heute", "b heute", "z heute", "gab es damals nicht"} - {t.removesuffix("vom Dienst") for t in alles}
                    if tat is loeschen:
                        fehlt -= {{".config/brc": "b heute", ".config/nurneu": "gab es damals nicht"}.get(ziel)}      # vor dem Austausch vom Programm selbst gelöscht
                    if tat is ersetzen and p.get("zweiter"):      # Das Programm selbst hat seine Datei vor dem Austausch ersetzt. Geschützt ist dann die neue
                        gleich(f"{was}: die neue Fassung ist geschützt", "vom Dienst" in texte(os.path.join(f.ort["home"], "sicher")), True)
                        fehlt -= {{".config/brc": "b heute", ".config/a/x": "a heute", ".config/nurneu": "gab es damals nicht"}.get(ziel)}
                    gleich(f"{was}: vom Vorherigen fehlt nichts", fehlt, set())
                    if p["ergebnis"] == a.GELUNGEN:      # Dann muss auch die geschützte Kopie genau stimmen
                        if not p.get("zweiter"):
                            gleich(f"{was}: sicher ist wie vorher", f.ablage("sicher")[".config/brc"], f.vorher["home"][".config/brc"])
                        gleich(f"{was}: und das Original ebenso", texte(os.path.join(f.ort["home"], "tausch")), texte(os.path.join(f.ort["home"], "sicher")))
                    f.weg()


def erste_kopie():
    """Ein Programm ändert das Original über eine offene Datei. Was die erste geschützte Kopie enthielt, bleibt, auch wenn beim zweiten Versuch an jeder
    Stelle der Strom ausfällt oder das Schreiben scheitert"""
    def fall():
        f, offen = Fall(), []

        def programm(n, was):
            if (n, was) == ("home", "tauschen") and not offen:
                offen.append(open(os.path.join(f.basis["home"], ".config/a/x"), "r+", encoding="utf-8"))      # noqa: SIM115
            if (n, was) == ("home", "vergleichen") and offen and not offen[0].closed:
                with offen[0] as g:
                    g.write("A HEUTE")
                geschrieben.append(1)
        f.vor_ruf, geschrieben = programm, []
        return f, geschrieben
    f, _ = fall()
    n = bei(0, lambda k, name: None)
    gleich("Beim zweiten Mal gelingt es", f.laufen()["ergebnis"], a.GELUNGEN)
    zahl_ = n()
    ruhe()
    f.weg()
    for wie in "strom", "voll":
        for k in anteil(range(1, zahl_ + 1)):
            f, geschrieben = fall()

            def stoeren(rest, name, wie=wie):
                if rest == 0:
                    if wie == "strom":
                        raise Strom
                    raise OSError(errno.ENOSPC, "voll")
            bei(k, stoeren)
            try:
                p = f.laufen()
            except (Strom, OSError):
                p = None
            ruhe()
            if p is None:
                f.laufen()
            jetzt = texte(*f.ort.values(), *f.basis.values())
            gleich(f"{wie} an Stelle {k}: beide Fassungen sind noch da", ("a heute" in jetzt, not geschrieben or "A HEUTE" in jetzt), (True, True))
            f.weg()


def einhaengen():
    """Mitten im Kopieren wird kurz etwas anderes eingehängt, gleich groß und gleich alt. Hängt wirklich ein, braucht deshalb root in einem eigenen Bereich:
    unshare -rm python3 tests/austausch.py einhaengen"""
    for was in ".config/a/x", ".config/a/tief", ".config/a":
        f, kopieren = Fall(), d.Kopierer.kopieren
        ziel, anderes = os.path.join(f.basis["home"], was), os.path.join(f.o, "anderes")
        (shutil.copytree if os.path.isdir(ziel) else shutil.copy2)(ziel, anderes)
        for o in [anderes] if os.path.isfile(anderes) else [os.path.join(x, n) for x, _, y in os.walk(anderes) for n in y]:
            s = os.stat(o)
            with open(o, "r+b") as g:
                g.write(b"#" * s.st_size)
            echt["utime"](o, ns=(s.st_atime_ns, s.st_mtime_ns))

        def dabei(self, von, nach, ziel=ziel, anderes=anderes):
            subprocess.run(["mount", "--bind", anderes, ziel], check=True)
            try:
                kopieren(self, von, nach)
            finally:
                subprocess.run(["umount", ziel], check=True)
        d.Kopierer.kopieren = dabei
        try:
            p = f.laufen()
        finally:
            d.Kopierer.kopieren = kopieren
        gleich(f"{was} kurz eingehängt: abgelehnt", (p["zustand"], p["ergebnis"], "eingehängt" in p["grund"]), (a.FERTIG, a.ABGELEHNT, True))
        f.ist_vorher("Kurz eingehängt")
        f.weg()


def einzelnes():
    # Vor dem ersten Tausch ist alles auf der Platte: Nach dem letzten Schreiben beim Vorbereiten kommt noch ein sync. Ob die Platte ihn befolgt, zeigen nur VMs
    f, folge, vorher = Fall(), [], (os.sync, d.schreiben)
    os.sync = lambda: folge.append("sync")
    d.schreiben = lambda *x: (folge.append("schreiben"), vorher[1](*x))[1]
    try:
        for n in f.ort:
            folge.clear()
            f.ruf(n, "vorbereiten", None)
            gleich(f"Vor dem Austausch auf die Platte geschrieben, {n}", ("schreiben" in folge, folge[-1]), (True, "sync"))
    finally:
        os.sync, d.schreiben = vorher
    f.weg()
    # Seit dem Vormerken geändert, gelöscht, dazugekommen: Es zählt der Zustand beim Neustart
    f = Fall()
    f.ruf("home", "vorbereiten", None)
    vorher = os.lstat(os.path.join(f.ort["home"], "sicher/.config/a/tief/y")).st_ino
    bau(f.basis["home"], {".config/a/x": "a noch neuer", ".config/a/bleibt": "heutig, geändert", ".config/a/dazu": "dazu"})
    f.vorher = f.aktiv()
    gleich("Nach Änderungen gelingt es", f.laufen()["ergebnis"], a.GELUNGEN)
    f.ist_damals("Nach Änderungen", "heutig, geändert")
    gleich("Unverändertes wird nicht noch einmal kopiert", os.lstat(os.path.join(f.ort["home"], "sicher/.config/a/tief/y")).st_ino, vorher)
    f.weg()
    f = Fall()
    f.ruf("home", "vorbereiten", None)
    os.unlink(os.path.join(f.basis["home"], ".config/a/bleibt"))
    f.vorher = f.aktiv()
    gleich("Gelöschtes bleibt gelöscht", f.laufen()["ergebnis"], a.GELUNGEN)
    f.ist_damals("Gelöschtes bleibt gelöscht", None)
    f.weg()
    # Wer eine Datei noch offen hat oder außerhalb einen zweiten Namen, ändert nur das Original, nie die geschützte Kopie
    f = Fall()
    os.link(os.path.join(f.basis["home"], ".config/brc"), os.path.join(f.basis["home"], "Dokumente/brc"))
    with open(os.path.join(f.basis["home"], ".config/a/x"), "a", encoding="utf-8") as offen:
        gleich("Mit Hardlink nach außen", f.laufen()["ergebnis"], a.GELUNGEN)
        offen.write(" später")
    with open(os.path.join(f.basis["home"], "Dokumente/brc"), "a", encoding="utf-8") as g:
        g.write(" außen")
    s, t = f.ablage("sicher"), f.ablage("tausch")
    gleich("Die geschützte Kopie bleibt", (s[".config/brc"][0], s[".config/a/x"][0]), ("b heute", "a heute"))
    gleich("Das Original trägt die Änderung", (t[".config/brc"][0], t[".config/a/x"][0]), ("b heute außen", "a heute später"))
    gleich("vergleichen() bemerkt sie", bool(a.Teil(f.ort["home"]).vergleichen(d.lesen(f.datei)["teile"]["home"])), True)
    f.weg()
    # Was an einem Original später geändert wurde, wird genannt
    f = Fall()
    f.laufen()
    t = a.Teil(f.ort["home"])
    gleich("Nichts Einmaliges", t.einmalig(), [])
    with open(os.path.join(f.ort["home"], "tausch/.config/brc"), "a", encoding="utf-8") as g:
        g.write("später")
    gleich("Verändertes Original ist einmalig", t.einmalig(), [[".config/brc", "geändert"]])
    f.weg()
    # Zurückgenommen: Das unveränderte Ziel wird auch genannt, das veränderte als geändert
    f = Fall()
    f.vor_ruf = lambda n, was: (_ for _ in ()).throw(a.Problem("klemmt")) if (n, was) == ("home", "vergleichen") else None
    f.laufen()
    with open(os.path.join(f.ort["home"], "tausch/.config/brc"), "a", encoding="utf-8") as g:
        g.write("später")
    da = dict(a.Teil(f.ort["home"]).einmalig())
    gleich("Zurückgenommenes Ziel", (da.get(".config/brc"), da.get(".config/a/x"), da.get(".config/a/bleibt")), ("geändert", "verworfen", None))
    f.weg()
    # Noch ein Versuch nach einem zurückgenommenen: Ein Programm hat den Ordner noch offen und legt genau dort etwas an, wo gerade Platz frei wird
    for bleibt in True, False:
        for wann in "weggelegt", "eingesetzt":
            f, offen = Fall(), []

            def klemmt(n, was, f=f, offen=offen):
                if (n, was) == ("home", "vergleichen"):
                    offen.append(os.open(os.path.join(f.basis["home"], ".config/a"), os.O_RDONLY))
                    raise a.Problem("klemmt")
            f.vor_ruf = klemmt
            gleich("Zurückgenommen", f.laufen()["ergebnis"], a.ZURUECK)
            f.vor_ruf = lambda n, was: None
            ziel = os.path.join(f.basis["home"], ".config/a/bleibt")
            if bleibt:
                with open(ziel, "w", encoding="utf-8") as g:
                    g.write("heutig, neuer")
            else:
                os.unlink(ziel)
            vorher, richtig = bild(f.basis["home"]), d.umbenennen

            def anlegen(von, nach, wie=d.NICHT_ERSETZEN, offen=offen, wann=wann, richtig=richtig):
                richtig(von, nach, wie)
                if von.endswith("tausch/.config/a/bleibt") if wann == "weggelegt" else nach.endswith("tausch/.config/a/bleibt"):
                    x = os.open("bleibt" if wann == "weggelegt" else "daneben", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644, dir_fd=offen[0])
                    os.write(x, b"vom Programm")
                    os.close(x)
                    offen.append(None)
            d.umbenennen = anlegen
            p = f.vorgang()
            p.setzen(zustand=a.VORBEREITET, ergebnis="", teile={k: {} for k in p.p["teile"]})
            e = p.laufen()
            d.umbenennen = richtig
            if len(offen) > 1:
                gleich(f"Neues über einen offenen Ordner bleibt ({bleibt}, {wann})", ("vom Programm" in texte(f.o), e["ergebnis"], bild(f.basis["home"]) == vorher), (True, a.ABGELEHNT, True))
            else:
                gleich("Nur ohne Behaltenes gibt es nichts einzusetzen", (bleibt, wann), (False, "eingesetzt"))
            os.close(offen[0])
            f.weg()
    # Eine veränderte geschützte Kopie wird vor dem Austausch erkannt und neu gemacht
    f = Fall()
    f.ruf("home", "vorbereiten", None)
    with open(os.path.join(f.ort["home"], "sicher/.config/a/tief/y"), "w", encoding="utf-8") as g:
        g.write("verfälscht")
    gleich("Verfälschte Kopie", f.laufen()["ergebnis"], a.GELUNGEN)
    f.ist_damals("Verfälschte Kopie")
    f.weg()
    # Attribute, Rechte an Ordnern, Lücken in Dateien
    f = Fall()
    x, tief = os.path.join(f.basis["home"], ".config/a/x"), os.path.join(f.basis["home"], ".config/a/tief")
    try:
        os.setxattr(x, "user.test", b"ja")
        attribut = True
    except OSError:
        attribut = False
    os.chmod(tief, 0o750)
    with open(os.path.join(tief, "luecke"), "wb") as g:
        g.truncate(50_000_000)
        g.seek(40_000_000)
        g.write(b"ende")
    f.laufen()
    sicher = os.path.join(f.ort["home"], "sicher/.config/a")
    if attribut:
        gleich("Attribute", os.getxattr(os.path.join(sicher, "x"), "user.test"), b"ja")
    gleich("Rechte eines Ordners", os.stat(os.path.join(sicher, "tief")).st_mode & 0o777, 0o750)
    s = os.stat(os.path.join(sicher, "tief/luecke"))
    gleich("Lücken bleiben", (s.st_size, s.st_blocks * 512 < 5_000_000), (50_000_000, True))
    f.weg()
    # Nur die Rechte eines Ordners geändert: Das Verzeichnis merkt es
    f = Fall()
    vor = d.verzeichnis(os.path.join(f.basis["home"], ".config/a"))
    os.chmod(os.path.join(f.basis["home"], ".config/a/tief"), 0o700 if os.stat(os.path.join(f.basis["home"], ".config/a/tief")).st_mode & 0o77 else 0o755)
    gleich("Geänderte Ordnerrechte fallen auf", d.verzeichnis(os.path.join(f.basis["home"], ".config/a")) == vor, False)
    f.weg()

    # Ein Attribut nur am Ordner des Originals, gesetzt von einem Programm, das ihn noch offen hatte: Das Original bleibt
    if attribut:
        f = Fall()
        offen = os.open(os.path.join(f.basis["home"], ".config/a/tief"), os.O_RDONLY)
        f.laufen()
        os.setxattr(offen, "user.test", b"spaeter")
        os.close(offen)
        t = a.Teil(f.ort["home"])
        gleich("Attribut am Ordner ist einmalig", t.einmalig(), [[".config/a/tief", "geändert"]])
        f.weg()

    # Nur die Zeit eines Ordners ändert sich. Wer das tut, bevor getauscht wird, fällt immer auf, danach auch
    for wann in "tauschen", "vergleichen":
        f, mal = Fall(), [0]

        def zeit_setzen(n, was, f=f, mal=mal, wann=wann):
            if (n, was) == ("home", wann):
                mal[0] += 1
                ort = f.basis["home"] if wann == "tauschen" else os.path.join(f.ort["home"], "tausch")
                echt["utime"](os.path.join(ort, ".config/a"), ns=(10**9 * mal[0], 10**9 * mal[0]))
        f.vor_ruf = zeit_setzen
        p = f.laufen()
        gleich(f"Zeit eines Ordners vor dem {wann} geändert", (p["ergebnis"], mal[0], p["grund"] != ""), (a.ZURUECK, 2, True))
        # Danach stellt Restwell auf XFS die Zeit von vor dem Austausch her, siehe docs/zurueckdrehen.md, Abschnitt 7
        gleich("Zeit des Ordners danach", f.zeit("home", ".config/a"), 2 * 10**9 if wann == "tauschen" else f.zeiten[0][0])
        f.weg()
    f = Fall()
    d.umbenennen = huelle(umbenannt, "umbenennen")      # Dateisystem, das beim Tauschen keine Zeiten ändert: Dort stellt Restwell auch keine zurück
    gleich("Ohne die Eigenheit von XFS", (f.laufen()["ergebnis"], d.lesen(f.ort["home"] + "/zeiten.json")), (a.GELUNGEN, False))
    d.umbenennen = huelle(umbenennen, "umbenennen")
    f.weg()

    # Zwischen Austausch und dem Setzen der SELinux-Kennzeichen ändert ein Programm eine Datei und stellt Größe und Zeit wieder her
    f = Fall()
    f.laufen()
    ziel = os.path.join(f.basis["home"], ".config/a/x")
    s = os.stat(ziel)
    with open(ziel, "w", encoding="utf-8") as g:
        g.write("b" * s.st_size)
    echt["utime"](ziel, ns=(s.st_atime_ns, s.st_mtime_ns))
    alt = a.shutil.which, a.subprocess.run

    def kennzeichnen(befehl, **_):
        for o, _o, da in (x for p in befehl[2:] for x in os.walk(p)):
            for n in da:
                if not os.path.islink(os.path.join(o, n)):
                    os.chmod(os.path.join(o, n), os.stat(os.path.join(o, n)).st_mode & 0o7777)
        return type("P", (), {"returncode": rc, "stderr": ""})
    rc, selinux = 0, a.SELINUX
    a.shutil.which, a.subprocess.run = lambda *_, **__: "restorecon", kennzeichnen
    try:
        aus = a.Teil(f.ort["home"]).abschliessen()
        inhalt = aus["inhalt"][".config/a"]
    finally:
        a.shutil.which, a.subprocess.run = alt
    jetzt = d.verzeichnis(os.path.join(f.basis["home"], ".config/a"))
    gleich("Nur die Änderung des Programms fällt auf", [k for k in jetzt if d.kennzeichen(jetzt[k]) != d.kennzeichen(inhalt.get(k))], ["x"])
    a.shutil.which, a.subprocess.run = lambda *_, **__: "restorecon", kennzeichnen
    try:
        for rc, a.SELINUX, soll in (0, "/", False), (1, "/", True), (1, "/gibt/es/nicht", False):
            gleich(f"Kennzeichen von SELinux, Rückgabewert {rc}", a.Teil(f.ort["home"]).abschliessen()["kennzeichen"], soll)
    finally:
        a.shutil.which, a.subprocess.run = alt
        a.SELINUX = selinux
    f.weg()

    # Ist die geschützte Kopie noch genau die geschriebene?
    f = Fall()
    f.laufen()
    t = a.Teil(f.ort["home"])
    t.sicher_pruefen()
    os.unlink(os.path.join(f.ort["home"], "sicher/.config/brc"))
    try:
        t.sicher_pruefen()
        sys.exit("Fehlende Datei in der geschützten Kopie nicht bemerkt")
    except a.Problem:
        pass
    f.weg()

    # Ohne vollständige Prüfsummen gilt die Kopie nicht als geprüft
    for name, aendern in (("fehlt", lambda s: None), ("leer", lambda s: {}), ("ein Ordner fehlt", lambda s: {p: w for p, w in s.items() if p != ".config/a"}),
                          ("eine Datei fehlt", lambda s: {**s, ".config/a": {x: w for x, w in s[".config/a"].items() if x != "x"}}),
                          ("ohne Wert", lambda s: {**s, ".config/a": {**s[".config/a"], "x": ""}}), ("keine Liste", lambda s: []), ("unlesbar", lambda s: "{")):
        f = Fall()
        f.laufen()
        t = a.Teil(f.ort["home"])
        t.sicher_pruefen()
        neu = aendern(d.lesen(t.in_("inhalt.json")))
        os.unlink(t.in_("inhalt.json"))
        if neu == "{":
            with open(t.in_("inhalt.json"), "w", encoding="utf-8") as g:
                g.write(neu)
        elif neu is not None:
            d.schreiben(t.in_("inhalt.json"), neu)
        try:
            t.sicher_pruefen()
            sys.exit(f"Prüfsummen, {name}: nicht bemerkt")
        except a.Problem:
            pass
        f.weg()

    for name, kopie in (("Zahl", 5), ("Ordner ist eine Zahl", {".config/a": 1, ".config/brc": {}}), ("Eintrag ist leer", {".config/a": {"x": []}, ".config/brc": {}}),
                        ("Eintrag ist keine Liste", {".config/a": {"x": None}, ".config/brc": {"": 3}})):
        f = Fall()
        f.laufen()
        t = a.Teil(f.ort["home"])
        kopie = {**{p: {} for p in t.pfade}, **kopie} if isinstance(kopie, dict) else kopie
        d.schreiben(t.in_("kopie.json"), kopie)
        try:
            t.sicher_pruefen()
            sys.exit(f"Verzeichnis der Kopie, {name}: nicht bemerkt")
        except a.Problem:
            pass
        f.weg()

    # Dasselbe Kennzeichen, aber anderer Inhalt, zum Beispiel von einer defekten Platte
    f = Fall()
    f.laufen()
    t = a.Teil(f.ort["home"])
    with open(os.path.join(f.ort["home"], "sicher/.config/a/x"), "r+", encoding="utf-8") as g:
        g.write("X")
    d.schreiben(t.in_("kopie.json"), t._kopie())
    try:
        t.sicher_pruefen()
        sys.exit("Falscher Inhalt in der geschützten Kopie nicht bemerkt")
    except a.Problem:
        pass
    f.weg()

    # Eine Kopie, die gleich groß, aber falsch ist, wird nie zur geschützten
    f, inhalt_ = Fall(), d.Kopierer._inhalt
    nur = os.stat(os.path.join(f.basis["home"], ".config/a/x")).st_ino

    def falsch(self, q, z, groesse):
        inhalt_(self, q, z, groesse)
        if os.fstat(q).st_ino == nur:
            os.pwrite(z, b"#", groesse - 1)
    d.Kopierer._inhalt = falsch
    try:
        p = f.laufen()
    finally:
        d.Kopierer._inhalt = inhalt_
    gleich("Falsche Kopie: abgelehnt", (p["zustand"], p["ergebnis"]), (a.FERTIG, a.ABGELEHNT))
    f.ist_vorher("Falsche Kopie")
    f.weg()

    # Dateien einer weiteren Gruppe behalten sie, in der Kopie und danach
    weitere = [g for g in os.getgroups() if g != os.getgid() and g != 65534]
    if weitere:
        f = Fall()
        os.chown(os.path.join(f.basis["home"], ".config/a/x"), -1, weitere[0])
        os.chmod(os.path.join(f.basis["home"], ".config/a/x"), 0o640)
        gleich("Mit weiterer Gruppe", f.laufen()["ergebnis"], a.GELUNGEN)
        s = os.stat(os.path.join(f.ort["home"], "sicher/.config/a/x"))
        gleich("Gruppe in der geschützten Kopie", (s.st_gid, s.st_mode & 0o777), (weitere[0], 0o640))
        f.weg()
    f, chown = Fall(), os.fchown      # und wenn das nicht geht, wird abgelehnt statt still geändert
    fremd = os.stat(os.path.join(f.basis["home"], ".config/a/x")).st_ino
    fstat = os.fstat

    def anders(fd):
        s = fstat(fd)
        return os.stat_result([*s[:5], s.st_gid + 1, *s[6:]], {k: getattr(s, k) for k in ("st_atime_ns", "st_mtime_ns", "st_ctime_ns")}) if s.st_ino == fremd else s

    def verboten(*_):
        raise PermissionError(errno.EPERM, "")
    os.fchown, os.fstat = verboten, anders
    try:
        p = f.laufen()
    finally:
        os.fchown, os.fstat = chown, fstat
    gleich("Fremde Gruppe: abgelehnt", (p["ergebnis"], "Gruppe" in p["grund"]), (a.ABGELEHNT, True))
    f.ist_vorher("Fremde Gruppe")
    f.weg()

    # Ablehnen, ohne etwas zu ändern
    def abgelehnt(was, stoeren, wort):
        f = Fall()
        nachher = stoeren(f)
        f.vorher = f.aktiv() if was != "unlesbar" else f.vorher
        p = f.laufen()
        if nachher:
            nachher()
        gleich(f"{was}: abgelehnt", (p["zustand"], p.get("ergebnis")), (a.FERTIG, a.ABGELEHNT))
        if wort not in p["grund"]:
            sys.exit(f"{was}: falscher Grund: {p['grund']}")
        f.ist_vorher(was)
        f.weg()

    def verknuepft(f):
        os.rename(os.path.join(f.basis["home"], ".config"), os.path.join(f.basis["home"], "Dokumente/config"))
        os.symlink("Dokumente/config", os.path.join(f.basis["home"], ".config"))

    def unlesbar(f):
        p = os.path.join(f.basis["home"], ".config/a/tief")
        os.chmod(p, 0)
        return lambda: os.chmod(p, f_modus)

    def eingehaengt(f):
        alt, tief = d.einhaengung, os.stat(os.path.join(f.basis["home"], ".config/a/tief")).st_ino

        def neu(fd, name=""):
            w = alt(fd, name)
            return (w[0] + 1, *w[1:]) if not name and os.fstat(fd).st_ino == tief else w
        d.einhaengung = neu
        return lambda: setattr(d, "einhaengung", alt)

    def ablage_geaendert(f):
        with open(os.path.join(f.ort["home"], "tausch/.config/brc"), "w", encoding="utf-8") as g:
            g.write("verfälscht")
    f_modus = 0o777 & ~os.umask(0o022)
    os.umask(0o022)
    f_modus = 0o755
    abgelehnt("Verknüpfung auf dem Weg", verknuepft, "Verknüpfung")
    if os.geteuid():
        abgelehnt("unlesbar", unlesbar, "Zugriffsrechte")
    abgelehnt("eingehängt", eingehaengt, "eingehängtes")
    abgelehnt("Ziel in der Ablage verändert", ablage_geaendert, "in der Ablage verändert")
    f = Fall()
    p = a.Vorgang(d.lesen(f.datei), f.ruf, lambda p: d.schreiben(f.datei, p), 1e-9).laufen()
    gleich("Zeitgrenze", p["ergebnis"], a.ABGELEHNT)
    f.ist_vorher("Zeitgrenze")
    f.weg()
    # Löschen geht nie in etwas Eingehängtes
    f = Fall()
    zurueck = eingehaengt(f)
    try:
        d.loeschen(os.path.join(f.basis["home"], ".config/a"))
        sys.exit("In Eingehängtem gelöscht")
    except d.Problem:
        pass
    zurueck()
    gleich("Darin fehlt nichts", os.path.exists(os.path.join(f.basis["home"], ".config/a/tief/y")), True)
    f.weg()
    # Auf dem Rückweg kommt im letzten Augenblick noch eine neue Fassung, und gleich danach ist der Strom weg
    f = Fall()

    def spaet(n, was):
        if was == "vergleichen":
            raise a.Problem("Störung")
        if (n, was) == ("home", "zuruecktauschen"):
            p = os.path.join(f.basis["home"], ".config/brc")
            with open(p + ".tmp", "w", encoding="utf-8") as g:
                g.write("ganz spät")
            os.replace(p + ".tmp", p)
        if was == "aufheben_was":
            raise Strom
    f.vor_ruf = spaet
    try:
        f.laufen()
    except Strom:
        pass
    f.vor_ruf = lambda n, was: None
    gleich("Späte Fassung: kommt zu einem Ende", f.laufen().get("ergebnis"), a.ZURUECK)
    f.ist_vorher("Späte Fassung")
    gleich("Späte Fassung: aufgehoben", "ganz spät" in texte(os.path.join(f.ort["home"], "zusatz")), True)
    f.weg()
    # Ein Dienst schreibt einmal dazwischen: Der zweite Versuch gelingt, mit dessen Änderung in der geschützten Kopie. Beim zweiten Mal ist Schluss
    for mal, soll in (1, a.GELUNGEN), (2, a.ZURUECK), (9, a.ZURUECK):
        f, n_ = Fall(), [0]

        def dienst(n, was, f=f, n_=n_, mal=mal):
            if (n, was) == ("home", "tauschen"):
                n_[0] += 1
                if n_[0] <= mal:
                    with open(os.path.join(f.basis["home"], ".config/brc"), "a", encoding="utf-8") as g:
                        g.write(f" Dienst {n_[0]}")
        f.vor_ruf = dienst
        p = f.laufen()
        gleich(f"Dienst schreibt {mal}-mal: Ergebnis und Versuche", (p["zustand"], p["ergebnis"], n_[0]), (a.FERTIG, soll, 2))
        if soll == a.GELUNGEN:
            gleich("Zweiter Versuch: geschützte Kopie", f.ablage("sicher")[".config/brc"][0], "b heute Dienst 1")
            gleich("Die Kopie des ersten Versuchs ist auch noch da", f.ablage("vorige")["1/.config/brc"][0], "b heute")
            gleich("und wird vor dem Löschen genannt", [w for w in a.Teil(f.ort["home"]).einmalig() if w[1] == "vorher"], [[".config/brc", "vorher"]])
        else:
            gleich("Zweiter Versuch gescheitert: der Stand des Dienstes gilt", f.aktiv()["home"][".config/brc"][0], "b heute Dienst 1 Dienst 2")
        gleich("Weiteres Starten ändert nichts", f.laufen()["ergebnis"], soll)
        f.weg()
    # Fehlt das Original in der Ablage, wird nichts beschönigt
    f = Fall()

    def rauben(n, was):
        if was == "vergleichen":
            shutil.rmtree(os.path.join(f.ort["home"], "tausch/.config/a"))
    f.vor_ruf = rauben
    gleich("Original verschwunden", f.laufen()["zustand"], a.REPARATUR)
    gleich("Die geschützte Kopie ist noch da", f.ablage("sicher")[".config/a/x"][0], "a heute")
    f.vor_ruf = lambda n, was: None
    gleich("Auch ein neuer Versuch behauptet nichts", f.vorgang().reparieren()["zustand"], a.REPARATUR)
    f.weg()
    f = Fall()
    a.Teil(f.ort["home"]).probe()
    gleich("probe() hinterlässt nichts", [n for n in os.listdir(f.ort["home"]) if n.startswith("probe")], [])
    f.weg()


try:
    for teil in {"abbrueche": [abbrueche], "dazwischen": [dazwischen], "erste_kopie": [erste_kopie], "einzelnes": [einzelnes], "einhaengen": [einhaengen]}.get((sys.argv[1:] + [""])[0], [erste_kopie, einzelnes, dazwischen, abbrueche]):
        teil()
finally:
    shutil.rmtree(WURZEL, ignore_errors=True)
print(f"alles in Ordnung, {zahl['Stelle']} Störungen in {zahl['Fall']} Fällen")
