#!/usr/bin/env bash
# In der VM, als root, nach distribution.sh: Laufwerke werden wirklich voll, während Restwell arbeitet. Kleine Laufwerke für die Sammlung und das Archiv, zuletzt die Systemplatte selbst.
#   platzmangel.sh PAKET.tar.gz
# Auch ohne freie Inodes (keine neue Datei mehr möglich) und mit einer Benutzerquote, falls die Programme dafür da sind.
set -uo pipefail
[ "$(uname -n)" = testrechner ] || { echo "nur in der Test-VM"; exit 1; }
rc=0; export RESTIC_PASSWORD=geheim-nur-test; A=/var/lib/sicherung/archiv; R="$A/restic-archiv"; M=/var/lib/sicherung-system; H="$(echo ~test)"
soll() { if [[ "$2" == *"$3"* ]]; then echo "ok      $1"; else echo "FEHLER  $1: erwartet \"$3\", bekommen: ${2:0:600}"; rc=1; fi; }
ruhig() { for _ in {1..90}; do [ "$(systemctl list-units --plain --no-legend --state=active,activating 'sicherung-*.service' | grep -cv aufgewacht)" != 0 ] || return 0; sleep 2; done; }
starten() { systemctl reset-failed "sicherung-$1" 2>/dev/null; systemctl start "sicherung-$1.service"; systemctl show -p Result --value "sicherung-$1"; }
klein() {   # klein ORT GRÖSSE [Optionen für mkfs.ext4]: legt ein eigenes Laufwerk mit demselben Inhalt über ORT
  local b="/root/klein-${1//\//_}.img" t; t="$(mktemp -d)"; rm -f "$b"; truncate -s "$2" "$b"
  mkfs.ext4 -q -F "${@:3}" "$b" && mount -o loop "$b" "$t" && cp -a "$1/." "$t/" && chown --reference="$1" "$t" && chmod --reference="$1" "$t" && umount "$t" && rmdir "$t" \
    && mount -o loop${QUOTE:+,usrquota} "$b" "$1" || { echo "FEHLER  kleines Laufwerk für $1"; exit 1; }
}
voll() {   # voll ORDNER: belegt alles, auch den für root reservierten Teil
  local g n=0; mkdir -p "$1/.fueller"; for g in 1G 100M 10M 1M 64K 4K; do while fallocate -l "$g" "$1/.fueller/$((++n))" 2>/dev/null; do :; done; rm -f "$1/.fueller/$n"; done
  dd if=/dev/zero of="$1/.fueller/rest" bs=4k 2>/dev/null; return 0
}
frei() { rm -rf "${1:?}/.fueller"; sync; }
sobald() { for _ in {1..600}; do if compgen -G "$1" > /dev/null; then return 0; fi; sleep 0.02; done; echo "FEHLER  $1 erschien nicht"; rc=1; }
sammlung() { find "$M/fertig" -type f -exec sha256sum {} + | sort | sha256sum; }
trap 'frei "$M"; frei "$A"; frei /var/tmp; umount "$M" "$A" 2>/dev/null' EXIT
ruhig; systemctl stop 'sicherung-*.timer'

echo "--- Einsammeln: Laufwerk voll"
head -c 30000000 /dev/urandom > /etc/gross-zum-testen; rm -rf "${M:?}/fehler"*; klein "$M" 400M
soll "mit Platz gelingt es" "$(starten system)" success; vorher="$(sammlung)"; echo neu > /etc/neu-zum-testen
voll "$M"; r="$(starten system)"; soll "schon vorher voll: gescheitert, vorige Sammlung unverändert" "$r $([ "$(sammlung)" = "$vorher" ] && echo gleich)" "exit-code gleich"; frei "$M"
( sobald "$M/lauf.*/*"; voll "$M" ) & r="$(starten system)"; wait $!; soll "unterwegs voll: gescheitert, vorige Sammlung unverändert" "$r $([ "$(sammlung)" = "$vorher" ] && echo gleich)" "exit-code gleich"; frei "$M"
soll "wieder Platz: gelingt, keine Reste" "$(starten system) $([ "$(sammlung)" != "$vorher" ] && echo neu) $(find "$M" -maxdepth 1 \( -name 'lauf.*' -o -name neu -o -name alt \) | wc -l)" "success neu 0"; umount "$M"
echo "--- Einsammeln: keine neue Datei mehr möglich"
klein "$M" 400M -N 200; vorher="$(sammlung)"; echo nochmal > /etc/neu-zum-testen; mkdir "$M/.fueller"; n=0; while touch "$M/.fueller/$n" 2>/dev/null; do n=$((n + 1)); done
soll "gescheitert, vorige Sammlung unverändert" "$(starten system) $([ "$(sammlung)" = "$vorher" ] && echo gleich)" "exit-code gleich"; frei "$M"; soll "danach gelingt es" "$(starten system)" success; umount "$M"; rm -f /etc/gross-zum-testen /etc/neu-zum-testen

echo "--- Sichern: Laufwerk mit dem Archiv wird unterwegs voll"
staende() { restic -r "$R" snapshots --no-lock --json 2>/dev/null | python3 -Ic 'import json,sys; print(sorted(s["id"] for s in json.load(sys.stdin) if not any(t.endswith("-teil") for t in s["tags"])))'; }
fehlen() { python3 -Ic 'import ast,sys; print(len(set(ast.literal_eval(sys.argv[1])) - set(ast.literal_eval(sys.argv[2]))))' "$1" "$2"; }      # wie viele der ersten in den zweiten fehlen
gross() { head -c 400000000 /dev/urandom > "$H/Dokumente/viel.bin"; chown test: "$H/Dokumente/viel.bin"; }
klein "$A" 8G; gross; soll "mit Platz gelingt es" "$(starten taeglich)" success; vorher="$(staende)"; gross; beginn="$(date '+%F %T')"
( sobald "$R/locks/*"; voll "$A" ) & r="$(starten taeglich)"; wait $!
soll "gescheitert, alle früheren Stände noch da" "$r $(fehlen "$vorher" "$(staende)")" "exit-code 0"
soll "sagt, woran es liegt" "$(journalctl -u sicherung-taeglich --since "$beginn" -o cat --no-pager)" "ist kein Platz mehr frei"
frei "$A"; soll "wieder Platz: gelingt" "$(starten taeglich)" success; soll "Archiv in Ordnung, alles gelesen" "$(restic -r "$R" check --no-lock --read-data 2>&1)" "no errors were found"; umount "$A"
echo "--- Sichern: Benutzerquote erreicht"
if command -v setquota > /dev/null && command -v quotaon > /dev/null; then
  QUOTE=1 klein "$A" 8G -O quota; quotaon "$A" 2>/dev/null
  belegt="$(du -sk "$A" | cut -f1)"; setquota -u sicherung 0 $((belegt + 50000)) 0 0 "$A" || { echo "FEHLER  Quote nicht gesetzt"; rc=1; }
  gross; vorher="$(staende)"; r="$(starten taeglich)"; soll "gescheitert, alle früheren Stände noch da" "$r $(fehlen "$vorher" "$(staende)")" "exit-code 0"
  setquota -u sicherung 0 0 0 0 "$A"; soll "ohne Quote: gelingt" "$(starten taeglich)" success; soll "Archiv in Ordnung" "$(restic -r "$R" check --no-lock 2>&1)" "no errors were found"; umount "$A"
else echo "---     übersprungen: Programme für Quoten fehlen"; fi
rm -f "$H/Dokumente/viel.bin"

echo "--- Aktualisieren: Systemplatte wird unterwegs voll"
P=/usr/local/lib/sicherung; rm -rf "$H/eng"; install -d -o test "$H/eng"; tar xzf "$1" -C "$H/eng"; N="$H/eng/restwell-main/paket"
for f in "$N"/*.{sh,py}; do echo "# neue Fassung" >> "$f"; done; echo "Fassung 99, Stand 1.1.2027" > "$N/fassung"; chown -R test: "$H/eng"
installieren() { runuser -l test -c "export RESTWELL_SPRACHE=de XDG_RUNTIME_DIR=/run/user/$(id -u test); bash eng/restwell-main/paket/install.sh" < /dev/null 2>&1; }
welche() { local n=0 a=0 f; for f in "$P"/*.{sh,py} /usr/local/bin/sicherung.sh /usr/local/sbin/sicherung-{helfer,verwalten}; do if [ "$(tail -n 1 "$f")" = "# neue Fassung" ]; then n=1; else a=1; fi; done; echo "$((a + 2 * n))"; }      # 1 alle alt, 2 alle neu, 3 gemischt
einstellungen() { find /etc/sicherung /etc/sudoers.d/sicherung -type f -exec sha256sum {} + | sort | sha256sum; }
ruhig; alt="$(cat "$P/paket/fassung")"; vorher="$(einstellungen)"
voll /var/tmp; a="$(installieren)"; frei /var/tmp; soll "schon vorher voll: nichts geändert, gesagt warum" "$(welche) $a" "zu wenig Platz"; soll "  alle Programme noch die alten" "$(welche)" 1
( sobald "$P/*.neu"; voll /var/tmp ) & a="$(installieren)"; wait $!
soll "unterwegs voll: nie gemischt" "$(welche | tr 12 gg)" g; soll "  sudo geht noch" "$(runuser -u test -- sudo -n -l 2>&1)" sicherung-helfer
soll "  Dienste ganz" "$(systemd-analyze verify /etc/systemd/system/sicherung-taeglich.service 2>&1 | grep -c 'sicherung-taeglich.*\(Missing\|lacks\|Unknown\)')" 0
soll "  Einstellungen unverändert, keine Reste" "$([ "$(einstellungen)" = "$vorher" ] && echo gleich) $(find "$P" /usr/local/{bin,sbin} /etc/sicherung /etc/sudoers.d -name '*.neu' | wc -l)" "gleich 0"
if [[ "$a" != *"Installiert: "* ]]; then soll "  gilt nicht als installiert" "$(cat "$P/paket/fassung")" "$alt"; fi
frei /var/tmp; a="$(installieren)"; soll "wieder Platz: das Update wird fertig" "$(welche) $(cat "$P/paket/fassung")" "2 Fassung 99"; soll "danach wird gesichert" "$(starten taeglich)" success
echo "ENDE rc $rc"; exit "$rc"
