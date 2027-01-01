#!/usr/bin/env bash
# Umzug auf eine andere Distribution: Welche Pakete werden vorgeschlagen, was bleibt draußen, was geschieht bei Nein? Die Paketverwaltung ist eine Attrappe.
# shellcheck disable=SC2034,SC2317
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/../paket"
T="$(mktemp -d)"; trap 'rm -rf "${T:?}"' EXIT
soll() { [ "$2" = "$3" ] || { echo "$1: \"$2\" statt \"$3\""; exit 1; }; }
# shellcheck source=/dev/null
source texte.sh
# shellcheck source=/dev/null
source <(sed -n "/^SYSTEMNAH=/p; /^ablage() /p; /^inhalt() /,/^}/p; /^einzeln_oder_ganz() /,/^}/p; /^umzug_pakete() /,/^}/p" wiederherstellen.sh)
HOME="$T/home"; A="$T/a"; L="$T/l"; liste="$L/apt-manuell"; art=dnf; mkdir -p "$HOME" "$A" "$L"
printf '%s\n' vlc htop:amd64 build-essential kate linux-generic ubuntu-desktop intel-microcode libssl3 libreoffice signal-desktop git > "$liste"
printf 'org.kde.kate.desktop\tkate\nvlc.desktop\tvlc\nsignal.desktop\tsignal-desktop\n' > "$L/programme"
echo git > "$T/da"
sudo() { :; }; offen() { echo "$*" >> "$T/offen"; }
verfuegbar() { printf '%s\n' vlc htop kate-editor libreoffice libssl3 linux-generic intel-microcode git | sort; }
programm_paket() { cat > /dev/null; [ "$1" != org.kde.kate.desktop ] || echo kate-editor; }
ist_da() { grep -qxF -- "$1" "$T/da"; }
einspielen() { echo "$*" >> "$T/befehle"; [ $# -eq 1 ] || return 1; [ "$1" = htop ] || echo "$1" >> "$T/da"; }      # im Ganzen scheitert es, htop auch einzeln
frage() { echo "$1" >> "$T/fragen"; [ "$antwort" = ja ]; }
antwort=nein; a="$(umzug_pakete)"
soll "Nein: nichts installiert" "$([ -e "$T/befehle" ] || echo nichts)" nichts
[[ "$a" == *ACHTUNG* && "$a" == *"kate -> kate-editor"* ]] || { echo "Warnung oder anderer Name fehlt: $a"; exit 1; }
soll "Nein: alles in der Liste" "$(sed -n '2,/^$/p' "$HOME/pakete-manuell.txt" | paste -sd ' ')" "build-essential htop kate libreoffice signal-desktop vlc "
antwort=ja; umzug_pakete >/dev/null
soll "Vorgeschlagen ohne Systemnahes und schon Vorhandenes" "$(head -n 1 "$T/befehle")" "htop kate-editor libreoffice vlc"
soll "Ja: nur der Rest in der Liste" "$(sed -n '2,/^$/p' "$HOME/pakete-manuell.txt" | paste -sd ' ')" "build-essential htop signal-desktop "
soll "Systemnahes getrennt" "$(sed '1,/^$/d' "$HOME/pakete-manuell.txt" | sed 1d | paste -sd ' ')" "intel-microcode libssl3 linux-generic ubuntu-desktop"
sudo() { return 1; }; rm "$T/befehle"; umzug_pakete >/dev/null
soll "Paketquellen nicht erreichbar" "$([ -e "$T/befehle" ] || echo nichts) $(grep -c vlc "$HOME/pakete-manuell.txt")" "nichts 1"
# Warten auf eine Paketverwaltung, die ein anderes Programm gesperrt hat: einmal, sichtbar, und nicht bei jedem Paket wieder
# shellcheck source=/dev/null
source <(sed -n "/^APT_WARTEN=/p; /^apt_los() /,/^}/p" wiederherstellen.sh); exec 3> "$T/zu-sehen"; frei=3; sleep() { :; }; sudo() { echo "$*" >> "$T/apt"; }
apt_frei() { frei=$((frei - 1)); [ "$frei" -lt 0 ]; }
apt_los install a > /dev/null; soll "wartet und installiert dann" "$(cat "$T/apt") $(grep -c 'höchstens 10 Minuten' "$T/zu-sehen")" "apt-get -o DPkg::Lock::Timeout=60 install a 1"
apt_frei() { return 1; }; rm "$T/offen"; apt_los install b > /dev/null; apt_los install c > /dev/null
soll "gibt irgendwann auf, aber nur einmal" "$(tail -n 1 "$T/apt") $(grep -c 'höchstens 10 Minuten' "$T/zu-sehen") $(wc -l < "$T/offen")" "apt-get -o DPkg::Lock::Timeout=5 install c 2 1"
echo "alles in Ordnung"
