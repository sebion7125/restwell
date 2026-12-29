#!/usr/bin/env bash
# Ältere Fassungen fremder Programme: Mindestversionen und die Meldungen von restic vor 0.17 (aufgezeichnet mit 0.16.4 auf Ubuntu 24.04).
# shellcheck disable=SC1091
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")/../paket" || exit 1
export RESTWELL_SPRACHE=de; source ./texte.sh; source ./gemeinsam.sh
T="$(mktemp -d)"; trap 'rm -rf "${T:?}"' EXIT; rc=0
ist() { [ "$2" = "$3" ] || { echo "FEHLER  $1: erwartet \"$3\", bekommen \"$2\""; rc=1; }; }
grund() { printf '%s\n' "$2" > "$T/f"; restic_grund "$1" "$T/f"; }
ort=$'\nIs there a repository at the following location?\nsftp:cloud:archiv'
ist "SFTP, kein Archiv" "$(grund 1 "Fatal: unable to open config file: Lstat: file does not exist$ort")" 10
ist "rclone, kein Archiv" "$(grund 1 "Fatal: unable to open config file: <config/> does not exist$ort")" 10
ist "Ordner, kein Archiv" "$(grund 1 "Fatal: unable to open config file: stat /x/config: no such file or directory$ort")" 10
ist "falsches Passwort" "$(grund 1 'Fatal: wrong password or no key found')" 12
ist "keine Verbindung" "$(grund 1 $'subprocess ssh: ssh: connect to host x port 23: Connection refused\nFatal: unable to open repository at sftp:x: unable to start the sftp session')" 1
ist "rclone, Zugang fehlt" "$(grund 1 'Fatal: unable to open repository at rclone:x:y: error talking HTTP to rclone: exit status 1')" 1
ist "Störung beim Lesen" "$(grund 1 "Fatal: unable to open config file: connection reset by peer$ort")" 1
for i in 0 10 12 124; do ist "neues restic, $i" "$(grund "$i" 'wrong password or no key found')" "$i"; done
alt() { if mindestens x "$1" "$2" >/dev/null; then echo neu; else echo alt; fi; }
ist "0.9.6 vor 0.16.0" "$(alt 0.9.6 0.16.0)" alt; ist "0.16.4" "$(alt 0.16.4 0.16.0)" neu; ist "0.16.0" "$(alt 0.16.0 0.16.0)" neu
ist "0.20.0" "$(alt 0.20.0 0.16.0)" neu; ist "3.12.3" "$(alt 3.12.3 3.9)" neu; ist "3.6.15" "$(alt 3.6.15 3.9)" alt; ist "unbekannt" "$(alt '' 3.9)" neu
ist "Meldung" "$(mindestens restic 0.12.1 0.16.0)" "restic ist zu alt: Vorhanden ist 0.12.1, nötig ist mindestens 0.16.0."
[ "$rc" = 0 ] && echo "versionen: alles in Ordnung"; exit "$rc"
