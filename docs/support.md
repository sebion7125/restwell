# Support: Leitfaden für die Fehlersuche

Für alle, die jemandem mit einem eingerichteten Rechner helfen, auch für einen KI-Assistenten. Erst `CLAUDE.md` lesen, dann
`paket/LIESMICH.md` (Bedienung), dann das hier. Was getestet ist und was nicht, steht in `docs/abnahme.md`.

## Regeln
1. **Dort liegen echte Daten.** Erst nur lesen, dann erklären, dann mit Zustimmung ändern. Nichts zum Ausprobieren.
2. **Nie ohne ausdrückliche Zustimmung des Besitzers:** `platte-neu` und `intern-neu` (löschen die ganze Platte), `restic forget`,
   `prune`, `unlock` (alte Sperren entfernt Restwell vor jedem Lauf selbst), `init`, `rclone delete`/`purge`, Löschen eines Ordners `restic-archiv`, `entwarnung`, `schluessel-weg`.
3. **Geheimnisse nie zeigen lassen oder abfragen:** restic-Passwort, `/etc/sicherung/passwort`, `cloud.env`, `rclone.conf`,
   `telegram.env`, das Notfallblatt. `passwort-zeigen` und `notfallblatt` nur der Besitzer selbst, die Ausgabe behält er.
4. **Quellnamen nicht umbenennen,** sonst finden Vergleich und Aufbewahrung die alten Stände nicht mehr.
5. Skripte unter `/usr/local` nicht von Hand ändern. Fehler im Repo beheben, prüfen, neues Paket installieren.
6. Protokolle können Ordnernamen enthalten. Nichts davon ins Repo übernehmen.

## Zuerst fragen
- Was sollte passieren, was passiert stattdessen, seit wann? Wortlaut der Meldung oder ein Bild
- Ist das restic-Passwort außerhalb des Rechners notiert? **Wenn nicht, zuerst das erledigen** (Notfallblatt drucken)

## Lage erfassen (liest nur, auf dem betroffenen Rechner)

    cat /usr/local/lib/sicherung/paket/fassung             oder: sicherung.sh fassung (ab Testversion 13)
    sicherung.sh platten
    sicherung.sh schutz                                    fragt nach dem Linux-Passwort
    systemctl list-units --all 'sicherung-*'
    systemctl list-timers 'sicherung-*'
    journalctl -u 'sicherung-*' -n 80 --no-pager
    tail -n 20 /var/lib/sicherung/anzeige/meldungen
    lsblk -o NAME,FSTYPE,LABEL,PARTUUID,MOUNTPOINTS
    df -h
    sicherung.sh liste [ZIEL]                              vorhandene Stände, fragt nach dem Linux-Passwort

Einzelner Auftrag: `journalctl -u sicherung-cloud`, `-u sicherung-taeglich`, `-u 'sicherung-extern@*'`.

## Wo liegt was
| Ort | Inhalt |
|---|---|
| `/etc/sicherung/` | Einstellungen, Listen, Geheimnisse. `sicherung.conf` darf nur Zuweisungen enthalten |
| `/var/lib/sicherung/anzeige/` | Zustand für die Oberfläche: `status.json`, `status-cloud.json`, `meldungen`, `alarm`, `cloud-wartet` (Grund), `cloud-pause`, `cloud-unfertig`, `taeglich-offen` |
| `/var/lib/sicherung/status/` | Merker des Dienstes |
| `/run/sicherung/` | Einhängepunkte, `h` ist das Archiv der internen Platte, `extern` die externe |
| `/usr/local/lib/sicherung/`, `/usr/local/sbin/sicherung-*` | Programme, nach jedem Update ersetzt |
| `/etc/fstab` | Eintrag für eine interne Platte mit eigenen Dateien, Kopie davor: `/etc/fstab.vor-sicherung` |

## Typische Fälle
| Anzeichen | Ursache | Abhilfe |
|---|---|---|
| Installer: „Es läuft gerade ein Auftrag“, obwohl nichts läuft | Archiv ist unter „Zurückholen“ noch geöffnet | dort „Schließen“ oder Oberfläche beenden |
| Cloud „wartet“ | Akkubetrieb oder Handy-Hotspot | Normal. Netzteil oder WLAN, sonst „Jetzt sichern“. Dauerhaft: „Einstellungen“, „Cloud“ |
| Cloud pausiert | jemand hat eine Pause gesetzt, sie übersteht Neustarts | `sicherung.sh cloud-weiter` |
| „kommt seit einem Tag nicht voran“ | Netz, abgelaufene Anmeldung oder voller Speicher | `sicherung.sh cloud-test`, Protokoll lesen, siehe unten |
| Externe Platte: „ist noch etwas geöffnet“ | offene Datei oder Terminal in einem Ordner der Platte | schließen, noch einmal starten |
| Externe Platte nach der Sicherung verschwunden | wird absichtlich abgeschaltet | ab- und wieder anstecken oder `sicherung.sh suchen` |
| Interne Platte in Dolphin nicht mehr am alten Ort | liegt jetzt unter `/mnt/NAME` | dort öffnen. Der Ordner `restic-archiv` ist absichtlich verdeckt |
| Interne Platte „ohne Schreibrecht“ oder nicht eingehängt | Windows nicht ganz heruntergefahren (Schnellstart) oder Dateisystem beschädigt | Windows ganz herunterfahren, Schnellstart aus. `sudo dmesg` lesen. Reparieren nur mit Zustimmung |
| Trojaner-Alarm | viele geänderte Dateien, oft eigenes Aufräumen | `sicherung.sh alarm`, mit dem Besitzer durchgehen. **Externe Platte bis dahin nicht anstecken.** `entwarnung` erst, wenn er die Änderungen erklären kann |
| „Prüfung nicht möglich“ oder „NICHT GEPRÜFT“ | Archiv gesperrt, keine Verbindung oder falsches Passwort. Sagt nichts über den Zustand | Grund steht dahinter. Beheben, dann `sicherung.sh pruefen ZIEL` |
| „ARCHIV BESCHÄDIGT“ oder „FEHLGESCHLAGEN: Archivprüfung“ | beschädigtes Archiv, oft eine sterbende Platte | nichts löschen, nichts reparieren. Zuerst ein zweites Ziel sichern, dann `sudo smartctl -a /dev/sdX` |
| Ordner fehlen in der Cloud | `cloud.txt` nennt deutsche Ordnernamen, das System ist anders eingestellt | „Einstellungen“, „Cloud-Auswahl“ |

## Google-Anmeldung abgelaufen
Erkennbar an `invalid_grant` oder `token expired` im Protokoll. Häufigster Grund: Die eigene Google-App wurde nicht
veröffentlicht, dann gilt die Anmeldung nur eine Woche (`paket/LIESMICH.md`, „Cloud: Google Drive“, Schritt 4).

Der Dienst benutzt eine **Kopie** des rclone-Zugangs. Welcher es ist, zeigt `sicherung.sh platten` unter „Cloud“
(`rclone:NAME:ORDNER`). Steht NAME auch in `sicherung.sh rclone-liste`, dort erneuern und wieder übernehmen:

    rclone config reconnect NAME:
    sicherung.sh rclone-uebernehmen NAME ORDNER            ORDNER genau wie bisher, sonst wird restic-archiv genommen
    sicherung.sh cloud-test

Steht er dort nicht, wurde er vom Programm selbst angelegt: `sicherung.sh rclone-neu` mit derselben Client-ID.

**Dieselbe Client-ID behalten.** Ein Zugang aus `rclone-neu` sieht nur Dateien, die mit derselben Client-ID angelegt wurden.
Mit einer anderen wirkt das vorhandene Archiv verschwunden, obwohl es noch da ist. Dann kein neues anlegen.

## Update und Rückweg
- Update: „Einstellungen“, „Update“ oder `sicherung.sh update`. Von Hand: Paket entpacken, darin `bash install.sh`. Einstellungen und Archive bleiben
- Rückweg auf Fassung 18: `docs/abnahme.md`, letzter Abschnitt. Geht nur auf Rechnern, die vorher Fassung 18 hatten
- Entfernen: „Einstellungen“, „Entfernen“ oder `sicherung.sh deinstallieren`. Archive bleiben immer liegen. Nur vorübergehend abschalten: „Einstellungen“, „Zeitplan“, alle Haken weg

## Daten zurückholen
Zuerst über die Oberfläche („Zurückholen“), sie überschreibt nie etwas. Rechner kaputt: `paket/LIESMICH.md`, „Nur einzelne Daten
zurückholen“ und „Linux neu aufsetzen“. Während einer Rettung nichts auf das Archiv schreiben und nichts aufräumen.
