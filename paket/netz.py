#!/usr/bin/env python3
"""netz.py RECHNERNAME: Steht vermutlich eine Internetverbindung? Rückgabe 0 = ja, 1 = nicht bestätigt.

Gefragt wird der eingestellte DNS-Server nach einem Zufallsnamen unter der Adresse des eigenen Cloudspeichers. Den hat weder der Rechner noch der Router
im Zwischenspeicher, also kommt die Antwort in aller Regel aus dem Internet. „Gibt es nicht“ genügt. Ohne Verbindung kommt keine Antwort oder eine Fehlermeldung.
Ein Beweis ist beides nicht: Manche Server merken sich auch „darunter gibt es nichts“ oder antworten für das eigene Netz selbst, und über VPN oder /etc/hosts
geht es auch ohne DNS. Deshalb entscheidet am Ende immer die Abfrage des Speichers selbst, siehe cloud_nachsehen in sicherung.sh."""
import os
import socket
import struct
import sys

ANTWORT = (0, 3)      # gefunden, gibt es nicht. Alles andere heißt: Der Server kam selbst nicht weiter


def server(datei="/etc/resolv.conf"):
    try:
        with open(datei, encoding="utf-8", errors="replace") as f:
            return [z.split()[1] for z in f if z.split()[:1] == ["nameserver"] and len(z.split()) > 1][:3]
    except OSError:
        return []


def antwortet(adresse, name, port=53, warten=2.5):
    nr = os.urandom(2)
    frage = nr + struct.pack(">5H", 0x0100, 1, 0, 0, 0) + b"".join(bytes([len(t)]) + t.encode("ascii") for t in name.split(".")) + b"\0" + struct.pack(">2H", 1, 1)
    try:
        art, *_, ziel = socket.getaddrinfo(adresse, port, type=socket.SOCK_DGRAM, flags=socket.AI_NUMERICHOST)[0]
        with socket.socket(art, socket.SOCK_DGRAM) as s:
            s.settimeout(warten)
            s.connect(ziel)
            s.send(frage)
            a = s.recv(4096)
        return len(a) >= 12 and a[:2] == nr and bool(a[2] & 0x80) and a[3] & 15 in ANTWORT
    except (OSError, ValueError):
        return False


def verbunden(name, datei="/etc/resolv.conf", port=53, warten=2.5):
    # Zweimal, denn ein einzelnes Paket darf verloren gehen
    return any(antwortet(s, f"{os.urandom(8).hex()}.{name.strip('.')}", port, warten) for _ in range(2) for s in server(datei))


if __name__ == "__main__":
    sys.exit(0 if len(sys.argv) == 2 and verbunden(sys.argv[1]) else 1)
