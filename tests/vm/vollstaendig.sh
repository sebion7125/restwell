#!/usr/bin/env bash
# In der VM, als root, nach distribution.sh, benutzer.sh und distribution-zurueck.sh: Fehlt bei einer Sicherung etwas, muss der frühere vollständige Stand
# das Aufräumen überstehen, und wiederherstellen.sh muss daraus wirklich die früheren Inhalte holen. Verglichen werden Dateien, nicht nur Meldungen.
set -uo pipefail
[ "$(uname -n)" = testrechner ] || { echo "nur in der Test-VM"; exit 1; }
rc=0; soll() { if [[ "$2" == *"$3"* ]]; then echo "ok      $1"; else echo "FEHLER  $1: erwartet \"$3\", bekommen: ${2:0:600}"; rc=1; fi; }
export RESTIC_PASSWORD=geheim-nur-test RESTWELL_SPRACHE=de; R=/var/lib/sicherung/archiv/restic-archiv; A="$(echo ~anna)"; C=/srv/container; D=/srv/dienst
sichern() { systemctl start sicherung-system.service; systemctl start sicherung-taeglich.service; systemctl show -p Result --value sicherung-taeglich; }
staende() { restic -r "$R" snapshots --no-lock --json | python3 -Ic 'import json,sys
for s in json.load(sys.stdin):
    if sys.argv[1] in s["tags"]: print(s["id"], "halb" if "unvollstaendig" in s["tags"] else "ganz", *s["paths"])' "$1"; }
mkdir -p "$C" "$D"; head -c 2000000 /dev/urandom > "$C/eins.hc"; head -c 2000000 /dev/urandom > "$C/zwei.hc"; head -c 60000000 /dev/urandom > "$D/datenbank"; echo gut > "$D/einstellung"; chmod 755 "$C" "$D"
cp /etc/sicherung/container.txt /root/container.alt; printf '%s\n' "$C/eins.hc" "$C/zwei.hc" >> /etc/sicherung/container.txt; sha256sum "$C/zwei.hc" "$D/datenbank" "$D/einstellung" > /root/summen
# Zugriffsrechte für einen weiteren Benutzer und eine Zusatzangabe, ohne setfacl, das nicht überall da ist
acl() { python3 -Ic 'import os,struct,sys
p, u = sys.argv[1], int(sys.argv[2]); w = struct.pack("<I", 2) + b"".join(struct.pack("<HHI", *e) for e in ((1, 6, 2**32-1), (2, 4, u), (4, 4, 2**32-1), (16, 4, 2**32-1), (32, 0, 2**32-1)))
if sys.argv[3] == "setzen": os.setxattr(p, "system.posix_acl_access", w); os.setxattr(p, "user.farbe", b"rot")
else: print("gleich" if os.getxattr(p, "system.posix_acl_access") == w and os.getxattr(p, "user.farbe") == b"rot" else "anders")' "$1" "$(id -u test)" "$2"; }
runuser -u anna -- bash -c 'cd ~/Dokumente; echo geteilt > geteilt; ln -f geteilt zweiter-name'; acl "$A/Dokumente/geteilt" setzen
(cd "$A" && find Dokumente -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum) > /root/anna
soll "vollständige Sicherung" "$(sichern) $(staende container | tail -n 1 | cut -d' ' -f2) $(staende system | tail -n 1 | cut -d' ' -f2)" "success ganz ganz"
gut="$(staende system | tail -n 1 | cut -d' ' -f1)"

echo "--- Ein Container fehlt, und ein Programm schreibt ständig"
mv "$C/zwei.hc" /root/zwei.weg; echo schlecht > "$D/einstellung"; touch /root/schreibt; (while [ -e /root/schreibt ]; do echo x >> "$D/datenbank"; sleep 0.005; done) &
for i in 1 2 3; do soll "Lauf $i: läuft durch, aber beides unvollständig" "$(sichern) $(staende container | tail -n 1 | cut -d' ' -f2) $(staende system | tail -n 1 | cut -d' ' -f2)" "success halb halb"; done
rm /root/schreibt; wait
nennt() { journalctl --no-pager _SYSTEMD_INVOCATION_ID="$(systemctl show -p InvocationID --value sicherung-taeglich)" | grep "$1" | grep -c "$2" | sed 's/^[1-9][0-9]*$/genannt/'; }      # nur der letzte Lauf
soll "Protokoll nennt den fehlenden Container" "$(nennt 'fehlt diesmal in der Sicherung' "$C/zwei.hc")" genannt
soll "und getrennt davon die veränderten Daten" "$(nennt 'änderten sich, während Restwell' "$D/datenbank")" genannt
soll "der vollständige Systemteil hat das Aufräumen überstanden" "$(staende system)" "$gut ganz"
rm -rf /root/hol; k="$(staende container | grep "ganz.*zwei.hc" | tail -n 1 | cut -d' ' -f1)"
restic -r "$R" restore --no-lock "$k" --target /root/hol > /dev/null 2>&1; rm -f /root/zwei.weg
soll "der fehlende Container kommt unversehrt zurück" "$(sha256sum < "/root/hol$C/zwei.hc" 2>&1)" "$(sed -n 1p /root/summen | cut -d' ' -f1)"

echo "--- Alles zurückholen, mit dem echten Skript"
rm -rf "$D" "$A/Dokumente" ~test/zurueck2
a="$(runuser -l test -c "export RESTWELL_SPRACHE=de RESTIC_PASSWORD=geheim-nur-test ARBEIT=\$HOME/zurueck2; { echo; yes ja | head -n 40; } | bash /usr/local/lib/sicherung/wiederherstellen.sh $R" 2>&1)"; echo "$a" > /root/vollstaendig.aus
soll "Skript läuft durch" "$a" "=== Fertig ==="; soll "bietet den vollständigen an" "$a" "ist unvollständig. Der letzte vollständige ist älter"
soll "Systemteil: genau die früheren Daten" "$(cd / && sed 1d /root/summen | sha256sum -c 2>&1 | paste -sd ' ')" "$D/datenbank: OK $D/einstellung: OK"
soll "Anna: alle Inhalte" "$(cd "$A" && sha256sum --quiet -c /root/anna 2>&1 && echo gleich)" gleich
soll "Anna: Besitzer und Zugriffsrechte" "$(find "$A/Dokumente" ! -user anna | wc -l) $(stat -c %a "$A/Dokumente/privat") $(acl "$A/Dokumente/geteilt" pruefen)" "0 600 gleich"
# Dasselbe noch einmal mit Nein: der unvollständige, mit Warnung und Liste
n="$(runuser -l test -c "export RESTWELL_SPRACHE=de RESTIC_PASSWORD=geheim-nur-test ARBEIT=\$HOME/zurueck2; { echo; yes nein | head -n 40; } | bash /usr/local/lib/sicherung/wiederherstellen.sh $R" 2>&1)"
soll "bei Nein: gewarnt, und die Daten sind genannt" "$n" "Der Inhalt passt vielleicht nicht zusammen, prüfe es nach dem Zurückholen:
  $D/datenbank"

echo "--- Kein Systemteil"
mv /var/lib/sicherung-system/fertig /root/fertig.weg; systemctl start sicherung-taeglich.service
soll "gemeldet und nicht vollständig" "$(nennt 'fehlen die Systemeinstellungen' 'noch nie einsammeln konnte') $(tail -n 1 /var/lib/sicherung/status/zuletzt-taeglich 2>&1)" "genannt  system"
rm -rf /var/lib/sicherung-system/fertig; mv /root/fertig.weg /var/lib/sicherung-system/fertig; cp /root/container.alt /etc/sicherung/container.txt; rm -rf "$C"
# Das Einsammeln scheitert seit Tagen, gesichert wird trotzdem: derselbe Lauf, aber alter Inhalt
touch -d '5 days ago' /var/lib/sicherung-system/fertig/stand; systemctl start sicherung-taeglich.service
n="$(runuser -l test -c "export RESTWELL_SPRACHE=de RESTIC_PASSWORD=geheim-nur-test ARBEIT=\$HOME/zurueck2; { echo; yes nein | head -n 40; } | bash /usr/local/lib/sicherung/wiederherstellen.sh $R" 2>&1)"
soll "alter Inhalt im selben Lauf: Datum und Warnung" "$(grep -c "darin am $(date -d '5 days ago' +%d.%m.%Y)\|deutlich älter als das gewählte Home" <<< "$n")" 2
soll "danach wieder alles vollständig" "$(sichern) $(staende system | tail -n 1 | cut -d' ' -f2)" "success ganz"
echo "ENDE rc $rc"; exit "$rc"
