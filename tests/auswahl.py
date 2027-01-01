#!/usr/bin/env python3
"""wiederherstellen.sh muss ganz allein laufen und enthält deshalb staendewahl.py. Gepflegt wird nur staendewahl.py, die Kopie erzeugt dieses Programm.
  tests/auswahl.py              Ist die Kopie aktuell?
  tests/auswahl.py eintragen    nach jeder Änderung an staendewahl.py"""
import os
import re
import sys

PAKET = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "paket")
with open(os.path.join(PAKET, "staendewahl.py"), encoding="utf-8") as f:
    wahl = f.read().rstrip("\n")
with open(os.path.join(PAKET, "wiederherstellen.sh"), encoding="utf-8") as f:
    alt = f.read()
if "'" in wahl:
    sys.exit("staendewahl.py enthält ein einfaches Anführungszeichen, das geht in wiederherstellen.sh nicht")
neu, n = re.subn(r"^AUSWAHL='[^']*'$", lambda _: f"AUSWAHL='{wahl}'", alt, flags=re.M)
if n != 1:
    sys.exit("In wiederherstellen.sh fehlt die Stelle AUSWAHL='...'")
if sys.argv[1:] == ["eintragen"]:
    with open(os.path.join(PAKET, "wiederherstellen.sh"), "w", encoding="utf-8") as f:
        f.write(neu)
elif neu != alt:
    print("Die Auswahl der Stände in wiederherstellen.sh ist nicht die aus staendewahl.py. Abhilfe: tests/auswahl.py eintragen")
    sys.exit(1)
