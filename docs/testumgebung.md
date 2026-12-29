# Testumgebung

Virtuelle Maschinen unter qemu, meist mit Ubuntu 26.04. Nur in einer Wegwerf-Umgebung, **nie auf einem Rechner mit echten
Archiven**. Die Skripte liegen in `tests/vm/`, der Ordner mit dem Abbild steht in `VM_ORDNER`.

| Skript | Läuft | Aufgabe |
|---|---|---|
| `abbild.sh ORDNER` | Wegwerf-Umgebung, root | Abbild bauen |
| `vm.sh` | Wegwerf-Umgebung | VMs anlegen, kopieren, starten, darin Befehle ausführen, Platten ausstecken |
| `abbild-debian.sh ORDNER` | Wegwerf-Umgebung, root | Abbild für Debian bauen |
| `distributionen.sh [NAME]...` | Wegwerf-Umgebung | alle Distributionen nebeneinander: Abbild laden, VM anlegen, die drei Prüfungen darunter. Mit `/dev/kvm` (Hardwarebeschleunigung) schnell |
| `distribution.sh PAKET` | VM, root | ganzer Durchlauf auf einer frischen Distribution, auch mit fertigen Cloud-Abbildern (Fedora, Arch, openSUSE) |
| `distribution-zurueck.sh PROGRAMM` | VM, root | danach: Programm entfernen und mit `wiederherstellen.sh` zurückholen |
| `eigene-pakete.sh [NAME]...` | Wegwerf-Umgebung | von Hand installierte Pakete mit je zwei VMs: sichern, auf frischem System zurückholen, vergleichen. Die Pakete legt man selbst nach `VM_ORDNER/pakete` |
| `neuaufsetzen.sh` | Wegwerf-Umgebung | Ernstfall mit zwei VMs (Ubuntu 26.04): sichern, Platte umstecken, frisches System wiederherstellen |
| `deinstallieren.sh PAKET` | VM, root | nach `distribution.sh`: entfernen, wieder installieren, ganz entfernen, neu einrichten |
| `helfer-test.sh` | VM, root | Attrappen für `pkexec` und `kdialog`, SFTP-Speicher auf Port 23 |
| `desktop.sh` | VM, root | Desktop mit VeraCrypt-Laufwerken D und H nachstellen |
| `daten.sh` | VM | Testdaten |
| `staende.sh` | VM, root | Stände kurz und vergleichbar zeigen |

Für das Update: Fassung 18 auf dem nachgestellten Desktop einrichten, einmal alles sichern, VM ausschalten und als Vorlage behalten.
`vm.sh neu NAME PORT VORLAGE` macht davon Kopien, mehrere laufen gleichzeitig.

- **Google Drive:** rclone mit einem lokalen Ziel anstelle von `drive`. So auch benennen.
- **Telegram:** kleiner nachgestellter Server, Adresse über `TELEGRAM_API`.
- **Oberfläche:** `QT_QPA_PLATFORM=offscreen`, Bilder der Fenster speichern und ansehen.
- **Verkürzen** über Umgebungsvariablen: `CLOUD_ETAPPE`, `MELDEN_AB`, `BERICHT_WARTEN`, `WURZEL`, `MAX_MB`.
