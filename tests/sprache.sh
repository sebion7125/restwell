#!/usr/bin/env bash
# Sprachwahl: Auswahl, Rückfall auf Deutsch bei kaputter Datei, Texte für die Shell, Vorgabe beim Installieren
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")/../paket" || exit 1
T="$(mktemp -d)"; trap 'rm -rf "${T:?}"' EXIT; unset RESTWELL_SPRACHE LANGUAGE LC_ALL LC_MESSAGES
soll() { [ "$2" = "$3" ] || { echo "FEHLER $1: \"$2\" statt \"$3\""; exit 1; }; }
mkdir "$T/sprachen"; sed "s|/etc/sicherung/sprache|$T/wahl|" sprache.py > "$T/sprache.py"; cp sprachen/en.po "$T/sprachen/"
s() { env "$1" python3 -I "$T/sprache.py" "${@:2}"; }
soll "deutsches System" "$(s LANG=de_AT.UTF-8 welche)" de
soll "englisches System" "$(s LANG=en_GB.UTF-8 welche)" en
soll "Sprache ohne Übersetzung" "$(s LANG=fr_FR.UTF-8 welche)" en
echo de > "$T/wahl"; soll "feste Wahl geht vor" "$(s LANG=en_US.UTF-8 welche)" de
echo xx > "$T/wahl"; soll "unbekannte Wahl" "$(s LANG=en_US.UTF-8 welche)" en
echo en > "$T/wahl"; soll "für die Shell" "$(unset TXT; eval "$(s LANG=C shell)"; echo "${TXT['Speichern']}")" Save
printf 'msgid "Speichern"\nmsgstr "Save\n' > "$T/sprachen/en.po"; soll "kaputte Datei: Deutsch" "$(s LANG=C shell | tr -d '\n')" "declare -gA TXT=()"
cat > "$T/sprachen/en.po" <<'P'
msgid "Sichere %s ..."
msgstr "Backing up ..."

msgid "Stand {0}"
msgstr "Snapshot {1}"

msgid "Köder"
msgstr "It's \"fine\" $(touch $T/boese) `id`"

msgid "Dauer: %s h %s min"
msgstr "Duration: %s h %s min"
P
cp texte.sh "$T/"; unset RESTWELL_SPRACHE; sh_txt() { RESTWELL_SPRACHE=en T="$T" bash -c 'source "$T/texte.sh"; sag "$@"' - "$@"; }
soll "Shell: übersetzt" "$(sh_txt 'Dauer: %s h %s min' 1 2)" "Duration: 1 h 2 min"
soll "Shell: Platzhalter fehlt, also Deutsch" "$(sh_txt 'Sichere %s ...' home)" "Sichere home ..."
soll "Python: ebenso" "$(cd "$T" && RESTWELL_SPRACHE=en python3 -c 'from sprache import txt; print(txt("Stand {0}"))')" "Stand {0}"
soll "Übersetzung wird nie ausgeführt" "$(sh_txt 'Köder' | cut -c1-10; [ ! -e "$T/boese" ] || echo ausgeführt)" "It's \"fine"
rm "$T/sprache.py"; soll "Shell ohne sprache.py: Deutsch" "$(sh_txt 'Sichere %s ...' home)" "Sichere home ..."
vorgabe() { KONF="$T/$1" ALT="$T/alt" SPRACHE=en bash -euc "$(sed -n '/^if \[ ! -e "$KONF\/sprache" \]/,/^fi$/p' einrichten.sh)"; cat "$T/$1/sprache"; }
mkdir "$T/neu" "$T/da"; touch "$T/da/sicherung.conf"
soll "neu: Sprache des Systems" "$(vorgabe neu)" en
soll "schon eingerichtet: bleibt Deutsch" "$(vorgabe da)" de
echo bestanden
