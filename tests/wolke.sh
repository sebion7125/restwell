#!/usr/bin/env bash
# Was der Dienst über die Cloud ablegt: erreichbar oder nicht, und warum. restic und ssh sind Attrappen.
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")/../paket" || exit 1
T="$(mktemp -d)"; trap 'rm -rf "${T:?}"' EXIT
mkdir -p "$T/bin" "$T/konf/ssh" "$T/tmp"; export T PATH="$T/bin:$PATH"
printf '#!/bin/bash\necho "$*" >> "$T/restic"\n[ ! -e "$T/restic-haengt" ] || sleep 30; if [[ "$*" = *"list snapshots"* ]]; then cat "$T/namen" 2>/dev/null; exit; fi; cat "$T/aus"; cat "$T/fehler" >&2; exit "$(cat "$T/rc")"\n' > "$T/bin/restic"; chmod +x "$T/bin/restic"
printf '#!/bin/bash\n[ ! -e "$T/ssh-haengt" ] || sleep 30\n' > "$T/bin/ssh"; chmod +x "$T/bin/ssh"
funktion() { local f; for f in "${@:2}"; do sed -n "/^$f() /{/}\$/{p;b};:a;p;n;/^}/{p;b};ba}" "$1"; done; }
# shellcheck source=/dev/null
source <(funktion dienst.sh status status_ablegen staende_lesen arbeitsplatz_da cloud_vorbereiten cloud_wirt cloud_platz; funktion gemeinsam.sh restic_grund)
platz() { cat > /dev/null; echo platz; }; staende_zeiten() { echo '{"quellen": {}, "unvollstaendig": {}}'; }; abbruch() { echo "ABBRUCH $*"; exit 1; }
# shellcheck disable=SC2034
{ TMP="$T/tmp"; KONF_DIR="$T/konf"; STATUS_DIR="$T"; QUELLEN=(); EXTERNE=(); ALARM="$T/alarm"; SYSTEMTEIL="$T"; TELEGRAM_KONF="$T/tg"; I_NAME=""; I_ART=""; I_WO=""; I_QUELLEN=""; RCLONE_ORT="$T/rclone"; }
export CLOUD_ARCHIV=sftp:storagebox:ordner
printf 'Host storagebox\n  HostName box.example.org\n  User geheim\n  Port 23\n' > "$T/konf/ssh/config"
fall() {   # fall WAS RC AUSGABE FEHLERTEXT SOLL
  rm -f "${TMP:?}"/*; echo "$2" > "$T/rc"; echo "$3" > "$T/aus"; echo "$4" > "$T/fehler"
  local ist; ist="$(status cloud | python3 -Ic 'import json,sys; s=json.load(sys.stdin); print(s["erreichbar"], s["grund"] or "-", s["platz"] or "-", s["wirt"] or "-")')"
  [ "$ist" = "$5" ] || { echo "FEHLER $1: \"$ist\" statt \"$5\""; exit 1; }
}
W=box.example.org
fall "erreichbar" 0 '[]' "" "True - platz $W"
fall "noch kein Archiv" 10 "" "" "True - platz $W"
fall "keine Verbindung" 1 "" "Fatal: unable to open repository: ssh exited" "False verbindung - $W"
fall "Zeitgrenze" 124 "" "" "False verbindung - $W"
fall "falsches Passwort" 12 "" "" "False passwort - $W"
fall "falsches Passwort, altes restic" 1 "" "Fatal: wrong password or no key found" "False passwort - $W"
fall "Liste nicht lesbar" 0 '[]' "could not load snapshots: load error" "False verbindung - $W"
echo abc > "$T/namen"; fall "Liste nicht lesbar, aber die Namen: Die Verbindung steht" 1 "" "could not load snapshots: load error" "False liste - $W"; rm "$T/namen"
fall "ein Stand übersprungen, die anderen da" 0 '[{"id": "a"}]' 'Ignoring "abc": load error' "True liste platz $W"
fall "alle übersprungen" 0 '[]' 'Ignoring "abc": load error' "False liste - $W"
# Nichts darf die Anzeige aufhalten. Hängt nur die Frage nach dem freien Platz, ist die Cloud trotzdem erreichbar
# shellcheck source=/dev/null
source <(funktion dienst.sh status | sed 's/PLATZ_FRIST=30/PLATZ_FRIST=1/'); touch "$T/ssh-haengt"; SECONDS=0; fall "freier Platz hängt" 0 '[]' "" "True - platz $W"; [ "$SECONDS" -lt 8 ] || { echo "FEHLER freier Platz: $SECONDS s"; exit 1; }
rm "$T/ssh-haengt"; touch "$T/restic-haengt"; SECONDS=0; export CLOUD_FRIST=1; fall "restic hängt" 0 '[]' "" "False verbindung - $W"; [ "$SECONDS" -lt 8 ] || { echo "FEHLER restic: $SECONDS s"; exit 1; }
rm "$T/restic-haengt"; unset CLOUD_FRIST
fall "danach wieder erreichbar" 0 '[]' "" "True - platz $W"
# Kein Platz mehr für die Zwischendateien: lieber die vorige Übersicht als ein falsches „nicht erreichbar“
( trap '' XFSZ; ulimit -f 0; status cloud 2>/dev/null; [ "$?" != 0 ] || echo "FEHLER gilt als gelungen" ) | grep . && { echo "FEHLER ohne Platz entsteht trotzdem eine Übersicht"; exit 1; }
if ( arbeitsplatz_da() { return 1; }; status cloud > /dev/null ); then echo "FEHLER Platz nur kurz weg: Übersicht gilt als gelungen"; exit 1; fi
grep -q 'ConnectTimeout=20 snapshots --json --no-lock' "$T/restic" || { echo "FEHLER ohne Zeitgrenze beim Verbinden: $(tail -n 1 "$T/restic")"; exit 1; }
printf '[andere]\ntype = dropbox\n[meine]\nclient_secret = geheim\ntype = drive\n' > "$T/konf/rclone.conf"
CLOUD_ARCHIV=rclone:meine:ordner; [ "$(cloud_wirt)" = www.googleapis.com ] || { echo "FEHLER Google Drive: $(cloud_wirt)"; exit 1; }
CLOUD_ARCHIV=rclone:andere:ordner; [ "$(cloud_wirt)" = api.dropboxapi.com ] || { echo "FEHLER Dropbox: $(cloud_wirt)"; exit 1; }
CLOUD_ARCHIV=rest:https://name:geheim@example.org/; [ -z "$(cloud_wirt)" ] || { echo "FEHLER unbekannter Speicher: $(cloud_wirt)"; exit 1; }

# Mehrere legen zugleich ab: Es gilt, wer zuletzt nachzusehen begann, und niemand stört den anderen
ANZEIGE="$T/anzeige"; mkdir "$ANZEIGE"; umask 027
status() { echo "anfang $WER"; sleep "$DAUER"; echo "ende $WER"; }
( WER=alt DAUER=1.5 status_ablegen cloud; echo "$?" > "$T/rc-alt" ) & sleep .4; WER=neu DAUER=.2 status_ablegen cloud || { echo "FEHLER Ablegen"; exit 1; }; wait
[ "$(paste -sd ' ' "$ANZEIGE/status-cloud.json") $(cat "$T/rc-alt")" = "anfang neu ende neu 0" ] || { echo "FEHLER gleichzeitig abgelegt: $(cat "$ANZEIGE/status-cloud.json")"; exit 1; }
[ "$(find "$ANZEIGE" -name '.status*' | wc -l) $(stat -c %a "$ANZEIGE/status-cloud.json")" = "0 640" ] || { echo "FEHLER Reste oder Rechte"; exit 1; }
WER=dritter DAUER=0 status_ablegen cloud; grep -q "ende dritter" "$ANZEIGE/status-cloud.json" || { echo "FEHLER danach"; exit 1; }
echo 4000000000000000000 > "$STATUS_DIR/status-beginn-cloud"; WER=uhr DAUER=0 status_ablegen cloud; grep -q "ende uhr" "$ANZEIGE/status-cloud.json" || { echo "FEHLER Uhr zurückgestellt"; exit 1; }
status() { echo halb; return 1; }; if status_ablegen cloud; then echo "FEHLER Misslungenes gilt als abgelegt"; exit 1; fi; grep -q "ende uhr" "$ANZEIGE/status-cloud.json" || { echo "FEHLER Halbes abgelegt"; exit 1; }
