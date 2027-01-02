#!/usr/bin/env bash
# In der VM, als root, nach distribution.sh: Cloud über rclone (SFTP zu einem zweiten Benutzer) mit echtem systemd. Ein Update, während der Upload läuft, Abbruch eines Uploads und
# Abbruch beim Zurückholen. Beim Abbruch bekommt auch rclone das Signal. Es darf keine Sperre im Archiv bleiben, und der Upload muss das Update überstehen.
#   rclone.sh PAKET.tar.gz [TESTVERSION-36.tar.gz]      mit der zweiten Datei auch der echte Übergang: Der Upload beginnt mit Testversion 36, dann kommt das Update
set -uo pipefail
[ "$(uname -n)" = testrechner ] || { echo "nur in der Test-VM"; exit 1; }
rc=0; soll() { if [[ "$2" == *"$3"* ]]; then echo "ok      $1"; else echo "FEHLER  $1: erwartet \"$3\", bekommen: $(tail -c 700 <<< "$2")"; rc=1; fi; }
K=/etc/sicherung; P=/usr/local/lib/sicherung; H="$(echo ~test)"; export RESTIC_PASSWORD=geheim-nur-test
id wolke >/dev/null 2>&1 || useradd -m -s /bin/bash wolke
R="$(echo ~wolke)/restic-rclone"; rm -rf "${R:?}"; install -d -o wolke -m 700 ~wolke/.ssh; rm -f /root/rk /root/rk.pub; ssh-keygen -q -t ed25519 -N '' -f /root/rk; cat /root/rk.pub >> ~wolke/.ssh/authorized_keys; chown wolke: ~wolke/.ssh/authorized_keys; chmod 600 ~wolke/.ssh/authorized_keys
install -d -o root -g sicherung -m 750 "$K/ssh"; install -o root -g sicherung -m 640 /root/rk "$K/ssh/rclone-probe"
printf '[wolke]\ntype = sftp\nhost = 127.0.0.1\nuser = wolke\nkey_file = %s\nshell_type = unix\n' "$K/ssh/rclone-probe" > "$K/rclone.conf"; chown root:sicherung "$K/rclone.conf"; chmod 640 "$K/rclone.conf"
einstellen() { sed -i "/^$1=/d" "$K/sicherung.conf"; echo "$1=\"$2\"" >> "$K/sicherung.conf"; }
einstellen CLOUD_ARCHIV rclone:wolke:restic-rclone; einstellen CLOUD_LIMIT 50000; einstellen CLOUD_LIMIT_ZWEI ""; echo "$H/Dokumente" > "$K/cloud.txt"
wolke() { restic -r "$R" --no-lock "$@"; }; sperren() { find "$R/locks" -type f | wc -l; }; laeuft() { [ "$(systemctl show -p ActiveState --value "$1")" = activating ]; }
uebrig() { local n; for _ in {1..30}; do n="$(ps -u sicherung -o stat=,comm= | grep -v '^Z' | grep -cE ' (rclone|restic)$')"; [ "$n" != 0 ] || break; sleep .1; done; echo "$n"; }      # Was gerade zu Ende geht, steht noch einen Augenblick in der Liste
fertig() { for _ in {1..300}; do laeuft "$1" || return 0; sleep 1; done; }
ruhe() { for _ in {1..90}; do [ "$(systemctl list-units --plain --no-legend --state=active,activating 'sicherung-*.service' | grep -vc 'aufgewacht\|sicherung-cloud.service')" != 0 ] || return 0; sleep 2; done; }
hochladen() { local b; b="$(wolke list packs 2>/dev/null | wc -l)"; systemctl start --no-block sicherung-cloud; for _ in {1..600}; do if [ "$(wolke list packs 2>/dev/null | wc -l)" -gt "$b" ] && pgrep -u sicherung -x rclone > /dev/null; then echo mittendrin; return; fi; sleep .2; done; echo "nicht erwischt"; }
ruhe; a="$(date '+%F %T')"; systemctl start sicherung-cloud; soll "erster Upload über rclone" "$(journalctl -u sicherung-cloud --since "$a" -o cat --no-pager)" "Cloudsicherung fertig"

echo "--- Update während des Uploads"
head -c 120000000 /dev/urandom > "$H/Dokumente/neu-rclone.bin"; chown test: "$H/Dokumente/neu-rclone.bin"; einstellen CLOUD_LIMIT 1500
rm -rf "$H/rc"; install -d -o test "$H/rc"; tar xzf "$1" -C "$H/rc"; N="$H/rc/restwell-main/paket"; for f in "$N"/*.{sh,py}; do echo "# während des Uploads" >> "$f"; done; chown -R test: "$H/rc"
a="$(date '+%F %T')"; soll "Upload läuft" "$(hochladen)" mittendrin; lauf="$(systemctl show -p InvocationID --value sicherung-cloud)"; pid="$(systemctl show -p MainPID --value sicherung-cloud)"
b="$(runuser -l test -c "export RESTWELL_SPRACHE=de XDG_RUNTIME_DIR=/run/user/$(id -u test); bash '$N/install.sh'" < /dev/null 2>&1)"; soll "Update gelingt" "$b" "Installiert: "; soll "  neue Programme gelten" "$(tail -n 1 "$P/dienst.sh")" "während des Uploads"
soll "  derselbe Upload läuft noch" "$(systemctl show -p InvocationID --value sicherung-cloud) $(laeuft sicherung-cloud && echo ja)" "$lauf ja"
soll "  mit dem Ordner seiner Fassung" "$(readlink "/proc/$pid/fd/13") $(tail -n 1 "/proc/$pid/fd/13/fortschritt.py" | grep -c 'während des Uploads')" "$P.bisher-"; soll "  und nicht dem neuen" "$(tail -n 1 "/proc/$pid/fd/13/fortschritt.py" | grep -c 'während des Uploads')" 0
fertig sicherung-cloud; b="$(journalctl -u sicherung-cloud --since "$a" -o cat --no-pager)"; soll "  wird fertig" "$b" "Cloudsicherung fertig"; soll "  ohne fehlende Programme" "fehlt $(grep -c 'No such file\|Traceback\|nicht gefunden' <<< "$b")" "fehlt 0"
soll "  Archiv in Ordnung" "$(wolke check 2>&1)" "no errors were found"

echo "--- Upload abbrechen"
head -c 120000000 /dev/urandom > "$H/Dokumente/neu-rclone.bin"; ruhe; soll "Upload läuft" "$(hochladen)" mittendrin; vorher="$(wolke snapshots --json | python3 -c 'import json,sys; print(*sorted(s["id"] for s in json.load(sys.stdin)))')"
systemctl stop sicherung-cloud; soll "angehalten: kein rclone und kein restic übrig" "übrig $(uebrig)" "übrig 0"; echo "        Sperren danach: $(sperren)"
einstellen CLOUD_LIMIT 50000; a="$(date '+%F %T')"; systemctl reset-failed sicherung-cloud 2>/dev/null; systemctl start sicherung-cloud; soll "  der nächste Lauf wird fertig" "$(journalctl -u sicherung-cloud --since "$a" -o cat --no-pager)" "Cloudsicherung fertig"
jetzt=" $(wolke snapshots --json | python3 -c 'import json,sys; print(*sorted(s["id"] for s in json.load(sys.stdin)))') "; n=0; for s in $vorher; do [[ "$jetzt" == *" $s "* ]] || n=$((n + 1)); done; soll "  jeder frühere Stand ist noch da" "fehlen $n von $(wc -w <<< "$vorher")" "fehlen 0 von "
soll "  Archiv in Ordnung, keine Sperre" "$(wolke check 2>&1) Sperren $(sperren)" "no errors were found"; soll "  keine Sperre" "Sperren $(sperren)" "Sperren 0"

echo "--- Zurückholen aus der Cloud abbrechen"
grep -q pam_permit /etc/pam.d/sudo || sed -i '1a auth sufficient pam_permit.so' /etc/pam.d/sudo
holen() {   # holen ZIEL: wie die Oberfläche, alles aus der Cloud
  runuser -u test -- python3 - "$1" <<'PY'
import json, os, subprocess, sys
p = subprocess.Popen(["sudo", "/usr/local/sbin/sicherung-verwalten", "rechner", "cloud"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env={"PATH": "/usr/local/bin:/usr/bin:/bin:/usr/sbin", "HOME": os.environ["HOME"], "RESTWELL_SPRACHE": "de"})
def frage(a):
    p.stdin.write(json.dumps(a) + "\n"); p.stdin.flush()
    for z in p.stdout:
        d = json.loads(z)
        if "fortschritt" not in d:
            return d
    return {"ende": p.wait()}
l = frage({"was": "liste"}); teile = l.get("liste", {}).get("teile") or sys.exit(str(l)); print(frage({"was": "ziel", "wohin": sys.argv[1]}))
print(json.dumps(frage({"was": "holen", "wohin": sys.argv[1], "name": "Probe", "teile": [{"stand": t["stand"], "pfade": t["pfade"], "ordner": t["quelle"], "text": t["quelle"]} for t in teile]}), ensure_ascii=False))
p.stdin.close(); p.wait()
PY
}
export HOME="$H"; D="$H/RcloneZiel"; rm -rf "$D"; install -d -o test "$D"
# rclone 1.60.1, wie Ubuntu 26.04 es mitbringt: Lesen über ein SFTP-Ziel bleibt stehen, auch mit restic allein. Dafür kann Restwell nichts
if [ "$(rclone version | head -n 1 | grep -c "v1\.60\.1")" = 1 ]; then echo "---     ausgelassen: Zurückholen über rclone 1.60.1, das bleibt mit SFTP auch ohne Restwell stehen"; else
holen "$D" > /root/holen.txt 2>&1 & p=$!
da=""; for _ in {1..2400}; do if [ -n "$(find "$D" -type f -size +1M 2>/dev/null)" ] && laeuft sicherung-abfrage || [ -n "$(find "$D" -type f -size +1M 2>/dev/null)" ]; then da=ja; break; fi; sleep .05; done
soll "holt gerade, mit rclone und Sperre" "$da rclone $(pgrep -u sicherung -x rclone | wc -l | sed 's/^[1-9].*/ja/') Sperre $(sperren | sed 's/^[1-9].*/ja/')" "ja rclone ja Sperre ja"; cat /root/holen.txt | cut -c1-300
b=$SECONDS; runuser -l test -c "RESTWELL_SPRACHE=de sicherung.sh abbrechen abfrage" < /dev/null 2>&1 | tail -n 1; wait "$p"; soll "Abbruch dauert nicht zu lange" "$([ $((SECONDS - b)) -lt 60 ] && echo ja) $((SECONDS - b)) s" ja
soll "  keine Sperre bleibt im Archiv" "Sperren $(sperren)" "Sperren 0"; soll "  nichts läuft weiter" "übrig $(uebrig)" "übrig 0"; soll "  als unfertig gekennzeichnet" "$(ls "$D")" "Probe (unfertig)"
rm -rf "${D:?}"; install -d -o test "$D"; soll "  noch einmal, ohne Abbruch: alles da" "$(holen "$D" 2>&1)" '"ganz": true'; soll "  danach keine Sperre" "Sperren $(sperren)" "Sperren 0"; cmp "$H/Dokumente/neu-rclone.bin" "$(find "$D" -name neu-rclone.bin | head -n 1)" && echo "ok        Inhalt gleich" || { echo "FEHLER    Inhalt verschieden"; rc=1; }
fi

if [ -n "${2:-}" ]; then
  echo "--- Übergang: Der Upload beginnt noch mit Testversion 36, und es gibt schon Schutzvermerke"
  installieren() { rm -rf "$H/rc"; install -d -o test "$H/rc"; tar xzf "$1" -C "$H/rc"; chown -R test: "$H/rc"; runuser -l test -c "export RESTWELL_SPRACHE=de XDG_RUNTIME_DIR=/run/user/$(id -u test); bash rc/*/paket/install.sh" < /dev/null 2>&1; }
  Z=/var/lib/sicherung/status; ruhe; b="$(installieren "$2")"; soll "Testversion 36 ist da" "$(cat "$P/paket/fassung") $([ -e "$P/abschliessen.sh" ] && echo zu neu)" "Testversion 36"; rm -rf "$Z/archive" "$Z"/archiv-*
  # Aufräumen ist eingeschaltet: Ohne die Vermerke würde der Upload am Ende alte Stände löschen
  sed -i '/^CLOUD_BEHALTEN=/d' "$K/sicherung.conf"; echo 'CLOUD_BEHALTEN=(--keep-last 1)' >> "$K/sicherung.conf"; echo "2027-01-01 10:00" > "$Z/beschaedigt-cloud"; chown sicherung: "$Z/beschaedigt-cloud"
  einstellen CLOUD_LIMIT 1500; head -c 120000000 /dev/urandom > "$H/Dokumente/neu-rclone.bin"; chown test: "$H/Dokumente/neu-rclone.bin"; ids() { wolke snapshots --json | python3 -c 'import json,sys; print(*sorted(s["id"] for s in json.load(sys.stdin)))'; }; vorher="$(ids)"
  ruhe; a="$(date '+%F %T')"; soll "Upload von Testversion 36 läuft" "$(hochladen)" mittendrin; lauf="$(systemctl show -p InvocationID --value sicherung-cloud)"
  soll "Update gelingt" "$(installieren "$1")" "Installiert: "; soll "  derselbe Upload läuft noch" "$(systemctl show -p InvocationID --value sicherung-cloud) $(laeuft sicherung-cloud && echo ja)" "$lauf ja"
  b="$(runuser -l test -c 'export RESTWELL_SPRACHE=de PATH=/usr/local/bin:$PATH; python3 -c "import pty; pty.spawn([\"sicherung.sh\", \"pruefen\", \"cloud\"])"' < /dev/null 2>&1)"; soll "  so lange keine Prüfung, mit Grund" "$b" "vor dem letzten Update"; soll "  der Vermerk liegt, wo der alte ihn sucht" "$(cat "$Z/beschaedigt-cloud") $(laeuft sicherung-cloud && echo ja)" "2027-01-01 10:00 ja"
  fertig sicherung-cloud; soll "  der Upload wird fertig" "$(journalctl -u sicherung-cloud --since "$a" -o cat --no-pager)" "Cloudsicherung fertig"
  a="$(date '+%F %T')"; einstellen CLOUD_LIMIT 50000; systemctl start sicherung-cloud; soll "der nächste Upload auch" "$(journalctl -u sicherung-cloud --since "$a" -o cat --no-pager)" "Cloudsicherung fertig"
  jetzt=" $(ids) "; n=0; for s in $vorher; do [[ "$jetzt" == *" $s "* ]] || n=$((n + 1)); done; soll "  trotz eingeschaltetem Aufräumen wurde nichts gelöscht" "fehlen $n von $(wc -w <<< "$vorher")" "fehlen 0 von "
  soll "  der Vermerk ist umgezogen und gilt weiter" "$(cat "$Z/archive"/*/beschaedigt) $([ -e "$Z/beschaedigt-cloud" ] || echo umgezogen)" "2027-01-01 10:00 umgezogen"
  sed -i '/^CLOUD_BEHALTEN=/d' "$K/sicherung.conf"; echo 'CLOUD_BEHALTEN=()' >> "$K/sicherung.conf"
fi
rm -rf "$D" "$H/rc" "$H/Dokumente/neu-rclone.bin"; echo "ENDE rc $rc"; exit "$rc"
