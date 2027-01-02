# Restwell: Datensicherung mit restic

Alle Befehle laufen auf dem Rechner, der gesichert wird.

## Schnellstart

Wo Restwell nach deinem Linux-Passwort fragt, ist das Passwort gemeint, mit dem du dich anmeldest. Ausnahme: openSUSE verlangt im Terminal
ab Werk das Passwort des Verwalters (root). In der Frage steht dann „root“.

1. Paket entpacken und darin `bash install.sh` starten. Es fragt nur nach deinem Linux-Passwort.
2. Die Oberfläche öffnet sich mit dem Einrichtungsassistenten: Was, wohin, Passwort, fertig.
   Ohne grafische Oberfläche: `sicherung.sh einrichten`
3. Am Ende gleich die erste Sicherung und die Probe-Wiederherstellung starten.

**Ohne das restic-Passwort sind alle Sicherungen verloren.** Außerhalb des Rechners aufbewahren.
Es liegt zwar auch bei den gesicherten Systemeinstellungen im Archiv, aber daran kommst du nur mit eben diesem Passwort. Nach einem
Wechsel steht in älteren Sicherungsständen noch das alte.

## Update

„Einstellungen“, „Update“, „Nach Update suchen“, oder im Terminal `sicherung.sh update`. Beides zeigt erst die Änderungen und
installiert nur auf Wunsch, mit deinem Linux-Passwort. Von selbst wird nie gesucht oder installiert. Geladen wird das
öffentliche Repo von GitHub über HTTPS. Welche Fassung läuft, zeigt `sicherung.sh fassung`.

Einstellungen, Listen und Archive bleiben, und ein laufender Upload in die Cloud läuft weiter. Von Hand geht es genauso:
neues Paket entpacken, wieder `bash install.sh`.

## Entfernen
„Einstellungen“, „Entfernen“, oder im Terminal `sicherung.sh deinstallieren`. Beides verlangt dein Linux-Passwort.
- **Archive bleiben immer liegen**, auf Platten, in der Cloud und auf der Systemplatte (`/var/lib/sicherung/archiv`). Öffnen
  lassen sie sich auch ohne Restwell, mit restic und dem Passwort.
- Einstellungen und Passwort bleiben, wenn du nichts anderes wählst. Eine neue Installation macht dann dort weiter.
- Willst du auch sie löschen, musst du vorher das restic-Passwort eingeben. Ohne dieses Passwort sind alle Archive verloren.
- Läuft noch eine Sicherung oder ein Upload, wird nichts entfernt.
- Es bleiben: installierte Pakete wie restic und rclone, veränderte Köderdateien, eingehängte Platten in `/etc/fstab` und der Schlüssel beim Cloudanbieter.

## Sprache

„Einstellungen“, „Sprache / Language“ oder `sicherung.sh sprache en`, zurück mit `sicherung.sh sprache de`. Das gilt für Oberfläche,
Terminal, Berichte und Telegram. Befehle und Dateien heißen in jeder Sprache gleich. Telegram versteht die deutschen Wörter immer.

## Was wohin gesichert wird

**Quellen:** immer dein Home, dazu beliebig viele Ordner oder Laufwerke, jeweils mit einem kurzen Namen.
Systemeinstellungen, Paketlisten, VeraCrypt-Container und deine Ausnahmen kommen von selbst mit.

**Ziele:** eins ist nötig, zwei verschiedene sind besser. Alle lassen sich jederzeit dazunehmen und entfernen.

| Ziel | Auslöser | Schützt vor | Aufbewahrung |
|---|---|---|---|
| Externe Platte (`extern`) | Einstecken | Defekt, Diebstahl des Rechners, Trojanern (wenn sie danach abgezogen wird) | jeder Tag, unbegrenzt |
| Cloud (`cloud`) | täglich | Defekt, Diebstahl, Brand | es wird nichts gelöscht, außer du stellst es ein |
| Interne Platte (`taeglich`), freiwillig | täglich | versehentlichem Löschen und Überschreiben | 60 Tage täglich, danach ein Stand pro Monat |

Verpasste und unterbrochene Sicherungen werden nachgeholt, sobald der Rechner läuft, du angemeldet bist und die nötigen
Laufwerke da sind. Gewartet wird nur auf Laufwerke, die der Auftrag wirklich braucht.

**Laufwerke im Home:** Ist in einem gesicherten Ordner ein anderes Laufwerk eingehängt oder liegt dort ein Btrfs-Unterlaufwerk (ein abgetrennter Bereich),
kommt es auf Platten nicht von selbst mit. Restwell nennt es in der Meldung, im Wochenbericht und im Assistenten. Sicherst du
es nur auf eine deiner Platten, warnt es nicht jedes Mal. In der Übersicht und im Wochenbericht steht dann bei den anderen „Nicht dabei“. Sonst füge es als eigenen Ordner hinzu, oder
trage es in die Liste ein, was nicht gesichert wird, dann verschwindet der Hinweis.

**Sehr große Dateien außerhalb des Homes** (über 1000 MB in `/opt`, `/usr/local`, `/srv` und `/etc`) und Modelldateien kommen nicht mit. Restwell nennt sie
ebenfalls. Sollen sie mit, trage sie in `trotzdem-sichern.txt` ein.

**Mehrere Rechner in einem Archiv:** Jeder räumt nur seine eigenen Stände auf. Benennst du einen Rechner um, bleiben die Stände unter dem alten Namen deshalb
für immer liegen, bis du sie selbst löschst.

Laufen an einem Tag mehrere Sicherungen auf dieselbe Platte, bleibt der letzte Stand des Tages. Ausnahme: Was du vor dem
Zurückdrehen von Einstellungen mit „Zuerst sichern“ gesichert hast, löscht Restwell nie von selbst. Es belegt also dauerhaft Platz. Loswerden kannst du es mit restic
(Befehle unter „Nur einzelne Daten zurückholen“): `snapshots --tag vor-zurueckdrehen` zeigt diese Stände, `forget KENNUNG --prune` löscht einen davon endgültig. Nicht gesichert werden
Modelldateien, Zwischenspeicher, `.venv`, `node_modules` und Ähnliches (siehe `ausschluss.txt`).

## Interne Platte

Freiwillig. Jeden Tag ein Stand auf eine zweite Platte im Rechner. Das ist mehr als eine Spiegelung: Alte Fassungen bleiben
erhalten, und jeden Tag wird mit dem Vortag verglichen und vor Trojanern gewarnt. Sie ersetzt keine externe Platte.

In der Oberfläche: „Interne Platte einrichten ...“. Im Terminal:

    sicherung.sh intern-neu intern SERIENNUMMER home        formatieren (LÖSCHT ALLES) und eintragen
    sicherung.sh intern-setzen intern PARTUUID home         vorhandene Partition verwenden, wie sie ist
                                                            (eigene Dateien darauf bleiben erreichbar, dann unter /mnt)
    sicherung.sh intern-setzen intern /mnt/ORT home         schon eingehängtes Laufwerk, auch VeraCrypt
    sicherung.sh intern-setzen intern system home           auf der Systemplatte (hilft nicht bei Plattendefekt)
    sicherung.sh intern-weg                                 austragen, das Archiv bleibt erhalten
    sicherung.sh intern-loesen                              freigeben, um das Laufwerk auszuhängen

Hängst du das Laufwerk selbst ein (`/mnt/ORT`) und hat es NTFS, exFAT oder FAT32, muss es mit der Gruppe `sicherung` und
`umask=007` eingehängt sein, sonst darf der Dienst dort nicht schreiben. In `/etc/fstab` heißt das `gid=NUMMER,umask=007`, die
Nummer zeigt `getent group sicherung`. Bei einer Partition, die du über die PARTUUID einträgst, erledigt das Programm das selbst.

Ohne interne Platte wird direkt vor und nach jeder anderen Sicherung geprüft: vorher die Köder, danach der Vergleich mit
dem letzten Stand auf demselben Ziel.

## Laptop

- Geräte mit Akku werden nicht zum Sichern geweckt. Verpasstes kommt beim nächsten Start dran.
- In die Cloud wird anfangs nur am Netzteil und nicht in getakteten Netzen (Handy-Hotspot) hochgeladen. Ändern unter
  „Einstellungen“, „Cloud“. Von Hand gestartet, läuft der Upload trotzdem.
- Zuklappen ist jederzeit erlaubt. Danach geht es von selbst weiter.

## Wer darf was

| Teil | läuft als | darf |
|---|---|---|
| Oberfläche, `sicherung.sh` | du | nichts Besonderes, gibt nur Aufträge |
| Sicherungsdienst (`dienst.sh`) | eigener Benutzer `sicherung` | alles lesen, nur in Archive und eigenen Ordner schreiben |
| `sicherung-helfer` | root, ohne Passwort | nur eingetragene Platten ein- und aushängen, feste Aufträge starten |
| `sicherung-verwalten` | root, mit deinem Passwort | zurückholen, prüfen, Platten eintragen, formatieren |
| Systemteil (`sammeln.sh`) | root | nur in `/var/lib/sicherung-system` schreiben |

Alle Skripte und Einstellungen gehören root. Das restic-Passwort und der Zugang zur
Cloud liegen in `/etc/sicherung` und sind für deine Programme nicht lesbar. Das
Archiv auf der internen Platte ist an seinem Ort verdeckt, externe Platten werden unzugänglich eingehängt.

Ob das alles stimmt, prüft `sicherung.sh schutz`.

**Was das nicht leistet:** Wer dein Linux-Passwort hat oder root ist, darf alles. Ein
Schadprogramm in deiner Sitzung könnte dir auch ein falsches Passwortfenster zeigen.
Dagegen helfen nur die ausgesteckte Platte und Snapshots beim Cloudanbieter.

Eine sudo-Regel, mit der `veracrypt` ganz ohne Passwort läuft, ist eine Hintertür: Damit kann jedes Programm root werden.
`sicherung.sh schutz` zeigt sie an.

Ohne Passwort möglich, also auch für ein Schadprogramm: Sicherungen starten und abbrechen.
Löschen oder ändern lässt sich darüber nichts.

## Externe Platte mit eigenen Dateien

Während der Sicherung hängt das Programm die Platte bei dir aus und danach ab. Eigene Dateien darauf bleiben unberührt. Ist
noch eine Datei geöffnet, wird nicht gesichert, und du bekommst eine Meldung. Ein offenes Dolphin-Fenster allein zählt nicht.
Unter „Einstellungen“, „Zeitplan“ (oder in `sicherung.conf`) lässt sich das ändern:

- „vorher fragen, wenn ich die Platte gerade geöffnet habe“ (`EXTERN_FRAGEN`)
- „nach der Sicherung abschalten“ (`EXTERN_ABSCHALTEN`). Ausgeschaltet bleibt sie angeschlossen und wird wieder für dich
  eingehängt. Dann kann aber auch ein Trojaner das Archiv erreichen, solange sie steckt.

## Passwort und Notfallblatt

Der Assistent schlägt auf Wunsch ein Passwort aus sechs zufälligen Wörtern vor. Das Notfallblatt enthält das Passwort, die Orte
der Sicherungen und eine Anleitung zum Zurückholen. Später drucken: „Einstellungen“, „Sicherheit“,
oder `sicherung.sh notfallblatt`. Das eingerichtete Passwort kommt automatisch darauf, gefragt wird nach deinem Linux-Passwort. Ohne Drucker geht
„In Datei drucken (PDF)“. In der Datei steht das Passwort lesbar, also danach löschen. Netzwerkdrucker und der Druckdienst
können eine Kopie behalten.

## Wecken aus dem Standby

Auf Wunsch („Einstellungen“, „Zeitplan“) wacht der Rechner eine Viertelstunde vor der täglichen Sicherung aus dem
Standby auf, sichert und schläft wieder ein. Das geht nur aus dem Standby. Ganz ausgeschaltet bleibt
er aus, weil danach das Passwort der Systemplatte und deine Anmeldung nötig wären.

Er schläft nur wieder ein, wenn alles davon zutrifft, sonst bleibt er an:

- er wurde vom Wecker geweckt, nicht von dir (es zählt die Zeit von 10 s vor bis 90 s nach dem Wecktermin)
- seitdem gab es keine Eingabe an Tastatur, Maus oder Touchscreen
- der Bildschirm ist gesperrt und niemand ist per SSH angemeldet
- es läuft keine weitere Sicherung

Vor dem Einschlafen wartet er noch eine Minute. Jede Eingabe bricht es ab.
Nachsehen: `journalctl -b -u sicherung-aufgewacht` und
`journalctl -b -u sicherung-taeglich -u sicherung-cloud`

## Wechselrahmen

Nach der Sicherung wird die Platte ausgehängt, angehalten und abgemeldet. Erst wenn die
Meldung "ist abgeschaltet und kann heraus" kommt, herausziehen. Soll sie ohne Umstecken
wieder erscheinen: `sicherung.sh suchen`. Damit eine Platte im laufenden Betrieb erkannt
wird, muss für den SATA-Anschluss im BIOS "Hot Plug" eingeschaltet sein.

## Weitere externe Platten

Am einfachsten in der Oberfläche: "Platte hinzufügen ...". Unter "Mehr" bei jeder Platte
steht "Was wird gesichert? ...". Im Terminal:

    sicherung.sh platten                                    Platten und mögliche Quellen
    sicherung.sh platte-neu klein2 SERIENNUMMER home        formatieren (LÖSCHT ALLES), eintragen
    sicherung.sh platte-aufnehmen NAME PARTUUID home        unverändert eintragen, z. B. VeraCrypt
    sicherung.sh platte-quellen klein2 home noten           ändern, was darauf kommt
    sicherung.sh ordner-neu noten /mnt/daten/noten          eigenen Ordner als Quelle anlegen
    sicherung.sh ordner-weg noten                           wieder austragen, alte Stände bleiben
    sicherung.sh platte-entfernen klein2                    nur den Eintrag entfernen

Seriennummer: `lsblk -dno NAME,MODEL,SERIAL`. Danach ist kein `install.sh` nötig.
Vor dem Formatieren müssen alle eingetragenen Laufwerke eingehängt sein, denn eine verschlossene VeraCrypt-Platte sieht aus
wie eine leere. Vorher ansehen, was noch darauf ist, und den Zustand prüfen: `sudo smartctl -a /dev/sdX`.
Werte über 0 bei `Reallocated_Sector_Ct`, `Current_Pending_Sector` oder
`Offline_Uncorrectable` sprechen gegen die Platte.

## Cloud: Hetzner Storage Box oder eigener Server

1. Storage Box anlegen. In der Hetzner-Konsole unter "Change settings" SSH-Unterstützung und externe Erreichbarkeit
   einschalten. Zwei-Faktor-Anmeldung aktivieren, das Passwort nicht auf diesem Rechner speichern.
2. Im Assistenten „Cloud“ und als Anbieter „Hetzner Storage Box“ wählen, oder später „Einstellungen“, „Cloud“, „Zugang
   einrichten ...“. Im Terminal: `sicherung.sh sftp-neu`. Benutzer und Passwort der Storage Box eingeben, den Rest macht
   Restwell: Es erkennt den Server an seinem Fingerabdruck, hinterlegt dort einen eigenen Schlüssel und probiert den Zugang
   aus. Das Passwort wird nur dafür gebraucht und nicht gespeichert. Ein bisheriger Zugang wird erst ersetzt, wenn der neue geht.
   Bei einem eigenen Server vergleichst du den Fingerabdruck selbst.
3. In der Hetzner-Konsole tägliche Snapshots einschalten. Gegen sie kommt auch ein Trojaner mit root-Rechten nicht an.

## Cloud: Google Drive

Google sieht nur verschlüsselte Daten. Einrichten im Assistenten oder unter „Einstellungen“, „Cloud“, „Google Drive
(über rclone)“, „Zugang einrichten ...“. rclone ist das Programm, das mit Google spricht.

- **Vorhandener Zugang:** Gibt es schon einen rclone-Zugang, einfach auswählen. Er wird kopiert, damit der Dienst ihn
  benutzen kann.
- **Neuer Zugang:** Es öffnet sich der Browser. Dieser Zugang sieht nur, was er selbst angelegt hat, nicht dein übriges Drive.

Im Terminal:

    sicherung.sh rclone-liste                               vorhandene Zugänge
    sicherung.sh rclone-uebernehmen NAME [ORDNER]           einen davon benutzen
    sicherung.sh rclone-neu                                 neu bei Google anmelden
    sicherung.sh cloud-test                                 Verbindung prüfen
    sicherung.sh cloud-nachsehen                            ob Internet und Cloudspeicher gerade erreichbar sind (ohne Passwort)

**Eigene Client-ID** (empfohlen, einmalig etwa zehn Minuten). Sonst teilst du dir Googles Grenzen mit allen anderen, die
rclone ohne eigene ID benutzen, und der Upload kann stocken.

1. <https://console.cloud.google.com/projectcreate>: Projekt anlegen, Name beliebig
2. <https://console.cloud.google.com/apis/library/drive.googleapis.com>: „Aktivieren“
3. <https://console.cloud.google.com/auth/overview>: App-Name und deine E-Mail-Adresse, Zielgruppe „Extern“
4. Dort unter „Zielgruppe“ auf „App veröffentlichen“. **Sonst läuft der Zugang nach einer Woche ab.**
5. <https://console.cloud.google.com/auth/clients>: „Client erstellen“, Typ „Desktop-App“
6. Client-ID und Clientschlüssel beim Einrichten des Zugangs eintragen

Bei der Anmeldung warnt Google, die App sei nicht überprüft. Das ist deine eigene: „Erweitert“, dann weiter.
Google benennt diese Seiten ab und zu um. Aktuelle Anleitung: <https://rclone.org/drive/#making-your-own-client-id>

**Platz:** Ab 85 % vollem Speicher kommt eine Warnung. Dann entweder Platz schaffen, in „Cloud-Auswahl“ weniger hochladen
oder unter „Aufbewahrung“ alte Stände in der Cloud löschen lassen. Von selbst wird dort nie etwas gelöscht.

**Google Drive als Ordner im Home:** Ist es über rclone oder ein ähnliches Programm eingehängt, wird dieser Ordner nicht
mitgesichert. Er bliebe sonst nicht nur doppelt, jede Datei müsste dafür auch heruntergeladen werden. Umgekehrt genügt es
nicht, die Sicherung einfach in diesen Ordner zu schreiben: Der Dienst kommt aus gutem Grund nicht an ihn heran.

Anderer Anbieter: „Einstellungen“, „Cloud“. Soll das bisherige Archiv mit umziehen, dessen Ordner vorher mit
`rclone copy` kopieren. Sonst
legt die nächste Cloudsicherung dort ein neues Archiv an und lädt alles hoch. Das alte bleibt beim alten Anbieter liegen.
Ausnahme: Hinter demselben rclone-Namen steckt plötzlich ein anderes Konto. Das merkt Restwell nicht, dann hilft
`sudo rm /var/lib/sicherung/status/cloud-angelegt`

## Oberfläche

Im Startmenü als "Restwell", im Terminal `sicherung-oberflaeche`.

- **Übersicht:** Zustand aller Ziele, laufende Sicherung mit Fortschritt, Starten, Abbrechen, Prüfen
- **Zurückholen:** Ziel öffnen, Stand wählen, Dateien markieren. Sie landen in einem neuen
  Ordner unter `~/Wiederhergestellt`, vorhandene Dateien werden nie überschrieben.
- **Protokoll:** was die Dienste gemeldet haben, mit Datum und Uhrzeit. „Ausführlich“ zeigt jeden einzelnen Schritt.
  Im Terminal: `sicherung.sh protokoll cloud ausfuehrlich`

Sie ist nur eine Fernbedienung. Gesichert wird von `sicherung.sh` und den Zeitgebern, auch
wenn das Fenster nie geöffnet wird. Beim Schließen bleibt sie als Symbol in der Kontrollleiste.

## Berichte per Telegram

Einmal einrichten: `sicherung.sh telegram` (führt durch die Schritte). Danach kommt:

- jeden Sonntag um 18 Uhr ein Bericht: letzter Stand jeder Quelle, freier Platz, dazu eine
  Prüfung mit Stichprobe (5 GB von der internen Platte, 500 MB aus der Cloud). War der Rechner aus, kommt er
  nach dem nächsten Anmelden.
- sofort eine Nachricht, wenn eine Sicherung scheitert, der Trojaner-Alarm anschlägt oder eine Prüfung einen Schaden im Archiv findet
- eine Nachricht, wenn ein Lauf von mehr als 30 Minuten fertig ist
- eine Erinnerung, wenn 7 Tage lang keine externe Platte dran war, dann alle 3 Tage
  (`ERINNERN_TAGE` in `sicherung.conf`)

**Kommt sonntags kein Bericht, stimmt etwas nicht.** Ein toter Rechner kann sich nicht melden.

**Befehle an den Bot** (Einstellungen, „Warnungen“, anfangs aus): `/bericht` schickt sofort einen
Bericht, `/sichern` startet die tägliche Sicherung (nur mit interner Platte), `/cloud` die in die Cloud. Am Ende meldet er sich.
Eine Pause des Uploads hebt `/cloud` nicht auf. Mehr kann er nicht.
Er reagiert nur auf deinen Chat, läuft als eigener Benutzer ohne Rechte und hat keinen Zugang
zu Archiv, Passwort oder Dateien. Im Standby antwortet der Rechner erst nach dem Aufwachen.
Nachsehen: `systemctl status datensicherung-telegram`

Bots sind nicht Ende-zu-Ende-verschlüsselt. Deshalb stehen in den Nachrichten keine
Namen deiner Dateien. Der Token liegt in `/etc/sicherung/telegram.env`.

## Trojaner-Alarm

Gemeldet werden ungewöhnlich viele geänderte oder verschwundene Dateien, Inhalte, die
nicht zur Endung passen, massenhaft angehängte Endungen und veränderte Köderdateien.
Solange ein Alarm offen ist, wird nichts gelöscht, nichts in die Cloud geladen und die
externe Platte nur nach Rückfrage eingehängt.

    sicherung.sh alarm          anzeigen
    sicherung.sh entwarnung     nach eigener Prüfung aufheben

Zwischenspeicher von Programmen (Browser, Discord und Ähnliche) zählen nicht mit, sie leeren sich bei Updates von selbst. Würden
nur dort Dateien verschlüsselt, gäbe es deshalb keinen Alarm.

Eigene Aufräumaktionen können Fehlalarm auslösen, die Grenzwerte stehen
unter „Einstellungen“, „Warnungen“.

## Upload in die Cloud: Pause, Limit, Unterbrechungen

- **Pause:** Knopf neben dem Fortschrittsbalken, für eine Zeit oder bis auf Weiteres. Im Terminal
  `sicherung.sh cloud-pause [MINUTEN]` und `sicherung.sh cloud-weiter`. Eine Pause übersteht auch
  einen Neustart und hält ebenso die tägliche Cloudsicherung an.
- **Unterbrechungen:** Nach Neustart, Standby oder Netzausfall geht es von selbst weiter, spätestens
  etwa eine Viertelstunde nach der Unterbrechung. Gemeldet wird erst, wenn einen Tag lang nichts vorangeht.
- **Etappen:** Beim ersten Upload entsteht etwa alle 5 GiB ein Zwischenstand (`cloud-teil`). Nach
  einer Unterbrechung wird nur neu gelesen, was seitdem dazukam. Am Ende verschwinden die Einträge.
  Auch später gibt es Zwischenstände, wenn mehr als etwa 7 GiB neu sind.
- **Akku und getaktete Netze:** Darf dort nicht hochgeladen werden, wartet der Upload. Die Übersicht zeigt den Grund.
- **Limit nach Uhrzeit:** Einstellungen, „Cloud“. Beim Wechsel startet der Upload kurz neu. Dabei
  werden höchstens die letzten rund zehn Minuten noch einmal übertragen.
- **Abbrechen** beendet den Lauf bis zur nächsten geplanten Zeit.

## Einstellen in der Oberfläche

Reiter „Einstellungen“: Zeitplan, Cloud, Cloud-Auswahl, Aufbewahrung, Warnungen und Telegram,
Ausschlüsse, zusätzliche Dateien, Schutz prüfen. Gespeichert wird alles auf einmal, einmal mit
deinem Linux-Passwort. Geprüft wird jeder Wert noch einmal von `einstellen.py`, das als root läuft.
Der Zeitplan steht in `/etc/sicherung/zeitplan`; nach Änderungen von Hand
`sudo /usr/local/lib/sicherung/dienste.sh DEINNAME` ausführen.

Nur von Hand gehen die Köderdateien (`KOEDER` in `sicherung.conf`).

## Einstellen (`/etc/sicherung/`, ändern mit `sudo nano /etc/sicherung/DATEI`)

- `sicherung.conf`: Quellen, Platten, Cloud, Aufbewahrung, Grenzwerte
- `ausschluss.txt`: was nicht gesichert wird
- `trotzdem-sichern.txt`: Ausnahmen davon, z. B. ein bestimmtes GGUF (nicht in die Cloud)
- `system-ausnahmen.txt`: was aus `/etc`, `/usr/local`, `/opt`, `/root` und `/srv` nicht mitkommt. Mit der Zeile `/var/lib/docker` bleiben die Daten von Docker draußen.
  Hast du Docker einen anderen Ordner gegeben, zum Beispiel unter `/srv`, trage ihn zusätzlich ein
- `container.txt`: VeraCrypt-Container, werden immer komplett eingelesen. Vor der
  Sicherung aushängen, sonst kann der Stand unstimmig sein. Virtuelle Maschinen
  ebenfalls möglichst vorher herunterfahren.

Fehlt etwas aus `trotzdem-sichern.txt` oder `container.txt`, das früher mitgesichert wurde, sagt Restwell das. Der neue Sicherungsstand gilt dann als
unvollständig, und die früheren bleiben beim Aufräumen erhalten. Hast du die Datei absichtlich gelöscht, nimm sie aus der Liste.

## Nachsehen (ZIEL: cloud oder Name einer Platte)

    sicherung.sh liste   [ZIEL]
    sicherung.sh oeffnen [ZIEL]
    sicherung.sh pruefen [ZIEL]
    journalctl -u 'sicherung-*'

`oeffnen` hängt die Stände unter `/mnt/sicherung-staende` ein, nur zum Lesen, bis du es mit Strg+C beendest.

## Unvollständige Stände

Lassen sich während einer Sicherung einzelne Dateien nicht lesen, etwa weil ein Programm sie gerade löscht, ist der Stand
unvollständig. Das steht in der Meldung, und in der Liste der Stände erscheint er mit „(unvollständig)“ bzw. dem
zusätzlichen Tag `unvollstaendig`. Er bleibt nutzbar, verdrängt beim Aufräumen aber keinen vollständigen.
Fällt der Rechner aus, bevor eine Sicherung als vollständig vermerkt ist, trägt sie das Tag `unbestaetigt` und gilt ebenfalls als unvollständig.
In der Cloud ohne Aufbewahrung bleibt auch ein unvollständiger Stand bei `unbestaetigt`. Übersicht und Bericht zeigen, wann zuletzt
vollständig gesichert wurde und ob es danach nur unvollständige Stände gab. Zwischenstände bleiben so lange stehen.

**Abgebrochene Läufe:** Ist viel Neues zu sichern, entsteht unterwegs immer wieder ein Zwischenstand, auf Platten etwa alle
20 GiB, in der Cloud alle 5 GiB. Bricht der Lauf ab, kommst du an alles bis dahin heran: in der Oberfläche bei
derselben Quelle als „(abgebrochen, unvollständig)“, im Terminal unter dem Tag `home-teil`, `D-teil` und so weiter. Als
„neuester Stand“ zählt er nie. Nach dem nächsten vollständigen Lauf verschwinden die Einträge. Was nach dem letzten
Zwischenstand übertragen wurde, ist erst mit dem nächsten Lauf erreichbar. Kleine Läufe haben keine Zwischenstände.

## Linux neu aufsetzen

Täglich, eine Viertelstunde vor der Sicherung, sammelt `sicherung-system` ein, was nicht im Home liegt: Paketlisten
(apt, dnf, pacman oder zypper, Snap, Flatpak), von Hand installierte .deb, `/etc` mit VPN-Profilen und sudo-Regeln,
`/usr/local`, `/opt`, `/srv` und die Docker-Volumes (Container werden dafür kurz angehalten).
Abgelegt wird es in `/var/lib/sicherung-system`, für normale Programme nicht lesbar.

1. Dieselbe Distribution in derselben Version installieren, Festplattenverschlüsselung wählen, **denselben
   Benutzernamen** anlegen, aktualisieren und neu starten.
2. Externe Platte einhängen (Archive auf ext4-Platten liest das Skript selbst mit sudo). Bei der VeraCrypt-Platte zuerst VeraCrypt installieren
   (veracrypt.fr), bei ext4-Platten genügt ein Klick.
3. In einer Textkonsole anmelden (Strg+Alt+F3), nicht in Plasma, und starten:

       bash /PFAD/DER/PLATTE/wiederherstellen.sh /PFAD/DER/PLATTE/restic-archiv

   Wählst du einen älteren Stand des Home, kommen Systemteil und Ausnahmen (`trotzdem-sichern.txt`) aus derselben Zeit.
   Gibt es keinen passenden, warnt das Skript. Fehlt der Systemteil ganz, kannst du trotzdem deine Dateien zurückholen.
   Nach einem Trojaner holst du dir so keine verschlüsselten Dateien zurück.
   Ordner von anderen Laufwerken bietet das Skript am Ende an. Sie kommen in einen neuen Ordner, von dort verschiebst du sie selbst.
4. Jeder Schritt fragt nach und lässt sich wiederholen. Danach neu starten und
   `~/wiederherstellung-offen.txt` abarbeiten.

Nicht automatisch zurück kommen: Modelle und Python-Umgebungen (Listen liegen dann im Home),
Docker-Container (nur ihre Daten und Startwerte), NVIDIA-Treiber von Hand, Kernel-Parameter.

### Alles ansehen und in einen neuen Ordner holen

Unter „Zurückholen“, „Ganzen Rechner zurückholen ...“ oder mit `sicherung.sh rechner-zurueckholen` zeigt Restwell alles, was zu einem Sicherungsstand gehört, auch Ordner
von anderen Laufwerken. Du wählst aus und gibst ein Ziel an. Dort entsteht ein neuer Ordner, **an deinen jetzigen Dateien ändert sich nichts**. Programme werden nur
abgelegt, nicht installiert.
- **Ziel:** ein Laufwerk mit ext4, Btrfs oder XFS. NTFS, exFAT und FAT32 lehnt Restwell ab, dort gingen Eigentümer und Rechte verloren.
- **Ergebnis:** Jede Datei wird mit der Sicherung verglichen. Fehlt etwas, heißt der Ordner „(unvollständig)“, und in „Was hier liegt.txt“ steht, was.
- **Abgebrochen:** Der Ordner bleibt als „(unfertig)“ liegen. Löschen kannst du ihn nur im Terminal mit `sudo rm -r`, den genauen Befehl nennt Restwell.

Plane genug Platz ein: Abbilder virtueller Maschinen und ähnliche Dateien sind oft viel größer angelegt, als sie wirklich belegen. Nach dem Zurückholen belegen sie ihre volle Größe.

### Auf eine andere Distribution umziehen

Geht auch, aber nicht so vollständig. Der Benutzername muss gleich sein.
- **Home** kommt ganz zurück. Am besten passt es mit demselben Desktop und mindestens gleich neuen Programmen.
- **Pakete:** Das Skript sucht gleiche Namen und gleiche Programme, zeigt die Liste und installiert erst nach deinem OK. Sieh sie dir an:
  Gleiche Namen können etwas anderes bedeuten. Was fehlt, steht in `~/pakete-manuell.txt`.
- **Systemeinstellungen:** besser Nein wählen und Einzelnes von Hand holen.

## Mehrere Benutzer an einem Rechner

Einer verwaltet die Sicherung für alle. Andere Benutzer werden nur mitgesichert, wenn du es so einstellst: im Assistenten, unter
„Einstellungen“, „Weitere Benutzer“ oder mit `sicherung.sh benutzer-neu NAME`. Übersicht: `sicherung.sh benutzer`.
- **Privatsphäre:** Wer das restic-Passwort kennt, kann alle gesicherten Dateien lesen, auch die der anderen. Vorher absprechen.
- **Ziele:** Das Home kommt auf jede Platte, auf der auch deins liegt, und mit den gleichen Ordnern in die Cloud wie deins. Geht von deinem Home
  nichts in die Cloud, geht von den anderen auch nichts dorthin. Die Übersicht zeigt bei jedem die Ziele.
- **Beenden:** „Nicht mehr mitsichern“ oder `sicherung.sh benutzer-ohne NAME`, das gilt für alle Platten und die Cloud. Vorhandene Stände bleiben.
- **Einzelnes zurückgeben:** unter „Zurückholen“ auswählen und „An NAME zurückgeben“, oder `sicherung.sh benutzer-holen NAME ZIEL PFAD`.
  Alles landet in einem neuen Ordner in seinem Home, überschrieben wird nichts.
- **Neu aufgesetzt:** `wiederherstellen.sh` legt die Benutzer nach Rückfrage an. Passwort und besondere Rechte vergibst du neu.

## Einstellungen zurückdrehen

Bringt den Desktop oder einzelne Programme auf den Stand eines früheren Tages, ohne Dokumente und Bilder anzufassen: unter „Zurückholen“ eine
Sicherung öffnen, das Home und den Stand wählen, dann „Einstellungen zurückdrehen“. Im Terminal: `sicherung.sh zurueckdrehen`.

**Vorher lesen:** Benutze das Zurückdrehen nur, wenn du zusätzlich ein aktuelles und geprüftes Abbild deines ganzen Systems hast (Image, zum Beispiel mit
Clonezilla), samt deiner Daten. Ob ein Programm, vor allem eine neuere Version, mit älteren Einstellungen zurechtkommt, lässt sich nie ganz sicher sagen.
Diese Empfehlung gilt dauerhaft. Außerdem ist die Funktion derzeit noch experimentell. Beides betrifft nur das Zurückdrehen, nicht das Sichern.
- **Ablauf:** Geholt wird sofort, ausgetauscht beim nächsten Neustart vor der Anmeldung. Bis dahin kannst du es verwerfen
  (`zurueckdrehen-verwerfen`).
- **Mit Daten:** Bei Programmen wie Firefox oder Thunderbird gehen auch Lesezeichen und Mails zurück. Sie stehen getrennt und mit Warnung.
- **Nicht dabei:** Schlüssel (`.ssh`, `.gnupg`), Passwortspeicher (KWallet), `sudo`-Regeln, `/etc/fstab` und eigene Dienste.
- **Genau wie damals:** Was erst später dazukam, ist danach nicht mehr aktiv, es liegt in der Ablage. Fehlt etwas in der Sicherung, weil es
  ausgeschlossen war oder der Stand unvollständig ist, fragt Restwell: genau wie gesichert, auf dem heutigen Stand behalten oder abbrechen.
  Kommt bis zum Neustart noch etwas Neues dazu, das zu diesen Einstellungen gehört, tauscht Restwell nichts aus und sagt es dir.
- **Vorher sichern:** Restwell bietet vor jedem Zurückdrehen eine Sicherung an und vergleicht danach genau diese Einstellungen Datei für Datei mit
  dem Archiv. Was fehlt oder sich inzwischen geändert hat, nennt es. Gewöhnliche Sicherungen dauern dadurch nicht länger. Liegt die Sicherung nur in der Cloud, lädt es diese
  Dateien dafür herunter. Schließe die betroffenen Programme am besten vorher. Das geht höchstens zehnmal am Tag, denn diese Sicherungen bleiben für immer.
- **Zugehörigkeit:** Welche Dateien zu einem Programm gehören, erkennt Restwell an ihren Namen. Das klappt nicht bei jedem Programm, sieh dir die Liste deshalb ganz an.
- **Verknüpfungen:** Führt ein Einstellungsordner wie `.config` als Verknüpfung woandershin, lehnt Restwell das Zurückdrehen ab.
- **Rückgängig:** Knopf „Rückgängig“ oder `zurueckdrehen-rueckgaengig`, dann neu starten. Es gilt wieder genau der Zustand von vorher. Hast du
  seitdem etwas geändert, zum Beispiel neue Lesezeichen, nennt Restwell die Dateien, warnt und bietet an, sie zuerst zu sichern.
- **Ablage:** Bei jedem Wechsel bleibt der vorherige Zustand vollständig erhalten, bis du ihn löschst: Knopf „Ablage“ oder `zurueckdrehen-ablage`.
  Dort kannst du ihn wieder einsetzen, eine Kopie herausholen (`zurueckdrehen-herausholen`) oder löschen (`zurueckdrehen-loeschen`). Von selbst
  löscht Restwell dort nichts, auch nicht nach einem gescheiterten Versuch. Er braucht Platz, meist das Doppelte der Einstellungen, und liegt in `~/.local/state/sicherung/ablage`, geschützt vor deinen Programmen. Eine Sicherung ist die Ablage nicht.
- **Mehrmals zurückgedreht:** Rückgängig geht es Schritt für Schritt rückwärts. Schritte, die verschiedene Programme betreffen, sind unabhängig.
- **Wenn etwas schiefgeht:** Nach einem Stromausfall macht der nächste Start weiter. Die Anmeldung kommt in jedem Fall, spätestens nach fünf
  Minuten. So lange steht unter dem Startbild, worauf der Rechner wartet. Schreibt ein Programm dazwischen, versucht Restwell es genau einmal
  sofort noch einmal, sonst bleibt alles wie vorher. Nach der Anmeldung meldet es, ob es geklappt hat. Steht dort „Reparatur nötig“, klicke unter
  „Zurückholen“ auf „Reparieren“ (`zurueckdrehen-reparieren`). Bis dahin lässt sich nichts anderes zurückdrehen, und alte Sicherungsstände bleiben.
  Fragt Restwell, ob deine Einstellungen in Ordnung sind, sieh nach und bestätige es (`zurueckdrehen-bestaetigen`). Was los ist, zeigt `sicherung.sh zurueckdrehen-lage`.

## Nur einzelne Daten zurückholen

Auf diesem Rechner am einfachsten über die Oberfläche. Auf einem fremden sind nur restic,
das Archiv und das Passwort nötig (bei ext4-Platten mit `sudo`):

    restic -r /PFAD/restic-archiv snapshots
    restic -r /PFAD/restic-archiv restore KENNUNG --target /ZIELORDNER
