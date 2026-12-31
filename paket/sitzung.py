#!/usr/bin/env python3
"""Lesender Zugriff auf ein geöffnetes Archiv, nachdem du dein Passwort eingegeben hast.
Läuft als Dienst "sicherung". Über stdin kommt pro Zeile ein Auftrag als JSON-Liste, etwa
["ls", "--json", STAND, ORDNER]. Die Antwort besteht aus Blöcken "ART LÄNGE\\n" + Daten:
B = bereit, A = Ausgabe, F = Fehlertext, E = Rückgabewert. Das restic-Passwort wird nie
herausgegeben. Endet stdin, endet auch die Sitzung.
["summe", STAND, ORDNER] zählt hier zusammen, was in einem Ordner liegt (für die Fortschrittsanzeige).
["tar", STAND, PFAD...] gibt Ordner und Dateien mit ganzem Pfad als aneinandergehängte tar-Archive aus (zu lesen mit tar -i).
["listen", STAND, SYSTEMSTAND] gibt die Ausschlusslisten von damals, STAND ist die Kennung beim Sichern, SYSTEMSTAND darf leer sein, siehe listen_lesen() in zurueckdrehen.py.
Dasselbe wie tar geht ohne Sitzung direkt auf die Standardausgabe: sitzung.py --tar STAND PFAD... -- [ZUSATZ...]

Mit --schluessel als erstem Argument geht stattdessen nur die Verwaltung der Passwörter:
{"was": "liste"} | {"was": "erkennen", "passwort": P} | {"was": "neu", "passwort": P, "name": N}
| {"was": "weg", "id": KENNUNG}. Passwörter gehen über eine Pipe an restic."""
import json
import os
import re
import subprocess
import sys
import tarfile
import threading
from datetime import datetime

ERLAUBT = {"snapshots", "ls", "find", "stats", "diff", "dump"}
OPTIONEN = re.compile(r"--(json|long|recursive|tag=[\w-]+|archive=tar|latest=\d+)")
LISTEN = "/var/lib/sicherung/status/listen"      # schreibt dienst.sh, listen_vermerken()
SYSTEMTEIL = "/var/lib/sicherung-system/fertig/dateien.tar"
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


def als_tar(zusatz, stand, pfade, raus, fehler):
    """restic gibt eine einzelne Datei nur ohne Namen und Rechte aus. Der Kopf dafür entsteht deshalb hier."""
    rc = 0
    for p in pfade:
        n = subprocess.run(["restic", *zusatz, "--no-lock", "ls", "--json", stand, p], stdin=subprocess.DEVNULL, capture_output=True, check=False)
        d = next((d for d in (json.loads(z) for z in n.stdout.splitlines() if z.startswith(b"{")) if d.get("path") == p), None)
        if n.returncode or not d or d.get("type") not in ("dir", "file"):
            fehler(n.stderr or f"{p}: nicht lesbar oder nur ein Verweis\n".encode())
            rc = rc or n.returncode or 1
            continue
        q = subprocess.Popen(["restic", *zusatz, "--no-lock", "dump", *(["--archive=tar"] if d["type"] == "dir" else []), stand, p],
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        f = threading.Thread(target=lambda rohr=q.stderr: fehler(rohr.read()))
        f.start()
        try:
            if d["type"] == "file":
                t = tarfile.TarInfo(p.lstrip("/"))
                t.size, t.mode = d.get("size") or 0, (d.get("mode") or 0o600) & 0o777
                t.mtime = int(datetime.fromisoformat(re.sub(r"\.\d+", "", d["mtime"]).replace("Z", "+00:00")).timestamp())
                raus(t.tobuf(tarfile.GNU_FORMAT, "utf-8", "surrogateescape"))
            menge = 0
            while daten := q.stdout.read1(1 << 18):
                menge += len(daten)
                raus(daten)
        except BaseException:      # Der Empfänger ist weg. Ohne das wartete restic ewig darauf, dass jemand weiterliest
            q.kill()
            raise
        finally:
            f.join()
        rc = rc or q.wait()
        if d["type"] == "file":
            if menge != t.size:      # Das Archiv wäre ab hier verschoben
                return rc or 1
            raus(b"\0" * (-menge % 512))
    raus(b"\0" * 1024)
    return rc


def tar_erlaubt(a):
    return isinstance(a, list) and len(a) > 2 and a[0] == "tar" and all(isinstance(x, str) for x in a) \
        and re.fullmatch(r"[0-9a-f]{8,64}", a[1]) and all(p.startswith("/") for p in a[2:])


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
    if zusatz[:1] == ["--tar"]:
        i = zusatz.index("--")
        if not tar_erlaubt(["tar", *zusatz[1:i]]):
            sys.exit("nicht erlaubt")
        sys.exit(als_tar(zusatz[i + 1:], zusatz[1], zusatz[2:i], sys.stdout.buffer.write, sys.stderr.buffer.write))
    if zusatz[:1] == ["--schluessel"]:
        uebersetzen = passwoerter
        del zusatz[0]
    block("B")
    for zeile in sys.stdin.buffer:
        try:
            roh = json.loads(zeile)
            if uebersetzen is lesend and tar_erlaubt(roh):
                block("E", str(als_tar(zusatz, roh[1], roh[2:], lambda d: block("A", d), lambda d: d and block("F", d))).encode())
                continue
            if uebersetzen is lesend and isinstance(roh, list) and len(roh) == 3 and roh[0] == "listen" and all(isinstance(x, str) for x in roh) and re.fullmatch(r"[0-9a-f]{8,64}", roh[1]) and re.fullmatch(r"([0-9a-f]{8,64})?", roh[2]):
                with subprocess.Popen(["restic", *zusatz, "--no-lock", "dump", roh[2] or "0" * 64, SYSTEMTEIL], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as q:
                    n = subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(os.path.realpath(__file__)), "zurueckdrehen.py"), "listen", f"{LISTEN}/{roh[1]}"], stdin=q.stdout, capture_output=True, check=False)
                    q.kill()      # Der Rest wird nicht gebraucht
                block("A", n.stdout)
                block("E", str(n.returncode).encode())
                continue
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
