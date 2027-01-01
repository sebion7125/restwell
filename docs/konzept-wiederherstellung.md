# Konzept: den ganzen Rechner wiederherstellen

Entwurf zur Durchsicht, noch nichts davon ist gebaut. Heutiger Ablauf: `LIESMICH.md`, „Linux neu aufsetzen“.

## Ziel
Linux frisch installieren, Restwell starten, „Vorhandene Sicherung zurückholen“ wählen, einmal bestätigen, neu starten, fertig. Ohne Terminal, aber im Terminal genauso möglich.

Nicht das Ziel: Linux selbst installieren, Platten einteilen, Startvorgang, Abbild der ganzen Platte, Umzug auf eine andere Distribution in einem Zug (das bleibt wie heute).

## Was heute fehlt
1. Quellen außerhalb des eigenen Homes, zum Beispiel unter `/mnt`, holt `wiederherstellen.sh` nicht. Bei der Cloud nennt es am Ende einen restic-Befehl, bei Platten nichts.
2. Es gibt nur das Skript im Terminal.
3. Vorher ist nicht zu sehen, was wohin kommt, was ersetzt wird und ob der Platz reicht.
4. Gleichnamige Dateien im Home werden ersetzt, ohne die vorhandenen aufzuheben.
5. Restwell muss man danach selbst wieder einrichten.

## Ablauf für den Benutzer
1. **Start.** Ist Restwell noch nicht eingerichtet, fragt der Assistent zuerst: „Neu einrichten“ oder „Vorhandene Sicherung zurückholen“. Später steht es unter „Zurückholen“,
   im Terminal heißt es `sicherung.sh rechner-zurueckholen`.
2. **Archiv.** Platte wählen oder Zugang zur Cloud eingeben, dann das restic-Passwort.
3. **Sicherungsstand.** Vorgewählt ist der neueste vollständige. Dabei steht, von wann jeder Teil ist. Gehört etwas nicht sicher zusammen, wird gefragt, wie heute.
4. **Auswahl.** Je Zeile ein Teil mit Größe, Ziel und Zeitpunkt: dein Home, weitere Benutzer, jeder Ordner auf anderen Laufwerken, Programme, Systemeinstellungen, Docker,
   Restwell selbst. Alles lässt sich abwählen.
5. **Laufwerke zuordnen.** Ist das frühere Laufwerk da, ist es vorgewählt. Fehlt es, fragt Restwell: anderes Laufwerk, Ordner auf einem vorhandenen, oder auslassen. Restwell
   formatiert dabei nichts.
6. **Übersicht.** Was kommt wohin, was wird ersetzt, wie viel Platz fehlt oder bleibt, wie lange es ungefähr dauert. Erst danach das Linux-Passwort.
7. **Zurückholen** mit Anzeige. Abbrechen und Fortsetzen geht jederzeit.
8. **Neustart und Ergebnis.** Eine Liste „Noch offen“ und der Vorschlag, gleich eine erste Sicherung zu machen.

## Regeln
- **Nichts Vorhandenes geht verloren.** Was ersetzt würde, kommt vorher in einen Ordner auf demselben Laufwerk. Reicht der Platz dafür nicht, sagt Restwell das vorher. Ohne
  Aufheben geht es nur nach ausdrücklicher Bestätigung. Neuere Dateien werden eigens genannt, gelöscht wird nichts ungefragt.
- **Nur auf das richtige Laufwerk.** Unmittelbar vor dem Schreiben wird geprüft, ob es noch eingehängt ist. Sonst liefe die Systemplatte voll.
- **Aus dem Archiv wird nur gelesen.** Es wird nie verändert, auch nicht beim Abbrechen.
- **Keine Sicherung während des Zurückholens.** Zeitgeber bleiben aus, bis es fertig ist oder der Benutzer es beendet. Sonst würde ein halb gefülltes Home der neueste Stand,
  und der Trojaner-Alarm schlüge an.
- **Dasselbe Archiv weiterbenutzen.** Quellnamen und Rechnername bleiben, sonst passen alte und neue Stände nicht zusammen. Heißt der Rechner jetzt anders, wird gefragt.
- **Ein Teil gilt erst als fertig, wenn es geprüft ist**: Rückgabewert, Anzahl und Größe. Was scheitert, steht mit Grund unter „Noch offen“.
- **Verknüpfungen und Hardlinks** bleiben, was sie sind. Nie wird durch eine vorhandene Verknüpfung in ihr Ziel geschrieben (`docs/offen.md`).

## Technik
- **Ein Plan, ein Ausführer.** Oberfläche, Assistent und Terminal bauen denselben Plan (JSON), wie bei der Einrichtung. Ausgeführt wird er als root über `verwalten.sh`, mit
  Linux-Passwort. Passwörter gehen über die Standardeingabe, nie in Befehlszeilen.
- **Fortsetzbar.** Je Teil steht auf der Platte, ob er offen, begonnen oder fertig ist. Nach einem Absturz beginnt Restwell beim ersten nicht fertigen Teil.
- **Das eigene Home** kann man nicht sicher ersetzen, während man grafisch angemeldet ist. Es wird daneben zurückgeholt und beim Neustart vor der Anmeldung ausgetauscht, mit
  dem Verfahren vom Zurückdrehen (`austausch.py`). Das alte bleibt aufgehoben.
- **Andere Laufwerke** werden direkt beschrieben, nachdem Vorhandenes zur Seite gelegt ist. Auf NTFS und exFAT gibt es keine Linux-Rechte, das ist kein Fehler.
- **Welche Ordner es gab**, steht in `sicherung.conf` im gesicherten Systemteil. Fehlt er, zählen die Quellnamen und Pfade der Stände im Archiv.
- **Restwell selbst:** Listen und Einstellungen werden übernommen, die Kennungen der Platten neu zugeordnet. Zugänge zur Cloud und zu Telegram werden geprüft, nicht blind benutzt.
- `wiederherstellen.sh` bleibt als Notweg ohne Installation und benutzt, wo möglich, denselben Code.

## Schritte
1. **Lücke schließen:** `wiederherstellen.sh` zeigt alle Ordner außerhalb des Homes und holt sie nach Rückfrage zurück, auch aus Archiven auf Platten. Klein, sofort nützlich.
2. Plan, Übersicht, Platzprüfung, Aufheben und Fortsetzen, zuerst im Terminal.
3. Home daneben zurückholen und vor der Anmeldung austauschen.
4. Assistent und Oberfläche.
5. Restwell selbst übernehmen, erste Sicherung anbieten.

Jeder Schritt ist eine eigene Testversion mit Review.

## Tests
- In VMs: Rechner mit Home, zwei Benutzern und zwei weiteren Laufwerken sichern, frische VM, zurückholen, Inhalte, Rechte und Zeiten vergleichen. Aus einer Platte und aus der Cloud.
- Laufwerk fehlt, ist kleiner, wird mittendrin abgezogen. Platte voll. Strom weg in jedem Teil. Falsches Passwort. Unvollständiger Stand. Vorhandene neuere Dateien. Verknüpfungen nach außerhalb.
- Sechs Distributionen nur für Installation und Neustart, der Rest auf ein bis zwei.
- Echte Hardware: ausdrücklich erst danach, auf einem Rechner ohne eigene Daten.

## Zu entscheiden
| Frage | Vorschlag |
|---|---|
| Wohin mit ersetzten Dateien, und wie lange? | Ein Ordner je Laufwerk. Bleibt, bis der Benutzer ihn löscht, Restwell erinnert daran |
| Home größer als der freie Platz für „daneben“? | Auf einem frischen System kaum möglich. Sonst in der Textkonsole direkt zurückholen, wie heute |
| Anderer Benutzername als früher? | Anfangs nicht, mit klarer Meldung. Viele Programme speichern den alten Pfad |
| Programme in der Oberfläche installieren? | Ja, aber die Paketverwaltung zeigt vorher, was sie ändert |
| Alte Platte als Ziel, auf der noch Daten liegen? | Erlaubt, Vorhandenes wird aufgehoben. Ist es die Platte mit dem Archiv, wird gewarnt |
