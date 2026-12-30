#!/usr/bin/env bash
# In der VM, als root, nach distribution.sh: Was landet von einem anderen Benutzer wirklich in der Cloud? Nachgesehen wird im Archiv selbst.
# Die Cloud spielt ein zweiter Benutzer desselben Rechners, erreichbar über SFTP.
set -uo pipefail
[ "$(uname -n)" = testrechner ] || { echo "nur in der Test-VM"; exit 1; }
rc=0; soll() { if [ "$2" = "$3" ]; then echo "ok      $1"; else echo "FEHLER  $1: erwartet \"$3\", bekommen: ${2: -600}"; rc=1; fi; }
K=/etc/sicherung; V=/usr/local/sbin/sicherung-verwalten; export RESTWELL_SPRACHE=de RESTIC_PASSWORD=geheim-nur-test
useradd -m -s /bin/bash wolke; useradd -m -s /bin/bash -c "Anna Muster" anna; A="$(echo ~anna)"; H="$(echo ~test)"; W="$(echo ~wolke)"
for n in anna test; do runuser -u "$n" -- bash -c 'cd; mkdir -p Dokumente Bilder Schreibtisch; for o in Dokumente Bilder Schreibtisch; do echo "$USER $RANDOM" > "$o/privat"; done'; done
install -d -m 750 "$K/ssh"; ssh-keygen -q -t ed25519 -N '' -f "$K/ssh/schluessel"; install -d -o wolke -m 700 "$W/.ssh"
install -o wolke -m 600 "$K/ssh/schluessel.pub" "$W/.ssh/authorized_keys"; ssh-keyscan 127.0.0.1 2>/dev/null > "$K/ssh/bekannt"
printf 'Host wolke\n  HostName 127.0.0.1\n  User wolke\n  IdentityFile %s/ssh/schluessel\n  UserKnownHostsFile %s/ssh/bekannt\n' "$K" "$K" > "$K/ssh/config"
chown -R root:sicherung "$K/ssh"; chmod 640 "$K/ssh"/*
sed -i '/^CLOUD_ARCHIV=/d' "$K/sicherung.conf"; echo 'CLOUD_ARCHIV="sftp:wolke:restic-archiv"' >> "$K/sicherung.conf"
wahl() { grep '^#' "$K/cloud.txt" > /root/wahl; printf '%s\n' "$@" >> /root/wahl; cat /root/wahl > "$K/cloud.txt"; }
hoch() { systemctl start sicherung-cloud; systemctl show -p Result --value sicherung-cloud; }
r() { restic -r "$W/restic-archiv" --no-lock "$@" 2>/dev/null; }
drin() { r ls latest --tag cloud | grep "^$1/.*/privat$" | sed "s,^$1/,," | sort | paste -sd ' '; }      # welche Ordner dieses Homes im neuesten Stand sind
wahl /etc/hostname
soll "Eigenes Home nicht in der Cloud: anna dazunehmen" "$($V benutzer-neu anna 2>&1 | grep -c 'In die Cloud kommt davon nichts')" 1
soll "hochgeladen" "$(hoch)" success; soll "im Archiv ist nichts von ihr" "$(r ls latest --tag cloud | grep -c "$A") $(r ls latest --tag cloud | grep -cx /etc/hostname)" "0 1"
$V benutzer-ohne anna > /dev/null; wahl "$H/Bilder"; $V benutzer-neu anna > /dev/null
soll "Nur die eigenen Bilder in der Cloud: hochgeladen" "$(hoch)" success; soll "von ihr auch nur die Bilder" "$(drin "$A") | $(drin "$H")" "Bilder/privat | Bilder/privat"
mit="$(r snapshots --json --tag cloud --latest 1 | python3 -c 'import json,sys; print(json.load(sys.stdin)[-1]["id"])')"
soll "austragen" "$($V benutzer-ohne anna 2>&1)" "anna wird nicht mitgesichert. Was schon gesichert ist, bleibt in den Archiven."
runuser -u anna -- bash -c 'echo ganz neu > ~/Bilder/neu'; echo neu > "$H/Bilder/neu"
soll "nach dem Austragen: hochgeladen" "$(hoch)" success; soll "nichts mehr von ihr, eigenes weiter dabei" "$(r ls latest --tag cloud | grep -c "$A") $(r ls latest --tag cloud | grep -cx "$H/Bilder/neu")" "0 1"
soll "der ältere Stand mit ihren Bildern ist noch da" "$(r ls "$mit" | grep -cx "$A/Bilder/privat")" 1
$V benutzer-neu anna > /dev/null; hoch > /dev/null; $V ordner-weg anna > /dev/null 2>&1
soll "Quelle noch auf der Platte: Austragen wird abgelehnt, Cloud bleibt" "$(grep -c "^$A" "$K/cloud.txt")" 1
wahl "$H"; $V benutzer-ohne anna > /dev/null; $V benutzer-neu anna > /dev/null; hoch > /dev/null; soll "Ganzes eigenes Home: von ihr auch alles" "$(drin "$A")" "Bilder/privat Dokumente/privat Schreibtisch/privat"
echo "ENDE rc $rc"; exit "$rc"
