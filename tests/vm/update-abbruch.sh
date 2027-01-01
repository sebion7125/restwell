#!/usr/bin/env bash
# Auf diesem Rechner, nach distribution.sh in der VM: Strom weg mitten in einem Update, an mehreren Stellen, dazu eine dauerhaft volle Systemplatte über zwei Neustarts.
# Nach jedem Hochfahren muss ohne Zutun ganz die alte oder ganz die neue Fassung da sein, und danach wird gesichert.
#   update-abbruch.sh NAME PAKET.tar.gz      VM_ORDNER wie bei vm.sh
set -uo pipefail
cd "$(dirname "$0")" || exit 1; N="${1:?}"; vm() { bash vm.sh "$@"; }; rc=0
soll() { if [[ "$2" == *"$3"* ]]; then echo "ok      $1"; else echo "FEHLER  $1: erwartet \"$3\", bekommen: ${2:0:500}"; rc=1; fi; }
vm hin "$N" "$2" /root/update.tar.gz
vm root "$N" 'cat > /root/update.sh' <<'I'
[ "$(uname -n)" = testrechner ] || exit 1
P=/usr/local/lib/sicherung; U=/etc/systemd/system; H="$(echo ~test)"; E="$H/abbruch/restwell-main/paket"; export RESTIC_PASSWORD=geheim-nur-test; A=/var/lib/sicherung/archiv/restic-archiv
ruhe() { for _ in {1..90}; do [ "$(systemctl list-units --plain --no-legend --state=active,activating 'sicherung-*.service' | grep -cv aufgewacht)" != 0 ] || return 0; sleep 2; done; }
los() { runuser -l test -c "export RESTWELL_SPRACHE=de XDG_RUNTIME_DIR=/run/user/$(id -u test); bash abbruch/restwell-main/paket/install.sh" < /dev/null; }
case "$1" in
  vor) # vor KENNZEICHEN: ein Paket, dessen Programme und Dienste alle dieses Kennzeichen tragen
    ruhe; rm -rf "${H:?}/abbruch"; install -d -o test "$H/abbruch"; tar xzf /root/update.tar.gz -C "$H/abbruch"
    for f in "$E"/*.{sh,py}; do echo "# Kennzeichen $2" >> "$f"; done; sed -i "s/^Description=Restwell: /&$2 /; s/Description=Restwell: %s/Description=Restwell: $2 %s/" "$E/dienste.sh"; echo "Fassung $2, Stand 1.1.2027" > "$E/fassung"; chown -R test: "$H/abbruch"; sync ;;
  los) los 2>&1 | tail -n 3 ;;
  warten) # warten MUSTER: startet das Update und meldet, sobald es MUSTER gibt
    setsid bash /root/update.sh los > /root/update.log 2>&1 < /dev/null & for _ in {1..30000}; do if compgen -G "$2" > /dev/null; then echo da; exit 0; fi; sleep 0.002; done ;;
  fuellen) n=0; mkdir -p /var/tmp/.fueller; for g in 1G 100M 10M 1M 64K 4K; do while fallocate -l "$g" "/var/tmp/.fueller/$((++n))" 2>/dev/null; do :; done; done; dd if=/dev/zero of=/var/tmp/.fueller/rest bs=4k 2>/dev/null; sync; df -k --output=avail / | tail -n 1 ;;
  leeren) rm -rf /var/tmp/.fueller; sync ;;
  lage) ruhe; echo "Programme $(tail -qn 1 "$P"/*.{sh,py} | grep -o 'Kennzeichen .*' | sort -u | paste -sd ,), Dienste $(sed -n 's/^Description=Restwell: \([0-9]*\) .*/\1/p' "$U"/{sicherung,datensicherung}-*.{service,timer} 2>/dev/null | sort -u | paste -sd ,)"
    echo "offen: $(find "$P/unfertig" "$P.alt" 2>/dev/null | wc -l)" ;;
  sichern) systemctl reset-failed sicherung-taeglich 2>/dev/null; systemctl start sicherung-taeglich; echo "Ergebnis $(systemctl show -p Result --value sicherung-taeglich)"; restic -r "$A" check --no-lock 2>&1 | tail -n 1 ;;
  staende) restic -r "$A" snapshots --no-lock --json | python3 -c 'import json,sys; print(len([s for s in json.load(sys.stdin) if "home" in s["tags"]]))' ;;
esac
I
in_vm() { vm root "$N" "bash /root/update.sh $*" 2>&1; }
strom_weg() { vm qmp "$N" '{"execute":"quit"}' > /dev/null; sleep 2; vm an "$N" || exit 1; }
in_vm vor 101; soll "Ausgangsstand eingerichtet" "$(in_vm los)$(in_vm lage)" "Programme Kennzeichen 101, Dienste 101"
k=101
for stelle in /usr/local/lib/sicherung.neu/paket/fassung /etc/systemd/system/sicherung-taeglich.service.neu /usr/local/lib/sicherung/unfertig /usr/local/lib/sicherung/dienste-offen; do
  neu=$((k + 1)); in_vm vor "$neu"; soll "Strom weg bei ${stelle##*/}" "$(in_vm warten "$stelle")" da; strom_weg; a="$(in_vm lage)"; echo "        $a" | paste -sd ' '
  if [[ "$a" == *"Programme Kennzeichen $neu, Dienste $neu"* ]]; then soll "  ganz die neue Fassung, nichts offen" "$a" "offen: 0"; else soll "  ganz die alte Fassung, nichts offen" "$a" "Programme Kennzeichen $k, Dienste $k"$'\n'"offen: 0"; fi
  a="$(in_vm sichern)"; soll "  danach wird gesichert" "$a" "Ergebnis success"; soll "  Archiv in Ordnung" "$a" "no errors were found"
  soll "  zweiter Anlauf: wird fertig" "$(in_vm los)$(in_vm lage)" "Programme Kennzeichen $neu, Dienste $neu"$'\n'"offen: 0"; k=$neu
done
# Die Systemplatte bleibt über zwei Neustarts voll
davor="$(in_vm staende)"; in_vm vor $((k + 1)); echo "        noch frei: $(in_vm fuellen) KB"
for i in 1 2; do strom_weg; a="$(in_vm lage)"; soll "Systemplatte voll, Neustart $i: Programme ganz" "$a" "Programme Kennzeichen $k, Dienste $k"; soll "  Update ändert nichts" "$(in_vm los)$(in_vm lage)" "Programme Kennzeichen $k, Dienste $k"; in_vm sichern > /dev/null
  if [ "$(in_vm staende)" -ge "$davor" ]; then echo "ok        alle früheren Sicherungsstände noch da"; else echo "FEHLER  Sicherungsstände fehlen"; rc=1; fi; done
in_vm leeren; soll "wieder Platz: Update wird fertig" "$(in_vm los)$(in_vm lage)" "Programme Kennzeichen $((k + 1)), Dienste $((k + 1))"$'\n'"offen: 0"; a="$(in_vm sichern)"; soll "  und gesichert wird auch" "$a" "Ergebnis success"; soll "  Archiv in Ordnung" "$a" "no errors were found"
echo "ENDE rc $rc"; exit "$rc"
