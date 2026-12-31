#!/usr/bin/env bash
# In der VM, als root: Restwell auf einer beliebigen Distribution von der Installation bis zum Zurückholen.
#   distribution.sh PAKET.tar.gz        Installiert werden die Programme wirklich mit der Paketverwaltung des Systems.
set -uo pipefail
[ "$(uname -n)" = testrechner ] || { echo "nur in der Test-VM"; exit 1; }
rc=0; ok() { echo "ok      $1"; }; schlecht() { echo "FEHLER  $1"; rc=1; }
laeuft() { systemctl start "$1.service" && systemctl show -p Result --value "$1"; }   # ohne den Dienst selbst wäre "Result" auch success
soll() { if [[ "$2" == *"$3"* ]]; then ok "$1"; else schlecht "$1: erwartet \"$3\", bekommen: ${2:0:400}"; fi; }
du() { runuser -l test -c "export RESTWELL_SPRACHE=de PATH=/usr/local/bin:\$PATH XDG_RUNTIME_DIR=/run/user/$(id -u test); $1" </dev/null 2>&1; }
# Debian und Ubuntu aktualisieren sich in einer frischen VM von selbst, sperren dabei apt und starten Dienste neu
if command -v apt-get >/dev/null; then systemctl disable --quiet --now apt-daily.timer apt-daily-upgrade.timer; systemctl stop apt-daily.service apt-daily-upgrade.service unattended-upgrades.service; systemctl disable --quiet unattended-upgrades.service; fi 2>/dev/null
. /etc/os-release; echo "=== $PRETTY_NAME, $(systemctl --version | head -n 1)"
[ -e /etc/pam.d/sudo ] || cp /usr/lib/pam.d/sudo /etc/pam.d/sudo      # openSUSE
grep -q pam_permit /etc/pam.d/sudo || sed -i '1a auth sufficient pam_permit.so' /etc/pam.d/sudo
loginctl enable-linger test; anfang="$(date '+%F %T')"
du 'mkdir -p ~/Dokumente ~/Dokumente/x; for i in $(seq 200); do echo "Datei $i" > ~/Dokumente/x/$i.txt; done; head -c 5000000 /dev/urandom > ~/Dokumente/gross.bin'
summe="$(du 'cd ~/Dokumente; export LC_ALL=C; cat x/*.txt gross.bin | sha256sum')"
install -d -o test ~test/paket; tar xzf "$1" -C ~test/paket; chown -R test: ~test/paket
a="$(du 'bash ~/paket/restwell-main/paket/install.sh')"; echo "$a" | tail -n 25
soll "Installation" "$a" "Noch ist nichts eingerichtet"
fehlt=""; for i in awk sed grep find tar cmp diff perl flock lsblk blkid findmnt sfdisk mkfs.ext4; do PATH="$PATH:/usr/sbin:/sbin" command -v "$i" >/dev/null || fehlt+=" $i"; done
soll "Grundprogramme da" "fehlt:$fehlt." "fehlt:."
echo "restic: $(restic version 2>&1 | cut -c1-40)"
/usr/bin/python3 -c 'import PyQt6.QtWidgets, PyQt6.QtNetwork' && ok "PyQt6" || schlecht "PyQt6 lädt nicht"
p="$(python3 -c 'import json; print(json.dumps({"passwort":"geheim-nur-test","intern":{"name":"intern","art":"setzen","wo":"system","quellen":["home"]},"einstellen":{"conf":{},"zeitplan":{"TAEGLICH":"ja"}}}))' | /usr/local/sbin/sicherung-verwalten assistent 2>&1)"
echo "$p" | tail -n 5; grep '^INTERN=' /etc/sicherung/sicherung.conf
du 'sicherung.sh koeder' | tail -n 2
r="$(laeuft sicherung-taeglich)"
soll "tägliche Sicherung" "$r" success; journalctl -u sicherung-taeglich --since "$anfang" -o cat --no-pager | tail -n 12
soll "Zeitgeber" "$(systemctl list-timers --all --no-legend 'sicherung-*' 2>&1)" sicherung-taeglich.timer
# schutz fragt nach dem Passwort und braucht dafür ein Terminal
s="$(du 'python3 -c "import pty; pty.spawn([\"sicherung.sh\", \"schutz\"])"')"; echo "$s" | grep -E '❌|⚠' ; if [[ "$s" == *❌* || "$s" != *"nicht als root"* ]]; then schlecht "schutz"; else ok "schutz ohne ❌"; fi
soll "Systemteil" "$(laeuft sicherung-system)" success
tar xOf /var/lib/sicherung-system/fertig/listen.tar --wildcards './pakete-manuell' './apt-manuell' 2>/dev/null | wc -l | sed 's/^/Pakete in der Liste: /'
A=/var/lib/sicherung/archiv/restic-archiv
export RESTIC_PASSWORD=geheim-nur-test
restic -r "$A" snapshots --compact 2>&1 | tail -n 8
soll "Archivprüfung" "$(restic -r "$A" check 2>&1)" "no errors were found"
rm -rf /root/zurueck; restic -r "$A" restore latest --tag home --target /root/zurueck >/dev/null 2>&1
soll "zurückgeholt" "$(cd /root/zurueck/"$(echo ~test)"/Dokumente && export LC_ALL=C && cat x/*.txt gross.bin | sha256sum)" "$summe"
soll "Probe-Wiederherstellung" "$(/usr/local/sbin/sicherung-verwalten abfrage probe intern "$(echo ~test)/Dokumente/x" 2>&1 </dev/null)" "Test bestanden"      # SELinux gibt systemd keine Leitung von sshd weiter
du 'cd ~; timeout 60 env QT_QPA_PLATFORM=offscreen sicherung.sh status' | head -c 150; echo
b="$(du 'QT_QPA_PLATFORM=offscreen timeout 40 /usr/local/bin/sicherung-oberflaeche; echo "rc $?"')"; soll "Oberfläche läuft (bis zum Abbruch)" "$b" "rc 124"
x="$(du 'bash ~/paket/restwell-main/paket/install.sh')"; soll "noch einmal installieren" "$x" "Prüfen, ob alles geschützt ist"
journalctl --since "$anfang" --no-pager 2>/dev/null | grep -iE 'avc: +denied|apparmor="DENIED"' | grep -i sicherung | head -n 5
echo "ENDE rc $rc"
