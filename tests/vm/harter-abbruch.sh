#!/usr/bin/env bash
# In der VM, als root, nach distribution.sh: Sicherung mittendrin hart beenden (SIGKILL, wie bei einem Absturz). Der nächste Lauf muss die
# liegen gebliebene Sperre entfernen und melden, das Archiv in Ordnung sein und sich alles zurückholen lassen.
#   harter-abbruch.sh PAKET.tar.gz      installiert zuerst diese Fassung
set -uo pipefail
[ "$(uname -n)" = testrechner ] || { echo "nur in der Test-VM"; exit 1; }
rc=0; export RESTIC_PASSWORD=geheim-nur-test; A=/var/lib/sicherung/archiv/restic-archiv; H="$(echo ~test)"; D=sicherung-taeglich
soll() { if [[ "$2" == *"$3"* ]]; then echo "ok      $1"; else echo "FEHLER  $1: erwartet \"$3\", bekommen: ${2:0:200} ... ${2: -500}"; rc=1; fi; }
sperren() { find "$A/locks" -type f | wc -l; }
summe() { (cd "$1/Dokumente" && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum); }
# Nach dem Start holt die VM verpasste Sicherungen nach, so lange lässt sich nichts installieren
for _ in {1..90}; do [ "$(systemctl list-units --plain --no-legend --state=active,activating 'sicherung-*.service' | grep -cv aufgewacht)" != 0 ] || break; sleep 2; done
rm -rf "$H/abbruch"; install -d -o test "$H/abbruch"; tar xzf "$1" -C "$H/abbruch"; chown -R test: "$H/abbruch"
runuser -l test -c "export RESTWELL_SPRACHE=de XDG_RUNTIME_DIR=/run/user/$(id -u test); bash abbruch/restwell-main/paket/install.sh" < /dev/null 2>&1 | grep Installiert || { echo "FEHLER  Installation"; exit 1; }
restic version
/usr/local/sbin/sicherung-verwalten entwarnung > /dev/null 2>&1      # Alarm aus einem früheren Durchlauf: Damit löschte Restwell zu Recht nichts
echo de > /etc/sicherung/sprache; restic -r "$A" unlock > /dev/null
# Reste früherer Durchläufe weg: Unter 5 GB frei sichert Restwell nicht mehr auf die Systemplatte
rm -rf /root/abbruch /root/gut "$H/Dokumente/viel.bin" /var/lib/sicherung/status/archive/*/beschaedigt; [ ! -e /etc/sicherung/sicherung.conf.vorher ] || mv /etc/sicherung/sicherung.conf.vorher /etc/sicherung/sicherung.conf
restic -r "$A" forget --group-by host,tags --keep-last 1 --prune > /dev/null; chown -R sicherung: "$A"
frei="$(df --output=avail -BG / | tail -n 1 | tr -dc 0-9)"; [ "$frei" -ge 6 ] || { echo "FEHLER  nur $frei GB frei, gebraucht werden 6"; exit 1; }
head -c 150000000 /dev/urandom > "$H/Dokumente/viel.bin"; chown test: "$H/Dokumente/viel.bin"
abbrechen() {   # Sicherung starten und mittendrin hart beenden, bis dabei wirklich eine Sperre liegen bleibt
  for _ in 1 2 3 4; do abbrechen_einmal; [ "$(sperren)" = 0 ] || return 0; done
}
abbrechen_einmal() {
  systemctl reset-failed "$D"; head -c 150000000 /dev/urandom > "$H/Dokumente/viel.bin"
  systemctl start --no-block "$D"
  for _ in {1..300}; do if pgrep -f 'restic backup.*--tag home' > /dev/null && [ "$(sperren)" -gt 0 ]; then break; fi; sleep 0.1; done
  sleep 0.5; systemctl kill -s KILL "$D"; sleep 2
}
abbrechen
soll "hart beendet" "$(systemctl show -p Result --value "$D")" signal; soll "Sperre liegt noch da" "$(sperren)" 1
soll "Aufräumen wäre blockiert" "$(restic -r "$A" forget --keep-last 99 2>&1)" "already locked"
beginn="$(date '+%F %T')"; systemctl reset-failed "$D"; systemctl start "$D"; soll "nächster Lauf" "$(systemctl show -p Result --value "$D")" success
soll "keine Sperre mehr" "$(sperren)." "0."
p="$(journalctl -u "$D" --since "$beginn" -o cat --no-pager)"; soll "steht im Protokoll" "$p" "Alte Sperren im Archiv entfernt: 1."
soll "steht in der Meldung am Ende" "$(sed -n '/fertig\./,$p' <<< "$p")" "Alte Sperren im Archiv entfernt: 1."
soll "Archiv in Ordnung, alles gelesen" "$(restic -r "$A" check --read-data 2>&1)" "no errors were found"
rm -rf /root/abbruch; restic -r "$A" restore latest --tag home --target /root/abbruch > /dev/null 2>&1
soll "zurückgeholt und gleich" "$(summe "/root/abbruch$H")" "$(summe "$H")"
# Prüfung von Hand und Bericht dürfen eine alte Sperre nicht für einen Fehler im Archiv halten
head -c 150000000 /dev/urandom > "$H/Dokumente/viel.bin"; systemctl reset-failed "$D"; abbrechen; soll "zweiter Abbruch" "$(sperren)" 1
soll "Prüfung von Hand" "$(/usr/local/sbin/sicherung-verwalten abfrage pruefen intern < /dev/null 2>&1; echo "Rückgabe $?")" "Rückgabe 0"; soll "Sperre danach weg" "$(sperren)." "0."
systemctl reset-failed "$D"; rm "$H/Dokumente/viel.bin"; head -c 150000000 /dev/urandom > "$H/Dokumente/viel.bin"; abbrechen; soll "dritter Abbruch" "$(sperren)" 1
systemctl start sicherung-bericht; soll "Bericht prüft das Archiv" "$(journalctl -u sicherung-bericht --since "$beginn" -o cat --no-pager)" "Prüfung bestanden"
soll "steht im Bericht" "$(journalctl -u sicherung-bericht --since "$beginn" -o cat --no-pager)" "1 alte Sperren entfernt"
echo "--- beschädigtes Archiv"; rm -rf /root/abbruch "$H/Dokumente/viel.bin"
V=/usr/local/sbin/sicherung-verwalten; n() { restic -r "$A" snapshots --json --no-lock | python3 -c 'import json,sys; print(len(json.load(sys.stdin)))'; }
# Ohne prune könnte ein Paket eines abgebrochenen Laufs getroffen werden. Das gehört zu keinem Stand, restic prüft es deshalb nicht.
restic -r "$A" prune --retry-lock 2m > /root/prune.log 2>&1 || { echo "prune ging nicht:"; tail -n 5 /root/prune.log; }; chown -R sicherung: "$A"
# Deshalb nur ein Paket nehmen, das im Index steht
for i in $(restic -r "$A" list index --no-lock); do restic -r "$A" cat index "$i" --no-lock; done 2> /dev/null | grep -oE '"id": ?"[0-9a-f]{64}"' | cut -d'"' -f4 | sort -u > /root/im-index
f="$(find "$A/data" -type f -size +1M | while read -r p; do if grep -qx "${p##*/}" /root/im-index; then echo "$p"; break; fi; done)"; [ -n "$f" ] || { echo "FEHLER  kein Paket zum Beschädigen"; exit 1; }; cp -p "$f" /root/gut; printf XXXX | dd of="$f" bs=1 seek=5000 conv=notrunc 2> /dev/null
# Nachgestellter Telegram-Server auf dem eigenen Rechner. Die Adresse kommt nur für diesen Test in die Einstellungen
cat > /root/tg.py <<'E'
import http.server, urllib.parse
class S(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        t = urllib.parse.parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())
        open("/root/tg.log", "a").write(t["text"][0].replace("\n", " / ") + "\n")
        self.send_response(200); self.end_headers(); self.wfile.write(b"{}")
    def log_message(self, *a): pass
http.server.HTTPServer(("127.0.0.1", 8099), S).serve_forever()
E
rm -f /root/tg.log; python3 /root/tg.py & tg=$!; tgk=/etc/sicherung/telegram.env; [ ! -e "$tgk" ] || mv "$tgk" "$tgk.vorher"
printf 'TELEGRAM_TOKEN=1:test\nTELEGRAM_CHAT=1\nTELEGRAM_API=http://127.0.0.1:8099\n' > "$tgk"; chown root:sicherung "$tgk"; chmod 640 "$tgk"; sleep 1
warnungen() { grep -c "ARCHIV BESCHÄDIGT: " /root/tg.log 2>/dev/null; }
soll "ganze Prüfung findet den Schaden" "$("$V" abfrage pruefen intern alles < /dev/null 2>&1; echo "Rückgabe $?")" $'FEHLER im Archiv, bitte nichts Altes löschen!\nRückgabe 1'
[ "$(warnungen)" = 1 ] && echo "ok      sofort per Telegram gewarnt" || { echo "FEHLER  Telegram: $(cat /root/tg.log 2>&1)"; rc=1; }
sed -i.vorher '/^BEHALTEN_TAEGLICH=/d' /etc/sicherung/sicherung.conf; echo 'BEHALTEN_TAEGLICH=(--keep-last 1)' >> /etc/sicherung/sicherung.conf
ids() { restic -r "$A" snapshots --json --no-lock | python3 -c 'import json,sys; print(*sorted(s["id"] for s in json.load(sys.stdin)), sep="\n")'; }
vorher="$(n)"; ids > /root/ids; systemctl start "$D"; nachher="$(n)"; [ -s /root/ids ] && [ -z "$(LC_ALL=C comm -23 /root/ids <(ids))" ] && [ "$nachher" -gt "$vorher" ] && echo "ok      nichts gelöscht ($vorher, danach $nachher Stände)" || { echo "FEHLER  gelöscht: $vorher, danach $nachher"; rc=1; }
soll "Hinweis dazu" "$(journalctl -u "$D" --since "$beginn" -o cat --no-pager)" "Alte Stände werden deshalb nicht gelöscht"
beginn="$(date '+%F %T')"; systemctl start sicherung-bericht; soll "Bericht warnt" "$(journalctl -u sicherung-bericht --since "$beginn" -o cat --no-pager)" "ARCHIV BESCHÄDIGT"
[ "$(warnungen)" = 1 ] && grep -q '^Sicherungsbericht' /root/tg.log && echo "ok      Bericht kam an, die Warnung nicht noch einmal" || { echo "FEHLER  Telegram: $(cat /root/tg.log 2>&1)"; rc=1; }
rm -f /var/lib/sicherung/status/archive/*/beschaedigt; systemctl start sicherung-bericht
echo "Bericht als erster Fund: $(warnungen) Warnungen (Stichprobe von 5 GB, liest hier alles)"; [ "$(warnungen)" = 2 ] || { echo "FEHLER  Bericht hat nicht gewarnt"; rc=1; }
kill "$tg"; rm -f "$tgk"; [ ! -e "$tgk.vorher" ] || mv "$tgk.vorher" "$tgk"
cat /root/gut > "$f"; soll "repariert, ganz geprüft" "$("$V" abfrage pruefen intern alles < /dev/null 2>&1)" "BESTANDEN: Das ganze Archiv"
systemctl start "$D"; [ "$(n)" -lt "$nachher" ] && echo "ok      danach wird wieder aufgeräumt ($(n) Stände)" || { echo "FEHLER  nicht aufgeräumt: $(n)"; rc=1; }
cat /etc/sicherung/sicherung.conf.vorher > /etc/sicherung/sicherung.conf; rm /etc/sicherung/sicherung.conf.vorher
echo "--- externe Platte: erst prüfen, dann aufräumen"
grep -q '"probe|' /etc/sicherung/sicherung.conf || "$V" platte-neu probe TESTa home < /dev/null 2>&1 | tail -n 2
beginn="$(date '+%F %T')"; runuser -l test -c "export RESTWELL_SPRACHE=de XDG_RUNTIME_DIR=/run/user/$(id -u test); sicherung.sh extern probe" < /dev/null 2>&1 | tail -n 3
for _ in {1..60}; do [ "$(systemctl show -p ActiveState --value sicherung-extern@probe)" = activating ] || break; sleep 2; done
p="$(journalctl -u sicherung-extern@probe --since "$beginn" -o cat --no-pager)"; soll "externe Sicherung" "$p" 'Sicherung auf "probe" fertig.'; soll "geprüft" "$p" "no errors were found"
echo "ENDE rc $rc"
