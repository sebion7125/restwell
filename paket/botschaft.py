#!/usr/bin/env python3
"""Nimmt per Telegram höchstens drei Befehle an: „Bericht“, „Sichern“ (nur mit interner Platte) und „Cloud“.
Läuft als eigener, rechteloser Benutzer (datensicherung-telegram.service) und kommt weder an das
Archiv noch an das Passwort noch an deine Dateien. Er kann nur leere Dateien anlegen.
Darauf wartet systemd und startet den Bericht oder eine Sicherung. Text aus Telegram
wird nie ausgeführt oder weitergereicht. Auf andere Chats als deinen reagiert er nicht."""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from sprache import txt     # noqa: E402

API = os.environ.get("TELEGRAM_API", "https://api.telegram.org")
ORT = os.environ.get("RUNTIME_DIRECTORY", "/run/datensicherung-bot")
BEFEHLE = {"bericht": "bericht", txt("bericht"): "bericht"}       # das deutsche Wort geht immer
MENUE = {txt("bericht"): txt("Bericht erstellen und schicken")}
if os.environ.get("INTERN", "ja") == "ja":      # nur wenn eine interne Platte eingerichtet ist
    BEFEHLE.update({"sichern": "taeglich", "sicherung": "taeglich", txt("sichern"): "taeglich"})
    MENUE[txt("sichern")] = txt("Jetzt auf die interne Platte sichern")
if os.environ.get("CLOUD") == "ja":
    BEFEHLE["cloud"] = "cloud"
    MENUE["cloud"] = txt("Jetzt in die Cloud sichern")
HILFE = txt("Ich verstehe nur das:\n") + "\n".join(f"/{b}  {t}" for b, t in MENUE.items())
START = {"bericht": txt("Bericht kommt gleich."), "taeglich": txt("Sicherung auf die interne Platte gestartet."), "cloud": txt("Sicherung in die Cloud gestartet.")}
WOHIN = {"taeglich": txt("auf die interne Platte"), "cloud": txt("in die Cloud")}
LANG = 1800     # ab dieser Dauer meldet der Dienst das Ende selbst


def zugang():
    werte = {}
    with open(os.path.join(os.environ["CREDENTIALS_DIRECTORY"], "telegram"), encoding="ascii") as f:
        for z in f:
            k, _, w = z.strip().partition("=")
            werte[k] = w
    return werte["TELEGRAM_TOKEN"], int(werte["TELEGRAM_CHAT"])


class Bot:
    def __init__(self):
        self.token, self.chat = zugang()
        self.ab = 0
        self.wache = {}         # Auftrag -> [Laufkennung vorher, Zeitpunkt, schon gesehen, angehalten seit]

    def aufruf(self, was, warten=20, **werte):
        daten = urllib.parse.urlencode(werte).encode()
        with urllib.request.urlopen(f"{API}/bot{self.token}/{was}", daten, timeout=warten) as a:
            return json.load(a)["result"]

    def sagen(self, text):
        for pause in (3, 10, 0):
            try:
                self.aufruf("sendMessage", chat_id=self.chat, text=text)
                return
            except (OSError, ValueError, KeyError):
                time.sleep(pause)
        print(txt("Antwort ließ sich nicht schicken."), flush=True)

    @staticmethod
    def zustand(auftrag):
        aus = subprocess.run(["systemctl", "show", "-p", "ActiveState,Result,InvocationID,ExecMainStatus", f"sicherung-{auftrag}.service"],
                             capture_output=True, text=True, check=False).stdout
        d = dict(z.split("=", 1) for z in aus.splitlines() if "=" in z)
        return d.get("ActiveState", ""), d.get("Result", ""), d.get("InvocationID", ""), d.get("ExecMainStatus", "0")

    @staticmethod
    def andere():
        """Läuft gerade etwas, worauf die tägliche Sicherung lange warten müsste?"""
        aus = subprocess.run(["systemctl", "list-units", "--plain", "--no-legend", "--state=active,activating,deactivating",
                              "sicherung-extern@*.service", "sicherung-vorab.service"],
                             capture_output=True, text=True, check=False).stdout
        return bool(aus.strip())

    def befehl(self, text):
        wort = (text.split() or [""])[0].lstrip("/").split("@")[0].rstrip(".!").lower()
        auftrag = BEFEHLE.get(wort)
        if not auftrag:
            self.sagen(HILFE)
            return
        an, _, lauf, _ = self.zustand(auftrag)
        if auftrag in self.wache or an in ("active", "activating"):
            self.sagen(txt("Läuft schon."))
            return
        if auftrag == "taeglich" and self.andere():
            self.sagen(txt("Gerade läuft eine Sicherung auf eine externe Platte. Dabei wird auch auf die interne Platte gesichert."))
            return
        with open(os.path.join(ORT, auftrag), "w", encoding="ascii"):
            pass
        self.wache[auftrag] = [lauf, time.monotonic(), False, 0]
        print(txt("Auftrag per Telegram: {0}").format(auftrag), flush=True)
        self.sagen(START[auftrag])

    def nachsehen(self):
        for auftrag, w in list(self.wache.items()):
            an, ergebnis, lauf, code = self.zustand(auftrag)
            dauer = time.monotonic() - w[1]
            if not an:              # Zustand nicht abfragbar: lieber nichts behaupten
                del self.wache[auftrag]
                continue
            if an in ("active", "activating", "deactivating"):
                w[2], w[3] = True, 0
                continue
            if not w[2] and lauf in ("", w[0]):     # noch nicht losgelaufen
                if dauer > 60:
                    del self.wache[auftrag]
                    self.sagen(txt("Das ließ sich nicht starten. Bitte am Rechner nachsehen."))
                continue
            if auftrag == "cloud" and code == "130":    # angehalten; bei neuem Limit geht es gleich weiter
                w[3] = w[3] or time.monotonic()
                if time.monotonic() - w[3] < 30:
                    continue
            del self.wache[auftrag]
            if auftrag == "bericht":                # der Bericht kommt vom Dienst selbst
                if ergebnis != "success":
                    self.sagen(txt("⚠️ Der Bericht hat nicht geklappt. Bitte am Rechner nachsehen."))
            elif auftrag == "cloud" and code == "3":
                self.sagen(txt("Der Upload ist pausiert oder wartet auf Netzteil oder ein normales Netz. Fortsetzen geht nur am Rechner."))
            elif auftrag == "cloud" and code == "130":
                self.sagen(txt("Der Upload in die Cloud wurde angehalten."))
            elif ergebnis != "success":
                self.sagen(txt("⚠️ Die Sicherung {0} hat nicht geklappt oder wurde unterbrochen.").format(WOHIN[auftrag]))
            elif dauer < LANG:
                self.sagen(txt("✅ Sicherung {0} fertig.").format(WOHIN[auftrag]))

    def runde(self):
        """Nachrichten abholen. Bei Telegram gelten sie als erledigt, bevor hier etwas startet:
        So wird nach einem Absturz nichts doppelt ausgeführt."""
        # Kurz nach einem Start öfter nachsehen, bei stundenlangen Läufen seltener
        lange = min((3 if time.monotonic() - w[1] < 300 else 20 for w in self.wache.values()), default=50)
        neu = self.aufruf("getUpdates", lange + 20, offset=self.ab, timeout=lange, allowed_updates='["message"]')
        if not neu:
            return
        self.ab = max(n["update_id"] for n in neu) + 1
        self.aufruf("getUpdates", offset=self.ab, timeout=0, limit=1)
        texte = []
        for n in neu:
            m = n.get("message") or {}
            c = m.get("chat") or {}
            if c.get("type") == "private" and c.get("id") == self.chat and (m.get("from") or {}).get("id") == self.chat:
                t = str(m.get("text") or "").strip()
                if t not in texte:                  # war der Rechner aus, sammeln sich Wiederholungen
                    texte.append(t)
        for t in texte[-5:]:
            self.befehl(t)

    def los(self):
        gestoert = False
        menue = False
        while True:
            try:
                if not menue:                       # Vorschläge neben dem Eingabefeld
                    self.aufruf("setMyCommands", commands=json.dumps(
                        [{"command": b, "description": t} for b, t in MENUE.items()]))
                    menue = True
                self.runde()
                if gestoert:
                    print(txt("Telegram ist wieder erreichbar."), flush=True)
                gestoert, pause = False, 0
            except urllib.error.HTTPError as e:
                # 409: gerade wird der Bot neu eingerichtet. 401/404: Token gilt nicht mehr.
                pause = {409: 240, 401: 3600, 404: 3600}.get(e.code, 60)
                if not gestoert:
                    print(txt("Telegram antwortet mit Fehler {0}.").format(e.code), flush=True)
                gestoert = True
            except (OSError, ValueError, KeyError, TypeError):
                # Ohne Netz oder nach dem Standby. Die Meldung nie ausgeben: Sie könnte den Token enthalten.
                pause = 30
                if not gestoert:
                    print(txt("Telegram nicht erreichbar, ich versuche es weiter."), flush=True)
                gestoert = True
            self.nachsehen()
            ende = time.monotonic() + pause
            while time.monotonic() < ende:
                time.sleep(min(5, max(0, ende - time.monotonic())))
                if self.wache:
                    self.nachsehen()


if __name__ == "__main__":
    try:
        Bot().los()
    except (KeyError, ValueError):
        sys.exit(txt("Die Zugangsdaten für Telegram sind unvollständig."))
