#!/usr/bin/env python3
"""Welche Sicherungsstände gehören zusammen? Eine Stelle für wiederherstellen.sh und rechner.py.
  staendewahl.py WAHL QUELLE [WEITERE...] < restic snapshots --json
WAHL ist eine Kennung oder leer für den neuesten vollständigen Stand von QUELLE. Ausgabe je Zeile, gelesen von wiederherstellen.sh:
  home KENNUNG ZEIT RECHNER [unvollstaendig] | neuer KENNUNG ZEIT RECHNER | ende SEKUNDEN SEKUNDEN
  WEITERE KENNUNG ZEIT RECHNER ZUGEHÖRIGKEIT halb|ganz ERSATZ ERSATZZEIT halb|ganz
Rückgabe 3: kein vollständiger Stand, 4: Kennung unbekannt oder nicht eindeutig. Eine Kopie steckt in wiederherstellen.sh, damit es allein läuft. Nach Änderungen hier: tests/auswahl.py eintragen. Kein einfaches Anführungszeichen benutzen."""
import datetime
import json
import re
import sys


class KeinStand(Exception):
    """args[0] ist der Rückgabewert, siehe oben"""


def vorbereiten(alle):
    """Zeiten ergänzen und sortieren. t: auf die Sekunde, z: genau, e: Ende, denn "time" ist nur der Anfang, und ein erster Lauf dauert Stunden"""
    for s in alle:
        s["t"] = datetime.datetime.fromisoformat(re.sub(r"\.\d+", "", s["time"]).replace("Z", "+00:00"))      # auch vor Python 3.11
        s["z"] = (s["t"], (re.findall(r"\.(\d+)", s["time"]) or ["0"])[0].ljust(9, "0"))
        von_bis = [datetime.datetime.fromisoformat((s.get("summary") or {}).get(k, "2000-01-01")[:19]) for k in ("backup_start", "backup_end")]
        s["e"] = s["t"] + max(von_bis[1] - von_bis[0], datetime.timedelta())
    alle.sort(key=lambda s: s["z"])
    return alle


class Staende:
    def __init__(self, alle, quelle):
        self.alle, self.quelle = vorbereiten(alle), quelle
        self.gut = {t[13:] for s in alle for t in s.get("tags") or [] if t.startswith("vollstaendig-")}      # Vermerke aus der Cloud

    def von(self, tag):
        return [s for s in self.alle if tag in (s.get("tags") or [])]

    def halb(self, s):
        return "unvollstaendig" in s["tags"] or "unbestaetigt" in s["tags"] and s["id"] not in self.gut or self.quelle + "-teil" in s["tags"]

    def haupt(self, wahl=""):
        """(Stand, neuerer unvollständiger oder None)"""
        von = self.von(self.quelle)
        if wahl:
            treffer = [s for s in von + self.von(self.quelle + "-teil") if s["id"].startswith(wahl)]
        else:
            treffer = [s for s in von if not self.halb(s)][-1:]
            if not treffer:
                raise KeinStand(3)
        if len(treffer) != 1:
            raise KeinStand(4)
        return treffer[0], von[-1] if not wahl and von and von[-1] is not treffer[0] else None

    def dazu(self, s, tag):
        """(Stand, Zugehörigkeit, Ersatz oder None) von tag, passend zum Hauptstand s. None = keiner.
        Was im selben Lauf entstand, trägt seit Testversion 35 dieselbe Kennung ("gleich"). Bei älteren Ständen ist das nicht sicher: Dann steht hier
        "vielleicht", und der Aufrufer sieht nach oder fragt. Etwas sicher Neueres ("neuer") darf er nie von selbst nehmen: Nach einem Trojaner wäre es womöglich
        verschlüsselt."""
        def lauf(x):
            return next((e for e in x.get("excludes") or [] if e.startswith("/restwell-lauf-")), None)
        halb = self.halb
        ende = [x["z"] for x in self.von(self.quelle) if x["hostname"] == s["hostname"] and x["z"] > s["z"]][:1]
        t = [x for x in self.von(tag) if x["hostname"] == s["hostname"]]
        gleich = [x for x in t if lauf(s) and lauf(x) == lauf(s)]
        davor, danach = [x for x in t if x["z"] < s["z"] and x not in gleich], [x for x in t if x["z"] >= s["z"] and x not in gleich]
        davor = [x for x in davor if not halb(x)] or davor
        offen = [x for x in danach if not lauf(s) and not lauf(x) and (not ende or x["z"] < ende[0])]
        if gleich:
            x, art = ([y for y in gleich if not halb(y)] or gleich)[-1], "gleich"
        elif offen:
            x, art = ([y for y in offen if not halb(y)] or offen)[0], "vielleicht"
        elif davor:
            x, art = davor.pop(), "davor"
        elif danach:
            x, art = ([y for y in danach if not halb(y)] or danach)[0], "neuer"
        else:
            return None
        return x, art, davor[-1] if davor else None


def main(wahl, quelle, *dazu):
    a = Staende(json.load(sys.stdin) or [], quelle)
    try:
        s, neuer = a.haupt(wahl)
    except KeinStand as x:
        sys.exit(x.args[0])

    def zeit(x):
        return x["t"].astimezone().strftime("%d.%m.%Y_%H:%M")

    def wie(x):
        return "halb" if a.halb(x) else "ganz"
    print("home", s["id"], zeit(s), s["hostname"], "unvollstaendig" if a.halb(s) else "")
    if neuer:
        print("neuer", neuer["id"][:8], zeit(neuer), neuer["hostname"])
    print("ende", int(s["e"].timestamp()), int(s["t"].timestamp()))
    for tag in dazu:
        if d := a.dazu(s, tag):
            x, art, e = d
            print(tag, x["id"], zeit(x), x["hostname"], art, wie(x), *([e["id"], zeit(e), wie(e)] if e else ["-", "-", "-"]))


if __name__ == "__main__":
    main(*sys.argv[1:])
