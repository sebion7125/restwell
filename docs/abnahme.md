# Abnahme von Fassung 19

Stand 28.12.2026, Testversion 17. **Echt** heißt: auf einem Laptop mit Kubuntu 26.04. **Nachgestellt** heißt: in virtuellen
Maschinen mit Ubuntu 26.04, echtem systemd und echtem VeraCrypt (`docs/testumgebung.md`). Auf einem echten
Desktop mit mehreren Laufwerken lief Fassung 19 noch nicht.

## Echt
- Installation und Einrichtung über den Assistenten der Oberfläche
- Sicherung auf eine interne NTFS-Platte mit eigenen Dateien, Wiederherstellung davon
- Upload nach Google Drive über rclone, mit sehr wenigen Daten
- Handy-Hotspot erkannt, der Upload wartet
- Update von Testversion 13 auf 14 über den Knopf in der Oberfläche, direkt von GitHub
- Neustart mit Testversion 13: läuft danach ohne Eingriff weiter
- Stichproben aus allen eingerichteten Sicherungen zurückgeholt und alle Archive vollständig geprüft (Angabe des Benutzers,
  mit welcher Testversion ist nicht festgehalten)

## Nachgestellt
Desktop: Laufwerke D und H mit VeraCrypt, F mit ext4, Cloud über SFTP.

Mit Testversion 17 (Zwischenstände davon), im laufenden Dienst:
- Frisches System mit englischer Spracheinstellung: Installation, Assistent im Terminal über einen fertigen Plan, tägliche
  Sicherung auf die Systemplatte, Bericht und `sicherung.sh schutz` erscheinen auf Englisch. Umschalten auf Deutsch wirkt auch auf
  Dienste und Meldungen
- Neueinrichtung auf diesem System: Cloud-Auswahl und Köderdatei liegen in `Documents`, nicht in `Dokumente`
- Wechsel von Fassung 18 bei englischer Spracheinstellung: Restwell bleibt Deutsch, danach tägliche Sicherung und externe Platte
  ohne Alarm, Archivprüfung ohne Fehler
- Englische Oberfläche und Assistent nur anhand von Bildern mit Beispieldaten durchgesehen

Mit Testversion 16, im laufenden Dienst (interne Platte und Cloud, Rückgabe 3 von restic nachgestellt):
- Übersicht und Bericht nennen den letzten vollständigen Stand und getrennt davon den neueren unvollständigen. Nach dem nächsten
  vollständigen Lauf ist alles wieder normal
- Wechsel von Fassung 18 mitten im ersten großen Upload (160 MB, Ziel SFTP): Der Upload läuft im selben Dienstlauf weiter und wird
  fertig. In einer zweiten Maschine danach abgebrochen und von Hand fortgesetzt, die Zwischenstände werden weiter benutzt.
  Einstellungen und Listen unverändert, danach tägliche Sicherung ohne Alarm, Archivprüfung ohne Fehler

Mit Testversion 13:
- Installation über den entpackten Repo-Ordner und Update mit `sicherung.sh update` samt Passwortabfrage. Einstellungen und
  Listen bleiben bytegleich. Das Repo war dabei eine lokale Datei. Eine Verbindung mit falschem Zertifikat wird abgelehnt

Mit Testversion 12, im laufenden Dienst:
- Unvollständiger Stand (Rückgabe 3 von restic nachgestellt) wird gekennzeichnet und verdrängt keinen vollständigen
- Scheitert die Sicherung einer Quelle auf die interne Platte, vergleicht die externe diese Quelle selbst: Alarm bei 6000
  gelöschten Dateien (Grenze 5000). Bis Testversion 11 blieb er aus
- Abbruch mitten in einem großen Lauf (Grenze für den Test auf 60 MB verkleinert), auf die interne Platte und in die Cloud:
  Der Zwischenstand enthält die Dateien bis dahin, der nächste Lauf wird vollständig, danach sind die Zwischenstände weg

Nur einzeln mit restic geprüft (`tests/staende.sh`): Zwischenstände nach einem unvollständigen Ende (Testversion 16), mehrere Rechner in einem Archiv, Austausch des Systemteils während einer
Sicherung, Auswahl der passenden Stände in `wiederherstellen.sh`

Mit Testversion 11, im laufenden Dienst (Zusagen aus `docs/schnittstellen.md`):
- `sicherung-helfer` ohne Passwort: `anmelden` (richtig 0, falsches Passwort 3), `abmelden` (verweigert während eines
  Auftrags), `stoppen taeglich`, `cloud-pause`
- Abgebrochene tägliche Sicherung (`stoppen` und `systemctl stop`) startet nicht gleich wieder. Bis Testversion 10 konnte sie
  das nach wenigen Minuten, wenn sie vorher schon länger als eine Viertelstunde lief
- Nach Abbruch und Neustart: ohne Laufwerke kein Start und keine Meldung, nach dem Einhängen wird sie nachgeholt

Mit Testversion 10, im laufenden Dienst:
- Update von Testversion 9: die Ausschlussliste bleibt unverändert
- Trojaner-Alarm: 6000 gelöschte Dateien im Zwischenspeicher einer Snap-App lösen keinen Alarm aus, 5191 gelöschte Dokumente
  schon (Grenze 5000)
- Übersicht: Der freie Platz der internen Platte (eigener Einhängepunkt, VeraCrypt) stimmt sofort nach dem Füllen und Löschen

Mit Testversion 9:
- Update von Fassung 18, während ein Upload läuft: Der Upload wird im selben Lauf fertig, Listen und Zeitplan bleiben
- danach täglich, Cloud und extern (ext4 und VeraCrypt): kein Fehlalarm, die Stände knüpfen an die alten an
- `sicherung.sh schutz` ohne ❌
- Rückweg auf Fassung 18 (siehe unten): Einstellungen bytegleich, täglich und Cloud sichern weiter ins selbe Archiv
- danach erneut auf Fassung 19: Übernahme klappt wieder
- Neustart, danach die tägliche Sicherung, und zweites Update: Einstellungen und Listen bleiben bytegleich
- Aufräumen in der Cloud mit `CLOUD_BEHALTEN=(--keep-daily 1)`: ein Stand je Quelle bleibt, der Platz wird freigegeben, das
  Archiv ist danach fehlerfrei. Nur über SFTP geprüft, nicht mit Google Drive
- Notfallblatt im Terminal enthält das eingerichtete Passwort, im Systemprotokoll taucht es nicht auf

Mit früheren Testversionen, seitdem nicht wiederholt:
- frisches System nur mit interner Platte, Assistent im Terminal
- interne Platte als NTFS, neu formatiert und auf der Systemplatte, externe Platte mit FAT32
- Köder- und Mengen-Alarm, Entwarnung, Probe, Bericht
- Nachholen nach Abbruch, Warten ohne Laufwerke, auf Akku und im getakteten Netz
- Standby mitten im Upload
- Wiederherstellung des Home auf einem zweiten System

## Nicht getestet
- Trojaner-Alarm beim echten Update eines Programms mit großem Zwischenspeicher
- neue Ausschlüsse für Zwischenspeicher in einer frisch eingerichteten Liste, nur einzeln mit restic geprüft (`tests/alarm.sh`)
- frischer freier Platz bei einem Archiv auf der Systemplatte, nur mit Attrappen geprüft (`tests/platz.sh`). Bei einer Platte,
  die der Helfer über die PARTUUID einhängt, bleibt der Wert bis zu einer Stunde alt: Der Benutzer kommt dort nicht heran
- echter Desktop mit mehreren Laufwerken, Hetzner Storage Box, Wecken aus dem Standby auf echter Hardware
- Google Drive mit großen Datenmengen, bei vollem Speicher und nach abgelaufener Anmeldung
- externe Platte am Laptop mit Testversion 11 oder neuer
- Einstellungen `EXTERN_FRAGEN` und `EXTERN_ABSCHALTEN` mit einer echten Platte
- Ausdruck auf Papier. Als PDF nur mit Beispielpasswort geprüft
- vollständige Wiederherstellung samt Systemteil auf echter Hardware
- Berichte und Befehle über Telegram
- andere Cloud-Anbieter (S3, Backblaze), Bedienung der englischen Oberfläche auf einem echten Rechner

## Rückweg auf Fassung 18
Archive bleiben unverändert lesbar. Was seit dem Update eingestellt wurde, geht dabei verloren.
1. `sudo cp /etc/sicherung/sicherung.conf.fassung-18.bak /etc/sicherung/sicherung.conf`
2. im entpackten Paket von Fassung 18: `bash install.sh`
3. `sicherung.sh schutz`
