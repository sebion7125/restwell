# Abnahme von Fassung 19

[English](abnahme.en.md)

Stand 02.01.2027, Testversion 38. **Echt** heißt: auf einem Laptop mit Kubuntu 26.04. **Nachgestellt** heißt: in virtuellen
Maschinen mit Ubuntu 26.04, echtem systemd und echtem VeraCrypt (`docs/testumgebung.md`). Seit Testversion 17 auch
auf einem Desktop mit mehreren Laufwerken, Einzelheiten unten.

## Echt
- Installation und Einrichtung über den Assistenten der Oberfläche
- Sicherung auf eine interne NTFS-Platte mit eigenen Dateien, Wiederherstellung davon
- Upload nach Google Drive über rclone, mit sehr wenigen Daten
- Handy-Hotspot erkannt, der Upload wartet
- Update von Testversion 13 auf 14 über den Knopf in der Oberfläche, direkt von GitHub
- Update eines Desktops von Fassung 18 auf Testversion 17, während ein großer Upload läuft: Einstellungen und Listen übernommen,
  der Upload lief im selben Dienstlauf weiter (Hetzner Storage Box, rund 200 von 265 GiB). Sein Ende und die erste tägliche
  Sicherung danach stehen noch aus
- Desktop mit Testversion 17: Vorabvergleich, dann eine verschlüsselte externe Platte (VeraCrypt) mit vier Quellen, während der Upload lief:
  Passwortabfrage, Sicherung, Archivprüfung ohne Fehler, abgeschaltet. Zwischenspeicher zählten nicht mehr für den Alarm. Ein absichtlich
  gelöschter großer Ordner löste ihn aus, die Entwarnung wirkte
- Mit Fassung 18 auf demselben Desktop: Nach zwei Verbindungsabbrüchen der Storage Box ging der Upload nach etwa vier Minuten
  von selbst weiter
- Neustart mit Testversion 13: läuft danach ohne Eingriff weiter
- Stichproben aus allen eingerichteten Sicherungen zurückgeholt und alle Archive vollständig geprüft (Angabe des Benutzers,
  mit welcher Testversion ist nicht festgehalten)

## Nachgestellt
Desktop: Laufwerke D und H mit VeraCrypt, F mit ext4, Cloud über SFTP.

Alle Distributionen mit Zwischenständen von Testversion 21 und 22, je eine frische virtuelle Maschine, `tests/vm/distribution.sh` und
`distribution-zurueck.sh`:
- Installation samt fehlender Programme, Einrichtung über einen fertigen Plan, tägliche Sicherung auf die Systemplatte, Zeitgeber,
  `sicherung.sh schutz` ohne ❌, Systemteil, Archivprüfung ohne Fehler, Dateien zurückgeholt und verglichen, Oberfläche startet
  (ohne Bildschirm), zweite Installation darüber. Danach ein Programm entfernt und mit `wiederherstellen.sh` zurückgeholt, alles bis „Fertig“
- Bestanden: Ubuntu 26.04, Ubuntu 24.04 (restic 0.16.4), Debian 13, Fedora 44 mit SELinux (restic 0.19.1), Arch und openSUSE Tumbleweed mit SELinux
- Dabei gefunden und behoben: SELinux ließ den Dienst nicht starten, `wiederherstellen.sh` öffnete kein Archiv auf der Systemplatte.
  Nur auf openSUSE beim Zurückholen des Systems: `tar` lief endlos, falscher Alarm zu den sudo-Regeln, SELinux-Kennzeichen fehlten
- Nicht dabei: externe Platten, VeraCrypt, Cloud, Bedienung der Oberfläche, Snap- und Flatpak-Programme, neues System auf leerer Platte (für Ubuntu 26.04 siehe unten)

Linux neu aufsetzen mit Testversion 22, Ubuntu 26.04, `tests/vm/neuaufsetzen.sh`: Ein eingerichteter Rechner sichert auf eine externe
ext4-Platte, sie kommt an ein frisch aufgesetztes System, dort weiter nach der Anleitung, mit Passwortabfrage im Terminal und Neustart:
- Zurück und startbar: GIMP und VLC, VS Code aus fremder Paketquelle, Snap (btop, hello-world, nvim als „classic“), Flatpak (eins fürs
  System, eins nur für den Benutzer). Ein von Hand installiertes `.deb` ist auch wieder da
- Einstellungen: eigener Dienst läuft, sudo- und udev-Regel, sysctl, Cron, `/opt`, Gruppe
- Home: alle 2838 Dateien mit gleichem Inhalt, gleichen Rechten, Zeiten und Verweisen
- Restwell neu installiert: Einstellungen noch da, sichert ins alte Archiv weiter, Archivprüfung ohne Fehler
- Nicht dabei: grafischer Desktop (Programme nur mit einem kurzen Befehl gestartet), der Installer vom USB-Stick (stattdessen das
  Cloud-Abbild), VeraCrypt, Docker, Cloud als Quelle, echte Hardware. Erweiterungen von VS Code fehlten schon auf dem alten Rechner,
  weil der Test sie nicht installiert bekam. Er merkt das jetzt, ist damit aber noch nicht wieder gelaufen

Von Hand installierte Pakete mit Testversion 23, `tests/vm/eigene-pakete.sh`: auf einem alten System installiert, gesichert, auf einem
frischen System zurückgeholt:
- Ubuntu 26.04, Ubuntu 24.04 und Debian 13: vier große Programme direkt vom Hersteller, eins davon mit eigenem Dienst. Alle wieder da,
  in gleicher Version, jede Datei mit gleichem Inhalt, gleichen Rechten und Eigentümern. Der Dienst läuft, die Programme starten
  (ohne Bildschirm, zwei davon nur mit der Versionsabfrage)
- Fedora 44, openSUSE Tumbleweed und Arch: Restwell sichert solche Pakete dort nicht. Gibt es sie in keiner Paketquelle, stehen sie
  nach dem Zurückholen vollzählig in der Liste der offenen Punkte
- Das Home ist auf allen sechs Systemen gleich zurück
- Dabei gefunden und behoben: Mit restic 0.16.4 (Ubuntu 24.04) kam das Home gar nicht zurück. Die früheren Prüfungen dort holten nur
  einzelne Dateien und ein Programm zurück und merkten es nicht

Alte Programmversionen mit Testversion 24 auf Ubuntu 24.04 (restic 0.16.4, Qt 6.4, rclone 1.60):
- Verbindungstest zu einem SFTP-Speicher: kein Archiv, falsches Passwort und keine Verbindung werden richtig unterschieden. Vorher
  hieß es immer „Keine Verbindung“. Danach erster Upload bis „fertig“
- `tests/oberflaeche.py`, `anzeige.py`, `alarm.sh` und `staende.sh` laufen dort durch
- Angehaltener Upload: restic vor 0.17 lässt eine Sperre im Archiv liegen, neuere nur nach einem harten Abbruch. Der nächste Lauf
  entfernt sie und meldet es, die Sperre eines laufenden Uploads bleibt (`tests/staende.sh`)

Testversion 38, was geschieht, wenn der Platz ausgeht, der Strom ausfällt oder anderes gleichzeitig läuft. In VMs mit Ubuntu 24.04 und 26.04, Debian 13, Fedora 44,
openSUSE Tumbleweed und Arch, mit `a6b1518` im öffentlichen Repo:
- Ohne Fehler auf allen sechs: Installation, weitere Benutzer, Wiederherstellung, `vollstaendig.sh`, `docker.sh` samt echtem Neustart
- Strom weg an sieben Stellen eines Updates (`update-abbruch.sh`): danach war immer ganz die alte oder ganz die neue Fassung da, und frühere Sicherungsstände blieben
- Update während eines Uploads (`rclone.sh`): Der Upload läuft weiter und wird fertig. Begann er noch mit Testversion 36, auch das, geprüft auf fünf der sechs Systeme
- Volle Laufwerke (`platzmangel.sh`): Die vorige Sammlung der Systemeinstellungen und frühere Sicherungsstände bleiben, ein Update wird ganz oder gar nicht wirksam.
  Auf openSUSE wurde die Platte beim Update nicht voll, der Fall ist dort also nicht geprüft
- Gefunden und behoben, danach **nur auf Ubuntu 26.04** wiederholt: Ein anderes Laufwerk am Ort des internen Archivs wurde nicht bemerkt. Nach einem Update blieb ein alter Programmordner liegen
- Nur auf Ubuntu 26.04: Speichergrenze für einen Benutzer (Quota) erreicht. Restwell bricht nach einer Viertelstunde ab, so lange versucht restic es weiter
- Nicht von Restwell: Mit dem rclone 1.60.1 aus Ubuntu 26.04 bleibt das Zurückholen über ein SFTP-Ziel stehen, auch mit restic allein. Hochladen geht, und mit rclone 1.71.2 von rclone.org geht beides.
  Restwell warnt davor noch nicht
- Ausgelassen: ganzen Rechner zurückholen auf Fedora, Arch und openSUSE, dort hing es mit restic ab 0.19. Die Korrektur dafür ist noch nicht in VMs geprüft
- Nur nachgestellt (`tests/staende.sh`, `tests/wolke.sh`): Die Übersicht nennt das eigene Archiv und bewusst Abgewähltes nicht mehr als fehlend

Testversion 36, ob Restwell merkt, wenn ein anderes Programm nicht getan hat, was es sollte. Gezielt in frischen VMs mit Ubuntu 24.04 und 26.04, Debian 13,
Fedora 44, openSUSE Tumbleweed und Arch, mit `7d775e8` im öffentlichen Repo, je 88 bis 90 Punkte ohne Fehler:
- Installation, weitere Benutzer, Wiederherstellung, `vollstaendig.sh` und `docker.sh`
- Neu in `docker.sh`, mit echtem Docker: Ein angehaltenes Programm lässt sich nicht fortsetzen. Der Bericht nennt es, der nächste Lauf setzt es fort. Nach einem echten Neustart der
  VM ist keine Pause von Restwell übrig, und was danach der Benutzer anhält, bleibt stehen
- Nur nachgestellt (`tests/staende.sh`, `tests/benutzer.sh`): Docker antwortet beim Anhalten nicht oder lehnt es ab, die Liste der angehaltenen Programme lässt sich nicht speichern,
  Abfragen von Paketen, Benutzern und Gruppen scheitern, Listen lassen sich beim Zurückholen nicht lesen
- Nicht noch einmal gelaufen, weil dort nichts geändert wurde: Cloud, Zurückdrehen von Einstellungen und Stromausfall

Testversion 35, ob eine Sicherung wirklich vollständig ist und ob das Zurückholen das erkennt. In frischen VMs mit Ubuntu 24.04 und 26.04, Debian 13, Fedora 44,
openSUSE Tumbleweed und Arch:
- Alle Abläufe, je System 250 bis 263 Prüfpunkte ohne Fehler: Debian, openSUSE und Arch mit `5f946d4` im öffentlichen Repo, Ubuntu und Fedora mit `490bf5d`. Ein erster Anlauf mit
  sechs VMs zugleich war nicht verwertbar, weil die Platte der Testmaschine voll lief
- Neu dabei `tests/vm/vollstaendig.sh`: fehlender Container, Daten, die sich beim Sichern ständig ändern, veralteter oder fehlender Systemteil. Danach wirklich zurückgeholt
  und die Inhalte verglichen, auch bei einem zweiten Benutzer samt erweiterten Rechten
- Was danach noch korrigiert wurde, lief gezielt mit `4880745` auf allen sechs Systemen, je 79 bis 81 Punkte ohne Fehler: Installation, weitere Benutzer, Wiederherstellung,
  `vollstaendig.sh` und `tests/vm/docker.sh`
- `docker.sh` nimmt echtes Docker: Ein Programm schreibt ständig, Docker antwortet nicht, seine Daten sind abgewählt. Gelöschte Daten kamen aus dem Archiv mit gleicher Prüfsumme
  zurück, und solange noch ein Programm läuft, rührt das Skript sie nicht an
- Nur nachgestellt: Docker lässt sich nicht anhalten oder danach nicht starten, einzelne Abfragen scheitern, Docker wurde entfernt oder durch Podman ersetzt (`tests/staende.sh`)
- Nicht getestet: eine echte Unterbrechung der Cloudsicherung mit der neuen Kennung für zusammengehörige Sicherungsstände, Docker mit verlegtem Datenordner

Testversion 34, gegenüber Testversion 33 nur die Anzeige, ob die Cloud erreichbar ist:
- Installation und Cloudsicherung in frischen VMs mit Ubuntu 24.04 und 26.04, Debian 13, Fedora 44, openSUSE Tumbleweed und Arch, ohne Fehler. Dabei mit
  `tests/vm/cloud-takt.sh`: Der Speicher lehnt ab und ist danach wieder da, DNS fällt aus, der Verbindungstest frischt die Übersicht auf. Den Cloudspeicher spielte ein
  zweiter Benutzer derselben VM
- Im ersten Anlauf schlugen dort drei Prüfungen fehl, alle wegen Fehlern im Test selbst. Der Cloudteil wurde danach auf allen sechs Systemen wiederholt
- Nur nachgestellt: der Takt in der Oberfläche, hängende Abfragen, mehrere Abfragen zugleich, unlesbare Sicherungsstände (`tests/oberflaeche.py`, `wolke.sh`, `platz.sh`, `netz.py`)
- Nicht getestet: eine echte Storage Box, Google Drive, eine echte Unterbrechung der Internetverbindung, VPN

Ganzen Rechner zurückholen, Schritt 1 (nur in neue, leere Ordner), seit Testversion 38 dabei. Zwei Reviews fanden elf Punkte. Die Korrekturen aus dem zweiten und den
zusammengeführten Stand hat noch niemand von außen durchgesehen:
- Mit echtem restic 0.16.4, 0.17.3 und 0.18.1, `tests/rechner.py`: Auswahl der Stände, Inhalte, Rechte, Eigentümer nach Namen, Hardlinks, Abbruch, volle Platte,
  unvollständige Sicherungen bis zum Ergebnis, lückenhafte Liste der Eigentümer, Zugriffsrechte für Unbekannte, Sperre gegen Aufräumen. Einzeln gemessen: Die Sperre erneuert sich nach 5 Minuten
- Mit echtem systemd 255, aber nur in einem Container mit Ubuntu 24.04 statt in einer VM, `tests/vm/rechner.sh`: Dienst, Abschottung, Abbruch, `rechner.py` wie auf einem
  frischen Rechner. Dabei gefunden und behoben: Anführungszeichen im Zielpfad, eine übrige restic-Sperre nach dem Abbrechen,
  und dass der Dienst trotz Härtung das ganze Archiv beschreiben konnte. Geprüft werden jetzt die wirklichen Rechte des laufenden Dienstes und Schreibversuche daneben
- Abbruch in jedem Augenblick, `tests/rechner.py abbruchstellen`: an jeder Programmzeile des Zurückholens und der Abfrage einmal, auch mitten im Start von restic. restic und systemd sind dabei nur
  nachgestellt. Gefunden und behoben: Kam der Abbruch genau beim Start, konnte Restwell hängen bleiben, die Sperre im Archiv liegen bleiben oder die Abfrage im Hintergrund weiterlaufen
- Platz geht unterwegs aus, `tests/rechner.py platzmangel`: auf echten kleinen ext4-Laufwerken mit echtem restic, Platz und Inodes, je an vier Stellen, auch beim zweiten von drei Ordnern. Dazu jeder einzelne Schreibschritt des
  Ablaufs, einmalig und dauerhaft, mit Blick auf die Platte wie nach einem Stromausfall, dabei ist restic nur nachgestellt. Quoten nur nachgestellt, dem Kernel hier fehlen sie. Gefunden und
  behoben: ein leerer Rest ohne Hinweis, ein falscher Ordnername in der Meldung, ein verlorenes Ergebnis, Inodes blieben bei der Prüfung am Anfang unbeachtet
- Im selben Container: `wiederherstellen.sh` ganz allein, ohne `restwell-sprache`, holt Programm, Systemeinstellung und Home zurück (`tests/vm/distribution-zurueck.sh cowsay allein`),
  ebenso mit dem Ordner. Dabei gefunden und behoben: Endete die Eingabe bei der Auswahl, hing das Skript. Die übrigen Ordner wirklich zu holen, prüft dort nur `tests/vm/rechner.sh`
- Nur nachgestellt: Fenster und Bedienung im Terminal
- Nicht getestet: echte VM, Ablehnung von FAT32, exFAT und NTFS (nur mit einer Attrappe), Passwortfenster, externe und verschlüsselte Platten, Cloud, SELinux, große Datenmengen

Testversion 33, Zwischenstand. Das Zurückdrehen ist nach zwei Reviews noch einmal von Grund auf neu gebaut (`docs/zurueckdrehen.md`):
- In frischen VMs mit Ubuntu 24.04 und 26.04, Debian 13, Fedora 44, openSUSE Tumbleweed und Arch: Installation, weitere Benutzer, Stände öffnen,
  Wiederherstellung, harter Abbruch und Stromausfall ohne Fehler
- Zurückdrehen mit `tests/vm/zurueckdrehen.sh` und echten Neustarts, 113 Punkte: Strom weg mitten im Austausch, hängender Austausch, Reparatur auf beiden
  Wegen, mehrmals hintereinander, Hardlinks, Verknüpfungen, eingehängter Ordner. Ohne Fehler auf Ubuntu 26.04
  (ext4), Fedora 44 (Btrfs, SELinux) und openSUSE (XFS)
- Dabei gefunden und behoben: XFS ändert beim Tauschen die Zeit der Ordner, deshalb nahm Restwell dort jeden Austausch zurück. Ubuntu 24.04, Debian und
  Arch liefen mit dem Stand direkt vor dieser Korrektur, ohne Fehler beim Zurückdrehen. Mit der Korrektur selbst wurden sie nicht wiederholt
- Der Stand danach (`a6be9cf` im öffentlichen Repo) lief vollständig auf allen sechs Systemen, je 201 bis 203 Prüfpunkte ohne Fehler, samt
  Warten auf eine wirklich gesperrte Paketverwaltung unter Ubuntu und Debian. Der nächste (`42b5496`) ebenso auf Fedora 44 und Ubuntu 26.04
- Danach fand ein Review ohne Vorwissen acht weitere Fehler, zwei davon beim gewöhnlichen Sichern (fehlende Container, Systemteil gemischt nach einem
  Abbruch). Ein gezielter Lauf auf Fedora 44 bestand mit 136 Punkten und einem Fehler: Beim Zurückdrehen aus dem Archiv ging die Dateigruppe verloren
- Ein zweites unabhängiges Review fand weitere Fehler: Aufräumen löschte Stände anderer Rechner, Laufwerke im Home fehlten ohne Hinweis, die Sicherung vor dem
  Rückgängigmachen wurde verdrängt. Drei weitere Reviews dieser Korrekturen fanden
  noch 14 Lücken, darunter „Gesichert“ ohne Vergleich mit dem Archiv
- Der Stand mit all diesen Korrekturen (`56a8434` im öffentlichen Repo) lief vollständig auf allen sechs Systemen, je 207 bis 209 Prüfpunkte ohne Fehler. Erstmals dabei: die
  Dateigruppe wie damals, ein echtes Laufwerk im Home, und „Zuerst sichern“ über den echten Helfer und Dienst samt Vergleich mit dem Archiv
- Von diesen Korrekturen nur nachgestellt, mit echtem restic 0.18.1 und zum Teil 0.16.4: Stände mehrerer Rechner in einem Archiv, Änderungen über eingeblendeten Speicher (mmap),
  harter Abbruch mitten im Vergleich, mehrere Läufe zugleich, zu wenig Platz auf der Systemplatte, „Zuerst sichern“ in die Cloud oder auf eine externe Platte
- Vorher fanden vier weitere Reviews und drei Fassungen eines neuen Tests noch 24 Fehler in Ausnahmefällen: mehrere und gescheiterte Reparaturen, Stromausfall beim
  Abschließen, Programme mit lange offenen Dateien, abgebrochene Austausche von Testversion 31, beschädigte Kopien. Alle Abläufe liefen mit dem Stand nach
  dem ersten dieser Reviews auf Fedora 44 und Ubuntu 26.04 ohne Fehler
- Ein Lauf in der VM zeigte außerdem: Aktualisiert sich Ubuntu gerade selbst, konnte `wiederherstellen.sh` keine Programme installieren. Jetzt wartet es. In den
  Test-VMs sind diese Updates seitdem abgeschaltet, dafür hält `distribution-zurueck.sh` dort selbst die Sperre
- Nachgestellt: `tests/zurueckdrehen.py garantien` prüft nach jedem von rund 9500 Vorgängen in 480 zufälligen Abfolgen fünf feste Garantien
- Nur nachgestellt: `tests/austausch.py` (Abbruch und Fehler an jeder schreibenden Stelle, Programme, die dazwischenschreiben, volle Platte),
  `tests/schritte.py` (alle Abfolgen bis zu einer festen Länge), `tests/zurueckdrehen.py` (72 Stromausfälle im ganzen Ablauf, Übernahme aus
  Testversion 31), die Fenster mit einer Attrappe (`tests/oberflaeche.py`)
- Nicht getestet: echte Hardware, echte Programme mit großen Profilen, Zurückdrehen aus der Cloud oder von einer externen Platte, die Fenster mit echter
  Passwortabfrage

Testversion 32, Zwischenstand. Das Zurückdrehen ist danach neu gebaut worden:
- Alle übrigen Abläufe (Installation, weitere Benutzer, Stände öffnen, Wiederherstellung, harter Abbruch, Stromausfall) in frischen VMs mit
  Ubuntu 24.04 und 26.04, Debian 13, Fedora 44, openSUSE Tumbleweed und Arch: ohne Fehler
- Zurückdrehen nach dem ersten Umbau, `tests/vm/zurueckdrehen.sh`, vollständig auf Ubuntu 24.04 und 26.04, Fedora 44 und openSUSE. Danach fand ein
  Review zwei Wege zum Datenverlust und weitere Lücken (Symlinks, gleichzeitiges Aufräumen, Hardlinks, Erkennen von Änderungen). **Die
  Korrekturen sind in VMs noch nicht geprüft**
- Nur nachgestellt: `tests/zurueckdrehen.py` bricht an 3692 Stellen ab. Früher waren es mehr, weil auch jedes bloße Lesen zählte. Dazu Eingriffe
  mitten im Vorgang, wechselnde Symlinks, Hardlinks, gleichzeitige Aufträge, mehrmals hintereinander, Warnungen. Die Fenster mit einer
  Attrappe (`tests/oberflaeche.py`)
- Die Installation wartet auf eine gesperrte Paketverwaltung: in einer VM mit Ubuntu 24.04 mit künstlicher Sperre geprüft
- Gefunden und behoben: Auf Ubuntu 24.04 scheiterte die Sicherung direkt nach dem Formatieren einer externen Platte, weil sie als verschlüsselt
  galt. Nachgemessen dort: vorher bei 25 von 25 Versuchen, danach bei keinem von 25
- Nicht getestet: dasselbe wie bei Testversion 31

Testversion 31 in frischen VMs mit Ubuntu 24.04 und 26.04, Debian 13, Fedora 44, openSUSE Tumbleweed und Arch:
- Alle Abläufe wie bei Testversion 30, je System 118 oder 119 Punkte. `tests/vm/benutzer.sh` prüft zusätzlich, dass man einen anderen Benutzer in
  einem Schritt austrägt und seine alten Stände bleiben
- Einstellungen zurückdrehen mit `tests/vm/zurueckdrehen.sh`: Austausch vor der Anmeldung, Dokumente unverändert, rückgängig, verwerfen, Terminal mit
  Passwortfrage. Strom weg mitten im Austausch: Der nächste Start bringt ihn zu Ende. Hängt der Austausch, kommt die Anmeldung trotzdem, nach rund
  60 bis 90 Sekunden, nach drei Versuchen gibt Restwell auf, und „Rückgängig“ stellt alles wieder her
- `tests/zurueckdrehen.py` bricht den Austausch an jeder einzelnen Stelle ab, 766-mal. Danach ist immer alles ausgetauscht oder alles wie vorher
- Nur Ubuntu 26.04, mit KDE Plasma und dem Startbild von Kubuntu: Text unter dem Startbild, Benachrichtigung nach der Anmeldung, von einem dunklen
  zurück auf das helle Farbschema
- Nur Ubuntu 26.04, `tests/vm/benutzer-cloud.sh`: Was von einem anderen Benutzer im Cloud-Archiv landet, nachgesehen im Archiv. Cloud über SFTP
- Nach diesem Durchlauf geändert und nur in KDE beziehungsweise mit `tests/oberflaeche.py` geprüft: Die Benachrichtigung bleibt stehen, bis man sie
  schließt, und ein Hinweistext auf der Seite „Weitere Benutzer“
- Nicht getestet: Zurückdrehen über die Oberfläche mit Passwortfenster (nur mit Attrappe), aus der Cloud oder von einer externen Platte, mit GNOME,
  mit großen Programmordnern wie einem echten Firefox-Profil, das alles auf echten Rechnern

Testversion 30 in frischen VMs mit Ubuntu 24.04 und 26.04, Debian 13, Fedora 44, openSUSE Tumbleweed und Arch:
- Alle Abläufe wie bei Testversion 27, dazu `tests/vm/benutzer.sh`: andere Benutzer erkennen, im Bericht nennen, mitsichern oder abwählen, ihnen
  Dateien zurückgeben (gleicher Inhalt, gleiche Rechte, gehören ihnen). Leitet ein Benutzer den Zielordner nach `/etc` um, wird dort nichts
  geschrieben, und es gibt eine Fehlermeldung
- Gefunden und behoben: Brach der Empfänger ab, etwa bei voller Platte, blieb das Zurückgeben hängen
- Auf Fedora scheiterten im ersten Durchlauf drei Punkte: SELinux lässt Abfragen des Archivs nicht zu, wenn sie über SSH ohne Terminal
  gestartet werden. Im Terminal und auf dem Weg der Oberfläche geht es. Danach bestand Fedora in einer frischen VM
- Umzug mit `tests/vm/umzug.sh`: Ubuntu 26.04 gesichert, auf Fedora, Debian, openSUSE und Arch zurückgeholt, ohne Systemeinstellungen. Vier
  Programme installiert, darunter zwei grafische, Dateien gleich, kein Kern, Bootloader oder Ähnliches vorgeschlagen. Auf Fedora und Debian
  außerdem ein weiterer Benutzer: Konto angelegt, Passwort vergeben, Home gleich, keine Verwaltungsrechte
- Nicht getestet: weitere Benutzer mit Cloud oder externer Platte, Zurückgeben über die Oberfläche mit Passwortfenster (nur mit Attrappe),
  Umzug mit grafischem Desktop und mit Systemeinstellungen, das alles auf echten Rechnern

Testversion 28, nur in einer VM mit Ubuntu 26.04 (restic 0.18.1), auf den anderen Distributionen nicht wiederholt:
- `distribution.sh`, danach `cloud-takt.sh`: Cloudsicherung über SFTP zu einem zweiten Benutzer mit künstlich langsamer Verbindung. Der Takt
  bricht das Vorbereiten nicht mehr ab, ein Wechsel des Tempolimits startet den Upload neu und steht mit Grund im Protokoll, alte Sperren
  werden entfernt, Cloud und interne Platte laufen gleichzeitig durch. Protokoll kurz und ausführlich
- `harter-abbruch.sh` mit absichtlich beschädigtem Archiv
- Nur mit restic ohne Dienst, mit echtem restic 0.16.4, 0.18.1 und 0.20.0 (`tests/staende.sh`): zwei Sicherungen schreiben gezielt überlappend
  ihre Merkdateien, neue Sicherung in ein Archiv mit einem beschädigten Eintrag, Liste der Stände nur zum Teil gelesen
- Nicht getestet: ein echter Cloudspeicher im Internet und die neue Anzeige auf einem echten Rechner

Testversion 27 in frischen VMs mit Ubuntu 24.04 und 26.04, Debian 13, Fedora 44, openSUSE Tumbleweed und Arch (restic 0.16.4 bis 0.20.0):
- `distribution.sh`, `oeffnen.sh`, `distribution-zurueck.sh`, `harter-abbruch.sh` und `stromausfall.sh`, Arch vorher mit `pacman -Syu` aktualisiert
- Stände als Ordner öffnen, auch auf openSUSE und Arch. Ein zweiter Benutzer ohne Rechte kann fremde Dateien darin nicht lesen
- Auf Fedora beschädigte `harter-abbruch.sh` im ersten Lauf eine Datei, die zu keinem Stand gehörte, und fand deshalb keinen Schaden. Seitdem
  nimmt der Test nur Dateien aus dem Index. Damit bestand Fedora zweimal, die anderen Systeme liefen noch mit der alten Auswahl
- Nur mit restic ohne Dienst, mit echtem restic 0.16.4, 0.18.1 und 0.20.0 (`tests/staende.sh`): zurückgestellte Uhr, wiederholt gescheiterte
  Vergleiche, Ausfall vor dem Alarm, nicht lesbare Listen, ein einzelner beschädigter Eintrag, nicht schreibbare Merkdateien
- Nicht getestet: diese Fehlerfälle mit einem echten Cloudspeicher, mit wirklich voller Systemplatte und auf echten Rechnern

Warnung bei beschädigtem Archiv mit Testversion 26, `tests/vm/harter-abbruch.sh` in VMs mit Ubuntu 24.04 (restic 0.16.4) und 26.04 (restic 0.18.1):
- Eine Archivdatei auf der internen Platte absichtlich beschädigt: Prüfung von Hand und Bericht warnen sofort, für denselben Schaden nur
  einmal. Der Telegram-Server war nachgestellt
- Nur mit restic ohne Dienst (`tests/staende.sh`): externe Platte und Cloud (Archiv lokal) werden in der Warnung richtig benannt
- Nicht getestet: diese Warnung über das echte Telegram, mit echtem Cloudspeicher und als Meldung auf dem Bildschirm

Testversion 25 in frischen VMs mit Ubuntu 24.04 (restic 0.16.4) und 26.04 (restic 0.18.1), auf den anderen Distributionen nicht wiederholt:
- `distribution.sh` und `distribution-zurueck.sh`: ganzer Durchlauf. Ein .deb-Paket im Arbeitsordner eines früheren Durchlaufs wird
  nicht mitinstalliert
- `oeffnen.sh`: Stände als Ordner öffnen, als Benutzer lesen, schließen. Bis Testversion 24 ging das auf Ubuntu 26.04 nicht, kein Test deckte es ab
- `stromausfall.sh`: VM mitten in einem Zwischenstand hart ausgeschaltet. Der nächste Lauf geht durch, Sperre und Zwischenstände sind
  danach weg, das ganze Archiv ist lesbar, die Dateien kommen gleich zurück. Der Schreibspeicher des Rechners unter der VM blieb dabei heil
- `harter-abbruch.sh`: wie unten bei Testversion 24
- Nur mit restic ohne Dienst (`tests/staende.sh`): Ausfall genau zwischen Stand und Vermerk, gescheiterter Vergleich, Zwischenstände bei
  bekanntem Schaden, verschwundener Cloud-Ordner (Archiv lokal), Aufräumen externer Platten nur nach bestandener Prüfung
- Nicht getestet: diese Änderungen mit einem echten Cloudspeicher, zwei ganze Wiederherstellungen aus verschiedenen Ständen nacheinander

Harter Abbruch und beschädigtes Archiv mit Testversion 24, `tests/vm/harter-abbruch.sh`, auf Ubuntu 24.04 (restic 0.16.4) und 26.04
(restic 0.18.1), Archiv auf der Systemplatte der VM:
- Sicherung mittendrin mit SIGKILL beendet: Die nächste Sicherung, die Prüfung von Hand und der Bericht entfernen die alte Sperre.
  Es steht im Protokoll, in der Meldung am Ende und im Bericht. Danach ist das ganze Archiv lesbar, die Dateien kommen gleich zurück
- Archivdatei absichtlich beschädigt: Die ganze Prüfung findet es, der Bericht warnt, und es werden keine alten Stände gelöscht. Nach
  der Reparatur und einer fehlerfreien ganzen Prüfung wird wieder aufgeräumt
- Externe Platte (virtuell) formatiert, gesichert und geprüft. Dass die Prüfung vor dem Aufräumen kommt, steht nur im Code
- Nur nachgestellt (`tests/staende.sh`): Prüfung nicht möglich wegen falschem Passwort, fehlendem Archiv, fehlender Verbindung, Sperre
- Nicht getestet: Verbindung reißt mitten in einer Prüfung ab, beschädigtes Archiv in der Cloud

Entfernen mit Zwischenständen von Testversion 22, `tests/vm/deinstallieren.sh`:
- Bei laufendem Upload und bei falschem Passwort bleibt alles, wie es ist, die Zeitgeber laufen weiter
- Entfernt mit behaltenen Einstellungen: Archiv und Einstellungen unverändert. Nach neuer Installation sind Zeitplan, Autostart und
  Sichern beim Einstecken wieder da, die alten Stände auch
- Ganz entfernt: Archiv unverändert und fehlerfrei, Benutzer, Dienste und Programme weg, ein fremder Dienst mit ähnlichem Namen bleibt.
  Danach neu eingerichtet und ins alte Archiv weitergesichert
- Durchgelaufen: Ubuntu 26.04 und 24.04, Debian 13, Fedora 44 und openSUSE Tumbleweed mit SELinux, Arch. Desktop mit VeraCrypt (Ubuntu 26.04): nur mit behaltenen Einstellungen, über das Fenster
- Dabei gefunden und behoben: Auf openSUSE fehlten `cmp` und `diff`, beim Entfernen blieb die Köderdatei liegen. Restwell prüft
  jetzt alle Grundprogramme und installiert, was fehlt. Auf Fedora fehlte `perl`.
  Seitdem gehört auch die Probe-Wiederherstellung (`sicherung.sh probe`) zur Prüfung
- openSUSE außerdem: Scheitert die Paketabfrage, bleibt der vorige Systemteil

Update eines eingerichteten Desktops mit Ubuntu 26.04 von Testversion 19 auf 21: Einstellungen unverändert, tägliche Sicherung auf eine
VeraCrypt-Platte und Cloudsicherung setzen die alten Stände fort, Archivprüfung ohne Fehler, Schutz ohne ❌.

Mit Testversion 18 (Zwischenstände davon), im laufenden Dienst, mit einer nachgebauten Storage Box und einem eigenen SFTP-Server:
- Cloudzugang über einen fertigen Plan des Assistenten und im Terminal mit `sicherung.sh sftp-neu`: Schlüssel hinterlegt, Verbindung
  geprüft. Das Passwort des Anbieters taucht in Prozessen, Protokoll, Einstellungen und Ausgabe nicht auf
- Falscher Fingerabdruck, falsches oder fehlendes Passwort, Server ohne Befehle, Port zu: klare Meldung, bisheriger Zugang bleibt
- Wechsel auf ein anderes Cloudziel: neues Archiv angelegt, erste Cloudsicherung und ein zweiter Lauf fertig
- Sprache mitten in einer Sicherung umgestellt: Alarm und Protokoll dieses Laufs bleiben in einer Sprache
- Externe Platte gesichert und abgeschaltet, während eine zweite verbunden war: Mit Testversion 18 fehlte in `sicherung.sh platten` der
  Hinweis, dass sie vermutlich noch steckt. Mit Testversion 19 steht er da. In der Oberfläche nur mit Attrappen geprüft
- Externe Sicherung bei ausgehängtem Quell-Laufwerk (Testversion 19): Meldung nennt das Laufwerk, nach dem Einhängen läuft sie von
  selbst weiter und wird fertig. Die Meldung beim Warten auf eine andere laufende Sicherung ist ungetestet
- Veralteter Zustand „interne Platte nicht erreichbar“ (Testversion 19): beim ersten Nachsehen berichtigt. Das Umspringen im Fenster
  und „Noch nicht bereit“ nach dem Anmelden nur mit Attrappen bzw. gar nicht geprüft
- Neustart mit unterbrochenem Upload (Testversion 19): Upload startet knapp zwei Minuten nach dem Rechnerstart von selbst. Die
  Unterbrechung war durch Setzen des Merkers nachgestellt
- Dasselbe auf einem echten Rechner: Anzeige und Fortsetzen nach einem Neustart laut Benutzer in Ordnung, ohne Protokoll

Mit Testversion 17 (Zwischenstände davon), im laufenden Dienst:
- Frisches System mit englischer Spracheinstellung: Installation, Assistent im Terminal über einen fertigen Plan, tägliche
  Sicherung auf die Systemplatte, Bericht und `sicherung.sh schutz` erscheinen auf Englisch. Umschalten auf Deutsch wirkt auch auf
  Dienste und Meldungen
- Neueinrichtung auf diesem System: Cloud-Auswahl und Köderdatei liegen in `Documents`, nicht in `Dokumente`
- Wechsel von Fassung 18 bei englischer Spracheinstellung: Restwell bleibt Deutsch, danach tägliche Sicherung und externe Platte
  ohne Alarm, Archivprüfung ohne Fehler
- Wechsel von Fassung 18 mitten im ersten großen Upload (160 MB, SFTP) mit dem Paket von GitHub: Der Upload läuft im selben
  Dienstlauf weiter und wird fertig. Zweiter Upload und tägliche Sicherung ohne Alarm, Cloud-Archiv ohne Fehler, Schutz ohne ❌
- Englische Oberfläche und Assistent nur anhand von Bildern mit Beispieldaten durchgesehen

Mit Testversion 16, im laufenden Dienst (interne Platte und Cloud, Rückgabe 3 von restic nachgestellt):
- Übersicht und Bericht nennen den letzten vollständigen Stand und getrennt davon den neueren unvollständigen. Nach dem nächsten
  vollständigen Lauf ist alles wieder normal
- Wechsel von Fassung 18 mitten im ersten großen Upload (160 MB, Ziel SFTP): Der Upload läuft im selben Dienstlauf weiter und wird
  fertig. In einer zweiten Maschine danach abgebrochen und von Hand fortgesetzt, die Zwischenstände werden weiter benutzt.
  Einstellungen und Listen unverändert, danach tägliche Sicherung ohne Alarm, Archivprüfung ohne Fehler

Mit Testversion 13:
- Installation über den entpackten Repo-Ordner und Update mit `sicherung.sh update` samt Passwortabfrage. Einstellungen und
  Listen bleiben bytegleich. Das Repo war dabei eine lokale Datei. Eine Verbindung mit falschem Zertifikat wird abgelehnt

Mit Testversion 12, im laufenden Dienst:
- Unvollständiger Stand (Rückgabe 3 von restic nachgestellt) wird gekennzeichnet und verdrängt keinen vollständigen
- Scheitert die Sicherung einer Quelle auf die interne Platte, vergleicht die externe diese Quelle selbst: Alarm bei 6000
  gelöschten Dateien (Grenze 5000). Bis Testversion 11 blieb er aus
- Abbruch mitten in einem großen Lauf (Grenze für den Test auf 60 MB verkleinert), auf die interne Platte und in die Cloud:
  Der Zwischenstand enthält die Dateien bis dahin, der nächste Lauf wird vollständig, danach sind die Zwischenstände weg

Nur einzeln mit restic geprüft (`tests/staende.sh`): Zwischenstände nach einem unvollständigen Ende (Testversion 16), mehrere Rechner in einem Archiv, Austausch des Systemteils während einer
Sicherung, Auswahl der passenden Stände in `wiederherstellen.sh`

Mit Testversion 11, im laufenden Dienst (Zusagen aus `docs/schnittstellen.md`):
- `sicherung-helfer` ohne Passwort: `anmelden` (richtig 0, falsches Passwort 3), `abmelden` (verweigert während eines
  Auftrags), `stoppen taeglich`, `cloud-pause`
- Abgebrochene tägliche Sicherung (`stoppen` und `systemctl stop`) startet nicht gleich wieder. Bis Testversion 10 konnte sie
  das nach wenigen Minuten, wenn sie vorher schon länger als eine Viertelstunde lief
- Nach Abbruch und Neustart: ohne Laufwerke kein Start und keine Meldung, nach dem Einhängen wird sie nachgeholt

Mit Testversion 10, im laufenden Dienst:
- Update von Testversion 9: die Ausschlussliste bleibt unverändert
- Trojaner-Alarm: 6000 gelöschte Dateien im Zwischenspeicher einer Snap-App lösen keinen Alarm aus, 5191 gelöschte Dokumente
  schon (Grenze 5000)
- Übersicht: Der freie Platz der internen Platte (eigener Einhängepunkt, VeraCrypt) stimmt sofort nach dem Füllen und Löschen

Mit Testversion 9:
- Update von Fassung 18, während ein Upload läuft: Der Upload wird im selben Lauf fertig, Listen und Zeitplan bleiben
- danach täglich, Cloud und extern (ext4 und VeraCrypt): kein Fehlalarm, die Stände knüpfen an die alten an
- `sicherung.sh schutz` ohne ❌
- Rückweg auf Fassung 18 (siehe unten): Einstellungen bytegleich, täglich und Cloud sichern weiter ins selbe Archiv
- danach erneut auf Fassung 19: Übernahme klappt wieder
- Neustart, danach die tägliche Sicherung, und zweites Update: Einstellungen und Listen bleiben bytegleich
- Aufräumen in der Cloud mit `CLOUD_BEHALTEN=(--keep-daily 1)`: ein Stand je Quelle bleibt, der Platz wird freigegeben, das
  Archiv ist danach fehlerfrei. Nur über SFTP geprüft, nicht mit Google Drive
- Notfallblatt im Terminal enthält das eingerichtete Passwort, im Systemprotokoll taucht es nicht auf

Mit früheren Testversionen, seitdem nicht wiederholt:
- frisches System nur mit interner Platte, Assistent im Terminal
- interne Platte als NTFS, neu formatiert und auf der Systemplatte, externe Platte mit FAT32
- Köder- und Mengen-Alarm, Entwarnung, Probe, Bericht
- Nachholen nach Abbruch, Warten ohne Laufwerke, auf Akku und im getakteten Netz
- Standby mitten im Upload
- Wiederherstellung des Home auf einem zweiten System

## Nicht getestet
- Einrichtung einer echten Storage Box mit Testversion 18, in der Oberfläche nur mit Attrappen geprüft
- Trojaner-Alarm beim echten Update eines Programms mit großem Zwischenspeicher
- neue Ausschlüsse für Zwischenspeicher in einer frisch eingerichteten Liste, nur einzeln mit restic geprüft (`tests/alarm.sh`)
- frischer freier Platz bei einem Archiv auf der Systemplatte, nur mit Attrappen geprüft (`tests/platz.sh`). Bei einer Platte,
  die der Helfer über die PARTUUID einhängt, bleibt der Wert bis zu einer Stunde alt: Der Benutzer kommt dort nicht heran
- Desktop mit Fassung 19: Ende des großen Uploads, tägliche Sicherung. Wecken aus dem Standby auf echter Hardware
- Google Drive mit großen Datenmengen, bei vollem Speicher und nach abgelaufener Anmeldung
- externe Platte am Laptop mit Testversion 11 oder neuer
- Einstellungen `EXTERN_FRAGEN` und `EXTERN_ABSCHALTEN` mit einer echten Platte
- Ausdruck auf Papier. Als PDF nur mit Beispielpasswort geprüft
- vollständige Wiederherstellung samt Systemteil auf echter Hardware
- Berichte und Befehle über Telegram
- andere Cloud-Anbieter (S3, Backblaze), Bedienung der englischen Oberfläche auf einem echten Rechner

## Rückweg auf Fassung 18
Archive bleiben unverändert lesbar. Was seit dem Update eingestellt wurde, geht dabei verloren.
1. `sudo cp /etc/sicherung/sicherung.conf.fassung-18.bak /etc/sicherung/sicherung.conf`
2. im entpackten Paket von Fassung 18: `bash install.sh`
3. `sicherung.sh schutz`
