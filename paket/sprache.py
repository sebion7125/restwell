#!/usr/bin/env python3
"""Übersetzung der Anzeige. Die Texte stehen auf Deutsch im Programm, jede weitere Sprache ist eine Datei sprachen/KÜRZEL.po.

  txt("Text")                 in Python
  txt 'Text mit %s' "$wert"   in Shell-Skripten (gemeinsam.sh)

Fehlt eine Übersetzung oder ist die Datei kaputt, erscheint der deutsche Text. Die Sicherung darf daran nie scheitern.

  sprache.py shell            Texte der gewählten Sprache als bash-Feld TXT, zum Einlesen
  sprache.py namen            verfügbare Sprachen, KÜRZEL|NAME
  sprache.py fassung          Zeile aus paket/fassung über stdin, wie sie angezeigt wird
  sprache.py welche           gewählte Sprache"""
import ast
import glob
import os
import re
import string
import sys

ORDNER = os.path.join(os.path.dirname(os.path.realpath(__file__)), "sprachen")
WAHL = "/etc/sicherung/sprache"
KUERZEL = re.compile(r"[a-z]{2,3}(_[A-Z]{2})?")


def lesen(datei):
    """Eine .po-Datei als {deutsch: übersetzt}, ohne leere und unsichere (fuzzy) Einträge."""
    texte, eintrag, feld, unsicher = {}, {}, None, False
    with open(datei, encoding="utf-8") as f:
        zeilen = [*f.read().split("\n"), 'msgid ""']
    for z in zeilen:
        z = z.strip()
        if z.startswith("#,") and "fuzzy" in z:
            unsicher_neu = True
        else:
            unsicher_neu = False
        m = re.fullmatch(r'(?:(msgid|msgstr)\s+)?(".*")', z)
        if (m and m[1] == "msgid") or unsicher_neu:
            if eintrag.get("msgid") and eintrag.get("msgstr") and not unsicher:
                texte[eintrag["msgid"]] = eintrag["msgstr"]
            if eintrag:
                eintrag, unsicher = {}, False
            unsicher = unsicher or unsicher_neu
        if m:
            feld = m[1] or feld
            eintrag[feld] = eintrag.get(feld, "") + ast.literal_eval(m[2])
    return texte


def namen():
    """{Kürzel: Name}, der Name steht im Kopf der Datei als X-Name."""
    da = {"de": "Deutsch"}
    for p in sorted(glob.glob(ORDNER + "/*.po")):
        k = os.path.basename(p)[:-3]
        if KUERZEL.fullmatch(k):
            try:
                with open(p, encoding="utf-8") as f:
                    m = re.search(r'"X-Name: ([^"\\]+)', f.read(4000))
                da[k] = m[1] if m else k
            except (OSError, ValueError):
                pass
    return da


def welche():
    """Eingestellte Sprache, sonst die des Systems. Gibt es sie nicht, Englisch."""
    da = namen()
    try:
        with open(WAHL, encoding="ascii") as f:
            fest = f.read(20).strip()
    except (OSError, ValueError):
        fest = ""
    if not fest and os.path.exists(os.path.dirname(WAHL) + "/sicherung.conf"):
        fest = "de"             # eingerichtet, bevor es Übersetzungen gab
    fest = os.environ.get("RESTWELL_SPRACHE") or fest
    if fest in da:
        return fest
    e = os.environ
    system = e.get("LC_ALL") or e.get("LC_MESSAGES") or e.get("LANG") or ""
    if system.split(".")[0] in ("", "C", "POSIX"):
        return "de"
    for s in [*e.get("LANGUAGE", "").split(":"), system]:
        s = re.split(r"[.@]", s)[0]
        for k in (s, s.split("_")[0]):
            if k in da:
                return k
    return "en" if "en" in da else "de"


def passt(a, b):
    """Gleiche Platzhalter? Sonst bräche das Programm beim Einsetzen der Werte ab."""
    def geschweift(t):
        try:
            return sorted(f"{n}{'!' + c if c else ''}" for _, n, _, c in string.Formatter().parse(t) if n is not None)
        except ValueError:
            return None
    if re.search(r"\{\d", a):
        return geschweift(a) == geschweift(b)
    prozent = re.compile(r"%[-0-9.]*[s%]|%")      # ein einzelnes Prozentzeichen zählt mit
    return prozent.findall(a) == prozent.findall(b)


def laden(k):
    if k == "de":
        return {}
    try:
        return {a: b for a, b in lesen(f"{ORDNER}/{k}.po").items() if passt(a, b)}
    except Exception:
        return {}


try:
    SPRACHE = welche()
except Exception:
    SPRACHE = "de"
TEXTE = laden(SPRACHE)


def txt(text):
    return TEXTE.get(text, text)


def fassung(text):
    """So wird eine Fassung angezeigt. In den Dateien bleibt "Fassung N", sonst verstehen ältere Fassungen das Update nicht."""
    text = re.sub(r"(?m)^(## )?Fassung (?=\d)", r"\1Restwell ", text)
    if SPRACHE == "de":
        return text
    text = re.sub(r"(?m)^(.*Restwell \d+ )\(Testversion (\d+)\)", lambda m: m[1] + txt("(Testversion {0})").format(m[2]), text)
    return re.sub(r"(?m)^(Restwell .*), Stand (\S+)$", lambda m: m[1] + txt(", Stand {0}").format(m[2]), text)


if __name__ == "__main__":
    was = sys.argv[1] if len(sys.argv) > 1 else ""
    if was == "shell":
        def q(s):
            return "'" + s.replace("'", "'\\''") + "'"
        print("declare -gA TXT=(")
        for a, b in TEXTE.items():
            print(f"[{q(a)}]={q(b)}")
        print(")")
    elif was == "namen":
        for a, b in namen().items():
            print(f"{a}|{b}")
    elif was == "fassung":
        print(fassung(sys.stdin.read().strip()))
    elif was == "welche":
        print(SPRACHE)
    else:
        sys.exit(__doc__)
