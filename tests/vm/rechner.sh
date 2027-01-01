#!/usr/bin/env bash
# In der VM, als root, Restwell ist installiert: ganzen Rechner zurückholen mit dem echten, abgeschotteten Dienst.
#   rechner.sh PAKETORDNER      Nimmt den Benutzer "test" und legt selbst ein kleines Archiv an, falls noch nichts eingerichtet ist.
set -uo pipefail
[ "$(uname -n)" = testrechner ] || { echo "nur in der Test-VM"; exit 1; }
[ -x /usr/local/bin/sicherung.sh ] || { echo "zuerst Restwell installieren"; exit 1; }
PAKET="$(readlink -f "$1")"; export RESTIC_PASSWORD=geheim-nur-test
rc=0; ok() { echo "ok      $1"; }; schlecht() { echo "FEHLER  $1"; rc=1; }
soll() { if [[ "$2" == *"$3"* ]]; then ok "$1"; else schlecht "$1: erwartet \"$3\", bekommen: ${2:0:900}"; fi; }
du() { runuser -l test -c "export RESTWELL_SPRACHE=de PATH=/usr/local/bin:\$PATH; $1" 2>&1; }
grep -q pam_permit /etc/pam.d/sudo || sed -i '1a auth sufficient pam_permit.so' /etc/pam.d/sudo
anfang="$(date "+%F %T")"; H="$(echo ~test)"; export H; A=/var/lib/sicherung/archiv/restic-archiv
# Eigene Dateien und ein zweiter Ort außerhalb des Homes, mit allem, was schiefgehen kann
install -d -o test -g test "$H/Dokumente" "/mnt/platte zwei/Fotos"
echo brief > "$H/Dokumente/brief.txt"; echo bild > "/mnt/platte zwei/Fotos/bild.jpg"; echo fremd > "/mnt/platte zwei/Fotos/fremd"; echo prog > "/mnt/platte zwei/Fotos/prog"
chown test: "$H/Dokumente/brief.txt" "/mnt/platte zwei/Fotos/bild.jpg"; chown daemon:daemon "/mnt/platte zwei/Fotos/fremd"; chown 54321:54321 "/mnt/platte zwei/Fotos/prog"
# Ein Sonderrecht, das nur das System setzen darf, und daneben eine gewöhnliche Zusatzangabe: An dem einen darf das andere nicht scheitern
python3 - "/mnt/platte zwei/Fotos/bild.jpg" <<'P'
import os, struct, sys
os.setxattr(sys.argv[1], "security.capability", struct.pack("<IIIII", 0x02000001, 1 << 10, 0, 0, 0)); os.setxattr(sys.argv[1], "user.farbe", b"rot")
P
chmod 600 "/mnt/platte zwei/Fotos/fremd"; chmod 4755 "/mnt/platte zwei/Fotos/prog"; touch -d '2020-05-05 05:05:05' "/mnt/platte zwei/Fotos/"*
if [ ! -s /etc/sicherung/passwort ]; then
  echo '{"passwort":"geheim-nur-test","intern":{"name":"intern","art":"setzen","wo":"system","quellen":["home"]},"einstellen":{"conf":{},"zeitplan":{"TAEGLICH":"nein"}}}' \
    | RESTWELL_SPRACHE=de /usr/local/sbin/sicherung-verwalten assistent 2>&1 | tail -n 3
fi
systemctl start sicherung-taeglich.service || { echo "FEHLER  Sicherung startet nicht"; exit 1; }; soll "Sicherung" "$(systemctl show -p Result --value sicherung-taeglich)" success
# Der zweite Ort kommt als eigener Stand dazu, wie ihn die Sicherung anlegt
lauf="$(restic -r "$A" --no-lock snapshots --json | python3 -c 'import json,sys; s=[x for x in json.load(sys.stdin) if "home" in x["tags"]][-1]; print(next((e for e in s.get("excludes",[]) if e.startswith("/restwell-lauf-")), ""))')"
restic -r "$A" backup -q --tag D ${lauf:+--exclude "$lauf"} "/mnt/platte zwei/Fotos"; chown -R --reference="$A/config" "$A"
staende() { restic -r "$A" --no-lock snapshots --json | python3 -c 'import json,sys; print(sorted((s["id"],s["tree"]) for s in json.load(sys.stdin)))'; }
vorher="$(staende)"; [ "${#vorher}" -gt 100 ] || { echo "FEHLER  kein Archiv zum Testen"; exit 1; }
gespraech() {   # wie die Oberfläche, nur mit sudo statt des Passwortfensters: eine Frage je Zeile. Nach jeder Antwort kommt die nächste
  runuser -u test -- python3 - "$@" <<'P'
import json, subprocess, sys
p = subprocess.Popen(["sudo", "/usr/local/sbin/sicherung-verwalten", "rechner", "intern"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env={"PATH": "/usr/local/bin:/usr/bin:/bin:/usr/sbin", "HOME": __import__("os").environ["H"], "RESTWELL_SPRACHE": "de"})
def frage(a):
    p.stdin.write(json.dumps(a) + "\n"); p.stdin.flush()
    for z in p.stdout:
        d = json.loads(z)
        if "fortschritt" not in d:
            return d
    return {"ende": p.wait()}
l = frage({"was": "liste"})
if "liste" not in l:
    sys.exit(print(l))
teile = l["liste"]["teile"]
print("TEILE", [(t["quelle"], t["pfade"]) for t in teile])
for wohin in sys.argv[1:]:
    z = frage({"was": "ziel", "wohin": wohin})
    print("ZIEL", json.dumps(z, ensure_ascii=False))
    if "ziel" in z:
        print("HOLEN", json.dumps(frage({"was": "holen", "wohin": wohin, "name": "Probe", "teile": [{"stand": t["stand"], "pfade": t["pfade"], "ordner": t["quelle"], "text": t["quelle"]} for t in teile]}), ensure_ascii=False))
p.stdin.close(); p.wait()
P
}
Z="$H/Ziel mit 'den' \"Zeichen\" %h \$HOME äö"; install -d -o test -g test "$Z"
e="$(gespraech "$Z" "$A" /dev/shm)"; echo "$e" | cut -c1-1200
soll "Liste nennt den zweiten Ort" "$e" "('D', ['/mnt/platte zwei/Fotos'])"
soll "geholt und geprüft, auch mit Sonderzeichen im Ziel" "$e" '"ganz": true'
soll "Ziel im Archiv wird abgelehnt" "$e" "im Archiv"
soll "Arbeitsspeicher wird abgelehnt" "$e" "Arbeitsspeicher"
D="$Z/Probe"
soll "Inhalt" "$(cat "$D/home/Dokumente/brief.txt" "$D/D/bild.jpg" "$D/D/fremd" 2>&1)" $'brief\nbild\nfremd'
soll "Eigentümer und Rechte" "$(stat -c '%U:%G %a' "$D/D/bild.jpg" "$D/D/fremd" "$D/D/prog" 2>&1 | paste -sd ' ')" "test:test 644 daemon:daemon 600 test:test 755"
soll "Zeit" "$(stat -c %y "$D/D/fremd" 2>&1)" "2020-05-05 05:05:05"
soll "Ordner selbst gehört dem Benutzer" "$(stat -c '%U %a' "$D" 2>&1)" "test"
if [ "$(restic restore --help | grep -c exclude-xattr)" != 0 ]; then soll "Zusatzangabe trotz Sonderrecht da, Sonderrecht weg" "$(python3 -c 'import os,sys; print(os.listxattr(sys.argv[1]))' "$D/D/bild.jpg")" "['user.farbe']"
else soll "altes restic: dass Zusatzangaben fehlen können, steht dabei" "$(cat "$D/Was hier liegt.txt")" "Nicht prüfbar"; fi
soll "Archivstände unverändert" "$(staende)" "$vorher"
soll "keine Sperre übrig, und nichts Fremdes im Archiv" "$(ls "$A/locks" | wc -l) $(find "$A" ! -user "$(stat -c %U "$A/config")" | wc -l)" "0 0"
# Abbruch mittendrin: Etwas Großes holen und den Dienst stoppen, wie der Knopf "Abbrechen"
head -c 600000000 /dev/urandom > "/mnt/platte zwei/Fotos/gross"; restic -r "$A" backup -q --tag D ${lauf:+--exclude "$lauf"} "/mnt/platte zwei/Fotos"; chown -R --reference="$A/config" "$A"; rm -f "/mnt/platte zwei/Fotos/gross"
Z2="$H/Abbruch"; install -d -o test -g test "$Z2"; gespraech "$Z2" > /tmp/abbruch.txt 2>&1 & p=$!
da=""; for _ in {1..1200}; do if [ -n "$(find "$Z2" -name gross -size +1M 2>/dev/null)" ]; then da=ja; break; fi; sleep .05; done
soll "Dienst läuft abgeschottet" "$(systemctl show sicherung-abfrage -p User -p NoNewPrivileges -p ProtectSystem 2>&1 | paste -sd ' ')" "User=sicherung"
systemctl show sicherung-abfrage -p AmbientCapabilities -p CapabilityBoundingSet -p ReadWritePaths -p BindPaths -p PrivateNetwork | sed 's/^/        /'
m="$(systemctl show -p MainPID --value sicherung-abfrage)"
if [ "${m:-0}" -gt 0 ]; then
  # Was der Dienst wirklich darf, nicht was eingestellt ist. Die Zahlen sind die Rechte aus RECHTE in rechner.py: CHOWN, DAC_OVERRIDE, DAC_READ_SEARCH, FOWNER, FSETID
  soll "  Rechte, keine weiteren, Systemaufrufe gefiltert" "$(grep -E '^(CapPrm|CapEff|CapBnd|NoNewPrivs|Seccomp):' "/proc/$m/status" | tr -d '\t' | paste -sd ' ')" "CapPrm:000000000000001f CapEff:000000000000001f CapBnd:000000000000001f NoNewPrivs:1 Seccomp:2"
  rw="$(nsenter -t "$m" -m -- findmnt -rno TARGET,OPTIONS,FSTYPE | awk '$2 ~ /^rw/ && $3 !~ /^(proc|sysfs|devpts|mqueue|hugetlbfs|cgroup2|fusectl)$/ {print $1}' | grep -vE '^/dev(/|$)' | sort -u | paste -sd ' ')"
  soll "  beschreibbar ist genau das Nötige" "$rw." "/run/restwell-ziel /run/sicherung/h/locks /tmp /var/lib/sicherung/anzeige/meldungen /var/lib/sicherung/cache /var/lib/sicherung/rclone /var/tmp."
  soll "  /tmp ist ein eigenes" "$(nsenter -t "$m" -m -- ls /tmp | grep -c abbruch.txt)" 0
  offen=""; for o in "$H" "$H/Dokumente" /etc /usr /root /run /var/lib/sicherung /var/lib/sicherung/status "$A" "$A/data" "$A/snapshots" /run/sicherung/h /run/sicherung/h/data /run/sicherung/h/snapshots /run/sicherung/h/keys; do
    if nsenter -t "$m" -m -- touch "$o/.probe" 2>/dev/null; then offen+=" $o"; rm -f "$o/.probe"; fi; done
  soll "  Schreibversuche daneben scheitern, auch im Archiv" "offen:$offen." "offen:."
  soll "  Kennwortdateien unlesbar" "$(nsenter -t "$m" -m -- head -c 20 /etc/shadow 2>&1 | wc -c; nsenter -t "$m" -m -- stat -c %a /etc/shadow)" $'0\n0'
  soll "  eine Sperre schützt das Archiv" "$(restic -r "$A" prune 2>&1)" "already locked"
  offen=""; for o in "$H" /etc /usr /var/lib/sicherung-system; do if [ "$(nsenter -t "$m" -m -- findmnt -no OPTIONS -T "$o" | grep -cE '(^|,)rw(,|$)')" != 0 ]; then offen+=" $o"; fi; done
  soll "kann sonst nur in Restwells eigenem Ordner schreiben" "offen:$offen." "offen:."
else schlecht "Dienst war schon fertig, Abschottung nicht geprüft"; fi
du "sicherung.sh abbrechen abfrage" | tail -n 1; wait "$p"
soll "Abbruch: keine Sperre bleibt im Archiv" "$(ls "$A/locks" | wc -l)" 0
soll "war wirklich mittendrin" "$da" ja
soll "Abbruch: bleibt als unfertig liegen" "$(ls "$Z2")" "Probe (unfertig)"
soll "  und wird gesagt" "$(cat /tmp/abbruch.txt)" "sudo rm -r"
soll "  Archiv danach heil" "$(restic -r "$A" check 2>&1)" "no errors were found"
# Volle Platte: ein kleines Laufwerk, auf das zuerst genug zu passen scheint
truncate -s 400M /var/klein.img; mkfs.ext4 -q /var/klein.img; mkdir -p /mnt/klein
if mount -o loop /var/klein.img /mnt/klein 2>/dev/null; then
  chown test: /mnt/klein; e="$(gespraech /mnt/klein)"; soll "zu kleines Laufwerk" "$e" "Platz reicht nicht"; soll "  nichts angelegt" "$(ls /mnt/klein)" "lost+found"; umount /mnt/klein
else echo "        übersprungen: hier lässt sich kein Laufwerk nachbilden"; fi
# Frisch installierter Rechner: Das Archiv liegt auf einem Stick mit unbequemem Namen. Da ist nur das Skript mit seinem Ordner, ohne eingerichtetes Restwell
mkdir -p /tmp/stick/restwell-sprache; cp "$PAKET/wiederherstellen.sh" /tmp/stick/; cp -r "$PAKET"/{texte.sh,sprache.py,staendewahl.py,rechner.py,dateien.py,haertung.conf,sprachen} /tmp/stick/restwell-sprache/
S="/mnt/Stick 'x' \"y\""; rm -rf "$S"; mkdir -p "$S"; cp -a "$A" "$S/"
Z3="$H/Frisch"; install -d -o test -g test "$Z3"; d="$(restic -r "$A" --no-lock snapshots --json | python3 -c 'import json,sys; s=json.load(sys.stdin); print([x for x in s if "home" in x["tags"]][-1]["id"])')"
e="$(printf '\n%s\nj\n' "$Z3" | runuser -u test -- env HOME=$H RESTWELL_SPRACHE=de python3 -I /tmp/stick/restwell-sprache/rechner.py frisch "$S/restic-archiv" "$d" home 2>&1)"; echo "$e" | tail -n 12
soll "frischer Rechner: geholt" "$e" "Fertig. Alles ist da"
soll "  nur das Übrige, nicht das Home" "$(find "$Z3" -name brief.txt | wc -l) $(find "$Z3" -name bild.jpg | wc -l)" "0 1"
if [ "$(journalctl --no-pager -o verbose --since "$anfang" 2>/dev/null | grep -c geheim-nur-test)" != 0 ]; then schlecht "Passwort im Protokoll"; else ok "Passwort nicht im Protokoll"; fi
rm -rf /var/klein.img "$S"; echo "ENDE rc $rc"
exit "$rc"
