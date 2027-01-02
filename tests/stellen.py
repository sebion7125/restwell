#!/usr/bin/env python3
"""Zwei Fehlerklassen, Stelle für Stelle bewertet:

  1. Eine gescheiterte Abfrage gilt als leeres oder gutes Ergebnis.
  2. Ein geprüfter Zustand ändert sich, bevor die Entscheidung darauf wirkt.

Gesucht wird in paket/ nach allem, woran das hängen kann. Jede Stelle steht mit ihrer Bewertung in tests/stellen.txt: was gilt, wenn sie scheitert oder sich der Zustand
gleich danach ändert. Fehlt eine, oder hat sich ihre Zeile geändert, scheitert diese Prüfung, bis jemand sie bewertet hat.

  stellen.py              prüfen
  stellen.py nachtragen   Neues mit „?“ eintragen, Verschwundenes entfernen
Eine Stelle ist Datei, Funktion und Zeile. Kommt dieselbe Zeile in derselben Funktion noch einmal vor, zählt sie als „#2“ extra.
Das ist ein Verzeichnis bekannter Aufrufmuster, keine Analyse des Programms: Ein Aufruf in anderer Schreibweise fällt nicht auf. Ändert sich nur etwas ringsum, muss die Bewertung
von Hand noch einmal angesehen werden. Ob sie stimmt, kann das Programm nicht wissen."""
import glob
import os
import re
import sys

os.chdir(os.path.join(os.path.dirname(os.path.realpath(__file__)), ".."))
LISTE = "tests/stellen.txt"
ARTEN = (
    ("sperre", r"\bflock (-|\"\$|\d)|fcntl\.(flock|lockf)\("),
    ("zustand", r"systemctl[^|;]* (is-active|is-enabled|show|list-units|list-unit-files)\b|\"(is-active|show|list-units|findmnt|lsblk)\"|\bauftraege\b|\bbeschaeftigt\b|\blaeuft \w|\bpgrep -|"
                r"\bmountpoint -|\beingehaengt \"|\bfindmnt -|\blsblk -|\bblkid -|\bloginctl |\bdocker (ps|inspect|network|volume)\b|/proc/mounts|/proc/self/mountinfo"),
    ("verloren", r"< <\("),      # Der Rückgabewert des Befehls darin geht verloren
    ("schleife", r"done < [^<]|\bmapfile [^<]*< [^<(]"),      # Ein Lesefehler mittendrin sieht für die Schleife aus wie das Ende der Datei
    ("teilausgabe", r"check=False\)\.stdout"),      # Python: Ob der Aufruf gelang, wird hier nicht gefragt. Die Ausgabe kann trotz Fehler gültig aussehen
    ("umschreiben", r"\b(ablegen|merken|merk_\w+) .*\$\((cat|head|tail|sed|grep|awk|<)|\$\((cat|head|tail|sed|grep|awk|<)[^)]*\).*(> \"?\$|> /)"),      # liest etwas und schreibt es gekürzt oder ergänzt zurück
)


def stellen():
    for datei in sorted(glob.glob("paket/*.sh") + glob.glob("paket/*.py")):
        with open(datei, encoding="utf-8") as f:
            wo, tief, gesehen = "-", 0, {}
            for nr, zeile in enumerate(f, 1):
                einzug = len(zeile) - len(zeile.lstrip())
                m = re.match(r"(\s*)def (\w+)" if datei.endswith(".py") else r"()(\w+)\(\) *[({]", zeile)
                if m:
                    wo, tief = m[2], len(m[1])
                elif datei.endswith(".py") and zeile.strip() and einzug <= tief and not zeile.lstrip().startswith((")", "#", '"')):
                    wo, tief = "-", 0
                einzeilig = bool(m) and datei.endswith(".sh") and re.search(r"[)}]\s*(#.*)?$", zeile)
                z = " ".join(re.sub(r"(^|\s{2,})# .*", "", zeile.rstrip("\n")).split())
                arten = [a for a, m in ARTEN if z and re.search(m, z) and not (datei.endswith(".py") and "auftraege" in z or re.search(r"^findmnt .* etappen.py|self\.laeuft|if laeuft else", z))]
                if arten and not re.match(r"(\w+\(\) \{ )?(sag|txt) '", z):
                    n = gesehen[wo, z] = gesehen.get((wo, z), 0) + 1
                    yield f"{os.path.basename(datei)} {wo}", nr, "+".join(arten), z + (f"   #{n}" if n > 1 else "")
                if einzeilig or datei.endswith(".sh") and re.match(r"[)}]", zeile):
                    wo = "-"


def liste():
    d = {}
    if os.path.exists(LISTE):
        with open(LISTE, encoding="utf-8") as f:
            zeilen = [z.rstrip("\n") for z in f if z.strip() and not z.startswith("#")]
        for kopf, text in zip(zeilen[::2], zeilen[1::2]):
            datei, _, rest = kopf.partition(": ")
            d[datei, rest] = text.strip()
    return d


def main():
    da, neu, rc = liste(), {}, 0
    for datei, nr, _, z in stellen():
        neu.setdefault((datei, z), nr)
    if sys.argv[1:] == ["nachtragen"]:
        with open(LISTE, "w", encoding="utf-8") as f:
            f.write("# Was gilt, wenn diese Abfrage scheitert oder sich der Zustand gleich danach ändert? Siehe tests/stellen.py und docs/aufrufe.md\n")
            for (datei, z) in neu:
                f.write(f"{datei}: {z}\n    {da.get((datei, z), '?')}\n")
    da = liste()
    for (datei, z), nr in neu.items():
        if da.get((datei, z), "?") in ("", "?"):
            print(f"nicht bewertet: paket/{datei.split()[0]}:{nr}: {z[:160]}")
            rc = 1
    for datei, z in da:
        if (datei, z) not in neu:
            print(f"gibt es nicht mehr: {datei}: {z[:160]}")
            rc = 1
    if rc:
        print("Jede Stelle braucht eine Bewertung: tests/stellen.py nachtragen, dann in tests/stellen.txt das Fragezeichen ersetzen")
    else:
        print(f"Alle {len(neu)} von diesem Verfahren erkannten Stellen wurden bewertet")
    return rc


sys.exit(main())
