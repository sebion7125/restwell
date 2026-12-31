#!/usr/bin/env python3
"""Teilt die Auswahl für die Cloud in Etappen, damit nach einer Unterbrechung nur wenig neu
gelesen werden muss.
  etappen.py LISTE AUSSCHLUSS FERTIG ZIEL [GRÖSSE_IN_BYTES]
LISTE     eine Datei mit einem Pfad pro Zeile
FERTIG    JSON-Liste der Pfade, die der letzte Zwischenstand schon enthält
ZIEL      Ordner: 001, 002, ... enthalten je alle bis dahin fälligen Pfade (mit NUL getrennt),
          "gesamt" die ungefähre Größe von allem, basis-001, ... was vor der Etappe schon oben ist
Die Ausschlüsse werden hier nur für die Größe nachgebildet. Was wirklich gesichert wird,
entscheidet allein restic.

  etappen.py --neu LISTE AUSSCHLUSS SEIT TEIL ZIEL GRÖSSE_IN_BYTES
Für große Läufe, wenn es schon einen Stand gibt oder auf eine Platte gesichert wird. Jeder Zwischenstand enthält alles
Bisherige und lässt nur aus, was noch nicht dran ist:
SEIT      Beginn des letzten vollständigen Standes (Unixzeit), 0 = es gibt keinen
TEIL      Datei zum letzten Zwischenstand eines abgebrochenen Laufs, darf fehlen
ZIEL      Ordner: 001, 002, ... sind Ausschlusslisten für restic, 001.json, ... dasselbe zum Merken als TEIL.
          Leer, wenn sich Zwischenstände nicht lohnen. Nach dem letzten folgt immer der normale, vollständige Lauf,
          Irrtümer hier kosten also nur Zeit.
          "anders" nennt Ordner auf anderen Laufwerken und Btrfs-Unterlaufwerke, die restic auslässt.

  findmnt -rno TARGET,FSTYPE | etappen.py --anders DATEI QUELLE...
Was davon den Benutzer angeht: nichts Leeres, nichts aus dem Netz, nichts, was für dasselbe Ziel eine eigene Quelle ist"""
import codecs
import contextlib
import fnmatch
import json
import os
import re
import stat
import subprocess
import sys


def ausschluss(datei):
    namen, pfade = [], []
    with open(datei, encoding="utf-8", errors="replace") as f:
        for z in f:
            z = z.strip().replace("$$", "$").lower()
            if z and not z.startswith("#"):
                (pfade if "/" in z else namen).append(re.compile(fnmatch.translate(z)))
    return lambda name, pfad: any(m.match(name.lower()) for m in namen) or any(m.match(pfad.lower()) for m in pfade)


def woertlich(pfad):
    """Pfad als Muster für --exclude-file"""
    return re.sub(r"([\\*?\[\]$])", lambda m: "$$" if m[1] == "$" else "\\" + m[1], pfad)


# Nur zum Lesen da, aus dem Netz oder flüchtig. fuseblk ist NTFS
KEIN_LAUFWERK = re.compile(r"fuse\..*|nfs.*|cifs|smb.*|9p|davfs.*|ceph.*|autofs|tmpfs|ramfs|overlay|squashfs|iso9660|udf|proc|sysfs|devtmpfs|efivarfs")


def einhaengungen(text):
    aus = {}
    for z in text.splitlines():
        ort, _, art = z.rpartition(" ")
        aus[codecs.escape_decode(ort.encode())[0].decode("utf-8", "replace")] = art
    return aus


def wichtig(orte, eingehaengt, belegt):
    """orte: Ordner auf anderen Laufwerken. belegt: Ordner, die schon eine eigene Quelle sind"""
    belegt = {b.rstrip("/") for b in belegt}
    aus = []
    for p in orte:
        teile = p.split("/")
        if KEIN_LAUFWERK.fullmatch(eingehaengt.get(p, "")) or ".snapshots" in teile or "/.local/share/containers/" in p + "/" or p in belegt:
            continue
        try:
            if os.listdir(p):
                aus.append(p)
        except OSError:
            aus.append(p)
    return sorted(set(aus))


def abgetrennt(heim, belegt=()):
    """Für den Assistenten, bevor es eine Sicherung gibt: Laufwerke irgendwo im Home, Unterlaufwerke bis zwei Ebenen tief"""
    try:
        aus = subprocess.run(["findmnt", "-rno", "TARGET,FSTYPE"], stdout=subprocess.PIPE, text=True, check=False).stdout
        eingehaengt, geraet = einhaengungen(aus), os.stat(heim).st_dev
    except OSError:
        return []
    orte = [p for p in eingehaengt if p.startswith(heim.rstrip("/") + "/")]

    def suchen(o, tiefe):
        with contextlib.suppress(OSError):
            for k in os.scandir(o):
                if k.path not in eingehaengt and k.is_dir(follow_symlinks=False):
                    if k.stat(follow_symlinks=False).st_dev != geraet:
                        orte.append(k.path)
                    elif tiefe:
                        suchen(k.path, tiefe - 1)
    suchen(heim, 1)
    return wichtig(orte, eingehaengt, belegt)


def neues():
    liste, aus, seit, teil, ziel, grenze = sys.argv[2:8]
    seit, grenze = float(seit), int(grenze)
    raus = ausschluss(aus)
    try:
        with open(teil, encoding="utf-8") as f:
            t = json.load(f)
        teil_seit, offen = float(t["zeit"]), set(t["offen"])
    except (OSError, ValueError, KeyError, TypeError):
        teil_seit, offen = None, set()
    anders = []
    neu = {}        # Ordner -> (neue Bytes, nichts Altes darin)

    def ist_neu(s, unter_offen):
        z = max(s.st_mtime, s.st_ctime)
        return z >= seit and (teil_seit is None or unter_offen or z >= teil_seit)

    def messen(pfad, geraet, unter):
        summe, rein = 0, True
        try:
            for k in os.scandir(pfad):
                if raus(k.name, k.path):
                    continue
                s = k.stat(follow_symlinks=False)
                u = unter or k.path in offen
                if stat.S_ISDIR(s.st_mode):
                    if s.st_dev == geraet:
                        n, r = messen(k.path, geraet, u)
                        summe, rein = summe + n, rein and r
                    else:
                        anders.append(k.path)
                elif stat.S_ISREG(s.st_mode):
                    if ist_neu(s, u):
                        summe += s.st_size
                    else:
                        rein = False
        except (OSError, RecursionError):
            rein = False
        neu[pfad] = summe, rein
        return summe, rein

    def teilen(pfad, geraet, unter, klein):
        """Einheiten, die sich aufschieben lassen: Ordner nur mit Neuem, einzelne große Dateien"""
        try:
            kinder = sorted(os.scandir(pfad), key=lambda k: k.name)
        except OSError:
            return
        for k in kinder:
            try:
                s = k.stat(follow_symlinks=False)
            except OSError:
                continue
            u = unter or k.path in offen
            if stat.S_ISDIR(s.st_mode):
                n, rein = neu.get(k.path, (0, False))
                if s.st_dev != geraet or n < klein:
                    continue
                if rein and n <= grenze:
                    yield k.path, n
                else:
                    yield from teilen(k.path, geraet, u, klein)
            elif stat.S_ISREG(s.st_mode) and s.st_size >= klein and not raus(k.name, k.path) and ist_neu(s, u):
                yield k.path, s.st_size

    with open(liste, encoding="utf-8", errors="surrogateescape") as f:
        wurzeln = [os.path.normpath(z.rstrip("\n")) for z in f if z.strip()]
    wurzeln = [(w, os.lstat(w).st_dev) for w in wurzeln if os.path.isdir(w) and not os.path.islink(w)]
    gesamt = sum(messen(w, g, any(w == o or w.startswith(o + "/") for o in offen))[0] for w, g in wurzeln)
    with open(os.path.join(ziel, "anders"), "w", encoding="utf-8", errors="surrogateescape") as f:
        f.writelines(p + "\n" for p in anders if "\n" not in p)
    grenze = max(grenze, gesamt // 50)
    if gesamt < grenze * 3 // 2:
        return
    einheiten = [e for w, g in wurzeln for e in teilen(w, g, False, grenze // 200)]
    einheiten = {p: n for p, n in einheiten if "\n" not in p}
    # Viele Muster machen restic langsam. Was nicht hineinpasst, kommt schon im ersten Zwischenstand mit.
    for p in sorted(einheiten, key=einheiten.get, reverse=True)[500:]:
        del einheiten[p]
    gruppen, summe = [[]], gesamt - sum(einheiten.values())
    for p, n in einheiten.items():
        if summe >= grenze:
            gruppen.append([])
            summe = 0
        gruppen[-1].append(p)
        summe += n
    for nr in range(1, len(gruppen)):
        rest = [p for g in gruppen[nr:] for p in g]
        with open(os.path.join(ziel, f"{nr:03d}"), "wb") as f:
            f.write(b"".join(os.fsencode(woertlich(p)) + b"\n" for p in rest))
        with open(os.path.join(ziel, f"{nr:03d}.json"), "w", encoding="ascii") as f:
            json.dump(rest, f)


def main():
    liste, aus, fertig, ziel = sys.argv[1:5]
    grenze = int(sys.argv[5]) if len(sys.argv) > 5 else 5 * 2**30
    raus = ausschluss(aus)
    groessen = {}

    def messen(pfad, geraet):
        """Größe von pfad; Ordner auf anderen Laufwerken zählen nicht, restic lässt sie auch aus."""
        try:
            s = os.lstat(pfad)
            if not stat.S_ISDIR(s.st_mode):
                return s.st_size if stat.S_ISREG(s.st_mode) else 0
            if s.st_dev != geraet:
                return None
            summe = 0
            for k in os.scandir(pfad):
                if not raus(k.name, k.path):
                    summe += messen(k.path, geraet) or 0
        except (OSError, RecursionError):
            return groessen.setdefault(pfad, 0)
        groessen[pfad] = summe
        return summe

    def teilen(pfad, geraet):
        n = groessen.get(pfad)
        if n is None or n <= grenze:
            yield pfad, n if n is not None else messen(pfad, geraet) or 0
            return
        try:
            kinder = sorted(os.scandir(pfad), key=lambda k: k.name)
        except OSError:
            yield pfad, n
            return
        for k in kinder:
            if raus(k.name, k.path) or messen_schon(k, geraet) is None:
                continue
            yield from teilen(k.path, geraet)

    def messen_schon(k, geraet):
        """None = anderes Laufwerk. Ein solcher Ordner darf nicht als eigener Pfad auftauchen."""
        try:
            return None if k.is_dir(follow_symlinks=False) and k.stat(follow_symlinks=False).st_dev != geraet else 0
        except OSError:
            return None

    with open(fertig, encoding="utf-8") as f:
        schon = [p for p in json.load(f) or [] if os.path.lexists(p)]
    menge = set(schon)

    def drin(p):
        while True:
            if p in menge:
                return True
            if p == "/":
                return False
            p = os.path.dirname(p)

    gesamt, bisher, gruppe, summe, nr = 0, schon, [], 0, 0
    bekannt, neue = 0, []

    def ablegen():
        nonlocal bisher, gruppe, summe, nr
        nr += 1
        bisher = bisher + gruppe
        with open(os.path.join(ziel, f"{nr:03d}"), "wb") as f:
            f.write(b"".join(os.fsencode(p) + b"\0" for p in bisher))
        neue.append(summe)
        gruppe, summe = [], 0

    with open(liste, encoding="utf-8", errors="surrogateescape") as f:
        wurzeln = [os.path.normpath(z.rstrip("\n")) for z in f if z.strip()]
    for w in wurzeln:
        try:
            geraet = os.lstat(w).st_dev
        except OSError:
            continue
        gesamt += messen(w, geraet) or 0
        for p, n in teilen(w, geraet):
            if drin(p):
                bekannt += n
                continue
            gruppe.append(p)
            summe += n
            if summe >= grenze and nr < 998:
                ablegen()
    if gruppe:
        ablegen()
    for i, n in enumerate(neue, 1):
        with open(os.path.join(ziel, f"basis-{i:03d}"), "w", encoding="ascii") as f:
            f.write(str(bekannt))
        bekannt += n
    with open(os.path.join(ziel, "gesamt"), "w", encoding="ascii") as f:
        f.write(str(gesamt))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--neu"]:
        neues()
    elif sys.argv[1:2] == ["--anders"]:
        with open(sys.argv[2], encoding="utf-8", errors="surrogateescape") as f_:
            alle = f_.read().splitlines()
        for ort_ in wichtig(alle, einhaengungen(sys.stdin.read()), [q.split("|")[1] for q in sys.argv[3:]]):
            sys.stdout.buffer.write(os.fsencode(ort_) + b"\n")
    else:
        main()
