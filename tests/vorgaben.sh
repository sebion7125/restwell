#!/usr/bin/env bash
# Prüft den Abschnitt in einrichten.sh, der Einstellungen anlegt und beim Update behält.
# Er wird herausgeschnitten und in einem Testordner ausgeführt, root ist nicht nötig.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/../paket"
T="$(mktemp -d)"; trap 'rm -rf "${T:?}"' EXIT
sed -n '/^for f in sicherung.conf ausschluss.txt trotzdem-sichern.txt container.txt cloud.txt system-ausnahmen.txt cloud.env; do$/,/^done$/p' einrichten.sh > "$T/teil.sh"
grep -q 'angelegt' "$T/teil.sh" || { echo "Abschnitt in einrichten.sh nicht gefunden"; exit 1; }
sed -n '/^ganz() {/,/^}/p' einrichten.sh > "$T/ganz.sh"; sed -n '/^hinlegen() {/,/^}/p;/^wert() {/,/^}/p' einrichten.sh >> "$T/ganz.sh"
sed -i "1i source $PWD/texte.sh; source $PWD/gemeinsam.sh; source $T/ganz.sh; BEREIT=(); declare -A SOLL=() MODUS=(); if [ -n \"\$UMGESTELLT\" ]; then wert \"\$UMGESTELLT\"; UMGESTELLT_SUMME=\"\$WERT\"; fi; ARBEIT=\"\$(mktemp -d -p $T)\"" "$T/teil.sh"
# Die ergänzte gilt erst mit dem Umschalten
# shellcheck disable=SC2016
echo 'if [ -z "$UMGESTELLT" ] && [ -e "$KONF/sicherung.conf.neu" ]; then mv "$KONF/sicherung.conf.neu" "$KONF/sicherung.conf"; fi' >> "$T/teil.sh"
lauf() { VORHER="" UMGESTELLT="${3:-}" KONF="$1" HEIM="${2:-/heim/test}" WER=test bash -euo pipefail "$T/teil.sh"; }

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
# Aus Fassung 18 umgestellt: Die neue liegt bis zum Umschalten daneben, nur sie wird ergänzt. Die alte gilt so lange unverändert weiter
mkdir -p "$T/um/.paket"; printf 'alt=1\n' > "$T/um/sicherung.conf"; printf 'BENUTZER="test"\n' > "$T/umgestellt"; lauf "$T/um" "" "$T/umgestellt" >/dev/null
[ "$(cat "$T/um/sicherung.conf")" = "alt=1" ] && grep -q '^CLOUD_ARCHIV=' "$T/um/sicherung.conf.neu" && grep -qx 'BENUTZER="test"' "$T/um/sicherung.conf.neu" || { echo "umgestellte sicherung.conf zu früh ersetzt oder nicht ergänzt"; exit 1; }
# Englisches System: die Ordner heißen anders
mkdir -p "$T/heim/.config" "$T/en/.paket"
# shellcheck disable=SC2016
printf 'XDG_DESKTOP_DIR="$HOME/Desktop"\nXDG_DOCUMENTS_DIR="$HOME/Documents"\nXDG_PICTURES_DIR="$HOME/Pictures"\n' > "$T/heim/.config/user-dirs.dirs"
lauf "$T/en" "$T/heim" >/dev/null
[ "$(grep -v '^#' "$T/en/cloud.txt" | sed 's|.*/||' | xargs)" = "Documents Pictures Desktop" ] || { echo "Ordnernamen nicht übernommen"; exit 1; }
grep -qxF "  \"$T/heim/Documents/!Koeder_nicht_anfassen.txt\"" "$T/en/sicherung.conf" || { echo "Köder liegt im falschen Ordner"; exit 1; }
grep -qxF '  "/heim/test/Dokumente/!Koeder_nicht_anfassen.txt"' "$T/neu/sicherung.conf" || { echo "deutscher Köder fehlt"; exit 1; }
# Was in user-dirs.dirs steht, darf in der von root gelesenen sicherung.conf nichts ausführen
mkdir -p "$T/boese/.config" "$T/bk/.paket"
# shellcheck disable=SC2016
printf 'XDG_DOCUMENTS_DIR="$HOME/$(touch %s/ausgefuehrt)"\n' "$T" > "$T/boese/.config/user-dirs.dirs"
lauf "$T/bk" "$T/boese" >/dev/null
bash -c 'source "$1"' - "$T/bk/sicherung.conf"
[ ! -e "$T/ausgefuehrt" ] || { echo "Ordnername wurde ausgeführt"; exit 1; }
grep -qx '/heim/test/Dokumente' "$T/neu/cloud.txt" || { echo "deutsche Ordnernamen fehlen"; exit 1; }
echo "bestanden"
