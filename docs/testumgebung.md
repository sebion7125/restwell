# Testumgebung

Virtuelle Maschinen unter qemu, meist mit Ubuntu 26.04. Nur in einer Wegwerf-Umgebung, **nie auf einem Rechner mit echten
Archiven**. Die Skripte liegen in `tests/vm/`, der Ordner mit dem Abbild steht in `VM_ORDNER`.

| Skript | Läuft | Aufgabe |
|---|---|---|
| `abbild.sh ORDNER` | Wegwerf-Umgebung, root | Abbild bauen |
| `vm.sh` | Wegwerf-Umgebung | VMs anlegen, kopieren, starten, darin Befehle ausführen, Platten ausstecken |
| `abbild-debian.sh ORDNER` | Wegwerf-Umgebung, root | Abbild für Debian bauen |
| `distributionen.sh [NAME]...` | Wegwerf-Umgebung | alle Distributionen nebeneinander: Abbild laden, VM anlegen, die drei Prüfungen darunter. Mit `/dev/kvm` (Hardwarebeschleunigung) schnell |
| `abschnitte.sh SYSTEM...` | dieser Rechner | alle größeren VM-Prüfungen nebeneinander: einmal einrichten, dann je Abschnitt eine eigene Kopie. Das erste System zuerst, die übrigen nur, wenn es grün ist. `SEIT=COMMIT` wählt die Abschnitte nach den geänderten Dateien. Vor einer Veröffentlichung: `STROM=ganz QUOTE=ja` mit allen Systemen |
| `distribution.sh PAKET` | VM, root | ganzer Durchlauf auf einer frischen Distribution, auch mit fertigen Cloud-Abbildern (Fedora, Arch, openSUSE) |
| `distribution-zurueck.sh PROGRAMM` | VM, root | danach: Programm entfernen und mit `wiederherstellen.sh` zurückholen |
| `eigene-pakete.sh [NAME]...` | Wegwerf-Umgebung | von Hand installierte Pakete mit je zwei VMs: sichern, auf frischem System zurückholen, vergleichen. Die Pakete legt man selbst nach `VM_ORDNER/pakete` |
| `neuaufsetzen.sh` | Wegwerf-Umgebung | Ernstfall mit zwei VMs (Ubuntu 26.04): sichern, Platte umstecken, frisches System wiederherstellen |
| `deinstallieren.sh PAKET` | VM, root | nach `distribution.sh`: entfernen, wieder installieren, ganz entfernen, neu einrichten |
| `stromausfall.sh NAME PAKET` | dieser Rechner | nach `distribution.sh`: VM mitten in einer großen Sicherung hart ausschalten, neu starten, Archiv prüfen, zurückholen |
| `update-abbruch.sh NAME PAKET` | dieser Rechner | nach `distribution.sh`: Strom weg an sieben festen Haltestellen eines Updates, Reparatur scheitert auch nach dem Neustart, vorgemerkter Austausch von Einstellungen, zwei Updates zugleich, Systemplatte über zwei Neustarts voll |
| `rclone.sh PAKET [TESTVERSION-36]` | VM, root | nach `distribution.sh`: Cloud über rclone, Update während eines Uploads, Abbruch eines Uploads und beim Zurückholen. Mit der zweiten Datei beginnt ein Upload mit der echten Testversion 36, und das Update kommt währenddessen |
| `platzmangel.sh PAKET` | VM, root | nach `distribution.sh`: kleine Laufwerke werden beim Einsammeln, Sichern und Aktualisieren wirklich voll, auch Inodes, Quote und getrenntes Home |
| `oeffnen.sh` | VM, root | nach `distribution.sh`: Stände als Ordner öffnen, lesen, schließen |
| `harter-abbruch.sh PAKET` | VM, root | nach `distribution.sh`: Sicherung hart beenden, Sperre bereinigen, Archiv prüfen, zurückholen |
| `helfer-test.sh` | VM, root | Attrappen für `pkexec` und `kdialog`, SFTP-Speicher auf Port 23 |
| `desktop.sh` | VM, root | Desktop mit VeraCrypt-Laufwerken D und H nachstellen |
| `daten.sh` | VM | Testdaten |
| `abbild-geladen.sh PAKET PORT` | dieser Rechner | je System ein Abbild mit heruntergeladenen, nicht installierten Paketen. `vm.sh neu` nimmt es eine Woche lang, mit `VM_FRISCH=ja` nicht |
| `rechner.sh PAKETORDNER` | VM, root | nach der Installation: ganzen Rechner zurückholen mit dem echten Dienst, Abschottung, Abbruch, frischer Rechner. Läuft auch in einem Container mit eigenem systemd (`systemd-nspawn -b`) |
| `benutzer-cloud.sh` | VM, root | nach `distribution.sh`: was von einem anderen Benutzer wirklich im Cloud-Archiv landet, Cloud über SFTP nachgestellt |
| `zurueckdrehen.sh NAME` | dieser Rechner | nach `distribution.sh`: Einstellungen zurückdrehen, Strom weg beim Austausch, hängender Austausch, rückgängig, mehrmals hintereinander, Ablage. Regeln: `docs/zurueckdrehen.md` |
| `staende.sh` | VM, root | Stände kurz und vergleichbar zeigen |

## Mindestversionen

Eine neue Option eines fremden Programms erst benutzen, wenn klar ist, ab welcher Version es sie gibt. Maßstab ist Ubuntu 24.04, das
älteste geprüfte System. Fehlt sie dort, braucht es einen Ausweichweg. `install.sh` prüft:

| Programm | Mindestens | Grund | Ubuntu 24.04 |
|---|---|---|---|
| restic | 0.16.0 | `--retry-lock` | 0.16.4 |
| systemd | 247 | `LoadCredential` | 255 |
| Python | 3.9 | `removesuffix` | 3.12 |
| curl | 7.76 | `--fail-with-body` | 8.5 |

Mit Ausweichweg für restic vor 0.17: `restore --overwrite` (`wiederherstellen.sh`), Rückgabewerte 10 und 12 (`restic_grund` in
`gemeinsam.sh`), `summary` in der Liste der Stände (Restzeit beim ersten Upload, ohne sie wird nur gemessen),
`data_added_packed` (gepackte Größe im Protokoll). Geprüft durch
`tests/versionen.sh`. Zum Zurückholen reicht restic 0.14, das Archivformat gibt es erst seitdem.
Qt 6.4 und rclone 1.60 sind die ältesten geprüften Fassungen, eine Untergrenze prüft Restwell dort nicht.

In einer VM unter VirtualBox stürzte der ganze Rechner mehrmals ab, während darin VMs mit `/dev/kvm` liefen. `VM_KVM=nein` schaltet die
Hardwarebeschleunigung ab, das ist viel langsamer.

Für das Update: Fassung 18 auf dem nachgestellten Desktop einrichten, einmal alles sichern, VM ausschalten und als Vorlage behalten.
`vm.sh neu NAME PORT VORLAGE` macht davon Kopien, mehrere laufen gleichzeitig.

- **Google Drive:** rclone mit einem lokalen Ziel anstelle von `drive`. So auch benennen.
- **Telegram:** kleiner nachgestellter Server, Adresse über `TELEGRAM_API`.
- **Oberfläche:** `QT_QPA_PLATFORM=offscreen`, Bilder der Fenster speichern und ansehen.
- **Verkürzen** über Umgebungsvariablen: `CLOUD_ETAPPE`, `MELDEN_AB`, `BERICHT_WARTEN`, `WURZEL`, `MAX_MB`.
