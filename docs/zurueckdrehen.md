# Einstellungen zurückdrehen: verbindliche Regeln

Gilt für jede Änderung an `paket/zurueckdrehen.py` und seinen Aufrufern. Geprüft durch `tests/zurueckdrehen.py` und `tests/vm/zurueckdrehen.sh`.

**Oberste Regel:** Kein erfolgreicher, gescheiterter oder unterbrochener Vorgang vernichtet die einzige Kopie von Daten des Benutzers.

## Grundsätze
1. **Genau wie gesichert.** Ausgewählte Programme bekommen den Zustand aus dem Sicherungsstand. Was erst später dazukam, ist danach nicht mehr aktiv.
2. **Umkehrbar.** Der Zustand unmittelbar vor jedem Wechsel liegt danach unverändert und vollständig in der Ablage. Das gilt auch beim
   Rückgängigmachen, es lässt sich also selbst wieder umkehren. Zusammengeführt wird nie.
3. **Nie still mischen.** Fehlt im Stand etwas, das vielleicht nur nicht gesichert war, entscheidet der Benutzer: genau wie gesichert
   (empfohlen), auf dem heutigen Stand behalten oder abbrechen. Vorgabe ist Abbrechen.
4. **Vorher zeigen.** Vor dem Zurückdrehen: was in die Ablage kommt. Vor dem Rückgängigmachen: dringende Warnung vor Datenverlust, die seitdem
   geänderten Dateien mit Namen und das Angebot, zuerst zu sichern. Ohne ausdrückliche Bestätigung geschieht nichts.
5. **Nichts ungefragt löschen.** Aus der Ablage verschwindet nur, was der Benutzer dort löscht. Reicht der Platz nicht, wird abgelehnt.

## Wann nachgefragt wird
Bei einem konkreten Anlass: Die Datei steht auf der Ausschluss- oder Containerliste von damals, der Stand ist unvollständig, die Listen von damals
sind unbekannt, oder der Ordner war im Stand leer (vielleicht ein eingehängtes Laufwerk). Sonst gilt die
Datei als später dazugekommen. Ein Irrtum bleibt möglich, verloren geht dabei nichts.

Bekannt sind die Listen nur, wenn der Dienst sie beim Sichern zu genau diesem Stand vermerkt hat (`/var/lib/sicherung/status/listen/KENNUNG`,
KENNUNG ist die beim Anlegen, später `original`). Die Kopie im Systemteil beweist nichts, sie kann älter oder neuer sein. Unbekannt sind sie
deshalb bei Ständen von vor Testversion 32, von anderen Rechnern und nach einer Neuinstallation. Die Vermerke bleiben drei Jahre.

Zwischenspeicher lösen keine Frage und keine Warnung aus, wenn sie sicher welche sind: mit `CACHEDIR.TAG` gekennzeichnet, von Flatpak oder Snap
festgelegt oder die von Chromium und seinen Verwandten. Der Name „Cache“ allein genügt nicht. In die Ablage kommen auch sie.

## Mehrmals hintereinander
- Jeder Wechsel hat einen eigenen Eintrag mit Datum, betroffenen Einstellungen und Größe. Keiner überschreibt einen anderen.
- Ob zwei Einträge zusammenhängen, entscheiden die Pfade, auch bei Ordnern, die ineinander liegen, nie die Programmnamen.
- Rückgängig geht ein Eintrag nur, solange kein später eingesetzter dieselben Pfade betrifft. Unabhängige gehen jederzeit.
- Wieder anwenden geht, bis an denselben Pfaden neu zurückgedreht wurde. Danach lässt sich der Eintrag nur noch herausholen oder löschen.
- Löscht der Benutzer einen Eintrag, bleibt vermerkt, dass es den Schritt gab. Frühere Schritte an denselben Pfaden gehen dann nicht mehr
  rückgängig, nur noch herauszuholen. Davor wird beim Löschen gewarnt.
- Vorgemerkt ist immer höchstens ein Wechsel.

## Ablage
- Im Home unter `~/.local/state/sicherung/ablage`, damit Umbenennen genügt. Sie gehört root (700), kein Programm des Benutzers kommt hinein.
  Als Ganzes verschieben könnte er sie, denn der Ordner darüber gehört ihm. Der Systemteil liegt unter `/etc/sicherung/zurueck`.
- Der Austausch läuft mit den Rechten des Benutzers. root öffnet ihm nur den Ordner dieses Eintrags als Arbeitsverzeichnis.
- Nie Hardlinks zwischen beiden Zuständen. Was heutig bleiben soll, wird kopiert und beim Start noch einmal abgeglichen.
- Hat eine Datei außerhalb schon einen zweiten Namen (Hardlink), ließe sie sich darüber auch in der Ablage ändern. Deshalb liegt daneben eine
  eigene Kopie in `fest/`. Beim Rückgängigmachen und Herausholen gilt immer der Inhalt von damals. Wurde nichts geändert, bleibt auch die
  Verbindung. Das Geänderte wird nie überschrieben, sondern zuerst nach `geteilt/` verschoben, auch wenn es den anderen Namen noch gibt.
  Beim Herausholen liegt es im Ordner „Später geändert“. Mehrere Namen derselben Datei im ausgewählten Bereich bleiben zusammen.
  Vor jedem Wechsel wird davor gewarnt, mit Namen. Liegen alle Namen im ausgewählten Bereich, bleiben sie einfach zusammen, ohne Warnung.
  Bei WLAN, VPN und Druckern kommt die Warnung erst nach dem Linux-Passwort, weil nur root diese Dateien sieht, aber bevor etwas geschieht.
- Prozesse, die mit Benutzerrechten in der Ablage arbeiten, legen ihre Rechte selbst ab und sind über `/proc` nicht einsehbar. Geöffnete Dateien
  überleben den Neustart nicht, und ausgetauscht wird vor der Anmeldung. Ungeprüft: Dienste des Systems, die schon vorher in das Home schreiben.
- Holen, wechseln, herausholen und löschen verlangen das Linux-Passwort. Ansehen, was sich geändert hat, geht ohne.

## Was sich geändert hat
- Verglichen werden Größe, Änderungszeit und ctime. Die ctime setzt der Kernel bei jeder Änderung, Programme können sie nicht zurückstellen. Es kann
  deshalb zu viel genannt werden, zum Beispiel nach geänderten Rechten, aber nicht zu wenig.
- Der Vergleichsstand entsteht direkt nach dem Austausch, vor der Anmeldung. Brauchte der Austausch mehrere Versuche, gibt es keinen.
- Was sich nicht lesen oder vergleichen lässt, heißt „lässt sich nicht feststellen“, nie „unverändert“. Der Hinweis auf Änderungen bis zum
  Neustart steht immer da.

## Verknüpfungen (Symlinks)
- Sie sind eigene Dateien und erweitern nie, was geändert wird. Alles, was im Home oder in der Ablage liest, kopiert, löscht oder umbenennt, geht
  über die Funktionen am Anfang von `zurueckdrehen.py`. Sie öffnen jeden Ordner einzeln, ohne einer Verknüpfung zu folgen.
- Führt ein übergeordneter Ordner woandershin, wird abgelehnt. Wechselt etwas seine Art, wird es als Ganzes behandelt, nie sein früherer Inhalt.
- Ist in einem der Ordner ein anderes Laufwerk eingehängt, wird abgelehnt. Es käme sonst mit in die Ablage.

## Gleichzeitiges und Abbrüche
- Ausgetauscht wird nur beim Start vor der Anmeldung. Sicherungen warten so lange.
- Umbenannt wird mit `RENAME_NOREPLACE` und über geöffnete Ordner, ohne Verknüpfungen zu folgen. Kann das Dateisystem das nicht, wird schon beim
  Holen abgelehnt. Keinen Ersatz mit vorherigem Nachsehen einbauen.
- `beginn.json` hält vor dem ersten Schritt fest, was es gab. Jeder Schritt ist wiederholbar. Erst wenn alles auf der Platte steht, wird das
  Ergebnis vermerkt, dann die Liste, dann die Anzeige, zuletzt verschwindet die Vormerkung.
- Eine Sperre für alles: Holen, Vormerken, Austauschen beim Start, Aufräumen, Herausholen, Löschen und Deinstallieren (`sperren()`).
- Von selbst aufgeräumt wird nur, was sicher bloß aus dem Archiv geholt ist. Hat ein Austausch begonnen, bleibt der Eintrag in der Liste.
- Gelöscht wird erst in der Liste vermerkt, dann auf der Platte. Ein halb gelöschter Eintrag wird nie wieder angeboten.
- Was sich zwischen Bestätigung und Neustart noch ändert, kommt mit in die Ablage. Gewarnt werden kann davor nicht mehr.
