#!/usr/bin/env python3
"""Übernimmt Einstellungen aus der Oberfläche. Läuft als root (über sicherung-verwalten, also
mit deinem Passwort) und liest von stdin ein JSON-Objekt mit den geänderten Teilen:
  {"conf": {NAME: WERT}, "grenzen": {QUELLE: ZAHL}, "listen": {DATEI: TEXT}, "zeitplan": {NAME: WERT}, "zugang": {NAME: WERT}}
Jeder Wert wird streng geprüft. Ist einer falsch, wird gar nichts geändert."""
import grp
import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import konfig  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from sprache import txt     # noqa: E402

KONF = os.environ.get("SICHERUNG_TESTKONF", "/etc/sicherung") if os.getuid() else "/etc/sicherung"
UHR = r"([01]\d|2[0-3]):[0-5]\d"
JANEIN = r"ja|nein"
ZAHL = r"[1-9]\d{0,6}"
CONF = {
    "CLOUD_ARCHIV": r"|sftp:storagebox:[\w./-]+|s3:https://[\w.:/-]+|b2:[\w.-]+:[\w./-]*|rclone:[\w.][\w. -]*:[\w./ -]+",
    "CLOUD_LIMIT": r"0|" + ZAHL, "CLOUD_LIMIT_ZWEI": r"|0|" + ZAHL, "CLOUD_ZWEI_VON": UHR, "CLOUD_ZWEI_BIS": UHR,
    "CLOUD_CONTAINER": JANEIN, "ERINNERN_TAGE": r"[1-9]\d{0,2}",
    "AUFRAEUMEN_TAGE": r"[1-9]\d{0,2}", "BEHALTEN_TAEGLICH": r"\(--keep-daily [1-9]\d{0,3} --keep-monthly ([1-9]\d{0,3}|unlimited)\)",
    "CLOUD_AKKU": JANEIN, "CLOUD_GETAKTET": JANEIN, "EXTERN_FRAGEN": JANEIN, "EXTERN_ABSCHALTEN": JANEIN,
    "CLOUD_BEHALTEN": r"\(\)|\(--keep-(daily|weekly|monthly) [1-9]\d{0,3}( --keep-(daily|weekly|monthly|yearly) ([1-9]\d{0,3}|unlimited))*\)",
    "GRENZE_KAPUTT": ZAHL}
IN_ANFUEHRUNG = {"CLOUD_ARCHIV", "CLOUD_CONTAINER", "CLOUD_LIMIT_ZWEI", "CLOUD_ZWEI_VON", "CLOUD_ZWEI_BIS",
                 "CLOUD_AKKU", "CLOUD_GETAKTET", "EXTERN_FRAGEN", "EXTERN_ABSCHALTEN"}
ZEITPLAN = {"TAEGLICH": JANEIN, "ZEIT": UHR, "WECKEN": JANEIN, "CLOUD": JANEIN, "CLOUDZEIT": UHR, "BERICHT": JANEIN,
            "BERICHTSTAG": "Mon|Tue|Wed|Thu|Fri|Sat|Sun", "BERICHTSZEIT": UHR, "BOT": JANEIN}
LISTEN = {"ausschluss.txt", "trotzdem-sichern.txt", "container.txt", "cloud.txt", "system-ausnahmen.txt"}
ZUGANG = {"AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "B2_ACCOUNT_ID", "B2_ACCOUNT_KEY"}


def raus(text):
    sys.exit(txt("Nichts geändert: ") + text)


def pruefen(teil, erlaubt):
    if not isinstance(teil, dict):
        raus(txt("unerwartete Daten"))
    for k, w in teil.items():
        if k not in erlaubt or not isinstance(w, str) or not re.fullmatch(erlaubt[k], w, re.A):
            raus(txt("ungültiger Wert für {0}").format(k))


def lesen(name):
    with open(os.path.join(KONF, name), encoding="utf-8") as f:
        return f.read()


def schreiben(name, text, modus=0o644, gruppe=0, sichern=True):
    """Erst daneben schreiben, dann umbenennen: nie eine halbe Datei, nie kurz lesbare Geheimnisse."""
    ziel = os.path.join(KONF, name)
    fd = os.open(ziel + ".neu", os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    if os.getuid() == 0:
        os.chown(ziel + ".neu", 0, gruppe)
    os.chmod(ziel + ".neu", modus)
    if sichern and os.path.exists(ziel):
        shutil.copy2(ziel, ziel + ".bak")
    os.replace(ziel + ".neu", ziel)


def main():
    try:
        neu = json.loads(sys.stdin.read(2_000_000))
    except ValueError:
        raus(txt("unlesbare Daten"))
    if not isinstance(neu, dict) or not set(neu) <= {"conf", "grenzen", "listen", "zeitplan", "zugang"}:
        raus(txt("unerwartete Daten"))
    pruefen(neu.get("conf", {}), CONF)
    pruefen(neu.get("zeitplan", {}), ZEITPLAN)
    pruefen(neu.get("zugang", {}), dict.fromkeys(ZUGANG, r"[A-Za-z0-9+/=_.-]{1,200}"))
    grenzen = neu.get("grenzen", {})
    if not isinstance(grenzen, dict) or not all(isinstance(w, str) and re.fullmatch(ZAHL, w, re.A) for w in grenzen.values()):
        raus(txt("ungültige Alarmgrenze"))
    listen = neu.get("listen", {})
    if not isinstance(listen, dict) or not set(listen) <= LISTEN \
            or not all(isinstance(t, str) and len(t) < 500_000 and "\0" not in t for t in listen.values()):
        raus(txt("ungültige Liste"))

    if neu.get("conf") or grenzen:
        zeilen = lesen("sicherung.conf").split("\n")
        for k, w in grenzen.items():
            konfig.grenze_setzen(zeilen, k, w)
        for k, w in neu.get("conf", {}).items():
            wert = f'"{w}"' if k in IN_ANFUEHRUNG else w
            for i, z in enumerate(zeilen):
                m = re.fullmatch(rf'{k}=("[^"]*"|\([^)]*\)|[^\s#]*)(\s*#.*)?\s*', z)
                if m:
                    zeilen[i] = f"{k}={wert}{m[2] or ''}"
                    break
            else:
                zeilen.append(f"{k}={wert}")
        text = "\n".join(zeilen)
        if subprocess.run(["bash", "-n"], input=text, text=True, check=False, stderr=subprocess.DEVNULL).returncode:
            raus(txt("sicherung.conf wäre fehlerhaft"))
        schreiben("sicherung.conf", text)
    for name, text in listen.items():
        schreiben(name, text.rstrip("\n") + "\n")
    if neu.get("zeitplan"):
        werte = dict(z.split("=", 1) for z in lesen("zeitplan").split("\n") if "=" in z)
        werte.update(neu["zeitplan"])
        schreiben("zeitplan", "".join(f"{k}={werte[k]}\n" for k in ZEITPLAN if k in werte), sichern=False)
    if neu.get("zugang"):
        zeilen = [z for z in lesen("cloud.env").split("\n") if z.split("=")[0] not in neu["zugang"]]
        while zeilen and not zeilen[-1]:
            zeilen.pop()
        zeilen += [f"{k}={w}" for k, w in neu["zugang"].items()]
        schreiben("cloud.env", "\n".join(zeilen) + "\n", 0o640, grp.getgrnam("sicherung").gr_gid, sichern=False)


if __name__ == "__main__":
    main()
