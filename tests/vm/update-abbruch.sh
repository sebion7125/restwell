#!/usr/bin/env bash
# Auf diesem Rechner, nach distribution.sh in der VM: Strom weg mitten in einem Update, an festen Haltestellen, dazu Reparatur, die auch nach dem Neustart scheitert, zwei
# Updates zugleich und eine dauerhaft volle Systemplatte über zwei Neustarts.
# Nach jedem Hochfahren muss ohne Zutun ganz die alte oder ganz die neue Fassung da sein, und danach wird gesichert.
#   STELLEN="vor-tausch nach-tausch" update-abbruch.sh …   nur diese Haltestellen, ohne den Rest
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
  vor) # vor KENNZEICHEN: ein Paket, dessen Programme und Dienste alle dieses Kennzeichen tragen, mit Haltestellen. Sie gelten nur, solange es in /run die passende Datei gibt,
       # nach dem Ausschalten also nicht mehr
    ruhe; rm -rf "${H:?}/abbruch"; install -d -o test "$H/abbruch"; tar xzf /root/update.tar.gz -C "$H/abbruch"
    python3 -I - "$E" <<'PY' || exit 1
import sys
def halt(name): return f'if [ -e /run/halt-{name} ]; then : > /run/steht; while :; do sleep 1; done; fi\n'
def ein(datei, stelle, name, danach=False):
    p = f"{sys.argv[1]}/{datei}"; t = open(p, encoding="utf-8").read()
    assert t.count(stelle) == 1, (name, t.count(stelle))
    open(p, "w", encoding="utf-8").write(t.replace(stelle, stelle + halt(name) if danach else halt(name) + stelle))
ein("einrichten.sh", "if ! RESTWELL_EINSTELLUNGEN=", "ordner-bereit")
ein("einrichten.sh", "umschalten || { sag", "alles-bereit")
ein("einrichten.sh", "  python3 -Ic 'import sys\nsys.path.insert(0, sys.argv[1]); sys.dont_write_bytecode = True\nimport dateien\ndateien.umbenennen(sys.argv[2], sys.argv[3], dateien.TAUSCHEN)' \"$PWD\" \"$NEU\" \"$LIB\"", "vor-tausch")
p = sys.argv[1] + "/einrichten.sh"; t = open(p, encoding="utf-8").read(); a = "dateien.TAUSCHEN)' \"$PWD\" \"$NEU\" \"$LIB\""; i = t.index(a); j = t.rindex("  python3 -Ic", 0, i)
open(p, "w", encoding="utf-8").write(t[:j] + "  [ -e /run/kein-tausch ] || python3 -Ic" + t[j + 13:])      # als könnte das Dateisystem es nicht
ein("einrichten.sh", "  if ! mv -T \"$NEU\" \"$LIB\"; then", "zwischen-zwei-schritten")
ein("einrichten.sh", "if ! RESTWELL_UMSCHALTEN=gehalten", "nach-tausch")
ein("einrichten.sh", "# Klappt das nicht ganz, bleibt dienste-offen liegen", "dienste-offen")
ein("abschliessen.sh", "    while IFS= read -r z; do\n", "halb-umbenannt", True)
p = sys.argv[1] + "/abschliessen.sh"; t = open(p, encoding="utf-8").read(); open(p, "w", encoding="utf-8").write(t.replace("if [ -e /run/halt-halb-umbenannt ]", 'n=$((${n:-0} + 1)); if [ "$n" = 9 ] && [ -e /run/halt-halb-umbenannt ]'))
PY
    for f in "$E"/*.{sh,py}; do echo "# Kennzeichen $2" >> "$f"; done; sed -i "s/^Description=Restwell: /&$2 /; s/Description=Restwell: %s/Description=Restwell: $2 %s/" "$E/dienste.sh"; echo "Fassung $2, Stand 1.1.2027" > "$E/fassung"; chown -R test: "$H/abbruch"; sync ;;
  los) los 2>&1 | tail -n 3 ;;
  zwei) # zwei Updates zugleich
    los > /root/eins.log 2>&1 & los > /root/zwei.log 2>&1; wait; echo "abgelehnt $(cat /root/eins.log /root/zwei.log | grep -c 'gerade schon installiert'), fertig $(cat /root/eins.log /root/zwei.log | grep -c 'Installiert: ')" ;;
  bis) # bis STELLE: startet das Update und meldet, wenn es dort steht. Dort bleibt es, bis der Strom weg ist
    rm -f /run/steht /run/halt-*; touch "/run/halt-$2"; [ "$2" != zwischen-zwei-schritten ] || touch /run/kein-tausch
    setsid bash /root/update.sh los > /root/update.log 2>&1 < /dev/null & for _ in {1..1800}; do if [ -e /run/steht ]; then sync; echo steht; exit 0; fi; sleep 0.1; done; tail -n 5 /root/update.log ;;
  stand) echo "ordner $([ -e "$P" ] && echo da || echo weg) neu $(grep -c "Kennzeichen $2\$" "$P/update.py" 2>/dev/null) unfertig $([ -e "$P/unfertig" ] && echo ja || echo nein) dienste $([ -e "$P/dienste-offen" ] && echo ja || echo nein) bereit $(find "$U" -maxdepth 1 -name '*.neu' | wc -l | sed 's/^[1-9].*/ja/')" ;;
  fest) chattr +i "$U/sicherung-taeglich.service"; sync ;;
  los-fest) chattr -i "$U/sicherung-taeglich.service"; sync ;;
  vormerken) mkdir -p /etc/sicherung-ablage; echo '{"id": "test", "nr": 1, "was": "neu", "zustand": "vorbereitet", "versuche": 0, "teile": {}, "benutzer": "test"}' > /etc/sicherung-ablage/wartet; sha256sum < /etc/sicherung-ablage/wartet; sync ;;
  vorgemerkt) sha256sum < /etc/sicherung-ablage/wartet; journalctl -b -u datensicherung-zurueckdrehen -o cat --no-pager ;;
  vergessen) rm -f /etc/sicherung-ablage/wartet; sync ;;
  fuellen) n=0; mkdir -p /var/tmp/.fueller; for g in 1G 100M 10M 1M 64K 4K; do while fallocate -l "$g" "/var/tmp/.fueller/$((++n))" 2>/dev/null; do :; done; done; dd if=/dev/zero of=/var/tmp/.fueller/rest bs=4k 2>/dev/null; sync; df -k --output=avail / | tail -n 1 ;;
  leeren) rm -rf /var/tmp/.fueller; sync ;;
  # Ohne datensicherung-abschliessen.service: Er bringt ein unterbrochenes Update zu Ende und liegt deshalb als Einziger schon vor dem Umschalten bereit
  lage) ruhe; echo "Programme $(tail -qn 1 "$P"/*.{sh,py} | grep -o 'Kennzeichen .*' | sort -u | paste -sd ,), Dienste $(sed -n 's/^Description=Restwell: \([0-9]*\) .*/\1/p' $(find "$U" -maxdepth 1 \( -name 'sicherung-*.service' -o -name 'sicherung-*.timer' -o -name 'datensicherung-*.service' \) ! -name datensicherung-abschliessen.service) 2>/dev/null | sort -u | paste -sd ,)"
    echo "offen: $(find "$P/unfertig" "$P/dienste-offen" "$P.alt" "$P".bisher-* -maxdepth 0 2>/dev/null | wc -l)" ;;
  # Was ein Update vorbereitet hat, ehe der Strom weg war, gilt noch nicht und stört nicht. Das nächste Update räumt es weg
  reste) echo "Reste $(find "$P.neu" "$U" -maxdepth 1 \( -path "$P.neu" -o -name '*.neu' \) 2>/dev/null | wc -l)" ;;
  sichern) systemctl reset-failed sicherung-taeglich 2>/dev/null; systemctl start sicherung-taeglich; echo "Ergebnis $(systemctl show -p Result --value sicherung-taeglich)"; restic -r "$A" check --no-lock 2>&1 | tail -n 1 ;;
  staende) restic -r "$A" snapshots --no-lock --json | python3 -c 'import json,sys; print(*sorted(s["id"] for s in json.load(sys.stdin)))' ;;
esac
I
in_vm() { vm root "$N" "bash /root/update.sh $*" 2>&1; }
strom_weg() { vm qmp "$N" '{"execute":"quit"}' > /dev/null; sleep 2; vm an "$N" || exit 1; }
fehlen() { local s n=0; for s in $1; do [[ " $2 " == *" $s "* ]] || n=$((n + 1)); done; if [ -z "$1" ]; then echo "keine Stände zum Vergleichen"; else echo "fehlen $n"; fi; }      # wie viele der früheren Kennungen nicht mehr da sind
in_vm vor 101; soll "Ausgangsstand eingerichtet" "$(in_vm los)$(in_vm lage)" "Programme Kennzeichen 101, Dienste 101"
k=101
# Haltestelle, Zustand, der dort wirklich vorliegen muss, und was danach gilt
while IFS='|' read -r stelle zustand danach; do
  if [ -n "${STELLEN:-}" ] && [[ " $STELLEN " != *" $stelle "* ]]; then continue; fi
  neu=$((k + 1)); in_vm vor "$neu" < /dev/null; a="$(in_vm bis "$stelle" < /dev/null)"; soll "Update hält an: $stelle" "$a" steht; soll "  Zustand dort" "$(in_vm stand "$neu" < /dev/null)" "$zustand"
  strom_weg < /dev/null; a="$(in_vm lage < /dev/null)"; w=$k; [ "$danach" = alt ] || w=$neu; soll "  Strom weg, danach ganz die Fassung $danach, nichts offen" "$a" "Programme Kennzeichen $w, Dienste $w"$'\n'"offen: 0"
  a="$(in_vm sichern < /dev/null)"; soll "  danach wird gesichert" "$a" "Ergebnis success"; soll "  Archiv in Ordnung" "$a" "no errors were found"
  soll "  zweiter Anlauf: wird fertig" "$(in_vm los < /dev/null)$(in_vm lage < /dev/null)" "Programme Kennzeichen $neu, Dienste $neu"$'\n'"offen: 0"; soll "  nichts Vorbereitetes bleibt liegen" "$(in_vm reste < /dev/null)" "Reste 0"; k=$neu
done <<'L'
ordner-bereit|ordner da neu 0 unfertig nein dienste nein|alt
alles-bereit|ordner da neu 0 unfertig nein dienste nein bereit ja|alt
vor-tausch|ordner da neu 0 unfertig nein dienste nein bereit ja|alt
zwischen-zwei-schritten|ordner weg neu |alt
nach-tausch|ordner da neu 1 unfertig ja dienste ja bereit ja|neu
halb-umbenannt|ordner da neu 1 unfertig ja dienste ja bereit ja|neu
dienste-offen|ordner da neu 1 unfertig nein dienste ja bereit 0|neu
L
if [ -n "${STELLEN:-}" ]; then echo "---     nur die Haltestellen: $STELLEN"; echo "ENDE rc $rc"; exit "$rc"; fi
echo "--- Reparatur scheitert auch nach dem Neustart, und ein Austausch von Einstellungen ist vorgemerkt"
neu=$((k + 1)); in_vm vor "$neu"; soll "Update hält an" "$(in_vm bis nach-tausch)" steht; in_vm fest; wie="$(in_vm vormerken)"; strom_weg
for i in 1 2; do soll "Neustart $i: bleibt unfertig" "$(in_vm stand "$neu")" "neu 1 unfertig ja"; soll "  nichts wird gesichert" "$(in_vm sichern)" "Ergebnis exit-code"
  a="$(in_vm vorgemerkt)"; soll "  Austausch bleibt unverändert vorgemerkt" "$a" "$wie"; soll "  und sagt, worauf er wartet" "$a" "wartet, bis es fertig ist"; [ "$i" = 2 ] || strom_weg; done
in_vm vergessen; in_vm los-fest; strom_weg; soll "Ursache behoben: der nächste Neustart bringt es zu Ende" "$(in_vm lage)" "Programme Kennzeichen $neu, Dienste $neu"$'\n'"offen: 0"; soll "  danach wird gesichert" "$(in_vm sichern)" "Ergebnis success"; k=$neu
echo "--- Zwei Updates zugleich"
neu=$((k + 1)); in_vm vor "$neu"; soll "eines wird fertig, eines abgelehnt" "$(in_vm zwei)" "abgelehnt 1, fertig 1"; soll "  Ergebnis ganz" "$(in_vm lage)" "Programme Kennzeichen $neu, Dienste $neu"$'\n'"offen: 0"; k=$neu
echo "--- Die Systemplatte bleibt über zwei Neustarts voll"
davor="$(in_vm staende)"; in_vm vor $((k + 1)); echo "        noch frei: $(in_vm fuellen) KB"
for i in 1 2; do strom_weg; soll "Neustart $i: Programme ganz" "$(in_vm lage)" "Programme Kennzeichen $k, Dienste $k"; soll "  Update ändert nichts" "$(in_vm los)$(in_vm lage)" "Programme Kennzeichen $k, Dienste $k"; in_vm sichern > /dev/null
  soll "  jeder frühere Sicherungsstand ist noch da" "$(fehlen "$davor" "$(in_vm staende)")" "fehlen 0"; done
in_vm leeren; soll "wieder Platz: Update wird fertig" "$(in_vm los)$(in_vm lage)" "Programme Kennzeichen $((k + 1)), Dienste $((k + 1))"$'\n'"offen: 0"; a="$(in_vm sichern)"; soll "  und gesichert wird auch" "$a" "Ergebnis success"; soll "  Archiv in Ordnung" "$a" "no errors were found"
echo "ENDE rc $rc"; exit "$rc"
