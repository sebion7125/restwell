#!/usr/bin/env python3
"""Lesender Zugriff auf ein geöffnetes Archiv, nachdem du dein Passwort eingegeben hast.
Läuft als Dienst "sicherung". Über stdin kommt pro Zeile ein Auftrag als JSON-Liste, etwa
["ls", "--json", STAND, ORDNER]. Die Antwort besteht aus Blöcken "ART LÄNGE\\n" + Daten:
B = bereit, A = Ausgabe, F = Fehlertext, E = Rückgabewert. Das restic-Passwort wird nie
herausgegeben. Endet stdin, endet auch die Sitzung.
["summe", STAND, ORDNER] zählt hier zusammen, was in einem Ordner liegt (für die Fortschrittsanzeige).

Mit --schluessel als erstem Argument geht stattdessen nur die Verwaltung der Passwörter:
{"was": "liste"} | {"was": "erkennen", "passwort": P} | {"was": "neu", "passwort": P, "name": N}
| {"was": "weg", "id": KENNUNG}. Passwörter gehen über eine Pipe an restic."""
import json
import re
import subprocess
import sys
import threading

ERLAUBT = {"snapshots", "ls", "find", "stats", "diff", "dump"}
OPTIONEN = re.compile(r"--(json|long|recursive|tag=[\w-]+|archive=tar|latest=\d+)")
schloss = threading.Lock()


def block(art, daten=b""):
    with schloss:
        sys.stdout.buffer.write(b"%s %d\n" % (art.encode(), len(daten)) + daten)
        sys.stdout.buffer.flush()


def pumpen(rohr, art):
    while daten := rohr.read1(1 << 18):
        block(art, daten)


def zaehlen(rohr, _):
    menge = n = 0
    for z in rohr:
        try:
            d = json.loads(z)
        except ValueError:
            continue
        if d.get("path"):
            n += 1
            menge += d.get("size") or 0
    block("A", json.dumps({"bytes": menge, "eintraege": n}).encode())


def lesend(a):
    """Übersetzt einen Leseauftrag in restic-Argumente, None = nicht erlaubt."""
    if isinstance(a, list) and len(a) == 3 and a[0] == "summe":
        a = ["ls", "--json", "--recursive", *a[1:]] if all(isinstance(x, str) and not x.startswith("-") for x in a) else None
    if isinstance(a, list) and a and all(isinstance(x, str) for x in a) and a[0] in ERLAUBT \
            and all(OPTIONEN.fullmatch(x) for x in a if x.startswith("-")):
        return ["--no-lock", *a], None
    return None


def passwoerter(a):
    if not isinstance(a, dict) or not all(isinstance(x, str) for x in a.values()):
        return None
    was, pw = a.get("was"), a.get("passwort", "")
    if "\n" in pw or (was in ("erkennen", "neu") and not pw):
        return None
    if was == "liste":
        return ["--no-lock", "key", "list", "--json"], None
    if was == "erkennen":      # öffnet mit diesem Passwort; die Liste zeigt dann, welches es ist
        return ["--no-lock", "--password-file", "/dev/stdin", "key", "list", "--json"], pw
    if was == "neu" and re.fullmatch(r"\w[\w .-]{0,39}", a.get("name", "")):
        return ["--retry-lock", "1m", "key", "add", "--user", a["name"], "--new-password-file", "/dev/stdin"], pw
    if was == "weg" and re.fullmatch(r"[0-9a-f]{8,64}", a.get("id", "")):
        return ["--retry-lock", "1m", "key", "remove", a["id"]], None
    return None


def main():
    zusatz = sys.argv[1:]          # z. B. ssh-Einstellungen für die Cloud, kommt vom Dienst
    uebersetzen = lesend
    if zusatz[:1] == ["--schluessel"]:
        uebersetzen = passwoerter
        del zusatz[0]
    block("B")
    for zeile in sys.stdin.buffer:
        try:
            roh = json.loads(zeile)
            auftrag, summe = uebersetzen(roh), isinstance(roh, list) and roh[:1] == ["summe"]
        except (ValueError, TypeError):
            auftrag = None
        if auftrag is None:
            block("F", "nicht erlaubt".encode())
            block("E", b"2")
            continue
        args, eingabe = auftrag
        p = subprocess.Popen(["restic", *zusatz, *args], stdin=subprocess.PIPE if eingabe else subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if eingabe:
            p.stdin.write(eingabe.encode() + b"\n")
            p.stdin.close()
        f = threading.Thread(target=pumpen, args=(p.stderr, "F"))
        f.start()
        (zaehlen if summe else pumpen)(p.stdout, "A")
        f.join()
        block("E", str(p.wait()).encode())


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:
        pass
