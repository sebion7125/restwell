#!/usr/bin/env python3
"""Sammelt alle Texte aus txt(...) und vergleicht sie mit den Übersetzungen in paket/sprachen.
  tests/texte.py             prüft: alles übersetzt, nichts übrig, Platzhalter gleich
  tests/texte.py nachtragen  trägt neue Texte leer in jede .po-Datei ein, entfernt überholte und sortiert nach Fundort"""
import ast
import glob
import json
import os
import re
import sys

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "paket"))
sys.path.insert(0, os.getcwd())
import sprache  # noqa: E402


def sammeln():
    da, schlecht = {}, []
    for p in sorted(glob.glob("*.py")):
        with open(p, encoding="utf-8") as f:
            baum = ast.parse(f.read())
        for x in ast.walk(baum):
            if isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id == "txt" and x.args:
                if isinstance(x.args[0], ast.Constant):
                    da.setdefault(x.args[0].value, p)
                else:
                    schlecht.append(f"{p}:{x.lineno}: txt() braucht einen festen Text")
    # In Shell-Skripten steht der Text in einfachen Anführungszeichen hinter txt oder sag
    for p in sorted(glob.glob("*.sh")):
        with open(p, encoding="utf-8") as f:
            for m in re.finditer(r"(?<![\w.'/-])(?:txt|sag) +'((?:[^']|'\\'')*)'", re.sub(r"(?m)^\s*#.*$", "", f.read())):
                da.setdefault(m[1].replace("'\\''", "'"), p)
    return da, schlecht


def main():
    da, fehler = sammeln()
    q = lambda s: json.dumps(s, ensure_ascii=False)
    for datei in sorted(glob.glob("sprachen/*.po")):
        texte = sprache.lesen(datei)
        if "nachtragen" in sys.argv:
            with open(datei, encoding="utf-8") as f:
                kopf = f.read().split("\n\n")[0]
            with open(datei, "w", encoding="utf-8") as f:
                f.write(kopf + "\n")
                for t, wo in da.items():
                    f.write(f"\n#: {wo}\nmsgid {q(t)}\nmsgstr {q(texte.get(t, ''))}\n")
            continue
        for t, wo in da.items():
            if t not in texte:
                fehler.append(f"{datei}: nicht übersetzt ({wo}): {t[:90]!r}")
                continue
            if not sprache.passt(t, texte[t]):
                fehler.append(f"{datei}: andere Platzhalter: {t[:90]!r}")
        fehler += [f"{datei}: überholt: {t[:90]!r}" for t in texte if t not in da]
    # Änderungsliste: Englisch muss da sein. Jede Übersetzung hat dieselben Fassungen und gleich viele Punkte je Fassung
    def liste(datei):
        with open(datei, encoding="utf-8") as f:
            return [(t.split("\n")[0], len(re.findall(r"(?m)^- ", t))) for t in re.split(r"(?m)^## ", f.read())[1:]]
    if "nachtragen" not in sys.argv:
        soll = liste("AENDERUNGEN.md")
        for datei in sorted({"sprachen/AENDERUNGEN.en.md", *glob.glob("sprachen/AENDERUNGEN.*.md")}):
            ist = liste(datei) if os.path.exists(datei) else []
            fehler += [f"{datei}: passt nicht zu AENDERUNGEN.md: {a[0]}" for a in soll if a not in ist]
            fehler += [f"{datei}: überzählig: {a[0]}" for a in ist if a not in soll]
    if fehler:
        sys.exit("\n".join(fehler))
    print(f"{len(da)} Texte, Sprachen: {', '.join(sprache.namen())}")


main()
