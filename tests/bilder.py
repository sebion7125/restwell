#!/usr/bin/env python3
"""Zeichnet die Bilder für die README: die echte Oberfläche mit erfundenen Beispieldaten, ohne eingerichtetes Restwell.
Braucht PyQt6 und den Stil Breeze. Aufruf: tests/bilder.py, schreibt nach docs/bilder/"""
from collections import Counter
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tempfile

HAUPT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAKET, ZIEL = HAUPT + "/paket", HAUPT + "/docs/bilder"
if len(sys.argv) < 2:
    for sprache in ("de", "en"):
        subprocess.run([sys.executable, __file__, sprache], check=True)
    sys.exit(0)

sys.dont_write_bytecode = True
sys.path[:0] = [PAKET]
T = tempfile.mkdtemp()
for o in ("konf", "anzeige", "bin"):
    os.mkdir(f"{T}/{o}")
os.environ.update(HOME=T, SICHERUNG_SKRIPT=T + "/bin/sicherung.sh", SICHERUNG_ANZEIGE=T + "/anzeige", SICHERUNG_KONF=T + "/konf", XDG_CONFIG_HOME=T + "/config",
                  RESTWELL_SPRACHE=sys.argv[1], QT_QPA_PLATFORM="offscreen", QT_SCALE_FACTOR="2",
                  LC_ALL="C.UTF-8")      # Monatsnamen kommen vom System
with open(T + "/bin/sicherung.sh", "w", encoding="utf-8") as f:
    f.write(f'#!/bin/bash\ncase "$1 ${{2:-}}" in "status cloud") cat {T}/cloud.json ;; "status ") cat {T}/status.json ;; esac\n')
os.chmod(T + "/bin/sicherung.sh", 0o755)
for name in ("sicherung.conf", "ausschluss.txt", "cloud.txt", "container.txt", "trotzdem-sichern.txt", "system-ausnahmen.txt"):
    shutil.copy(f"{PAKET}/{name}", T + "/konf")
with open(T + "/konf/zeitplan", "w", encoding="utf-8") as f:
    f.write("TAEGLICH=ja\nZEIT=05:00\nWECKEN=nein\nCLOUD=ja\nCLOUDZEIT=05:10\nBERICHT=ja\nBERICHTSTAG=Sun\nBERICHTSZEIT=18:00\n")

from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtGui import QFont, QImage  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402
import oberflaeche  # noqa: E402

heute = dt.datetime.now().replace(hour=5, minute=4)
if heute > dt.datetime.now():
    heute -= dt.timedelta(days=1)
vor = lambda tage: (heute - dt.timedelta(days=tage)).isoformat()  # noqa: E731
en = sys.argv[1] == "en"


def frei(*werte):       # so schreibt es platz() in gemeinsam.sh
    return oberflaeche.txt("Frei: %s von %s (%s belegt)") % (werte if en else tuple(w.replace(".", ",") for w in werte))


status = {
    "erreichbar": True, "eingerichtet": True, "quellen": {"home": vor(0), "D": vor(0), "system": vor(0)},
    "platz": frei("1.1T", "1.8T", "39%"), "erinnern_tage": 14, "alarm": "", "system": vor(0), "telegram": True, "zugang": [], "passwort": True,
    "moeglich": [["home", T], ["D", "/mnt/Photos" if en else "/mnt/Fotos"]], "intern": {"name": "intern", "art": "ort", "wo": "/", "quellen": ["home", "D"]},
    "externe": [{"name": "Safe" if en else "Tresor", "partuuid": "beispiel-1", "quellen": ["home", "D"], "angesteckt": False, "zuletzt": vor(3), "platz": [4 * 10**12, 26 * 10**11]}]}
wolke = {"erreichbar": True, "eingerichtet": True, "quellen": {"cloud": vor(0), "system": vor(0)}, "platz": frei("640G", "1.0T", "38%")}
for datei, d in (("status", status), ("cloud", wolke)):
    with open(f"{T}/{datei}.json", "w", encoding="utf-8") as f:
        json.dump(d, f)

app = QApplication(sys.argv[:1])
app.setStyle("Breeze")
app.setFont(QFont("Noto Sans", 10))
f = oberflaeche.Fenster()
f.ueber.gefragt = True
f.resize(860, 540)
f.show()
for _ in range(100):
    QTest.qWait(50)
    if f.ueber.h_status and f.ueber.cloud_status:
        break
f.ueber.fortschritt()
QTest.qWait(200)
os.makedirs(ZIEL, exist_ok=True)
b = f.grab().toImage().convertToFormat(QImage.Format.Format_RGB888)
# Höchstens 256 Farben, die häufigsten im Bild: hält den Download klein
haeufig = Counter(b.pixel(x, y) for x in range(0, b.width(), 3) for y in range(0, b.height(), 3)).most_common(256)
b.convertToFormat(QImage.Format.Format_Indexed8, [c for c, _ in haeufig], Qt.ImageConversionFlag.ThresholdDither).save(f"{ZIEL}/uebersicht.{sys.argv[1]}.png")
shutil.rmtree(T)
