#!/usr/bin/env bash
# install.sh scheitert an einer Stelle nach dem Teil mit root. Die neue Fassung ist dann schon da, und trotzdem muss das Update anbieten, den Rest fertigzustellen.
# Das echte install.sh und das echte update.py, aber mit umgebogenen Pfaden und Attrappen für alles, was root braucht. Ohne root, ohne Netz.
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")/.." || exit 1
T="$(mktemp -d)"; trap 'rm -rf "${T:?}"' EXIT; rc=0
soll() { if [[ "$2" == *"$3"* ]]; then echo "ok $1"; else echo "FEHLER $1: erwartet \"$3\", bekommen: $2"; rc=1; fi; }
export HOME="$T/heim" TMPDIR="$T/tmp" RESTWELL_SPRACHE=de T UPDATE_QUELLE="file://$T/keinnetz"; unset XDG_STATE_HOME DISPLAY WAYLAND_DISPLAY
W="$T/w"; LIB="$W/usr/local/lib/sicherung"; mkdir -p "$HOME" "$TMPDIR" "$T/bin" "$T/neu" "$W/usr/local/bin" "$W/etc/sicherung" "$W/run/systemd/system" "$LIB"
cp -r paket/. "$T/neu/"; rm -rf "$T/neu/__pycache__"
sed -i "s#/usr/local/#$W/usr/local/#g; s#/etc/sicherung#$W/etc/sicherung#g; s#/run/systemd/system#$W/run/systemd/system#g" "$T/neu/install.sh"
touch "$W/etc/sicherung/sicherung.conf" "$W/etc/sicherung/zeitplan"; echo x > "$W/etc/sicherung/passwort"
# Der Teil mit root: stellt nur die Programme hin. Scheitern können danach die drei Aufrufe des eigenen Teils
cat > "$T/neu/einrichten.sh" <<'A'
[ ! -e "$T/kaputt-einrichten" ] || exit 1
echo lauf >> "$T/laeufe"; rm -rf "${LIB:?}"; mkdir -p "$LIB"; cp -r . "$LIB/paket"; cp ./*.py texte.sh "$LIB/"; cp -r sprachen "$LIB/"
A
export LIB
printf '#!/bin/bash\n[ ! -e "$T/kaputt-$1" ]\n' > "$W/usr/local/bin/sicherung.sh"; printf '#!/bin/bash\n' > "$W/usr/local/bin/sicherung-oberflaeche"
printf '#!/bin/bash\n[ "$1" = -n ] && shift\nexec "$@"\n' > "$T/bin/sudo"
printf '#!/bin/bash\n[ "$1" != --version ] || echo "systemd 255"\n' > "$T/bin/systemctl"
printf '#!/bin/bash\necho "restic 0.18.1 x"\n' > "$T/bin/restic"; printf '#!/bin/bash\necho "curl 8.0.0 x"\n' > "$T/bin/curl"
for p in apt-get rclone kdialog ssh-keyscan notify-send pkexec dpkg-repack fusermount; do printf '#!/bin/bash\n' > "$T/bin/$p"; done
chmod 755 "$T/bin/"* "$W/usr/local/bin/"*; export PATH="$T/bin:$PATH"
MARKE="$HOME/.local/state/sicherung/einrichtung-offen"
u() { python3 -I "$LIB/update.py" "$@" 2>&1; }

for art in koeder dienste; do
  rm -rf "${LIB:?}"; rm -f "$MARKE" "$T/laeufe"; touch "$T/kaputt-$art"
  a="$(bash "$T/neu/install.sh" < /dev/null 2>&1)"; soll "$art scheitert: install.sh meldet es" "$?" 1
  soll "  die Programme sind schon neu" "$(u fassung)" "Restwell"; soll "  gemerkt" "$([ -s "$MARKE" ] && echo ja || echo "nein: $a")" ja
  soll "  die Oberfläche erfährt es" "$(u suchen)" '"unfertig": true'
  rm "$T/kaputt-$art"; a="$(u <<< j)"; soll "  Fertigstellen ohne Netz, aus dem eingerichteten Ordner heraus" "$a" "Installiert: Restwell"
  soll "  danach nichts mehr offen, zwei Läufe, keine Kopie übrig" "$([ -e "$MARKE" ] || echo weg) $(wc -l < "$T/laeufe") $(find "$TMPDIR" -mindepth 1 -maxdepth 1 | wc -l)" "weg 2 0"
done
# Kommt es gar nicht bis zu den Programmen, wird ebenfalls angeboten, es noch einmal zu versuchen
touch "$T/kaputt-einrichten"; bash "$T/neu/install.sh" < /dev/null > /dev/null 2>&1; soll "Teil mit root scheitert: wieder angeboten" "$(u suchen)" '"unfertig": true'
exit "$rc"
