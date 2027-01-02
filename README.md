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

## Verschlüsselung

Alle Archive sind normale restic-Archive und damit immer verschlüsselt, auf internen und externen Platten und in der Cloud. Verschlüsselt
wird auf deinem Rechner, bevor etwas hochgeladen wird. Der Cloud-Anbieter sieht weder Inhalte noch Dateinamen.

Das Passwort liegt auf dem Rechner, damit die Sicherungen von selbst laufen. Lesen können es nur root und der eigene Dienstbenutzer.
**Ohne das Passwort kommt niemand mehr an die Daten, auch du nicht.** Deshalb gibt es ein Notfallblatt zum Ausdrucken. Die Archive
lassen sich auch ohne Restwell öffnen, dafür genügen restic und das Passwort.

## Wie Restwell entsteht

Restwell ist aus meinem eigenen Bedarf entstanden, nicht aus einem einzelnen Prompt. Den größten Teil von Code, Tests und Texten schreibt
Claude, eine KI von Anthropic. Was das Programm können muss, wo seine Grenzen liegen und welcher Entwurf gebaut wird, entscheide ich.
Bevor ich die erste Fassung installiert habe, haben wir sie durchgesprochen: Verschlüsselung und Schlüssel, Aufbewahrung, Schutz vor
Trojanern, Wiederherstellung. Seitdem läuft es auf meinen Rechnern mit meinen Daten, und was dort auffällt, ändert den Entwurf.

Einige Beispiele:

- **Kein root für die Sicherung.** Um das Passwort vor anderen Programmen zu verstecken, schlug Claude einen Dienst mit root-Rechten vor.
  Das wollte ich nicht. Jetzt sichert ein eigener Benutzer mit genau einem Sonderrecht: alles lesen. Root haben nur die Teile, die es
  wirklich brauchen, und normale Programme können sie nicht verändern.
- **Das Passwort bleibt beim Dienst.** Ein Dienst, der es auf Anfrage herausgibt, schützt nichts. Ohne Linux-Passwort lassen sich
  deshalb nur feste, harmlose Aufträge auslösen.
- **Updates lassen Einstellungen in Ruhe.** Anfangs fragte der Installer, ob er sie ersetzen soll, und die falsche Antwort hätte
  eingetragene Platten vergessen. Ich habe nachgehakt, seitdem bleiben sie immer erhalten.
- **Eine ehrliche Anzeige.** Meine Vorgabe: Gemessenes und Geschätztes unterscheiden und kein künstliches Weiterlaufen. Geht nichts hoch,
  steht der Balken. Reichen die Messwerte nicht, steht dort „wird ermittelt“ statt einer erfundenen Restzeit.
- **Nachts wecken, aber niemanden stören.** Auf Wunsch wacht der Rechner zum Sichern auf und schläft danach wieder ein, außer jemand hat ihn
  inzwischen benutzt.
- **Bewusst weggelassen.** Kein Windows, und interne verschlüsselte Laufwerke richtet der Assistent nicht ein. Über Telegram kann man
  Berichte und Sicherungen anstoßen, aber nichts löschen, zurückholen oder einstellen.

Die festen Regeln stehen in [CLAUDE.md](CLAUDE.md), die Zusagen an eigene Skripte in [docs/schnittstellen.md](docs/schnittstellen.md).

**Wer den Code prüft:** Claude prüft sich nicht nur selbst. Regelmäßig sieht sich ChatGPT Astra von OpenAI den Code an, seltener und als
zusätzlicher Blick auch Qwen Flash Next 3.8 von Alibaba. Beide suchen Fehler, schreiben aber nicht am Programm mit. Die Funde von Qwen
fasst meist ChatGPT mit den eigenen zusammen. Was gefunden wird, prüft Claude
nach und behebt es, möglichst mit einem Test, der ohne die Korrektur scheitert. Diese Prüfungen (Reviews) sind damit zumindest teilweise
unabhängig: Die Prüfer haben den Code nicht geschrieben. Ganz unabhängig sind sie nicht, denn auch sie sind KI und können dasselbe
übersehen, und die Aufträge und Zusammenfassungen dafür kommen zum Teil von Claude und mir.

**Was das nicht heißt:** Ich habe nicht jede Zeile Code selbst gelesen, und eine Prüfung durch Fachleute gab es bisher nicht.
Deshalb wird viel ausprobiert, auch der Ernstfall: Abbrüche mitten im Upload, falsche Passwörter, ein frisches System aus der Sicherung.
Was geprüft ist und was nicht, steht in [docs/abnahme.md](docs/abnahme.md), die Tests liegen in [tests/](tests). Über Hinweise von
Leuten, die den Code lesen, freue ich mich, besonders zu Rechten, Löschen und Wiederherstellen.

## Wo es läuft

Nötig sind systemd und eine der Paketverwaltungen `apt`, `dnf`, `pacman` oder `zypper`. Fehlende Programme installiert Restwell selbst.

| System | Getestet |
|---|---|
| Kubuntu 26.04 | auf echten Rechnern, Laptop und Desktop |
| Ubuntu 26.04 | in virtuellen Maschinen: wie unten, dazu ein frisches System von einer externen Platte wiederhergestellt, mit Programmen aus Paketquellen, Snap und Flatpak |
| Ubuntu 24.04, Debian 13, Fedora 44, Arch, openSUSE Tumbleweed | in virtuellen Maschinen: installieren, sichern, Archiv prüfen, das Home und Programme auf einem frischen System zurückholen, Restwell entfernen |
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
