#!/usr/bin/env python3
"""Stellt vorhandene Skripte mount-platten.sh und unmount-platten.sh vom freien "sudo veracrypt" auf den Helfer um.
  mount_anpassen.py liste SKRIPT INTERN UID GID   Zeilen für /etc/sicherung/laufwerke ausgeben
  mount_anpassen.py anpassen SKRIPT               geändertes Skript ausgeben (stdout)
Passt etwas nicht genau auf das erwartete Muster, wird nichts geändert."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from sprache import txt     # noqa: E402

ALT = """  printf '%s\\n' "$pass" | sudo veracrypt --text --non-interactive --stdin \\
      --mount "$dev" "$mnt" "${args[@]}" 2>&1
"""
NEU = """  printf '%s\\n' "$pass" | sudo -n /usr/local/sbin/sicherung-helfer anmelden "$mnt" 2>&1
"""
AB_ALT = "sudo veracrypt --text --non-interactive --dismount 2>/dev/null\n"
AB_NEU = "sudo -n /usr/local/sbin/sicherung-helfer abmelden 2>/dev/null\n"


def main():
    was, pfad = sys.argv[1:3]
    with open(pfad, encoding="utf-8") as f:
        text = f.read()
    if was == "anpassen":
        for alt, neu in ((ALT, NEU), (AB_ALT, AB_NEU)):
            if text.count(alt) == 1 and text.count("veracrypt --text") == 1:
                sys.stdout.write(text.replace(alt, neu))
                return
        sys.exit(txt("Das Skript sieht anders aus als erwartet, nichts geändert."))
    innen, uid, gid = sys.argv[3:6]      # Einhängepunkt der internen Sicherungsplatte, leer = keine
    block = re.search(r"^VOLUMES=\(\n(.*?)^\)", text, re.S | re.M)
    zeilen = re.findall(r'^\s*"([0-9a-fA-F-]{8,})\|(/mnt/[\w.-]+)\|([^"]*)"', block[1] if block else "", re.M)
    if not zeilen:
        sys.exit(txt("Keine Laufwerke in VOLUMES gefunden."))
    for uuid, ort, zusatz in zeilen:
        m = re.search(r"--mount-options=([\w,]+)", zusatz)
        # Sicherungsplatte: Schreibrecht für dich und den Sicherungsdienst, für sonst niemanden
        rechte = f"uid={uid},gid={gid},umask=007" if ort == innen else f"uid={uid},gid={uid}"
        print(f"{uuid}|{ort}|{m[1] if m else ''}|{rechte},nosuid,nodev")


if __name__ == "__main__":
    main()
