# Restwell

[English](README.en.md)

Datensicherung für Linux nach dem Prinzip „einrichten und vergessen“, auf Basis von
[restic](https://restic.net/). Mit Oberfläche und Befehlen fürs Terminal, eigenem Dienstbenutzer,
Trojaner-Alarm und Wiederherstellung des ganzen Systems.

<img src="docs/bilder/uebersicht.de.png" width="860" alt="Übersicht von Restwell: interne Platte, externe Platte und Cloud, alle drei in Ordnung, jeweils mit Zeit der letzten Sicherung und freiem Platz">

*Die Übersicht mit Beispieldaten.*

**Stand: offene Beta.** Fassung 19 ist noch eine Testversion. **Auf echten Rechnern ist sie bisher nur mit Kubuntu 26.04 erprobt.**
Bitte nicht als einzige Sicherung benutzen und das Zurückholen selbst ausprobieren. Einzelheiten zum Test:
[docs/abnahme.md](docs/abnahme.md).

## Wo es läuft

Nötig sind systemd und eine der Paketverwaltungen `apt`, `dnf`, `pacman` oder `zypper`. Fehlende Programme installiert Restwell selbst.

| System | Getestet |
|---|---|
| Kubuntu 26.04 | auf echten Rechnern, Laptop und Desktop |
| Ubuntu 26.04 | in virtuellen Maschinen: wie unten, dazu ein frisches System von einer externen Platte wiederhergestellt, mit Programmen aus Paketquellen, Snap und Flatpak |
| Ubuntu 24.04, Debian 13, Fedora 44, Arch, openSUSE Tumbleweed | in virtuellen Maschinen: installieren, sichern, Archiv prüfen, Dateien und ein Programm zurückholen, Restwell entfernen |
| andere mit diesen Paketverwaltungen, zum Beispiel Linux Mint | nein, müsste aber gehen |
| ohne systemd (Alpine, Void, Devuan), mit schreibgeschütztem System (Silverblue, SteamOS), NixOS, Windows | geht nicht |

Externe Platten, VeraCrypt und Cloud sind nur mit Ubuntu 26.04 getestet. Am besten passt die Oberfläche zu KDE.
Fehler und Erfahrungen bitte als [Issue](https://github.com/sebion7125/restwell/issues) melden, ohne Passwörter und persönliche Angaben.

## Installieren

Auf dem Rechner, der gesichert werden soll, im Terminal:

```bash
cd "$(mktemp -d)" && wget -qO- https://codeload.github.com/sebion7125/restwell/tar.gz/refs/heads/main | tar xz && bash restwell-main/paket/install.sh
```

Den Rest macht der Assistent. Auf einem schon eingerichteten Rechner aktualisiert derselbe Befehl, Einstellungen und Archive
bleiben. Ab dann geht das auch im Programm: „Einstellungen“, „Update“ oder `sicherung.sh update`.

Wieder entfernen: „Einstellungen“, „Entfernen“ oder `sicherung.sh deinstallieren`. Die Archive bleiben dabei immer liegen.

Alles Weitere in [paket/LIESMICH.md](paket/LIESMICH.md), Änderungen in [paket/AENDERUNGEN.md](paket/AENDERUNGEN.md).

| Ordner | Inhalt |
|---|---|
| `paket/` | das, was installiert wird |
| `docs/support.md` | Leitfaden für die Fehlersuche auf einem eingerichteten Rechner |
| `docs/` | Abnahme, Offenes, Schnittstellen, Testumgebung |
| `tests/` | Prüfungen, laufen auch vor jedem Packen |

Packen: `./bauen.sh` erzeugt `sicherung-NN.tar.gz`.

## Lizenz

[GNU General Public License 3](LICENSE) (GPL 3). Copyright 2026 sebion7125. Benutzen, ändern und weitergeben
ist erlaubt. Wer Restwell weitergibt, auch verändert, muss den Quellcode unter derselben Lizenz mitgeben. Benutzung auf eigene
Gefahr, ohne Gewährleistung.
