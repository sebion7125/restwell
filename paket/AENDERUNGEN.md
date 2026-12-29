# Änderungen

## Fassung 19 (Testversion 23)
- Behoben: Auf Systemen mit restic vor Version 0.17, zum Beispiel Ubuntu 24.04, holte „Linux neu aufsetzen“ das Home nicht zurück.
  Programme und Einstellungen kamen, die eigenen Dateien nicht, und in der Liste der offenen Punkte stand nur „Beim Zurückspielen
  des Home gab es Fehler“. Die Sicherungen selbst sind in Ordnung und lassen sich jetzt ganz zurückholen

## Fassung 19 (Testversion 22)
- Neu: Restwell lässt sich wieder entfernen, unter „Einstellungen“, „Entfernen“ oder mit `sicherung.sh deinstallieren`. Archive
  bleiben immer liegen, auf Platten und in der Cloud
- Einstellungen und Passwort bleiben auf Wunsch erhalten, eine neue Installation macht dann dort weiter. Wer auch sie löscht,
  muss vorher das restic-Passwort eingeben
- Behoben: Ließ sich die Liste der installierten Pakete nicht lesen, entstand trotzdem ein neuer Systemteil mit leerer Liste. Jetzt
  bleibt der vorige, und die tägliche Sicherung weist darauf hin
- Behoben: „Linux neu aufsetzen“ wählte beim Systemteil auch einen unvollständigen Stand, ohne zu warnen. Jetzt geht der letzte
  vollständige vor
- Behoben: Klappt auf Arch die Aktualisierung des Systems nicht, installiert „Linux neu aufsetzen“ keine einzelnen Pakete mehr
- Behoben: Einige Grundprogramme setzte Restwell stillschweigend voraus, zum Beispiel `perl` (fehlt auf Fedora) oder `cmp` und `diff`
  (fehlen auf openSUSE). Bei jeder Installation und jedem Update prüft es sie jetzt und installiert, was fehlt
- Übersicht und Bericht zeigen, wenn ein Stand in der Cloud noch nicht als vollständig bestätigt ist

## Fassung 19 (Testversion 21)
- Restwell lässt sich jetzt auch auf Fedora, Arch, openSUSE und Debian installieren. Fehlende Programme holt es dort über die
  eigene Paketverwaltung. Getestet ist das in virtuellen Maschinen, auf echten Rechnern bisher nur Kubuntu 26.04
- „Linux neu aufsetzen“ sichert und holt Programme auch auf diesen Systemen zurück. Auf einer anderen Distribution als vorher
  werden sie nur aufgelistet, nicht installiert
- Fehlen Snap oder Flatpak auf dem neuen System, kommen deren Programme als Liste ins Home, statt still zu fehlen
- Behoben: Liegt das Archiv auf der Systemplatte, brach „Linux neu aufsetzen“ mit „Archiv lässt sich nicht öffnen“ ab
- `sicherung.sh schutz` meldet jetzt, wenn der Sicherungsdienst gar nicht startet. Bisher fehlte dazu eine Zeile

## Fassung 19 (Testversion 20)
- Die Änderungsliste erscheint beim Update in der eingestellten Sprache. Fehlt eine Übersetzung, kommt der englische Eintrag, sonst
  der deutsche

## Fassung 19 (Testversion 19)
- Nach einem Neustart geht eine unterbrochene Sicherung ohne die übliche Viertelstunde Wartezeit weiter, sobald die Laufwerke da
  sind. Die Übersicht sagt bei einem unterbrochenen Upload, wie lange es höchstens dauert
- Nach dem Anmelden stand bei der internen Platte noch bis zu einer Minute „Nicht erreichbar“, obwohl sie schon eingehängt war. Jetzt
  springt die Anzeige sofort um, und in den ersten Minuten steht dort „Noch nicht bereit“ statt einer roten Warnung
- Wartet eine Sicherung auf ein nicht eingehängtes Laufwerk oder auf eine andere Sicherung, steht das jetzt im Protokoll. Bei
  externen Platten kommt für das Laufwerk auch eine Meldung. Bisher sah es aus, als hinge der Start
- Der Hinweis „steckt vermutlich noch und kann heraus“ erscheint auch, wenn gleichzeitig eine zweite externe Platte verbunden ist

## Fassung 19 (Testversion 18)
- Hetzner Storage Box und eigener Server (SFTP) lassen sich im Assistenten einrichten, in der Oberfläche und im Terminal. Ein
  Befehl zum Abtippen ist nicht mehr nötig: Restwell hinterlegt seinen Schlüssel selbst und probiert den Zugang aus. Das Passwort
  des Anbieters wird einmal gebraucht und nicht gespeichert
- Eine echte Storage Box wird am veröffentlichten Fingerabdruck von Hetzner erkannt
- Ein vorhandener Zugang wird erst ersetzt, wenn der neue funktioniert
- Nach einem Wechsel des Anbieters oder Ordners legt die Cloudsicherung dort ein neues Archiv an. Bisher blieb sie hängen
- Der Alarm beim Sichern auf eine externe Platte sagt jetzt, dass der neue Stand schon dort liegt
- Ein neuer Alarm ist in der Oberfläche sofort zu sehen, nicht erst nach bis zu einer Minute. Die Meldung sagt, wo er aufgehoben wird
- Wird die Sprache mitten in einer Sicherung umgestellt, sind deren Meldungen nicht mehr gemischt
- Übersicht und `sicherung.sh platten` zeigen, welche externe Platte zuletzt abgeschaltet wurde und vermutlich noch steckt. Bei
  allen anderen steht jetzt „nicht verbunden“ statt „abgeschaltet, kann heraus“
- Neu im Terminal: `sicherung.sh sftp-neu`
- Das Update sieht wirklich nach, ob ein laufender Upload weiterging. Bisher stand das immer da
- `sicherung.sh schutz` nennt kein Laufwerk mehr doppelt

## Fassung 19 (Testversion 17)
- Beim Update zeigt jeder Abschnitt, bei welchem Schritt er ist: Verbinden, Laden (mit Menge), Vergleichen, Systemteil sammeln
- Ein neuer Stand in der Cloud gilt erst als vollständig, wenn das dort bestätigt ist. So wählt auch ein neuer Rechner nie von
  selbst einen unvollständigen. Ältere Stände gelten wie bisher
- Gibt es gar keinen vollständigen Stand, wählt die Wiederherstellung nicht mehr von selbst einen unvollständigen
- Restwell gibt es auch auf Englisch: Oberfläche, Terminal, Berichte und Telegram. Umstellen unter „Einstellungen“,
  „Sprache / Language“ oder mit `sicherung.sh sprache en`. Wer schon eingerichtet ist, behält Deutsch. Weitere Sprachen sind je
  eine Datei in `paket/sprachen`
- Neue Rechner mit anderer Systemsprache: Cloud-Auswahl und Köderdatei benutzen die Ordner, die es dort gibt, etwa `Documents`
- Die Versionsangabe heißt jetzt „Restwell 19“

## Fassung 19 (Testversion 16)
- Zwischenstände bleiben, bis wirklich ein vollständiger Stand da ist
- Übersicht und Bericht zählen unvollständige Stände nicht mehr als vollständige Sicherung, sondern zeigen sie gelb an
- Die Wiederherstellung nimmt ohne Angabe den neuesten vollständigen Stand und nennt einen neueren unvollständigen

## Fassung 19 (Testversion 15)
- Beim Update steht jetzt da, worauf gerade gewartet wird: Download, Systemteil, Zustand der Sicherungen

## Fassung 19 (Testversion 14)
- Zum Ausprobieren des Updates. Am Programm ist nichts geändert, der Teststand ist nachgeführt

## Fassung 19 (Testversion 13)
- Das Programm heißt jetzt Restwell. Befehle, Einstellungen und Archive heißen weiter wie bisher
- Update aus dem Programm: „Einstellungen“, „Update“ oder `sicherung.sh update`. Nie von selbst
- Die installierte Fassung steht unter „Einstellungen“, „Update“ und in `sicherung.sh fassung`

## Fassung 19 (Testversion 12)
- Abgebrochene große Sicherungen: Zwischenstände, aus denen sich schon Gesichertes zurückholen lässt
- Unvollständige Stände sind gekennzeichnet und verdrängen beim Aufräumen keinen vollständigen
- Trojaner-Alarm auf der externen Platte auch dann, wenn die interne Sicherung einer Quelle gescheitert ist
- Mehrere Rechner in einem Archiv werden auseinandergehalten
- Zu einem älteren Stand holt die Wiederherstellung den Systemteil aus derselben Zeit
