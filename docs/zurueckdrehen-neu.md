# Einstellungen zurückdrehen: Konzept für den Umbau

Zweite Fassung nach zwei Reviews, noch kein Code. In der veröffentlichten Testversion 32 ist die Funktion gesperrt. Dieses Dokument ersetzt nach
der Freigabe `zurueckdrehen.md` samt dem bisherigen Aufbau der Ablage (`alt/`, `neu/`, `fest/`, `geteilt/`, `spaeter/`).

## 1. Grundsätze
1. **Genau wie gesichert.** Nach dem Zurückdrehen gilt der Stand von damals, nie eine stille Mischung. Fehlt etwas, das vielleicht nur nicht
   gesichert war, entscheidet der Benutzer: genau wie gesichert, auf dem heutigen Stand behalten oder abbrechen.
2. **Immer umkehrbar.** Kein erfolgreicher, gescheiterter oder unterbrochener Vorgang vernichtet die einzige Kopie von Daten.
3. **Datenerhalt vor Inhaltsgleichheit vor Verknüpfungstreue.**
4. **Außerhalb der Auswahl wird nie etwas verändert**, besonders keine Dokumente.
5. **Im Zweifel ablehnen und verständlich erklären**, statt jeden Sonderfall zu unterstützen.
6. **Was einmal aktiv war, wird aufbewahrt.** Von selbst gelöscht werden nur überzählige Daten nach den Regeln in Abschnitt 5.
7. Vor jedem Wechsel: Warnung, geänderte Dateien mit Namen und das Angebot einer Sicherung, auch wenn keine Änderung gefunden wurde.
8. **Restwell verspricht nur, was es geprüft hat.** Eine Abweichung wird genannt, nicht verschwiegen.

## 2. Was ein Eintrag der Ablage enthält

| Teil | Inhalt | Regel |
|---|---|---|
| `sicher/` | unabhängige Kopie des Zustands vor dem Wechsel | maßgeblich für Rückgängig und Herausholen. Bis zum Beginn des Austauschs vorläufig, danach unveränderlich. Wird nur kopiert, nie verschoben |
| `tausch/` | vor dem Austausch das Ziel, danach das Original | die jeweils andere Seite. Maßgeblich für die Rückabwicklung |
| `zusatz/` | was weder Ziel noch Original ist | zum Beispiel währenddessen Entstandenes. Löscht nur der Benutzer |
| Verzeichnisse | Angaben zu jeder Datei in `sicher/` und im Ziel | Grundlage jedes Vergleichs |

Zwischen `sicher/`, `tausch/` und den aktiven Dateien gibt es keine Hardlinks. Einzige Ausnahme ist die Wiederverbindung in Abschnitt 5. Verbindungen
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

- **Schritt 2** hat eine Zeitgrenze (Vorschlag: zwei Minuten, mit Anzeige). Reicht sie nicht, wird abgelehnt, ohne etwas zu ändern. „Heutig behalten“ heißt:
  der Zustand beim Neustart. Wurde so eine Datei inzwischen gelöscht, verschwindet sie auch aus dem Ziel. Ändert sich etwas während des Kopierens,
  wird es wiederholt, danach abgelehnt.
- **Schritt 4** kennt je Pfad nur vorher und nachher. Gibt es beide Seiten, tauscht `renameat2` sie mit `RENAME_EXCHANGE`. Gibt es nur eine, wechselt
  sie mit `RENAME_NOREPLACE` die Seite. Überschrieben wird nie. Ob das Dateisystem beides kann, zeigt ein Versuch beim Vormerken in der Ablage.
- **Schritt 5:** Weicht das Original schon jetzt von `sicher/` ab, hat ein Dienst dazwischen geschrieben. Dann geht alles zurück, und der nächste
  Start versucht es noch einmal, höchstens dreimal. Danach lehnt Restwell ab und nennt die Datei. So bleibt die Zusage „genau wie vorher“ ehrlich.
- **Zeitpunkt:** Der Austausch läuft vor der Anmeldung und damit auch vor den Diensten des Benutzers. Fremde Systemdienste hält Restwell nicht an.
  Bei Programmen, die zu diesem Zeitpunkt nicht laufen, passen auch zusammengehörige Dateien von Datenbanken zusammen.

### Protokoll und Zustände
Ein gemeinsames Protokoll für Home und Systemteil gehört root und trifft eine gemeinsame Entscheidung. Es gibt vier Zustände: **vorbereitet**, **läuft** (vorwärts oder
zurück), **fertig** (gelungen oder zurückgenommen) und **Reparatur erforderlich**. „Fertig“ gilt erst, wenn beide Teile fertig sind.

- Vor dem ersten Austausch steht dauerhaft im Protokoll: je Pfad, ob es ihn vorher gab, ob das Ziel ihn enthält, und die Identität beider Seiten (Gerät und Inode).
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

Was dabei aus dem aktiven Bereich kommt und vom Verzeichnis des Ziels abweicht, wandert nach `zusatz/`.

### Reparatur erforderlich
- Alle Daten bleiben. Schritte an denselben Pfaden sind gesperrt, ältere wie neuere. Herausholen geht weiter.
- Die Anmeldung kommt trotzdem. Restwell zeigt es dauerhaft an und bietet einen neuen Versuch und den Zustand aus `sicher/` an, mit Rückfrage.
- Gesichert wird weiter. Diese Stände bekommen das vorhandene Kennzeichen `unvollstaendig`. Sie werden damit nicht als neuester Stand vorgeschlagen und
  verdrängen beim Aufräumen keinen regulären. Bericht und Wiederherstellung nennen den Grund. Zu prüfen: ob der Trojaner-Alarm richtig reagiert.

## 4. Reihenfolge
Zwei Ebenen: Jeder **Wechsel** bekommt eine fortlaufende, dauerhaft gespeicherte Nummer. Ein **Schritt** ist ein Zurückdrehen. Rückgängig und Wiederanwenden
sind neue Wechsel, aber kein neuer Schritt, sie ändern nur dessen Lage. Uhrzeiten dienen nur der Anzeige.

Lagen eines Schritts: angewendet, rückgängig, verfallen (nur noch herausholen), Reparatur. Es zählen immer nur Schritte mit gemeinsamen Pfaden:
- **Rückgängig** geht, wenn kein späterer Schritt angewendet ist.
- **Wiederanwenden** geht, wenn kein früherer Schritt rückgängig ist.
- **Neu zurückdrehen** lässt alle rückgängig gemachten Schritte verfallen, auch die, die auf ihnen aufbauen.
- Ein zurückgenommener Austausch zählt, als hätte es ihn nicht gegeben. „Reparatur“ sperrt alle anderen.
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

Diese Regeln werden ein eigener, kleiner Programmteil ohne Dateizugriffe, geprüft mit allen Abfolgen bis zu einer festen Länge.

## 5. Hardlinks und Verbleib der Originale
Maßgeblich ist immer `sicher/`. Die Verbindung nach außen ist eine Verbesserung und nie Voraussetzung. Rückgängig muss auch ohne sie vollständig gelingen.

| Lage beim Rückgängigmachen | Verhalten |
|---|---|
| alle Namen in der Auswahl | Inhalt und Verbindung wiederherstellen |
| ein Name außerhalb, Original gleicht `sicher/` vollständig | vor dem Austausch im Ziel die Kopie durch das Original ersetzen. Die Verbindung ist damit zurück, ohne Suche nach dem anderen Namen |
| ein Name außerhalb, Original geändert oder unklar | Kopie einsetzen, getrennt lassen, betroffene Dateien nennen |

Mehrere Namen derselben Datei werden nur gemeinsam behandelt. `sicher/` bleibt in jedem Fall liegen. Die Datei außerhalb wird nie angefasst. Vor dem Zurückdrehen
wird gewarnt, auch bei WLAN, VPN und Druckern: trennen oder abbrechen.

| Original in `tausch/` | Verbleib |
|---|---|
| unverändert, nie nach außen verbunden | wird nach einem späteren Neustart gelöscht, erkannt an der Boot-Kennung des Kernels, nicht an der Uhr. Unmittelbar vorher ein vollständiger, stabiler Vergleich mit `sicher/` |
| nach außen verbunden, jetzt oder früher | bleibt, solange der Eintrag in der Ablage liegt |
| geändert oder unklar | bleibt, bis der Benutzer den Eintrag löscht. Beim Herausholen liegt es getrennt unter „Später geändert“ |

Nach dem Neustart kann niemand mehr eine alte Datei offen haben, und in die Ablage kommt kein Programm. Nur deshalb ist das Löschen im ersten Fall
sicher. Löscht der Benutzer einen Eintrag, nennt die Warnung alle Dateien, deren Inhalt es vielleicht nur noch dort gibt.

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

## 8. Ablage, Schutz und Entfernen
- `tar` entpackt in einem eigenen Ordner neben den Einträgen, dessen Elternordner nur root öffnen kann. Der geschützte Prozess prüft und verzeichnet das
  Ergebnis und übernimmt es, beim Neustart wird es noch einmal verglichen. In den Einträgen selbst laufen keine fremden Programme.
- `restorecon` bearbeitet nur die aktiven Pfade, nach dem Austausch.
- Der Systemteil liegt in `/etc/sicherung-ablage`, samt Verzeichnis aller Einträge. Eine Neuinstallation findet sie so wieder. `sammeln.sh` muss den Ordner
  schon vorher auslassen, sonst kämen alte WLAN-Passwörter in jede Sicherung.
- Beim Entfernen von Restwell bleibt die Ablage, außer der Benutzer bestätigt das Löschen gesondert. Das restic-Passwort genügt nicht.
- Scheitert das Löschen eines Eintrags, bleibt er sichtbar als „nicht vollständig gelöscht“, mit Grund und neuem Versuch. Andere sind nicht blockiert.
- Angaben zum Inhalt darf nur der Benutzer selbst lesen, nicht seine Gruppe.
- **Einträge aus Testversion 31** gelten als ungeprüft. Herausholen geht. Rückgängig geht nur über den neuen Ablauf, mit dem Hinweis, dass Restwell nicht
  bestätigen kann, ob der alte Zustand unverändert ist.

## 9. Archiv
- Der Dienst vermerkt zu jedem Stand die wirklich benutzten Ausschlusslisten. Ohne Vermerk gelten sie als unbekannt. Im Entwicklungsstand schon gebaut.
- Das gesammelte Systemarchiv bekommt Größe und Prüfsumme. Bei älteren Ständen ohne Prüfsumme muss der vollständige Archivabschluss da sein.

## 10. Tests
Zu jedem Fund aus den Reviews gibt es einen Test, der ohne die Korrektur scheitert. Dazu feste Gruppen: Abbruch an jeder schreibenden Stelle, Schreibfehler
und volle Platte, gleichzeitige Änderungen, offene Dateien, Hardlinks, Symlinks und Bind-Mounts, alle Abfolgen aus Abschnitt 4, Rechte und Attribute,
beschädigte Archive, verstellte Uhr, Entfernen und Neuinstallation, Dateisysteme ext4, Btrfs und XFS.

Geprüft wird immer auch die Ablage: Jeder erhaltenswerte Inhalt ist noch da und richtig zugeordnet. Danach VMs mit allen sechs Distributionen,
Neustart und Stromausfall. Bei der Freigabe steht vor der Funktion eine deutliche Warnung, dass sie experimentell ist.

## 11. Bewusst weggelassen
- „Weitere Hardlinks suchen“ und das Mitauswählen anderer Programme, vorgemerkt in `offen.md`
- Zusammenführen späterer Änderungen, Bereinigen zweifelhafter Originale, genaue Vorhersage des Platzes
- Anhalten fremder Systemdienste
