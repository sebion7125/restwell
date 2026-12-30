#!/usr/bin/env bash
# In der VM, als root, nach distribution.sh: weitere Benutzer mitsichern und ihnen Dateien zurückgeben. Danach geht es mit "umzug.sh alt" weiter.
set -uo pipefail
[ "$(uname -n)" = testrechner ] || { echo "nur in der Test-VM"; exit 1; }
rc=0; soll() { if [[ "$2" == *"$3"* ]]; then echo "ok      $1"; else echo "FEHLER  $1: erwartet \"$3\", bekommen: ${2:0:500}"; rc=1; fi; }
V=/usr/local/sbin/sicherung-verwalten; LIB=/usr/local/lib/sicherung; export RESTWELL_SPRACHE=de
useradd -m -s /bin/bash -c "Anna Muster" anna; useradd -m -s /bin/bash paul; A="$(echo ~anna)"
runuser -u anna -- bash -c 'cd; mkdir -p Dokumente/tief .cache/x; for i in {1..50}; do echo "Datei $i" > "Dokumente/tief/$i ä.txt"; done
  head -c 3000000 /dev/urandom > Dokumente/gross.bin; echo geheim > Dokumente/privat; chmod 600 Dokumente/privat; ln -s gross.bin Dokumente/verweis; echo weg > .cache/x/y; chmod 700 .'
summe() { (export LC_ALL=C; cd "$A/$1" && find . -type f ! -name y -print0 | sort -z | xargs -0 sha256sum | sha256sum); }
(export LC_ALL=C; cd "$A/Dokumente" && find . -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum) > /root/summe-anna
ziel="$(. /etc/sicherung/sicherung.conf; echo "${INTERN%%|*}")"
soll "beide erkannt" "$(python3 -I $LIB/benutzer.py offen | paste -sd ' ')" "anna paul"
systemctl start sicherung-bericht 2>/dev/null; soll "Bericht nennt sie" "$(cat /var/lib/sicherung/anzeige/*bericht* /var/lib/sicherung/*bericht* 2>/dev/null; journalctl -u sicherung-bericht --no-pager | tail -n 60)" "dieser Benutzer: anna paul"
soll "anna mitsichern" "$($V benutzer-neu anna 2>&1)" "wird ab der nächsten Sicherung mitgesichert"
soll "paul nicht" "$($V benutzer-ohne paul 2>&1) $(python3 -I $LIB/benutzer.py offen)." "wird nicht mitgesichert. ."
soll "Übersicht ohne Passwort" "$(runuser -l test -c 'RESTWELL_SPRACHE=de sicherung.sh benutzer || RESTWELL_SPRACHE=de ~/.local/bin/sicherung.sh benutzer' 2>&1)" '✅ anna (Anna Muster): wird mitgesichert, Quelle "anna"'
for i in 1 2; do systemctl start sicherung-taeglich; soll "Lauf $i" "$(systemctl show -p Result --value sicherung-taeglich)" success; done
soll "kein Alarm" "$([ -e /var/lib/sicherung/anzeige/alarm ] && echo Alarm || echo keiner)" keiner
liste="$($V abfrage liste "$ziel" 2>&1 < /dev/null)"; soll "eigene Quelle im Archiv" "$liste" "$A"
aus="$($V benutzer-holen anna "$ziel" "" Dokumente .cache 2>&1)"; soll "Ausgeschlossenes ist nicht im Archiv" "$aus" "Nicht alles hat geklappt"
aus="$($V benutzer-holen anna "$ziel" "" Dokumente Dokumente/privat 2>&1)"; soll "zurückgeben" "$aus" "die Dateien gehören anna"
o="$(sed -n 's/^Zurückgeholt nach \(.*\), die Dateien.*/\1/p' <<< "$aus")"
soll "alles gleich" "$(summe "${o#"$A/"}/Dokumente")" "$(cat /root/summe-anna)"
soll "gehört anna, Rechte bleiben" "$(find "$o" ! -user anna | wc -l) $(stat -c '%U %a' "$o/Dokumente/privat") $(readlink "$o/Dokumente/verweis")" "0 anna 600 gross.bin"
# Ein Verweis in ihrem Home darf root nicht woandershin schreiben lassen
rm -rf "$A/Wiederhergestellt"; runuser -u anna -- ln -s /etc "$A/Wiederhergestellt"; vorher="$(find /etc | sort | sha256sum)"
beginn=$SECONDS; soll "Verweis nach /etc: Fehler" "$($V benutzer-holen anna "$ziel" "" Dokumente 2>&1)" "Nicht alles hat geklappt"; soll "Verweis nach /etc: endet von selbst" "$([ $((SECONDS - beginn)) -lt 60 ] && echo ja)" ja
soll "Verweis nach /etc: nichts geschrieben" "$(find /etc | sort | sha256sum)" "$vorher"; rm "$A/Wiederhergestellt"
soll "Fremde Namen" "$($V benutzer-holen root "$ziel" "" . 2>&1)" "gibt es hier nicht"
# In einem Schritt austragen: Die nächste Sicherung läuft ohne sie, ihre alten Stände bleiben. Danach wieder dazu, damit umzug.sh weitermachen kann
zahl() { $V abfrage liste "$ziel" 2>/dev/null < /dev/null | grep -c "$A"; }
davor="$(zahl)"; soll "austragen" "$($V benutzer-ohne anna 2>&1)" "wird nicht mitgesichert. Was schon gesichert ist"
soll "danach nirgends mehr eingetragen" "$(cat /etc/sicherung/{sicherung.conf,cloud.txt} | grep -c "$A") $(python3 -I $LIB/benutzer.py liste | awk '$1 == "anna" {print $2}')" "0 ohne"
systemctl start sicherung-taeglich; soll "Lauf ohne sie" "$(systemctl show -p Result --value sicherung-taeglich)" success
soll "ihre Stände sind noch da, neue kommen nicht dazu" "$davor $([ "$davor" -gt 0 ] && echo mehr-als-null)" "$(zahl) mehr-als-null"
soll "wieder dazu" "$($V benutzer-neu anna 2>&1)" "Ziele: $ziel"; systemctl start sicherung-taeglich; soll "Lauf wieder mit ihr" "$(systemctl show -p Result --value sicherung-taeglich)" success
soll "kein Alarm durch das Austragen" "$([ -e /var/lib/sicherung/anzeige/alarm ] && echo Alarm || echo keiner)" keiner
echo "ENDE rc $rc"; exit "$rc"
