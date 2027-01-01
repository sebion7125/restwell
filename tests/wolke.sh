#!/usr/bin/env bash
# Was der Dienst über die Cloud ablegt: erreichbar oder nicht, und warum. restic und ssh sind Attrappen.
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")/../paket" || exit 1
T="$(mktemp -d)"; trap 'rm -rf "${T:?}"' EXIT
mkdir -p "$T/bin" "$T/konf/ssh" "$T/tmp"; export T PATH="$T/bin:$PATH"
printf '#!/bin/bash\necho "$*" >> "$T/restic"\ncat "$T/aus"; cat "$T/fehler" >&2; exit "$(cat "$T/rc")"\n' > "$T/bin/restic"; chmod +x "$T/bin/restic"
funktion() { local f; for f in "${@:2}"; do sed -n "/^$f() /{/}\$/{p;b};:a;p;n;/^}/{p;b};ba}" "$1"; done; }
# shellcheck source=/dev/null
source <(funktion dienst.sh status cloud_vorbereiten cloud_wirt; funktion gemeinsam.sh restic_grund)
cloud_platz() { echo platz; echo x >> "$T/platz-gefragt"; }; staende_zeiten() { echo '{"quellen": {}, "unvollstaendig": {}}'; }; abbruch() { echo "ABBRUCH $*"; exit 1; }
# shellcheck disable=SC2034
{ TMP="$T/tmp"; KONF_DIR="$T/konf"; STATUS_DIR="$T"; QUELLEN=(); EXTERNE=(); ALARM="$T/alarm"; SYSTEMTEIL="$T"; TELEGRAM_KONF="$T/tg"; I_NAME=""; I_ART=""; I_WO=""; I_QUELLEN=""; RCLONE_ORT="$T/rclone"; }
export CLOUD_ARCHIV=sftp:storagebox:ordner
printf 'Host storagebox\n  HostName box.example.org\n  User geheim\n  Port 23\n' > "$T/konf/ssh/config"
fall() {   # fall WAS RC AUSGABE FEHLERTEXT SOLL
  rm -f "${TMP:?}"/* "$T/platz-gefragt"; echo "$2" > "$T/rc"; echo "$3" > "$T/aus"; echo "$4" > "$T/fehler"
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
fall "Liste nicht lesbar" 0 '[]' "could not load snapshots: load error" "False liste - $W"
fall "danach wieder erreichbar" 0 '[]' "" "True - platz $W"
grep -q 'ConnectTimeout=20 snapshots --json' "$T/restic" || { echo "FEHLER ohne Zeitgrenze beim Verbinden: $(tail -n 1 "$T/restic")"; exit 1; }
printf '[andere]\ntype = dropbox\n[meine]\nclient_secret = geheim\ntype = drive\n' > "$T/konf/rclone.conf"
CLOUD_ARCHIV=rclone:meine:ordner; [ "$(cloud_wirt)" = www.googleapis.com ] || { echo "FEHLER Google Drive: $(cloud_wirt)"; exit 1; }
CLOUD_ARCHIV=rclone:andere:ordner; [ "$(cloud_wirt)" = api.dropboxapi.com ] || { echo "FEHLER Dropbox: $(cloud_wirt)"; exit 1; }
CLOUD_ARCHIV=rest:https://name:geheim@example.org/; [ -z "$(cloud_wirt)" ] || { echo "FEHLER unbekannter Speicher: $(cloud_wirt)"; exit 1; }
