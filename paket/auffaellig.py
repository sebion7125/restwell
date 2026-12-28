#!/usr/bin/env python3
"""Vergleicht zwei Sicherungsstände und sucht nach Spuren von Verschlüsselungstrojanern.

Eingabe: Ausgabe von "restic diff --json ALT NEU" auf der Standardeingabe.
Aufruf:  auffaellig.py QUELLE GRENZE_VERAENDERT_ODER_WEG GRENZE_KAPUTT
Ende:    0 = unauffällig, 10 = Alarm, andere Werte = Fehler
"""
import json
import os
import random
import sys
from collections import Counter

ZIP = (b"PK\x03\x04", b"PK\x05\x06")
OLE = (b"\xd0\xcf\x11\xe0",)
KOPF = {   # Dateiendung -> erlaubte Anfänge
    "pdf": (b"%PDF",), "png": (b"\x89PNG",), "jpg": (b"\xff\xd8\xff",), "jpeg": (b"\xff\xd8\xff",),
    "gif": (b"GIF8",), "zip": ZIP, "docx": ZIP, "xlsx": ZIP, "pptx": ZIP, "odt": ZIP, "ods": ZIP,
    "odp": ZIP, "mscz": ZIP, "doc": OLE + (b"{\\rt", b"PK"), "xls": OLE, "ppt": OLE,
    "flac": (b"fLaC", b"ID3"), "wav": (b"RIFF", b"RF64"), "mid": (b"MThd", b"RIFF"),
    "7z": (b"7z\xbc\xaf",), "rar": (b"Rar!",), "gz": (b"\x1f\x8b",), "musx": ZIP,
}
STICHPROBE = 3000
# Zwischenspeicher von Programmen: Die leeren sich bei Updates zu Tausenden. Das zählt nicht als
# auffällig, aber nur in den Ordnern, in denen Programme ihre eigenen Daten ablegen.
PROGRAMMDATEN = {".config", ".cache", ".mozilla", ".var", "snap"}
SPEICHER = {"cache", "cache_data", "code cache", "gpucache", "gpupersistentcache", "dawngraphitecache",
            "dawnwebgpucache", "shared dictionary", "cachestorage", ".cache", "cache2"}


def zwischenspeicher(pfad):
    teile = pfad.split("/")[:-1]
    ab = next((i for i, t in enumerate(teile) if t in PROGRAMMDATEN), None)
    return ab is not None and any(t.lower() in SPEICHER for t in teile[ab:])


def kopf_kaputt(pfad):
    """True, wenn der Dateianfang nicht zur Endung passt."""
    erlaubt = KOPF.get(pfad.rsplit(".", 1)[-1].lower())
    if not erlaubt or os.path.basename(pfad).startswith("._"):
        return False
    try:
        if os.path.islink(pfad) or not os.path.isfile(pfad) or os.path.getsize(pfad) < 16:
            return False
        with open(pfad, "rb") as f:
            anfang = f.read(1024)
    except OSError:
        return False
    if erlaubt == (b"%PDF",):          # darf laut Praxis etwas später beginnen
        return b"%PDF" not in anfang
    return not anfang.startswith(erlaubt)


def main():
    quelle, grenze, grenze_kaputt = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    neu, weg, geaendert, speicher = [], [], [], 0
    fertig = False
    for zeile in sys.stdin:
        try:
            d = json.loads(zeile)
        except ValueError:
            continue
        if d.get("message_type") == "statistics":
            fertig = True
        if d.get("message_type") != "change" or d["path"].endswith("/"):
            continue
        if zwischenspeicher(d["path"]):
            speicher += 1
            continue
        art = d.get("modifier", "")
        if "+" in art:
            neu.append(d["path"])
        elif "-" in art:
            weg.append(d["path"])
        elif "M" in art:
            geaendert.append(d["path"])
    if not fertig:
        print(f"{quelle}: Vergleich mit dem letzten Stand war nicht möglich.")
        return 2

    weg_menge = set(weg)
    # rechnung.pdf verschwindet, rechnung.pdf.xyz taucht auf
    umbenannt = [p for p in neu if p.rsplit(".", 1)[0] in weg_menge]
    kandidaten = geaendert + neu
    if len(kandidaten) > STICHPROBE:
        kandidaten = random.sample(kandidaten, STICHPROBE)
    kaputt = [p for p in kandidaten if kopf_kaputt(p)]

    print(f"{quelle}: {len(neu)} neu, {len(geaendert)} geändert, {len(weg)} verschwunden"
          + (f" (dazu {speicher} in Zwischenspeichern von Programmen, zählen nicht)" if speicher else ""))
    gruende = []
    if len(geaendert) + len(weg) >= grenze:
        gruende.append((f"ungewöhnlich viele Dateien geändert oder verschwunden "
                        f"({len(geaendert) + len(weg)}, Grenze {grenze})", geaendert + weg))
    if len(kaputt) >= grenze_kaputt:
        gruende.append((f"{len(kaputt)} Dateien, deren Inhalt nicht zur Endung passt "
                        "(möglicherweise verschlüsselt)", kaputt))
    if len(umbenannt) >= grenze_kaputt:
        gruende.append((f"{len(umbenannt)} Dateien haben eine zusätzliche Endung bekommen", umbenannt))
    for text, pfade in gruende:
        print(f"  ALARM: {text}")
        for ordner, n in Counter(os.path.dirname(p) for p in pfade).most_common(3):
            print(f"    {n}x in {ordner}")
        print(f"    z. B. {pfade[0]}")
    return 10 if gruende else 0


if __name__ == "__main__":
    sys.exit(main())
