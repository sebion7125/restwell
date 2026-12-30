# Einstellungen zurückdrehen: Konzept für den Umbau

Entwurf zur Prüfung, noch kein Code. In der veröffentlichten Testversion 32 ist die Funktion gesperrt. Dieses Konzept ersetzt den Kern der
bisherigen Lösung (`alt/`, `neu/`, `fest/`, `geteilt/`, `spaeter/`). **Entschieden** ist mit dem Benutzer abgesprochen, **Vorschlag** soll das Review prüfen.

## 1. Grundsätze (entschieden)
1. **Genau wie gesichert.** Nach dem Zurückdrehen gilt der Stand von damals, nie eine stille Mischung. Fehlt etwas, das vielleicht nur nicht
   gesichert war, entscheidet der Benutzer.
2. **Immer umkehrbar.** Kein erfolgreicher, gescheiterter oder unterbrochener Vorgang vernichtet die einzige Kopie von Daten.
3. **Datenerhalt vor Inhaltsgleichheit vor Verknüpfungstreue.**
4. **Außerhalb der Auswahl wird nie etwas verändert**, besonders keine Dokumente.
5. **Im Zweifel ablehnen und verständlich erklären**, statt jeden Sonderfall zu unterstützen.
6. **Nichts ungefragt löschen.** Einzige Ausnahme: überzählige, nachweislich gleiche Originale (Abschnitt 4).
7. Vor jedem Wechsel: Warnung, betroffene Dateien mit Namen, Angebot einer Sicherung, auch wenn keine Änderung gefunden wurde.

## 2. Der Kern: eine geschützte Kopie
Bisher wurde das Original in die Ablage verschoben. Wer noch einen zweiten Namen (Hardlink) oder die Datei offen hatte, konnte es dort ändern.

Neu hat jeder Eintrag der Ablage drei Teile:

| Teil | Inhalt | Regel |
|---|---|---|
| `sicher/` | unabhängige Kopie des Zustands vor dem Wechsel | allein maßgeblich für Rückgängig und Herausholen. Wird nur kopiert, nie verschoben oder geändert |
| `original/` | die ursprünglichen Dateien selbst | nur für Hardlinks nach außen und spätere Änderungen |
| `ziel/` | was als Nächstes gelten soll | nur zwischen Vormerken und Austausch |

Verbindungen innerhalb der Auswahl bleiben in `sicher/` erhalten, gruppiert nach Gerät und Inode. Nach außen ist `sicher/` nie verbunden. Kopien
ohne zusätzlichen Platz (Reflinks) werden genutzt, wo das Dateisystem sie kann.

## 3. Ablauf (Vorschlag)
Zurückdrehen und Rückgängig sind derselbe Vorgang. Nur `ziel/` kommt einmal aus dem Archiv, einmal als Kopie aus `sicher/` eines Eintrags.

1. **Vormerken**, im laufenden Betrieb, mit Linux-Passwort:
   - Pfade, Einhängungen, Rechte und Platz prüfen. Der Platz für `ziel/`, `sicher/` und eine Reserve muss da sein, sonst Ablehnung.
   - `ziel/` füllen und prüfen, den heutigen Zustand nach `sicher/` kopieren und verzeichnen.
2. **Beim Neustart, vor der Anmeldung:**
   - Alles noch einmal prüfen. Was sich seit dem Vormerken geändert hat, in `sicher/` erneuern. Ist das für die Zeitgrenze zu viel,
     ablehnen, ohne etwas zu ändern. Ändert sich eine Datei während des Kopierens, wiederholen, danach ablehnen.
   - Erst wenn `sicher/` vollständig auf der Platte ist, beginnt der Austausch: heutige Dateien nach `original/`, `ziel/` an ihren Platz.
     Nur Umbenennen, nie überschreiben.
3. **Danach** `original/` mit `sicher/` vergleichen und das Ergebnis festhalten.

**Zustände:** vorbereitet, läuft, fertig, Reparatur erforderlich. Ein Protokoll hält fest, was wohin gehört. Beim Fortsetzen zählt es zusammen mit der
tatsächlichen Lage der Dateien. Jeder Schritt ist wiederholbar. Passt beides nicht zusammen: Reparatur erforderlich.

**Scheitert etwas**, geht alles zurück. Auch dabei ist `sicher/` maßgeblich, mit denselben Regeln wie beim Rückgängigmachen.

**Reparatur erforderlich:** Alle Daten bleiben. Einträge an denselben Pfaden sind gesperrt, ältere wie neuere. Herausholen geht weiter. Die Anmeldung
kommt trotzdem. Restwell zeigt es dauerhaft an und bietet einen neuen Versuch an.

## 4. Hardlinks und Originale (entschieden)
Beim Rückgängigmachen:

| Lage | Verhalten |
|---|---|
| alle Namen in der Auswahl | Inhalt und Verbindung wiederherstellen |
| ein Name außerhalb, Original gleicht `sicher/` | das Original wieder einsetzen. Die Verbindung ist damit von selbst zurück, ohne Suche nach dem anderen Namen |
| ein Name außerhalb, Original geändert | Kopie einsetzen, getrennt lassen, betroffene Dateien nennen |
| unklar | wie geändert, nie raten |

- Mehrere Namen derselben Datei werden nur gemeinsam behandelt.
- Die Verbindung ist eine Verbesserung, keine Voraussetzung. Rückgängig muss auch ganz ohne sie vollständig gelingen.
- `sicher/` bleibt auch, wenn das Original wieder eingesetzt ist.
- Vor dem Zurückdrehen wird gewarnt, auch bei WLAN, VPN und Druckern. Liegt der andere Name in Dokumenten: nur trennen oder abbrechen.
- Gehört er zu einem anderen Programm, kann der Benutzer dieses ausdrücklich mit auswählen, sofern es im Sicherungsstand ist. „Weitere Hardlinks
  suchen ...“ zeigt die Orte. Werden nicht alle gefunden, sagt Restwell das. Das kommt erst nach dem Umbau.

Wie lange Originale bleiben:

| Original | Verbleib |
|---|---|
| unverändert, keine Verbindung nach außen | wird nach dem nächsten erfolgreichen Neustart gelöscht. Geöffnete Dateien von vorher gibt es dann nicht mehr. Unmittelbar vorher noch einmal vergleichen |
| mit Verbindung nach außen | bleibt, solange der Eintrag in der Ablage liegt |
| verändert | löscht nur der Benutzer. Beim Herausholen liegt es getrennt unter „Später geändert“ |

## 5. Reihenfolge (Vorschlag)
- Jeder Wechsel, auch Rückgängig, bekommt eine fortlaufende, dauerhaft gespeicherte Nummer. Die Uhrzeit dient nur der Anzeige.
- Ob Einträge zusammenhängen, entscheiden die Pfade. An denselben Pfaden geht es nur rückwärts der Reihe nach.
- Wieder anwenden heißt, das Rückgängigmachen rückgängig zu machen. Das geht, bis an denselben Pfaden neu zurückgedreht wurde.
- Gelöschte Einträge bleiben als Vermerk, solange andere davon abhängen.

## 6. Was abgelehnt wird (Vorschlag)
- Eingehängte Laufwerke, Ordner oder einzelne Dateien im betroffenen Bereich, auch Bind-Mounts auf demselben Dateisystem. Erkannt an der
  Mount-Kennung des geöffneten Ordners oder der Datei (`mnt_id` in `/proc/self/fdinfo`), nicht am Gerät. Geprüft beim Vormerken, beim Austausch und beim Löschen.
- Ordner, die sich nicht lesen lassen, gegen Änderung gesperrte Dateien (`chattr +i`), Dateien anderer Eigentümer im Home
- Symlinks auf dem Weg zum Ziel. Symlinks selbst werden als solche gesichert, ihnen wird nie gefolgt.
- Dateisysteme ohne Umbenennen, das nie überschreibt (`RENAME_NOREPLACE`)

## 7. Was „genau wie gesichert“ umfasst (Vorschlag)
Inhalt, Rechte, Eigentümer und Gruppe, Änderungszeit, Symlinks, interne Hardlinks, ACLs (zusätzliche Zugriffsrechte) und Attribute `user.*`, auch bei
Ordnern. Nicht dabei: Sockets und Pipes. SELinux-Kennzeichen setzt das System neu. Lässt sich etwas davon nicht herstellen, sagt Restwell es vorher.
Der Vergleich umfasst dieselben Angaben. Was er nicht lesen kann, gilt als unklar, nie als unverändert.

## 8. Ablage, Löschen und Entfernen
- **Entschieden:** Beim Entfernen von Restwell bleibt die Ablage, außer der Benutzer bestätigt das Löschen gesondert. Das restic-Passwort genügt nicht.
- **Vorschlag:** Der Systemteil zieht aus `/etc/sicherung` nach `/etc/sicherung-ablage` um. Das Verzeichnis der Einträge liegt bei der Ablage, damit
  eine Neuinstallation sie wiederfindet.
- **Vorschlag:** Scheitert das Löschen eines Eintrags, bleibt er sichtbar als „nicht vollständig gelöscht“, mit Grund und neuem Versuch. Andere
  Einträge und neues Zurückdrehen sind davon nicht blockiert.
- **Vorschlag:** In der Ablage arbeiten nur eigene Prozesse, die ihre Rechte abgelegt haben und über `/proc` nicht einsehbar sind. `tar` und
  `restorecon` arbeiten nie darin, denn der Schutz endet beim Start eines anderen Programms. Entpackt wird im geschützten Prozess selbst.
- **Vorschlag:** Angaben zum Inhalt darf nur der Benutzer selbst lesen, nicht seine Gruppe.
- **Vorschlag:** Einträge aus Testversion 31 bleiben nutzbar: herausholen und einmal rückgängig machen.

## 9. Archiv
- Der Dienst vermerkt zu jedem Stand die wirklich benutzten Ausschlusslisten. Ohne Vermerk gelten sie als unbekannt. Im Entwicklungsstand schon gebaut.
- **Vorschlag:** Das gesammelte Systemarchiv bekommt Größe und Prüfsumme. Abgeschnittenes wird vor dem Austausch abgelehnt. Bei älteren Ständen ohne
  Prüfsumme muss der vollständige Archivabschluss da sein.

## 10. Tests
Zu jedem Fund aus den Reviews gibt es einen Test, der ohne die Korrektur scheitert. Dazu feste Gruppen: Abbruch an jeder schreibenden Stelle, Schreibfehler
und volle Platte, gleichzeitige Änderungen, offene Dateien, Hardlinks, Symlinks und Bind-Mounts, mehrmals hintereinander mit gescheiterten Schritten,
Rechte und Attribute, beschädigte Archive, verstellte Uhr, Entfernen und Neuinstallation.

Geprüft wird immer auch die Ablage: Jeder erhaltenswerte Inhalt ist noch da und richtig zugeordnet. Danach VMs mit allen sechs Distributionen,
Neustart und Stromausfall. Zur Freigabe steht vor der Funktion eine deutliche Warnung, dass sie experimentell ist.

## Fragen an das Review
1. Gibt es einen Ablauf, in dem trotz `sicher/` und `original/` die einzige Kopie eines Inhalts verloren geht?
2. Reichen vier Zustände plus Protokoll und tatsächliche Lage der Dateien?
3. Umbenennen und Hardlinks ändern selbst die ctime. Reicht es, bei abweichender ctime Inhalt und Angaben ganz zu vergleichen?
4. Dienste des Systems könnten schon vor dem Austausch in ein Home schreiben. Genügt das Aufbewahren in `original/`?
5. Die Sicherung soll auch bei „Reparatur erforderlich“ weiterlaufen. Genügt ein deutlicher Hinweis am Stand und im Bericht?
6. Was lässt sich noch weglassen, ohne einen Grundsatz aus Abschnitt 1 zu verletzen?
