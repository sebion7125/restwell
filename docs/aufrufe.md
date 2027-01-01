# Aufrufe anderer Programme

Was passiert, wenn ein anderes Programm scheitert, nur halb antwortet oder Erfolg meldet, ohne dass es stimmt? Jeder Aufruf gehört zu einer dieser Arten:
- **Pflicht**: Ohne Erfolg bricht der Vorgang ab, das Vorige bleibt.
- **Lücke**: Es geht weiter, aber der Benutzer erfährt, was fehlt, und die Sicherung gilt als unvollständig.
- **Offen**: nur beim Zurückholen. Steht am Ende unter „Noch offen“.
- **Verzichtbar**: Ein Fehler darf still bleiben. Hier steht, warum.

## Stand
| Datei | Bewertet |
|---|---|
| `sammeln.sh`, `wiederherstellen.sh` | vollständig gelesen, Testversion 36 |
| alle übrigen | nein. Einzelne Stellen sind geprüft, aber nicht die ganze Datei |

Neue Aufrufe in einer bewerteten Datei hier eintragen.

## Womit man rechnen muss
| Aufruf | Besonderheit |
|---|---|
| `restic backup` | 3: Stand entstanden, aber unvollständig |
| `tar --create` | 1: Dateien änderten sich dabei. Beim Entpacken bedeutet 1 etwas anderes |
| `tar x --wildcards MUSTER` | Fehler auch dann, wenn es zu einem Muster nichts gibt |
| `grep` | 1: kein Treffer, 2: Fehler |
| `systemctl is-active A B` | Erfolg, sobald einer läuft. Deshalb einzeln fragen |
| `docker pause`, `unpause` | Nach einer Zeitüberschreitung ist das Ergebnis offen. `unpause` meldet einen Fehler, wenn schon alles läuft. Es zählt `docker ps --filter status=paused` |
| `docker ps --filter status=running` | enthält Angehaltenes nicht, was der Benutzer selbst angehalten hat, bleibt also unberührt |
| `id -nG` | Fehler schon dann, wenn eine Gruppe keinen Namen mehr hat. Die übrigen stimmen |
| `pacman -Qqem` | 1 auch dann, wenn es nur keine gibt. Ein echter Fehler steht mit `error:` in der Fehlerausgabe |
| `snap list` | Fehler, wenn der Dienst abgeschaltet ist. Eine Lücke ist das nur, wenn es Snaps gibt |
| `benutzer.py liste` | Erfolg auch ohne lesbare Einstellungen, dann sind alle „offen“. Wer sich darauf verlässt, prüft vorher, ob `sicherung.conf` lesbar ist |

## `sammeln.sh`
| Was | Art |
|---|---|
| Paketlisten (`apt-mark`, `dpkg-query`, `apt`, `pacman`, `dnf`, `rpm`), `os-release`, Benutzernummer | Pflicht |
| `system-ausnahmen.txt` lesen | Pflicht, sonst käme mit, was der Benutzer ausgenommen hat |
| Liste der Systemdateien, Einpacken, Ablegen, Austauschen | Pflicht, Unlesbares und Verändertes ist eine Lücke |
| Weitere Benutzer, Gruppen, Dienste, Snap, Flatpak | Lücke, die vorige Liste bleibt |
| Docker: jede Abfrage, Anhalten, Ordner mit den Daten | Lücke |
| Docker: Fortsetzen | bis zu sechsmal, danach Hinweis im Bericht und neuer Versuch beim nächsten Lauf. Die Sicherung selbst gilt |
| `dpkg-repack` | verzichtbar: Das Paket steht in der Liste und erscheint beim Zurückholen als nicht verfügbar |
| Zuordnung Programm zu Paket, `AutoInstalled` von zypper, Dateien aus Paketen | verzichtbar: Es käme höchstens zu viel mit, oder der Umzug auf eine andere Distribution findet weniger und sagt das |
| Laufwerke, Kernel, Rechnername, Python-Umgebungen, Modelle, Flatpak des Benutzers | verzichtbar: nur zum Nachsehen |

## `wiederherstellen.sh`
| Was | Art |
|---|---|
| Archiv öffnen, Stände lesen, Arbeitsordner | Pflicht |
| Systemteil holen und entpacken | ohne ihn nur die eigenen Dateien, das wird gesagt |
| Pakete, Snap, Flatpak, Einstellungen, `fstab`, Ordner für Laufwerke, Gruppen, SELinux-Kennzeichen, Home, Benutzer, Dienste, Docker | Offen |
| Listen ins Home kopieren | Genannt wird der Ort, an dem die Liste wirklich liegt |
| Paketquellen übernehmen, `flatpak remote-add`, `zypper refresh` | verzichtbar: Fehlt eine Quelle, erscheinen ihre Programme unter „Noch offen“ |
| `daemon-reload`, `udevadm` | verzichtbar: Am Ende wird ohnehin ein Neustart verlangt |

Getestet in `tests/staende.sh` (gross, systemteil, wiederherstellen), mit echtem Docker in `tests/vm/docker.sh`.
