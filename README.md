# Restwell

[English](README.en.md)

Datensicherung für Ubuntu und seine Verwandten nach dem Prinzip „einrichten und vergessen“, auf Basis von
[restic](https://restic.net/). Mit Oberfläche und Befehlen fürs Terminal, eigenem Dienstbenutzer,
Trojaner-Alarm und Wiederherstellung des ganzen Systems.

**Stand: Beta.** Fassung 19 ist noch eine Testversion. Was getestet ist und was nicht, steht in
[docs/abnahme.md](docs/abnahme.md). Bitte nicht als einzige Sicherung benutzen und das Zurückholen selbst ausprobieren.

## Installieren

Auf dem Rechner, der gesichert werden soll, im Terminal:

```bash
cd "$(mktemp -d)" && wget -qO- https://codeload.github.com/sebion7125/restwell/tar.gz/refs/heads/main | tar xz && bash restwell-main/paket/install.sh
```

Den Rest macht der Assistent. Auf einem schon eingerichteten Rechner aktualisiert derselbe Befehl, Einstellungen und Archive
bleiben. Ab dann geht das auch im Programm: „Einstellungen“, „Update“ oder `sicherung.sh update`.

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
