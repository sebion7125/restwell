"""Fortschrittsanzeige der Cloud: kein Sprung auf 0 beim Etappenwechsel, neues Tempo nach neuem Limit."""
import ast
import json
import os
import subprocess
import sys
import tempfile
import time

PAKET = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "paket")
MIB = 2**20


def lauf(limit):
    """Startet die Anzeige wie dienst.sh beim Beginn der zweiten Etappe und gibt das erste Bild zurück."""
    with tempfile.TemporaryDirectory() as t:
        datei = t + "/fortschritt-cloud.json"
        with open(t + "/cloud-verlauf.json", "w", encoding="utf-8") as f:
            json.dump({"lauf": os.getpid(), "lauf_ab": 0, "gesamt": 700 * MIB, "zeit": time.time(), "aktiv": 700.0, "ganz": 1000 * MIB,
                       "stand": 500 * MIB, "limit": "700", "proben": [[0, 0], [700.0, 700 * MIB]], "journal": time.time()}, f)
        p = subprocess.Popen([sys.executable, "-I", PAKET + "/fortschritt.py", datei, "cloud", "cloud", str(os.getpid())],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                             env={**os.environ, "FORTSCHRITT_GESAMT": str(1000 * MIB), "FORTSCHRITT_BASIS": str(500 * MIB),
                                  "FORTSCHRITT_LIMIT": limit})
        while not os.path.exists(datei):
            assert p.poll() is None, p.stdout.read()
            time.sleep(0.01)
        with open(datei, encoding="utf-8") as f:
            bild = json.load(f)
        p.communicate("")
        return bild


gleich, anders = lauf("700"), lauf("1400")
assert gleich.get("prozent") == 50.0, f"Balken fällt beim Etappenwechsel: {gleich}"
assert gleich.get("rest"), f"gleiches Limit, das Tempo müsste weiter gelten: {gleich}"
assert anders.get("rest") is None and anders["rest_grund"] == "wird ermittelt", f"Tempo nicht neu gemessen: {anders}"

# "1 Minute": nur diese Funktion herauslösen, PyQt6 ist hier nicht nötig
with open(PAKET + "/oberflaeche.py", encoding="utf-8") as f:
    baum = ast.parse(f.read())
raum = {"txt": str}
exec(compile(ast.Module([k for k in baum.body if getattr(k, "name", "") == "dauer"], []), "dauer", "exec"), raum)
assert [raum["dauer"](x) for x in (5, 60, 120, 3660)] == ["1 Minute", "1 Minute", "2 Minuten", "1:01 Stunden"]

# Restzeit, wenn das Tempolimit um 22 und 6 Uhr wechselt
sys.path.insert(0, PAKET)
sys.dont_write_bytecode = True
os.environ["TZ"] = "UTC"
time.tzset()
from fortschritt import rest_mit_plan  # noqa: E402
V, PLAN, MITTAG = 100 * 1024, "100 200 22:00 06:00", 20000 * 86400 + 12 * 3600
TAG = V * 16 * 3600 + 2 * V * 8 * 3600
for menge, tempo, plan, soll in (
        (V * 3600, V, PLAN, (3600, "")),                                # vor dem Wechsel fertig
        (V * 3600 * 11, V, PLAN, (10.5 * 3600, "22:00")),               # die letzte Stunde geht doppelt so schnell
        (TAG * 3 + V * 3600, V, PLAN, (3 * 86400 + 3600, "22:00")),     # über mehrere Tage
        (V * 3600 * 11, V / 2, PLAN, (22 * 3600, "22:00")),             # die Leitung bremst, nicht das Limit
        (V * 3600, V, "100  ", (3600, ""))):                            # kein zweites Limit
    ist = rest_mit_plan(menge, tempo, 100, plan, MITTAG)
    assert ist == soll, f"Restzeit {ist} statt {soll}"
