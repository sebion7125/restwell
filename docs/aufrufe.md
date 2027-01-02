# Aufrufe anderer Programme

Was passiert, wenn ein anderes Programm scheitert, nur halb antwortet oder Erfolg meldet, ohne dass es stimmt? Jeder Aufruf gehört zu einer dieser Arten:
- **Pflicht**: Ohne Erfolg bricht der Vorgang ab, das Vorige bleibt.
- **Lücke**: Es geht weiter, aber der Benutzer erfährt, was fehlt, und die Sicherung gilt als unvollständig.
- **Offen**: nur beim Zurückholen. Steht am Ende unter „Noch offen“.
- **Verzichtbar**: Ein Fehler darf still bleiben. Hier steht, warum.

## Zwei Regeln
1. **Eine gescheiterte Abfrage ist nie ein leeres oder gutes Ergebnis.** Es gibt Ja, Nein und Unbekannt, und Unbekannt zählt wie die vorsichtigere der beiden Antworten.
   Ein gescheiterter Aufruf kann auch schon etwas ausgegeben haben, das gültig aussieht, aber nicht vollständig ist. Erst kommt deshalb der Rückgabewert, dann zählt die Ausgabe.
   „Nach einem Fehler ist sie leer“ ist keine Begründung.
2. **Nachsehen allein genügt nicht, wenn sich der Zustand danach noch ändern kann.** Wer darauf etwas entscheidet, hält von vor dem Nachsehen bis nach dem Handeln eine Sperre. Wer sie nicht
   bekommt, fängt nicht an.

Jede von `tests/stellen.py` erkannte Sperre, Abfrage von Diensten, Platten und Einhängepunkten, Schleife über eine Datei und jedes erkannte `< <(befehl)` in `paket/` steht mit ihrer Bewertung in `tests/stellen.txt`. Kommt eine dazu oder ändert
sich ihre Zeile, scheitert `tests/pruefen.sh`, bis jemand sie bewertet hat (`tests/stellen.py nachtragen`). Für Schleifen gilt: Ein Lesefehler mittendrin sieht aus wie das Ende der Datei. Hängt etwas davon ab, wird die Datei erst ganz gelesen und der
Rückgabewert geprüft. Eine Stelle ist Datei, Funktion und Zeile, gleiche Zeilen zählen einzeln. Das ist ein Verzeichnis bekannter Aufrufmuster und keine Analyse des
Programms: Ein Aufruf in anderer Schreibweise fällt nicht auf, und ob eine Bewertung stimmt oder nach einer Änderung ringsum noch stimmt, muss ein Mensch ansehen.
`tests/abfragen.sh` lässt die Abfragen vor dem Formatieren, Abschalten, Aushängen und Schlafengehen einzeln scheitern.

## Wenn sich etwas nicht schreiben lässt
**Ein gescheitertes Schreiben darf nie dazu führen, dass Restwell weniger vorsichtig entscheidet als nach einem gelungenen.** Entscheidend ist, was danach auf der Platte steht,
denn der nächste Lauf kennt nur das. Eine spätere Schreibprobe beweist nicht, dass das Schreiben davor gelungen ist.

| Was sich nicht schreiben ließ | Was dann gilt |
|---|---|
| Liste, die zum Sichern nötig ist | Es wird nicht gesichert, sondern später nachgeholt |
| Vergleich vormerken (Trojaner-Alarm) | Es entsteht kein neuer Stand |
| Sperre vor der Archivprüfung | Es wird nicht geprüft und auf externen Platten nicht gelöscht |
| Schaden im Archiv, oder die Prüfung endet ohne Ergebnis | Die Sperre von vor der Prüfung bleibt liegen, bis dieselben Daten ohne Fehler geprüft sind |
| Programme, Dienste und Einstellungen beim Installieren | Alles Bisherige gilt weiter. Die Fassung kommt zuletzt, sonst fände die Suche nach Updates nichts mehr |
| Austausch der Sammlung festschreiben | Beide Sammlungen bleiben, nichts wird gelöscht |
| Neuer Stand, zum Beispiel weil die Platte mit dem Archiv voll ist | Auf diesem Ziel wird nichts gelöscht |
| Zurückgeholte Datei | Das Original bleibt |
| Zurückholen abschließen | Der Vorgang gilt als nicht abgeschlossen |
| Abschluss von `rechner.py` heißt schon fertig, die Platte hat es aber nicht bestätigt | Es heißt nicht „Fertig“, sondern ausdrücklich: nicht bestätigt |
| Liste der nicht übernommenen Zugriffsrechte | Der Ordner gilt als nicht geprüft und bleibt verschlossen |
| Neuer Cloud-Zugang | Die Cloud wird nicht benutzt, bis er übernommen ist |
| Was beim Einsammeln des Systems fehlt | Die neue Sammlung wird verworfen, die vorige bleibt |
| Übersicht, Zeitpunkt der letzten Sicherung | Das Vorige bleibt ganz stehen |
| Fortschritt, Merkzettel zum Nachholen, aufgehobene Telegram-Nachricht | Es geht weiter. Versprochen wird nur, was wirklich gespeichert ist |

## Stand
| Datei | Bewertet |
|---|---|
| `sammeln.sh`, `wiederherstellen.sh` | nach Gruppen, Testversion 36. Dass wirklich jede einzelne Stelle dabei ist, ist **nicht** nachgewiesen |
| alle | Sperren, Zustandsabfragen und `< <(befehl)`: jede Stelle einzeln, Testversion 38 |
| alle übrigen Aufrufe | **nein**. Einzelne Stellen sind geprüft, aber nicht vollständig. Das betrifft vor allem `restic`, `rclone`, `python3` und Dateibefehle, und die meisten Aufrufe in Python |

## Womit man rechnen muss
| Aufruf | Besonderheit |
|---|---|
| `restic backup` | 3: Stand entstanden, aber unvollständig |
| `tar --create` | 1: Dateien änderten sich dabei. Beim Entpacken bedeutet 1 etwas anderes |
| `tar x --wildcards MUSTER` | Fehler auch dann, wenn es zu einem Muster nichts gibt |
| `restic check --read-data-subset=n/t` | Dieselben Zahlen treffen immer dieselben Pakete, auch nach neuen Sicherungen. Bei einer Größe oder Prozentangabe ist die Auswahl jedes Mal zufällig |
| `umbenennen` in `dateien.py` | Ein Fehler kann auch erst nach dem Umbenennen auftreten. Was gilt, zeigt nur ein Blick auf die Ordner |
| `fsync` | Linux meldet einen Schreibfehler über dieselbe geöffnete Datei nur einmal. Ein zweites `fsync` gelingt dann, ohne etwas zu beweisen. `syncfs` meldet, was seit dem Öffnen schiefging (Linux ab 5.8) |
| `… \| grep -q` mit `pipefail` | grep hört beim ersten Treffer auf, das Programm davor wird dann abgebrochen, und der Treffer gilt als Fehlschlag. Stattdessen mit `grep -c` zählen. `tests/pruefen.sh` lehnt es ab |
| `grep` | 1: kein Treffer, 2: Fehler |
| `systemctl is-active A B` | Erfolg, sobald einer läuft. Deshalb einzeln fragen |
| `docker pause`, `unpause` | Nach einer Zeitüberschreitung ist das Ergebnis offen. `unpause` meldet einen Fehler, wenn schon alles läuft. Es zählt `docker ps --filter status=paused` |
| Docker und wer angehalten hat | Docker sagt es nicht. Fortgesetzt wird nur, was es Restwell bestätigt hat, oder im selben Lauf, was Restwell gerade erst angefragt hat. Sonst entscheidet der Benutzer. Hat Docker das Anhalten abgelehnt, setzt Restwell nie fort. Grenze: Bleibt die Antwort aus und hält der Benutzer in genau diesem Augenblick selbst an, setzt Restwell auch das fort |
| Docker und Neustart | Nach einem Neustart des Rechners ist nichts mehr angehalten. Die Merkliste nennt deshalb den Rechnerstart und muss keinen Stromausfall überstehen. Das gilt nur für Docker auf demselben Rechner. Ein anderes wird nicht unterstützt |
| `docker ps --filter status=running` | enthält Angehaltenes nicht, was der Benutzer selbst angehalten hat, bleibt also unberührt |
| `id -nG` | Fehler schon dann, wenn eine Gruppe keinen Namen mehr hat. Deshalb `id -G` und jede Nummer einzeln mit `getent group`: 2 heißt ohne Namen, alles andere ist ein Fehler |
| `pacman -Qqem` | 1 ohne jede Ausgabe, wenn es keine gibt. Nur Warnungen sind daneben erlaubt |
| Umleitung und `<<<` | Brauchen freien Platz im Arbeitsordner, `<<<` bei langen Texten auch. Scheitert das, läuft der Befehl gar nicht oder die Datei ist leer. Was für eine Entscheidung zählt, geht deshalb über eine Variable oder Pipe |
| `befehl > DATEI` | 1 auch dann, wenn sich die Datei nicht anlegen ließ und `befehl` nie lief |
| `find` | Ein einziger unlesbarer Ordner genügt für 1. Fremde Laufwerke und gerade Gelöschtes zählen nicht |
| `while ... done < <(befehl)` | Der Fehler von `befehl` geht verloren. Erst in eine Variable oder Datei lesen und prüfen |
| `snap list` | Fehler, wenn der Dienst abgeschaltet ist. Eine Lücke ist das nur, wenn es Snaps gibt |
| `benutzer.py liste` | Erfolg auch ohne lesbare Einstellungen, dann sind alle „offen“. Wer sich darauf verlässt, nimmt `liste streng` |

## `sammeln.sh`
| Was | Art |
|---|---|
| Arbeitsordner, Paketlisten (`apt-mark`, `dpkg-query`, `apt`, `pacman`, `dnf`, `rpm`), `os-release`, Benutzernummer | Pflicht |
| `system-ausnahmen.txt` lesen | Pflicht, sonst käme mit, was der Benutzer ausgenommen hat |
| Liste der Systemdateien, Einpacken, Ablegen, Austauschen | Pflicht, Unlesbares und Verändertes ist eine Lücke |
| Weitere Benutzer, Gruppen, Dienste, Snap, Flatpak | Lücke, die vorige Liste bleibt |
| Listen der Modelle und Python-Umgebungen | Lücke: Nur sie sagen, was bewusst nicht gesichert ist |
| Docker: jede Abfrage, Anhalten, Ordner mit den Daten | Lücke |
| Docker: Fortsetzen | bis zu sechsmal, danach Hinweis im Bericht und neuer Versuch beim nächsten Lauf. Die Sicherung selbst gilt |
| `dpkg-repack` und die Abfrage dazu | Lücke: Ohne die Kopie lässt sich das Programm nicht zurückholen. Eine ältere Kopie bleibt |
| Zuordnung Programm zu Paket | verzichtbar, was das Programm angeht. Ließ sich die Liste nicht ganz schreiben: Lücke |
| Freier Platz und Größe der Docker-Daten | Lücke: Ohne beides wird nichts angehalten |
| `AutoInstalled` von zypper, Dateien aus Paketen | verzichtbar: Es käme höchstens zu viel mit, oder der Umzug auf eine andere Distribution findet weniger und sagt das |
| Laufwerke, Kernel, Rechnername, Flatpak des Benutzers | verzichtbar: nur zum Nachsehen. Nicht schreiben zu können bricht trotzdem ab, damit nichts halb daliegt |

## `wiederherstellen.sh`
| Was | Art |
|---|---|
| Archiv öffnen, Stände lesen, Arbeitsordner | Pflicht |
| Systemteil holen und entpacken | ohne ihn nur die eigenen Dateien, das wird gesagt |
| Pakete, Snap, Flatpak, Einstellungen, `fstab`, Ordner für Laufwerke, Gruppen, SELinux-Kennzeichen, Home, Benutzer, Dienste, Docker | Offen |
| Listen und alte Einstellungen lesen | Offen |
| Listen ins Home kopieren | Genannt wird der Ort, an dem die Liste wirklich liegt |
| Paketquellen übernehmen, `flatpak remote-add`, `zypper refresh` | verzichtbar, weil danach jedes gewünschte Programm einzeln nachgesehen wird. Fehlt eine Quelle, stehen ihre Programme unter „Noch offen“ |
| `daemon-reload`, `udevadm` | verzichtbar: Am Ende wird ohnehin ein Neustart verlangt |

Getestet in `tests/staende.sh` (gross, systemteil, wiederherstellen), mit echtem Docker in `tests/vm/docker.sh`.
