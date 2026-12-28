#!/usr/bin/python3
"""Merkt sich, ob der Rechner nachts zum Sichern geweckt wurde und ob danach jemand
Tastatur, Maus oder Touchscreen benutzt hat. Läuft als root, gestartet beim Aufwachen
(sicherung-aufgewacht.service).

Es wird nur festgestellt, DASS eine Eingabe kam. Was gedrückt wurde, wird weder
gespeichert noch ausgegeben. Bei der ersten Eingabe beendet sich das Programm.
Nicht jede Eingabe kommt hier an, etwa bei einer Bildschirmfreigabe. Darauf kommt es nicht an: In den Standby geht es
nur bei gesperrtem Bildschirm.
"""
import glob
import os
import select
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from sprache import txt     # noqa: E402

MARKE = os.environ.get("MARKE", "/run/sicherung-geweckt")
GERAETE = os.environ.get("GERAETE", "/dev/input/event*")
EREIGNIS = struct.Struct("llHHi")
EV_KEY, EV_REL, EV_ABS = 1, 2, 3
MAUSWEG = 5          # so viel Bewegung pro Sekunde zählt, Zittern eines Sensors nicht


def im_fenster(wecker):
    """Aufgewacht im Umkreis der Weckzeit? Sonst hat jemand anders geweckt."""
    h, m = map(int, wecker.split(":"))
    jetzt = time.localtime()
    abstand = jetzt.tm_hour * 3600 + jetzt.tm_min * 60 + jetzt.tm_sec - (h * 3600 + m * 60)
    abstand = (abstand + 43200) % 86400 - 43200         # auch um Mitternacht herum
    # Der Wecker kommt auf die Sekunde genau, danach braucht das Aufwachen etwas. Eng gefasst, damit
    # jemand, der den Rechner kurz vorher oder nachher selbst weckt, nicht für den Wecker gehalten wird.
    return -10 <= abstand <= 90


def schlafzeit():
    return time.clock_gettime(time.CLOCK_BOOTTIME) - time.clock_gettime(time.CLOCK_MONOTONIC)


def warte_auf_eingabe():
    offen, weg, seit, schlaf = {}, 0, time.monotonic(), schlafzeit()
    naechste = 0.0
    while True:
        if time.monotonic() >= naechste:        # auch später angesteckte Geräte
            for p in glob.glob(GERAETE):
                if p not in offen:
                    try:
                        offen[p] = os.open(p, os.O_RDONLY | os.O_NONBLOCK)
                    except OSError:
                        pass
            naechste = time.monotonic() + 2
        if abs(schlafzeit() - schlaf) > 1:
            return txt("zwischendurch geschlafen")
        bereit, _, _ = select.select(list(offen.values()), [], [], 1)
        for fd in bereit:
            try:
                daten = os.read(fd, EREIGNIS.size * 64)
            except BlockingIOError:
                continue
            except OSError:
                daten = b""
            if not daten:                       # Gerät abgezogen
                os.close(fd)
                offen = {p: f for p, f in offen.items() if f != fd}
                continue
            for i in range(0, len(daten) - EREIGNIS.size + 1, EREIGNIS.size):
                _, _, art, _, wert = EREIGNIS.unpack_from(daten, i)
                if art == EV_ABS or (art == EV_KEY and wert):
                    return txt("Eingabe")
                if art == EV_REL:
                    if time.monotonic() - seit > 1:
                        weg, seit = 0, time.monotonic()
                    weg += abs(wert)
                    if weg >= MAUSWEG:
                        return txt("Eingabe")


def main():
    if os.path.exists(MARKE):
        os.unlink(MARKE)
    if not im_fenster(sys.argv[1]):
        print(txt("Nicht vom Sicherungswecker geweckt."))
        return
    with open(MARKE, "w", encoding="ascii") as f:
        f.write(f"{int(time.time())}\n")
    print(txt("Zum Sichern geweckt, achte auf Eingaben."), flush=True)
    try:
        print(txt("Rechner bleibt an:"), warte_auf_eingabe())
    finally:
        if os.path.exists(MARKE):
            os.unlink(MARKE)


if __name__ == "__main__":
    main()
