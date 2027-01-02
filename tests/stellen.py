#!/usr/bin/env python3
"""Zwei Fehlerklassen, Stelle für Stelle bewertet:

  1. Eine gescheiterte Abfrage gilt als leeres oder gutes Ergebnis.
  2. Ein geprüfter Zustand ändert sich, bevor die Entscheidung darauf wirkt.

Gesucht wird in paket/ nach allem, woran das hängen kann. Jede Stelle steht mit ihrer Bewertung in tests/stellen.txt: was gilt, wenn sie scheitert oder sich der Zustand
gleich danach ändert. Fehlt eine, oder hat sich ihre Zeile geändert, scheitert diese Prüfung, bis jemand sie bewertet hat.

  stellen.py              prüfen
  stellen.py nachtragen   Neues mit „?“ eintragen, Verschwundenes entfernen
Ob eine Bewertung stimmt, kann das Programm nicht wissen. Es sorgt nur dafür, dass keine Stelle übersehen wird."""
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
    ("umschreiben", r"\b(ablegen|merken|merk_\w+) .*\$\((cat|head|tail|sed|grep|awk|<)|\$\((cat|head|tail|sed|grep|awk|<)[^)]*\).*(> \"?\$|> /)"),      # liest etwas und schreibt es gekürzt oder ergänzt zurück
)


def stellen():
    for datei in sorted(glob.glob("paket/*.sh") + glob.glob("paket/*.py")):
        with open(datei, encoding="utf-8") as f:
            for nr, zeile in enumerate(f, 1):
                z = " ".join(re.sub(r"(^|\s{2,})# .*", "", zeile.rstrip("\n")).split())
                arten = [a for a, m in ARTEN if z and re.search(m, z) and not (datei.endswith(".py") and "auftraege" in z or re.search(r"^findmnt .* etappen.py|self\.laeuft|if laeuft else", z))]
                if arten and not re.match(r"(\w+\(\) \{ )?(sag|txt) '", z):
                    yield os.path.basename(datei), nr, "+".join(arten), z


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
            print(f"nicht bewertet: paket/{datei}:{nr}: {z[:160]}")
            rc = 1
    for datei, z in da:
        if (datei, z) not in neu:
            print(f"gibt es nicht mehr: {datei}: {z[:160]}")
            rc = 1
    if rc:
        print("Jede Stelle braucht eine Bewertung: tests/stellen.py nachtragen, dann in tests/stellen.txt das Fragezeichen ersetzen")
    else:
        print(f"{len(neu)} Stellen, alle bewertet")
    return rc


sys.exit(main())
