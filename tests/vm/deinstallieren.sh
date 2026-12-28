#!/usr/bin/env bash
# In der VM, als root, nach distribution.sh: Restwell entfernen, wieder installieren, ganz entfernen, neu einrichten.
#   deinstallieren.sh PAKET.tar.gz
# Erwartet das Archiv auf der Systemplatte und das Passwort aus distribution.sh.
set -uo pipefail
[ "$(uname -n)" = testrechner ] || { echo "nur in der Test-VM"; exit 1; }
rc=0; ok() { echo "ok      $1"; }; schlecht() { echo "FEHLER  $1"; rc=1; }
soll() { if [[ "$2" == *"$3"* ]]; then ok "$1"; else schlecht "$1: erwartet \"$3\", bekommen: ${2:0:600}"; fi; }
gleich() { if [ "$2" = "$3" ]; then ok "$1"; else schlecht "$1: vorher \"${2:0:300}\", nachher \"${3:0:300}\""; fi; }
da() { if [ -e "$2" ]; then ok "$1"; else schlecht "$1: $2 fehlt"; fi; }
weg() { if [ ! -e "$2" ]; then ok "$1"; else schlecht "$1: $2 ist noch da"; fi; }
umg="export RESTWELL_SPRACHE=de PATH=/usr/local/bin:\$PATH XDG_RUNTIME_DIR=/run/user/$(id -u test)"
du() { runuser -l test -c "$umg; $1" </dev/null 2>&1; }
tippen() { (sleep 3; printf "$2"; sleep 1) | runuser -l test -c "$umg; python3 -c 'import pty, sys; pty.spawn(sys.argv[1].split())' '$1'" 2>&1; }      # mit Terminal und Eingaben
installieren() { du 'bash ~/paket/restwell-main/paket/install.sh'; }
A=/var/lib/sicherung/archiv/restic-archiv; H="$(echo ~test)"; export RESTIC_PASSWORD=geheim-nur-test
# Ältester Stand. Die Anzahl taugt nicht: Vom selben Tag behält Restwell nur den letzten
staende() { restic -r "$A" snapshots --json --no-lock 2>/dev/null | python3 -c 'import json,sys; print(min(json.load(sys.stdin), key=lambda s: s["time"])["short_id"])'; }
archiv() { (cd "$A" && find data index snapshots keys config -type f | sort | xargs sha256sum | sha256sum); }
konf() { (cd /etc/sicherung && find . -type f ! -path './.paket*' | sort | xargs sha256sum); }
zeitgeber() { systemctl list-timers --all --no-legend 'sicherung-*' | grep -o 'sicherung-[a-z-]*\.timer' | sort -u | tr '\n' ' '; }

# Das Einsammeln des Systems dauert in der VM Minuten und ist hier nicht gefragt
mkdir -p /run/systemd/system/sicherung-system.service.d; printf '[Service]\nExecStart=\nExecStart=/bin/true\n' > /run/systemd/system/sicherung-system.service.d/t.conf
rm -rf ~test/paket; install -d -o test ~test/paket; tar xzf "$1" -C ~test/paket; chown -R test: ~test/paket
soll "Installation" "$(installieren)" "Prüfen, ob alles geschützt ist"
# Ein fremder Dienst mit ähnlichem Namen, Autostart, Köderdateien (eine davon verändert), Automatik beim Einstecken
printf '[Service]\nExecStart=/bin/true\n' > /etc/systemd/system/sicherung-fremd.service
U="$H/.config/systemd/user"; P="$(cat /proc/sys/kernel/random/uuid)"
du "mkdir -p ~/.config/autostart; echo x > ~/.config/autostart/sicherung.desktop; sicherung.sh koeder"
/usr/local/sbin/sicherung-verwalten platte-aufnehmen klein "$P" home >/dev/null 2>&1 || python3 - <<K      # ohne Platte: nur der Eintrag
import re
p = "/etc/sicherung/sicherung.conf"; s = open(p, encoding="utf-8").read()
open(p, "w", encoding="utf-8").write(re.sub(r"(?m)^EXTERNE=\(.*?\)$", 'EXTERNE=("klein|$P|home")', s, flags=re.S | re.M))
K
du 'sicherung.sh dienste an' >/dev/null; ls "$U"
mapfile -t K < <(bash -c "HOME='$H'; source /etc/sicherung/sicherung.conf; printf '%s\n' \"\${KOEDER[@]}\""); echo "Köder: ${#K[@]}"; echo mehr >> "${K[0]}"
k0="$(konf)"; a0="$(archiv)"; n0="$(staende)"; z0="$(zeitgeber)"; echo "Ältester Stand: $n0, Zeitgeber: $z0"

echo "--- laufender Upload"
mkdir -p /run/systemd/system/sicherung-cloud.service.d
printf '[Service]\nExecCondition=\nExecStartPre=\nExecStart=\nExecStart=/bin/sleep 600\n' > /run/systemd/system/sicherung-cloud.service.d/t.conf
systemctl daemon-reload; systemctl start --no-block sicherung-cloud; sleep 2
soll "wird abgelehnt, richtiges Passwort" "$(tippen 'sicherung.sh deinstallieren alles' 'geheim-nur-test\nj\n')" "sicherung-cloud.service). Es wurde nichts entfernt"
gleich "Upload läuft weiter" "$(systemctl show -p ActiveState --value sicherung-cloud)" activating
gleich "Zeitgeber laufen wieder" "$z0" "$(zeitgeber)"; da "Programm noch da" /usr/local/bin/sicherung.sh; da "Einstecken noch da" "$U/sicherung-extern-klein.service"
systemctl stop sicherung-cloud; rm -rf /run/systemd/system/sicherung-cloud.service.d; systemctl daemon-reload; systemctl reset-failed sicherung-cloud 2>/dev/null

echo "--- falsches Passwort, Abbruch"
soll "falsches Passwort" "$(tippen 'sicherung.sh deinstallieren alles' 'falsch\nj\n')" "Passwort stimmt nicht. Es wurde nichts entfernt"
soll "Nein" "$(tippen 'sicherung.sh deinstallieren' '1\nn\n')" "Abgebrochen"
gleich "Einstellungen unverändert" "$k0" "$(konf)"; gleich "Zeitgeber" "$z0" "$(zeitgeber)"

echo "--- entfernen, Einstellungen behalten"
x="$(tippen 'sicherung.sh deinstallieren' '\nj\n')"; echo "$x"
soll "entfernt" "$x" "Restwell ist entfernt."
gleich "Einstellungen bleiben" "$k0" "$(konf)"; gleich "Archiv unverändert" "$a0" "$(archiv)"
da "fremder Dienst bleibt" /etc/systemd/system/sicherung-fremd.service; da "veränderte Köderdatei bleibt" "${K[0]}";
for f in /usr/local/lib/sicherung /usr/local/bin/sicherung.sh /etc/sudoers.d/sicherung /run/sicherung "$H/.config/autostart/sicherung.desktop" "$U/sicherung-melder.path"; do weg "weg" "$f"; done
gleich "keine Zeitgeber" "" "$(zeitgeber)"
gleich "keine Dienste außer dem fremden" "sicherung-fremd.service" "$(systemctl list-unit-files --no-legend 'sicherung*' 'datensicherung*' | awk '{print $1}' | tr '\n' ' ' | sed 's/ $//')"

echo "--- wieder installieren"
soll "Installation" "$(installieren)" "Prüfen, ob alles geschützt ist"
gleich "Einstellungen" "$k0" "$(konf)"; gleich "Zeitgeber" "$z0" "$(zeitgeber)"
da "Autostart" "$H/.config/autostart/sicherung.desktop"; da "Einstecken" "$U/sicherung-extern-klein.service"; soll "Einstecken an" "$(ls "$U")" "wants"
systemctl start sicherung-taeglich; gleich "Sicherung" success "$(systemctl show -p Result --value sicherung-taeglich)"
gleich "alte Stände noch da" "$n0" "$(staende)"

echo "--- alles entfernen, wie aus der Oberfläche (ohne Terminal, pkexec als Attrappe)"
printf '#!/bin/bash\nexec sudo "$@"\n' > /usr/local/bin/pkexec; chmod 755 /usr/local/bin/pkexec
rm -f "${K[0]}"; du 'sicherung.sh koeder' >/dev/null; da "Köderdatei neu" "${K[0]}"
a1="$(archiv)"
soll "falsches Passwort" "$(du 'echo falsch | sicherung.sh deinstallieren alles; echo "rc $?"')" "rc 1"; da "Programm noch da" /usr/local/bin/sicherung.sh
x="$(du 'echo geheim-nur-test | sicherung.sh deinstallieren alles; echo "rc $?"')"; echo "$x"; soll "Rückgabe" "$x" "rc 0"
rm -f /usr/local/bin/pkexec; weg "Köderdatei weg" "${K[0]}"
soll "entfernt" "$x" "Restwell ist entfernt."; soll "Archiv genannt" "$x" "Das Archiv auf der Systemplatte bleibt"
if [[ "$x" == *geheim-nur-test* ]]; then schlecht "Passwort stand auf dem Bildschirm"; fi
gleich "Archiv unverändert" "$a1" "$(archiv)"; soll "Archiv in Ordnung" "$(restic -r "$A" check 2>&1)" "no errors were found"
if id sicherung >/dev/null 2>&1 || id sicherung-bot >/dev/null 2>&1; then schlecht "Benutzer noch da"; else ok "Benutzer weg"; fi
gleich "sonst nichts übrig" "$(printf '%s\n' /etc/systemd/system/sicherung-fremd.service /var/lib/sicherung)" \
  "$(find / /var /home /usr/local -xdev \( -path /proc -o -path /root -o -path "$H/paket" -o -path "$H/zurueck" -o -path /usr/share \) -prune -o \( -name '*sicherung*' -o -nouser -o -nogroup \) -print 2>/dev/null | grep -v 'vor-wiederherstellung\|^/tmp/\|^/var/log\|^/var/tmp' | sort -u)"      # Fedora: /var und /home liegen in eigenen Subvolumes
if command -v semodule >/dev/null; then if semodule -l | grep restwell; then schlecht "SELinux-Modul noch da"; else ok "SELinux-Modul weg"; fi; fi

echo "--- danach neu einrichten, mit dem alten Archiv"
soll "Installation" "$(installieren)" "Noch ist nichts eingerichtet"
echo '{"passwort":"geheim-nur-test","intern":{"name":"intern","art":"setzen","wo":"system","quellen":["home"]},"einstellen":{"conf":{},"zeitplan":{"TAEGLICH":"ja"}}}' | /usr/local/sbin/sicherung-verwalten assistent 2>&1 | tail -n 5
systemctl start sicherung-taeglich; gleich "Sicherung" success "$(systemctl show -p Result --value sicherung-taeglich)"
gleich "alte Stände noch da" "$n0" "$(staende)"
rm -f /etc/systemd/system/sicherung-fremd.service
echo "ENDE rc $rc"
