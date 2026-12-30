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
sind nicht lesbar oder stammen aus einem anderen Lauf, oder der Ordner war im Stand leer (vielleicht ein eingehängtes Laufwerk). Sonst gilt die
Datei als später dazugekommen. Ein Irrtum bleibt möglich, verloren geht dabei nichts.

Zwischenspeicher lösen keine Frage und keine Warnung aus, wenn sie sicher welche sind: mit `CACHEDIR.TAG` gekennzeichnet, von Flatpak oder Snap
festgelegt oder die von Chromium und seinen Verwandten. Der Name „Cache“ allein genügt nicht. In die Ablage kommen auch sie.

## Mehrmals hintereinander
- Jeder Wechsel hat einen eigenen Eintrag mit Datum, betroffenen Einstellungen und Größe. Keiner überschreibt einen anderen.
- Ob zwei Einträge zusammenhängen, entscheiden die Pfade, auch bei Ordnern, die ineinander liegen, nie die Programmnamen.
- Rückgängig geht ein Eintrag nur, solange kein später eingesetzter dieselben Pfade betrifft. Unabhängige gehen jederzeit.
- Wieder anwenden geht, bis an denselben Pfaden neu zurückgedreht wurde. Danach lässt sich der Eintrag nur noch herausholen oder löschen.
- Vorgemerkt ist immer höchstens ein Wechsel.

## Ablage
- Im Home unter `~/.local/state/sicherung/ablage`, damit Umbenennen genügt. Sie gehört root (700), kein Programm des Benutzers kommt hinein.
  Als Ganzes verschieben könnte er sie, denn der Ordner darüber gehört ihm. Der Systemteil liegt unter `/etc/sicherung/zurueck`.
- Der Austausch läuft mit den Rechten des Benutzers. root öffnet ihm nur den Ordner dieses Eintrags als Arbeitsverzeichnis.
- Nie Hardlinks zwischen beiden Zuständen. Was heutig bleiben soll, wird kopiert und beim Start noch einmal abgeglichen.
- Holen, wechseln, herausholen und löschen verlangen das Linux-Passwort. Ansehen, was sich geändert hat, geht ohne.

## Gleichzeitiges und Abbrüche
- Ausgetauscht wird nur beim Start vor der Anmeldung. Sicherungen warten so lange.
- Umbenannt wird mit `RENAME_NOREPLACE` und über geöffnete Ordner, ohne Verknüpfungen zu folgen. Kann das Dateisystem das nicht, wird schon beim
  Holen abgelehnt. Keinen Ersatz mit vorherigem Nachsehen einbauen.
- `beginn.json` hält vor dem ersten Schritt fest, was es gab. Jeder Schritt ist wiederholbar. Erst wenn alles auf der Platte steht, wird das
  Ergebnis vermerkt, dann die Liste, dann die Anzeige, zuletzt verschwindet die Vormerkung.
- Oberfläche und Terminal schließen sich durch eine Sperre gegenseitig aus.
- Gelöscht wird erst in der Liste vermerkt, dann auf der Platte. Ein halb gelöschter Eintrag wird nie wieder angeboten.
- Was sich zwischen Bestätigung und Neustart noch ändert, kommt mit in die Ablage. Gewarnt werden kann davor nicht mehr.
