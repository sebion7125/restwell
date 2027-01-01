#!/usr/bin/python3
"""Neue Fassung suchen und installieren. Läuft als normaler Benutzer, nur auf Wunsch, nie von selbst.

  update.py fassung     zeigt die installierte Fassung
  update.py suchen      sucht und gibt das Ergebnis als JSON aus (für die Oberfläche)
  update.py             sucht, zeigt die Änderungen, fragt und installiert. Ist die installierte Fassung nicht fertig eingerichtet,
                        bietet es an, das nachzuholen, auch ohne Netz und wenn es nichts Neueres gibt

Geladen wird das öffentliche Repo über HTTPS. Installiert wird genau das, was angezeigt wurde. Das Linux-Passwort fragt
erst install.sh ab. UPDATE_QUELLE nennt eine andere Adresse, zum Beispiel zum Testen.
"""
import errno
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

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from sprache import SPRACHE, fassung as name, txt  # noqa: E402

REPO = "sebion7125/restwell"
QUELLE = os.environ.get("UPDATE_QUELLE")
ARCHIV = f"https://codeload.github.com/{REPO}/tar.gz/"
STAENDE = f"https://github.com/{REPO}.git/info/refs?service=git-upload-pack"      # dieselbe Auskunft, die git benutzt
HIER = os.path.dirname(os.path.realpath(__file__))
MAX_MB = 20
MARKE = "» "       # so beginnen Meldungen zum Ablauf, die die Oberfläche von Fehlern unterscheiden muss


class Fehler(Exception):
    pass


def kein_platz(e):
    """Liegt es am vollen Laufwerk? Findet Python keinen Ordner für Zwischendateien, sagt es das ohne genauen Grund"""
    return e.errno in (errno.ENOSPC, errno.EDQUOT) or isinstance(e, FileNotFoundError)


def platz_fehler():
    return Fehler(txt("Auf diesem Rechner ist kein Platz für den Download. Lösche etwas oder leere den Papierkorb und versuche es noch einmal. Es wurde nichts geändert."))


def nummer(text):
    """Zum Vergleichen: Eine fertige Fassung ist neuer als ihre Testversionen."""
    f = re.match(r"Fassung (\d+)(?:\.(\d+))?(?: \(Testversion (\d+)\))?", text)
    if not f:
        raise Fehler(txt("Unbekannte Angabe zur Fassung: {0}").format(text[:80]))
    return int(f[1]), int(f[2] or 0), int(f[3]) if f[3] else 10**6


def schritt(text, ueberschreiben=False):
    """Ablauf auf stderr. Im Terminal überschreibt sich die Zeile beim Laden, sonst kommt jede Meldung einzeln."""
    if sys.stderr.isatty():
        print("\r\033[K" + text, end="" if ueberschreiben else "\n", file=sys.stderr, flush=True)
    else:
        print(MARKE + text, file=sys.stderr, flush=True)


def installiert():
    for p in (HIER + "/paket/fassung", HIER + "/fassung"):      # installiert, sonst im entpackten Paket
        if os.path.exists(p):
            with open(p, encoding="utf-8") as g:
                return g.read().strip()
    raise Fehler(txt("Die installierte Fassung ist nicht zu erkennen."))


def unfertig():
    """Ist die Einrichtung der installierten Fassung irgendwo stehen geblieben? Die Nummer der Fassung sagt das nicht, sie gilt schon, sobald die Programme da sind"""
    eigenes = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "sicherung")
    return any(os.path.exists(p) for p in (HIER + "/unfertig", HIER + "/dienste-offen", eigenes + "/einrichtung-offen"))


def abschnitte(text):
    """[(Nummer der Fassung, Abschnitt)] in der Reihenfolge der Datei"""
    return [(nummer(t), "## " + t.strip()) for t in re.split(r"(?m)^## ", text)[1:]]


def aenderungen(p, seit):
    """Was neuer ist als die installierte Fassung, in der eingestellten Sprache. Maßgeblich ist die deutsche AENDERUNGEN.md,
    fehlt dazu ein Abschnitt in der eigenen Sprache, kommt der englische, sonst der deutsche."""
    with open(p + "/AENDERUNGEN.md", encoding="utf-8") as g:
        alle = abschnitte(g.read())
    uebersetzt = {}
    for k in dict.fromkeys(("en", SPRACHE)) if SPRACHE != "de" else ():
        try:
            with open(f"{p}/sprachen/AENDERUNGEN.{k}.md", encoding="utf-8") as g:
                uebersetzt.update(abschnitte(g.read()))
        except (OSError, ValueError, Fehler):       # eine kaputte Übersetzung hält das Update nicht auf
            pass
    return "\n\n".join(uebersetzt.get(n, t) for n, t in alle if n > nummer(seit))


def adresse():
    """Die Adresse des neuesten Commits. Unter dem Namen main liefert GitHub nach einer Veröffentlichung eine Zeit lang noch das vorige Paket,
    unter der Kennung eines Commits immer genau diesen. Klappt die Auskunft nicht, geht es wie früher über den Namen"""
    if QUELLE:
        return QUELLE
    try:
        with urllib.request.urlopen(urllib.request.Request(STAENDE, headers={"Cache-Control": "no-cache"}), timeout=15) as a:
            m = re.search(rb"([0-9a-f]{40}) refs/heads/main\n", a.read(1 << 20))
    except (OSError, ValueError):
        m = None
    return ARCHIV + (m[1].decode() if m else "refs/heads/main")


def laden():
    try:
        schritt(txt("Schritt 1 von 3: Verbinde mit GitHub ..."), True)
        with urllib.request.urlopen(adresse(), timeout=30) as a:
            gesamt = int(a.headers.get("Content-Length") or 0)      # GitHub nennt die Größe nicht immer
            daten = b""
            while len(daten) <= MAX_MB * 1024 * 1024 and (stueck := a.read(32768)):
                daten += stueck
                schritt(txt("Schritt 2 von 3: Lade herunter, {0} KiB").format(len(daten) // 1024)
                        + (txt(" von {0} KiB ({1} %)").format(gesamt // 1024, len(daten) * 100 // gesamt) if gesamt else ""), True)
    except urllib.error.HTTPError as e:
        raise Fehler(txt("Die Adresse für Updates antwortet mit Fehler {0}. Später noch einmal versuchen.").format(e.code)) from e
    except (OSError, ValueError) as e:
        raise Fehler(txt("Keine Verbindung zur Adresse für Updates ({0}).").format(getattr(e, 'reason', e))) from e
    if len(daten) > MAX_MB * 1024 * 1024:
        raise Fehler(txt("Der Download ist unerwartet groß und wurde verworfen."))
    return daten


def auspacken(daten, ordner):
    """Nur den Ordner paket/ auspacken, gibt seinen Ort zurück."""
    try:
        with tarfile.open(fileobj=io.BytesIO(daten), mode="r:gz") as t:
            t.extractall(ordner, [m for m in t.getmembers() if re.match(r"[^/]+/paket(/|$)", m.name)], filter="data")
    except (tarfile.TarError, EOFError, OSError) as e:
        if isinstance(e, OSError) and kein_platz(e):
            raise platz_fehler() from e
        raise Fehler(txt("Der Download ist beschädigt. Bitte noch einmal versuchen.")) from e
    for o in os.listdir(ordner):
        p = os.path.join(ordner, o, "paket")
        if all(os.path.isfile(os.path.join(p, d)) for d in ("fassung", "install.sh", "einrichten.sh", "AENDERUNGEN.md")):
            return p
    raise Fehler(txt("Der Download enthält kein vollständiges Paket."))


def suchen(ordner):
    """Lädt und vergleicht. Gibt (Angaben, Ort des Pakets) zurück."""
    alt = installiert()
    daten = laden()
    schritt(txt("Schritt 3 von 3: Entpacke und vergleiche"))
    p = auspacken(daten, ordner)
    with open(p + "/fassung", encoding="utf-8") as g:
        neu = g.read().strip()
    return {"installiert": alt, "neu": neu, "vorhanden": nummer(neu) > nummer(alt), "unfertig": unfertig(), "aenderungen": aenderungen(p, alt)}, p


def main(args):
    if args == ["fassung"]:
        print(name(installiert()))
        return 0
    if args not in ([], ["suchen"]):
        print(__doc__)
        return 2
    try:
        ablage = tempfile.TemporaryDirectory(prefix="sicherung-update-")
    except OSError as e:
        if kein_platz(e):
            raise platz_fehler() from e
        raise Fehler(txt("Der Ordner für Zwischendateien ist nicht benutzbar ({0}).").format(e.strerror)) from e
    with ablage as ordner:
        try:
            d, p = suchen(ordner)
        except Fehler as f:
            if not unfertig():
                raise
            schritt(str(f))      # Zum Fertigstellen reicht, was schon auf dem Rechner liegt
            d, p = {"installiert": installiert(), "neu": "", "vorhanden": False, "unfertig": True, "aenderungen": ""}, ""
        if args:
            print(json.dumps({k: name(w) if isinstance(w, str) else w for k, w in d.items()}, ensure_ascii=False))
            return 0
        print(txt("Installiert: {0}").format(name(d['installiert'])))
        if not d["vorhanden"] and not d["unfertig"]:
            print(txt("Es gibt nichts Neueres."))
            return 0
        if not d["vorhanden"]:
            p = HIER + "/paket"
            print(txt("Die letzte Installation wurde nicht ganz fertig. Vielleicht startet deshalb noch nicht jede Sicherung von selbst."))
            frage = txt("Jetzt fertigstellen? Einstellungen und Archive bleiben. [j/N] ")
        else:
            print(txt("Neu:         {0}").format(name(d['neu'])) + f"\n\n{name(d['aenderungen'])}\n")
            frage = txt("Jetzt installieren? Einstellungen und Archive bleiben. [j/N] ")
        if input(frage).strip().lower() not in ("j", "ja", txt("j"), txt("ja")):
            print(txt("Nichts geändert."))
            return 0
        rc = subprocess.run(["bash", p + "/install.sh"], check=False).returncode
        if rc:
            print(txt("\nDas Update ist nicht fertig geworden, der Grund steht oben. Danach noch einmal starten: sicherung.sh update\n"
                  "Einstellungen und Archive sind davon nicht betroffen."))
        return rc


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Fehler as f:
        print(("\n" if sys.stderr.isatty() else "") + str(f), file=sys.stderr)
        sys.exit(1)
    except (KeyboardInterrupt, EOFError):
        print(txt("\nAbgebrochen."), file=sys.stderr)
        sys.exit(1)
