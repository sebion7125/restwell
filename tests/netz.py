#!/usr/bin/env python3
"""Ob netz.py eine Internetverbindung richtig erkennt. Mit einem eigenen kleinen DNS-Server auf diesem Rechner, ohne echtes Netz."""
import os
import socket
import sys
import tempfile
import threading

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "paket"))
import netz  # noqa: E402

fehler, gefragt = [], []


def lauf(wie):
    """wie: Antwortcode, None = keine Antwort, "fremd" = Antwort auf eine andere Frage, "erst" = die erste Frage geht verloren"""
    gefragt.clear()
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))

    def bedienen():
        while True:
            try:
                f, wer = s.recvfrom(4096)
            except OSError:
                return
            if f == b"ende":
                return
            i, teile = 12, []
            while f[i]:
                teile.append(f[i + 1:i + 1 + f[i]].decode())
                i += f[i] + 1
            gefragt.append(".".join(teile))
            if wie is None or wie == "erst" and len(gefragt) == 1:
                continue
            nr = bytes([f[0] ^ 255, f[1]]) if wie == "fremd" else f[:2]
            s.sendto(nr + bytes([0x81, 0x80 | (wie if isinstance(wie, int) else 0)]) + f[4:], wer)
    faden = threading.Thread(target=bedienen)
    faden.start()
    try:
        return netz.verbunden("box.example.org", RESOLV, s.getsockname()[1], .3)
    finally:
        s.sendto(b"ende", s.getsockname())
        faden.join()
        s.close()


with tempfile.TemporaryDirectory() as T:
    RESOLV = T + "/resolv.conf"
    with open(RESOLV, "w", encoding="utf-8") as g:
        g.write("# nameserver 1.2.3.4\nsearch box\nnameserver 127.0.0.1\noptions edns0\n")
    for name, wie, soll in (("Name gefunden", 0, True), ("gibt es nicht, aber jemand im Internet hat geantwortet", 3, True), ("Server kommt selbst nicht ins Internet", 2, False),
                            ("Server weigert sich", 5, False), ("keine Antwort", None, False), ("Antwort auf eine andere Frage", "fremd", False), ("erstes Paket verloren", "erst", True)):
        if lauf(wie) != soll:
            fehler.append(name)
    lauf(None)
    if len(set(gefragt)) != 2 or not all(x.endswith(".box.example.org") and len(x) > 25 for x in gefragt):
        fehler.append(f"jede Frage braucht einen neuen Zufallsnamen, sonst antwortet ein Zwischenspeicher: {gefragt}")
    with open(RESOLV, "w", encoding="utf-8") as g:
        g.write("")
    if netz.verbunden("box.example.org", RESOLV) or netz.verbunden("box.example.org", T + "/fehlt"):
        fehler.append("kein DNS-Server eingestellt")
print("\n".join("FEHLER " + x for x in fehler) or "bestanden")
sys.exit(bool(fehler))
