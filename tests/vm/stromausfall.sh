#!/usr/bin/env bash
# Auf diesem Rechner, nach distribution.sh in der VM: Strom weg mitten in einer Sicherung. qemu endet sofort, was in der VM noch nicht
# auf der Platte war, ist verloren. Danach muss der nächste Lauf durchgehen, das Archiv heil sein und sich alles zurückholen lassen.
#   stromausfall.sh NAME PAKET.tar.gz      VM_ORDNER wie bei vm.sh
set -uo pipefail
cd "$(dirname "$0")" || exit 1; N="${1:?}"; vm() { bash vm.sh "$@"; }; rc=0
soll() { if [[ "$2" == *"$3"* ]]; then echo "ok      $1"; else echo "FEHLER  $1: erwartet \"$3\", bekommen: ${2:0:500}"; rc=1; fi; }
vm hin "$N" "$2" /root/strom.tar.gz
vm root "$N" 'cat > /root/strom.sh' <<'I'
[ "$(uname -n)" = testrechner ] || exit 1
export RESTIC_PASSWORD=geheim-nur-test; A=/var/lib/sicherung/archiv/restic-archiv; H="$(echo ~test)"; D=sicherung-taeglich
ruhe() { for _ in {1..90}; do [ "$(systemctl list-units --plain --no-legend --state=active,activating 'sicherung-*.service' | grep -cv aufgewacht)" != 0 ] || return 0; sleep 2; done; }
zahl() { restic -r "$A" snapshots --no-lock --json --tag "$1" | python3 -c 'import json,sys; print(len(json.load(sys.stdin)))'; }
summe() { (cd "$1/Dokumente" && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum); }
case "$1" in
  vor) ruhe; rm -rf "$H/abbruch" /root/abbruch "$H/Dokumente/strom" "$H/Dokumente/viel.bin"; install -d -o test "$H/abbruch"; tar xzf /root/strom.tar.gz -C "$H/abbruch"; chown -R test: "$H/abbruch"
    runuser -l test -c "export RESTWELL_SPRACHE=de XDG_RUNTIME_DIR=/run/user/$(id -u test); bash abbruch/restwell-main/paket/install.sh" < /dev/null 2>&1 | grep Installiert || exit 1
    echo de > /etc/sicherung/sprache; restic -r "$A" unlock > /dev/null; restic -r "$A" forget --group-by host,tags --keep-last 1 --prune > /dev/null; chown -R sicherung: "$A"
    sed -i '/^ETAPPE_PLATTE=/d' /etc/sicherung/sicherung.conf; echo ETAPPE_PLATTE=100000000 >> /etc/sicherung/sicherung.conf      # Zwischenstand alle 100 MB
    mkdir "$H/Dokumente/strom"; for i in {1..12}; do head -c 50000000 /dev/urandom > "$H/Dokumente/strom/$i"; done; chown -R test: "$H/Dokumente/strom"; sync ;;
  bis) # bis der zweite Zwischenstand da ist und der nächste Teil läuft
    systemctl reset-failed "$D" 2>/dev/null; systemctl start --no-block "$D"
    for _ in {1..600}; do [ "$(find "$A/snapshots" -type f -newer /root/strom.sh | wc -l)" -lt 2 ] || break; sleep 0.1; done
    for _ in {1..100}; do if pgrep -f 'restic backup.*home-teil' > /dev/null; then echo laeuft; exit 0; fi; sleep 0.1; done ;;
  sofort) echo "Sperren $(find "$A/locks" -type f | wc -l), Zwischenstände $(zahl home-teil)"; ruhe; systemctl start "$D"; echo "Ergebnis $(systemctl show -p Result --value "$D")"
    echo "Zwischenstände $(zahl home-teil), Sperren $(find "$A/locks" -type f | wc -l), unbestätigt $(zahl home,unbestaetigt)"
    journalctl -u "$D" -b -o cat --no-pager | grep -E 'Alte Sperren|fertig|FEHL' ;;
  danach) restic -r "$A" check --read-data 2>&1 | tail -n 1; rm -rf /root/abbruch; restic -r "$A" restore latest --tag home --target /root/abbruch > /dev/null 2>&1
    [ "$(summe "/root/abbruch$H")" = "$(summe "$H")" ] && echo "Dateien gleich"; rm -rf /root/abbruch "$H/Dokumente/strom"; sed -i '/^ETAPPE_PLATTE=/d' /etc/sicherung/sicherung.conf ;;
esac
I
vm root "$N" 'bash /root/strom.sh vor' || { echo "FEHLER  Vorbereitung"; exit 1; }
vm root "$N" 'touch /root/strom.sh'; soll "mitten in einem Zwischenstand" "$(vm root "$N" 'bash /root/strom.sh bis')" laeuft
vm qmp "$N" '{"execute":"quit"}' > /dev/null; sleep 2; vm an "$N" || exit 1
a="$(vm root "$N" 'bash /root/strom.sh sofort' 2>&1)"; echo "$a"
soll "nächster Lauf" "$a" "Ergebnis success"; soll "aufgeräumt" "$a" "Zwischenstände 0, Sperren 0, unbestätigt 0"
a="$(vm root "$N" 'bash /root/strom.sh danach' 2>&1)"; soll "Archiv heil, alles gelesen" "$a" "no errors were found"; soll "zurückgeholt und gleich" "$a" "Dateien gleich"
echo "ENDE rc $rc"
