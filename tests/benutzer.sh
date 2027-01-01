#!/usr/bin/env bash
# Weitere Benutzer: Wer wird erkannt, was ändert sich in den Einstellungen, was bleibt ausgeschlossen, wie kommen Dateien aus dem Archiv zurück?
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/../paket"
T="$(mktemp -d)"; trap 'rm -rf "${T:?}"' EXIT
soll() { [ "$2" = "$3" ] || { printf '%s: "%s" statt "%s"\n' "$1" "$2" "$3"; exit 1; }; }
export RESTWELL_SPRACHE=de SICHERUNG_KONF="$T/konf" RESTWELL_TESTPASSWD="$T/passwd" PYTHONDONTWRITEBYTECODE=1
mkdir -p "$T/konf" "$T"/heim/{ich,anna,'pa$ul',gast,cloud,dienst,karl}
mkdir -p "$T"/heim/anna/{.config,Papiere,Bilder,Schreibtisch}
# shellcheck disable=SC2016
printf 'XDG_DOCUMENTS_DIR="$HOME/Papiere"\nXDG_PICTURES_DIR="$HOME/../ich"\n' > "$T/heim/anna/.config/user-dirs.dirs"
{ echo "root:x:0:0:root:/root:/bin/bash"; echo "dienst:x:120:120::$T/heim/dienst:/bin/bash"; echo "ich:x:1000:1000:Ich:$T/heim/ich:/bin/bash"
  echo "anna.m:x:1001:1001:Anna Muster,,,:$T/heim/anna:/bin/bash"; echo "paul:x:1002:1002::$T/heim/pa\$ul:/bin/bash"; echo "cloud:x:1003:1003::$T/heim/cloud:/bin/bash"
  echo "gast:x:1004:1004::$T/heim/gast:/usr/sbin/nologin"; echo "weg:x:1005:1005::$T/heim/weg:/bin/bash"; echo "nobody:x:65534:65534::/:/bin/sh"
  echo "karl:x:1006:1006::$T/heim/karl:/bin/bash"; } > "$T/passwd"
einst() { for f in sicherung.conf cloud.txt ausschluss.txt; do sed -e "s|~HOME~|$T/heim/ich|g" -e 's|~BENUTZER~|ich|g' "$f" > "$T/konf/$f"; done
  python3 - "$T/konf/sicherung.conf" <<'PY'
import sys
s = open(sys.argv[1]).read()
import re
s = re.sub(r'(?m)^CLOUD_ARCHIV=.*', 'CLOUD_ARCHIV="sftp:x:y"', s)
s = s.replace('INTERN=""', 'INTERN="innen|abc-1|home"').replace('EXTERNE=(\n', 'EXTERNE=(\n  "usb|abc-2|home"\n  "fotos|abc-3|karl"\n')
s = s.replace('|5000|auto"\n)', '|5000|auto"\n  "karl|%s/heim/karl||2000|auto"\n)' % sys.argv[1].removesuffix("/konf/sicherung.conf"))
open(sys.argv[1], "w").write(s)
PY
}
b() { python3 benutzer.py "$@"; }
einst
soll "Erkannt, ohne Dienste, Gäste und Fehlende" "$(b liste | cut -f1-3 | tr '\t\n' ' ,')" "anna.m offen -,paul offen -,cloud offen -,karl dabei karl,"
soll "Streng: auch mit fehlendem Home" "$(b liste streng | cut -f1 | paste -sd ,)" "anna.m,paul,cloud,weg,karl"
mv "$T/konf/sicherung.conf" "$T/c"; b liste > /dev/null; soll "Keine Einstellungen: streng ist das ein Fehler" "$(b liste streng 2>/dev/null || echo Fehler)" Fehler
grep -v '^BENUTZER=' "$T/c" > "$T/konf/sicherung.conf"; soll "Nur halb da: auch" "$(b liste streng 2>/dev/null || echo Fehler)" Fehler; mv "$T/c" "$T/konf/sicherung.conf"
soll "Voller Name" "$(b liste | head -n 1 | cut -f7)" "Anna Muster"
soll "Unentschieden" "$(b offen | paste -sd ' ')" "anna.m paul cloud"
b ausschluss "$T/konf/ausschluss.txt" > "$T/vorher"; soll "Ohne Mitgesicherte bleibt die Liste gleich" "$(cmp "$T/vorher" "$T/konf/ausschluss.txt" && echo gleich)" gleich
b dazu anna.m > /dev/null
# shellcheck source=/dev/null
lies() { ( source "$T/konf/sicherung.conf"; echo "${QUELLEN[*]: -1}, $INTERN, ${EXTERNE[*]}, $WEITERE_BENUTZER, $OHNE_BENUTZER" ); }
soll "Quelle auf allen Zielen mit dem eigenen Home" "$(lies)" "annam|$T/heim/anna||5000|auto, innen|abc-1|home annam, usb|abc-2|home annam fotos|abc-3|karl, anna.m, "
soll "Cloud: ihre Ordner, aber nichts außerhalb ihres Homes" "$(grep -c "^$T/heim/anna" "$T/konf/cloud.txt") $(grep -cxF "$T/heim/anna/Papiere" "$T/konf/cloud.txt") $(grep -cxF "$T/heim/anna/Schreibtisch" "$T/konf/cloud.txt")" "2 1 1"
b ausschluss "$T/konf/ausschluss.txt" > "$T/nachher"
soll "Ausschlüsse gelten auch für sie" "$(grep -cxF "$T/heim/anna/.cache" "$T/nachher")" 1
soll "Von Hand eingetragene Homes bleiben, wie sie waren" "$(grep -c "$T/heim/karl" "$T/nachher")" 0
soll "zweimal geht nicht" "$(b dazu anna.m 2>&1 >/dev/null | grep -c 'wird schon gesichert')" 1
soll "Unbekannte und Dienste nicht" "$( (b dazu dienst || b heim root || b ohne '../x') 2>&1 | grep -c 'gibt es hier nicht')" 3
soll "Zeichen, die in die Einstellungen nicht passen" "$(b dazu paul 2>&1 | grep -c 'nicht als Quelle')" 1
b ohne paul > /dev/null; b dazu cloud > /dev/null
soll "Name, den es schon gibt; abgewählt bleibt abgewählt" "$(lies | cut -d'|' -f1) $(b offen) $(lies | sed 's/.*, \(.*\), \(.*\)$/\1;\2/')" "cloud2  anna.m cloud;paul"
sed -i "s,^$T/heim/ich.*,$T/heim/ich," "$T/konf/cloud.txt"; einst; sed -i '/^[^#]/d' "$T/konf/cloud.txt"; echo "$T/heim/ich" >> "$T/konf/cloud.txt"; b dazu anna.m > /dev/null
soll "Cloud mit ganzem Home" "$(tail -n 1 "$T/konf/cloud.txt")" "$T/heim/anna"
python3 konfig.py "$T/konf/sicherung.conf" quellen usb home > /dev/null; python3 konfig.py "$T/konf/sicherung.conf" intern innen abc-1 home > /dev/null
soll "Auf keiner Platte mehr, aber in der Cloud: das steht da" "$(b liste | head -n 1 | cut -f2,8)" "$(printf 'dabei\tcloud')"
python3 konfig.py "$T/konf/sicherung.conf" ordner-weg annam > /dev/null; b abgleich "$T/heim/anna"; soll "Quelle ausgetragen: auch aus der Cloud" "$(grep -c "$T/heim/anna" "$T/konf/cloud.txt")" 0
soll "Ausgetragen: nicht mehr daran erinnern" "$(b liste | head -n 1 | cut -f2)" ohne

wolke() { sed -i '/^[^#]/d' "$T/konf/cloud.txt"; for z in "$@"; do echo "$z" >> "$T/konf/cloud.txt"; done; }
einst; wolke /srv/daten; soll "Eigenes Home nicht in der Cloud: ihres auch nicht, und es steht da" "$(b dazu anna.m | grep -c 'In die Cloud kommt davon nichts') $(grep -c heim/anna "$T/konf/cloud.txt") $(b liste | head -n 1 | cut -f8)" "1 0 innen usb"
einst; wolke "$T/heim/ich/Bilder" "$T/heim/ich/Schreibtisch/nur das"; mkdir -p "$T/heim/ich/Bilder"; rm "$T/heim/anna/.config/user-dirs.dirs"; b dazu anna.m > /dev/null
soll "Nur die Ordner, die auch vom eigenen Home in die Cloud gehen" "$(grep heim/anna "$T/konf/cloud.txt")" "$T/heim/anna/Bilder"
cp "$T/konf/cloud.txt" "$T/cloud-vorher"; soll "In einem Schritt austragen" "$(b ohne anna.m)" "anna.m wird nicht mitgesichert. Was schon gesichert ist, bleibt in den Archiven."
soll "Danach ist sie überall weg, der Rest bleibt" "$(grep -c anna "$T/konf/cloud.txt") $(diff "$T/cloud-vorher" "$T/konf/cloud.txt" | grep -c "^[<>]") $(grep -c 'heim/anna\|annam' "$T/konf/sicherung.conf") $(b liste | head -n 1 | cut -f2)" "0 1 0 ohne"
soll "Andere Quellen unberührt" "$(source "$T/konf/sicherung.conf"; echo "$INTERN ${EXTERNE[*]}")" "innen|abc-1|home usb|abc-2|home fotos|abc-3|karl"
soll "Wieder dazunehmen geht" "$(b dazu anna.m | grep -c 'Ziele: innen, usb, Cloud')" 1
soll "Selbst angelegte Quellen nimmt es nicht weg" "$(b ohne karl 2>&1 | grep -c 'selbst ausgewählt') $(grep -c '|karl"' "$T/konf/sicherung.conf")" "1 1"
einst; wolke /srv/daten; sed -i -e 's/^INTERN=.*/INTERN=""/' -e 's/"usb|abc-2|home"/"usb|abc-2|karl"/' "$T/konf/sicherung.conf"
# shellcheck disable=SC1111
soll "Kein Ziel: nicht als gesichert ausgeben" "$(b dazu anna.m) $(b liste | head -n 1 | cut -f2)" "Achtung: anna.m ist eingetragen, wird aber noch nirgends gesichert. Wähle bei einer Platte die Quelle „annam“ aus. ziellos"
soll "Der Bericht sagt es" "$(b hinweise | cut -f1)" anna.m
wolke /srv/daten "$T/heim/anna/Bilder"; soll "Der Bericht nennt, was Testversion 30 in die Cloud gelegt hat" "$(b hinweise | grep -c 'gehen in die Cloud, deine eigenen nicht')" 1
sed -i 's/^CLOUD_ARCHIV=.*/CLOUD_ARCHIV=""/' "$T/konf/sicherung.conf"; soll "Ohne eingerichtete Cloud zählt die Liste nicht" "$(b liste | head -n 1 | cut -f2)" ziellos
python3 konfig.py "$T/konf/sicherung.conf" quellen usb annam > /dev/null; soll "Letzte Quelle einer Platte: ablehnen, nichts ändern" "$(b ohne anna.m 2>&1 | grep -c 'liegt sonst nichts') $(b liste | head -n 1 | cut -f2)" "1 dabei"
# Ein Ordner darüber nähme sie weiter mit
quelle_weg() { python3 konfig.py "$T/konf/sicherung.conf" quellen usb home > /dev/null; python3 konfig.py "$T/konf/sicherung.conf" intern innen abc-1 home > /dev/null; python3 konfig.py "$T/konf/sicherung.conf" ordner-weg "$1" > /dev/null; }
einst; b dazu anna.m > /dev/null; echo "$T/heim" >> "$T/konf/cloud.txt"; cp -r "$T/konf" "$T/konf-vorher"
soll "Ganz /home in der Cloud: Austragen ablehnen, nichts ändern" "$(b ohne anna.m 2>&1 | grep -c "würde weiter gesichert.*$T/heim.*Cloud") $(diff -r "$T/konf" "$T/konf-vorher" && echo gleich)" "1 gleich"
soll "Quelle ausgetragen, Ordner darüber noch in der Cloud: das steht da" "$(quelle_weg annam; b abgleich "$T/heim/anna" | grep -c 'gehen weiter in die Cloud')" 1
einst; b dazu anna.m > /dev/null; sed -i -e "s,^QUELLEN=(,&\n  \"alle|$T/heim||5000|auto\"," -e 's/"fotos|abc-3|karl"/"fotos|abc-3|alle"/' "$T/konf/sicherung.conf"; cp "$T/konf/sicherung.conf" "$T/conf-vorher"
soll "Ganz /home auf einer Platte: ebenso" "$(b ohne anna.m 2>&1 | grep -c 'würde weiter gesichert.*Quelle „alle“') $(cmp "$T/konf/sicherung.conf" "$T/conf-vorher" && echo gleich)" "1 gleich"
# Eine fremde Quelle austragen ändert an früher Ausgetragenen nichts, der Bericht nennt sie aber
einst; b dazu anna.m > /dev/null; quelle_weg annam; b dazu cloud > /dev/null
p="$(b pfad cloud2)"; soll "Ordner einer Quelle" "$p" "$T/heim/cloud"; quelle_weg cloud2; b abgleich "$p"
soll "Nur das Ausgetragene geht aus der Cloud" "$(grep -c "$T/heim/anna" "$T/konf/cloud.txt") $(grep -c "$T/heim/cloud" "$T/konf/cloud.txt") $(b hinweise | grep -c 'anna.m.*auf die Platten aber nicht')" "2 0 1"
# shellcheck disable=SC2016
printf 'XDG_DOCUMENTS_DIR="$HOME/Papiere"\nXDG_PICTURES_DIR="$HOME/../ich"\n' > "$T/heim/anna/.config/user-dirs.dirs"

# Zurückholen: echtes Archiv, der echte Abschnitt aus verwalten.sh, nur runuser ist ersetzt
export RESTIC_REPOSITORY="$T/archiv" RESTIC_PASSWORD=test RESTIC_CACHE_DIR="$T/cache"
H="$T/heim/anna"; mkdir -p "$H/Papiere/a b"; echo eins > "$H/Papiere/a b/ä.txt"; head -c 700 /dev/urandom > "$H/Papiere/einzeln"; chmod 640 "$H/Papiere/einzeln"
touch -d '2020-01-02 03:04:05' "$H/Papiere/einzeln"; ln -s einzeln "$H/Papiere/verweis"; : > "$H/leer"
restic init -q; restic backup -q "$H"; id="$(restic snapshots --json | python3 -c 'import json,sys; print(json.load(sys.stdin)[0]["id"])')"
# shellcheck source=/dev/null
source texte.sh
# shellcheck disable=SC2034
LIB=.; runuser() { shift 3; "$@"; }; cd() { :; }
# shellcheck source=/dev/null
source <(sed -n '/^empfangen() /,/^}/p' verwalten.sh)
wohin="$(python3 -I sitzung.py --tar "$id" "$H/Papiere/a b" "$H/Papiere/einzeln" "$H/leer" -- | empfangen anna.m)"
soll "liegt in ihrem Home" "${wohin%/*}" "$H/Wiederhergestellt"
soll "Inhalt, Rechte und Zeit" "$(cat "$wohin/Papiere/a b/ä.txt") $(cmp "$wohin/Papiere/einzeln" "$H/Papiere/einzeln" && stat -c '%a %Y' "$wohin/Papiere/einzeln") $(stat -c %s "$wohin/leer")" "eins 640 $(stat -c %Y "$H/Papiere/einzeln") 0"
soll "Ordner nur für sie lesbar" "$(stat -c %a "$wohin")" 700
zwei="$(python3 -I sitzung.py --tar "$id" "$H" -- | empfangen anna.m)"
soll "Ganzes Home, eigener Ordner, Verweise bleiben" "$([ "$zwei" != "$wohin" ] && readlink "$zwei/Papiere/verweis") $(ls "$zwei" | tr '\n' ' ')" "einzeln Bilder Papiere Schreibtisch leer "
soll "Fehlt etwas, ist es ein Fehler" "$(set +e; python3 -I sitzung.py --tar "$id" "$H/gibtsnicht" "$H/leer" -- 2>/dev/null | tar -t -i | wc -l; echo "${PIPESTATUS[0]}")" "1
1"
head -c 3000000 /dev/urandom > "$H/gross"; restic backup -q "$H"; gross="$(restic snapshots --json --latest 1 | python3 -c 'import json,sys; print(json.load(sys.stdin)[0]["id"])')"
for p in "$H" "$H/gross"; do
  soll "Bricht der Empfänger ab, hängt nichts" "$(set +e; timeout 30 python3 -I sitzung.py --tar "$gross" "$p" -- 2>/dev/null | true; [ "${PIPESTATUS[0]}" = 124 ] && echo hängt || echo beendet)" beendet
done
soll "Nur Kennung und ganze Pfade" "$(python3 -I sitzung.py --tar latest /x -- 2>&1; python3 -I sitzung.py --tar "$id" --repo=/x -- 2>&1)" "$(printf 'nicht erlaubt\nnicht erlaubt')"
echo "alles in Ordnung"
