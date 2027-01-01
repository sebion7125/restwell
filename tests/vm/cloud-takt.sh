#!/usr/bin/env bash
# In der VM, als root, nach distribution.sh: Cloudsicherung über SFTP zu einem zweiten Benutzer. Der Takt läuft mitten in der Vorbereitung,
# gemerkt ist noch das Tempolimit des vorigen Laufs. Dazu eine alte Sperre und das Protokoll, kurz und ausführlich.
set -uo pipefail
[ "$(uname -n)" = testrechner ] || { echo "nur in der Test-VM"; exit 1; }
rc=0; soll() { if [[ "$2" == *"$3"* ]]; then echo "ok      $1"; else echo "FEHLER  $1: erwartet \"$3\", bekommen: $(tail -c 600 <<< "$2")"; rc=1; fi; }
ohne() { if [[ "$2" != *"$3"* ]]; then echo "ok      $1"; else echo "FEHLER  $1: \"$3\" steht da: $(tail -c 600 <<< "$2")"; rc=1; fi; }
du() { runuser -l test -c "export RESTWELL_SPRACHE=de; $1" </dev/null 2>&1; }
K=/etc/sicherung; Z=/var/lib/sicherung
id wolke >/dev/null 2>&1 || useradd -m -s /bin/bash wolke
usermod -aG systemd-journal test      # wie der erste Benutzer auf einem echten Rechner, sonst bleibt das Protokoll leer
install -d "$K/ssh"; [ -e "$K/ssh/schluessel" ] || ssh-keygen -q -t ed25519 -N '' -f "$K/ssh/schluessel"
install -d -o wolke -m 700 ~wolke/.ssh; install -o wolke -m 600 "$K/ssh/schluessel.pub" ~wolke/.ssh/authorized_keys
ssh-keyscan 127.0.0.1 2>/dev/null > "$K/ssh/bekannt"
# Jede Verbindung braucht drei Sekunden, so dauert die Vorbereitung wie bei einem fernen Speicher
cat > "$K/ssh/config" <<C
Host wolke
  HostName 127.0.0.1
  User wolke
  IdentityFile $K/ssh/schluessel
  UserKnownHostsFile $K/ssh/bekannt
  ProxyCommand python3 -c "import os,socket,sys,threading,time; time.sleep(3); s=socket.create_connection(('127.0.0.1',22)); threading.Thread(target=lambda:[s.sendall(d) for d in iter(lambda:os.read(0,65536),b'')],daemon=True).start(); [os.write(1,d) for d in iter(lambda:s.recv(65536),b'')]"
C
chown -R root:sicherung "$K/ssh"; chmod 750 "$K/ssh"; chmod 640 "$K/ssh"/*      # wie einrichten.sh
sed -i '/^CLOUD_ARCHIV=/d; /^CLOUD_LIMIT=/d; /^CLOUD_LIMIT_ZWEI=/d' "$K/sicherung.conf"; printf 'CLOUD_ARCHIV="sftp:wolke:restic-archiv"\nCLOUD_LIMIT=50000\nCLOUD_LIMIT_ZWEI=""\n' >> "$K/sicherung.conf"
echo ~test/Dokumente > "$K/cloud.txt"
a="$(date '+%F %T')"; systemctl start sicherung-cloud; soll "erster Upload" "$(journalctl -u sicherung-cloud --since "$a" -o cat)" "Cloudsicherung fertig"

echo "--- Takt mitten in der Vorbereitung, voriger Lauf mit anderem Limit"
runuser -u wolke -- sh -c 'true > ~/leer'      # nur damit der Benutzer sicher schreiben kann
env RESTIC_PASSWORD=geheim-nur-test restic -r ~wolke/restic-archiv backup -q --stdin --stdin-filename x < <(sleep 30) & sleep 4; pkill -9 -x restic; wait 2>/dev/null
chown -R wolke: ~wolke/restic-archiv; soll "alte Sperre liegt da" "$(find ~wolke/restic-archiv/locks -type f | wc -l)" 1
echo 0 > "$Z/status/cloud-limit"; a="$(date '+%F %T')"; systemctl start --no-block sicherung-cloud
for _ in {1..60}; do [ -e "$Z/anzeige/cloud-unfertig" ] && grep -q Verbinde "$Z/anzeige/fortschritt-cloud.json" 2>/dev/null && break; sleep 0.2; done
soll "Übersicht nennt den Schritt" "$(cat "$Z/anzeige/fortschritt-cloud.json")" "Verbinde mit dem Cloudspeicher"
erster="$(systemctl show -p InvocationID --value sicherung-cloud)"; systemctl start sicherung-cloud-takt
sleep 1; soll "Lauf nicht neu gestartet" "$(systemctl show -p InvocationID --value sicherung-cloud)" "$erster"
for _ in {1..120}; do [ "$(systemctl show -p ActiveState --value sicherung-cloud)" = activating ] || break; sleep 1; done
kurz="$(du 'sicherung.sh protokoll cloud')"; lang="$(du 'sicherung.sh protokoll cloud ausfuehrlich')"; seit="$(awk -v a="$a" 'substr($0,1,19) >= a' <<< "$lang")"
soll "Sperre entfernt" "$seit" "Alte Sperren im Archiv entfernt: 1"
soll "durchgelaufen" "$seit" "Cloudsicherung fertig"
soll "ausführlich: Schritt mit Uhrzeit" "$(grep -E '^20[0-9-]{8} [0-9:]{8}  Suche alte Sperren' <<< "$seit")" "Suche alte Sperren im Archiv"
ohne "kurz: ohne die Schritte" "$kurz" "Suche alte Sperren"
ohne "keine doppelte Uhrzeit" "$(grep -E '^20.{17}  20[0-9]{2}-' <<< "$kurz")" "20"

echo "--- Limit wechselt während des Uploads"
head -c 60000000 /dev/urandom > ~test/Dokumente/neu.bin; chown test: ~test/Dokumente/neu.bin
sed -i 's/^CLOUD_LIMIT=.*/CLOUD_LIMIT=500/' "$K/sicherung.conf"; systemctl start --no-block sicherung-cloud
for _ in {1..60}; do [ "$(cat "$Z/status/cloud-limit" 2>/dev/null)" = 500 ] && break; sleep 1; done; sleep 5
erster="$(systemctl show -p InvocationID --value sicherung-cloud)"; sed -i 's/^CLOUD_LIMIT=.*/CLOUD_LIMIT=50000/' "$K/sicherung.conf"; systemctl start sicherung-cloud-takt
sleep 1; ohne "Lauf neu gestartet" "$(systemctl show -p InvocationID --value sicherung-cloud)" "$erster"
soll "Grund steht im Protokoll" "$(du 'sicherung.sh protokoll cloud')" "Neues Upload-Limit: 50000 KiB/s"
for _ in {1..120}; do [ "$(systemctl show -p ActiveState --value sicherung-cloud)" = activating ] || break; sleep 1; done
soll "danach fertig" "$(du 'sicherung.sh protokoll cloud' | tail -n 8)" "Cloudsicherung fertig"
echo "--- Cloud und interne Platte gleichzeitig"
head -c 3000000 /dev/urandom > ~test/Dokumente/neu2.bin; chown test: ~test/Dokumente/neu2.bin; a="$(date '+%F %T')"
systemctl start --no-block sicherung-cloud; systemctl start sicherung-taeglich
for _ in {1..120}; do [ "$(systemctl show -p ActiveState --value sicherung-cloud)" = activating ] || break; sleep 1; done
b="$(journalctl -u sicherung-cloud -u sicherung-taeglich --since "$a" -o cat)"
soll "Cloud fertig" "$b" "Cloudsicherung fertig"; soll "Platte fertig" "$b" "Tägliche Sicherung fertig"; ohne "keine Warnung" "$b" "⚠️"
soll "nichts bleibt offen" "offen:$(find "$Z/status" -name 'vergleich-offen-*' -o -name '*-unbestaetigt' -o -name '.merken*')." "offen:."
echo "--- Auszug, ausführlich"; printf '%s\n' "$seit" | cut -c1-150
echo "--- Nachsehen, ob die Cloud erreichbar ist"
sed -i 's/HostName 127.0.0.1/HostName wolke.example.org\n  HostKeyAlias 127.0.0.1/' "$K/ssh/config"; S=$Z/anzeige/status-cloud.json
systemctl start sicherung-status-cloud; soll "Zustand nennt den Rechner" "$(cat "$S")" '"erreichbar": true, "grund": "", "wirt": "wolke.example.org"'
soll "erreichbar, mit echter DNS-Frage" "$(du 'sicherung.sh cloud-nachsehen; echo "rc $?"')" $'ist erreichbar.\nrc 0'
mv ~wolke/.ssh/authorized_keys ~wolke/.ssh/weg; soll "Speicher lehnt ab" "$(du 'sicherung.sh cloud-nachsehen; echo "rc $?"')" $'antwortet nicht.\nrc 1'; soll "Grund im Zustand" "$(cat "$S")" '"erreichbar": false, "grund": "verbindung"'
mv ~wolke/.ssh/weg ~wolke/.ssh/authorized_keys; soll "gleich danach wieder erreichbar" "$(du 'sicherung.sh cloud-nachsehen; echo "rc $?"')" "rc 0"
cp -P /etc/resolv.conf /root/resolv.alt; rm /etc/resolv.conf; echo 'nameserver 127.0.0.9' > /etc/resolv.conf      # dort hört niemand. Eine Adresse im Netz genügt nicht, manche Router beantworten jede DNS-Frage selbst
 vor="$(stat -c %Y "$S")"
soll "DNS geht nicht, der Speicher schon" "$(du 'sicherung.sh cloud-nachsehen; echo "rc $?"')" "rc 0"; vor="$(stat -c %Y "$S")"
soll "kein Internet, kurz" "$(du 'sicherung.sh cloud-nachsehen kurz; echo "rc $?"')" $'ließ sich nicht bestätigen.\nrc 3'; soll "Speicher dann gar nicht gefragt" "$(stat -c %Y "$S")" "$vor"
rm /etc/resolv.conf; cp -P /root/resolv.alt /etc/resolv.conf; soll "Internet wieder da" "$(du 'sicherung.sh cloud-nachsehen; echo "rc $?"')" "rc 0"
# Ein gelungener Test in den Einstellungen frischt den angezeigten Zustand auf
mv ~wolke/.ssh/authorized_keys ~wolke/.ssh/weg; systemctl start sicherung-status-cloud; mv ~wolke/.ssh/weg ~wolke/.ssh/authorized_keys; soll "abgelegt: weg" "$(cat "$S")" '"erreichbar": false'
/usr/local/sbin/sicherung-verwalten abfrage cloud-test </dev/null >/dev/null 2>&1; soll "nach dem Test: wieder da" "$(cat "$S")" '"erreichbar": true'
echo "ENDE rc $rc"; exit "$rc"
