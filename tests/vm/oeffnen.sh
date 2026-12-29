#!/usr/bin/env bash
# In der VM, als root, nach distribution.sh: Lassen sich die Stände als Ordner öffnen, lesen und wieder schließen?
set -uo pipefail
[ "$(uname -n)" = testrechner ] || { echo "nur in der Test-VM"; exit 1; }
rc=0; O=/mnt/sicherung-staende; H="$(echo ~test)"; V=/usr/local/sbin/sicherung-verwalten
soll() { if [[ "$2" == *"$3"* ]]; then echo "ok      $1"; else echo "FEHLER  $1: erwartet \"$3\", bekommen: ${2: -500}"; rc=1; fi; }
echo inhalt > "$H/Dokumente/oeffnen.txt"; chown test: "$H/Dokumente/oeffnen.txt"; chmod 600 "$H/Dokumente/oeffnen.txt";
id fremd > /dev/null 2>&1 || useradd -M fremd
systemctl start sicherung-taeglich
# Ausgabe durch ein Rohr wie bei der Oberfläche: Direkt in eine Datei lässt SELinux (Fedora, openSUSE) den Dienst nicht schreiben
{ "$V" oeffnen intern < /dev/null 2>&1 | cat > /tmp/oeffnen.log; } & p=$!
for _ in {1..30}; do [ ! -d "$O/snapshots/latest" ] || break; sleep 1; done
[ -d "$O/snapshots" ] || { echo "FEHLER  nicht eingehängt: $(tail -c 500 /tmp/oeffnen.log)"; journalctl -k --no-pager | grep DENIED | tail -n 3; exit 1; }
# Der neueste Stand kann system oder ausnahmen sein, deshalb in allen suchen
soll "als Benutzer lesbar" "$(runuser -u test -- sh -c "cat $O/snapshots/*$H/Dokumente/oeffnen.txt" 2>&1)" inhalt
pfad="$(ls -d "$O"/snapshots/*"$H/Dokumente/oeffnen.txt" | head -n 1)"      # von root gesucht, damit es sicher die richtige Datei ist
fremd="$(runuser -u fremd -- cat "$pfad" 2>&1)"
soll "anderer Benutzer darf es nicht lesen" "$fremd" "ermission denied"; [[ "$fremd" != *inhalt* ]] || { echo "FEHLER  fremder Benutzer liest mit"; rc=1; }
soll "nicht schreibbar" "$(touch "$O/snapshots/x" 2>&1; echo "rc $?")" "rc 1"
soll "zweites Öffnen wird abgelehnt" "$("$V" oeffnen intern < /dev/null 2>&1)" "schon ein Archiv als Ordner"
systemctl stop sicherung-staende; wait "$p"; soll "geschlossen, Ordner weg" "$([ -e "$O" ] && echo da || echo weg)" weg
mv /etc/sicherung/laufwerke /tmp/laufwerke 2> /dev/null
soll "Laufwerk ohne Eintrag: verständliche Meldung" "$(RESTWELL_SPRACHE=de /usr/local/sbin/sicherung-helfer anmelden /mnt/x < /dev/null 2>&1)" "steht nicht in /etc/sicherung/laufwerke"
[ ! -e /tmp/laufwerke ] || mv /tmp/laufwerke /etc/sicherung/laufwerke
rm "$H/Dokumente/oeffnen.txt"; echo "ENDE rc $rc"
