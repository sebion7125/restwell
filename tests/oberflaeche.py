#!/usr/bin/env python3
"""Öffnet die Oberfläche unsichtbar, mit einer Attrappe statt sicherung.sh, und geht den Assistenten durch.
Braucht PyQt6. Aufruf: tests/oberflaeche.py [ORDNER FÜR BILDER]"""
import datetime as dt
import faulthandler
import json
import os
import shutil
import sys
import tempfile
import time

HIER = os.path.dirname(os.path.abspath(__file__))
PAKET = os.path.join(os.path.dirname(HIER), "paket")
sys.dont_write_bytecode = True
sys.path[:0] = [PAKET]
einrichtung_finger = "SHA256:XqONwb1S0zuj5A1CDxpOSuD2hnAArV1A3wKY7Z3sdgM"      # so meldet sich eine Storage Box
BILDER = sys.argv[1] if len(sys.argv) > 1 else ""
T = tempfile.mkdtemp()
U = tempfile.mkdtemp()      # Homes anderer Benutzer
os.makedirs(U + "/anna")
os.makedirs(U + "/paul")
os.makedirs(T + "/konf")
os.makedirs(T + "/anzeige")
os.makedirs(T + "/bin")
os.environ.setdefault("RESTWELL_SPRACHE", "de")       # verglichen werden deutsche Texte, für Bilder geht auch en
with open(T + "/passwd", "w", encoding="utf-8") as f_passwd:
    f_passwd.write(f"test:x:1000:1000::{T}:/bin/bash\nanna:x:1001:1001:Anna Muster:{U}/anna:/bin/bash\npaul:x:1002:1002::{U}/paul:/bin/bash\n")
os.environ.update(RESTWELL_TESTPASSWD=T + "/passwd", HOME=T, SICHERUNG_SKRIPT=T + "/bin/sicherung.sh", SICHERUNG_ANZEIGE=T + "/anzeige", SICHERUNG_KONF=T + "/konf",
                  XDG_CONFIG_HOME=T + "/config", QT_QPA_PLATFORM="offscreen", QT_LOGGING_RULES="*.debug=false", PATH=T + "/bin:" + os.environ["PATH"])
for name, inhalt in (("sicherung.sh", f"""case "$1 ${{2:-}}" in "status cloud") cat {T}/cloud.json ;; "status ") cat {T}/status.json ;;
  sftp-finger*) case "$2" in *aus*) echo "antwortet nicht"; exit 1 ;; u1.*) echo "{einrichtung_finger}" ;; *) echo "SHA256:{'B' * 43}" ;; esac ;;
  deinstallieren-hinweise*) echo "Hinweis zum Test" ;; deinstallieren*) echo "$2 $(cat)" > {T}/entfernt; echo "es laeuft noch etwas" >&2; exit 1 ;;
  update-suchen*) echo "» Schritt 2 von 3" >&2; cat {T}/update.json ;; assistent*|einstellen*) cat > {T}/plan.json; echo fertig ;; esac"""),
                     ("rclone", 'printf "[%s]\\ntype = drive\\n" "$3"')):
    with open(f"{T}/bin/{name}", "w", encoding="utf-8") as f:
        f.write("#!/bin/bash\n" + inhalt + "\n")
    os.chmod(f"{T}/bin/{name}", 0o755)
for name in ("sicherung.conf", "ausschluss.txt", "cloud.txt", "container.txt", "trotzdem-sichern.txt", "system-ausnahmen.txt"):
    with open(f"{PAKET}/{name}", encoding="utf-8") as f, open(f"{T}/konf/{name}", "w", encoding="utf-8") as g:
        g.write(f.read().replace("~HOME~", T).replace("~BENUTZER~", "test"))
with open(T + "/konf/zeitplan", "w", encoding="utf-8") as f:
    f.write("TAEGLICH=ja\nZEIT=05:00\nWECKEN=nein\nCLOUD=nein\nCLOUDZEIT=05:10\nBERICHT=nein\nBERICHTSTAG=Sun\nBERICHTSZEIT=18:00\n")

try:
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication
except ImportError:
    shutil.rmtree(T)
    shutil.rmtree(U)
    print("übersprungen, PyQt6 fehlt")
    sys.exit(0)
import einrichtung  # noqa: E402
import oberflaeche  # noqa: E402

app = QApplication(sys.argv[:1])
JETZT = dt.datetime.now().isoformat()
BASIS = {"erreichbar": True, "eingerichtet": True, "quellen": {}, "platz": "", "externe": [], "erinnern_tage": 14,
         "moeglich": [["home", T]], "intern": None, "alarm": "", "system": JETZT, "telegram": False, "zugang": [], "passwort": True}
KLEIN = {"name": "klein", "partuuid": "abc-1", "quellen": ["home"], "angesteckt": False, "zuletzt": JETZT, "platz": [2000, 1000]}
WOLKE = {"erreichbar": True, "eingerichtet": True, "quellen": {"cloud": JETZT}, "platz": ""}
KEINE = {"erreichbar": True, "eingerichtet": False, "quellen": {}, "platz": ""}
fehler = []


def pruefe(was, gut):
    if not gut:
        fehler.append(was)


def bild(fenster, name):
    if BILDER:
        fenster.grab().save(os.path.join(BILDER, name + ".png"))


def fenster(name, status, cloud):
    for datei, d in (("status", status), ("cloud", cloud)):
        with open(f"{T}/{datei}.json", "w", encoding="utf-8") as g:
            json.dump(d, g)
    f = oberflaeche.Fenster()
    for uhr_ in f.ueber.findChildren(oberflaeche.QTimer):      # Dauert der Test unter Last länger als eine Minute, platzte die regelmäßige Abfrage sonst in nachgestellte Antworten
        if uhr_.interval() >= 60000:
            uhr_.stop()
    f.ueber.gefragt = True
    f.show()
    for _ in range(100):
        QTest.qWait(50)
        if f.ueber.h_status and f.ueber.cloud_status:
            break
    f.ueber.fortschritt()
    QTest.qWait(50)
    bild(f, name)
    pruefe(f"{name}: Einstellungen gelten schon nach dem Laden als geändert: {f.einst.aenderungen()}", not f.einst.geaendert())
    return f


# Nur Home, externe Platte und Cloud: keine Karte für eine interne Platte, der Grund fürs Warten steht da
with open(T + "/anzeige/cloud-wartet", "w", encoding="utf-8") as g:
    g.write("Akkubetrieb")
f = fenster("laptop", {**BASIS, "externe": [KLEIN]}, WOLKE)
pruefe("laptop: Karte ohne interne Platte", f.ueber.h.isHidden() and not f.ueber.intern_k.isHidden())
pruefe("laptop: Grund fürs Warten", "Akkubetrieb" in f.ueber.cloud.lage.text())
pruefe("laptop: Zurückholen bietet eine interne Platte an", f.zurueck.ziel.findData("h") < 0 and f.zurueck.ziel.findData("klein") >= 0)
os.unlink(T + "/anzeige/cloud-wartet")

# Interne Platte da, Zustand noch von Fassung 18
alt = {**BASIS, "moeglich": [["home", T], ["D", "/mnt/D-Daten"], ["H", "/mnt/H-Backups"]], "quellen": {"home": JETZT, "D": JETZT}, "externe": [KLEIN]}
f = fenster("fassung-18", {k: w for k, w in alt.items() if k not in ("intern", "passwort")}, WOLKE)
pruefe("fassung-18: Karte fehlt", not f.ueber.h.isHidden() and f.ueber.h.farbe == oberflaeche.GRUEN)
pruefe("fassung-18: Assistent drängt sich auf", f.ueber.erst.isHidden())

# Einstellungen
f = fenster("intern", {**alt, "intern": {"name": "h", "art": "ort", "wo": "/", "quellen": ["home", "D"]}}, WOLKE)
for i in range(f.einst.nav.count()):
    f.tabs.setCurrentWidget(f.einst)
    f.einst.nav.setCurrentRow(i)
    QTest.qWait(30)
    bild(f, f"einstellungen-{i}")
f.einst.grenzen["home"].setValue(1234)
f.einst.akku.setChecked(False)
f.einst.wolke_weg.setChecked(True)
pruefe(f"einstellungen: {f.einst.aenderungen()}", f.einst.aenderungen() == {
    "conf": {"CLOUD_AKKU": "nein", "CLOUD_BEHALTEN": "(--keep-daily 90 --keep-monthly unlimited)"}, "grenzen": {"home": "1234"}})

# Andere Benutzer: Übersicht in den Einstellungen, und Zurückgeben an sie
def beschriftet(w):
    return [k.text() for k in w.findChildren(QPushButton)]


from PyQt6.QtWidgets import QLabel, QPushButton  # noqa: E402
halt = f.einst.benutzer_ort.itemAt(0).widget()
pruefe(f"Weitere Benutzer: {beschriftet(halt)}", "Anna Muster" in halt.findChildren(QLabel)[0].text() and beschriftet(halt) == ["Mitsichern", "Nicht mitsichern"])
gerufen, echt = [], oberflaeche.skript
oberflaeche.skript = lambda e, *a: gerufen.append(a) or oberflaeche.Befehl(e, "/bin/true")
f.einst.laden()
f.einst.benutzer_setzen("benutzer-neu", "anna")
pruefe(f"Mitsichern ruft {gerufen}", gerufen == [("benutzer-neu", "anna")])
QTest.qWait(200)
oberflaeche.skript = echt

# Ganzen Rechner zurückholen: dieselbe Liste wie im Terminal, und ohne passendes Ziel geht nichts los
ID = {x: x * 64 for x in "abc"}


def rechner_teil(art, name, stand, gewaehlt, passt="gleich"):
    return {"art": art, "name": name, "quelle": "x", "pfade": [name or T], "stand": ID[stand], "zeit": 1767258000, "passt": passt, "halb": False, "bytes": 2 * 10**9, "dateien": 5, "gewaehlt": gewaehlt}


rliste = {"staende": [{"id": ID["a"], "zeit": 1767258000, "rechner": "x", "halb": False}, {"id": ID["b"], "zeit": 1767000000, "rechner": "x", "halb": True}], "stand": ID["a"], "zeit": 1767258000, "rechner": "x",
          "cloud": False, "halb": False, "neuer": 0, "luecke": False, "fehlt": [{"pfad": "/mnt/x/Filme", "teilweise": False}],
          "teile": [rechner_teil("home", "", "a", True), rechner_teil("ordner", "/mnt/x/Fotos", "b", True), rechner_teil("ordner", "/mnt/y/Musik", "c", False, "neuer")]}
rantwort = {"liste": {"liste": rliste}, "ziel": {"ziel": {"frei": 10**9, "reserve": 0, "gleich": True}}, "holen": {"fertig": {"ort": T, "wie": "ganz", "gespeichert": True, "teile": []}}}
with open(T + "/bin/gegenstelle", "w", encoding="utf-8") as g:      # antwortet wie rechner.py und schreibt die Fragen mit
    g.write(f"""#!{sys.executable}
import json, sys
for z in sys.stdin:
    with open({T + "/fragen"!r}, "a") as f: f.write(z)
    a = json.loads(z)
    if a["was"] == "holen": print(json.dumps({{"fortschritt": 40, "teil": 0, "pruefen": False}}), flush=True)
    with open({T + "/antwort.json"!r}) as f: print(json.dumps(json.load(f)[a["was"]]), flush=True)
""")
os.chmod(T + "/bin/gegenstelle", 0o755)


def rantworten():
    with open(T + "/antwort.json", "w", encoding="utf-8") as h:
        json.dump(rantwort, h)


def rfragen():
    with open(T + "/fragen", encoding="utf-8") as h:
        return [json.loads(z) for z in h]


def warten(f_):
    for _ in range(200):
        if f_():
            return
        QTest.qWait(20)


rantworten()
oberflaeche.skript = lambda e, *a: oberflaeche.Befehl(e, T + "/bin/gegenstelle") if a[0] == "rechner-sitzung" else gerufen.append(a)
ordnerwahl, oeffnen = oberflaeche.QFileDialog.getExistingDirectory, oberflaeche.QDesktopServices.openUrl
oberflaeche.QFileDialog.getExistingDirectory = staticmethod(lambda *a: T)
geoeffnet = []
oberflaeche.QDesktopServices.openUrl = staticmethod(geoeffnet.append)
r = oberflaeche.GanzerRechner(f.zurueck, "intern")
r.show()
warten(lambda: r.liste)
pruefe("Ganzer Rechner: Liste mit Vorauswahl, Fehlendes dabei", [bool(t["gewaehlt"]) for t in r.gewaehlt()] == [True, True] and r.baum.topLevelItemCount() == 4 and r.stand.count() == 2)
pruefe("Ganzer Rechner: ohne Ziel geht nichts", not r.los.isEnabled())
r.waehlen.click()
warten(lambda: r.danach is None)
pruefe(f"Ganzer Rechner: zu wenig Platz: {r.ort.text()}", not r.los.isEnabled() and "reicht nicht" in r.ort.text())
rantwort["ziel"]["ziel"]["frei"] = 10**12
rantworten()
r.waehlen.click()
warten(lambda: r.danach is None)
r.baum.topLevelItem(1).setCheckState(0, oberflaeche.Qt.CheckState.Unchecked)
QTest.qWait(50)
bild(r, "ganzer-rechner")
pruefe(f"Ganzer Rechner: bereit, mit Hinweis auf dasselbe Laufwerk: {r.ort.text()}", r.los.isEnabled() and "demselben Laufwerk" in r.ort.text())
r.los.click()
warten(lambda: r.danach is None)
letzte = rfragen()[-1]
pruefe(f"Ganzer Rechner: Auftrag {letzte}", (letzte["was"], letzte["wohin"], [t["stand"] for t in letzte["teile"]]) == ("holen", os.path.realpath(T), [ID["a"]]))
pruefe(f"Ganzer Rechner: fertig: {r.kopf.text()}", "Alles ist da" in r.kopf.text() and len(geoeffnet) == 1 and not r.los.isEnabled())
r.close()
rantwort["liste"] = {"fehler": "Das ging nicht"}
rantworten()
gewarnt, warnung = [], oberflaeche.QMessageBox.warning
oberflaeche.QMessageBox.warning = staticmethod(lambda *a: gewarnt.append(a[2]))
r = oberflaeche.GanzerRechner(f.zurueck, "intern")
r.show()
warten(lambda: gewarnt)
pruefe(f"Ganzer Rechner: Fehler wird gezeigt: {gewarnt}", gewarnt == ["Das ging nicht"] and not r.los.isEnabled())
r.close()
oberflaeche.QMessageBox.warning = staticmethod(warnung)
oberflaeche.QFileDialog.getExistingDirectory, oberflaeche.QDesktopServices.openUrl = staticmethod(ordnerwahl), staticmethod(oeffnen)
oberflaeche.skript = echt

# Einstellungen zurückdrehen: Nichts ist vorher angekreuzt, Daten werden angekündigt, der Plan ist gültig
import zurueckdrehen  # noqa: E402
stand = {"id": "a" * 64, "time": JETZT + "+01:00", "hostname": "x", "tags": ["home"]}
grup = zurueckdrehen.gruppen([(".config/kwinrc", 1000), (".config/katerc", 500), (".config/vlc/vlcrc", 900), (".mozilla/firefox/x", 5_000_000), ("Dokumente/a", 1)], [(".config/kwinrulesrc", 1)])
d = oberflaeche.Zurueckdrehen(f.zurueck, grup, stand, "b" * 64, "klein")
d.show()
QTest.qWait(50)
pruefe("Zurückdrehen: nichts angekreuzt", not d.los.isEnabled() and d.gewaehlt() == ([], []))
for e, art, was in d.eintraege:
    if art in ("fest", "daten") or was == "netz":
        e.setCheckState(0, oberflaeche.Qt.CheckState.Checked)
QTest.qWait(50)
bild(d, "zurueckdrehen")
pruefe("Zurückdrehen: Warnung bei Daten", "Firefox" in d.warnung.text() and d.los.isEnabled())
p = zurueckdrehen.plan_pruefen(json.dumps(zurueckdrehen.plan_machen(*d.gewaehlt(), d.stand, d.zeit, d.sysstand)))
pruefe(f"Zurückdrehen: Plan {p}", (p["pfade"], p["weg"], p["system"]) == ([".config/kwinrc", ".mozilla"], [".config/kwinrulesrc"], ["netz"]))


# Fehlt etwas in der Sicherung, entscheidet der Benutzer. Vorgabe ist Abbrechen, gemischt wird nur auf ausdrücklichen Wunsch
faulthandler.dump_traceback_later(100, exit=True)      # Geht ein Fenster auf, das niemand schließt, soll der Test zeigen, wo, statt zu hängen


def druecken(wahl, name=""):
    """Im nächsten Fenster vom Typ Liste den Knopf mit dieser Beschriftung drücken, leer = schließen. Hinterlässt dessen Texte in gesehen"""
    def tun():
        # Ein gerade beantwortetes Fenster kann noch kurz da sein, das ist nicht gemeint
        k = next((w for w in oberflaeche.QApplication.topLevelWidgets() if isinstance(w, oberflaeche.Liste) and w.isVisible() and not w.property("beantwortet")), None)
        if not k:
            return oberflaeche.QTimer.singleShot(20, tun)
        k.setProperty("beantwortet", True)
        gesehen[:] = [w.text() for w in k.findChildren(oberflaeche.QLabel)] + [i.text(0) for b in k.findChildren(oberflaeche.QTreeWidget) for i in (b.topLevelItem(n) for n in range(b.topLevelItemCount()))]
        vorgabe[:] = [b.text() for b in k.findChildren(oberflaeche.QPushButton) if b.isDefault()]
        if name:
            bild(k, name)
        next(b for b in k.findChildren(oberflaeche.QPushButton) if b.text().startswith(wahl)).click() if wahl else k.reject()
    oberflaeche.QTimer.singleShot(20, tun)


gesehen, vorgabe = [], []
for n in ("kwinrc", "kwinrulesrc", "plasmarc"):
    os.makedirs(T + "/.config", exist_ok=True)
    with open(f"{T}/.config/{n}", "w", encoding="utf-8") as g:
        g.write("x")
os.makedirs(T + "/.mozilla", exist_ok=True)
with open(T + "/.mozilla/geheim", "w", encoding="utf-8") as g:
    g.write("x")
d.damals, d.listen = {".config", ".config/kwinrc", ".mozilla", ".mozilla/firefox"}, {"ausschluss.txt": ["*/geheim"], "container.txt": [], "system-ausnahmen.txt": []}
for knopf, soll in (("", None), ("Auf dem heutigen Stand", ("behalten", [".mozilla/geheim"])), ("Genau wie gesichert", ("exakt", []))):
    druecken(knopf, "zurueckdrehen-fehlt" if not knopf else "")
    ist = d.modus()
    pruefe(f"Was fehlt, {knopf or 'geschlossen'}: {ist}", ist == soll and vorgabe == ["Abbrechen"] and {".mozilla/geheim", ".config/kwinrulesrc"} <= set(gesehen))
d.listen["ausschluss.txt"] = []
druecken("Weiter")
pruefe("Nur Neueres: wird gezeigt, ohne Frage nach einer Mischung", d.modus() == ("exakt", []) and not any("Mischung" in x for x in gesehen))
d.listen["ausschluss.txt"] = ["*/geheim"]
os.link(T + "/.config/kwinrc", T + "/zweiter-name")
druecken("", "hardlinks")
pruefe("Hardlinks: Warnung mit Namen", d.modus() is None and any("Hardlinks" in x for x in gesehen) and ".config/kwinrc" in gesehen)
os.unlink(T + "/zweiter-name")
d.close()

# Vor dem Rückgängigmachen: warnen, Dateien nennen, Sicherung anbieten
zurueckdrehen.ABLAGE = T + "/ablage"
os.makedirs(T + "/ablage/inhalt")
EINTRAEGE = [{"nr": n, "benutzer": "test", "namen": [name], "stand": "10.12.2026 05:00", "pfade": [pfad], "groesse": 5_000_000, "lage": "angewendet", "angelegt": n, "wechsel": [{"id": f"2026-12-{n}_100000", "zeit": n, "arten": ["home"]}]}
             for n, name, pfad in ((20, "KDE Plasma", ".config/kwinrc"), (21, "Firefox", ".mozilla"), (22, "KDE Plasma", ".config/kwinrc"))]
with open(T + "/ablage/schritte.json", "w", encoding="utf-8") as g:
    json.dump({"naechste": 23, "liste": EINTRAEGE}, g)
with open(T + "/ablage/lage.json", "w", encoding="utf-8") as g:
    json.dump({"lage": "eingespielt", "grund": "", "namen": ["KDE Plasma"], "stand": "10.12.2026 05:00", "richtung": "vor", "zeit": 1}, g)
with open(T + "/ablage/inhalt/2026-12-22_100000.json", "w", encoding="utf-8") as g:
    json.dump({"inhalt": {".config/kwinrc": {"": ["d", 420, 0, 0, 1, 1, 0, 99, "", {}]}}, "hardlinks": [".config/kwinrulesrc"]}, g)
echt, gerufen = oberflaeche.skript, []


class Antwort:
    """Statt skript(): merkt sich den Aufruf und antwortet sofort"""
    def __init__(self, rc=0, aus=""):
        self.rc, self.aus = rc, aus

    def __call__(self, eltern, *a, **k):
        gerufen.append(a)
        return type("S", (), {"fertig": type("F", (), {"connect": staticmethod(lambda f: f(self.rc, self.aus, ""))})})


ja = oberflaeche.QMessageBox.information
oberflaeche.QMessageBox.information = lambda *a: None
oberflaeche.skript = Antwort()
f.zurueck.lage_zeigen()
pruefe("Knöpfe für Rückgängig und Ablage", not f.zurueck.zurueck_weg.isHidden() and not f.zurueck.ablage.isHidden() and f.zurueck.letztes["nr"] == 22 and f.zurueck.nochmal.isHidden())
druecken("", "rueckgaengig")
f.zurueck.zurueck_aendern()
pruefe(f"Rückgängig: Warnung, Datei, Vorgabe Abbrechen, sonst nichts: {gerufen}", any("Datenverlust" in x for x in gesehen) and any("Hardlinks" in x for x in gesehen) and {".config/kwinrc", ".config/kwinrulesrc"} <= set(gesehen) and vorgabe == ["Abbrechen"] and not gerufen)
druecken("Ohne Sicherung")
f.zurueck.zurueck_aendern()
pruefe(f"Rückgängig ohne Sicherung: {gerufen}", gerufen == [("zurueckdrehen-wechseln", "22", "")])
gerufen.clear()
druecken("Zuerst sichern")
oberflaeche.QTimer.singleShot(300, lambda: druecken(""))
f.zurueck.zurueck_aendern()
pruefe(f"Zuerst sichern, danach noch einmal gefragt: {gerufen}", [a[0] for a in gerufen] == ["zurueckdrehen-sichern", "zurueckdrehen-nachsehen"])
# Nicht alles gesichert: abbrechen heißt abbrechen, erst „Trotzdem weiter“ führt zur Frage nach dem Wechsel
for danach_, fragt in (("Abbrechen", False), ("Trotzdem weiter", True)):
    gerufen.clear()
    oberflaeche.skript = Antwort(0, json.dumps(["Nicht alles gesichert", "Text dazu", False]))
    fragen_, gefragt = oberflaeche.wechsel_fragen, []
    druecken("Zuerst sichern")
    oberflaeche.QTimer.singleShot(300, lambda w=danach_: druecken(w))
    oberflaeche.wechsel_fragen = lambda *a, **k: gefragt.append(1) or True
    fragen_(f.zurueck, f.zurueck.letztes, lambda: None)
    oberflaeche.wechsel_fragen = fragen_
    pruefe(f"Rückgängig, nicht alles gesichert, dann {danach_}: {gefragt}", bool(gefragt) == fragt and [a[0] for a in gerufen] == ["zurueckdrehen-sichern", "zurueckdrehen-nachsehen"] and vorgabe == ["Abbrechen"])
gerufen.clear()
oberflaeche.skript = Antwort(4, 'summe\n["/etc/cups/printers.conf", "geändert"]\n["/etc/cups/ppd", "hardlink"]\n')
druecken("Ohne Sicherung")
oberflaeche.QTimer.singleShot(300, lambda: druecken(""))
f.zurueck.zurueck_aendern()
pruefe(f"Geändertes am Systemteil wird genannt: {gesehen}", {"/etc/cups/printers.conf", "/etc/cups/ppd"} <= set(gesehen) and any("Hardlinks" in x for x in gesehen) and len(gerufen) == 1)
# Vor dem ersten Zurückdrehen wird ebenfalls eine Sicherung angeboten. „Gesichert“ steht nur da, wenn es stimmt
gerufen.clear()
gesagt = []
oberflaeche.QMessageBox.information = lambda *a: gesagt.append(a[1])
mit = ["zurueckdrehen-sichern", "zurueckdrehen-nachsehen"]
for wahl_, gut_, danach_, soll in (("Zuerst sichern", True, None, [*mit, "zurueckdrehen-holen"]), ("Zuerst sichern", False, "", mit), ("Zuerst sichern", False, "Abbrechen", mit),
                                   ("Zuerst sichern", False, "Trotzdem weiter", [*mit, "zurueckdrehen-holen"]), ("Ohne Sicherung", True, None, ["zurueckdrehen-holen"]), ("Abbrechen", True, None, [])):
    d = oberflaeche.Zurueckdrehen(f.zurueck, [{"id": "prog:x", "name": "X", "art": "einstellungen", "pfade": [".config/gibtsnicht"], "weg": [], "bleibt": [], "groesse": 1}],
                                  {"id": "c" * 64, "time": "2026-12-10T05:00:00Z", "hostname": "x", "tags": ["home"]}, "", "cloud", False, [".config/gibtsnicht"], {"ausschluss.txt": [], "container.txt": []})
    d.eintraege[0][0].setCheckState(0, oberflaeche.Qt.CheckState.Checked)
    oberflaeche.skript = Antwort(0, json.dumps(["Gesichert" if gut_ else "Nicht alles gesichert", "Text dazu", gut_]))
    gerufen.clear()
    gesagt.clear()
    druecken(wahl_)
    if danach_ is not None:      # Nicht alles gesichert: erst fragen, Vorgabe ist Abbrechen
        oberflaeche.QTimer.singleShot(300, lambda w=danach_: druecken(w))
    d.holen()
    pruefe(f"Vor dem Zurückdrehen, {wahl_}, gesichert {gut_}, dann {danach_}: {[a[0] for a in gerufen]} {gesagt[:1]}", [a[0] for a in gerufen] == soll and vorgabe == ["Abbrechen"]
           and (wahl_ != "Zuerst sichern" or (gesagt[0] == "Gesichert" if gut_ else "Text dazu" in gesehen)))
    d.close()
# Kam nach dem Sichern noch etwas zur Auswahl dazu, ist das nicht gesichert: noch einmal anbieten
for dazu, soll in ((False, [*mit, "zurueckdrehen-holen"]), (True, mit)):
    e_ = [{"id": f"prog:{n}", "name": n, "art": "einstellungen", "pfade": [f".config/{n}"], "weg": [], "bleibt": [], "groesse": 1} for n in ("gibtsnicht", "auchnicht")]
    d = oberflaeche.Zurueckdrehen(f.zurueck, e_, {"id": "c" * 64, "time": "2026-12-10T05:00:00Z", "hostname": "x", "tags": ["home"]}, "", "cloud", False, [".config/gibtsnicht", ".config/auchnicht"],
                                  {"ausschluss.txt": [], "container.txt": []})
    d.eintraege[0][0].setCheckState(0, oberflaeche.Qt.CheckState.Checked)
    oberflaeche.skript = Antwort(0, json.dumps(["Gesichert", "Text", True]))
    if dazu:
        oberflaeche.QMessageBox.information = lambda *a, d=d: d.eintraege[1][0].setCheckState(0, oberflaeche.Qt.CheckState.Checked)
    gerufen.clear()
    druecken("Zuerst sichern")
    if dazu:
        oberflaeche.QTimer.singleShot(300, lambda: druecken("Abbrechen"))
    d.holen()
    pruefe(f"Auswahl nach dem Sichern erweitert {dazu}: {[a[0] for a in gerufen]}", [a[0] for a in gerufen] == soll)
    d.close()
oberflaeche.QMessageBox.information = lambda *a: None
gerufen.clear()
d = oberflaeche.Zurueckdrehen(f.zurueck, grup, {"id": "c" * 64, "time": "2026-12-10T05:00:00Z", "hostname": "x", "tags": ["home"]}, "d" * 64, "cloud")
oberflaeche.skript = Antwort(4, "Achtung: Hardlinks\n    /etc/cups/ppd\n")
druecken("")
d.holen_lassen({"x": 1})
pruefe(f"Hardlink am Systemteil vor dem Holen: genannt, abgebrochen: {gesehen}", any("/etc/cups/ppd" in x for x in gesehen) and vorgabe == ["Abbrechen"] and len(gerufen) == 1)
# Gruppen, die sich nicht herstellen lassen: nur mit Zustimmung weiter, und die gilt genau dafür
for rc_, frage_ in ((5, "fremde_gruppen"), (4, "hardlinks")):
    gerufen.clear()
    plaene = []

    def nacheinander(eltern, *a, rc_=rc_, **k):
        plaene.append(json.loads(k["eingabe"]))
        return Antwort(rc_ if len(plaene) == 1 else 1, "    .config/kate/x\n")(eltern, *a)
    oberflaeche.skript = nacheinander
    warnen, oberflaeche.QMessageBox.warning = oberflaeche.QMessageBox.warning, lambda *a: None
    druecken("Weiter")
    d.holen_lassen({"x": 1})
    oberflaeche.QMessageBox.warning = warnen
    pruefe(f"Rückfrage {rc_}: {plaene}", plaene == [{"x": 1}, {"x": 1, frage_: True}] and vorgabe == ["Abbrechen"])
pruefe("Nicht ausgewählte Laufwerke stehen in der Übersicht", "/daten/x" in oberflaeche.nicht_dabei({"nicht_dabei": ["/daten/x"]}) and oberflaeche.nicht_dabei({}) == "")
d.close()
d = oberflaeche.Ablage(f.zurueck)
d.show()
ist = {}
for n in range(3):
    d.liste.setCurrentItem(d.liste.topLevelItem(n))
    ist[str(d.gewaehlt()["nr"])] = d.tausch.isEnabled()
pruefe(f"Ablage: Nur der ältere Schritt an denselben Einstellungen ist gesperrt: {ist}", ist == {"22": True, "21": True, "20": False} and "an der Reihe" in d.warum.text())
bild(d, "ablage")
gerufen.clear()
oberflaeche.skript = Antwort(4, 'summe\n[".config/kwinrc", "geändert"]\n')
druecken("")
d.loeschen_lassen(EINTRAEGE[0], "")
pruefe(f"Löschen: Einmaliges wird genannt, abgebrochen: {gesehen}", ".config/kwinrc" in gesehen and any("Datenverlust" in x for x in gesehen) and len(gerufen) == 1)
d.close()
# Gescheitert: noch einmal oder verwerfen. Reparatur: beide Wege, kein Rückgängig
for lage, mehr, knoepfe in (("gescheitert", {"nochmal": True}, ("Noch einmal versuchen", "Verwerfen")), ("reparatur", {}, ("Reparieren ...", ""))):
    with open(T + "/ablage/lage.json", "w", encoding="utf-8") as g:
        json.dump({"lage": lage, "grund": "", "namen": ["KDE Plasma"], "stand": "10.12.2026 05:00", "richtung": "vor", "zeit": 1, **mehr}, g)
    f.zurueck.lage_zeigen()
    ist = tuple("" if k.isHidden() else k.text() for k in (f.zurueck.nochmal, f.zurueck.zurueck_weg))
    pruefe(f"Knöpfe bei {lage}: {ist}", ist == knoepfe)
    gerufen.clear()
    oberflaeche.skript = Antwort()
    if lage == "reparatur":      # sonst kommt kein Fenster, und der Klick träfe ein späteres
        druecken("Geschützte Kopie")
    f.zurueck.nochmal_versuchen()
    pruefe(f"{lage}: {gerufen}", gerufen == [("zurueckdrehen-nochmal",) if lage == "gescheitert" else ("zurueckdrehen-reparatur", "kopie")])
# Halb Fertiges von einer älteren Fassung: Der Benutzer bestätigt, dass alles in Ordnung ist, oder bricht ab
with open(T + "/ablage/lage.json", "w", encoding="utf-8") as g:
    json.dump({"lage": "uebernommen", "grund": "", "namen": ["Kate"], "stand": "10.12.2026 05:00", "richtung": "vor", "zeit": 1}, g)
with open(T + "/ablage/unklar", "w", encoding="utf-8") as g:
    g.write("{}")
f.zurueck.lage_zeigen()
pruefe("Unklarer Zustand: ein Knopf zum Bestätigen, kein Rückgängig", f.zurueck.nochmal.text() == "Einstellungen sind in Ordnung ..." and not f.zurueck.nochmal.isHidden() and f.zurueck.zurueck_weg.isHidden())
for knopf, soll_ruf in (("", []), ("Ja, alles", [("zurueckdrehen-inordnung", f.zurueck.gelesen)])):
    gerufen.clear()
    druecken(knopf)
    f.zurueck.nochmal_versuchen()
    pruefe("Die gelesene Meldung geht mit", len(f.zurueck.gelesen) == 16)
    pruefe(f"Bestätigen, Knopf {knopf!r}: {gerufen}", gerufen == soll_ruf)
os.unlink(T + "/ablage/unklar")
oberflaeche.skript, oberflaeche.QMessageBox.information = echt, ja

# Der Empfänger meldet "bereit", erst dann wird geladen. Ohne das (Passwort abgebrochen) wird gar nichts angefordert
import io  # noqa: E402
for name, inhalt, soll_rc, soll_auftrag in (("gut", f"echo bereit; cat > {U}/bekommen", 0, True), ("abbruch", "echo nein >&2; exit 126", 1, False)):
    with open(f"{T}/bin/{name}", "w", encoding="utf-8") as g:
        g.write("#!/bin/bash\n" + inhalt + "\n")
    os.chmod(f"{T}/bin/{name}", 0o755)
    antworten = []

    class Halter:
        geholt = type("S", (), {"emit": staticmethod(lambda n: None)})
        antwort = type("S", (), {"emit": staticmethod(lambda *a: antworten.append(a))})
        p = type("P", (), {"stdin": io.BytesIO(), "stdout": io.BytesIO(b"A 5\nhalloE 1\n0")})
        _block = oberflaeche.Sitzung._block
    h = Halter()
    oberflaeche.Sitzung._einer(h, ["tar", "x", "/y"], None, ([f"{T}/bin/{name}"], None, None))
    pruefe(f"Zurückgeben, {name}: {antworten}", antworten[0][1] == soll_rc and bool(h.p.stdin.getvalue()) == soll_auftrag)
with open(U + "/bekommen", encoding="utf-8") as g:
    pruefe("Zurückgeben: Inhalt", g.read() == "hallo")

# Assistent
PLATTEN = [
    {"pfad": "/dev/sdb", "name": "USB-Platte", "groesse": 2e12, "serie": "SERIE1", "usb": True, "system": False, "benutzt": False, "leer": True, "art": "",
     "teile": [{"pfad": "/dev/sdb1", "groesse": 2e12, "art": "", "name": "", "partuuid": "u-1", "orte": []}]},
    {"pfad": "/dev/nvme1n1", "name": "Zweite Platte", "groesse": 1e12, "serie": "SERIE2", "usb": False, "system": False, "benutzt": False, "leer": False, "art": "",
     "teile": [{"pfad": "/dev/nvme1n1p1", "groesse": 1e12, "art": "ext4", "name": "daten", "partuuid": "u-2", "orte": []}]},
    {"pfad": "/dev/nvme0n1", "name": "System", "groesse": 1e12, "serie": "SERIE3", "usb": False, "system": True, "benutzt": True, "leer": False, "art": "", "teile": []}]
einrichtung.plan_werkzeug.platten = lambda: PLATTEN

# Warum eine Platte nicht so benutzbar ist, wie sie ist, wird gesagt und nie als Auswahl angeboten
warum = einrichtung.plan_werkzeug.warum_nicht
for art, teil, wort in (("", "ReiserFS", "nicht unterstützt"), ("", "crypto_LUKS", "LUKS"), ("exfat", None, "ohne Partition"), ("", None, "VeraCrypt"),
                        ("", "ntfs", ""), ("", "vfat", ""), ("", "", "")):
    grund = warum({"art": art, "teile": [] if teil is None else [{"art": teil, "partuuid": "u", "groesse": 2e12}]})
    assert (wort in grund) if wort else grund == "", (art, teil, grund)
einrichtung.plan_werkzeug.hat_akku = lambda: True
einrichtung.plan_werkzeug.eigene_laufwerke = lambda: []
einrichtung.plan_werkzeug.rclone_zugaenge = lambda: [("gdrive", "drive")]
f = fenster("neu", {**BASIS, "passwort": False}, KEINE)
pruefe("neu: Hinweis auf den Assistenten fehlt", not f.ueber.erst.isHidden())
a = einrichtung.Assistent(f, f.ueber.h_status)
a.hat_passwort = False
a.show()


def weiter():
    QTest.qWait(50)
    bild(a, f"assistent-{a.currentId()}")
    pruefe(f"Assistent, Seite {a.currentId()}: {a.currentPage().fehlt()}", a.currentPage().isComplete())
    a.next()


a.s_was.dazu("/mnt")
pruefe("andere Benutzer: keiner ist vorher angekreuzt", list(a.s_was.benutzer) == ["anna", "paul"] and not any(h.isChecked() for h in a.s_was.benutzer.values()))
a.s_was.benutzer["anna"].setChecked(True)
weiter()
for h in a.s_wohin.haken.values():
    h.setChecked(True)
weiter()
wahl = a.s_extern.wahl
pruefe("extern bietet interne Platten an", not any("Zweite" in wahl.liste.item(i).text() or "System" in wahl.liste.item(i).text() for i in range(wahl.liste.count())))
wahl.liste.setCurrentRow(1)
pruefe("formatieren ohne Bestätigung", not a.currentPage().isComplete())
pruefe("Warnung vor Platten ohne Dateisystem", "VeraCrypt" in wahl.hinweis.text())
wahl.sicher.setText("LÖSCHEN")
weiter()
pruefe("die gerade gewählte Platte wird noch einmal zum Löschen angeboten",
       not any("SERIE1" in a.s_intern.wahl.liste.item(i).text() for i in range(a.s_intern.wahl.liste.count())))
a.s_intern.wahl.liste.setCurrentRow(0)
weiter()
weiter()
weiter()
a.s_passwort.vorschlagen()
wort = a.s_passwort.eins.text()
pruefe("Vorschlag", len(wort.split(".")) == 6 and a.s_passwort.gross.text() == wort and not a.s_passwort.isComplete())
QTest.qWait(50)
bild(a, "assistent-passwort")
a.s_passwort.zwei.setText(wort[:3])
pruefe("beim Abtippen noch zu sehen", a.s_passwort.gross.isHidden())
blatt = einrichtung.pw.blatt_html("a<b", a.ziele())
pruefe("Notfallblatt", "a&lt;b" in blatt and "Externe Platte" in blatt and "Google Drive" in blatt)
gedruckt = []
oberflaeche.blatt_drucken = lambda eltern, wort, ziele: gedruckt.append((wort, ziele))
oberflaeche.skript, alt = (lambda e, *a: oberflaeche.Befehl(e, "/bin/echo", "eingerichtet " + a[0])), oberflaeche.skript
f.einst.notfallblatt()
for _ in range(40):
    QTest.qWait(50)
    if gedruckt:
        break
oberflaeche.skript = alt
pruefe(f"Notfallblatt mit eingerichtetem Passwort: {gedruckt}", gedruckt and gedruckt[0][0] == "eingerichtet passwort-zeigen")
a.s_passwort.eins.setText("nur ein Test")
a.s_passwort.zwei.setText("nur ein Test")
pruefe("Passwort nicht notiert", not a.s_passwort.isComplete())
a.s_passwort.notiert.setChecked(True)
weiter()
QTest.qWait(50)
bild(a, "assistent-los")
a.s_los.los()
for _ in range(100):
    QTest.qWait(50)
    if a.eingerichtet:
        break
bild(a, "assistent-fertig")
with open(T + "/plan.json", encoding="utf-8") as g:
    plan = json.load(g)
soll = {"quellen": [{"name": "mnt", "pfad": "/mnt"}], "passwort": "nur ein Test",
        "extern": {"art": "neu", "name": "extern", "wo": "SERIE1", "quellen": ["home", "mnt"]},
        "intern": {"art": "setzen", "name": "intern", "wo": plan["intern"]["wo"], "quellen": ["home", "mnt"]},
        "rclone": {"name": "gdrive", "text": "[gdrive]\ntype = drive\n"},
        "einstellen": {"conf": {"CLOUD_ARCHIV": "rclone:gdrive:restic-archiv", "CLOUD_GETAKTET": "nein", "CLOUD_AKKU": "nein"},
                       "zeitplan": {"TAEGLICH": "ja", "ZEIT": "12:00", "WECKEN": "nein", "CLOUD": "ja", "CLOUDZEIT": "12:10"}, "listen": {}},
        "benutzer": ["anna"], "ohne_benutzer": ["paul"]}
pruefe(f"Plan: {plan}", plan == soll and plan["intern"]["wo"] == "u-2")


# Zugang über SFTP: Hetzner wird erkannt, bei allen anderen muss der Fingerabdruck bestätigt werden
def frage_server(z):
    z.pruefen()
    for _ in range(60):
        QTest.qWait(50)
        if z.knopf.isEnabled():
            break


c = a.s_cloud
c.anbieter.setCurrentIndex(1)
z = c.sftp
pruefe("Hetzner ohne Benutzer", "u123456" in c.fehlt())
z.benutzer.setText("u1")
pruefe(f"Adresse der Storage Box: {z.host.text()}", z.host.text() == "u1.your-storagebox.de" and z.port.value() == 23)
pruefe("Hetzner ungeprüft", "Server prüfen" in c.fehlt())
frage_server(z)
pruefe(f"echte Storage Box: {z.stand.text()} {c.fehlt()}", "✅" in z.stand.text() and not c.fehlt() and z.stimmt.isHidden())
z.passwort.setText("geheim'$x")
p = a.plan()
pruefe(f"Plan Hetzner: {p}", "rclone" not in p and p["einstellen"]["conf"]["CLOUD_ARCHIV"] == "sftp:storagebox:restic-archiv" and p["sftp"] == {
    "host": "u1.your-storagebox.de", "benutzer": "u1", "port": "23", "finger": einrichtung_finger, "passwort": "geheim'$x"})
pruefe("Notfallblatt mit Storage Box", any("u1@u1.your-storagebox.de" in t for t in a.ziele()) and not any("geheim" in t for t in a.ziele()))
pruefe("Zusammenfassung", any("Hetzner" in t for t in a.zusammenfassung()) and not any("geheim" in t for t in a.zusammenfassung()))
bild(a, "assistent-hetzner")
z.benutzer.setText("u2")
pruefe("geänderte Adresse gilt noch als geprüft", "Server prüfen" in c.fehlt())
frage_server(z)
pruefe("falsche Storage Box ohne Warnung", "NICHT" in z.stand.text() and "bestätigen" in c.fehlt())
c.anbieter.setCurrentIndex(2)
pruefe("eigener Server übernimmt Adresse von Hetzner", z.host.text() == "" and z.port.value() == 22)
z.host.setText("aus.example")
frage_server(z)
pruefe(f"nicht erreichbar: {z.stand.text()}", "❌" in z.stand.text() and c.fehlt())
z.host.setText("nas.example")
frage_server(z)
pruefe("fremder Fingerabdruck ungefragt übernommen", "bestätigen" in c.fehlt())
z.stimmt.setChecked(True)
pruefe(f"eigener Server: {c.fehlt()}", not c.fehlt())
d = einrichtung.SftpDialog(f, ["wer", "nas.example", "2222"])
pruefe("bisheriger Zugang nicht vorbelegt", d.zugang._wer() == ("nas.example", "wer", "2222") and d.art.currentIndex() == 1)

for d, name in ((einrichtung.SftpDialog(f, []), "sftp"), (einrichtung.InternNeu(f, [["home", T]], set(), set()), "intern-neu"), (einrichtung.RcloneZugang(f), "google")):
    d.show()
    QTest.qWait(50)
    bild(d, name)
# Legt der Dienst den Cloud-Zustand erst nach dem Lauf ab, wird er von selbst neu gelesen, sonst nicht
gelesen = []
f.ueber.laden, f.ueber.cloud_laden = (lambda: gelesen.append("lokal")), (lambda: gelesen.append("cloud"))
f.ueber.neuer_zustand()
gelesen.clear()
f.ueber.neuer_zustand()
pruefe("Zustand ohne Anlass neu gelesen", not gelesen)
with open(T + "/anzeige/status-cloud.json", "a", encoding="utf-8") as g:
    g.write(" ")
os.utime(T + "/anzeige/status-cloud.json", (1, 1))
f.ueber.neuer_zustand()
f.ueber.neuer_zustand()
pruefe(f"neuer Cloud-Zustand nicht gelesen: {gelesen}", gelesen == ["cloud"])
# Cloud nicht erreichbar: von selbst wieder nachsehen, dreimal nach 10, dann alle 30 Sekunden, und sagen, wann
u_, uhr, rufe = f.ueber, [1000.0], []
echt_skript, echte_uhr = oberflaeche.skript, oberflaeche.time.monotonic
oberflaeche.time.monotonic = lambda: uhr[0]


def nachsehen_mit(rc):
    def ruf(eltern, *a, **k):
        if a[0] != "status":
            rufe.append((a, uhr[0]))
        aus = json.dumps(danach[0]) if a[0] == "status" else ""
        return type("S", (), {"fertig": type("F", (), {"connect": staticmethod(lambda g: g(rc, aus, ""))})})
    return ruf


weg = {"erreichbar": False, "eingerichtet": True, "grund": "verbindung", "quellen": {}, "platz": ""}
danach = [weg]
oberflaeche.skript = nachsehen_mit(3)
u_._cloud_geladen(0, json.dumps(weg), "")
pruefe(f"Cloud weg, nächste Prüfung: {u_.cloud.text.text()}", "antwortet nicht" in u_.cloud.text.text() and "Nächste Prüfung in 10 Sekunden, um " in u_.cloud.text.text())
for _ in range(125):
    uhr[0] += 1
    u_.cloud_warten()
abstand = [round(b - a) for a, b in zip([1000.0] + [t for _, t in rufe], [t for _, t in rufe])]
pruefe(f"Takt beim Nachsehen: {rufe} {abstand}", abstand == [10, 10, 10, 30, 30, 30] and {a[0] for a, _ in rufe} == {"cloud-nachsehen"})
pruefe(f"Jedes vierte Mal auch ohne DNS den Speicher selbst fragen: {rufe}", [a[1:] for a, _ in rufe] == [("kurz",)] * 3 + [()] + [("kurz",)] * 2)
pruefe(f"Kein Internet wird gesagt: {u_.cloud.text.text()}", "Internetverbindung ließ sich nicht bestätigen" in u_.cloud.text.text())
u_._cloud_geladen(0, json.dumps({**weg, "erreichbar": True, "quellen": {"cloud": "2026-12-31T05:00:00"}}), "")
rufe.clear()
uhr[0] += 100
u_.cloud_warten()
pruefe(f"Wieder erreichbar: kein Nachsehen mehr {rufe}", not rufe and u_.cloud.urteil.text() != "Nicht erreichbar" and u_.cloud_versuche == 0)
u_._cloud_geladen(0, json.dumps({**weg, "grund": "passwort"}), "")
uhr[0] += 60
u_.cloud_warten()
pruefe(f"Falsches Passwort: nicht dauernd nachsehen {rufe}", not rufe and "anderes Passwort" in u_.cloud.text.text() and "14 Minuten" in u_.cloud.text.text())
# Erst der neue Grund bestimmt, wann wieder nachgesehen wird: Aus dem falschen Passwort wird eine kurze Störung
danach[0] = weg
oberflaeche.skript = nachsehen_mit(1)
uhr[0] += 900
u_.cloud_warten()
pruefe(f"Neuer Grund, neuer Takt: {u_.cloud.text.text()}", len(rufe) == 1 and "Nächste Prüfung in 10 Sekunden" in u_.cloud.text.text())
u_._cloud_geladen(0, json.dumps({**weg, "erreichbar": True, "grund": "liste", "quellen": {"cloud": time.strftime("%Y-%m-%dT%H:%M:%S")}}), "")
pruefe(f"Einzelne Stände unlesbar: {u_.cloud.urteil.text()} {u_.cloud.text.text()}", u_.cloud.urteil.text() == "Nicht ganz lesbar" and "nicht ganz lesen" in u_.cloud.text.text())
u_._cloud_geladen(0, json.dumps(weg), "")
oberflaeche.skript = lambda *a, **k: type("S", (), {"fertig": type("F", (), {"connect": staticmethod(lambda g: None)})})
uhr[0] += 900
u_.cloud_warten()
u_.cloud_warten()
pruefe(f"Während des Nachsehens: {u_.cloud.text.text()}", "sieht gerade nach" in u_.cloud.text.text())
u_.cloud_prueft = False
oberflaeche.skript, oberflaeche.time.monotonic = echt_skript, echte_uhr
# Wird die interne Platte ein- oder ausgehängt, wird der Zustand sofort neu gelesen
gelesen.clear()
merk, f.ueber.intern = f.ueber.intern, {"name": "h", "art": "ort", "wo": "/", "quellen": ["home"]}
f.ueber.intern_lage = None
f.ueber.lagen()
f.ueber.lagen()
pruefe("ohne Wechsel neu gelesen", not gelesen)
f.ueber.intern["wo"] = T
f.ueber.lagen()
pruefe(f"Wechsel der internen Platte nicht gelesen: {gelesen}", gelesen == ["lokal"])
f.ueber.intern = merk
# Nur die zuletzt abgeschaltete Platte steckt vermutlich noch, bis wieder eine zu sehen war
with open(T + "/anzeige/extern-aus", "w", encoding="utf-8") as g:
    g.write("klein\n")
pruefe("zuletzt abgeschaltete Platte nicht erkannt", oberflaeche.zuletzt_drin(0)[0] == "klein")
pruefe("nach dem nächsten Anstecken noch genannt", oberflaeche.zuletzt_drin(oberflaeche.time.time() + 1)[0] is None)
os.utime(T + "/anzeige/extern-aus", (1, 1))
pruefe("nach einem Neustart noch genannt", oberflaeche.zuletzt_drin(0)[0] is None)
os.remove(T + "/anzeige/extern-aus")
pruefe("ohne Vermerk etwas genannt", oberflaeche.zuletzt_drin(0)[0] is None)
# Eine zweite Platte, die schon vorher steckte, ändert daran nichts, eine neue schon
echt, f.ueber.externe = oberflaeche.lage, {n: oberflaeche.Karte(n) for n in ("klein", "gross")}
for n, k in f.ueber.externe.items():
    k.partuuid = n
stecken = {"klein", "gross"}
oberflaeche.lage = lambda p, orte: ("#888", "steckt" if p in stecken else "weg", p in stecken)
f.ueber.lagen()
stecken.remove("klein")
with open(T + "/anzeige/extern-aus", "w", encoding="utf-8") as g:
    g.write("klein\n")
spaeter = oberflaeche.time.time() + 5
os.utime(T + "/anzeige/extern-aus", (spaeter, spaeter))
f.ueber.lagen()
pruefe("Hinweis fehlt, wenn eine zweite Platte steckt", "steckt vermutlich noch" in f.ueber.externe["klein"].lage.text())
stecken.remove("gross")
f.ueber.lagen()
pruefe("Hinweis fehlt, wenn die zweite weg ist", "steckt vermutlich noch" in f.ueber.externe["klein"].lage.text())
os.utime(T + "/anzeige/extern-aus", (spaeter - 6, spaeter - 6))
stecken.add("gross")
f.ueber.lagen()
pruefe("Hinweis bleibt nach dem Wechsel stehen", "weg" in f.ueber.externe["klein"].lage.text())
os.remove(T + "/anzeige/extern-aus")
oberflaeche.lage, f.ueber.externe = echt, {}
# Ein neuer Alarm und seine Entwarnung sind sofort zu sehen, nicht erst nach einer Minute
gelesen.clear()
with open(T + "/anzeige/alarm", "w", encoding="utf-8") as g:
    g.write("H: viel verschwunden")
f.ueber.neuer_zustand()
os.remove(T + "/anzeige/alarm")
f.ueber.neuer_zustand()
pruefe(f"Alarm nicht sofort gelesen: {gelesen}", gelesen == ["lokal", "lokal"])
# Unvollständiges ist gelb und nennt beide Zeiten, veraltet bleibt rot
alt = (dt.datetime.now() - dt.timedelta(days=9)).isoformat()
for halb, soll in (({}, "Veraltet"), ({"home": JETZT}, "Unvollständig"), ({"home": alt}, "Veraltet")):
    k = oberflaeche.Karte("x")
    f.ueber._stand(k, {"quellen": {"home": alt}, "unvollstaendig": halb, "platz": ""}, ["home"], 2)
    texte = " ".join(w.text() for w in k.findChildren(oberflaeche.QLabel))
    pruefe(f"Karte bei {halb}: {texte}", soll in texte and ("danach nur unvollständig" in texte) == bool(halb))
# Unvollständige Stände und Zwischenstände stehen bei ihrer Quelle, gekennzeichnet und ohne eigenen Eintrag
z = f.zurueck
z.offen, z.baum_zeigen = "h", lambda: None
z._staende(0, json.dumps([{"time": f"2026-12-0{n}T10:00:00+01:00", "id": str(n), "tags": t, "paths": ["/x"]} for n, t in
                          enumerate((["home"], ["home", "unvollstaendig"], ["home-teil"], ["cloud-teil"]), 1)]), "")
pruefe("Vorgewählt ist die neueste vollständige Sicherung", z.stand.currentData()["id"] == "1" and "neueste vollständige" in z.hinweis.text())
z.quelle.setCurrentIndex(z.quelle.findData("cloud"))
pruefe("Nur unvollständige: Der Benutzer wählt selbst", z.stand.currentIndex() == -1 and "nur unvollständige" in z.hinweis.text())
z.quelle.setCurrentIndex(z.quelle.findData("home"))
soll = {"home": ["(abgebrochen, unvollständig)", "(unvollständig)", "Uhr"], "cloud": ["(abgebrochen, unvollständig)"]}
ist = {}
for n in range(z.quelle.count()):
    z.quelle.setCurrentIndex(n)
    ist[z.quelle.currentData()] = [z.stand.itemText(i).split(", ", 1)[1][6:].removeprefix("Uhr ") for i in range(z.stand.count())]
pruefe(f"Liste der Stände: {ist}", ist == soll)
z.offen = None
# Cloudstand, den nur dieser Rechner für vollständig hält: gelb und benannt, nicht "In Ordnung"
karte = f.ueber.cloud
for offen, farbe in (([], oberflaeche.GRUEN), (["cloud"], oberflaeche.GELB)):
    f.ueber._stand(karte, {**WOLKE, "ausstehend": offen}, ["cloud"], 3)
    pruefe(f"Bestätigung ausstehend: {offen}", karte.farbe == farbe)
# Bekannter Schaden im Archiv: rot, auch wenn die letzte Sicherung frisch ist
f.ueber._stand(karte, {**WOLKE, "beschaedigt": "2026-12-28 10:00"}, ["cloud"], 3)
pruefe("Schaden in der Cloud ist rot", karte.farbe == oberflaeche.ROT and "Schaden" in karte.text.text())
f = fenster("schaden", {**BASIS, "externe": [{**KLEIN, "zuletzt": JETZT, "beschaedigt": "2026-12-28 10:00"}]}, WOLKE)
pruefe("Schaden auf der externen Platte ist rot", f.ueber.externe["klein"].farbe == oberflaeche.ROT)
f = fenster("offen", {**BASIS, "externe": [{**KLEIN, "zuletzt": JETZT, "ausstehend": True}]}, WOLKE)
pruefe("Bestätigung auf der externen Platte steht aus: gelb", f.ueber.externe["klein"].farbe == oberflaeche.GELB)
# Update: nur bei etwas Neuem erscheint der Knopf zum Installieren
e = f.einst
for neu in (False, True):
    with open(T + "/update.json", "w", encoding="utf-8") as g:
        json.dump({"installiert": "Fassung 1", "neu": "Fassung 2", "vorhanden": neu, "aenderungen": "## Fassung 2\n- etwas Neues"}, g)
    e.update_suchen()
    for _ in range(100):
        QTest.qWait(20)
        if e.update_k.isEnabled():
            break
    pruefe(f"Update-Knopf bei neu={neu}", e.update_los.isHidden() != neu)
with open(T + "/update.json", "w", encoding="utf-8") as g:
    json.dump({"installiert": "Fassung 1", "neu": "", "vorhanden": False, "unfertig": True, "aenderungen": ""}, g)
e.update_suchen()
for _ in range(100):
    QTest.qWait(20)
    if e.update_k.isEnabled():
        break
pruefe("Einrichtung unfertig: fertigstellen angeboten", not e.update_los.isHidden() and e.update_los.text() == "Fertigstellen ..." and "nicht ganz fertig" in e.update_text.text())
# Der Knopf öffnet ein Terminal mit dem Befehl (Attrappe statt konsole)
with open(T + "/bin/konsole", "w", encoding="utf-8") as g:
    g.write(f'#!/bin/bash\necho "$*" > {T}/konsole.neu; mv {T}/konsole.neu {T}/konsole\n')
os.chmod(T + "/bin/konsole", 0o755)
e.update_los.click()
for _ in range(100):
    QTest.qWait(20)
    if os.path.exists(T + "/konsole"):
        break
else:
    pruefe("Terminal für das Update geöffnet", False)
if os.path.exists(T + "/konsole"):
    with open(T + "/konsole", encoding="utf-8") as g:
        ist = g.read().strip()
    pruefe(f"Befehl im Terminal: {ist}", ist == "-e /usr/local/bin/sicherung.sh update-fenster")
# Entfernen: Mit den Einstellungen geht das Passwort verloren, deshalb muss man es eingeben. Bei einem Fehler bleibt das Fenster offen
with open(T + "/konf/passwort", "w", encoding="utf-8") as g:
    g.write("x")
d = oberflaeche.Entfernen(e, f)
d.show()
pruefe("Entfernen: behalten ist vorgewählt", d.behalten.isChecked() and d.k.isEnabled() and not d.passwort.isVisible())
d.alles.setChecked(True)
pruefe("Entfernen: ohne Passwort gesperrt", d.passwort.isVisible() and not d.k.isEnabled())
d.passwort.setText("nur ein Test")
QTest.qWait(200)
bild(d, "entfernen")
pruefe("Entfernen: Hinweise", "Hinweis zum Test" in d.hinweise.text())
d.k.click()
for _ in range(100):
    QTest.qWait(20)
    if not d.laeuft:
        break
with open(T + "/entfernt", encoding="utf-8") as g:
    pruefe("Entfernen: Aufruf", g.read() == "alles nur ein Test\n")
pruefe("Entfernen: Fehler wird gezeigt", "laeuft noch" in d.meldung.text() and d.isVisible() and d.k.isEnabled())
d.reject()
os.unlink(T + "/konf/passwort")
f.tabs.setCurrentWidget(e)
e.nav.setCurrentRow(e.nav.count() - 2)
f.show()
QTest.qWait(50)
bild(f, "update")
shutil.rmtree(T, ignore_errors=True)
shutil.rmtree(U, ignore_errors=True)
print("\n".join("❌ " + x for x in fehler) or "bestanden")
sys.stdout.flush()
os._exit(1 if fehler else 0)       # ohne das Aufräumen von Qt, das am Ende gern abstürzt
