# Schnittstellen, die stabil bleiben müssen

Eigene Skripte können die Sicherung mitbenutzen, zum Beispiel zum Einhängen verschlüsselter Laufwerke. **Ändert sich hier etwas,
vorher ansagen und genau beschreiben, was dort angepasst werden muss.**

| Was | Zusage |
|---|---|
| `/usr/local/sbin/sicherung-helfer` | Pfad bleibt. |
| sudo-Regel | `NOPASSWD` genau für diesen Helfer, für den Benutzer aus `BENUTZER` |
| `anmelden ORT` | Passwort über stdin, Rückgabe 3 = falsches Passwort |
| `abmelden` | hängt alle Laufwerke aus, scheitert bei laufenden Aufträgen |
| `stoppen AUFTRAG [NAME]` | beendet jeden Auftrag, auch künftige neue. Neu in Fassung 19: Eine so beendete tägliche Sicherung wird nachgeholt, sobald die Laufwerke wieder da sind (frühestens 15 min nach dem Abbruch, auch nach `systemctl stop`). Einen eigenen Dienst gibt es dafür nicht, `sicherung-cloud-takt` startet dann `sicherung-taeglich`. `stoppen taeglich endgueltig` unterbindet das |
| `/etc/sicherung/sicherung.conf` | **Kein Teil der Zusage.** Seit Fassung 19 gibt es `HOME_PFAD`, `D_PFAD`, `F_PFAD`, `H_PFAD`, `GRENZE_x` und `WEITERE_QUELLEN` nicht mehr, sie stehen in `QUELLEN`. Wer sie von außen gelesen hat, muss umstellen |
| `vorsicherung ZIEL` | Neu seit Testversion 33, nur für „Zuerst sichern“: `taeglich`, `cloud` oder `extern-NAME`, Auftrag über stdin, „weg“ davor nimmt ihn zurück. Bewirkt nur, dass die nächste Sicherung dorthin ihr Kennzeichen bekommt und der Dienst danach vermerkt, was darin steht. Höchstens zehnmal am Tag |
| `cloud-pause MINUTEN`, `cloud-weiter` | hält den Upload an, danach geht es von selbst weiter |
| `/etc/sicherung/sprache` | Kürzel der Sprache, zum Beispiel `de` oder `en`. Fehlt die Datei auf einem eingerichteten Rechner, gilt `de`. Ausgaben sind übersetzt: Wer sie auswertet, setzt `RESTWELL_SPRACHE=de` oder nimmt Rückgabewerte |
| `/etc/sicherung/laufwerke` | Felder durch `\|` getrennt, Einhängeort an zweiter Stelle |
| `VOLUMES`-Block in `~/.local/bin/mount-platten.sh` | Format nicht ändern |
| Dienstnamen | jeder laufende `sicherung-*.service` gilt als laufender Auftrag, ausgenommen `sicherung-aufgewacht` und `sicherung-cloud-takt`. Der Zeitgeber `sicherung-cloud-takt` läuft seit Fassung 19 immer, auch ohne Cloud |

**Folgen:**
- Ein neuer **Dauerdienst darf nicht `sicherung-…` heißen**. Vorbild: `datensicherung-telegram`.
- `mount-platten.sh` hat in `vc_mount` als erste Zeile `mountpoint -q "$3" && return 0`. Erhalten.
- Aufträge müssen einen Abbruch jederzeit verkraften und danach zügig enden, nicht erst nach den 5 min aus `TimeoutStopSec`.

## Verschlüsselte Laufwerke beim Anmelden einhängen
Sonderfall, der im Assistenten nicht angeboten wird. Der Code dafür bleibt vollständig erhalten.

Ein eigenes Skript `~/.local/bin/mount-platten.sh` kann VeraCrypt-Laufwerke über `sicherung-helfer anmelden ORT` ohne
sudo-Passwort einhängen. Welche Partition mit welchen Optionen, steht in `/etc/sicherung/laufwerke`
(`PARTUUID|ORT|VeraCrypt-Optionen|Dateisystem-Optionen`). Liegt das Archiv der internen Platte auf NTFS, exFAT oder FAT32,
braucht dieses Laufwerk dort `gid=` mit der Nummer der Gruppe `sicherung` und `umask=007`.

`unmount-platten.sh` benutzt `sicherung-helfer abmelden`. Läuft noch eine Sicherung, bleiben die Laufwerke eingehängt.

`install.sh` stellt beide Skripte um (`mount_anpassen.py`). Passt das Muster nicht, nennt die Meldung den nötigen Aufruf.

## Tags im Archiv
Die Quellnamen bleiben. Neu seit Testversion 12: Unvollständige Stände tragen zusätzlich `unvollstaendig`. Wer nach dem Quellnamen
filtert, findet sie wie bisher. Wer alle Tags auflistet, muss dieses eine auslassen, es ist keine Quelle.
In der Cloud seit Testversion 17, auf Platten seit Testversion 25: Jeder neue Stand trägt zusätzlich `unbestaetigt` und zählt erst als vollständig, wenn er bestätigt ist.
In der Cloud ohne Aufbewahrung geschieht das durch einen winzigen zusätzlichen Stand mit dem Tag `vollstaendig-KENNUNG`, denn dort wird kein
Stand nachträglich verändert. Auf Platten und mit Aufbewahrung wird das Tag entfernt, dabei ändert sich die Kennung des Standes. Ältere Stände ohne `unbestaetigt` gelten wie bisher.
Auch diese beiden sind keine Quellen.
Neu seit Testversion 33: Ist beim Zurückdrehen von Einstellungen eine Reparatur nötig, tragen neue Stände von `home`, `cloud` und `system` zusätzlich
`unvollstaendig` und `zurueckdrehen-unfertig`. Auch das ist keine Quelle.
Neu seit Testversion 35: `sammeln.sh` legt neben den Systemteil `luecken` (ließ sich nicht richtig lesen, auch wenn Docker nicht antwortet) und `unstimmig` (Daten, die sich bei jedem
Versuch änderten, und Docker-Container, die sich nicht anhalten ließen). Dann gilt der Stand als unvollständig. `docker-stand` nennt, wann die Docker-Daten zuletzt wirklich erfasst wurden.
`wiederherstellen.sh` zeigt alle drei.
Neu seit Testversion 36: Scheitert eine Abfrage, bleibt die vorige Liste in `listen.tar`, oder die Datei fehlt ganz, und `luecken` nennt sie. Eine leere Liste heißt also „gibt es nicht“.
`/var/lib/sicherung-system/docker-angehalten` nennt, mit Tab getrennt, Kennung, Namen, Zustand und Rechnerstart der Container, die Restwell angehalten hat und die noch nicht nachweislich
wieder laufen. Zustände: `angefragt`, `angehalten`, `beobachten`, `unklar` (erklärt in `sammeln.sh`). Bewertung aller
Aufrufe: `docs/aufrufe.md`.
Neu seit Testversion 35: Jeder Stand nennt bei seinen Ausschlüssen (`excludes` in `restic snapshots --json`) den Lauf, aus dem er stammt: `/restwell-lauf-KENNUNG`. Das Muster trifft keine
Datei. Ein Tag wäre falsch: `restic forget` gruppiert nach Rechner und Tags, jeder Stand stünde allein und würde nie aufgeräumt. `wiederherstellen.sh` nimmt Systemteil, Ausnahmen und
weitere Benutzer aus demselben Lauf. Jeder Start des Dienstes ist ein eigener Lauf, auch eine fortgesetzte Cloudsicherung: Den Stand `cloud` legt immer der Lauf an, der fertig wird.
Wie alt der Inhalt des Systemteils ist, sagt die Kennung nicht. Das zeigt das Skript getrennt an und warnt ab 26 Stunden. Ohne Kennung zählt beim Systemteil, wann `stand` darin geschrieben wurde, sonst fragt das Skript.
Neu seit Testversion 33: Stände, die der Benutzer mit „Zuerst sichern“ vor einem Zurückdrehen angelegt hat, tragen zusätzlich `vor-zurueckdrehen`. Restwell löscht
sie nie von selbst, auch nicht, wenn der Eintrag in der Ablage weg ist. Auch das ist keine Quelle.
Aufgeräumt werden auf jedem Ziel nur Stände des eigenen Rechners (`uname -n`).
Zwischenstände großer Läufe heißen `NAME-teil` (früher nur `cloud-teil`). Sie tragen den Quellnamen absichtlich nicht als
eigenes Tag, damit `latest --tag home` nie einen Zwischenstand liefert.

Stände im Dienst nur über `staende_lesen` lesen und Tags nur über `tag_aendern` ändern: restic meldet manche Fehler nur als Text und
endet trotzdem mit 0, ab 0.20 bricht es dafür bei einem einzigen beschädigten Eintrag die ganze Liste ab.

## Ganzen Rechner zurückholen
`rechner.py` besteht aus drei Teilen, die sich je eine JSON-Zeile schicken: Anzeige (Oberfläche oder Terminal, als du) → `verwalter` (root, nach Linux-Passwort)
→ `arbeiten` (abgeschotteter Dienst `sicherung-abfrage`).
- Fragen: `{"was":"liste","stand"}`, `{"was":"ziel","wohin"}`, `{"was":"holen","wohin","name","teile":[{"stand","pfade","ordner","text"}]}`. Antworten: `liste`, `ziel`,
  beliebig viele `fortschritt`, dann `fertig`, oder `fehler`. Immer nur eine Frage zugleich.
- `fertig` trennt drei Fragen (`urteil` in `rechner.py`): `teil` (nicht alles kam an), `halb` (alles kam an, aber die Sicherung selbst war unvollständig), `rechte` (alles da, aber
  Zugriffsrechte ließen sich nicht zuordnen), `ganz`. Nur `ganz` heißt „Fertig“. Ob ein Stand vollständig war, liest der Dienst selbst aus dem Archiv, es kommt nicht aus der Anzeige.
- Nur beim Holen bekommt der Dienst zusätzliche Rechte (`CAP_CHOWN`, `CAP_FOWNER`, `CAP_FSETID`, `CAP_DAC_OVERRIDE`): Ohne sie gehörte alles dem Dienst, und restic meldet
  trotzdem Erfolg. Schreiben kann er nur, und jedes Mal mit Grund: in den neuen Ordner (`/run/restwell-ziel`), in `locks` des Archivs (Sperre, der Rest des Archivs ist nur lesbar),
  in `/var/lib/sicherung/cache` (sonst holt restic aus der Cloud alles mehrmals) und `rclone` (der Zugang wird unterwegs erneuert), in die Datei `anzeige/meldungen` und in ein eigenes
  `/tmp`. `tests/vm/rechner.sh` prüft das am laufenden Dienst, nicht an den Einstellungen.
  Die Härtung der Sicherung selbst (`haertung.conf`) bleibt, wie sie ist.
- Pfade des Benutzers bekommt systemd nie zu sehen, nur `/run/restwell-ziel-ort` und `-archiv`: Anführungszeichen in Pfaden verträgt es nicht.
- Das Archiv ist vom Zählen bis zum letzten Vergleich gesperrt (`Restic.gesperrt`), gegen Aufräumen durch andere Rechner. Die Liste davor läuft ohne Sperre, denn der Benutzer kann
  beliebig lange auswählen. Fehlt ein Stand danach, gibt es einen Fehler.
- `restic find` nennt als einziger Befehl Namen von Eigentümern, Ziele von Verknüpfungen und Hardlinks, verschweigt aber beschädigte Ordner. Deshalb muss seine Anzahl zu `restic ls` passen.
- Beim Abbrechen wartet `arbeiten`, bis restic seine Sperre entfernt hat. Ein zweites Signal würde restic hart beenden.
- Jeder Start eines länger laufenden Programms in `rechner.py` steht unter `Aufschub`: Kommt der Abbruch zwischen dem Start und dem `try`, das wieder aufräumt, wird er nur vorgemerkt und
  dort mit `frei()` nachgeholt. Nicht mit `pthread_sigmask` sperren, das erbt das gestartete Programm.
- Der Ordner heißt `… (unfertig)`, bis jede Datei mit dem Archiv verglichen ist (Art, Größe, Rechte, Eigentümer, Zeit, Ziel von Verknüpfungen, Hardlinks; den Inhalt prüft restic mit `--verify`), danach
  ohne Zusatz oder `… (unvollständig)`. Zugriffslisten und erweiterte Attribute lassen sich nicht vollständig vergleichen, restic nennt sie in keiner Liste (`docs/offen.md`).
- Beim Systemteil nennt das Ergebnis unter `vorher`, was in `luecken` und `unstimmig` steht, auch `Paket NAME`. `wiederherstellen.sh` trennt Pakete ab und sagt, dass man das Programm selbst
  beschaffen muss oder nur eine ältere Fassung da ist.
- „(unfertig)“ steht im Namen, bevor etwas geholt wird, und verschwindet im letzten Schritt. Der Zettel „Was hier liegt.txt“ entsteht davor und gilt nur ohne diesen Zusatz. Scheitert nur der
  Abschluss, bleibt der Name, und `fertig` nennt unter `dazu` den Grund. Kein Schritt nach einem Fehler muss gelingen (`tests/rechner.py platzmangel`).
- `gespeichert: false` in `fertig`: Der Ordner heißt schon endgültig, aber die Platte hat das nicht bestätigt. Restwell versucht es einmal mit `syncfs`, das
  auch Fehler seit dem Öffnen des Ordners meldet. Ein zweites `fsync` bewiese nichts. Nach einem Schreibfehler der Platte versucht es nichts mehr. Nur `rechner.fertig()` entscheidet, ob es „Fertig.“ heißt. Der Rückgabewert ist dann 3.
- `liste_ganz: false` bei einem Teil: Die Liste der nicht übernommenen Zugriffsrechte ist unvollständig. `offen: true`: Ungeprüftes ließ sich nicht einzeln sperren, dann bleibt der ganze neue
  Ordner root vorbehalten und „(unfertig)“.
- Einträge in Zugriffslisten, deren Benutzer oder Gruppe unbekannt ist, werden nicht wirksam. Sie stehen in „Nicht übernommene Zugriffsrechte.txt“ neben den Ordnern.
- Auf externen Platten liegen `rechner.py`, `staendewahl.py`, `dateien.py` und `haertung.conf` mit in `restwell-sprache/`. Ohne diesen Ordner holt `wiederherstellen.sh` Home, Programme und
  Einstellungen trotzdem zurück, nur die übrigen Ordner nicht. Die Auswahl der Stände steckt deshalb als Kopie im Skript. Gepflegt wird nur `staendewahl.py`, danach `tests/auswahl.py eintragen`.

## Wiederherstellung
Eigene Systemerweiterungen außerhalb von `/etc`, `/usr/local`, `/opt`, `/root` und `/srv` sichert `sammeln.sh` nicht,
zum Beispiel Module unter `/usr/lib/dracut`. `wiederherstellen.sh` spielt nur eine feste Auswahl aus `/etc` zurück,
dazu gehören `sudoers.d` und `systemd/system`, nicht aber `dracut.conf.d`, `grub.d` und `ssh`. Alles aus `/usr/local`
kommt mit. Teile, die man besser neu einrichtet, kommen in `/etc/sicherung/system-ausnahmen.txt`.

## Update umschalten
`einrichten.sh` baut `/usr/local/lib/sicherung.neu` vollständig auf, legt alles andere als `DATEI.neu` daneben und tauscht dann den Ordner in einem Schritt. Von da an gilt die neue Fassung.

| Datei in `/usr/local/lib/sicherung` | Bedeutung |
|---|---|
| `unfertig` | Liste der Dateien, die noch von `DATEI.neu` umzubenennen sind. Solange es sie gibt, sichern, sammeln und verwalten die Programme nichts. `abschliessen.sh` arbeitet sie ab |
| `dienste-offen` | Dienste oder Zeitplan sind noch nicht ganz eingerichtet. Inhalt: der Benutzer. `dienste.sh` löscht sie erst nach vollem Erfolg |

`einrichtung-offen` in `~/.local/state/sicherung` liegt da, bis auch der Teil von `install.sh` ohne root fertig ist. Liegt eine der drei Dateien da, meldet `update.py suchen` `"unfertig": true`.
`/usr/local/sbin/sicherung-helfer`, `sicherung-verwalten` und `/usr/local/bin/sicherung.sh` rufen nur die Programme im Ordner auf.

Zwei Sperren: `/run/restwell-einrichten` gilt für die ganze Installation, eine zweite wird abgelehnt. `/run/restwell-umschalten` hält jeder Auftrag bis zu seinem Ende geteilt
(`dienst.sh`, `sammeln.sh`, `helfer.sh`, `verwalten.sh`). `einrichten.sh` braucht sie für sich allein, bevor es Einstellungen liest, und bis alles umgeschaltet ist. Dieselbe Sperre nehmen
`verwalten.sh` vor dem Formatieren und Wechseln der internen Platte (`nichts_laeuft` … `freigeben`) und `deinstallieren.sh`. Wer sie nicht bekommt, beginnt nicht.
Aufträge bis Testversion 37 kennen sie nicht, deshalb fragt `einrichten.sh` zusätzlich systemd, und zwar vor der Vorbereitung und noch einmal direkt vor dem Umschalten.
Die Prüfsummen stammen von dem Augenblick, in dem eine Datei bereitgelegt wird. Liegt beim Umschalten nicht genau das als `DATEI.neu` da, schaltet das Update nicht um. Auch ergänzte
Einstellungen gelten erst mit dem Umschalten. Geprüft werden Inhalt und Rechte, auch von jeder Datei im neuen Programmordner. `conf-vorher` nennt die Prüfsumme der `sicherung.conf`, aus der sie entstanden. Gilt am Ende eine andere, legt `abschliessen.sh` sie als
`sicherung.conf.deine` daneben, und der Bericht nennt sie.
In der Liste `unfertig` steht je Zeile eine Prüfsumme und ein Ort, am Ende `ganz`. Übernommen ist ein Schritt erst, wenn am Ort der richtige Inhalt steht.
`abschliessen.sh` braucht die Sperre bei einem unterbrochenen Update für sich allein. Wer es aufruft, darf sie deshalb noch nicht halten (`helfer.sh`, `verwalten.sh`). Ausgenommen ist nur der Upload: `dienst.sh` hält dafür seinen Programmordner offen und
ruft alles über `/proc/self/fd/13` auf. Geht das nicht, beginnt er nicht. Der Ordner heißt nach dem Tausch `sicherung.bisher-NUMMER`. `abschliessen.sh reste` löscht ihn, wenn ihn niemand mehr benutzt.

## Welches Archiv gemeint ist
Was über ein Archiv gemerkt ist, liegt im Zustandsordner unter `archive/KENNUNG/`. Die Kennung vergibt restic bei der Anlage. So gilt es unabhängig von Adresse, Platte und Name.

| Datei | Bedeutung |
|---|---|
| `beschaedigt` | festgestellter Schaden, es wird nichts gelöscht |
| `pruefung-offen.WAS.LAUF` | Prüfung läuft noch oder brach ab |
| `unbestaetigt` | Stände, deren Vermerk „vollständig“ noch aussteht |
| `vergleich-offen-QUELLE` | Vergleich für den Trojaner-Alarm steht aus |
| `stichprobe`, `pruefung-sperre` | Reihenfolge der Stichproben, Sperre gegen zwei Prüfungen zugleich |
| `mitgenommen` | alte Merkdateien eines anderen Ziels, die dieses Archiv vorsichtshalber übernommen hat, weil unter dem Namen dort inzwischen ein ganz neues liegt (`archiv_mitnehmen`) |
| `von-anfang` | das Archiv war beim ersten Öffnen leer, alte Merkdateien ohne Kennung gehören also nicht dazu |

`archiv_erkennen` in `dienst.sh` stellt die Kennung fest. Bis dahin wird weder geprüft noch gelöscht. Merkdateien bis Testversion 37 (`beschaedigt-NAME` usw.) ziehen dabei einzeln um.
`archiv-NAME` nennt die Kennung nur für die Anzeige.

Lesen und danach ändern geht bei diesen Dateien nur über `merk_allein`, denn zwei Ziele können dasselbe Archiv sein.
Was noch mit Testversion 37 oder früher begann, kennt nur die alten Namen und keine Sperre. `abschliessen.sh` schreibt beim Umschalten auf, welche dieser Dienste noch laufen, mit Prozessnummer und
Startzeit (`/run/restwell-alte-auftraege`). Gezählt wird der ganze Dienst, auch seine Vorbereitung. Solange einer davon lebt (`alter_auftrag`), löscht Restwell in keinem Archiv etwas. Bei einem
alten Upload zieht für die Cloud außerdem nichts um, und sie wird nicht geprüft.
Zieht ein offener Vergleich um, und es gibt dort schon einen für dieselbe Quelle, bleibt er als `vergleich-offen-weitereN-QUELLE` eigenständig. Zusammenhängen darf man sie nicht: Die erste
Zeile nennt den Stand, mit dem zu vergleichen ist, die übrigen kamen danach.
Dasselbe Archiv kann unter zwei Zielen eingetragen sein. Liegen für ein anderes eingetragenes Ziel noch Merkdateien mit alten Namen, und steht nicht fest, welches Archiv das ist, wird deshalb
ebenfalls nirgends gelöscht, bis dieses Ziel wieder an der Reihe war (`fremde_vermerke`).
