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
sobald() { for _ in {1..3000}; do if compgen -G "$1" > /dev/null; then return 0; fi; sleep 0.02; done; return 1; }
# Nebenher läuft das im Hintergrund, deshalb steht das Ergebnis in einer Datei. Es zählt nur, wenn danach wirklich nichts mehr frei ist und der Vorgang dabei noch lief
signal() { if [[ "$2" = *.sh ]]; then pkill "-$1" -f "$2"; else systemctl kill -s "$1" "$2.service"; fi; }      # signal STOP|CONT VORGANG
nebenher() {   # nebenher MUSTER ORDNER VORGANG: füllt ORDNER, sobald es MUSTER gibt. VORGANG ist ein Dienst oder ein Programm
  rm -f /run/restwell-nebenher; { if ! sobald "$1"; then echo "$1 erschien nicht"; else
    # Der Vorgang steht so lange still, sonst wäre er fertig, bevor die Platte voll ist
    signal STOP "$3"; voll "$2"
    if [ "$(df -k --output=avail "$2" | tail -n 1)" -gt 200 ]; then echo "nicht voll geworden"; elif systemctl is-active "$3" 2>/dev/null | grep -x activating > /dev/null || pgrep -f "$3" > /dev/null; then echo währenddessen; else echo "Vorgang war schon zu Ende"; fi; fi > /run/restwell-nebenher; signal CONT "$3"; } &
}
traf() { wait; soll "  der Platz ging wirklich währenddessen aus" "$(cat /run/restwell-nebenher)" währenddessen; }
sammlung() { find "$M/fertig" -type f -exec sha256sum {} + | sort | sha256sum; }
lesbar() { local f n=0 k=0; for f in "$M"/fertig/*.tar; do n=$((n + 1)); tar tf "$f" > /dev/null 2>&1 || k=$((k + 1)); done; if [ "$n" = 0 ]; then echo "keine Pakete da"; else echo "kaputt $k von $n"; fi; }
inhalt() {   # Namen aller Dateien der Sammlung, dazu jede Datei in den Paketen mit Rechten und Prüfsumme. Ohne Zeiten, die sind bei jedem Einsammeln andere
  ( cd "$M/fertig" && ls -1 ); python3 -I - "$M/fertig" <<'PY'
import glob, hashlib, os, sys, tarfile
for p in sorted(glob.glob(sys.argv[1] + "/*.tar")):
    with tarfile.open(p) as t:
        for m in sorted(t.getmembers(), key=lambda m: m.name):
            # Die Haltestellen baut dieser Test selbst ein, und in „laufwerke“ steht auch der freie Platz
            if m.name.removeprefix("./") in ("usr/local/lib/sicherung/sammeln.sh", "laufwerke"):
                continue
            print(os.path.basename(p), m.name, oct(m.mode), m.uid, m.gid, m.linkname, hashlib.sha256(t.extractfile(m).read()).hexdigest() if m.isfile() else "")
PY
}
trap 'frei "$M"; frei "$A"; frei /var/tmp; umount "$M" "$A" "$H" 2>/dev/null; chattr -i /etc/systemd/system/sicherung-taeglich.service; [ ! -e /root/sammeln.echt ] || cp -p /root/sammeln.echt /usr/local/lib/sicherung/sammeln.sh' EXIT
ruhig; systemctl stop 'sicherung-*.timer'

echo "--- Einsammeln: Laufwerk voll"
head -c 30000000 /dev/urandom > /etc/gross-zum-testen; rm -rf "${M:?}/fehler"*; klein "$M" 4G      # sammeln.sh lässt immer 500 MB frei
soll "mit Platz gelingt es" "$(starten system)" success; vorher="$(sammlung)"; echo neu > /etc/neu-zum-testen
voll "$M"; r="$(starten system)"; soll "schon vorher voll: gescheitert, vorige Sammlung unverändert" "$r $([ "$(sammlung)" = "$vorher" ] && echo gleich)" "exit-code gleich"; frei "$M"
nebenher "$M/lauf.*/*" "$M" sicherung-system; r="$(starten system)"; traf; soll "unterwegs voll: gescheitert, vorige Sammlung unverändert" "$r $([ "$(sammlung)" = "$vorher" ] && echo gleich)" "exit-code gleich"; frei "$M"
soll "wieder Platz: gelingt, keine Reste" "$(starten system) $([ "$(sammlung)" != "$vorher" ] && echo neu) $(find "$M" -maxdepth 1 \( -name 'lauf.*' -o -name neu -o -name alt \) | wc -l)" "success neu 0"; umount "$M"
echo "--- Einsammeln: Platz geht genau vor und genau nach dem Austausch aus"
P=/usr/local/lib/sicherung; cp -p "$P/sammeln.sh" /root/sammeln.echt
halt_bei() {   # halt_bei vor|nach: sammeln.sh wartet an dieser Stelle, bis die Platte voll ist
  python3 -I - "$1" "$M" <<'PY'
import sys
t = open("/root/sammeln.echt", encoding="utf-8").read(); stelle = {"vor": 'neue="$(kennung "$NEU")"', "nach": 'exec 7>&-\nrm -rf "${NEU:?}"'}[sys.argv[1]]
assert t.count(stelle) == 1
open("/usr/local/lib/sicherung/sammeln.sh", "w", encoding="utf-8").write(t.replace(stelle, f': > "{sys.argv[2]}/halt"; while [ ! -e "{sys.argv[2]}/.fueller/rest" ]; do sleep 0.05; done; sleep 1\n' + stelle))
PY
}
klein "$M" 4G; soll "mit Platz gelingt es" "$(starten system)" success
for stelle in vor nach; do
  echo "$stelle" > /etc/neu-zum-testen; vorher="$(sammlung)"; rm -f "$M/halt"; halt_bei "$stelle"; nebenher "$M/halt" "$M" sicherung-system; r="$(starten system)"; traf; cp -p /root/sammeln.echt "$P/sammeln.sh"
  jetzt="$(tar xOf "$M/fertig/dateien.tar" --wildcards '*etc/neu-zum-testen' 2>&1)"
  da="$(inhalt)"; soll "$stelle dem Austausch voll: jedes Paket der Sammlung ist lesbar" "$(lesbar)" "kaputt 0 von"
  # Vergleich mit dem, was erwartet wird: das Alte unverändert, oder derselbe Inhalt wie bei einer Sammlung mit genug Platz
  if [ "$(sammlung)" = "$vorher" ]; then echo "ok        ganz die alte"; erwartet=""; else soll "  nicht die alte, also mit der neuen Datei" "$jetzt" "$stelle"; erwartet=neu; fi
  frei "$M"; rm -f "$M/halt"; soll "  wieder Platz: gelingt, keine Reste" "$(starten system) $(tar xOf "$M/fertig/dateien.tar" --wildcards '*etc/neu-zum-testen') $(find "$M" -maxdepth 1 \( -name 'lauf.*' -o -name neu -o -name alt \) | wc -l)" "success $stelle 0"
  if [ -n "$erwartet" ]; then soll "  die neue war schon vollständig, sie enthielt dasselbe" "$([ "$da" = "$(inhalt)" ] && echo gleich || diff <(echo "$da") <(inhalt) | head -n 20)" gleich; fi
done; umount "$M"
echo "--- Einsammeln: keine neue Datei mehr möglich"
klein "$M" 4G -N 200; vorher="$(sammlung)"; echo nochmal > /etc/neu-zum-testen; mkdir "$M/.fueller"; n=0; while touch "$M/.fueller/$n" 2>/dev/null; do n=$((n + 1)); done
soll "gescheitert, vorige Sammlung unverändert" "$(starten system) $([ "$(sammlung)" = "$vorher" ] && echo gleich)" "exit-code gleich"; frei "$M"; soll "danach gelingt es" "$(starten system)" success; umount "$M"; rm -f /etc/gross-zum-testen /etc/neu-zum-testen

echo "--- Sichern: Laufwerk mit dem Archiv wird unterwegs voll"
staende() { restic -r "$R" snapshots --no-lock --json 2>/dev/null | python3 -Ic 'import json,sys; print(sorted(s["id"] for s in json.load(sys.stdin) if not any(t.endswith("-teil") for t in s["tags"])))'; }
fehlen() { python3 -Ic 'import ast,sys; print(len(set(ast.literal_eval(sys.argv[1])) - set(ast.literal_eval(sys.argv[2]))))' "$1" "$2"; }      # wie viele der ersten in den zweiten fehlen
gross() { head -c 400000000 /dev/urandom > "$H/Dokumente/viel.bin"; chown test: "$H/Dokumente/viel.bin"; }
klein "$A" 8G; gross; soll "mit Platz gelingt es" "$(starten taeglich)" success; vorher="$(staende)"; gross; beginn="$(date '+%F %T')"
nebenher "$R/locks/*" "$A" sicherung-taeglich; r="$(starten taeglich)"; traf
soll "gescheitert, alle früheren Stände noch da" "$r $(fehlen "$vorher" "$(staende)")" "exit-code 0"
soll "sagt, woran es liegt" "$(journalctl -u sicherung-taeglich --since "$beginn" -o cat --no-pager)" "ist kein Platz mehr frei"
frei "$A"; soll "wieder Platz: gelingt" "$(starten taeglich)" success; soll "Archiv in Ordnung, alles gelesen" "$(restic -r "$R" check --no-lock --read-data 2>&1)" "no errors were found"; umount "$A"
echo "--- Sichern: Benutzerquote erreicht"
if [ "${OHNE_QUOTE:-}" = ja ]; then echo "---     ausgelassen: Benutzerquote, dauert eine Viertelstunde"
elif command -v setquota > /dev/null && command -v quotaon > /dev/null; then
  QUOTE=1 klein "$A" 8G -O quota; quotaon "$A" 2>/dev/null
  belegt="$(du -sk "$A" | cut -f1)"; setquota -u sicherung 0 $((belegt + 50000)) 0 0 "$A" || { echo "FEHLER  Quote nicht gesetzt"; rc=1; }
  gross; vorher="$(staende)"; r="$(starten taeglich)"; soll "gescheitert, alle früheren Stände noch da" "$r $(fehlen "$vorher" "$(staende)")" "exit-code 0"
  setquota -u sicherung 0 0 0 0 "$A"; soll "ohne Quote: gelingt" "$(starten taeglich)" success; soll "Archiv in Ordnung" "$(restic -r "$R" check --no-lock 2>&1)" "no errors were found"; umount "$A"
else echo "---     übersprungen: Programme für Quoten fehlen"; fi
rm -f "$H/Dokumente/viel.bin"

rm -f /root/sammeln.echt
echo "--- Aktualisieren: Systemplatte wird unterwegs voll"
rm -rf "$H/eng"; install -d -o test "$H/eng"; tar xzf "$1" -C "$H/eng"; N="$H/eng/restwell-main/paket"
for f in "$N"/*.{sh,py}; do echo "# neue Fassung" >> "$f"; done; echo "Fassung 99, Stand 1.1.2027" > "$N/fassung"; chown -R test: "$H/eng"
installieren() { runuser -l test -c "export RESTWELL_SPRACHE=de XDG_RUNTIME_DIR=/run/user/$(id -u test); bash eng/restwell-main/paket/install.sh" < /dev/null 2>&1; }
welche() { local n=0 a=0 f; for f in "$P"/*.{sh,py}; do if [ "$(tail -n 1 "$f")" = "# neue Fassung" ]; then n=1; else a=1; fi; done; echo "$((a + 2 * n))"; }      # 1 alle alt, 2 alle neu, 3 gemischt
einstellungen() { find /etc/sicherung /etc/sudoers.d/sicherung -type f -exec sha256sum {} + | sort | sha256sum; }
ruhig; alt="$(cat "$P/paket/fassung")"; vorher="$(einstellungen)"
voll /var/tmp; a="$(installieren)"; frei /var/tmp; soll "schon vorher voll: nichts geändert, gesagt warum" "$(welche) $a" "zu wenig Platz"; soll "  alle Programme noch die alten" "$(welche)" 1
nebenher "$P.neu/*" /var/tmp einrichten.sh; a="$(installieren)"; traf
soll "unterwegs voll: nie gemischt" "$(welche | tr 12 gg)" g; soll "  sudo geht noch" "$(runuser -u test -- sudo -n -l 2>&1)" sicherung-helfer
soll "  Dienste ganz" "$(systemd-analyze verify /etc/systemd/system/sicherung-taeglich.service 2>&1 | grep -c 'sicherung-taeglich.*\(Missing\|lacks\|Unknown\)')" 0
soll "  Einstellungen unverändert, keine Reste" "$([ "$(einstellungen)" = "$vorher" ] && echo gleich) $(find "$P.neu" "$P.alt" /usr/local/{bin,sbin} /etc/sicherung /etc/sudoers.d /etc/systemd/system \( -name '*.neu' -o -name '.restwell.*' -o -name '*.alt' \) 2>/dev/null | wc -l)" "gleich 0"
if [[ "$a" != *"Installiert: "* ]]; then soll "  gilt nicht als installiert" "$(cat "$P/paket/fassung")" "$alt"; fi
frei /var/tmp; a="$(installieren)"; soll "wieder Platz: das Update wird fertig" "$(welche) $(cat "$P/paket/fassung")" "2 Fassung 99"; soll "danach wird gesichert" "$(starten taeglich)" success

echo "--- Aktualisieren: Umbenennen scheitert mittendrin"
U=/etc/systemd/system/sicherung-taeglich.service; for f in "$N"/*.{sh,py}; do sed -i '$ d' "$f"; echo "# neue Fassung" >> "$f"; done; echo "Fassung 100, Stand 1.1.2027" > "$N/fassung"; echo "# geschützt" >> "$U"
chattr +i "$U"; a="$(installieren)"; soll "gescheitert, aber gesagt, was zu tun ist" "$a" "Starte den Rechner neu"; soll "  solange wird nichts gesichert" "$(starten taeglich) $(journalctl -u sicherung-taeglich -n 5 -o cat --no-pager)" "wurde unterbrochen"
chattr -i "$U"; systemctl start datensicherung-abschliessen; soll "  wie nach einem Neustart: fertig, neue Dienste, keine Reste" "$([ -e "$P/unfertig" ] && echo offen) $(grep -c geschützt "$U") $(find "$P" /etc/systemd/system /usr/local/{bin,sbin} -name '*.neu' | wc -l) $(starten taeglich)" " 0 0 success"
soll "  die Einrichtung im Home fehlte noch: das Update bietet es an" "$(runuser -l test -c "echo n | UPDATE_QUELLE=file:///gibtesnicht sicherung.sh update" 2>&1)" "nicht ganz fertig"
a="$(runuser -l test -c "export RESTWELL_SPRACHE=de XDG_RUNTIME_DIR=/run/user/$(id -u test); echo j | UPDATE_QUELLE=file:///gibtesnicht sicherung.sh update" 2>&1)"; soll "  und stellt es auch ohne Netz fertig" "$a $(ls "$H/.local/state/sicherung/einrichtung-offen" 2>&1)" "Installiert: "
soll "  danach ist nichts mehr offen" "$(runuser -l test -c "echo n | UPDATE_QUELLE=file:///gibtesnicht sicherung.sh update" 2>&1)" "Keine Verbindung"

echo "--- Home auf einem eigenen Laufwerk ist voll, die Systemplatte nicht"
klein "$H" 3G; voll "$H"; chown test: "$H"; a="$(installieren)"; soll "Aktualisieren: nichts geändert, gesagt" "$a $(cat "$P/paket/fassung")" "Es wurde nichts geändert"
soll "  gesichert wird trotzdem" "$(starten taeglich)" success; frei "$H"; soll "  wieder Platz: geht" "$(installieren)" "Installiert: "; umount "$H"
echo "ENDE rc $rc"; exit "$rc"
