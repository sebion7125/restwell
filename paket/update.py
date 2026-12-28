#!/usr/bin/python3
"""Neue Fassung suchen und installieren. Läuft als normaler Benutzer, nur auf Wunsch, nie von selbst.

  update.py fassung     zeigt die installierte Fassung
  update.py suchen      sucht und gibt das Ergebnis als JSON aus (für die Oberfläche)
  update.py             sucht, zeigt die Änderungen, fragt und installiert

Geladen wird das öffentliche Repo über HTTPS. Installiert wird genau das, was angezeigt wurde. Das Linux-Passwort fragt
erst install.sh ab. UPDATE_QUELLE nennt eine andere Adresse, zum Beispiel zum Testen.
"""
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request

REPO = "sebion7125/restwell"
QUELLE = os.environ.get("UPDATE_QUELLE") or f"https://codeload.github.com/{REPO}/tar.gz/refs/heads/main"
HIER = os.path.dirname(os.path.realpath(__file__))
MAX_MB = 20


class Fehler(Exception):
    pass


def nummer(text):
    """Zum Vergleichen: Eine fertige Fassung ist neuer als ihre Testversionen."""
    f = re.match(r"Fassung (\d+)(?:\.(\d+))?(?: \(Testversion (\d+)\))?", text)
    if not f:
        raise Fehler(f"Unbekannte Angabe zur Fassung: {text[:80]}")
    return int(f[1]), int(f[2] or 0), int(f[3]) if f[3] else 10**6


def installiert():
    for p in (HIER + "/paket/fassung", HIER + "/fassung"):      # installiert, sonst im entpackten Paket
        if os.path.exists(p):
            with open(p, encoding="utf-8") as g:
                return g.read().strip()
    raise Fehler("Die installierte Fassung ist nicht zu erkennen.")


def aenderungen(text, seit):
    """Die Abschnitte aus AENDERUNGEN.md, die neuer sind als die installierte Fassung."""
    teile = re.split(r"(?m)^## ", text)[1:]
    return "\n\n".join("## " + t.strip() for t in teile if nummer(t) > nummer(seit))


def laden():
    try:
        with urllib.request.urlopen(QUELLE, timeout=30) as a:
            daten = a.read(MAX_MB * 1024 * 1024 + 1)
    except urllib.error.HTTPError as e:
        raise Fehler(f"Die Adresse für Updates antwortet mit Fehler {e.code}. Später noch einmal versuchen.") from e
    except (OSError, ValueError) as e:
        raise Fehler(f"Keine Verbindung zur Adresse für Updates ({getattr(e, 'reason', e)}).") from e
    if len(daten) > MAX_MB * 1024 * 1024:
        raise Fehler("Der Download ist unerwartet groß und wurde verworfen.")
    return daten


def auspacken(daten, ordner):
    """Nur den Ordner paket/ auspacken, gibt seinen Ort zurück."""
    try:
        with tarfile.open(fileobj=io.BytesIO(daten), mode="r:gz") as t:
            t.extractall(ordner, [m for m in t.getmembers() if re.match(r"[^/]+/paket(/|$)", m.name)], filter="data")
    except (tarfile.TarError, EOFError, OSError) as e:
        raise Fehler("Der Download ist beschädigt. Bitte noch einmal versuchen.") from e
    for name in os.listdir(ordner):
        p = os.path.join(ordner, name, "paket")
        if all(os.path.isfile(os.path.join(p, d)) for d in ("fassung", "install.sh", "einrichten.sh", "AENDERUNGEN.md")):
            return p
    raise Fehler("Der Download enthält kein vollständiges Paket.")


def suchen(ordner):
    """Lädt und vergleicht. Gibt (Angaben, Ort des Pakets) zurück."""
    alt = installiert()
    p = auspacken(laden(), ordner)
    with open(p + "/fassung", encoding="utf-8") as g:
        neu = g.read().strip()
    with open(p + "/AENDERUNGEN.md", encoding="utf-8") as g:
        text = g.read()
    return {"installiert": alt, "neu": neu, "vorhanden": nummer(neu) > nummer(alt), "aenderungen": aenderungen(text, alt)}, p


def main(args):
    if args == ["fassung"]:
        print(installiert())
        return 0
    if args not in ([], ["suchen"]):
        print(__doc__)
        return 2
    if not args:
        print("Lade die neueste Fassung von GitHub, um sie zu vergleichen. Das kann einen Moment dauern ...", flush=True)
    with tempfile.TemporaryDirectory(prefix="sicherung-update-") as ordner:
        d, p = suchen(ordner)
        if args:
            print(json.dumps(d, ensure_ascii=False))
            return 0
        print(f"Installiert: {d['installiert']}")
        if not d["vorhanden"]:
            print("Es gibt nichts Neueres.")
            return 0
        print(f"Neu:         {d['neu']}\n\n{d['aenderungen']}\n")
        if input("Jetzt installieren? Einstellungen und Archive bleiben. [j/N] ").strip().lower() not in ("j", "ja"):
            print("Nichts geändert.")
            return 0
        rc = subprocess.run(["bash", p + "/install.sh"], check=False).returncode
        if rc:
            print("\nDas Update ist nicht fertig geworden, der Grund steht oben. Danach noch einmal starten: sicherung.sh update\n"
                  "Einstellungen und Archive sind davon nicht betroffen.")
        return rc


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Fehler as f:
        print(f, file=sys.stderr)
        sys.exit(1)
    except (KeyboardInterrupt, EOFError):
        print("\nAbgebrochen.", file=sys.stderr)
        sys.exit(1)
