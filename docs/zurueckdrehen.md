# Einstellungen zurückdrehen: verbindliche Regeln

Gilt für jede Änderung an `paket/zurueckdrehen.py`, `austausch.py`, `schritte.py`, `dateien.py` und ihren Aufrufern. Geprüft durch die gleichnamigen
Dateien in `tests/` und durch `tests/vm/zurueckdrehen.sh`. Was davon wirklich gelaufen ist, steht in `abnahme.md`.

| Datei | Aufgabe |
|---|---|
| `zurueckdrehen.py` | Auswahl, Ablage, Vormerken, Ablauf beim Start, Anzeige |
| `austausch.py` | der Austausch selbst: geschützte Kopie, Tauschen, Vergleichen, Rückabwicklung |
| `schritte.py` | welcher Schritt wann rückgängig geht, ohne Dateizugriffe |
| `dateien.py` | alle Dateizugriffe, ohne je einer Verknüpfung zu folgen |

## 1. Grundsätze
1. **Genau wie gesichert.** Nach dem Zurückdrehen gilt der Stand von damals, nie eine stille Mischung. Fehlt etwas, das vielleicht nur nicht
   gesichert war, entscheidet der Benutzer: genau wie gesichert, auf dem heutigen Stand behalten oder abbrechen.
2. **Immer umkehrbar.** Kein erfolgreicher, gescheiterter oder unterbrochener Vorgang vernichtet die einzige Kopie von Daten.
3. **Datenerhalt vor Inhaltsgleichheit vor Verknüpfungstreue.**
4. **Außerhalb der Auswahl wird nie etwas verändert**, besonders keine Dokumente.
5. **Im Zweifel ablehnen und verständlich erklären**, statt jeden Sonderfall zu unterstützen.
6. **Was einmal aktiv war, gehört dem Benutzer und ist kein Zwischenstand mehr.** Restwell löscht davon nie etwas von selbst, nur der Benutzer nach einer
   Warnung (Abschnitt 5). Der Preis ist mehr Platzbedarf.
7. Vor jedem Wechsel, auch dem ersten: Warnung, geänderte Dateien mit Namen und das Angebot einer Sicherung, auch wenn keine Änderung gefunden wurde.
   Restwell gibt dieser einen Sicherung einen Auftrag mit: eine Zufallszahl und die ausgewählten Einstellungen. Er gilt für genau ein Ziel (auch: genau eine
   externe Platte). Der erste Lauf dorthin übernimmt ihn durch Umbenennen, danach gibt es ihn nicht mehr. Wird der Lauf unterbrochen, ist er verbraucht, und
   Restwell sagt „Nicht bestätigt“. Höchstens zehn Aufträge am Tag, denn sie brauchen kein Passwort, und ihre Stände bleiben für immer.
   Der Dienst kennzeichnet diese Stände (`vor-zurueckdrehen`) und holt danach genau die ausgewählten Einstellungen aus dem Archiv, nur aus Ständen, die dort
   bestätigt sind und das Kennzeichen tragen. Verglichen wird der Inhalt, dazu Rechte samt Sonderrechten, Besitzer, Gruppe und Zeiten. Größe und Zeiten allein genügen nicht:
   Schreibt ein Programm über eingeblendeten Speicher (mmap), ändern sie sich nicht immer. Auch restic hält so eine Datei dann für unverändert und liest sie nicht neu.
   Gewöhnliche Sicherungen vergleichen nichts, dort bleibt diese Lücke, bis sich die Datei das nächste Mal gewöhnlich ändert.
   Verglichen wird Datei für Datei, nicht der ganze Zustand eines Programms zu einem Zeitpunkt. Ändert es währenddessen mehrere Dateien, passen sie vielleicht nicht
   zusammen, deshalb der Rat, es zu schließen. ACLs (zusätzliche Zugriffsrechte) und erweiterte Attribute sichert restic mit, dieser Vergleich prüft sie aber nicht.
   Holen darf auf die Systemplatte immer nur ein Lauf, auch Cloud und lokal nicht zugleich (`probe-sperre`). Erst mit der Sperre wird der Platz geprüft. Arbeitskopien, die ein
   harter Abbruch hinterlässt, räumt die nächste Sicherung weg. Ist nicht alles bestätigt, geht es nur weiter, wenn der Benutzer das ausdrücklich wählt.
   Abgelegt werden nur Prüfwerte ohne Namen (`gesichert-….json`, lesbar für den Dienst und die Gruppe des Benutzers, nach einem Tag weg). Auf manchen Systemen teilen sich alle
   Benutzer diese Gruppe. Nachrechnen kann sie nur, wer die Zufallszahl hat, und die kennen nur der Benutzer und der Dienst.
   WLAN-, VPN- und Druckereinstellungen darf nur root lesen und werden nur täglich gesammelt, sie gelten deshalb nie als bestätigt. Diese Stände löscht
   Restwell nie von selbst, auch nicht nach dem Löschen des Eintrags in der Ablage.
8. **Restwell verspricht nur, was es geprüft hat.** Eine Abweichung wird genannt, nicht verschwiegen.

## 2. Was ein Eintrag der Ablage enthält

| Teil | Inhalt | Regel |
|---|---|---|
| `sicher/` | unabhängige Kopie des Zustands vor dem Wechsel | maßgeblich für Rückgängig und Herausholen. Bis zum Beginn des Austauschs vorläufig, danach unveränderlich. Wird nur kopiert, nie verschoben |
| `tausch/` | vor dem Austausch das Ziel, danach das Original | die jeweils andere Seite. Maßgeblich für die Rückabwicklung |
| `zusatz/` | was weder Ziel noch Original ist | zum Beispiel währenddessen Entstandenes. Löscht nur der Benutzer |
| `vorige/` | geschützte Kopien früherer Versuche, nach denen schon getauscht wurde | Seitdem kann das Original geändert sein, dann gibt es den Zustand davor nur hier. Löscht nur der Benutzer |
| Verzeichnisse | Angaben zu jeder Datei in `sicher/` und im Ziel, dazu die Prüfsumme jeder Datei in `sicher/` | Grundlage jedes Vergleichs |

**Was als geschützte Kopie gilt:** Nach dem Kopieren liest Restwell Original und Kopie jeder Datei noch einmal ganz und vergleicht sie. Jede Datei muss
beim Öffnen aus derselben Einhängung kommen, und Inode, Rechte, Besitzer, Gruppe, Zeiten und Attribute müssen stimmen. Sonst wird abgelehnt. Vor jeder
Verwendung wird die Kopie wieder gegen ihre Prüfsummen gelesen. Unverändertes aus einer früheren, so geprüften Kopie wird übernommen.
Der Home-Teil läuft mit den Rechten und Gruppen des Benutzers. Gehört eine Datei zu einer Gruppe, in der er nicht ist, wird abgelehnt. Die Gruppen des
gesicherten Standes liest der Dienst aus dem Archiv und schickt sie als erste Zeile vor dem tar, denn beim Auspacken gehört dort alles ihm selbst. Fehlt darin
eine Datei, wird abgelehnt. Gibt es den Namen einer Gruppe hier nicht oder ist der Benutzer nicht darin, nennt Restwell die Dateien und fragt, bevor etwas vorgemerkt
wird. Nach dem Auspacken werden Rechte und Gruppen verglichen.
Dateien und Ordner mit setuid oder setgid lehnt Restwell schon beim Vormerken ab: Der Dienst beim Start darf diese Rechte nicht setzen (`RestrictSUIDSGID`).

Schreibt ein Programm über eingeblendeten Speicher (mmap), setzt der Kernel die Zeit der Änderung verspätet. Restwell schreibt deshalb vor dem Vergleich alles
auf die Platte. Ganz ausschließen lässt sich eine unbemerkte Änderung im selben Augenblick nicht. Das Original bleibt dann trotzdem in `tausch/`.

Zwischen `sicher/`, `tausch/` und den aktiven Dateien gibt es keine Hardlinks. Einzige Ausnahme ist die spätere Wiederverbindung in Abschnitt 5. Verbindungen
innerhalb der Auswahl bleiben in jeder Kopie erhalten, gruppiert nach Gerät und Inode. Lücken in Dateien (sparse) bleiben Lücken. Kopien ohne
zusätzlichen Platz (Reflinks) werden genutzt, wo es geht. Gerechnet wird trotzdem mit dem vollen Platz.

## 3. Ablauf
Zurückdrehen, Rückgängig und Wiederanwenden sind derselbe Vorgang. Nur das Ziel kommt einmal aus dem Archiv, sonst als Kopie aus `sicher/`.

A ist der heutige Zustand, B der gewünschte.

| Schritt | aktiv | `sicher/` | `tausch/` | Abbruch genau hier |
|---|---|---|---|---|
| 1. Vormerken: prüfen, Ziel holen, A kopieren | A | A, vorläufig | B | Nichts geändert. Der Eintrag wird verworfen |
| 2. Neustart, vor der Anmeldung: noch einmal prüfen, `sicher/` und „heutig behalten“ in `tausch/` erneuern, alles auf die Platte | A | A, vollständig | B | Nichts geändert. Der nächste Start beginnt den Schritt neu |
| 3. Protokoll: „läuft, vorwärts“ | A | A, ab jetzt unveränderlich | B | Der nächste Start macht weiter |
| 4. Austausch, je Pfad eine unteilbare Operation | A oder B | A | B oder A | Der nächste Start erkennt je Pfad die Lage und macht weiter |
| 5. `tausch/` mit `sicher/` vergleichen | B | A | A | Der Vergleich wird wiederholt |
| 6. Protokoll: „fertig, gelungen“ | B | A | A | Fertig |

- **Neues seit dem Vormerken:** Schritt 2 sieht nach, ob inzwischen ein Eintrag entstand, der zur selben Auswahl gehört. Dann wird abgelehnt und er genannt,
  sonst wären Alt und Neu still gemischt. Was es schon gab und der Benutzer bewusst nicht gewählt hat, etwa die Daten desselben Programms, zählt nicht (`daneben`). „Noch einmal versuchen“ gibt es dann nicht, nur neu zurückdrehen.
- **Schritt 2** hat eine Zeitgrenze von zwei Minuten. Reicht sie nicht, wird abgelehnt, ohne etwas zu ändern. „Heutig behalten“ heißt:
  der Zustand beim Neustart. Wurde so eine Datei inzwischen gelöscht, verschwindet sie auch aus dem Ziel. Ändert sich etwas während des Kopierens,
  wird es wiederholt, danach abgelehnt.
- **Schritt 4** kennt je Pfad nur vorher und nachher. Gibt es beide Seiten, tauscht `renameat2` sie mit `RENAME_EXCHANGE`. Gibt es nur eine, wechselt
  sie mit `RENAME_NOREPLACE` die Seite. Überschrieben wird nie. Ob das Dateisystem beides kann, zeigt ein Versuch beim Vormerken in der Ablage.
- **Schritt 5:** Weicht das Original schon jetzt von `sicher/` ab, hat ein Dienst dazwischen geschrieben. Dann geht alles zurück, und Restwell
  nennt die Datei. Danach versucht Restwell es **genau einmal sofort noch einmal**, im selben Start und innerhalb derselben Zeitgrenze, mit neuer
  geschützter Kopie. Die des ersten Versuchs bleibt in `vorige/`. Hat jemand das Ziel schon verändert, entfällt das. Klappt es wieder nicht, bleibt alles wie vorher, und nach der Anmeldung gibt es „Noch einmal
  versuchen“ und „Verwerfen“. Von selbst geschieht beim nächsten Neustart nichts, denn bis dahin hat der Benutzer weitergearbeitet. Nur ein durch
  Stromausfall unterbrochener Austausch wird dann von selbst fortgesetzt.
- **Zeitpunkt:** Der Austausch läuft vor der Anmeldung. Das schließt schreibende Dienste nicht aus, und Restwell hält keine fremden an. Es bemerkt aber,
  wenn etwas dazwischenschreibt. Ob zusammengehörige Dateien einer Datenbank zueinander passen, hängt auch davon ab, ob das Programm lief, als
  gesichert wurde. Das kann Restwell nicht zusagen.

### Protokoll und Zustände
Ein gemeinsames Protokoll für Home und Systemteil gehört root und trifft eine gemeinsame Entscheidung. Es gibt vier Zustände: **vorbereitet**, **läuft** (vorwärts oder
zurück), **fertig** (gelungen oder zurückgenommen) und **Reparatur erforderlich**. „Fertig“ gilt erst, wenn beide Teile fertig sind.

- Vor dem ersten Austausch steht dauerhaft im Protokoll: je Pfad, ob es ihn vorher gab, ob das Ziel ihn enthält, und die Identität beider Seiten (Inode).
  Ohne die Nummer des Geräts, die sich nach einem Neustart ändern kann. Beide Seiten liegen ohnehin nachweislich auf demselben Dateisystem.
- Die Richtung wird dauerhaft gespeichert, bevor der erste Schritt zurück geschieht.
- Beim Fortsetzen zählt die Identität, nie das bloße Vorhandensein. Einzelne Schritte müssen nicht vermerkt werden, denn je Pfad gibt es nur zwei Lagen.
  Passt keine: siehe Rückabwicklung.

### Rückabwicklung
Scheitert ein Austausch, kommt **das Original aus `tausch/`** zurück, ohne Vergleich mit `sicher/`. Danach ist es, als wäre nichts geschehen.

| Lage | Reaktion |
|---|---|
| Pfad noch nicht getauscht | bleibt |
| Ziel ist aktiv, auch wenn es inzwischen geändert wurde | zurücktauschen. Das Ziel liegt wieder in `tausch/` |
| Ziel ist aktiv, vorher gab es dort nichts | nach `tausch/` verschieben |
| am Pfad liegt etwas Fremdes | ebenso tauschen oder verschieben, danach kommt es nach `zusatz/` |
| am Pfad liegt nichts mehr | Original einsetzen |
| das Original fehlt oder beide Seiten sind unbekannt | Reparatur erforderlich. Nie still auf `sicher/` ausweichen |

Was dabei aus dem aktiven Bereich kommt und vom Verzeichnis des Ziels abweicht, wandert nach `zusatz/`. Welche Pfade das sind, steht vorher dauerhaft im
Protokoll. „Zurückgenommen“ gilt erst, wenn alles davon in `zusatz/` liegt und auf der Platte ist. Bis dahin bleibt es bei „läuft, zurück“.

### Reparatur erforderlich
**Grundsatz:** Solange Restwell nicht sicher weiß, dass ein Vorgang vollständig abgeschlossen wurde und alle erhaltenswerten Daten vorhanden sind, darf es weder
die Reparatur für erledigt erklären noch Originale oder ältere Sicherungsstände automatisch löschen.
- Alle Daten bleiben. Jeder andere Wechsel ist gesperrt, auch an ganz anderen Einstellungen. So gibt es nie zwei offene Reparaturen. Herausholen geht weiter.
- „Kopie einsetzen“ nimmt immer `sicher/` des Vorgangs, der zuerst scheiterte, auch nach mehreren gescheiterten Reparaturversuchen. Deren eigene
  Kopien enthalten vielleicht schon eine Mischung.
- Vor jeder Verwendung wird `sicher/` gegen `kopie.json` geprüft. Fehlt etwas oder ist es verändert, wird abgelehnt. Sonst gälte Verschwundenes als nie vorhanden.
- Nach einer Reparatur bleibt die geschützte Kopie immer liegen, bis der Benutzer den Eintrag löscht. Ein Vergleich mit dem Aktiven genügt nicht: Schon einen
  Augenblick später kann ein Programm etwas geändert haben.
- Eine Reparatur geht nie von selbst wieder vorwärts. Der sofortige zweite Versuch gehört nur zum ersten Austausch.
- Die Anmeldung kommt trotzdem. Restwell zeigt es dauerhaft an und bietet einen neuen Versuch und den Zustand aus `sicher/` an, mit Rückfrage.
- Gesichert wird weiter. Diese Stände bekommen das vorhandene Kennzeichen `unvollstaendig` und dazu `zurueckdrehen-unfertig` als
  Grund im Archiv selbst. Sie werden nicht als neuester Stand vorgeschlagen, Bericht und Wiederherstellung nennen den Grund.
- Dasselbe gilt schon vorher: Die Datei `unfertig` liegt da, bevor die erste Datei den Platz wechselt, und bis das Ergebnis verbucht ist. Bricht der
  Austausch dazwischen ab, bittet Restwell um einen Neustart.
- Solange die Reparatur oder der Neustart aussteht, löscht Restwell in keinem Archiv alte Stände (`loeschen_erlaubt`). Der letzte reguläre Stand kann also auch durch sein
  Alter nicht verschwinden.
- **Der Systemteil** wird zu einer anderen Zeit eingesammelt als gesichert. Deshalb trägt jede Sammlung ihren eigenen Zeitpunkt und den Vermerk
  `unvollstaendig`, wenn beim Einsammeln etwas offen war. Er zählt beim Sichern, auch wenn die Reparatur inzwischen gelang. Danach wird neu
  eingesammelt. Eine Sammlung wird immer als ganzer Ordner in einem Schritt ausgetauscht (`sammeln.sh`).
- Beim Zurückdrehen gehen vollständige Systemteile vor. Gibt es nur einen unvollständigen, fragt Restwell eigens danach.
- Lässt sich der Zugriffsschutz von SELinux nach dem Austausch nicht überall setzen, bleibt der Austausch gültig, aber die Anzeige sagt es.

## 4. Reihenfolge
Zwei Ebenen: Jeder **Wechsel** bekommt eine fortlaufende, dauerhaft gespeicherte Nummer. Ein **Schritt** ist ein Zurückdrehen. Rückgängig und Wiederanwenden
sind neue Wechsel, aber kein neuer Schritt, sie ändern nur dessen Lage. Uhrzeiten dienen nur der Anzeige.

Lagen eines Schritts: angewendet, rückgängig, verfallen (nur noch herausholen), Reparatur. Es zählen immer nur Schritte mit gemeinsamen Pfaden:
- **Rückgängig** geht, wenn kein späterer Schritt angewendet ist.
- **Wiederanwenden** geht, wenn kein früherer Schritt rückgängig ist.
- **Neu zurückdrehen** lässt alle rückgängig gemachten Schritte verfallen, auch die, die auf ihnen aufbauen.
- **Maßgeblich** für den nächsten Wechsel eines Schritts ist `sicher/` seines letzten Wechsels, nie das eines älteren. Hat der Benutzer nach dem
  Rückgängigmachen etwas geändert und wendet wieder an, führt das nächste Rückgängig zu seinen Änderungen. Ältere Zustände bleiben zum Herausholen.
- Ein zurückgenommener Austausch zählt, als hätte es ihn nicht gegeben. „Reparatur“ sperrt alles andere, auch neues Zurückdrehen.
- **Gelöscht** werden nur die Daten, die Lage bleibt als Vermerk. Ein gelöschter angewendeter Schritt sperrt frühere, sie lassen sich nur noch
  herausholen. Auf einem gelöschten, rückgängig gemachten Schritt aufbauende verfallen. Davor wird gewarnt.

Beispiel: Schritt 1 betrifft Firefox und Thunderbird, Schritt 2 nur Firefox, Schritt 3 nur Thunderbird.

| Wechsel | Aktion | Lage 1 | Lage 2 | Lage 3 | danach möglich |
|---|---|---|---|---|---|
| 1 | Schritt 1 | angewendet | | | 1 rückgängig |
| 2 | Schritt 2 | angewendet | angewendet | | 2 rückgängig. 1 nicht, 2 ist später |
| 3 | Schritt 3 | angewendet | angewendet | angewendet | 2 oder 3 rückgängig |
| 4 | 2 rückgängig | angewendet | rückgängig | angewendet | 2 wieder anwenden, 3 rückgängig |
| 5 | 3 rückgängig | angewendet | rückgängig | rückgängig | 1 rückgängig, 2 oder 3 wieder anwenden |
| 6 | 1 rückgängig | rückgängig | rückgängig | rückgängig | nur 1 wieder anwenden |
| 7 | 1 wieder anwenden | angewendet | rückgängig | rückgängig | wie nach Wechsel 5 |
| 8 | Schritt 4, nur Firefox | angewendet | verfallen | rückgängig | 4 rückgängig, 3 wieder anwenden |

Diese Regeln stehen in `schritte.py`, geprüft mit allen Abfolgen bis zu einer festen Länge.

## 5. Hardlinks und Verbleib der Originale
Maßgeblich ist immer `sicher/`. Die Verbindung nach außen ist eine Verbesserung und nie Voraussetzung. Rückgängig muss auch ohne sie vollständig gelingen.

| Lage beim Rückgängigmachen | Verhalten |
|---|---|
| alle Namen in der Auswahl | Inhalt und Verbindung wiederherstellen |
| ein Name außerhalb, Original gleicht `sicher/` vollständig | zweite Ausbaustufe: im Ziel statt der Kopie einen weiteren Hardlink auf das Original anlegen. Die Verbindung ist damit zurück, ohne Suche nach dem anderen Namen |
| ein Name außerhalb, Original geändert oder unklar | Kopie einsetzen, getrennt lassen, betroffene Dateien nennen |

**Erste Ausbaustufe:** Es wird immer die unabhängige Kopie eingesetzt, und Restwell nennt die getrennten Dateien. Die Wiederverbindung kommt erst, wenn der
Austausch selbst fertig und geprüft ist. Sie entnimmt dem früheren Eintrag nichts, steht vorher im Protokoll und ist jederzeit abbrechbar. Im Zweifel
bleibt es bei der Kopie.

Mehrere Namen derselben Datei werden nur gemeinsam behandelt. `sicher/` bleibt in jedem Fall liegen. Die Datei außerhalb wird nie angefasst. Vor dem Zurückdrehen
wird gewarnt, auch bei WLAN, VPN und Druckern: trennen oder abbrechen.

**Verbleib:** Ein Original und jedes Ziel, das auch nur kurz aktiv gewesen sein kann (Datei `eingesetzt`), bleiben liegen, bis der Benutzer den Eintrag löscht.
Wird ein gescheiterter Versuch verworfen oder durch einen neuen Auftrag ersetzt, kommt er vorher als Ganzes sichtbar in die Ablage. Nur ein Versuch, von dem
gar nichts aktiv war, verschwindet beim Verwerfen. Beim Herausholen liegt Geändertes getrennt unter „Später geändert“ und das Ziel eines gescheiterten Versuchs unter
„Nicht übernommen“, denn im Archiv kann es längst gelöscht sein. Beides nennt auch die Warnung vor dem Löschen. Verglichen wird immer mit `sicher/`.

Bis zu einem Zwischenstand von Testversion 33 räumte ein späterer Neustart Unverändertes weg. Das war nicht sicher: Entsteht ein zweiter Name außerhalb (Hardlink), während
das Ziel aktiv ist, überlebt er den Neustart. Ein Programm kann die Datei darüber wieder öffnen und den Namen löschen. Dann sieht niemand mehr, dass noch hineingeschrieben wird.

**Noch ein Versuch mit demselben Ziel:** Vielleicht hat ein Programm noch einen Ordner davon offen. „Heutig behalten“ wird deshalb abseits kopiert, das Alte kommt nach `zusatz/`,
und das Neue wird nur an einen freien Platz gesetzt. Liegt dort inzwischen etwas, wird abgelehnt und nichts gelöscht.

Löscht der Benutzer einen Eintrag, nennt die Warnung alle Dateien, deren Inhalt es vielleicht nur noch dort gibt. Grenze: Schreibt in genau diesem Augenblick noch ein
Programm in eine davon, geht das Geschriebene mit verloren.

**Vergleiche:** Für die Anzeige von Änderungen genügen Größe, Zeiten und Inode. Weicht die ctime ab oder ist sie noch sehr frisch, wird ganz verglichen. Löschen
und Wiederverbinden verlangen immer den vollständigen Vergleich nach Abschnitt 7. Ändert sich dabei etwas, gilt das Ergebnis als unklar.

## 6. Was abgelehnt wird
Jede Ablehnung nennt die Datei, den Grund und was man tun kann. Geprüft wird beim Vormerken, beim Neustart und noch einmal bei jedem Öffnen, Kopieren und Löschen.
- Eingehängte Laufwerke, Ordner und einzelne Dateien im betroffenen Bereich, auch Bind-Mounts auf demselben Dateisystem, und Unterlaufwerke von Btrfs.
  Erkannt an der Mount-Kennung und am Gerät (`statx`). Kann der Kernel sie nicht nennen, wird abgelehnt.
- Was sich nicht lesen lässt, gegen Änderung gesperrte Dateien (`chattr +i`) und Dateien anderer Eigentümer im Home, wie sie nach `sudo` entstehen
- Symlinks auf dem Weg zum Ziel. Symlinks in der Auswahl werden als solche gesichert, ihnen wird nie gefolgt.
- Zu wenig Platz. Die Schätzung ist vorsichtig. Verbindlich ist: Kein Austausch beginnt, bevor `sicher/` ganz geschrieben, geprüft und dauerhaft gespeichert ist.

## 7. Was „genau wie gesichert“ umfasst
Inhalt, Rechte, Eigentümer und Gruppe, Änderungszeit, Symlinks, interne Hardlinks, ACLs (zusätzliche Zugriffsrechte) und Attribute `user.*`, auch bei
Ordnern. Nicht dabei: Sockets und Pipes. SELinux-Kennzeichen setzt das System neu. Lässt sich etwas davon nicht herstellen, sagt Restwell es vorher.

Aus dem Archiv kommt das Home über `restic restore`, denn `restic dump` trennt Hardlinks. Die anschließende Übergabe mit `tar` braucht `--acls --xattrs`. Beides
wird mit allen unterstützten Versionen von restic geprüft.

**XFS** setzt beim Tauschen zweier Ordner deren Änderungszeit neu, aber nur, wenn sie in verschiedenen Ordnern liegen (in einer VM nachgemessen). Der Austausch stellt sie danach auf beiden Seiten wieder her,
sonst sähe jeder Ordner aus, als hätte ein Programm dazwischengeschrieben. Das geschieht nur, wo ein Versuch in der Ablage diese Eigenheit zeigt, und nur, wenn die
Zeit unmittelbar vor dem Tauschen noch stimmte. Die angeglichene Zeit begründet nie, dass zwei Zustände gleich sind: Inhalt, Rechte und Attribute werden immer
verglichen. Grenze: Setzt ein Programm auf XFS in diesen Sekunden nur die Zeit eines ausgewählten Ordners, geht alles zurück, der Ordner behält aber die Zeit von vorher.

## 8. Ablage, Schutz und Entfernen
- `tar` entpackt in einem eigenen Ordner neben den Einträgen, dessen Elternordner nur root öffnen kann. Der geschützte Prozess prüft und verzeichnet das
  Ergebnis und übernimmt es, beim Neustart wird es noch einmal verglichen. In den Einträgen selbst laufen keine fremden Programme.
- `restorecon` bearbeitet nur die aktiven Pfade, nach dem Austausch. Es ändert die ctime. Als unverändert gilt danach nur, was unmittelbar davor samt ctime noch
  genau das Ziel war. Grenze: Ändert ein Programm eine Datei, während `restorecon` läuft, und stellt Größe und Zeit wieder her, fällt das bei der Anzeige von
  Änderungen nicht auf. Gelöscht wird deshalb nichts, der nächste Wechsel hebt wie immer alles auf.
- Der Systemteil liegt in `/etc/sicherung-ablage`, samt Verzeichnis aller Einträge. Eine Neuinstallation findet sie so wieder. `sammeln.sh` muss den Ordner
  schon vorher auslassen, sonst kämen alte WLAN-Passwörter in jede Sicherung.
- Beim Entfernen von Restwell bleibt die Ablage, außer der Benutzer bestätigt das Löschen gesondert. Das restic-Passwort genügt nicht.
- Scheitert das Löschen eines Eintrags, bleibt er sichtbar als „nicht vollständig gelöscht“, mit Grund und neuem Versuch. Andere sind nicht blockiert.
- Angaben zum Inhalt darf nur der Benutzer selbst lesen, nicht seine Gruppe.
- Vom Systemteil kopiert Herausholen nichts ins Home, darin können WLAN-Passwörter stehen. Lässt sich so ein Eintrag nicht mehr anwenden, nennt Restwell den Ort.
- **Einträge aus Testversion 31** gelten als ungeprüft. Herausholen geht. Rückgängig geht nur über den neuen Ablauf, mit dem Hinweis, dass Restwell nicht
  bestätigen kann, ob der alte Zustand unverändert ist. Blieb der alte Austausch oder sein Rückgängigmachen mittendrin stehen, ist nicht sicher, was gerade
  aktiv ist. Dann gibt es nur Herausholen, mit beiden Fassungen in getrennten Ordnern, und eine deutliche Meldung.
  Schon bevor die Übernahme beginnt, löscht der Dienst nichts (`zurueck-stand.json` liegt noch da). Bricht sie ab, versucht es der nächste Start noch einmal.
  Fehlt ein Ordner von damals, beweist der Rest nichts: Es bleibt unklar, Restwell nennt den fehlenden Ort und sieht bei jedem Start wieder nach. Bestätigen gilt nur für das, was schon angezeigt wurde.
  Die Datei `unklar` sperrt Löschen und kennzeichnet neue Sicherungen wie bei einer Reparatur, bis der Benutzer ausdrücklich bestätigt, dass alles in Ordnung ist.

## 9. Archiv
- Der Dienst vermerkt zu jedem Stand die wirklich benutzten Ausschlusslisten. Ohne Vermerk gelten sie als unbekannt.
- Beim Systemarchiv muss der vollständige Archivabschluss da sein, sonst wird abgelehnt.

## 10. Tests
Zu jedem Fund aus den Reviews gibt es einen Test, der ohne die Korrektur scheitert. Dazu feste Gruppen: Abbruch an jeder schreibenden Stelle, Schreibfehler
und volle Platte, gleichzeitige Änderungen, offene Dateien, Hardlinks, Symlinks und Bind-Mounts, alle Abfolgen aus Abschnitt 4, Rechte und Attribute,
beschädigte Archive, verstellte Uhr, Entfernen und Neuinstallation, Dateisysteme ext4, Btrfs und XFS.

**Garantien:** Einzelfälle finden nur bekannte Fehler. `tests/zurueckdrehen.py garantien` spielt deshalb zufällige Abfolgen durch: arbeiten, zurückdrehen, rückgängig
machen, reparieren, verwerfen, löschen. Dazu kommen Aufgaben, die scheitern, Stromausfälle bei jedem Schreiben, Umbenennen und Löschen, gezielt auch beim Verbuchen, beim
Aufräumen und bei Befehlen des Benutzers, und Programme, die Dateien anlegen oder über lange geöffnete Dateien weiterschreiben. Nach **jedem** Vorgang muss gelten:
1. Jede offene Reparatur ist erreichbar und ausführbar. Ohne weitere Störung kommt am Ende alles in Ordnung.
2. Was Restwell meldet, gilt wirklich: jede Datei an ihrem Pfad, mit Inhalt, Rechten, Zeit, Verknüpfungen und gemeinsamen Namen. Zu jedem Auftrag sind nur bestimmte Meldungen erlaubt.
3. Jede zugesagte Kopie ist vollständig, liegt beim richtigen Eintrag und kommt beim Herausholen genau so in einem Ordner heraus. Jede Fassung, die ein Programm schrieb, bleibt auffindbar.
4. Nichts wird gelöscht, solange es noch jemand offen hat, und nichts Zugesagtes ohne den Benutzer. Vor Einmaligem muss gewarnt werden, keine Warnung ist ein Fehler.
5. Ist etwas offen oder unklar, löscht der Dienst keine alten Stände und nennt neue unvollständig. Gefragt werden die echten Funktionen aus `dienst.sh`.

Was gelten muss, weiß der Test nur aus dem, was er selbst hingelegt, geschrieben und vor jedem Start gesehen hat, nie aus der Ablage. Wo jemand gleichzeitig schrieb, zählt an
genau diesem Pfad auch dessen Fassung, überall sonst nur das Erwartete. `tests/staende.sh austausch` prüft mit echtem restic an echten Zuständen der Ablage, dass kein
alter Stand gelöscht, der neue gekennzeichnet und nicht vorgeschlagen wird.

Grenzen: Der Test hat keine echten Prozesse nebeneinander, Programme kommen nur an festen Stellen dazwischen. Ein Stromausfall ist ein Abbruch, verlorene Schreibpuffer
bildet er nicht nach. Zeiten und SELinux prüft `tests/austausch.py`, echte Abstürze die VMs.

Geprüft wird immer auch die Ablage: Jeder erhaltenswerte Inhalt ist noch da und richtig zugeordnet. Danach VMs mit allen sechs Distributionen,
Neustart und Stromausfall. Vor der Funktion stehen zwei getrennte Hinweise: `EXPERIMENTELL` entfällt, wenn
genug Erfahrung da ist. `ABBILD` (nur mit einem Systemabbild benutzen) bleibt für immer, denn Wechselwirkungen mit anderen Programmen kann kein Test ausschließen.

## 11. Bewusst weggelassen
- „Weitere Hardlinks suchen“ und das Mitauswählen anderer Programme, vorgemerkt in `offen.md`
- Zusammenführen späterer Änderungen, Bereinigen zweifelhafter Originale, genaue Vorhersage des Platzes
- Anhalten fremder Systemdienste

## 12. Wann nachgefragt wird
Welche Dateien zu einem Programm gehören, erkennt Restwell am Namen, dazu kommt eine kurze Liste bekannter Ausnahmen (`GEHOERT_ZU`, zum Beispiel `katevirc` zu Kate).
Für alle Programme kann das nicht stimmen. Deshalb steht der Hinweis darauf über jeder Auswahl.

Einstellungen eines Programms, die es damals noch nicht gab, kommen wie bei den festen Gruppen in die Ablage. Liegen auch Daten darin und ist „mit Daten“ nicht
gewählt, bleiben sie. Restwell nennt sie vorher, und der Vorgang gilt als gemischt.

Bei einem konkreten Anlass: Die Datei steht auf der Ausschluss- oder Containerliste von damals, der Stand ist unvollständig, die Listen von damals
sind unbekannt, oder der Ordner war im Stand leer (vielleicht ein eingehängtes Laufwerk). Sonst gilt die
Datei als später dazugekommen. Ein Irrtum bleibt möglich, verloren geht dabei nichts.

Bekannt sind die Listen nur, wenn der Dienst sie beim Sichern zu genau diesem Stand vermerkt hat (`/var/lib/sicherung/status/listen/KENNUNG`,
KENNUNG ist die beim Anlegen, später `original`). Die Kopie im Systemteil beweist nichts, sie kann älter oder neuer sein. Unbekannt sind sie
deshalb bei Ständen von vor Testversion 32, von anderen Rechnern und nach einer Neuinstallation. Die Vermerke bleiben drei Jahre.

Zwischenspeicher lösen keine Frage und keine Warnung aus, wenn sie sicher welche sind: mit `CACHEDIR.TAG` gekennzeichnet, von Flatpak oder Snap
festgelegt oder die von Chromium und seinen Verwandten. Der Name „Cache“ allein genügt nicht. In die Ablage kommen auch sie.

## 13. Verknüpfungen (Symlinks)
- Sie sind eigene Dateien und erweitern nie, was geändert wird. Alles, was im Home oder in der Ablage liest, kopiert, löscht oder umbenennt, geht
  über `dateien.py`. Sie öffnen jeden Ordner einzeln, ohne einer Verknüpfung zu folgen.
- Führt ein übergeordneter Ordner woandershin, wird abgelehnt. Wechselt etwas seine Art, wird es als Ganzes behandelt, nie sein früherer Inhalt.
- Ist in einem der Ordner ein anderes Laufwerk eingehängt, wird abgelehnt. Es käme sonst mit in die Ablage.
