#!/usr/bin/env python3
"""Weitere Benutzer dieses Rechners: erkennen und auf Wunsch mitsichern. Einer verwaltet die Sicherung, die anderen kommen als eigene Quelle dazu.
  benutzer.py liste               je Zeile, mit Tab getrennt: ANMELDENAME LAGE QUELLE HOME NUMMER SHELL VOLLER_NAME ZIELE
                                  LAGE: dabei, ziellos (Quelle angelegt, aber auf keinem Ziel), ohne (abgewählt) oder offen (noch nicht entschieden)
  benutzer.py liste streng        dasselbe für sammeln.sh: Fehler, wenn sich die Einstellungen nicht lesen lassen, und auch Benutzer, deren Home gerade fehlt
  benutzer.py offen               nur die Namen der noch nicht entschiedenen
  benutzer.py heim NAME           Home-Ordner, Fehler bei jedem, der kein weiterer Benutzer ist
  benutzer.py ausschluss DATEI    ausschluss.txt, ergänzt um dieselben Ordner in den Homes der anderen
  benutzer.py dazu NAME           (root) als Quelle eintragen, auf jedes Ziel, auf dem auch das eigene Home liegt
  benutzer.py ohne NAME           (root) nicht oder nicht mehr mitsichern, auch nicht in die Cloud, und nicht mehr daran erinnern
  benutzer.py pfad QUELLE         welcher Ordner zu dieser Quelle gehört
  benutzer.py abgleich ORDNER     (root) nach dem Austragen dieser Quelle: War es das Home eines anderen, auch aus der Auswahl für die Cloud nehmen
  benutzer.py hinweise            für den Wochenbericht: was bei den Benutzern nicht so ist, wie man es erwartet"""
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


def wolke_lesen():
    try:
        with open(os.path.join(KONF, "cloud.txt"), encoding="utf-8") as f:
            return f.read().rstrip("\n").split("\n")
    except OSError:
        return []


def unter(pfad, ordner):
    return (pfad.rstrip("/") + "/").startswith(ordner.rstrip("/") + "/")


def aus_cloud(heime):
    """Alles aus diesen Homes aus der Auswahl für die Cloud nehmen"""
    wolke = wolke_lesen()
    neu = [z for z in wolke if not any(unter(z, h) for h in heime)]
    if neu != wolke:
        einstellen.schreiben("cloud.txt", "\n".join(neu) + "\n")


def darueber(zeilen, heim):
    """Ein Ordner über diesem Home, der ganz in die Cloud geht, sonst leer"""
    return next((z for z in wolke_lesen() if z.startswith("/") and unter(heim, os.path.realpath(z)) and os.path.realpath(z) != heim), "") if wert(zeilen, "CLOUD_ARCHIV") else ""


def ziele(zeilen, heim, quelle):
    """Namen der Ziele, auf denen dieses Home wirklich landet, "cloud" für die Cloud"""
    _, _, platten = konfig.eintraege(list(zeilen), "EXTERNE")
    _, innen = konfig.intern(zeilen)
    aus = [innen[0]] if innen and quelle in innen[2].split() else []
    aus += [p for p, (_, w) in platten.items() if quelle in w.split("|")[-1].split()]
    if wert(zeilen, "CLOUD_ARCHIV") and any(z.startswith("/") and (unter(z, heim) or unter(heim, z)) for z in wolke_lesen()):
        aus.append("cloud")
    return aus


def liste(zeilen=None, streng=False):
    """[{name, voll, heim, nummer, shell, lage, quelle, ziele}] ohne den, der die Sicherung verwaltet"""
    try:
        zeilen = zeilen or lesen()
    except OSError:
        if streng:
            raise
        zeilen = []
    if streng and not wert(zeilen, "BENUTZER"):
        sys.exit("sicherung.conf: BENUTZER=")
    ich = wert(zeilen, "BENUTZER") or pwd.getpwuid(os.getuid()).pw_name
    _, _, quellen = konfig.eintraege(list(zeilen), "QUELLEN")
    pfade = [(n, w.split("|")[0]) for n, (_, w) in quellen.items()]
    entschieden = set((wert(zeilen, "WEITERE_BENUTZER") + " " + wert(zeilen, "OHNE_BENUTZER")).split())
    von, bis = bereich()
    aus = []
    for k in konten():
        heim = os.path.realpath(k.pw_dir)
        if k.pw_name == ich or not von <= k.pw_uid <= bis or not LOGIN.fullmatch(k.pw_name) or heim.count("/") < 2 \
                or os.path.basename(k.pw_shell) in ("nologin", "false") or not (streng or os.path.isdir(heim)):
            continue
        drin = max((q for q in pfade if (heim + "/").startswith(q[1].rstrip("/") + "/")), key=lambda q: len(q[1]), default=None)
        wohin = ziele(zeilen, heim, drin[0] if drin else "")
        aus.append({"name": k.pw_name, "voll": re.sub(r"[\t\n]", " ", k.pw_gecos.split(",")[0]), "heim": heim, "nummer": k.pw_uid, "shell": k.pw_shell,
                    "lage": "dabei" if wohin else "ziellos" if drin else "ohne" if k.pw_name in entschieden else "offen", "quelle": drin[0] if drin else "", "ziele": wohin})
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
    andere = [b["heim"] for b in liste(zeilen) if b["name"] in dazu and b["lage"] in ("dabei", "ziellos")] if ich else []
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
        if b["lage"] in ("dabei", "ziellos"):
            austragen(zeilen, b, name in mit)
        ohne = [n for n in ohne if n != name] + [name]
        mit = [n for n in mit if n != name]
    else:
        if b["quelle"]:
            konfig.raus(txt("{0} wird schon gesichert, als Quelle „{1}“.").format(name, b["quelle"]) if b["ziele"] else ohne_ziel(b))
        if re.search(r'["|$`\\\n]', b["heim"]):
            konfig.raus(txt("Diesen Ordner kann ich nicht als Quelle nehmen."))
        _, ende, quellen = konfig.eintraege(zeilen, "QUELLEN")
        _, innen = konfig.intern(zeilen)
        _, _, platten = konfig.eintraege(zeilen, "EXTERNE")
        ort, art = konfig.einhaengeort(b["heim"])
        if not ort or not art:
            konfig.raus(txt("Auf welchem Laufwerk dieser Ordner liegt, ließ sich nicht feststellen. Es wurde nichts geändert. Versuche es noch einmal."))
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
    setzen(zeilen, "WEITERE_BENUTZER", " ".join(mit))
    setzen(zeilen, "OHNE_BENUTZER", " ".join(ohne))
    einstellen.schreiben("sicherung.conf", "\n".join(zeilen))
    if was == "ohne":
        print(txt("{0} wird nicht mitgesichert.").format(name) + (" " + txt("Was schon gesichert ist, bleibt in den Archiven.") if b["ziele"] else ""))
        return
    # Cloud: nur, was auch vom eigenen Home dorthin geht, also alles oder die entsprechenden Ordner. Sonst nichts
    wolke = wolke_lesen()
    neu = [b["heim"]] if eigenes in wolke else [heimordner(b["heim"], *a) for a in (("DOCUMENTS", "Dokumente"), ("PICTURES", "Bilder"), ("DESKTOP", "Schreibtisch"))
                                                if (heimordner(os.path.realpath(eigenes), *a) or "-") in {os.path.realpath(z) for z in wolke if z.startswith("/")}]
    neu = [p for p in neu if p and os.path.isdir(p) and p not in wolke]
    if neu:
        einstellen.schreiben("cloud.txt", "\n".join(wolke + neu) + "\n")
    b = einer(name)
    if not b["ziele"]:
        print(ohne_ziel(b))
        return
    print(txt("{0} wird ab der nächsten Sicherung mitgesichert, als Quelle „{1}“. Ziele: {2}.").format(name, q, zielnamen(b)))
    if wert(zeilen, "CLOUD_ARCHIV") and "cloud" not in b["ziele"]:
        print(txt("In die Cloud kommt davon nichts, weil auch von deinem Home keiner dieser Ordner dorthin geht. Ändern kannst du das in den Einstellungen unter „Cloud“."))


def zielnamen(b):
    return ", ".join(txt("Cloud") if z == "cloud" else z for z in b["ziele"])


def ohne_ziel(b):
    return txt("Achtung: {0} ist eingetragen, wird aber noch nirgends gesichert. Wähle bei einer Platte die Quelle „{1}“ aus.").format(b["name"], b["quelle"])


def austragen(zeilen, b, selbst_dazu):
    """Überall weg: von den Platten, aus den Quellen und aus der Auswahl für die Cloud. Vorhandene Stände bleiben in den Archiven"""
    q = b["quelle"]
    _, _, quellen = konfig.eintraege(zeilen, "QUELLEN")
    # Eine von Hand angelegte Quelle kann mehr enthalten als dieses Home, zum Beispiel ganz /home
    if not selbst_dazu or q and quellen[q][1].split("|")[0].rstrip("/") != b["heim"]:
        konfig.raus(txt("{0} wird über einen Ordner gesichert, den du selbst ausgewählt hast (Quelle „{1}“). Wähle ihn bei den Platten und unter „Cloud“ ab.").format(b["name"], q or txt("Cloud")))
    # Ein Ordner darüber, zum Beispiel ganz /home, nähme ihn weiter mit
    _, _, platten = konfig.eintraege(zeilen, "EXTERNE")
    _, innen = konfig.intern(zeilen)
    benutzt = " ".join([w.split("|")[-1] for _, w in platten.values()] + ([innen[2]] if innen else [])).split()
    for n, (_, w) in quellen.items():
        p = w.split("|")[0]
        if n != q and n in benutzt and unter(b["heim"], p):
            konfig.raus(txt("{0} würde weiter gesichert, weil der ganze Ordner „{1}“ auf eine Platte geht (Quelle „{2}“). Wähle zuerst diese Quelle bei den Platten ab. Es wurde nichts geändert.")
                        .format(b["name"], p, n))
    drueber = darueber(zeilen, b["heim"])
    if drueber:
        konfig.raus(txt("{0} würde weiter gesichert, weil der ganze Ordner „{1}“ in die Cloud geht. Nimm ihn zuerst in den Einstellungen unter „Cloud“ heraus und wähle dort die Ordner einzeln. "
                        "Es wurde nichts geändert.").format(b["name"], drueber))
    if q:
        innen_nr, innen = konfig.intern(zeilen)
        for p, w in [(p, w.split("|")[-1]) for p, (_, w) in platten.items()] + ([(innen[0], innen[2])] if innen else []):
            if w.split() == [q]:
                konfig.raus(txt("Auf der Platte {0} liegt sonst nichts. Wähle dort zuerst etwas anderes aus oder trage sie aus.").format(p))
        for p, (nr, w) in platten.items():
            uuid, _, wahl = w.partition("|")
            if q in wahl.split():
                zeilen[nr] = f'  "{p}|{uuid}|{" ".join(x for x in wahl.split() if x != q)}"'
        if innen and q in innen[2].split():
            zeilen[innen_nr] = f'INTERN="{innen[0]}|{innen[1]}|{" ".join(x for x in innen[2].split() if x != q)}"'
        del zeilen[konfig.eintraege(zeilen, "QUELLEN")[2][q][0]]
    aus_cloud([b["heim"]])      # zuerst: Bricht danach etwas ab, geht wenigstens nichts mehr hoch


def pfad(quelle):
    _, _, quellen = konfig.eintraege(lesen(), "QUELLEN")
    print(quellen[quelle][1].split("|")[0] if quelle in quellen else "")


def abgleich(ordner):
    zeilen = lesen()
    dazu = set(wert(zeilen, "WEITERE_BENUTZER").split())
    for b in liste():
        if b["name"] in dazu and b["heim"] == ordner.rstrip("/"):
            aus_cloud([b["heim"]])
            if darueber(zeilen, b["heim"]):
                print(txt("Achtung: Dateien von {0} gehen weiter in die Cloud, weil dort der ganze Ordner „{1}“ ausgewählt ist. Ändern kannst du das in den Einstellungen unter „Cloud“.")
                      .format(b["name"], darueber(zeilen, b["heim"])))


def hinweise():
    zeilen, wolke = lesen(), wolke_lesen()
    _, _, quellen = konfig.eintraege(list(zeilen), "QUELLEN")
    eigenes = quellen["home"][1].split("|")[0] if "home" in quellen else ""
    dazu = set(wert(zeilen, "WEITERE_BENUTZER").split())
    for b in liste(zeilen):
        if b["lage"] == "ziellos":
            print(b["name"], ohne_ziel(b), sep="\t")
        elif b["name"] in dazu and not b["quelle"] and "cloud" in b["ziele"]:
            print(b["name"], txt("Dateien von {0} gehen in die Cloud, auf die Platten aber nicht mehr. Ist das nicht gewollt, nimm sie in den Einstellungen unter „Cloud“ heraus.").format(b["name"]), sep="\t")
        # Bis Testversion 30 kamen ihre Dokumente, Bilder und der Schreibtisch auch dann in die Cloud, wenn das eigene Home dort gar nicht war
        elif eigenes and b["name"] in dazu and "cloud" in b["ziele"] and not any(z.startswith("/") and (unter(z, eigenes) or unter(eigenes, z)) for z in wolke):
            print(b["name"], txt("Dateien von {0} gehen in die Cloud, deine eigenen nicht. Ist das nicht gewollt, nimm sie in den Einstellungen unter „Cloud“ heraus.").format(b["name"]), sep="\t")


def main():
    was, rest = (sys.argv[1:] + [""])[0], sys.argv[2:]
    if was == "liste" and rest in ([], ["streng"]):
        for b in liste(streng=bool(rest)):
            print(b["name"], b["lage"], b["quelle"] or "-", b["heim"], b["nummer"], b["shell"] or "/bin/sh", b["voll"], " ".join(b["ziele"]) or "-", sep="\t")
    elif was == "offen" and not rest:
        print(*[b["name"] for b in liste() if b["lage"] == "offen"], sep="\n")
    elif was == "heim" and len(rest) == 1:
        print(einer(rest[0])["heim"])
    elif was == "ausschluss" and len(rest) == 1:
        ausschluss(rest[0])
    elif was == "hinweise" and not rest:
        hinweise()
    elif was == "pfad" and len(rest) == 1:
        pfad(rest[0])
    elif was == "abgleich" and len(rest) == 1:
        einstellen.KONF = KONF
        abgleich(rest[0])
    elif was in ("dazu", "ohne") and len(rest) == 1:
        einstellen.KONF = KONF
        aendern(was, rest[0])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
