#!/usr/bin/env bash
# Wann holt der Takt die tägliche Sicherung nach? Prüft takt() aus helfer.sh, systemctl ist eine Attrappe.
# shellcheck disable=SC2034,SC2317
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/../paket"
T="$(mktemp -d)"; trap 'rm -rf "${T:?}"' EXIT
ANZEIGE="$T"; CLOUD_ARCHIV=""
# shellcheck source=/dev/null
source texte.sh
# shellcheck source=/dev/null
source <(sed -n '/^laeuft()/p; /^gerade_beendet()/,/^}/p; /^abgewartet()/,/^}/p; /^takt()/,/^}/p' helfer.sh)
systemctl() { case "$*" in *ActiveState*) echo "$zustand" ;; *InactiveEnterTimestamp*) echo "$ende" ;; start*) echo ja > "$T/start" ;; esac; }
gestartet() { date -d "$an minutes ago" +%s; }; an=600
laufwerke_da() { [ "$platten" = da ]; }
pruefe() {   # pruefe WAS ERWARTET (ja|nein)
  rm -f "$T/start"; takt >/dev/null
  [ "$([ -e "$T/start" ] && echo ja || echo nein)" = "$2" ] || { echo "$1: erwartet $2"; exit 1; }
}
vor() { LC_ALL=C date -d "$1 minutes ago" '+%a %Y-%m-%d %H:%M:%S %Z'; }
zustand=inactive; platten=da; ende="$(vor 60)"
pruefe "nichts offen" nein
touch -d '40 minutes ago' "$T/taeglich-offen"
pruefe "lange her abgebrochen" ja
ende="$(vor 1)"; pruefe "lief lange, eben abgebrochen" nein
ende="$(vor 16)"; pruefe "vor 16 Minuten abgebrochen" ja
ende=""; pruefe "nach einem Neustart" ja
platten=weg; pruefe "Laufwerke fehlen" nein; platten=da
zustand=activating; pruefe "läuft schon" nein; zustand=inactive
touch "$T/taeglich-offen"; pruefe "eben erst begonnen" nein
touch -d '5 minutes ago' "$T/taeglich-offen"; an=2; pruefe "vor 5 Minuten begonnen, seitdem neu gestartet" ja
an=8; pruefe "vor 5 Minuten begonnen, ohne Neustart" nein
