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
source <(sed -n '/^laeuft()/p; /^gerade_beendet()/,/^}/p; /^abgewartet()/,/^}/p; /^takt()/,/^}/p; /^cloud_takt()/,/^}/p' helfer.sh)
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

# Tempolimit: Der Takt startet die Cloud nur neu, wenn der laufende Upload ein anderes Limit benutzt als das jetzt gültige
RUN="$T"; STATUS_DIR="$T"; limit_jetzt() { echo 450; }; cloud_grund_merken() { :; }; cloud_los() { :; }; nur_einmal() { :; }
phase() { echo '{}' > "$FORT"; }
eval "$(declare -f systemctl | sed '1s/systemctl/attrappe/')"; systemctl() { case "$*" in stop*) echo ja > "$T/stop" ;; *) attrappe "$@" ;; esac; }
eval "$(sed -n '/^cloud_takt()/,/^}/p' helfer.sh | sed 's|/var/lib/sicherung/status|$T|g')"
neustart() {   # neustart WAS ERWARTET (ja|nein)
  rm -f "$T/stop"; cloud_takt >/dev/null
  [ "$([ -e "$T/stop" ] && echo ja || echo nein)" = "$2" ] || { echo "$1: Neustart erwartet $2"; exit 1; }
}
zustand=activating; echo 0 > "$T/cloud-limit"; echo '{}' > "$T/fortschritt-cloud.json"
neustart "Limit wechselt während des Uploads" ja
rm -f "$T/fortschritt-cloud.json"
anfang="$(awk '/^  nur_einmal -cloud/ {an=1} an {print} an && /phase / {exit}' "${DIENST:-dienst.sh}" | sed 's/; vorbereiten$//')"; [ -n "$anfang" ] || { echo "Anfang von lauf_cloud nicht gefunden"; exit 1; }
eval "$anfang"; [ -e "$T/fortschritt-cloud.json" ] || { echo "Vorbereitung nicht nachgestellt"; exit 1; }
neustart "bereitet noch vor, voriger Lauf hatte ein anderes Limit" nein
echo 450 > "$T/cloud-limit"; neustart "lädt mit dem richtigen Limit" nein
echo "alles in Ordnung"
