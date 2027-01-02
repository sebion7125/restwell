#!/usr/bin/env python3
"""Ändert Platten und Quellen in sicherung.conf, ohne den Rest anzufassen.
  konfig.py DATEI platte NAME PARTUUID QUELLE...   externe Platte eintragen
  konfig.py DATEI quellen NAME QUELLE...           ändern, was auf die Platte kommt
  konfig.py DATEI entfernen NAME                   Eintrag löschen (nicht die Platte)
  konfig.py DATEI ordner NAME PFAD                 eigenen Ordner als Quelle anlegen
  konfig.py DATEI ordner-weg NAME                  Quelle austragen, wenn kein Ziel sie mehr benutzt
  konfig.py DATEI intern NAME WO QUELLE...         interne Platte eintragen oder ändern
  konfig.py DATEI intern-weg                       interne Platte austragen (das Archiv bleibt)
  konfig.py DATEI umstellen ZIEL                   Datei aus Fassung 18 oder älter ins neue Format bringen"""
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from sprache import txt     # noqa: E402

NAME = re.compile(r"[A-Za-z0-9]+")
UUID = re.compile(r"[0-9a-fA-F]+(-[0-9a-fA-F]+)*")
# Das sind Marken im Archiv oder feste Zielnamen
BELEGT = {"h", "home", "intern", "cloud", "container", "ausnahmen", "system", "bericht"}
NETZ = re.compile(r"fuse\..*|nfs.*|cifs|smb.*|9p|davfs.*|ceph.*|autofs")


def raus(text):
    sys.exit(txt("Abgebrochen: ") + text)


def eintraege(zeilen, variable):
    """Zeilennummern der Klammer und der aktiven Einträge darin."""
    start = next((i for i, z in enumerate(zeilen) if z.startswith(variable + "=(")), None)
    if start is None:
        return None, None, {}
    if zeilen[start].rstrip().split("#")[0].rstrip().endswith(")"):      # VAR=() in einer Zeile
        if '"' in zeilen[start]:
            raus(txt("{0} bitte auf mehrere Zeilen verteilen").format(variable))
        zeilen[start] = variable + "=("
        zeilen.insert(start + 1, ")")
    ende = next((i for i in range(start + 1, len(zeilen)) if zeilen[i].startswith(")")), None)
    if ende is None:
        raus(txt("Bei {0} fehlt die schließende Klammer").format(variable))
    treffer = {}
    for i in range(start + 1, ende):
        m = re.match(r'\s*"([^"|]+)\|([^"]*)"', zeilen[i])
        if m:
            treffer[m[1]] = (i, m[2])
    return start, ende, treffer


def intern(zeilen):
    """Zeilennummer und Felder von INTERN"""
    for i, z in enumerate(zeilen):
        m = re.match(r'INTERN="([^"]*)"', z)
        if m:
            return i, (m[1].split("|") + ["", ""])[:3] if m[1] else None
    return None, None


def grenze_setzen(zeilen, name, wert):
    _, _, quellen = eintraege(zeilen, "QUELLEN")
    if name not in quellen:
        raus(txt("Unbekannte Quelle: {0}").format(name))
    i, rest = quellen[name]
    felder = (rest.split("|") + ["", "", "", ""])[:4]
    felder[2] = str(int(wert))
    zeilen[i] = f'  "{name}|{"|".join(felder)}"'


def einhaengeort(pfad):      # ("", "") heißt: nicht feststellbar
    p = subprocess.run(["findmnt", "-nro", "TARGET,FSTYPE", "-T", pfad], capture_output=True, text=True, check=False)
    ort, _, art = p.stdout.strip().split("\n")[-1].rpartition(" ")
    ort = ort.encode().decode("unicode_escape").encode("latin-1", "replace").decode("utf-8", "replace")
    # Auch nach einem Fehler kann schon etwas dastehen, das gültig aussieht
    if p.returncode or not art or not ort.startswith("/") or not (os.path.realpath(pfad) + "/").startswith(ort.rstrip("/") + "/"):
        return "", ""
    return ort, art


# --- Übernahme aus Fassung 18 ---------------------------------------------------------------------
def werte(datei):
    """Alle Variablen einer sicherung.conf, von bash selbst gelesen (vorher auf Zuweisungen geprüft)."""
    skript = r'''set -f; v="$(compgen -v | sort)"; source "$1" || exit 1
      for n in $(comm -13 <(echo "$v"; echo v; echo n; echo a) <(compgen -v | sort) 2>/dev/null); do
        case "$n" in v|n|a|BASH*|PIPESTATUS|_) continue ;; esac
        declare -n a="$n"; printf '%s\0%s\0' "$n" "${#a[@]}"; [ ${#a[@]} -eq 0 ] || printf '%s\0' "${a[@]}"; declare +n a
      done'''
    p = subprocess.run(["bash", "--norc", "-c", skript, "bash", os.path.abspath(datei)], capture_output=True, check=False,
                       env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"})
    if p.returncode:
        raus(txt("Die bisherige sicherung.conf ließ sich nicht lesen: ") + p.stderr.decode(errors="replace").strip())
    teile, w = p.stdout.decode("utf-8", "surrogateescape").split("\0"), {}
    i = 0
    while i + 1 < len(teile):
        n = int(teile[i + 1])
        w[teile[i]] = teile[i + 2:i + 2 + n]
        i += 2 + n
    return w


ALTE_TEXTE = re.compile(
    r"# (Eigene Ordner als zusätzliche Quellen:.*|Bequemer über die Oberfläche oder:  sicherung\.sh ordner-neu.*|Quellen"
    r"|Alarm: ab so vielen geänderten oder verschwundenen Dateien seit dem letzten Stand|  QUELLEN   home D F H .*)")
KOPF = '''# Was gesichert werden kann: "NAME|PFAD|LAUFWERK|ALARMGRENZE|DATEINUMMERN", eine Zeile pro Quelle.
#   NAME          steht im Archiv, deshalb nicht umbenennen: Das trennt alte von neuen Ständen
#   LAUFWERK      Einhängepunkt, der da sein muss, bevor gesichert wird. Leer = liegt auf der Systemplatte
#   ALARMGRENZE   Alarm ab so vielen geänderten oder verschwundenen Dateien seit dem letzten Stand
#   DATEINUMMERN  auto (Vorgabe) oder nein: Das Dateisystem hat keine dauerhaften Dateinummern, z. B. exFAT'''


def umstellen(datei, ziel):
    with open(datei, encoding="utf-8") as f:
        text = f.read()
    if re.search(r"^QUELLEN=\(", text, re.M):
        print(txt("Das Format ist schon aktuell."))
        return
    alt = werte(datei)
    eins = lambda n, vorgabe="": (alt.get(n) or [vorgabe])[0]
    fehlt = [n for n in ("HOME_PFAD", "D_PFAD", "F_PFAD", "H_PFAD") if not eins(n)]
    if fehlt:
        raus(txt("In sicherung.conf fehlt ") + ", ".join(fehlt))
    pfade = {n: eins(n) for n in ("HOME_PFAD", "D_PFAD", "F_PFAD", "H_PFAD")}
    laufwerke = [pfade[n] for n in ("D_PFAD", "F_PFAD", "H_PFAD")]
    quellen = [("home", pfade["HOME_PFAD"], "", "auto")]
    # H ist exFAT und wurde immer ohne Dateinummern gesichert, siehe Fassung 18
    quellen += [(q, pfade[q + "_PFAD"], pfade[q + "_PFAD"], "nein" if q == "H" else "auto") for q in "DFH"]
    for e in alt.get("WEITERE_QUELLEN", []):
        name, _, pfad = e.partition("|")
        auf = [x for x in laufwerke if (pfad + "/").startswith(x + "/")]
        quellen.append((name, pfad, max(auf, key=len) if auf else "", "auto"))
    namen = [q[0] for q in quellen]
    if len(set(namen)) != len(namen):
        raus(txt("Eine Quelle ist doppelt eingetragen"))
    neu = [f"{n}|{p}|{lw}|{eins('GRENZE_' + n, '2000')}|{ino}" for n, p, lw, ino in quellen]
    if any(e.count("|") != 4 or re.search(r'["$`\\\n]', e) for e in neu):
        raus(txt("Ein Pfad enthält ein Zeichen, das hier nicht vorkommen darf"))
    for e in alt.get("EXTERNE", []):
        unbekannt = set((e.split("|") + ["", ""])[2].split()) - set(namen)
        if unbekannt:
            raus(txt("Bei der Platte {0} steht eine unbekannte Quelle: {1}").format(e.split('|')[0], ', '.join(sorted(unbekannt))))
    innen = f"h|{pfade['H_PFAD']}|home D"      # der Zielname h bleibt, Befehle und Zustand hängen daran

    zeilen = text.split("\n")
    start, ende, _ = eintraege(zeilen, "WEITERE_QUELLEN")
    if start is not None:
        zeilen[start:ende + 1] = ["\0"]
    weg = re.compile(r"(HOME_PFAD|[DFH]_PFAD|" + "|".join("GRENZE_" + re.escape(n) for n in namen) + r")=")
    aus = []
    for z in zeilen:
        if weg.match(z) or ALTE_TEXTE.fullmatch(z.rstrip()):
            continue
        if not z.startswith("#"):
            z = re.sub(r"\$(HOME_PFAD|[DFH]_PFAD)\b", lambda m: pfade[m[1]], z)
        if not (z == "" and aus and aus[-1] == ""):
            aus.append(z)
    block = [KOPF, "QUELLEN=(", *(f'  "{e}"' for e in neu), ")",
             '# Interne Platte (leer = keine): "NAME|WO|QUELLEN". WO = Einhängepunkt, PARTUUID oder das Wort system',
             f'INTERN="{innen}"']
    if "\0" in aus:
        i = aus.index("\0")
        aus[i:i + 1] = block
    else:
        aus += block
    with open(ziel, "w", encoding="utf-8") as f:
        f.write("\n".join(aus).rstrip("\n") + "\n")

    # Gegenprobe: Alles andere muss genau gleich geblieben sein
    jetzt = werte(ziel)
    soll = {k: w for k, w in alt.items() if not weg.match(k + "=") and k != "WEITERE_QUELLEN"}
    soll.update(QUELLEN=neu, INTERN=[innen])
    if jetzt != soll:
        os.unlink(ziel)
        raus(txt("Die Übernahme der Einstellungen ging nicht auf bei: ")
             + ", ".join(sorted(k for k in jetzt.keys() | soll.keys() if jetzt.get(k) != soll.get(k))))
    print(txt("Übernommene Quellen: ") + ", ".join(namen) + txt(". Interne Platte: {0}").format(pfade['H_PFAD']))


# --- Änderungen -----------------------------------------------------------------------------------
def main():
    if len(sys.argv) < 3:
        raus(__doc__)
    datei, was, rest = sys.argv[1], sys.argv[2], sys.argv[3:]
    if was == "umstellen":
        umstellen(datei, rest[0])
        return
    if was != "intern-weg" and not rest:
        raus(__doc__)
    name, rest = (rest[0], rest[1:]) if rest else ("", [])
    with open(datei, encoding="utf-8") as f:
        zeilen = f.read().split("\n")
    if was != "intern-weg" and not NAME.fullmatch(name):
        raus(txt("Der Name darf nur Buchstaben und Ziffern enthalten."))
    start, _, quellen = eintraege(zeilen, "QUELLEN")
    if start is None:
        raus(txt("QUELLEN fehlt in ") + datei)
    _, innen = intern(zeilen)

    def pruefen(liste):
        if not liste:
            raus(txt("Mindestens eine Quelle ist nötig."))
        for q in liste:
            if q not in quellen:
                raus(txt("Unbekannte Quelle: {0}").format(q))
        return " ".join(dict.fromkeys(liste))

    p_start, _, platten = eintraege(zeilen, "EXTERNE")
    if p_start is None:
        raus(txt("EXTERNE fehlt in ") + datei)
    if was == "ordner":
        pfad = os.path.realpath(rest[0]) if rest else ""
        if not os.path.isdir(pfad) or pfad == "/" or re.search(r'["|$`\\\n]', pfad):
            raus(txt("Diesen Ordner kann ich nicht als Quelle nehmen."))
        if name in BELEGT or name in quellen:
            raus(txt("Den Namen {0} gibt es schon.").format(name))
        ort, art = einhaengeort(pfad)
        if not ort or not art:      # Ohne das Laufwerk einzutragen, sähe der leere Ordner später aus, als wäre alles gelöscht
            raus(txt("Auf welchem Laufwerk dieser Ordner liegt, ließ sich nicht feststellen. Es wurde nichts geändert. Versuche es noch einmal."))
        if NETZ.fullmatch(art):
            raus(txt("Das ist ein Ordner aus dem Netz oder aus einer Cloud. Der lässt sich nicht als Quelle nehmen."))
        zeilen.insert(eintraege(zeilen, "QUELLEN")[1], f'  "{name}|{pfad}|{"" if ort == "/" else ort}|2000|auto"')
    elif was == "ordner-weg":
        if name == "home" or name not in quellen:
            raus(txt("Eine eigene Quelle namens {0} gibt es nicht.").format(name))
        benutzt = [n for n, (_, w) in platten.items() if name in w.split("|")[-1].split()]
        if innen and name in innen[2].split():
            benutzt.append(innen[0])
        if benutzt:
            raus(txt("{0} wird noch gesichert auf: {1}").format(name, ', '.join(benutzt)))
        del zeilen[quellen[name][0]]
    elif was in ("intern", "intern-weg"):
        neu = ""
        if was == "intern":
            wo = rest[0] if rest else ""
            if name in platten or name in (BELEGT - {"h", "intern"}) or name in quellen:
                raus(txt("Den Namen {0} gibt es schon.").format(name))
            if not (wo == "system" or UUID.fullmatch(wo) or re.fullmatch(r'/[^"|$`\\\n]+', wo)):
                raus(txt("Diese interne Platte kann ich nicht eintragen."))
            if any(w.split("|")[0].lower() == wo.lower() for _, w in platten.values()):
                raus(txt("Diese Platte ist schon als externe eingetragen."))
            neu = f"{name}|{wo}|{pruefen(rest[1:])}"
        i, _ = intern(zeilen)
        if i is None:
            zeilen.append(f'INTERN="{neu}"')
        else:
            zeilen[i] = f'INTERN="{neu}"'
    elif was == "platte":
        if name in platten or name in ("h", "intern", "cloud", "bericht") or (innen and name == innen[0]):
            raus(txt("Den Namen {0} gibt es schon.").format(name))
        if not rest or not re.fullmatch(r"[0-9a-fA-F-]+", rest[0]):
            raus(txt("ungültige PARTUUID"))
        if any(v.split("|")[0].lower() == rest[0].lower() for _, v in platten.values()) \
                or (innen and innen[1].lower() == rest[0].lower()):
            raus(txt("Diese Platte ist schon eingetragen."))
        eintrag = f'  "{name}|{rest[0]}|{pruefen(rest[1:])}"'
        zeilen.insert(eintraege(zeilen, "EXTERNE")[0] + 1, eintrag)
    elif name not in platten:
        raus(txt("Eine Platte namens {0} gibt es nicht.").format(name))
    elif was == "quellen":
        i, wert = platten[name]
        zeilen[i] = f'  "{name}|{wert.split("|")[0]}|{pruefen(rest)}"'
    elif was == "entfernen":
        del zeilen[platten[name][0]]
    else:
        raus(txt("unbekannter Befehl ") + was)

    neu = datei + ".neu"
    with open(neu, "w", encoding="utf-8") as f:
        f.write("\n".join(zeilen))
    if subprocess.run(["bash", "-n", neu], check=False).returncode:
        os.unlink(neu)
        raus(txt("Die geänderte Datei wäre fehlerhaft, nichts geändert."))
    shutil.copystat(datei, neu)
    shutil.copy2(datei, datei + ".bak")
    os.replace(neu, datei)


if __name__ == "__main__":
    main()
