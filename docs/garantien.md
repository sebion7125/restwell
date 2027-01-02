# Garantien

Was Restwell überall einhalten muss. Ein Fehler ist meistens ein Verstoß gegen eine davon. Wer eine Stelle ändert, prüft sie gegen alle sechs, und wer einen Fehler findet, sucht
dieselbe Art an allen anderen Stellen.

| | Garantie | Wo sie steckt | Tests |
|---|---|---|---|
| G1 | **Vollständigkeit.** Eine gescheiterte, halbe oder nicht prüfbare Antwort gilt nie als leer, gut oder vollständig. Erst kommt der Rückgabewert, dann zählt die Ausgabe. Listen, von denen etwas abhängt, werden ganz gelesen, bevor die Schleife beginnt | [aufrufe.md](aufrufe.md), `tests/stellen.txt` | `stellen.py`, `abfragen.sh` |
| G2 | **Austausch.** Ein Abbruch hinterlässt ganz das Alte, ganz das Neue oder etwas klar Gekennzeichnetes, das sich reparieren lässt, auch wenn die Reparatur selbst scheitert | `einrichten.sh`, `abschliessen.sh`, `sammeln.sh`, `austausch.py`, `rechner.py` | `einrichten.sh`, `staende.sh`, `austausch.py`, `vm/update-abbruch.sh` |
| G3 | **Dauerhaftigkeit.** Ein Schutzvermerk verschwindet erst, wenn das, was er schützt, nachweislich fertig und gespeichert ist | `unfertig` mit Prüfsummen, `ablegen`, `merk_erledigt` | `einrichten.sh gleichzeitig`, `staende.sh` |
| G4 | **Aufbewahrung.** Gelöscht wird nur, wenn jede nötige Prüfung gelungen ist und zu genau diesem Archiv gehört. Kein Vorgang erledigt den offenen Vermerk eines anderen | `loeschen_erlaubt`, `archiv_erkennen`, `fremde_vermerke` | `staende.sh wechsel` |
| G5 | **Gleichzeitigkeit.** Alles, was mehrere ändern, hat eine Sperre, von vor dem Nachsehen bis nach dem Handeln. Wer sie nicht bekommt, fängt nicht an. Programme, die länger laufen können, erben sie nicht | [schnittstellen.md](schnittstellen.md) | `einrichten.sh gleichzeitig`, `staende.sh wechsel` |
| G6 | **Ehrliche Meldung.** Gelungen, teilweise gelungen, gescheitert und nicht feststellbar sind vier verschiedene Meldungen. Gesagt wird nie mehr, als feststeht | `abschluss`, `erinnern`, Oberfläche | `staende.sh`, `oberflaeche.py` |

Mehrere Sperren nimmt ein Auftrag immer in dieser Reihenfolge: Umschalten (`/run/restwell-umschalten`), dann die des Ziels (`sperre`, `sperre-cloud`), dann die der Prüfung
(`pruefung-sperre`), zuletzt kurz die der Merkdateien (`merk_allein`).

## Was vor einer Veröffentlichung behoben sein muss
| Stufe | Bedeutung | Folge |
|---|---|---|
| P0 | Daten können unmittelbar verloren gehen | keine Veröffentlichung, und wenn es schon veröffentlicht ist, sofort beheben |
| P1 | eine der Garantien ist verletzt | vor der Veröffentlichung beheben |
| P2 | begrenztes Risiko oder Schwäche | abwägen, sonst nächste Testversion und bis dahin in [offen.md](offen.md) |
| P3 | Wartbarkeit, Komfort | planen |

Nach einer Korrektur wird die Korrektur mit ihren Auswirkungen geprüft und nicht jedes Mal das ganze Programm von vorn. Fehlerfrei ist kein erreichbares Ziel, eingehaltene Garantien schon.

## Bekannte Lücken
- G4: Vor dem Löschen liest Restwell die Liste der Stände ohne Zwischenspeicher direkt aus dem Archiv, denn aus dem Zwischenspeicher nennt restic auch beschädigte ohne Fehler. War sie auch
  nur einmal nicht ganz zu lesen, löscht dieser Lauf in diesem Archiv nichts mehr (`loeschliste`). Schäden an den
  Dateien selbst findet erst eine Prüfung
- G5: Ändert jemand `sicherung.conf` mit einem Editor in dem winzigen Augenblick zwischen dem letzten Vergleich und dem Umbenennen, geht das verloren. Die eigenen Programme kann das nicht
  treffen, sie warten auf die Sperre
- G1: `tests/stellen.txt` erfasst Sperren, Zustandsabfragen und Schleifen über Dateien und Befehle. Die übrigen Aufrufe sind nicht vollständig bewertet, siehe [aufrufe.md](aufrufe.md)
- G4: Ein Upload, der noch mit Testversion 37 oder früher begann, räumt an seinem Ende nach den alten Regeln auf, wenn das für die Cloud eingeschaltet ist. Was Restwell inzwischen über einen zweiten
  Weg zum selben Archiv festgestellt hat, sieht er nicht
- G2 und G3 beim Zurückholen des ganzen Rechners (`rechner.py`): Verlorener Schutz des Archivs mittendrin und ein Schreibfehler ganz am Ende, siehe [offen.md](offen.md)
