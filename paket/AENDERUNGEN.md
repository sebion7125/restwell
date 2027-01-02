# Änderungen

## Fassung 19 (Testversion 38)
Diese Testversion prüft, was geschieht, wenn der freie Platz ausgeht, während Restwell arbeitet. Das kann jederzeit passieren, zum Beispiel weil gerade ein großes Update lädt.
- Behoben: Konnte Restwell beim Vorbereiten einer Sicherung nichts mehr zwischenspeichern, fehlten VeraCrypt-Container und andere von dir eingetragene Dateien. Als Grund stand da, es
  gebe sie nicht, und du solltest sie aus der Liste nehmen. Jetzt sagt Restwell, dass Platz fehlt, und holt die Sicherung von selbst nach, sobald wieder welcher da ist
- Behoben: Nachrichten über Telegram kamen nicht an, wenn kein Platz mehr frei war, auch nicht bei einem Trojaner-Alarm
- Behoben: Restwell überwacht Köderdateien, um Trojaner zu bemerken. Ging der Platz aus, während es sie sich merkte, blieb ein Teil davon dauerhaft unbewacht
- Behoben: Sind Einträge in einem Archiv beschädigt, löscht Restwell dort keine alten Sicherungsstände. Ohne freien Platz fiel ein solcher Schaden vielleicht nicht auf
- Neu: Ist die Platte mit dem Archiv voll, steht das so in der Meldung, statt nur „restic-Fehler“ und eine Zahl. Dabei steht auch, was du tun kannst
- Behoben: Der Zeitpunkt der letzten Sicherung geht nicht mehr verloren, wenn sich der neue nicht speichern lässt
- Behoben: Findet eine Archivprüfung einen Schaden, löscht Restwell dort keine alten Sicherungsstände mehr. War die Systemplatte voll, vergaß es das bis zur nächsten Sicherung.
  Jetzt liegt die Sperre schon vor der Prüfung da und wird erst aufgehoben, wenn die Prüfung ohne Fehler zu Ende ist. Wird sie unterbrochen, prüft Restwell beim nächsten Mal dieselbe Stelle
- Neu: Ist eine Sicherung gescheitert, löscht Restwell auf diesem Ziel keinen alten Sicherungsstand
- Behoben: Kann sich Restwell vor einer Sicherung nicht merken, womit es sie vergleichen muss, sichert es erst, wenn das wieder geht. Der Vergleich gehört zum Schutz vor Trojanern
- Behoben: Ein neu eingerichteter Zugang zu Google Drive und ähnlichen Diensten galt manchmal als übernommen, obwohl das gescheitert war. Dann ging die Sicherung weiter in den alten Speicher
- Neu: Kann Restwell die Übersicht nicht erneuern, steht dabei, von wann sie ist
- Behoben: Restwell sammelt jeden Tag Systemeinstellungen und die Liste deiner Programme ein. Ging dabei der Platz aus, konnte die Sammlung vollständig aussehen, obwohl etwas fehlte.
  Jetzt bleibt dann die vorige Sammlung, und Restwell nennt zu wenig Platz als Grund
- Neu: Restwell sieht vorher nach, ob die Daten deiner Docker-Programme noch auf die Systemplatte passen. Wenn nicht, hält es kein Programm an und sagt, dass diese Daten fehlen
- Behoben: Ging der Rechner beim Einsammeln aus, blieb ein Arbeitsordner für immer liegen. Er konnte so groß sein wie alle Docker-Daten. Jetzt räumt Restwell ihn weg
- Neu: Die wöchentliche Stichprobe nimmt reihum immer einen anderen Teil des Archivs, so kommt mit der Zeit alles dran, auch wenn das Archiv wächst. Bisher war es jedes Mal eine zufällige Auswahl. Bei Archiven in
  der Cloud ab etwa 130 GB wird dafür mehr heruntergeladen als bisher, bei 1 TB zum Beispiel 4 GB statt 500 MB pro Woche
- Behoben: Programme, die es in keiner Paketquelle gibt, hebt Restwell als Paket auf. Klappte das bei einem nicht, erfuhrst du es nicht. Jetzt gilt die Sicherung dann als unvollständig und
  nennt das Paket. Brauchst du es nicht, trage genau diese Zeile in /etc/sicherung/system-ausnahmen.txt ein, zum Beispiel: Paket meinprogramm
- Neu: Restwell zeigt dir alles, was sich aus der Sicherung zurückholen lässt, und holt es auf Wunsch zurück: dein Home, Ordner von anderen Laufwerken, VeraCrypt-Container und die
  Systemeinstellungen. Du findest das unter „Zurückholen“ mit dem Knopf „Ganzen Rechner zurückholen ...“, oder im Terminal mit: sicherung.sh rechner-zurueckholen
  Danach vergleicht Restwell alles mit der Sicherung und sagt, ob etwas fehlt. Wird es unterbrochen, steht „(unfertig)“ im Namen des Ordners
- Gut zu wissen: Dabei kommt alles in einen neuen Ordner. Wo er entsteht, wählst du. Nichts Vorhandenes wird ersetzt, du brauchst also genug freien Platz und verschiebst die Dateien danach
  selbst. Programme werden nicht installiert und Einstellungen nicht übernommen, sie liegen nur bereit. Ordner auf Windows-Laufwerken (NTFS, exFAT, FAT32) gehen als Ziel nicht, weil
  dort Zugriffsrechte verloren gingen. Erprobt ist das bisher nur mit Testdaten
- Neu: Konnte Restwell ein Programm beim Sichern nicht als Paket aufheben, erfährst du beim Zurückholen, dass du es selbst beim Hersteller herunterladen musst
- Neu: Vor dem Installieren oder Aktualisieren prüft Restwell, ob genug Platz frei ist: 50 MB, oder 500 MB, wenn noch andere Programme dazu müssen. Wenn nicht, ändert es nichts und sagt,
  wo Platz fehlt
- Behoben: Ging mitten in einem Update der Platz aus oder fiel der Strom aus, konnten alte und neue Teile von Restwell gemischt sein. Jetzt legt Restwell zuerst alles vollständig bereit und
  schaltet dann in einem Schritt um. Wird es dabei unterbrochen, bringt es das beim nächsten Hochfahren von selbst zu Ende. Solange sichert es nichts
- Behoben: Bevor Restwell eine Platte löscht, sieht es nach, ob sie gerade benutzt wird oder schon eine Sicherungsplatte ist. Scheiterte dieses Nachsehen selbst, galt das als „nein“.
  Jetzt löscht Restwell nur, wenn alles sicher festgestellt ist. Genauso ist es, bevor es eine Platte abschaltet, den Rechner schlafen legt oder deinstalliert wird
- Behoben: Änderst du Einstellungen genau während eines Updates, konnte die Änderung verloren gehen
- Behoben: Blieb ein Update unterbrochen liegen, zum Beispiel nach einem Stromausfall, konnte die Reparatur vor einer Sicherung eine Minute lang auf sich selbst warten und dann scheitern
- Behoben: Ist dasselbe Archiv über zwei Wege eingetragen, zum Beispiel als Cloud und als Platte, und wurde eines davon durch ein neues Archiv ersetzt, konnte die Löschsperre nach einem
  gefundenen Schaden verloren gehen. Jetzt bleibt sie, bis eine Prüfung des ganzen Archivs ohne Fehler durchläuft
- Behoben: Ging während eines Updates eine vorbereitete Datei verloren, konnte das Update trotzdem als gelungen gelten. Jetzt wird jede einzelne vorher geprüft, auch jedes Programm von Restwell, und sonst bleibt alles wie es war
- Behoben: Hast du genau während eines Updates Einstellungen geändert, konnte die Änderung verloren gehen. Jetzt bricht das Update ab, und deine Änderung bleibt
- Behoben: Ging bei einem unterbrochenen Update die Liste der offenen Schritte kaputt, konnte es als fertig gelten, obwohl noch alte Teile da waren. Jetzt prüft Restwell jeden Schritt
  einzeln nach. Lässt sich etwas nicht zu Ende bringen, richtet das nächste Update alles noch einmal vollständig ein
- Behoben: Restwell sammelt jede Nacht deine Systemeinstellungen ein. Ging das nicht, weil gerade eine Sicherung die vorigen las, sagte Restwell davon nichts. Jetzt steht im Bericht, von wann
  die gesicherten Einstellungen sind
- Behoben: Mit Köderdateien bemerkt Restwell Trojaner, die Dateien verschlüsseln. Fehlte so eine Datei beim ersten Mal, wurde sie auch später nie überwacht. Jetzt kommt sie dazu, sobald es sie gibt
- Neu: Läuft nach dem Update noch ein Upload, der vorher begonnen hat, löscht Restwell bis zu seinem Ende nirgends alte Sicherungsstände. War bei einem Ziel vor dem Update noch etwas offen,
  gilt das auch, bis dort wieder gesichert wurde. Restwell nennt dir dieses Ziel
- Behoben: Ein Update und andere Arbeiten von Restwell konnten sich in die Quere kommen, und zwei Updates konnten zugleich laufen. Jetzt läuft immer nur eines, und es schaltet erst um,
  wenn Restwell gerade nichts anderes tut. Nur ein Upload in die Cloud läuft weiter wie bisher. Er arbeitet bis zum Ende mit den Programmen, mit denen er begonnen hat
- Behoben: Blieb beim Installieren oder Aktualisieren ein Rest liegen, etwa der Zeitplan für die Sicherungen, fand die Suche nach Updates nichts mehr. Jetzt bietet sie an, die Installation
  fertigzustellen: unter „Einstellungen“ beim Update, oder im Terminal mit: sicherung.sh update. Das geht auch ohne Internet
- Behoben: Findet eine Prüfung einen Schaden im Cloud-Archiv, löscht Restwell dort keine alten Sicherungsstände. Hast du danach nur die Adresse des Servers geändert, vergaß es das. Jetzt
  erkennt Restwell das Archiv selbst wieder, auch unter einer anderen Adresse oder auf einer anderen Platte
- Behoben: Ging der Platz beim ersten Einrichten aus, konnte eine Liste halb angelegt sein, zum Beispiel die der Ordner für die Cloud. Restwell hielt sie danach für deine eigene und
  ergänzte sie nicht mehr
- Neu: Mit „Zurückdrehen“ bringst du Einstellungen auf einen früheren Stand, ausgetauscht werden sie beim Neustart. Bleibt das stecken, weil die Platte voll ist, sagt Restwell jetzt, dass du
  zuerst Platz schaffen musst. Bisher stand dort nur, du sollst neu starten
- Behoben: Fehlten sehr viele Dateien auf einmal, die du einzeln zum Sichern ausgewählt hast, etwa tausend oder mehr, galt die Sicherung trotzdem als vollständig. Jetzt warnt Restwell auch dann
- Behoben: Kam an den Ort, an dem das Archiv auf der internen Platte liegt, im laufenden Betrieb ein anderes Laufwerk, sicherte Restwell bis zum nächsten Neustart weiter auf das
  bisherige und meldete trotzdem „fertig“. Jetzt merkt es den Wechsel vor jeder Sicherung und benutzt das neue Laufwerk
- Verbessert: Die Übersicht nannte unter „Nicht dabei“ auch den Ordner mit dem Sicherungsarchiv selbst und Ordner, die du für ein Ziel bewusst abgewählt hast. Das klang nach einer
  Lücke, obwohl nichts zu tun war. Jetzt steht dort und im Wochenbericht nur noch, was unerwartet nirgends gesichert wird. Was du abgewählt hast, siehst du bei der Platte unter
  „Mehr“, „Was wird gesichert? ...“

## Fassung 19 (Testversion 37)
Diese Testversion behebt einen Fehler beim Aufräumen alter Sicherungsstände. Bitte bald aktualisieren.
- Behoben: War der neueste Sicherungsstand im Archiv beschädigt, konnte Restwell beim Aufräumen den älteren, noch lesbaren vom selben Tag löschen und den beschädigten behalten. Der Schaden
  fiel nicht auf, weil eine Kopie der Angaben auf deinem Rechner noch in Ordnung war. Jetzt sieht Restwell vor jedem Löschen im Archiv selbst nach und löscht im Zweifel nichts

## Fassung 19 (Testversion 36)
Diese Testversion behebt Fehler, die eine systematische Durchsicht gefunden hat. Es geht darum, ob Restwell merkt, wenn ein anderes Programm nicht getan hat, was es sollte.
- Behoben: Für die Sicherung hält Restwell Programme in Docker kurz an, damit ihre Daten zusammenpassen. Ließ sich eines danach nicht fortsetzen, blieb es unbemerkt stehen. Jetzt
  prüft Restwell, ob wirklich alles wieder läuft, versucht es mehrmals und bei der nächsten Sicherung noch einmal. Klappt es nicht, steht im Bericht, welches Programm
  betroffen ist und was du tun kannst. Was du selbst angehalten hast, bleibt angehalten. Ist sich Restwell nicht sicher, fragt es dich, statt zu raten.
  Lässt sich nicht speichern, was angehalten wurde, zum Beispiel weil die Platte voll ist, sagt Restwell auch das
- Behoben: Konnte Restwell beim Sichern nicht abfragen, welche weiteren Benutzer es auf dem Rechner gibt oder welche Dienste eingeschaltet sind, stand in der Sicherung „keine“.
  Nach einer Neuinstallation hätten diese Benutzer oder Dienste ohne Hinweis gefehlt, ihre Dateien waren aber gesichert. Jetzt bleibt die vorige Liste, die Sicherung der
  Systemeinstellungen gilt als unvollständig, und Restwell sagt, was fehlt. Ebenso bei deinen Gruppen, den Listen der Snap- und Flatpak-Programme und der
  Liste der Modelle und Python-Umgebungen, die Restwell nicht mitsichert
- Behoben: Beim Zurückholen meldete Restwell, ein Laufwerk sei für das Einhängen beim Start eingetragen, auch wenn das gescheitert war. Jetzt sieht es nach und nennt es sonst unter
  „Noch offen“. Dort stehen nun auch Gruppen, Ordner und Listen, bei denen etwas nicht geklappt hat oder die sich nicht lesen ließen
- Behoben: Fand Restwell den Ordner mit den Daten von Docker nicht, sagte es nichts. Jetzt gilt das als Lücke

## Fassung 19 (Testversion 35)
Diese Testversion behebt Fehler, die eine unabhängige Durchsicht gefunden hat. Es geht darum, dass eine Sicherung nur dann als vollständig gilt, wenn sie es ist.
- Behoben: Holst du einen ganzen Rechner zurück, gehören zu deinen Dateien auch die Systemeinstellungen und die Liste der Programme. War eine Sicherung davon zwischendurch
  gescheitert, konnte Restwell Einstellungen nehmen, die Tage neuer waren als die gewählten Dateien. Jetzt merkt sich jede Sicherung, was zusammengehört. Bei älteren
  Sicherungen sieht Restwell nach, wann die Einstellungen wirklich eingesammelt wurden, und fragt im Zweifel. Etwas Neueres nimmt es nie ungefragt
- Behoben: Sind für die Cloud auch verschlüsselte Container-Dateien (zum Beispiel von VeraCrypt) ausgewählt und fehlte eine davon gerade, galt die Cloudsicherung trotzdem als
  vollständig. Jetzt meldet Restwell das, und der frühere Sicherungsstand mit der Datei bleibt erhalten. Auf den Platten war das schon so. Neu für beides: Auch eine ausgewählte
  Datei, die noch nie da war, macht die Sicherung unvollständig. Gibt es sie nicht mehr, nimm sie in den Einstellungen aus der Liste
- Behoben: Ließ sich beim Einsammeln der Systemeinstellungen ein Ordner nicht lesen, fiel das nicht auf. Jetzt gilt die Sicherung als unvollständig, und der Ordner wird genannt
- Behoben: Änderten sich Daten unter /srv oder /opt oder die Daten von Docker-Programmen, während Restwell sie las, fiel das nicht auf. Eine Datenbank ist dann womöglich nicht
  mehr lesbar. Jetzt versucht Restwell es mehrmals. Hilft das nicht, gilt die Sicherung der Systemeinstellungen als unvollständig, und der letzte einwandfreie Sicherungsstand
  bleibt erhalten. Auch beim Zurückholen steht dabei, welche Daten du prüfen solltest
- Behoben: Antwortete Docker beim Einsammeln nicht, übernahm Restwell stillschweigend die Docker-Daten vom letzten Mal, und sie sahen aus wie frisch gesichert. Jetzt gilt die
  Sicherung der Systemeinstellungen dann als unvollständig, und Restwell sagt, von wann die Docker-Daten sind. Brauchst du sie nicht, trage `/var/lib/docker` in die Datei
  `/etc/sicherung/system-ausnahmen.txt` ein. Antwortet Docker beim Zurückholen nicht, entpackt Restwell die Daten nicht mehr an eine falsche Stelle
- Behoben: Konnte Restwell die Systemeinstellungen noch nie einsammeln, galt eine Sicherung ohne sie trotzdem als vollständig. Deine eigenen Dateien kannst du jetzt auch dann
  zurückholen, wenn es keine Systemeinstellungen dazu gibt. Bisher brach das Skript zum Zurückholen vorher ab
- Behoben: Vor dem Rückgängigmachen zurückgedrehter Einstellungen prüft Restwell die aufgehobene Kopie mit Prüfsummen. Fehlten diese, galt sie trotzdem als in Ordnung. Jetzt
  setzt Restwell sie dann nicht ein
- Behoben: Holst du etwas aus der Ablage heraus und die Kopie dort ist beschädigt, sagt Restwell jetzt, dass vielleicht etwas fehlt. Bisher meldete es einfach Erfolg
- Neu: Unter „Zurückholen“ ist jetzt die neueste vollständige Sicherung vorgewählt. Bisher war es die neueste, auch wenn darin Dateien fehlten
- Behoben: Beim Zurückholen der Dateien weiterer Benutzer gingen besondere Zugriffsrechte und Zusatzangaben der Dateien verloren. Sie kommen jetzt mit

## Fassung 19 (Testversion 34)
- Behoben: Fiel die Verbindung zum Cloudspeicher nur kurz aus, stand in der Übersicht danach noch bis zu sechs Stunden „Nicht erreichbar“, auch wenn die Cloud längst
  wieder ging. Jetzt sieht Restwell von selbst nach: dreimal nach 10 Sekunden, dann alle 30 Sekunden. Das gilt, solange das Programm läuft
- Neu: Dabei prüft Restwell zuerst, ob überhaupt eine Internetverbindung besteht. Dazu fragt es einen DNS-Server, das Adressbuch des Internets. Das ist nur ein
  Hinweis, regelmäßig fragt es auch dann den Speicher selbst. Die Übersicht sagt, woran es liegt, und wann Restwell das nächste Mal nachsieht
- Neu: Ein gelungener Verbindungstest unter „Einstellungen“, „Cloud“ aktualisiert auch die Übersicht
- Neu: Im Terminal zeigt `sicherung.sh cloud-nachsehen`, ob Internet und Cloudspeicher gerade erreichbar sind

## Fassung 19 (Testversion 33)
In dieser Testversion kannst du wieder Einstellungen zurückdrehen, also Desktop und Programme auf den Stand eines früheren Tages bringen. Die
Funktion war in Testversion 32 gesperrt und ist von Grund auf neu gebaut. **Sie ist noch experimentell. Benutze sie nur, wenn du
zusätzlich ein aktuelles, geprüftes Abbild deines ganzen Systems hast (Image, zum Beispiel mit Clonezilla).** Das empfiehlt Restwell dauerhaft, denn ob
ein Programm mit älteren Einstellungen zurechtkommt, lässt sich nie ganz sicher sagen. Das Sichern und das Zurückholen von Dateien betrifft das nicht.
- Neu: Drehst du ein Programm oder den Desktop zurück, gilt danach genau der gesicherte Zustand. Was erst später dazukam, ist nicht mehr aktiv
- Neu: Der Zustand von vorher kommt vollständig in eine geschützte Ablage, an die kein Programm herankommt. Dort bleibt er, bis du ihn löschst.
  Bisher verschwand er beim nächsten Zurückdrehen. Unter „Zurückholen“ zeigt der Knopf „Ablage“, was darin liegt. Du kannst es wieder
  einsetzen, eine Kopie herausholen oder löschen
- Neu: Schreibt ein anderes Programm genau während des Austauschs in deine Einstellungen, merkt Restwell das und stellt alles wieder so her, wie
  es vorher war. Es versucht es sofort noch einmal. Klappt auch das nicht, kannst du es unter „Zurückholen“ noch einmal versuchen oder verwerfen
- Neu: Geht beim Austausch etwas so schief, dass Restwell es nicht selbst in Ordnung bringt, steht unter „Zurückholen“ der Knopf „Reparieren“.
  Bis dahin löscht Restwell keine alten Sicherungsstände, deine Daten bleiben in der Ablage erhalten, und anderes lässt sich nicht zurückdrehen
- Neu: Was einmal aktiv war, löscht Restwell nie von selbst, auch nicht nach einem gescheiterten Zurückdrehen. Das braucht mehr Platz: Nach jedem
  Austausch liegen die früheren Einstellungen meist doppelt in der Ablage. Wie viel sie zusammen belegt, steht jetzt dort. Brauchst du den Platz,
  lösche den Eintrag
- Neu: Hat ein Zurückdrehen nicht geklappt, bleibt auch der zurückgeholte frühere Stand in der Ablage. Holst du den Eintrag heraus, liegt er im Ordner
  „Nicht übernommen“
- Neu: Vor dem Löschen aus der Ablage nennt Restwell Dateien, die es vielleicht nur noch dort gibt
- Neu: Entfernst du Restwell samt Einstellungen, bleibt die Ablage trotzdem liegen, und Restwell sagt dir, wo sie ist
- Neu: Fehlen Dateien in der Sicherung, etwa weil du sie ausgeschlossen hast, fragt Restwell vorher: genau wie gesichert, auf dem heutigen
  Stand behalten oder abbrechen. Alt und Neu mischt es nie ohne deine Zustimmung
- Neu: Vor dem Rückgängigmachen warnt Restwell vor Datenverlust, nennt alle Dateien, die sich seit dem Zurückdrehen geändert haben, und bietet
  an, sie zuerst zu sichern. Auch dieser Zustand kommt in die Ablage und lässt sich wieder anwenden
- Neu: Restwell warnt vor dem Zurückdrehen und Rückgängigmachen, wenn Dateien an einem anderen Ort noch einen zweiten Namen haben (Hardlinks),
  und nennt sie. Ihr bisheriger Inhalt bleibt in der Ablage auch dann erhalten, wenn du sie an dem anderen Ort änderst. Die Änderung geht ebenfalls
  nicht verloren: Holst du den Eintrag aus der Ablage heraus, liegt sie getrennt im Ordner „Später geändert“
- Neu: Restwell merkt sich zu jeder Sicherung, welche Dateien von ihr ausgeschlossen waren. Beim Zurückdrehen von Einstellungen weiß es dadurch,
  ob eine Datei damals fehlte oder nur nicht gesichert wurde. Bei Sicherungen von vor diesem Update ist das unbekannt, dann fragt es dich
- Neu: Du kannst mehrmals hintereinander zurückdrehen und es Schritt für Schritt rückgängig machen
- Wichtig, behoben: Hatte ein Programm nach dem Zurückdrehen eine Einstellungsdatei gelöscht und fiel dann beim Rückgängigmachen der Strom aus,
  konnte die ursprüngliche Datei fehlen, obwohl Restwell Erfolg meldete. Jetzt kommt sie in jedem Fall zurück
- Wichtig, behoben: Ist ein Einstellungsordner nur eine Verknüpfung auf einen anderen Ordner, zum Beispiel auf deine Dokumente, konnte das
  Zurückdrehen dort Dateien ersetzen. Jetzt lehnt Restwell das mit einer Erklärung ab
- Wichtig, behoben: Stand ein VeraCrypt-Container oder eine zusätzliche Datei auf deiner Liste, war aber gerade nicht da, zum Beispiel weil das Laufwerk
  fehlte, merktest du davon nichts. Beim Aufräumen konnte später die letzte Sicherung davon gelöscht werden. Jetzt sagt Restwell es dir, und die
  früheren Sicherungen bleiben. Hast du die Datei absichtlich gelöscht, nimm sie aus der Liste
- Wichtig, behoben: Ging der Rechner genau in dem Augenblick aus, in dem Restwell die Systemeinstellungen und Programmlisten für die Sicherung bereitlegte,
  konnten alte und neue gemischt in die Sicherung kommen. Jetzt gilt immer ganz das Alte oder ganz das Neue
- Neu: Restwell liest nach dem Kopieren deiner jetzigen Einstellungen in die Ablage jede Datei noch einmal nach. Stimmt eine nicht überein, wird nichts
  zurückgedreht
- Neu: Ändert ein Programm während des Austauschs etwas und klappt es erst beim zweiten Versuch, bleibt auch der Zustand von vor dem ersten in der
  Ablage. Holst du den Eintrag heraus, liegt er im Ordner „Vor einem früheren Versuch“
- Wichtig, behoben: Teilen sich mehrere Rechner ein Archiv, löschte jeder beim Aufräumen auch alte Sicherungsstände der anderen, sogar wenn dort gerade ein
  Trojaner-Alarm offen war. Jetzt räumt jeder Rechner nur seine eigenen auf. Benennst du einen Rechner um, bleiben seine früheren Stände liegen
- Wichtig, behoben: Ist in deinem Home ein anderes Laufwerk eingehängt oder liegt dort ein abgetrennter Bereich (Btrfs-Unterlaufwerk), wurde es auf Platten
  nicht mitgesichert, und Restwell sagte nichts davon. Jetzt nennt es solche Ordner in der Meldung, im Wochenbericht und im Assistenten und erklärt, wie
  du sie dazunimmst. Sicherst du so ein Laufwerk nur auf eine deiner Platten, steht bei den anderen in der Übersicht, dass es dort nicht dabei ist
- Wichtig, behoben: Sicherst du vor dem Rückgängigmachen deine jetzigen Einstellungen, konnte schon die nächste Sicherung am selben Tag diese wieder
  verdrängen. Jetzt löscht Restwell eine Sicherung, die du mit „Zuerst sichern“ angelegt hast, nie mehr von selbst
- Behoben: Danach stand immer „Gesichert“, auch wenn das Ziel deine Einstellungen gar nicht bekommt, zum Beispiel weil nur Dokumente in die Cloud gehen.
  Jetzt vergleicht Restwell genau die Einstellungen, um die es geht, mit dem Archiv und nennt, was dort fehlt oder sich seitdem geändert hat. Gewöhnliche Sicherungen
  dauern dadurch nicht länger
- Neu: Auch vor dem Zurückdrehen selbst bietet Restwell an, den jetzigen Zustand zuerst zu sichern
- Behoben: Kam nach dem gesicherten Tag eine neue Einstellungsdatei eines Programms dazu, blieb sie beim Zurückdrehen still wirksam. Jetzt kommt sie mit in die
  Ablage. Enthält sie auch Daten, bleibt sie, und Restwell sagt es vorher. Entsteht erst zwischen dem Vormerken und dem Neustart etwas Neues, tauscht
  Restwell nichts aus und nennt es
- Behoben: Einige Dateien von Kate, Okular und Konsole behandelte Restwell beim Zurückdrehen wie eigene Programme, sie blieben also auf dem heutigen Stand.
  Jetzt gehören sie dazu. Weil sich das nicht für jedes Programm sicher erkennen lässt, steht ein Hinweis darauf über der Auswahl
- Behoben: Fand beim Sichern in die Cloud gerade das tägliche Einsammeln der Systemeinstellungen statt, konnten dort alte und neue gemischt landen. Jetzt lässt
  Restwell sie in so einem Fall aus, sagt es dir und holt es beim nächsten Mal nach
- Behoben: Gehörte eine Datei einer anderen Gruppe als deiner eigenen, ging das beim Zurückdrehen verloren. Lässt sich die Gruppe nicht herstellen, fragt Restwell. Dateien mit bestimmten Sonderrechten (setuid,
  setgid) lehnt Restwell jetzt gleich ab statt erst nach dem Neustart
- Behoben: Sehr große Dateien und Modelle außerhalb deines Homes, zum Beispiel in `/opt`, fehlten in der Sicherung, ohne dass Restwell es sagte. Jetzt stehen sie
  in der Meldung und im Wochenbericht, und nach dem Wiederherstellen in der Liste, was noch offen ist
- Behoben: Kamen beim Wiederherstellen eigene Programme aus `/usr/local`, `/opt` oder `/srv` nicht vollständig zurück, etwa weil der Platz nicht reichte, merktest du
  davon nichts. Jetzt steht es in der Liste, was noch offen ist
- Behoben: Hatte jemand auf deiner externen Platte statt der beigelegten Anleitung eine Verknüpfung hinterlassen, konnte Restwell beim Anstecken Dateien
  an einer anderen Stelle deines Rechners überschreiben. Jetzt ersetzt es die Verknüpfung selbst
- Behoben: War ein Zurückdrehen gescheitert und noch nicht verworfen, konnte beim Entfernen von Restwell ein Teil davon gelöscht werden. Jetzt fragt Restwell zuerst
- Neu: Sind WLAN-, VPN- und Druckereinstellungen aus der gewählten Zeit nur unvollständig gesichert, nimmt Restwell die nächsten vollständigen. Gibt es
  keine, fragt es dich vorher
- Behoben: War der gewählte Sicherungsstand unvollständig, sagte Restwell das nicht. Jetzt warnt es davor
- Behoben: Suchte das System bei der Installation von Restwell gerade selbst nach Updates, wie oft kurz nach dem Hochfahren, brach die
  Installation unter Ubuntu und Debian mit schwer verständlichen Meldungen ab. Jetzt wartet Restwell bis zu 10 Minuten und sagt, worauf
- Behoben: Aktualisierte sich Ubuntu oder Debian gerade selbst, während du deinen Rechner mit dem Wiederherstellungsskript zurückholtest, fehlten
  danach Programme. Jetzt sagt das Skript, worauf es wartet, und wartet bis zu 10 Minuten
- Behoben: Fiel der Strom kurz nach dem Austausch aus, stand dort weiter „vorgemerkt“, und Rückgängigmachen ging nicht mehr. Ist das bei dir
  schon passiert, bringt dieses Update die Anzeige in Ordnung
- Behoben: Geht der ganze Ordner `/home` in die Cloud oder auf eine Platte, meldete Restwell nach dem Austragen eines anderen Benutzers, er
  werde nicht mehr gesichert. Das stimmte nicht. Jetzt erklärt Restwell, was du zuerst ändern musst
- Behoben: Hast du eine beliebige Quelle ausgetragen, konnten dabei Ordner früher ausgetragener Benutzer aus der Cloud-Auswahl verschwinden.
  Jetzt bleiben sie, und der Wochenbericht weist dich darauf hin
- Behoben: Die Warnung „mit Daten“ beim Zurückdrehen richtete sich nur danach, was damals im Programmordner lag. Jetzt zählt auch, was seitdem
  dazukam
- Behoben: Waren gesicherte WLAN-, VPN- oder Druckereinstellungen beschädigt, fiel das beim Zurückdrehen nicht auf. Jetzt bricht Restwell ab,
  bevor sich etwas ändert, auch wenn nur das Ende der gesicherten Daten fehlt
- Behoben: Eine Sicherung, die der Rechner beim Start nachholt, wartet jetzt, bis der Austausch der Einstellungen fertig ist
- Behoben: Hast du eine externe Platte neu eingerichtet und sofort darauf gesichert, konnte Restwell sie kurz für verschlüsselt halten und
  nach einem Passwort fragen, das es gar nicht gab. Jetzt wartet es, bis das System die neue Platte kennt
- Behoben: Beim Installieren fehlte in der Liste manchmal ein Schritt, zum Beispiel „Schritt 2 von 5“, wenn er sehr schnell fertig war
- Behoben: Kurz nach einer Veröffentlichung meldete die Suche nach Updates manchmal „Es gibt nichts Neueres“, weil GitHub noch das vorige Paket
  auslieferte. Restwell fragt jetzt zuerst nach dem neuesten Stand und lädt genau diesen

## Fassung 19 (Testversion 32)
- Wichtig: „Einstellungen zurückdrehen“ ist vorübergehend gesperrt. Damit ließen sich Desktop und Programme auf den Stand eines früheren Tages
  bringen. Bei der Prüfung fanden sich Fehler, durch die dabei in seltenen Fällen Dateien verloren gehen können. Die Funktion wird überarbeitet und
  kommt mit einer späteren Version zurück. Das Sichern und das Zurückholen von Dateien in einen neuen Ordner sind davon nicht betroffen
- Hattest du so etwas für den nächsten Neustart vorgemerkt, wird es nicht mehr ausgeführt, und Restwell sagt es dir. Was du schon zurückgedreht
  hast, bleibt, und „Rückgängig“ geht weiterhin. Davor warnt Restwell jetzt deutlich, dass die Funktion experimentell ist
- Behoben: Hast du Restwell samt allen Einstellungen entfernt, wurden auch die WLAN-, VPN- und Druckereinstellungen gelöscht, die beim
  Zurückdrehen beiseitegelegt worden waren. Sie bleiben jetzt erhalten, und Restwell sagt dir, wo sie liegen

## Fassung 19 (Testversion 31)
- Wichtig, behoben: Hast du mit Testversion 30 einen anderen Benutzer des Rechners mitgesichert, kamen seine Dokumente, Bilder und sein
  Schreibtisch auch dann in die Cloud, wenn deine eigenen dort gar nicht liegen. Jetzt geht von ihm nur in die Cloud, was auch von dir dorthin
  geht. Restwell ändert deine bisherige Auswahl nicht von selbst: Sieh in den Einstellungen unter „Cloud“ nach, ob dort Ordner stehen, die du
  nicht willst. Der Wochenbericht weist darauf hin
- Wichtig, behoben: Hast du einen anderen Benutzer wieder ausgetragen, gingen seine Ordner trotzdem weiter in die Cloud. Jetzt nimmt ihn „Nicht
  mehr mitsichern“ in einem Schritt überall heraus. Was schon gesichert ist, bleibt in den Archiven
- Behoben: Ein anderer Benutzer stand als „wird mitgesichert“ da, obwohl er auf keiner Platte und nicht in der Cloud ausgewählt war. Jetzt
  steht bei jedem, wohin er gesichert wird, und fehlt ein Ziel, warnt Restwell
- Neu: Einstellungen zurückdrehen. Hast du dir den Desktop oder ein Programm verstellt, bringst du unter „Zurückholen“ nur diese
  Einstellungen auf den Stand eines früheren Tages, auf Wunsch auch WLAN- und VPN-Zugänge und Drucker. Dokumente und Bilder bleiben, wie sie
  sind. Bisher konnte Restwell solche Dateien nur in einen neuen Ordner holen, austauschen musstest du sie von Hand
- Programme, bei denen auch Daten wie Lesezeichen oder Mails zurückgehen würden, stehen getrennt und mit Warnung. Schlüssel, Passwortspeicher
  und Einstellungen, mit denen man sich vom Rechner aussperren könnte, bietet Restwell dafür nicht an
- Ausgetauscht wird beim nächsten Neustart, bevor du dich anmeldest. Fällt dabei der Strom aus, macht der nächste Start dort weiter. Klappt
  etwas nicht, kommt die Anmeldung trotzdem. Das letzte Zurückdrehen lässt sich rückgängig machen
- Im Terminal: `sicherung.sh zurueckdrehen`
- Siehst du beim Start des Rechners mit Esc die Startmeldungen an, steht jetzt vor allem, was Restwell tut, auch „Restwell“

## Fassung 19 (Testversion 30)
- Neu: Benutzen mehrere Personen den Rechner mit eigenem Konto, kannst du ihre Dateien mitsichern. Bisher sicherte Restwell nur dein eigenes
  Home und sagte nichts zu den anderen. Der Assistent und die Einstellungen („Weitere Benutzer“) fragen jetzt danach, der Wochenbericht
  erinnert daran, bis du dich entschieden hast. Ungefragt wird niemand mitgesichert, denn wer das restic-Passwort kennt, kann alles lesen
- Neu: Dateien eines anderen Benutzers lassen sich direkt an ihn zurückgeben. Sie landen in einem neuen Ordner in seinem Home und gehören ihm
- Neu: Nach dem Neuaufsetzen legt das Wiederherstellungsskript mitgesicherte Benutzer nach Rückfrage wieder an und holt ihr Home zurück. Ihr
  Passwort wird neu vergeben, Verwaltungsrechte bekommen sie nicht von selbst

## Fassung 19 (Testversion 29)
- Neu: Holst du deine Sicherung auf einer anderen Linux-Distribution zurück, zum Beispiel auf Fedora statt Ubuntu, sucht Restwell dort nach
  deinen Programmen, auch wenn das Paket anders heißt. Es zeigt die Liste mit einer Warnung und installiert erst nach deinem OK. Kern,
  Treiber und Ähnliches vom alten System lässt es weg. Bisher bekamst du nur eine Liste zum Selbstinstallieren
- Bei einem solchen Wechsel warnt Restwell auch vor dem Übernehmen der Systemeinstellungen, denn sie passen oft nicht

## Fassung 19 (Testversion 28)
- Wichtig, behoben: Liefen die Cloudsicherung und eine Sicherung auf eine Platte gleichzeitig, konnten sie sich gegenseitig eine Notiz
  überschreiben (Fehler in Testversion 27). Im schlimmsten Fall wäre der Vergleich zur Erkennung von Trojanern ausgefallen, und
  Restwell hätte alte Sicherungsstände gelöscht, die es sonst behalten hätte. Jetzt schreibt jede Sicherung in ihre eigene Datei
- Behoben: Mit restic 0.20, zum Beispiel auf Arch, kam in einem Archiv mit einem beschädigten Eintrag keine neue Sicherung mehr zustande.
  Jetzt sichert Restwell weiter, liest dafür alle Dateien neu ein und bittet um eine Prüfung des Archivs
- Behoben: Riss beim Zurückholen die Verbindung ab, während die Liste der Sicherungsstände gelesen wurde, fehlte unter Umständen die
  Warnung, dass es noch neuere geben könnte
- Behoben: Galt beim Start der Cloudsicherung ein anderes Tempolimit als beim vorigen Mal, zum Beispiel tags statt nachts, brach Restwell
  sie womöglich schon beim Vorbereiten einmal ab und begann von vorn. Das kostete Zeit, Daten gingen dabei nicht verloren
- Neu: Beim Vorbereiten einer Sicherung zeigt die Übersicht, was gerade geschieht und seit wann, zum Beispiel „Verbinde mit dem
  Cloudspeicher“ oder „Suche alte Sperren im Archiv“. Bisher stand dort nur „Bereite vor“, und es sah aus, als hinge das Programm
- Neu: Jede Zeile im Protokoll beginnt mit Datum und Uhrzeit. „Ausführlich“ zeigt auf Wunsch auch jeden einzelnen Schritt. Im Terminal
  geht das mit `sicherung.sh protokoll cloud ausfuehrlich`
- Hält Restwell die Cloudsicherung von selbst an oder startet sie neu, steht der Grund jetzt immer im Protokoll

## Fassung 19 (Testversion 27)
- Behoben: Stellte sich die Uhr des Rechners zurück, konnte Restwell nach einer Sicherung den falschen Sicherungsstand als vollständig
  vermerken, im schlimmsten Fall einen unvollständigen. Jetzt vermerkt es genau den Stand, den restic gerade angelegt hat
- Behoben: Restwell vergleicht jede neue Sicherung mit der vorigen, um Trojaner zu erkennen. Ein gescheiterter Vergleich wird nachgeholt.
  Kam dabei ein weiterer Fehler dazu, konnte er trotzdem als erledigt gelten. Jetzt bleibt er vorgemerkt, bis er gelungen ist, auch über
  einen Absturz hinweg. Solange löscht Restwell in diesem Archiv keine alten Sicherungsstände
- Behoben: Ließ sich eine neue Sicherung nicht als vollständig vermerken, stand das nur im Protokoll, und alte Sicherungsstände wurden
  trotzdem gelöscht. Jetzt bleiben sie erhalten, die Meldung weist darauf hin, und die externe Platte wird gelb angezeigt
- Behoben: Konnte restic, das Sicherungsprogramm hinter Restwell, die Liste der Sicherungsstände nicht lesen oder einen Vermerk nicht
  schreiben, meldete es trotzdem Erfolg. Restwell verließ sich darauf und hätte im ungünstigsten Fall alte Sicherungsstände zu früh
  gelöscht. Jetzt wertet es auch die Fehlertexte aus und sieht nach jedem Vermerk im Archiv nach. Im Zweifel löscht es nichts
- Behoben: restic 0.20, zum Beispiel auf Arch, zeigt gar keine Sicherungsstände mehr an, sobald ein einziger Eintrag beschädigt ist. Die
  geführte Wiederherstellung brach dann sofort ab, die Cloudsicherung kam unter Umständen nicht mehr voran. Jetzt sichert Restwell weiter
  und bietet bei der Wiederherstellung alle Stände an, die noch lesbar sind, mit einer Warnung
- Behoben: Ist die Systemplatte voll, kann sich Restwell offene Prüfungen nicht merken. Dann sichert es weiter, löscht aber keine alten
  Sicherungsstände und weist darauf hin
- Behoben: Fehlte ein Ordner aus der Cloud-Auswahl und brach gleichzeitig kurz die Verbindung ab, konnte die Cloudsicherung trotzdem als
  vollständig gelten. Jetzt unterbricht Restwell in diesem Fall und versucht es später noch einmal
- Behoben: Wer Linux mehrmals aus verschiedenen Sicherungsständen wiederherstellte, konnte Systemeinstellungen aus einem früheren Versuch
  mit übernehmen, zum Beispiel einen alten Dienst. Der Grund: Das alte `/etc` landete jedes Mal im selben Ordner `/root/etc-alt`. Jetzt
  bekommt jeder Versuch einen eigenen. Was ein früherer Versuch schon ins System übernommen hat, bleibt dort
- Behoben: „Stände als Ordner öffnen“ scheiterte auf openSUSE und Arch, wenn dort das Programm `fusermount` fehlte. Das Öffnen braucht es,
  die Installation holte es aber nicht. Jetzt installiert Restwell das passende Paket mit, auch beim Update

## Fassung 19 (Testversion 26)
- Neu: Findet der wöchentliche Bericht oder eine Prüfung von Hand einen Schaden in einem Archiv, warnt Restwell sofort mit einer eigenen
  Meldung auf dem Bildschirm und, falls eingerichtet, per Telegram. Bisher stand das nur im Bericht oder im Ergebnis der Prüfung und war
  leicht zu übersehen. Derselbe Schaden wird nur einmal gemeldet

## Fassung 19 (Testversion 25)
- Behoben: Fiel der Rechner beim Sichern auf eine Platte in einem ungünstigen Moment aus, konnte eine unvollständige Sicherung als
  vollständig gelten und bei der Wiederherstellung ohne Warnung ausgewählt werden. Jetzt gilt jede neue Sicherung erst als vollständig,
  wenn das im Archiv vermerkt ist. In der Cloud war das schon so
- Behoben: Fand Restwell einen Schaden im Archiv, löschte es keine alten Sicherungsstände mehr, wohl aber Zwischenstände. Das sind
  Sicherungsstände, die große Sicherungen unterwegs anlegen. Jetzt bleiben auch sie erhalten. Außerdem verschwinden sie erst, nachdem
  die neue Sicherung auf verdächtige Änderungen verglichen und auf externen Platten das Archiv geprüft ist
- Behoben: Restwell vergleicht jede neue Sicherung mit der vorigen, um Trojaner zu erkennen, die Dateien verschlüsseln. Ging dieser
  Vergleich nicht, löschte es trotzdem alte Sicherungsstände. Jetzt bleiben sie erhalten, und der Vergleich wird beim nächsten Mal nachgeholt
- Behoben: Wer Linux mehrmals aus verschiedenen Sicherungsständen wiederherstellte, konnte Programme aus einem früheren Versuch
  mitinstallieren. Jetzt bekommt jeder Versuch einen eigenen Arbeitsordner
- Behoben: Fehlte ein Ordner aus der Cloud-Auswahl, stand das nur im Protokoll. Jetzt weist die Meldung darauf hin. War der Ordner in der
  letzten vollständigen Cloudsicherung noch enthalten, gilt die neue als unvollständig, bis er wieder da ist oder du ihn aus der Auswahl nimmst
- Behoben: Der Sicherungsbericht zeigte eine externe Platte grün an, obwohl ein Schaden in ihrem Archiv bekannt war. Jetzt warnen Bericht
  und Übersicht, die Übersicht auch bei der internen Platte und der Cloud
- Behoben: „Stände als Ordner öffnen“ und `sicherung.sh oeffnen` scheiterten auf Ubuntu 26.04 mit „Permission denied“. Damit blätterst du
  in alten Sicherungen wie in normalen Ordnern. Der Grund: Ubuntu erlaubt solche Ordner dort nur noch an bestimmten Orten, `/run` gehört
  nicht dazu. Restwell benutzt jetzt `/mnt/sicherung-staende`
- Behoben: War kein VeraCrypt-Laufwerk eingerichtet, brach das Einhängen im Terminal mit einem unverständlichen Fehler ab. Jetzt steht
  da, dass das Laufwerk nicht eingetragen ist
- Behoben: Entstanden mehrere Sicherungsstände in derselben Sekunde, konnte die Wiederherstellung den älteren für den neuesten halten

## Fassung 19 (Testversion 24)
- Behoben: Der Verbindungstest für die Cloud meldete auf Systemen mit restic vor Version 0.17, zum Beispiel Ubuntu 24.04, immer
  „Keine Verbindung“, auch wenn dort nur noch kein Archiv lag oder das Passwort falsch war. Jetzt nennt er den richtigen Grund
- Behoben: Wurde eine Sicherung hart beendet, etwa durch einen Absturz oder Stromausfall, blieb das Archiv gesperrt. Neue Sicherungen
  liefen weiter, aber das Löschen alter Sicherungsstände und die Archivprüfung schlugen jedes Mal fehl. Mit restic vor Version 0.17
  reichte dafür schon ein angehaltener Cloud-Upload. Restwell entfernt solche alten Sperren jetzt selbst, auch in der Cloud, und
  meldet es im Protokoll, am Ende der Sicherung und im Sicherungsbericht. Laufende Sicherungen und gesicherte Daten sind nicht betroffen
- Die Archivprüfung unterscheidet jetzt drei Ergebnisse: in Ordnung, beschädigt oder nicht möglich, zum Beispiel ohne Verbindung.
  Bisher sah alles andere als „in Ordnung“ nach einem Schaden aus
- Ist ein Archiv beschädigt, löscht Restwell dort keine alten Sicherungsstände mehr, bis eine Prüfung des ganzen Archivs fehlerfrei ist.
  Archive auf externen Platten prüft es außerdem jetzt, bevor es dort alte Sicherungsstände löscht, nicht erst danach
- Bei Installation und Update prüft Restwell jetzt, ob restic, systemd, Python und curl neu genug sind. Ist etwas zu alt, nennt es die
  vorhandene und die nötige Version
- Behoben: Im Protokoll stand mit restic vor Version 0.17 „0 B gepackt“, obwohl restic die Größe dort nur nicht nennt

## Fassung 19 (Testversion 23)
- Behoben: Bei der Wiederherstellung nach einer Neuinstallation von Linux kamen mit restic vor Version 0.17, zum Beispiel auf
  Ubuntu 24.04, nur Programme und Einstellungen zurück, aber nicht die eigenen Dateien im Home-Verzeichnis. Der Grund: Restwell rief
  restic mit der Option `--overwrite if-changed` auf, die schon vorhandene, gleiche Dateien überspringt. Diese Option gibt es erst seit
  restic 0.17. Ältere Versionen brechen bei einer unbekannten Option sofort ab, bevor sie eine einzige Datei zurückholen. Jetzt fragt
  Restwell vorher ab, ob restic die Option kennt, und lässt sie sonst weg. Dann werden auch gleiche Dateien neu geschrieben, das
  dauert nur länger. Die Sicherungen selbst waren nicht betroffen und lassen sich jetzt ganz zurückholen

## Fassung 19 (Testversion 22)
- Neu: Restwell lässt sich wieder vom Rechner entfernen, unter „Einstellungen“, „Entfernen“ oder mit `sicherung.sh deinstallieren`.
  Die Archive mit deinen Sicherungen bleiben dabei immer liegen, auf Platten und in der Cloud
- Beim Entfernen hast du die Wahl: Entweder bleiben deine Einstellungen und das gespeicherte restic-Passwort auf dem Rechner. Dann
  läuft nach einer neuen Installation alles weiter wie vorher. Oder Restwell löscht auch sie. Dafür musst du das restic-Passwort
  einmal eintippen, als Beweis, dass du es noch hast. Ohne dieses Passwort kommt niemand mehr an deine Sicherungen
- Behoben: Restwell sichert auch, welche Programme installiert sind. Ließ sich das einmal nicht ermitteln, ersetzte eine leere Liste
  die alte. Jetzt bleibt die letzte brauchbare Liste erhalten, und die tägliche Sicherung weist darauf hin
- Behoben: Bei der Wiederherstellung von Programmen und Systemeinstellungen nahm Restwell ohne Warnung auch unvollständige
  Sicherungsstände. Jetzt bevorzugt es vollständige. Gibt es nur einen unvollständigen, warnt es
- Behoben: Bei der Wiederherstellung auf Arch Linux wird zuerst das System aktualisiert. Scheitert das, installiert Restwell keine
  Programme mehr, denn neue Programme auf einem veralteten Arch können das System beschädigen
- Behoben: Restwell braucht einige kleine Programme, die nicht jede Distribution mitbringt, zum Beispiel `perl` auf Fedora oder `cmp`
  und `diff` auf openSUSE. Installation und Update prüfen das jetzt und installieren, was fehlt
- Übersicht und Sicherungsbericht zeigen jetzt, wenn für eine Cloudsicherung noch die Bestätigung fehlt, dass sie vollständig ist.
  Der nächste Upload holt sie nach

## Fassung 19 (Testversion 21)
- Restwell lässt sich jetzt auch auf Fedora, Arch, openSUSE und Debian installieren. Fehlende Programme holt es dort über die
  Paketverwaltung des Systems. Getestet ist das in virtuellen Maschinen, auf echten Rechnern bisher nur Kubuntu 26.04
- Auch auf diesen Distributionen merkt sich Restwell die installierten Programme und installiert sie nach einer Neuinstallation wieder.
  Ist das neue System eine andere Distribution als das alte, bekommst du stattdessen eine Liste der Programme
- Sind Snap oder Flatpak (Paketformate für Programme) auf dem neuen System nicht vorhanden, legt Restwell eine Liste der früher damit
  installierten Programme ins Home-Verzeichnis. Bisher fehlten sie ohne Hinweis
- Behoben: Lag das Archiv auf der Systemplatte, brach die Wiederherstellung mit „Archiv lässt sich nicht öffnen“ ab
- Der Selbsttest `sicherung.sh schutz` meldet jetzt auch, wenn der Sicherungsdienst gar nicht startet

## Fassung 19 (Testversion 20)
- Beim Update von Restwell erscheint die Liste der Änderungen in der eingestellten Sprache. Fehlt eine Übersetzung, erscheint der
  Eintrag auf Englisch, sonst auf Deutsch

## Fassung 19 (Testversion 19)
- Wurde eine Sicherung durch einen Neustart des Rechners unterbrochen, geht sie danach weiter, sobald die nötigen Laufwerke da sind.
  Bisher wartete Restwell zusätzlich eine Viertelstunde
- Ist ein Cloud-Upload unterbrochen, steht in der Übersicht, dass er spätestens nach 20 Minuten von selbst weitergeht, wenn alle
  Laufwerke da sind
- Behoben: Nach dem Anmelden zeigte die Übersicht die interne Platte bis zu einer Minute lang als „Nicht erreichbar“, obwohl sie schon
  eingehängt war. In den ersten Minuten steht dort jetzt „Noch nicht bereit“ statt einer roten Warnung
- Wartet eine Sicherung auf ein fehlendes Laufwerk oder auf das Ende einer anderen Sicherung, steht das jetzt im Protokoll. Fehlt bei
  der Sicherung auf eine externe Platte ein Laufwerk, kommt zusätzlich eine Meldung. Bisher sah es aus, als hinge Restwell
- Nach der Sicherung schaltet Restwell externe Platten ab. Der Hinweis, dass eine abgeschaltete Platte noch steckt und heraus kann,
  erscheint jetzt auch, wenn gleichzeitig eine zweite externe Platte verbunden ist

## Fassung 19 (Testversion 18)
- Neu: Der Assistent richtet Cloudsicherungen auf eine Hetzner Storage Box oder einen eigenen Server (SFTP) ein, in der Oberfläche und
  mit `sicherung.sh sftp-neu` im Terminal. Befehle abtippen ist nicht mehr nötig. Das Passwort des Anbieters wird einmal gebraucht
  und nicht gespeichert
- Beim Einrichten einer Hetzner Storage Box vergleicht Restwell den Fingerabdruck des Servers mit dem von Hetzner veröffentlichten und
  warnt, wenn er abweicht. So fällt auf, wenn sich ein fremder Server dafür ausgibt
- Änderst du die Zugangsdaten für die Cloud, bleiben die bisherigen in Kraft, bis die Verbindung mit den neuen geklappt hat
- Behoben: Nach einem Wechsel des Cloud-Anbieters oder des Ordners blieb die Cloudsicherung hängen. Jetzt legt sie dort ein neues
  Archiv an
- Findet Restwell beim Sichern auf eine externe Platte verdächtig viele geänderte Dateien (Trojaner-Alarm), sagt die Meldung jetzt,
  dass die neue Sicherung schon auf der Platte liegt. Die älteren bleiben erhalten, solange der Alarm offen ist
- Ein neuer Trojaner-Alarm erscheint in der Oberfläche sofort statt erst nach bis zu einer Minute. Die Meldung sagt auch, wo du ihn
  nach dem Prüfen aufhebst
- Übersicht und `sicherung.sh platten` zeigen, welche externe Platte zuletzt abgeschaltet wurde und vermutlich noch steckt. Bei allen
  anderen steht jetzt „nicht verbunden“ statt „abgeschaltet, kann heraus“
- Behoben: Nach einem Update von Restwell hieß es immer, ein laufender Cloud-Upload sei weitergegangen. Jetzt wird das wirklich geprüft
- Behoben: Wurde die Sprache während einer Sicherung umgestellt, kamen deren Meldungen in beiden Sprachen gemischt
- Behoben: Der Selbsttest `sicherung.sh schutz` nannte manche Laufwerke doppelt

## Fassung 19 (Testversion 17)
- Neu: Restwell gibt es auch auf Englisch: Oberfläche, Terminal, Berichte und Telegram. Umstellen unter „Einstellungen“,
  „Sprache / Language“ oder mit `sicherung.sh sprache en`. Wer Restwell schon eingerichtet hat, behält Deutsch. Weitere Sprachen
  sind je eine Datei in `paket/sprachen`
- Eine neue Cloudsicherung gilt erst als vollständig, wenn das auch in der Cloud vermerkt ist. So erkennt selbst ein neuer Rechner
  unvollständige Sicherungen. Cloudsicherungen aus früheren Versionen bleiben ohne diesen Vermerk benutzbar
- Gibt es nur unvollständige Sicherungsstände, nimmt die Wiederherstellung keinen davon von selbst. Du wählst ihn dann ausdrücklich aus
- Die Vorauswahl der Ordner für die Cloud und der Platz der Köderdatei, die Trojaner verrät, richten sich auf neu eingerichteten
  Rechnern nach der Sprache des Systems, zum Beispiel `Documents` statt `Dokumente`
- Beim Update von Restwell siehst du, welcher Schritt gerade läuft: Verbinden, Laden (mit Menge), Vergleichen oder Einsammeln der
  Systemeinstellungen
- Die Version wird jetzt als „Restwell 19“ angezeigt

## Fassung 19 (Testversion 16)
- Bricht eine große Sicherung ab, bleibt das schon Gesicherte abrufbar, bis eine vollständige Sicherung gelungen ist
- Übersicht und Sicherungsbericht zählen unvollständige Sicherungen nicht mehr als vollständig, sondern zeigen sie gelb an
- Die Wiederherstellung nimmt von selbst den neuesten vollständigen Sicherungsstand. Gibt es einen neueren unvollständigen, nennt sie
  ihn, und du kannst ihn stattdessen wählen

## Fassung 19 (Testversion 15)
- Beim Update von Restwell steht jetzt da, worauf es gerade wartet, zum Beispiel auf den Download

## Fassung 19 (Testversion 14)
- Nur zum Ausprobieren der Update-Funktion. Am Programm ist nichts geändert

## Fassung 19 (Testversion 13)
- Das Programm heißt jetzt Restwell. Befehle, Einstellungen und Archive behalten ihre bisherigen Namen
- Neu: Restwell lässt sich aus dem Programm heraus aktualisieren, unter „Einstellungen“, „Update“ oder mit `sicherung.sh update`. Es
  aktualisiert sich nie von selbst
- Die installierte Version steht unter „Einstellungen“, „Update“ und in `sicherung.sh fassung`

## Fassung 19 (Testversion 12)
- Große Sicherungen legen unterwegs Zwischenstände an. Bricht eine ab, lässt sich das bis dahin Gesicherte zurückholen
- Unvollständige Sicherungen sind gekennzeichnet. Beim Löschen alter Sicherungsstände verdrängen sie keine vollständigen
- Der Trojaner-Alarm prüft externe Sicherungen auch dann auf verdächtige Änderungen, wenn die Sicherung auf die interne Platte vorher
  gescheitert ist
- Sichern mehrere Rechner in dasselbe Archiv, behandelt Restwell ihre Sicherungsstände getrennt
- Holst du einen älteren Sicherungsstand zurück, nimmt Restwell auch Programme und Systemeinstellungen aus derselben Zeit
