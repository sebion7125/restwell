#!/usr/bin/env bash
# Prüft den Abschnitt in einrichten.sh, der Einstellungen anlegt und beim Update behält.
# Er wird herausgeschnitten und in einem Testordner ausgeführt, root ist nicht nötig.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/../paket"
T="$(mktemp -d)"; trap 'rm -rf "${T:?}"' EXIT
sed -n '/^for f in sicherung.conf ausschluss.txt trotzdem-sichern.txt container.txt cloud.txt system-ausnahmen.txt cloud.env; do$/,/^done$/p' einrichten.sh > "$T/teil.sh"
grep -q 'angelegt' "$T/teil.sh" || { echo "Abschnitt in einrichten.sh nicht gefunden"; exit 1; }
lauf() { KONF="$1" HEIM=/heim/test WER=test bash -euo pipefail "$T/teil.sh"; }

mkdir -p "$T/neu/.paket"; lauf "$T/neu" >/dev/null
for f in sicherung.conf ausschluss.txt trotzdem-sichern.txt container.txt cloud.txt system-ausnahmen.txt cloud.env; do [ -e "$T/neu/$f" ]; done
if grep -rq '~HOME~\|~BENUTZER~' "$T/neu"; then echo "Platzhalter nicht ersetzt"; exit 1; fi

# Update: Liste einer früheren Fassung, seitdem unverändert. Darf nicht durch die neutrale ersetzt werden.
mkdir -p "$T/alt/.paket"
printf '/mnt/Platte/Eigenes\n' | tee "$T/alt/cloud.txt" > "$T/alt/.paket/cloud.txt"
printf 'BENUTZER="test"\nCLOUD_LIMIT=123\n' | tee "$T/alt/sicherung.conf" > "$T/alt/.paket/sicherung.conf"
lauf "$T/alt" >/dev/null; lauf "$T/alt" >/dev/null
[ "$(cat "$T/alt/cloud.txt")" = /mnt/Platte/Eigenes ] || { echo "cloud.txt wurde ersetzt"; exit 1; }
grep -qx 'CLOUD_LIMIT=123' "$T/alt/sicherung.conf" || { echo "eigene Einstellung verloren"; exit 1; }
[ "$(grep -c '^CLOUD_ARCHIV=' "$T/alt/sicherung.conf")" = 1 ] || { echo "neue Einstellung nicht genau einmal ergänzt"; exit 1; }
echo "bestanden"
