#!/usr/bin/env bash
# "sicherung.sh status": freier Platz der internen Platte kommt frisch von df, sonst bleibt der alte Wert.
# Läuft ohne root und ohne echte Platten: df, mountpoint, id und sudo sind Attrappen.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/../paket"
T="$(mktemp -d)"; trap 'rm -rf "${T:?}"' EXIT
mkdir -p "$T/bin" "$T/konf" "$T/anzeige" "$T/lib"
cp gemeinsam.sh texte.sh sprache.py "$T/lib/"
sed -e "s|^KONF_DIR=.*|KONF_DIR=$T/konf|; s|^ANZEIGE=.*|ANZEIGE=$T/anzeige|; s|^LIB=.*|LIB=$T/lib|" sicherung.sh > "$T/sicherung.sh"
attrappe() { printf '#!/bin/bash\n%s\n' "$2" > "$T/bin/$1"; chmod +x "$T/bin/$1"; }
attrappe id 'echo 1000'
attrappe sudo 'echo "$*" >> "$T/sudo"'
attrappe mountpoint '[ -e "$T/eingehaengt" ] && [ "${*: -1}" = "$(cat "$T/eingehaengt")" ]'
# shellcheck disable=SC2016
attrappe df 'echo "$*" >> "$T/df"; [ ! -e "$T/df-kaputt" ] || { cat "$T/df-kaputt"; exit 1; }
printf "Filesystem Size Used Avail Use%% Mounted on\n/dev/x 100G 40G 60G ${BELEGT:-40}%% /x\n"'
export T PATH="$T/bin:$PATH" XDG_STATE_HOME="$T/eigenes"
alt="Frei: 1G von 100G (99% belegt)"; neu="Frei: 60G von 100G (40% belegt)"
pruefe() {   # pruefe WAS INTERN ERREICHBAR PLATZ [cloud]
  local bekommen
  printf 'QUELLEN=()\nEXTERNE=("aussen|11-22|home")\nINTERN="%s"\n' "$2" > "$T/konf/sicherung.conf"
  for d in status status-cloud; do
    printf '{"erreichbar": %s, "platz": "%s", "externe": []}' "${VORHER:-true}" "$alt" > "$T/anzeige/$d.json"
  done
  rm -f "$T/df" "$T/sudo"
  bekommen="$(bash "$T/sicherung.sh" status "${@:5}" | python3 -Ic 'import json,sys; s=json.load(sys.stdin); print(s["erreichbar"], s["platz"])')"
  [ "$bekommen" = "$3 $4" ] || { echo "$1: erwartet \"$3 $4\", bekommen \"$bekommen\""; exit 1; }
  [ -n "${HELFER_OK:-}" ] || [ ! -s "$T/sudo" ] || { echo "$1: Helfer aufgerufen: $(cat "$T/sudo")"; exit 1; }
}
kein_df() { [ ! -e "$T/df" ] || { echo "$1: df wurde aufgerufen: $(cat "$T/df")"; exit 1; }; }

echo /mnt/platte > "$T/eingehaengt"
pruefe "frischer Wert ersetzt den alten" "h|/mnt/platte|home" True "$neu"
[ "$(cat "$T/df")" = "-h /mnt/platte" ] || { echo "df falsch aufgerufen: $(cat "$T/df")"; exit 1; }
BELEGT=90 pruefe "Warnung bei wenig Platz" "h|/mnt/platte|home" True "⚠️ WENIG PLATZ: 60G von 100G frei (90% belegt)"
pruefe "Systemplatte" "h|system|home" True "$neu"
# Der abgelegte Zustand widerspricht der eingehängten Platte: einmal auffrischen lassen, danach eine Minute Ruhe
HELFER_OK=1 VORHER=false pruefe "nicht erreichbar" "h|/mnt/platte|home" False "$alt"
grep -q 'starten status$' "$T/sudo" 2>/dev/null || { echo "nicht erreichbar: kein Auffrischen verlangt"; exit 1; }
VORHER=false pruefe "nicht erreichbar, gerade erst gefragt" "h|/mnt/platte|home" False "$alt"
pruefe "Cloud bleibt unverändert" "h|/mnt/platte|home" True "$alt" cloud; kein_df "Cloud"
pruefe "keine interne Platte" "" True "$alt"; kein_df "keine interne Platte"
pruefe "ausgehängt" "h|/mnt/andere|home" False "$alt"; kein_df "ausgehängt"
pruefe "vom Helfer eingehängt, nicht einsehbar" "h|11-22|home" True "$alt"; kein_df "nicht einsehbar"
echo /run/sicherung/intern > "$T/eingehaengt"
pruefe "vom Helfer eingehängt, einsehbar" "h|11-22|home" True "$neu"
echo /mnt/platte > "$T/eingehaengt"
: > "$T/df-kaputt"; pruefe "df scheitert" "h|/mnt/platte|home" True "$alt"
rm "$T/df-kaputt"; attrappe df 'echo Unsinn'; pruefe "df liefert Unsinn" "h|/mnt/platte|home" True "$alt"
