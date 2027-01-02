# Restwell

Backup-Werkzeug auf Basis von restic, Shell und Python (PyQt6). Ziel: „einrichten und vergessen“,
auch für Freunde und Familie. Linux mit systemd und `apt`, `dnf`, `pacman` oder `zypper`, am besten mit KDE.
Echt erprobt nur Kubuntu 26.04. Windows wird nicht unterstützt.

Der Teststand steht in `docs/abnahme.md` (Übersetzung `docs/abnahme.en.md` immer mit nachführen), Offenes in `docs/offen.md`. Vor Änderungen lesen: `docs/schnittstellen.md` und `docs/garantien.md`.

Hilfe auf einem eingerichteten Rechner (nicht Entwicklung): `docs/support.md`, dort stehen auch die Grenzen.

**Restwell** ist nur der Anzeigename. Befehle, Dienste, Ordner und Tags heißen weiter `sicherung…`, sonst passen eingerichtete
Rechner und Archive nicht mehr. Texte in Köderdateien und `/etc/fstab` ebenfalls nicht umbenennen.

## Verständlich für alle
Was der Benutzer zu sehen bekommt, versteht er ohne Vorwissen: Oberfläche, Terminal, Berichte, Fehlermeldungen, auch die Startmeldungen des Rechners.
Kryptisch ist nur die Verschlüsselung.
- Jede Meldung sagt, was los ist, was es für den Benutzer bedeutet und was er tun kann. Bei Knöpfen und Befehlen steht dabei, wo sie sind.
- Wo Restwell neben anderen Programmen auftaucht (Startmeldungen, Benachrichtigungen, Dienste), steht „Restwell“ davor.
- Keine rohen Ausgaben von restic, rclone oder systemd, keine Kennungen und internen Namen, wenn es ein verständliches Wort gibt. Einzelheiten
  für die Fehlersuche gehören ins Protokoll oder unter die verständliche Meldung.
- Wartet der Benutzer, erfährt er, worauf und wie lange höchstens.

## Umgang
- Deutsch, du, kurz und präzise. Abkürzungen beim ersten Mal erklären.
- Verhalten, Entscheidungen und Risiken in Worten erklären, nicht nur im Code.
- Klar trennen, was echt getestet, was nur nachgestellt und was gar nicht getestet ist.
- Fehler direkt benennen. Keine Behauptung ohne Beleg im Code oder Test.
- Zu jeder neuen Fassung `paket/fassung`, `paket/AENDERUNGEN.md` und die Übersetzung `paket/sprachen/AENDERUNGEN.en.md` nachführen, sonst findet `update.py` sie nicht.
  Jeder Eintrag muss für sich allein verständlich sein, auch für jemanden, der Restwell nicht kennt: welche Funktion, was war falsch, was
  ändert sich für den Benutzer. Keine internen Begriffe wie „Systemteil“ oder „Stand“ ohne Erklärung, besser „Sicherungsstand“.
  Dort bleibt es bei „Fassung N“, angezeigt wird „Restwell N“. Ältere Fassungen könnten das Update sonst nicht lesen.
- **`main` ist das, was Benutzer beim Update bekommen.** Dort landet nur, was geprüft ist.

## Nicht verhandelbar
1. **Vorhandene Archive bleiben benutzbar.** restic-Tags sind die Quellnamen (`home`, `D`, `F`, `H`,
   `system`, `container`, `ausnahmen`, `cloud`). Umbenennen trennt alte von neuen Ständen: Vergleich,
   Trojaner-Alarm und Aufbewahrung finden dann nichts mehr.
2. **Ein Update ersetzt nie Einstellungen oder Listen des Benutzers.** Die Vorlagen hier sind neutral.
   Abgesichert durch `tests/vorgaben.sh`.
3. **Ein laufender Cloud-Upload darf durch ein Update nicht abbrechen.** `einrichten.sh` legt alles
   daneben und schaltet dann um (`umschalten`, `hinlegen`), nie direkt überschreiben.
4. **Alles muss über die Oberfläche und im Terminal gehen.**
5. **Rechte:** gesichert wird als Benutzer `sicherung`, nur mit `CAP_DAC_READ_SEARCH`, gehärtet durch
   `haertung.conf`. Ohne Passwort darf man über den Helfer nur feste, harmlose Aufträge auslösen.
   Alles, was löscht, formatiert oder Archive öffnet, verlangt das Linux-Passwort (`verwalten.sh`).
   Härtung nicht aufweichen, ohne es zu begründen und nachzufragen.
6. **Geheimnisse** stehen nie in Befehlszeilen, Protokollen, Telegram oder im Repo.
7. **Nichts Persönliches ins Repo**, auch nicht in Tests, Commits oder Beispiele. Es ist öffentlich. Eigenes gehört in `privat/` (von git ignoriert).
8. **Fällt die Anzeige aus, läuft die Sicherung weiter.**
9. In der Cloud wird ohne ausdrückliche Einstellung nichts gelöscht.
10. **Zurückdrehen von Einstellungen** folgt `docs/zurueckdrehen.md`: genau wie gesichert, immer umkehrbar, nie still mischen, vorher warnen und
    Betroffenes nennen, nichts ungefragt löschen. Kein Vorgang vernichtet die einzige Kopie von Daten des Benutzers.

## Aufbau (`paket/`)
| Datei | Läuft als | Aufgabe |
|---|---|---|
| `install.sh` → `einrichten.sh` | du → root | installieren und aktualisieren |
| `abschliessen.sh` | root | unterbrochenes Update zu Ende bringen, beim Hochfahren und vor jedem Auftrag |
| `sicherung.sh` | du | Befehle, gibt nur Aufträge |
| `gemeinsam.sh` | alle | Quellen, Platten, Laufwerke und Limits aus `sicherung.conf` lesen |
| `oberflaeche.py`, `einrichtung.py` | du | PyQt6-Oberfläche und Assistent, benutzen `sicherung.sh` |
| `assistent.py` | du / root mit Passwort | Assistent im Terminal, führt den Plan des Assistenten aus |
| `sprache.py`, `texte.sh`, `sprachen/*.po` | alle | Übersetzung. Texte stehen deutsch im Code: Python `txt("… {0}").format(x)`, Shell `sag '… %s' "$x"` oder `txt`. Nach Änderungen `tests/texte.py nachtragen` und übersetzen. Nie an einem übersetzten Text etwas erkennen |
| `passwort.py` | du | Passwort vorschlagen, Notfallblatt |
| `update.py` | du | neue Fassung suchen, danach `install.sh` |
| `dienst.sh` | `sicherung` | sichert, vergleicht, prüft, berichtet |
| `helfer.sh` | root ohne Passwort | Platten ein-/aushängen, Aufträge starten, Standby |
| `verwalten.sh`, `konfig.py`, `einstellen.py` | root mit Passwort | Einstellungen, Platten, Abfragen |
| `benutzer.py` | alle / root mit Passwort | weitere Benutzer des Rechners erkennen und als Quelle eintragen |
| `zurueckdrehen.py`, `austausch.py`, `schritte.py`, `dateien.py` | du / root | Einstellungen auf einen früheren Stand bringen, Austausch vor der Anmeldung. Aufteilung: `docs/zurueckdrehen.md` |
| `rechner.py` | du / root / `sicherung` | ganzen Rechner zurückholen, bisher nur in neue, leere Ordner (`docs/konzept-wiederherstellung.md`) |
| `staendewahl.py` | alle | welche Stände zusammengehören, für `rechner.py` und `wiederherstellen.sh` |
| `dienste.sh` | root | schreibt systemd-Dienste und Zeitgeber |
| `sammeln.sh`, `wiederherstellen.sh` | root / du | System einsammeln und zurückholen |
| `deinstallieren.sh` | root mit Passwort | Restwell entfernen. Archive löscht es nie |
| `fortschritt.py`, `etappen.py` | `sicherung` | Anzeige, Upload in Etappen |
| `auffaellig.py`, `eingabe.py`, `botschaft.py`, `sitzung.py` | verschieden | Alarm, „ist jemand da?“, Telegram, Archiv lesen |

Einstellungen liegen in `/etc/sicherung`, Zustand in `/var/lib/sicherung`, Einhängepunkte in `/run/sicherung`.
`sicherung.conf` wird auch von root eingelesen und darf deshalb nur Zuweisungen enthalten.

## Arbeiten
- `tests/pruefen.sh` vor jedem Commit. `./bauen.sh` prüft und packt.
- Kleine Commits, Deutsch. Größeres auf einem Branch.
- **Nie auf dem echten Rechner des Benutzers testen.** Das Programm formatiert Platten und verwaltet
  echte Archive. Testumgebung: `docs/testumgebung.md`.
- Keine neuen Ordner im Home des Benutzers.
