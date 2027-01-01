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

# "sicherung.sh cloud-nachsehen": erst das Internet, dann den Speicher. Ohne Internet wird er gar nicht erst gefragt
attrappe sudo 'echo "$*" >> "$T/sudo"; [ ! -e "$T/dienst-kaputt" ] || exit 1; [ ! -s "$T/danach" ] || cp "$T/danach" "$T/anzeige/status-cloud.json"'
printf 'import os, sys\nopen(os.environ["T"] + "/netz", "a").write(sys.argv[1] + "\\n")\nsys.exit(os.path.exists(os.environ["T"] + "/offline"))\n' > "$T/lib/netz.py"
printf 'QUELLEN=()\nEXTERNE=()\nINTERN=""\nCLOUD_ARCHIV="sftp:storagebox:x"\n' > "$T/konf/sicherung.conf"
nachsehen() {   # nachsehen WAS WIRT DANACH RÜCKGABE TEXT INTERNET_GEPRÜFT SPEICHER_GEFRAGT
  local rc=0 aus; rm -f "$T/sudo" "$T/netz"
  printf '{"erreichbar": false, "wirt": "%s", "externe": []}' "$2" > "$T/anzeige/status-cloud.json"; if [ -n "${VORHER:-}" ]; then echo "$VORHER" > "$T/anzeige/status-cloud.json"; fi; printf '%s' "$3" > "$T/danach"
  aus="$(bash "$T/sicherung.sh" cloud-nachsehen ${KURZ:+kurz})" || rc=$?
  aus="$rc|$(grep -c "$5" <<< "$aus" || true)|$(cat "$T/netz" 2>/dev/null)|$(grep -c 'starten status-cloud$' "$T/sudo" 2>/dev/null || true)"
  [ "$aus" = "$4|1|$6|$7" ] || { echo "$1: erwartet \"$4|1|$6|$7\", bekommen \"$aus\""; exit 1; }
}
W=box.example.org
nachsehen "wieder da" $W '{"erreichbar": true}' 0 'ist erreichbar' $W 1
nachsehen "antwortet nicht" $W '{"erreichbar": false, "grund": "verbindung"}' 1 'antwortet nicht' $W 1
nachsehen "anderes Passwort" $W '{"erreichbar": false, "grund": "passwort"}' 1 'anderes Passwort' $W 1
nachsehen "Liste unlesbar" $W '{"erreichbar": false, "grund": "liste"}' 1 'Liste der Sicherungsstände' $W 1
nachsehen "Adresse unbekannt: gleich fragen" "" '{"erreichbar": true}' 0 'ist erreichbar' "" 1
nachsehen "Zahlenadresse: gleich fragen" 192.0.2.7 '{"erreichbar": true}' 0 'ist erreichbar' "" 1
nachsehen "Auffrischen misslungen" $W 'kaputt' 1 'antwortet nicht' $W 1
nachsehen "einzelne Stände unlesbar" $W '{"erreichbar": true, "grund": "liste"}' 1 'Liste der Sicherungsstände' $W 1
# Ein Ergebnis von früher zählt nicht, auch nicht, wenn darin „erreichbar“ steht
G='{"erreichbar": true, "wirt": "box.example.org", "externe": []}'
VORHER="$G" nachsehen "Dienst legt nichts Neues ab" $W '' 1 'konnte gerade nicht nachsehen' $W 1
touch "$T/dienst-kaputt"; VORHER="$G" nachsehen "Dienst startet nicht" $W '' 1 'konnte gerade nicht nachsehen' $W 1; rm "$T/dienst-kaputt"
# DNS ist nur ein Hinweis: Der Speicher kann auch ohne erreichbar sein, zum Beispiel über VPN
touch "$T/offline"; KURZ=1 nachsehen "kein Internet, kurz" $W '{"erreichbar": true}' 3 'ließ sich nicht bestätigen' $W ""
nachsehen "DNS geht nicht, der Speicher schon" $W '{"erreichbar": true}' 0 'ist erreichbar' $W 1
nachsehen "beides geht nicht" $W '{"erreichbar": false, "grund": "verbindung"}' 3 'Internetverbindung ließ sich nicht' $W 1
