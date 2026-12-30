#!/usr/bin/env python3
"""Weitere Benutzer dieses Rechners: erkennen und auf Wunsch mitsichern. Einer verwaltet die Sicherung, die anderen kommen als eigene Quelle dazu.
  benutzer.py liste               je Zeile, mit Tab getrennt: ANMELDENAME LAGE QUELLE HOME NUMMER SHELL VOLLER_NAME
                                  LAGE: dabei, ohne (abgewählt) oder offen (noch nicht entschieden)
  benutzer.py offen               nur die Namen der noch nicht entschiedenen
  benutzer.py heim NAME           Home-Ordner, Fehler bei jedem, der kein weiterer Benutzer ist
  benutzer.py ausschluss DATEI    ausschluss.txt, ergänzt um dieselben Ordner in den Homes der anderen
  benutzer.py dazu NAME           (root) als Quelle eintragen, auf jedes Ziel, auf dem auch das eigene Home liegt
  benutzer.py ohne NAME           (root) nicht mitsichern und nicht mehr daran erinnern"""
import os
import pwd
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import einstellen     # noqa: E402
import konfig     # noqa: E402
from sprache import txt     # noqa: E402

KONF = os.environ.get("SICHERUNG_KONF") or einstellen.KONF if os.getuid() else einstellen.KONF
LOGIN = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]{0,31}")


def konten():
    datei = os.environ.get("RESTWELL_TESTPASSWD") if os.getuid() else None      # nur für Tests
    if datei:
        with open(datei, encoding="utf-8") as f:
            return [pwd.struct_passwd((t[0], t[1], int(t[2]), int(t[3]), *t[4:7])) for t in (z.rstrip("\n").split(":") for z in f) if len(t) == 7]
    return pwd.getpwall()


def bereich():
    """Von wo bis wo die Nummern echter Menschen gehen"""
    w = {"UID_MIN": 1000, "UID_MAX": 60000}
    for ort in ("/etc/login.defs", "/usr/etc/login.defs"):
        try:
            with open(ort, encoding="utf-8", errors="replace") as f:
                w.update({m[1]: int(m[2]) for m in (re.match(r"(UID_MIN|UID_MAX)\s+(\d+)\s*$", z) for z in f) if m})
            break
        except OSError:
            continue
    return w["UID_MIN"], w["UID_MAX"]


def wert(zeilen, name):
    return next((m[1] for m in (re.match(rf'{name}="([^"]*)"', z) for z in zeilen) if m), "")


def lesen():
    with open(os.path.join(KONF, "sicherung.conf"), encoding="utf-8") as f:
        return f.read().split("\n")


def liste(zeilen=None):
    """[{name, voll, heim, nummer, shell, lage, quelle}] ohne den, der die Sicherung verwaltet"""
    try:
        zeilen = zeilen or lesen()
    except OSError:
        zeilen = []
    ich = wert(zeilen, "BENUTZER") or pwd.getpwuid(os.getuid()).pw_name
    _, _, quellen = konfig.eintraege(list(zeilen), "QUELLEN")
    pfade = [(n, w.split("|")[0]) for n, (_, w) in quellen.items()]
    entschieden = set((wert(zeilen, "WEITERE_BENUTZER") + " " + wert(zeilen, "OHNE_BENUTZER")).split())
    von, bis = bereich()
    aus = []
    for k in konten():
        heim = os.path.realpath(k.pw_dir)
        if k.pw_name == ich or not von <= k.pw_uid <= bis or not LOGIN.fullmatch(k.pw_name) or heim.count("/") < 2 \
                or os.path.basename(k.pw_shell) in ("nologin", "false") or not os.path.isdir(heim):
            continue
        drin = max((q for q in pfade if (heim + "/").startswith(q[1].rstrip("/") + "/")), key=lambda q: len(q[1]), default=None)
        aus.append({"name": k.pw_name, "voll": re.sub(r"[\t\n]", " ", k.pw_gecos.split(",")[0]), "heim": heim, "nummer": k.pw_uid, "shell": k.pw_shell,
                    "lage": "dabei" if drin else "ohne" if k.pw_name in entschieden else "offen", "quelle": drin[0] if drin else ""})
    return aus


def einer(name, zeilen=None):
    b = next((b for b in liste(zeilen) if b["name"] == name), None)
    if not b:
        konfig.raus(txt("Einen weiteren Benutzer namens {0} gibt es hier nicht.").format(name))
    return b


def ausschluss(datei):
    """Was im eigenen Home nicht gesichert wird, zum Beispiel ~/.cache, soll es bei den anderen auch nicht. Gilt nur für die, die über
    "dazu" kamen: Wer ein fremdes Home früher von Hand als Ordner eingetragen hat, bekäme sonst einen falschen Alarm."""
    zeilen = lesen()
    dazu = set(wert(zeilen, "WEITERE_BENUTZER").split())
    _, _, quellen = konfig.eintraege(list(zeilen), "QUELLEN")
    ich = quellen["home"][1].split("|")[0].rstrip("/") + "/" if "home" in quellen else ""
    with open(datei, encoding="utf-8", errors="surrogateescape") as f:
        text = f.read().rstrip("\n").split("\n")
    andere = [b["heim"] for b in liste(zeilen) if b["name"] in dazu and b["lage"] == "dabei"] if ich else []
    woertlich = lambda p: re.sub(r"([\\*?\[\]])", r"\\\1", p).replace("$", "$$")
    text += [woertlich(h) + "/" + z[len(ich):] for h in andere for z in text if z.startswith(ich)]
    sys.stdout.reconfigure(errors="surrogateescape")
    print("\n".join(text))


def heimordner(heim, art, vorgabe):
    """wie in gemeinsam.sh"""
    try:
        with open(heim + "/.config/user-dirs.dirs", encoding="utf-8", errors="replace") as f:
            t = [m[1] for m in (re.fullmatch(rf'XDG_{art}_DIR="\$HOME/([^"$`\\]+)"\s*', z) for z in f) if m]
    except OSError:
        t = []
    ort = os.path.realpath(os.path.join(heim, t[-1] if t else vorgabe))
    return ort if ort.startswith(heim + "/") else ""


def setzen(zeilen, name, wert_neu):
    neu = f'{name}="{wert_neu}"'
    for i, z in enumerate(zeilen):
        if z.startswith(name + "="):
            zeilen[i] = neu
            return
    while zeilen and not zeilen[-1]:
        zeilen.pop()
    zeilen += [neu, ""]


def aendern(was, name):
    zeilen = lesen()
    b = einer(name, zeilen)
    mit, ohne = (wert(zeilen, n).split() for n in ("WEITERE_BENUTZER", "OHNE_BENUTZER"))
    if was == "ohne":
        if b["lage"] == "dabei":
            konfig.raus(txt("{0} wird schon gesichert, als Quelle „{1}“. Zum Beenden diese Quelle bei den Platten abwählen und austragen.").format(name, b["quelle"]))
        ohne = [n for n in ohne if n != name] + [name]
        mit = [n for n in mit if n != name]
    else:
        if b["lage"] == "dabei":
            konfig.raus(txt("{0} wird schon gesichert, als Quelle „{1}“.").format(name, b["quelle"]))
        if re.search(r'["|$`\\\n]', b["heim"]):
            konfig.raus(txt("Diesen Ordner kann ich nicht als Quelle nehmen."))
        _, ende, quellen = konfig.eintraege(zeilen, "QUELLEN")
        _, innen = konfig.intern(zeilen)
        _, _, platten = konfig.eintraege(zeilen, "EXTERNE")
        ort, art = konfig.einhaengeort(b["heim"])
        if konfig.NETZ.fullmatch(art):
            konfig.raus(txt("Das ist ein Ordner aus dem Netz oder aus einer Cloud. Der lässt sich nicht als Quelle nehmen."))
        eigenes = quellen["home"][1].split("|")[0] if "home" in quellen else "/"
        if ort == konfig.einhaengeort(eigenes)[0]:
            ort = ""      # liegt da, wo auch das eigene Home liegt, und braucht deshalb keine eigene Prüfung
        belegt = {n.lower() for n in konfig.BELEGT | set(quellen) | set(platten) | ({innen[0]} if innen else set())}
        basis = re.sub(r"[^A-Za-z0-9]", "", name) or "benutzer"
        q, i = basis, 2
        while q.lower() in belegt:
            q, i = f"{basis}{i}", i + 1
        # von unten nach oben, sonst stimmen die Zeilennummern nicht mehr
        for p, (nr, w) in platten.items():
            uuid, _, wahl = w.partition("|")
            if "home" in wahl.split():
                zeilen[nr] = f'  "{p}|{uuid}|{wahl} {q}"'
        if innen and "home" in innen[2].split() and not (b["heim"] + "/").startswith(innen[1].rstrip("/") + "/"):
            zeilen[konfig.intern(zeilen)[0]] = f'INTERN="{innen[0]}|{innen[1]}|{innen[2]} {q}"'
        zeilen.insert(ende, f'  "{q}|{b["heim"]}|{ort}|5000|auto"')
        mit = [n for n in mit if n != name] + [name]
        ohne = [n for n in ohne if n != name]
        # Cloud: das Gleiche wie beim eigenen Home, also alles oder nur Dokumente, Bilder und Schreibtisch
        with open(os.path.join(KONF, "cloud.txt"), encoding="utf-8") as f:
            wolke = f.read().rstrip("\n").split("\n")
        neu = [b["heim"]] if eigenes in wolke else [heimordner(b["heim"], *a) for a in (("DOCUMENTS", "Dokumente"), ("PICTURES", "Bilder"), ("DESKTOP", "Schreibtisch"))]
        neu = [p for p in neu if p and os.path.isdir(p) and p not in wolke]
        if neu:
            einstellen.schreiben("cloud.txt", "\n".join(wolke + neu) + "\n")
    setzen(zeilen, "WEITERE_BENUTZER", " ".join(mit))
    setzen(zeilen, "OHNE_BENUTZER", " ".join(ohne))
    einstellen.schreiben("sicherung.conf", "\n".join(zeilen))
    if was == "dazu":
        print(txt("{0} wird ab der nächsten Sicherung mitgesichert, als Quelle „{1}“.").format(name, q))
    else:
        print(txt("{0} wird nicht mitgesichert.").format(name))


def main():
    was, rest = (sys.argv[1:] + [""])[0], sys.argv[2:]
    if was == "liste" and not rest:
        for b in liste():
            print(b["name"], b["lage"], b["quelle"] or "-", b["heim"], b["nummer"], b["shell"] or "/bin/sh", b["voll"], sep="\t")
    elif was == "offen" and not rest:
        print(*[b["name"] for b in liste() if b["lage"] == "offen"], sep="\n")
    elif was == "heim" and len(rest) == 1:
        print(einer(rest[0])["heim"])
    elif was == "ausschluss" and len(rest) == 1:
        ausschluss(rest[0])
    elif was in ("dazu", "ohne") and len(rest) == 1:
        einstellen.KONF = KONF
        aendern(was, rest[0])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
