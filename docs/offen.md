# Offen

- **Ganzen Rechner zurückholen: fehlende Zusatzangaben erkennen.** Ob erweiterte Attribute und Zugriffslisten vollständig ankamen, kann Restwell nicht feststellen, restic nennt sie
  in keiner Liste. Als Benutzer ohne root-Rechte verschweigt restic außerdem, wenn es eine nicht setzen darf, und lässt dann auch die übrigen der Datei weg. Ab restic 0.18 nimmt Restwell
  die Angaben aus, an denen das liegt (`security.*`, `trusted.*`). Davor steht im Ergebnis ein Hinweis. Ein echter Vergleich ginge nur, indem `restic dump` das ganze Archiv ein zweites
  Mal liest, das verdoppelt ungefähr die Zeit und bei der Cloud die Datenmenge. Entschieden: Der Hinweis genügt, ein zweites Lesen gibt es nicht
- Jede Kombination nur eines Ziels durchspielen: nur extern, nur Cloud, nur intern
- Test, dass ein im Home eingehängtes Google Drive nie mitgesichert wird (`--one-file-system`, `fremde_mounts`)
- Restzeit der Cloud kennt den Zeitplan der Tempolimits nicht
- Anleitung (`LIESMICH.md`) und die Kommentare in den Einstellungsdateien gibt es nur auf Deutsch. Vorschläge für
  Passwörter bestehen auch auf Englisch aus deutschen Wörtern
- S3 und Backblaze B2 gibt es nur unter „Einstellungen“, „Cloud“, nicht im Assistenten
- Signierte Fassungen: Heute schützt HTTPS den Weg, nicht aber vor einem übernommenen GitHub-Konto. Denkbar: Der
  Verantwortliche signiert jede Fassung mit einem eigenen Schlüssel, `update.py` prüft mit `ssh-keygen -Y verify`
- Andere Distributionen als Ubuntu auf echten Rechnern, dort besonders externe Platten, VeraCrypt und die Oberfläche von Hand
- „Linux neu aufsetzen“ mit grafischem Desktop, Docker und Cloud als Quelle, auf echter Hardware und auf anderen Distributionen
- Oberfläche auf Englisch bei deutschem System: Monatsnamen kommen vom System („25 Dez 2026“)
- Stromausfall auf echter Hardware: In einer VM geprüft, dort bleibt aber heil, was die Platte selbst noch im Zwischenspeicher hat
- Stände lesen, ohne die Fehlertexte von restic auszuwerten: Planung der Zwischenstände, Geschwindigkeitsschätzung der Cloud, Zustand der Cloud
  und die Liste der Stände in der Oberfläche. Dort kann etwas fehlen, ohne dass es dasteht. Gelöscht wird aufgrund dieser Stellen nichts
- Merkdateien nach einem echten Stromausfall: Sie werden ganz oder gar nicht geschrieben, das Verzeichnis selbst wird aber nicht eigens gesichert
- Monatliche automatische Probe-Wiederherstellung
- Andere Benutzer holen ihre eigenen Dateien selbst zurück, ohne das restic-Passwort zu kennen. Der Dienst müsste dafür sicher begrenzen, was er
  herausgibt. Bis dahin macht das der Verwalter (`benutzer-holen`)
- Berichte auf Wunsch an einen Helfer
- **Symbolische Verknüpfungen (Symlinks) überall gleich behandeln.** Regel: Eine Verknüpfung darf gesichert und zurückgeholt werden, sie
  erweitert aber nie, was gesichert oder verändert wird. Beim Zurückdrehen gilt das im Wesentlichen schon (`docs/zurueckdrehen.md`), für
  Sicherung und Wiederherstellung fehlt die durchgehende Prüfung:
  - Sichern: Verknüpfungen als solche, auch ungültige, nie das Ziel. Ihr Ziel ist nur gesichert, wenn es selbst zu einer Quelle gehört.
    Prüfen, ob Restwell darauf hinweisen soll, wenn ein Ziel außerhalb aller Quellen liegt
  - Zurückholen: unverändert, auch absolute Ziele nicht umschreiben. Nie durch eine vorhandene Verknüpfung in ihr Ziel schreiben. Wechsel
    zwischen Datei, Ordner und Verknüpfung berücksichtigen. Durchsehen: `wiederherstellen.sh` (`tar` mit `--keep-directory-symlink`,
    `restic restore` ins vorhandene Home, `chown -R`), `benutzer-holen`, Zurückholen in der Oberfläche
  - Umsetzung an einer Stelle statt vieler Einzelprüfungen, wie jetzt in `dateien.py`: über geöffnete Ordner arbeiten, `openat2` mit `RESOLVE_NO_SYMLINKS` prüfen.
    `O_NOFOLLOW` allein schützt nur den letzten Teil eines Pfads, ein Schrägstrich am Ende hebt Prüfungen wie `islink` auf
  - Tests: Verknüpfung auf Datei und Ordner, absolut und relativ, ungültig, im Kreis, Wechsel zwischen Ordner und Verknüpfung, im
    übergeordneten Pfad, nach außerhalb, mit Schrägstrich am Ende, Austausch zwischen Prüfen und Schreiben, Stromausfall, mehrfaches
    Zurückdrehen und Rückgängigmachen mit wechselnden Zielen. Jedes Mal auch prüfen, dass das Ziel außerhalb unverändert blieb
- **Podman.** Nur die Daten von Docker werden mitgesichert. Die von Podman liegen woanders, auch wenn es sich als `docker` ausgibt.
- **Hardlinks im Home weiterer Benutzer.** `wiederherstellen.sh` holt es mit `restic dump` und schreibt als dieser Benutzer, damit ein Verweis darin root nicht umlenken
  kann. Dabei wird aus jedem Namen einer Datei eine eigene Datei. Das Skript sagt es. Besser wäre `restic restore` in einen Zwischenordner, das braucht doppelt Platz.
- **Hardlinks beim Zurückdrehen wieder verbinden** (zweite Ausbaustufe, Regeln in `docs/zurueckdrehen.md`, Abschnitt 5). Beim Rückgängigmachen kommt heute
  immer eine unabhängige Kopie zurück, auch wenn das Original unverändert ist
- **Hardlinks beim Zurückdrehen auflösen statt nur trennen.** Heute warnt Restwell, nennt die betroffenen Dateien und trennt sie. Geplant: Knopf
  „Weitere Hardlinks suchen ...“ zeigt, wo die anderen Namen liegen. Gehören sie zu einem anderen Programm, kann man es mit auswählen, nie
  automatisch und nur, wenn sie im gewählten Sicherungsstand enthalten sind. Sie zählen dann wie jede Auswahl für Ablage und Reihenfolge. Sonst bleibt:
  trennen oder abbrechen. Werden nicht alle gefunden (Linux kennt nur ihre Zahl), sagt Restwell das. Systembereiche und Ordner anderer Benutzer nie.
  Entschieden: Dokumente kommen nie dazu. Liegt der andere Name dort, bleibt nur trennen oder abbrechen
- **Daten beim Stromausfall wirklich auf der Platte?** Ein Test prüft, dass vor dem Austausch ein `sync` kommt. Ob die Platte ihn befolgt, zeigt nur ein Lauf mit
  `dm-log-writes` oder hartes Ausschalten der VM bei jedem Schreibschritt
- **Vorsicherungen wieder loswerden.** Was mit „Zuerst sichern“ entstand, löscht Restwell nie. Wer den Platz braucht, muss heute restic selbst benutzen
  (`LIESMICH.md`). Denkbar ist ein Knopf mit Passwort und Warnung
- **Änderungen über eingeblendeten Speicher (mmap) in gewöhnlichen Sicherungen.** Ändert ein Programm so eine Datei, kurz nachdem restic sie gelesen hat, bleiben Größe und Zeiten
  manchmal gleich. restic liest sie dann erst wieder, wenn sie sich das nächste Mal ändert. Abhilfe wäre, ab und zu alles neu zu lesen (`--force`), das dauert bei großen Homes lange
- **Kein Platz mehr, während etwas läuft** (Testversion 38, zusammen mit der Durchsicht der Aufrufe). Eine Platzprüfung am Anfang garantiert nichts: Ein anderes Programm kann
  den Platz inzwischen belegen. Gemeint sind auch verbrauchte Inodes (keine neue Datei mehr möglich), Benutzerquoten, Platzmangel in der Fehlerbehandlung selbst und danach
  Stromausfall. Regel: Was vor einem Schritt dauerhaft gespeichert ist, muss genügen, um ihn nach einem Abbruch zu erkennen und sicher weiterzubehandeln. Nie darf das davon
  abhängen, dass sich nach dem Fehler noch etwas schreiben lässt.
  - Geprüft ist: Zurückdrehen, Platte voll bei einzelnen Schreibschritten des Austauschs (`tests/austausch.py`). Merkdateien der Sicherung nicht schreibbar: gesichert wird,
    gelöscht nichts (`tests/staende.sh`)
  - Erledigt in Testversion 38, `dienst.sh`: Arbeitslisten, Telegram, Köderliste, Liste der Stände, Archivprüfung, Zeitpunkte, Übersicht (`tests/staende.sh platzmangel`, nachgestellt)
  - Erledigt in Testversion 38, `sammeln.sh`: Lücken vermerken, Platz vorher prüfen, Reste nach einem Stromausfall, halbe Pakete (`tests/staende.sh sammelplatz`, nachgestellt: Das ganze
    Skript läuft mit 19 verschiedenen Grenzen)
  - Erledigt in Testversion 38, Installation und Update: erst alles danebenlegen, dann umschalten (`tests/einrichten.sh`, nachgestellt: Der Platz geht an jeder Stelle
    dauerhaft aus, danach ein zweiter Anlauf). Nicht geprüft: Platzmangel in der Paketverwaltung selbst, davor schützt nur der Blick auf den freien Platz vorher
  - Erledigt in Testversion 38, Umschalten beim Update: der ganze Programmordner in einem Schritt, der Rest nach einer Liste, die nach einem Abbruch beim Hochfahren abgearbeitet wird
    (`abschliessen.sh`). `tests/einrichten.sh` lässt an jeder Stelle auch das Umbenennen scheitern und den Strom ausfallen (nachgestellt). Für echte VMs gibt es `tests/vm/update-abbruch.sh`
  - Bekannt: Kann das Dateisystem zwei Ordner nicht in einem Schritt tauschen, gibt es beim Update einen winzigen Augenblick ohne Programme. Ein laufender Upload kann dann scheitern und
    geht später weiter. ext4, btrfs und xfs können es
  - Benutzerquoten sind vorher nicht zu sehen, der Blick auf den freien Platz nennt sie nicht. Dann hilft nur die Meldung, wenn das Schreiben scheitert
  - Bekannt: Wird die Prüfung des **ganzen** Archivs unterbrochen, löscht Restwell dort keine alten Stände mehr, bis sie einmal ganz durchläuft. Eine unterbrochene Stichprobe wiederholt es
    dagegen von selbst
  - Bekannt: Ist die Platte mit dem Archiv voll, räumt Restwell dort auch nicht auf, denn ein neuer Stand ist noch nicht bestätigt. Der Benutzer muss selbst Platz schaffen.
    Meldungen auf dem Bildschirm stehen in einer Datei und fehlen, wenn auf der Systemplatte gar nichts mehr geht. Telegram und Protokoll gehen dann noch
  - Erledigt in Testversion 38, Zurückdrehen und Rückabwicklung: Platte an jeder Stelle einmalig oder dauerhaft voll, auch über mehrere Neustarts und mit Stromausfall danach
    (`tests/austausch.py abbrueche`, `tests/zurueckdrehen.py strom` und `garantien`, nachgestellt). Nicht geprüft: Platzmangel in `tar` beim Holen aus dem Archiv
  - Zu prüfen: Inodes und Quoten, `wiederherstellen.sh` samt halb installierten
    Programmen, Archiv auf einer wirklich vollen Platte, Anzeige des Fortschritts
  - Tests: den Platz an jeder einzelnen Stelle ausgehen lassen, nicht nur mit voller Platte anfangen. Einmalig und dauerhaft. In der VM echte kleine Laufwerke, die ein
    zweites Programm währenddessen füllt
- **Ganzen Rechner zurückholen: Schutz des Archivs geht mittendrin verloren** (P2). Endet der Nebenlauf, der das Archiv gesperrt hält, während noch geschrieben wird, soll Restwell das
  bemerken und im Ergebnis sagen (`Restic.gesperrt` in `rechner.py`)
- **Ganzen Rechner zurückholen: Schreibfehler ganz am Ende** (P2). Meldet die Platte beim letzten Schritt einen echten Schreibfehler, genügt der Rat „neu starten und nach dem Namen sehen“
  nicht. Das Ergebnis ist dann nicht bestätigt, und der Inhalt muss noch einmal geprüft werden (`_umbenennen` und `schluss` in `rechner.py`)
- **Verlorene Bestätigung nachholen** (P2). Lässt sich nach einer Sicherung nicht merken, dass sie vollständig war (Systemplatte voll), bleibt dieser Stand dauerhaft unbestätigt. Gelöscht wird
  dadurch nichts, und der nächste vollständige löst ihn ab. Nachträglich bestätigen darf Restwell ihn nur mit einem eigenen Nachweis. Alter, ein neuerer Stand oder ein lesbares Archiv
  genügen nicht. Zu testen über zwei Läufe, dazwischen ist wieder Platz
- **Warnen, wenn sich aus der Cloud nicht lesen lässt** (P1). Mit dem rclone 1.60.1 aus Ubuntu 26.04 bleibt das Lesen über ein SFTP-Ziel stehen. Hochladen geht, deshalb fiele es erst beim
  Zurückholen auf. Restwell soll nach dem Hochladen eine kleine Probe lesen, mit Zeitgrenze, und sonst sagen, was zu tun ist.
- **Speichergrenze (Quota) erreicht: Anzeige sagt es erst nach 15 Minuten** (P3). restic hält das für vorübergehend und versucht es so lange weiter. Die Anzeige zeigt dabei „Sichere …“ mit einer
  Restzeit. Danach bricht Restwell richtig ab und nennt den Grund (Ubuntu 26.04, echt geprüft).
- **Nach dem Zurückholen: fremd klingende Zeilen in den Startmeldungen** (P3). `wiederherstellen.sh` hebt vorhandene Dateien unter `/etc` als `NAME.vor-wiederherstellung` auf. Liegen sie bei
  den Diensten von systemd, nennt es sie bei jedem Neuladen „not a valid unit name, ignoring“. Das schadet nicht, versteht aber niemand, und jedes weitere Zurückholen macht daraus mehr.
  Besser an einem Ort außerhalb aufheben. Löschen darf Restwell davon nur, was genau gleich geblieben ist
