#!/usr/bin/env bash
# Eine gescheiterte Abfrage heißt nie „nichts da“. Vor dem Formatieren, Abschalten, Aushängen und Schlafengehen scheitert hier jede einzelne. Alles ist nachgestellt: Kein Befehl
# trifft etwas Echtes. wipefs, sfdisk, mkfs und umount schreiben nur auf, dass sie gerufen wurden.
# shellcheck disable=SC1090,SC2034      # benutzt wird alles in den eingelesenen Funktionen
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")/../paket" || exit 1
T="$(mktemp -d)"; trap 'rm -rf "${T:?}"' EXIT; rc=0
soll() { if [ "$2" = "$3" ]; then echo "ok $1"; else echo "FEHLER $1: \"$2\" statt \"$3\""; rc=1; fi; }
funktion() { local d="$1" f; shift; for f in "$@"; do sed -n "/^$f() {/,/^}/p" "$d" | grep . || echo "echo 'FEHLER: $f fehlt in $d'"; done; }
einzeln() { grep "^$2() {.*}\$" "$1" || echo "echo 'FEHLER: $2 fehlt in $1'"; }
txt() { printf '%s' "$1"; }; sag() { :; }; sleep() { :; }; sync() { :; }
fehler() { echo "$1" > "$T/grund"; exit 1; }
source <(funktion gemeinsam.sh auftraege eingehaengt; funktion verwalten.sh formatieren nichts_laeuft)
ruf() { echo "$1" >> "$T/gerufen"; }; gerufen() { if [ -e "$T/gerufen" ]; then sort -u "$T/gerufen" | xargs; else echo nichts; fi; rm -f "$T/gerufen"; }

echo "--- eingehaengt: ja, nein und unbekannt"
printf '%s\n' '30 1 8:1 / / rw - ext4 /dev/x rw' '31 30 8:2 / /mnt/mit\040Leer\134zeichen rw - ext4 /dev/y rw' > "$T/mounts"; export MOUNTINFO="$T/mounts"
e() { eingehaengt "$1" 2>/dev/null; echo $?; }
soll "eingehängt, auch mit Sonderzeichen" "$(e /)$(e '/mnt/mit Leer\zeichen')" 00; soll "nicht eingehängt" "$(e /mnt)$(e '/mnt/mit')" 11
: > "$T/leer"; soll "nichts zu lesen: unbekannt" "$(MOUNTINFO="$T/leer" e /)$(MOUNTINFO="$T/fehlt" e /)" 22

echo "--- Formatieren. Jede gescheiterte Abfrage gibt vorher schon etwas aus, das gültig aussieht"
for b in wipefs sfdisk udevadm mkfs.ext4; do eval "$b() { ruf $b; }"; done; blkid() { echo 1234-ab; }; LAUFW=""; alle_laufwerke() { echo /; [ "$LAUFW" != eigene ]; }; cut() { echo /; }; mountpoint() { [ "$2" = / ]; }
LSBLK=""; GREP=""; EXTERNE=("alt|aaaa-1|home"); I_WO=bbbb-2; ORTE=""; ARTEN=$'disk\npart'; KENN="cccc-3 dddd-4"
lsblk() { case "$*" in *SERIAL*) echo "/dev/sdx S1 disk"; [ "$LSBLK" != serie ] ;; *MOUNTPOINTS*) printf '%s\n' "$ORTE"; [ "$LSBLK" != orte ] ;;
  *TYPE*) [ "$LSBLK" = leer ] || printf '%s\n' "$ARTEN"; [ "$LSBLK" != arten ] ;; *PARTUUID*) printf '%s\n' "$KENN"; [ "$LSBLK" != kennungen ] ;; esac; }
grep() { case "$*" in */etc/fstab) [ "$GREP" != kaputt ] || return 2; return "${FSTAB:-1}" ;; */etc/sicherung/laufwerke) return 1 ;; *) command grep "$@" ;; esac; }
formatiert() { ( formatieren neu S1 ) > /dev/null 2>&1; gerufen; }
# Das Gerät gibt es nicht, deshalb endet es ohne Störung nach der Partitionierung. Darauf kommt es nicht an: wipefs ist die Grenze
soll "ohne Störung: wird gelöscht" "$(formatiert)" "sfdisk udevadm wipefs"
for LSBLK in serie orte arten leer kennungen; do soll "Abfrage scheitert ($LSBLK): nichts gelöscht" "$(formatiert)" nichts; done; LSBLK=""
LAUFW=eigene; soll "Liste der Laufwerke nur zum Teil gelesen: nichts gelöscht" "$(formatiert)" nichts; LAUFW=""
GREP=kaputt; soll "fstab nicht lesbar: nichts gelöscht" "$(formatiert)" nichts; GREP=""; FSTAB=0; soll "steht in der fstab: nichts gelöscht" "$(formatiert)" nichts; FSTAB=1
ORTE=$'\n/mnt/x'; soll "eingehängt: nichts gelöscht" "$(formatiert)" nichts; ORTE=""; ARTEN=$'disk\ncrypt'; soll "verschlüsselt geöffnet: nichts gelöscht" "$(formatiert)" nichts; ARTEN=$'disk\npart'
KENN="AAAA-1 x"; soll "schon eine Sicherungsplatte: nichts gelöscht" "$(formatiert)" nichts; KENN="bbbb-2 x"; soll "die interne: nichts gelöscht" "$(formatiert)" nichts; KENN="cccc-3 dddd-4"; unset -f grep cut

echo "--- Läuft etwas?"
SYS=""; systemctl() { [ "$SYS" != kaputt ] || return 1; printf '%s' "${SYS:+$SYS loaded active running x$'\n'}"; }
: > "$T/sperre"; LIB="$T"; : > "$T/verwalten.sh"
allein() { ( exec 6>> "$T/sperre" 255< "$T/verwalten.sh"; exec 7>> "$T/sperre"; if [ "${1:-}" = belegt ]; then command flock -s 7; fi; flock() { case "$*" in "-w 20 6") command flock -n 6 ;; *) command flock "$@" ;; esac; }
  unset RESTWELL_UMSCHALTEN; "$(type -P bash)" -c : ; nichts_laeuft; echo allein ) 2>/dev/null || echo abgelehnt; }
# Diese Shell läuft nicht aus verwalten.sh, deshalb gilt der Vergleich der Fassung hier immer als gut
source <(funktion verwalten.sh nichts_laeuft | sed 's#\[ "/proc/$$/fd/255" -ef "$LIB/verwalten.sh" \]#true#')
soll "nichts läuft" "$(allein)" allein; SYS=sicherung-cloud-takt.service; soll "der Takt zählt nicht" "$(allein)" allein; SYS=sicherung-cloud.service; soll "ein Upload läuft" "$(allein)" abgelehnt
SYS=kaputt; soll "Abfrage scheitert: gilt als laufend" "$(allein)" abgelehnt; SYS=""; soll "ein anderer hält die Sperre" "$(allein belegt)" abgelehnt

echo "--- Externe Platte"
source <(funktion helfer.sh leeren beschaeftigt stilllegen extern_loesen extern_fertig niemand_da; einzeln helfer.sh laeuft)
SYS=kaputt; soll "Abfrage scheitert: Platte gilt als benutzt" "$(beschaeftigt && echo ja)" ja; SYS=""; soll "nichts läuft: frei" "$(beschaeftigt || echo nein)" nein
geraet() { echo /dev/sdx1; }; blockdev() { ruf abgeschaltet; }; WAS=""
lsblk() { case "$*" in *PKNAME*) [ "$WAS" != name ] || return 1; echo sdx ;; *MOUNTPOINTS*) printf '%s\n' "$ORTE"; [ "$WAS" != orte ] ;; *TYPE*) [ "$WAS" != arten ] || return 1; printf '%s\n' "$ARTEN" ;; esac; }
ab() { ( eval "$(declare -f stilllegen | sed 's#/sys/block#'"$T"'/sys#')"; stilllegen x ) > /dev/null 2>&1; gerufen; }; mkdir -p "$T/sys/sdx/device"
soll "ohne Störung: wird abgeschaltet" "$(ab)" abgeschaltet; for WAS in name orte arten; do soll "Abfrage scheitert ($WAS): bleibt an" "$(ab)" nichts; done; WAS=""; ORTE=/mnt/x; soll "noch eingehängt: bleibt an" "$(ab)" nichts; ORTE=""
EXT=/run/probe-extern; RUN="$T"; umount() { return 1; }; veracrypt() { :; }; los() { echo x > "$T/extern-name"; extern_loesen; echo "$? $([ -e "$T/extern-name" ] && echo gemerkt)"; }
soll "nicht mehr eingehängt: gelöst" "$(los)" "0 "; soll "nicht feststellbar: gilt als eingehängt" "$(MOUNTINFO="$T/fehlt" los 2>/dev/null)" "1 gemerkt"
meldung() { echo "$1" >> "$T/meldung"; }; echo x > "$T/extern-name"; ( MOUNTINFO="$T/fehlt"; extern_fertig ) 2>/dev/null; soll "  und niemand sagt, sie dürfe heraus" "$(cat "$T/meldung")" fehler

umount() { ruf ab; sed -i 2d "$T/mounts"; }; mountpoint() { [ "$MP" = ja ]; }; MP=nein; le() { ( leeren "$1" ) 2>/dev/null; echo "$? $(gerufen)"; }
soll "Aushängen: nichts da" "$(le /nirgends)" "0 nichts"; soll "  eingehängt: wird gelöst" "$(le '/mnt/mit Leer\zeichen')" "0 ab"; soll "  nicht feststellbar, und mountpoint sagt nein: gilt nicht als gelöst" "$(MOUNTINFO="$T/fehlt" le /mnt)" "1 nichts"

echo "--- Schlafen gehen"
W=""; loginctl() { case "$*" in list-sessions*) echo "1 x"; [ "$W" != liste ] ;; *Class*) [ "$W" != art ] || return 1; echo user ;; *Remote*) [ "$W" != fern ] || return 1; echo no ;; *Type*) [ "$W" != typ ] || return 1; echo wayland ;;
  *LockedHint*) [ "$W" != gesperrt ] || return 1; echo yes ;; esac; }
eval "$(declare -f niemand_da | sed 's#/run/sicherung-geweckt#'"$T"'/geweckt#')"; : > "$T/geweckt"
soll "gesperrt, niemand da: darf schlafen" "$(niemand_da && echo ja)" ja; for W in liste art fern typ gesperrt; do soll "Abfrage scheitert ($W): bleibt an" "$(niemand_da || echo nein)" nein; done; W=""; SYS=kaputt; soll "Wecker unbekannt: bleibt an" "$(niemand_da || echo nein)" nein
echo "--- Eigener Ordner als Quelle"
mkdir -p "$T/bin" "$T/ordner"; printf '#!/bin/bash\necho "/ ext4"; exit 1\n' > "$T/bin/findmnt"; chmod 755 "$T/bin/findmnt"; cp sicherung.conf "$T/konf"; cp "$T/konf" "$T/konf-vorher"
python3 -I konfig.py "$T/konf" ordner probe "$T/ordner" > /dev/null 2>&1; a=$?; grep -c '"probe|' "$T/konf" > "$T/z"; cp "$T/konf-vorher" "$T/konf"; PATH="$T/bin:$PATH" python3 -I konfig.py "$T/konf" ordner probe "$T/ordner" > /dev/null 2>&1; b=$?
soll "ohne Störung eingetragen, Laufwerk unbekannt: nicht" "$a $(cat "$T/z") $b $(cmp -s "$T/konf" "$T/konf-vorher" && echo unverändert)" "0 1 1 unverändert"
echo "--- Abfrage ohne Härtung"
source <(funktion verwalten.sh sandbox); LIB="$T/lib"; HELFER=x; mkdir -p "$LIB"; systemctl() { return 1; }; systemd-run() { ruf "$([[ " $* " == *" User=sicherung "* ]] && echo gehaertet || echo offen)"; }
ab() { ( sandbox probe true ) > /dev/null 2>&1 < /dev/null; echo "$? $(gerufen)"; }
printf 'User=sicherung\nNoNewPrivileges=yes\n' > "$LIB/haertung.conf"; soll "Regeln da: läuft damit" "$(ab)" "0 gehaertet"; soll "  Lesefehler nach einem Teil: läuft nicht" "$(cat() { command cat "$@"; return 1; }; ab)" "1 nichts"
: > "$LIB/haertung.conf"; soll "  leer: läuft nicht" "$(ab)" "1 nichts"; rm "$LIB/haertung.conf"; soll "  fehlt: läuft nicht" "$(ab)" "1 nichts"
[ "$rc" != 0 ] || echo "alles in Ordnung"; exit "$rc"
