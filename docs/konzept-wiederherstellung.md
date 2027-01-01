# Konzept: den ganzen Rechner wiederherstellen

Zweiter Entwurf, nach einem Review. Gebaut ist Schritt 1 (`paket/rechner.py`), noch ohne Review. Heutiger Ablauf: `LIESMICH.md`, „Linux neu aufsetzen“.

## Ziel
Linux frisch installieren, Restwell starten, „Vorhandene Sicherung zurückholen“ wählen, bestätigen, neu starten. Ohne Terminal, aber im Terminal genauso möglich.

Nicht das Ziel: Linux selbst installieren, Platten einteilen, Startvorgang, Abbild der ganzen Platte, Umzug auf eine andere Distribution in einem Zug (das bleibt wie heute).

## Was heute fehlt
1. Quellen außerhalb des eigenen Homes, zum Beispiel unter `/mnt`, holte `wiederherstellen.sh` nicht. Seit Schritt 1 bietet es sie am Ende in einen neuen Ordner an.
2. Es gibt nur das Skript im Terminal.
3. Vorher ist nicht zu sehen, was wohin kommt, was ersetzt wird und ob der Platz reicht.
4. Gleichnamige Dateien im Home werden ersetzt, ohne die vorhandenen aufzuheben.
5. Restwell muss man danach selbst wieder einrichten.

## Ablauf für den Benutzer
1. **Start.** Ist Restwell noch nicht eingerichtet, fragt der Assistent zuerst: „Neu einrichten“ oder „Vorhandene Sicherung zurückholen“. Später steht es unter „Zurückholen“,
   im Terminal heißt es `sicherung.sh rechner-zurueckholen`.
2. **Archiv.** Platte wählen oder Zugang zur Cloud eingeben, dann das restic-Passwort.
3. **Ersatz oder zweiter Rechner?** „Dieser Rechner ersetzt den alten“ oder „Der alte läuft weiter“. Siehe Regel 9.
4. **Sicherungsstand.** Vorgewählt ist der neueste vollständige. Dabei steht, von wann jeder Teil ist. Gehört etwas nicht sicher zusammen, wird gefragt, wie heute.
5. **Auswahl.** Je Zeile ein Teil mit Größe, Ziel und Zeitpunkt: dein Home, weitere Benutzer, jeder Ordner auf anderen Laufwerken, Programme, Systemeinstellungen, Docker,
   Restwell selbst. Alles lässt sich abwählen.
6. **Laufwerke zuordnen.** Ist das frühere Laufwerk da, ist es vorgewählt. Fehlt es, fragt Restwell: anderes Laufwerk, Ordner auf einem vorhandenen, oder auslassen. Restwell
   formatiert dabei nichts.
7. **Übersicht.** Was kommt wohin, was wird ersetzt, was verschwindet aus dem aktiven Home, wie viel Platz bleibt oder fehlt. Auf einem schon benutzten Rechner steht dabei die
   Empfehlung, vorher ein Systemabbild zu machen. Erst danach das Linux-Passwort.
8. **Zurückholen** mit Anzeige. Abbrechen geht an sicheren Stellen. Mitten in einer Installation oder einem Austausch wartet Restwell bis zur nächsten und sagt das.
9. **Neustart und Ergebnis.** Eine Liste „Noch offen“ und der Vorschlag einer ersten Sicherung.

## Verbindliche Regeln

### 1. Nichts Vorhandenes geht verloren, ohne Ausnahme
- Was ersetzt würde, wird vorher aufgehoben, auf demselben Laufwerk. Es bleibt, bis der Benutzer es ausdrücklich löscht. Restwell erinnert daran.
- Reicht der Platz nicht, gibt es vier Wege: anderes Ziel, Platz schaffen, weniger zurückholen, abbrechen. Keinen fünften, auch nicht im Terminal.
- Grenze, die auch der Benutzer erfährt: Fällt dieses Laufwerk aus, ist auch das Aufgehobene weg.

### 2. Das Archiv ist tabu
- Ziel oder Ablage überschneidet sich mit dem Archiv: abgelehnt. Nicht sicher festzustellen: auch abgelehnt. Gleiches Laufwerk, aber getrennte Ordner: erlaubt, mit Warnung.
- Restwell löscht, ändert und räumt während des Vorgangs keinen Stand auf. Die Sperren von restic bleiben eingeschaltet, sonst könnte ein anderer Rechner gleichzeitig aufräumen.
  Ausnahme nur bei einem schreibgeschützt eingehängten Archiv, denn dort kann restic keine Sperre anlegen.

### 3. Geschrieben wird nur auf das gewählte Dateisystem
- Nicht nur vorher prüfen: Der Ausführer öffnet den Zielordner einmal und arbeitet nur innerhalb davon. Verschwindet das Laufwerk, scheitert das Schreiben, statt auf der
  Systemplatte zu landen. Weil restic selbst mit Pfaden arbeitet, bekommt es eine eigene Umgebung, in der nur dieses Ziel beschreibbar ist.
- Festgehalten wird die Kennung des Dateisystems, nicht der Name des Einhängepunkts. Nach einem Fortsetzen wird sie neu verglichen.
- Anderes Laufwerk am selben Ort, schreibgeschützt, Lese- oder Schreibfehler, Kennung unklar: Dieser Teil hält an, die übrigen laufen weiter.
- Überschneiden sich zwei Ziele oder liegen im Ziel weitere Einhängungen oder Btrfs-Subvolumes, wird das vorher abgelehnt.

### 4. Das Home wird daneben vorbereitet und vor der Anmeldung ausgetauscht
- Am aktiven Home ändert sich nichts, bis das neue vollständig und geprüft daneben liegt.
- Dateien, die erst nach der Sicherung entstanden, sind danach nicht mehr im aktiven Home. Die Übersicht sagt das mit Anzahl und Beispielen. Aufgehoben sind sie.
- Zunächst **abgelehnt**, mit Begründung: Home ist selbst ein Einhängepunkt oder Subvolume, enthält eingehängte Laufwerke, wird erst bei der Anmeldung entschlüsselt, oder ist kein
  geeignetes Linux-Dateisystem.
- Vor der Anmeldung heißt nicht, dass niemand zugreift. Laufen noch Prozesse dieses Benutzers oder ist dort etwas geöffnet, wird nicht ausgetauscht, sondern beim nächsten Start.

### 5. Fortsetzen ersetzt nie ein aufgehobenes Original
Dauerhaft festgehalten wird, bevor der jeweilige Schritt beginnt: der genaue Sicherungsstand, Laufwerk und Ordner des Ziels, welche Originale aufgehoben sind, was schon aktiv ist
und was noch zu prüfen ist. Ein Original wird genau einmal aufgehoben und danach nie überschrieben, auch wenn derselbe Vorgang mehrmals abbricht. Zurückgeholtes gilt nie als
Original.

### 6. „Fertig“ heißt geprüft
- Erfolgreich beendet, alle erwarteten Dateien da, Inhalte verglichen (`restic restore --verify`), Eigentümer, Rechte, Zeiten und erweiterte Angaben stimmen, dauerhaft geschrieben.
- `--verify` vergleicht nur Inhalte (nachgemessen mit 0.16.4, 0.17.3 und 0.18.1). Alles andere vergleicht Restwell selbst, außer Zugriffslisten und erweiterten Attributen: `docs/offen.md`.
- Ein unvollständiger Sicherungsstand bleibt unvollständig. Auch am Ende steht dann da, was schon in der Sicherung fehlte.

### 7. Benutzer
- Anfangs nur mit demselben Benutzernamen, sonst eine klare Meldung: Viele Programme speichern den alten Pfad.
- Nummern von Benutzern und Gruppen können heute andere sein. Vor dem Zurückholen wird für jeden Benutzer und jede Gruppe festgelegt, wem die Dateien gehören werden, auch in
  Zugriffslisten (ACL). Was sich nicht zuordnen lässt, wird gezeigt. Weitere Benutzer gibt es, bevor ihre Dateien kommen.

### 8. Dateisysteme, die nicht alles können
NTFS, exFAT und FAT32 unterscheiden sich bei Groß- und Kleinschreibung, erlaubten Namen, Verknüpfungen, Hardlinks, Rechten, erweiterten Angaben, Dateigröße und Zeiten. Restwell prüft
vorher, ob sich der gewählte Bestand dort ohne Verlust ablegen lässt, und nennt, was nicht geht. Ein Linux-Home kommt dort nicht hin.

### 9. Ersatz oder zweiter Rechner
- **Ersatz:** Der alte Rechnername im Archiv wird übernommen, damit alte und neue Stände zusammenpassen.
- **Zweiter Rechner:** Er bekommt einen eigenen Namen im Archiv. Die Stände des alten fasst er nie an, auch nicht beim Aufräumen.

### 10. Programme und System lassen sich nicht einfach zurücknehmen
- Zugesagt wird: Deine Dateien sind geschützt. Nicht zugesagt: Der ganze Rechner lässt sich genau in den Zustand davor zurückversetzen. Das steht so in der Übersicht.
- Einstellungen, die für Start oder Anmeldung wichtig sind, kommen erst, wenn die Programme, Benutzer und Daten dazu da sind.

### 11. Sicherungen während und nach dem Zurückholen
| Zustand | Sicherung | Aufräumen alter Stände |
|---|---|---|
| läuft oder unterbrochen | aus | aus |
| teilweise fertig, Benutzer hört auf | möglich, gilt als unvollständig, dauernder Hinweis | aus |
| ganz zurückgenommen | wie gewohnt | wie gewohnt |
| fertig | erste Sicherung wird angeboten | aus, bis sie vollständig ist **und** der Benutzer bestätigt, dass alles da ist |

Der erste Vergleich danach löst keinen Trojaner-Alarm aus, nur weil sich viel geändert hat, sagt aber, was sich geändert hat.

### 12. Gleiche Anforderung, gleicher Code
Wo dieselben Sicherheitsregeln gelten wie beim Zurückdrehen, wird derselbe geprüfte Code benutzt, nicht neu geschrieben.

| Aufgabe | Vorhanden |
|---|---|
| Öffnen ohne Verknüpfungen zu folgen, Einhängungen erkennen, vergleichen, umbenennen, dauerhaft schreiben | `dateien.py` |
| Aufheben, austauschen, nach Abbruch fortsetzen oder zurücknehmen, Austausch vor der Anmeldung | `austausch.py` |
| Passende Stände wählen | `staendewahl.py` |
| Zufällige Abfolgen mit Abbruch an jeder Stelle | `tests/zurueckdrehen.py garantien` |

Passt etwas nicht, wird der vorhandene Code erweitert, und die Tests des Zurückdrehens müssen weiter bestehen. Zu prüfen: `austausch.py` legt zusätzlich eine unabhängige Kopie des
Originals an. Bei einem ganzen Home zählt sie in der Platzprüfung mit.

## Technik
- **Ein Plan, ein Ausführer.** Oberfläche, Assistent und Terminal bauen denselben Plan (JSON). Ausgeführt wird er als root über `verwalten.sh`, mit Linux-Passwort. Passwörter gehen
  über die Standardeingabe, nie in Befehlszeilen.
- **Welche Ordner es gab**, steht in `sicherung.conf` im gesicherten Systemteil. Fehlt er, zählen Quellnamen und Pfade der Stände im Archiv.
- **Restwell selbst:** Listen und Einstellungen werden übernommen, Platten neu zugeordnet. Zugänge zu Cloud und Telegram werden geprüft, nicht blind benutzt.
- `wiederherstellen.sh` bleibt als Notweg ohne Installation. Sobald es den Ausführer gibt, benutzt es ihn und ersetzt nichts mehr ohne Aufheben.

### 13. Der Platz kann jederzeit ausgehen
- Eine Prüfung am Anfang garantiert nichts. Gemeint sind auch verbrauchte Inodes (Verwaltungseinträge, ohne die keine neue Datei mehr entsteht), Benutzerquoten, Platzmangel in der
  Fehlerbehandlung selbst und danach Stromausfall.
- Der zuletzt dauerhaft gespeicherte Zustand genügt immer, um den Abbruch zu erkennen. Deshalb steht „unfertig“ auf der Platte, **bevor** etwas geschieht, und erst der letzte Schritt
  nimmt es zurück, wenn alles andere schon dauerhaft geschrieben ist. Nichts hängt davon ab, dass sich nach einem Fehler noch etwas schreiben lässt.
- In Schritt 1 leistet das der Name des Ordners. Schritt 2 und 3 brauchen dafür den Eintrag aus Regel 5: geschrieben, bevor ein Schritt beginnt, mit Platz für alles, was beim Abbruch noch
  hineinmuss.
- Zurückgenommen wird durch Umbenennen, nicht durch Kopieren. Auch das kann scheitern. Dann bleiben **sämtliche Fassungen erhalten**, und der Vorgang bleibt eindeutig als
  reparaturbedürftig gekennzeichnet.
- Ein sichtbarer Name beweist nicht, dass er dauerhaft gespeichert ist. Abgeschlossen ist ein Schritt erst, wenn die Platte es bestätigt hat. Sonst wird es noch einmal versucht und, wenn das
  nichts hilft, ausdrücklich als nicht bestätigt gemeldet. Ein Austausch gilt dann nicht als erledigt, und das Aufgehobene bleibt.
- Was der Benutzer wissen muss, steht auch dann auf dem Bildschirm, wenn sich kein Bericht mehr schreiben lässt.

## Schritte
Jeder ist eine eigene Testversion mit eigenen Tests. Ein Review von außen gibt es nach Schritt 2, weil dort zum ersten Mal der Code entsteht, der Vorhandenes ersetzt, und nach Schritt 5 über alles.
1. **Alles zeigen, nur in leere Ordner.** Restwell ermittelt alles, was sich zurückholen lässt, auch auf anderen Laufwerken, und holt es ausschließlich in neue, leere Ordner. Die
   Lücke aus Punkt 1 oben ist damit geschlossen, ohne dass etwas ersetzt werden kann.
2. **Ausführer** mit Plan, Platzprüfung, Laufwerksidentität, Aufheben, Prüfen und Fortsetzen.
3. **Home** daneben vorbereiten und vor der Anmeldung austauschen.
4. **Assistent und Oberfläche.**
5. **Restwell selbst** übernehmen, erste Sicherung kontrolliert anbieten.

## Tests
Diese Garantien werden nach jedem nachgestellten Abbruch unabhängig vom Programm geprüft, mit zufälligen Abfolgen wie beim Zurückdrehen:
1. Kein ursprünglicher Dateiinhalt ist verschwunden.
2. Das Archiv enthält dieselben Stände mit demselben Inhalt.
3. Nichts liegt auf einem falschen Laufwerk.
4. Ein neuer Versuch ändert nichts Aufgehobenes.
5. Nichts gilt als fertig, das es nicht ist.
6. Geht der Platz an irgendeiner Stelle aus, einmal oder ab da dauernd, und fällt danach der Strom aus, sagen Platte und Meldung dasselbe.
7. Gewöhnliches Aufräumen kann keinen alten Stand gefährden, solange der Vorgang nicht abgeschlossen ist.

Dazu in VMs: Home, zwei Benutzer und zwei weitere Laufwerke sichern, frische VM, zurückholen, Inhalte, Rechte und Zeiten vergleichen, aus einer Platte und aus der Cloud. Laufwerk
fehlt, ist kleiner, wird abgezogen, wird gegen ein anderes getauscht, wird schreibgeschützt. Platte voll, Strom weg in jedem Teil. Sechs Distributionen nur für Installation und
Neustart. Echte Hardware erst danach, auf einem Rechner ohne eigene Daten.
