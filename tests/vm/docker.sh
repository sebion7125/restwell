#!/usr/bin/env bash
# In der VM, als root, nach distribution.sh: echtes Docker. Werden seine Daten gesichert, fällt auf, wenn es nicht antwortet, und kommen sie zurück?
set -uo pipefail
[ "$(uname -n)" = testrechner ] || { echo "nur in der Test-VM"; exit 1; }
rc=0; soll() { if [[ "$2" == *"$3"* ]]; then echo "ok      $1"; else echo "FEHLER  $1: erwartet \"$3\", bekommen: ${2:0:600}"; rc=1; fi; }
export RESTIC_PASSWORD=geheim-nur-test RESTWELL_SPRACHE=de; R=/var/lib/sicherung/archiv/restic-archiv; F=/var/lib/sicherung-system/fertig
sammeln() { systemctl start sicherung-system.service; systemctl show -p Result --value sicherung-system; }
M=/var/lib/sicherung-system/docker-angehalten; warte='exec 3<> <(:); while :; do read -rt 5 -u 3; done'; lage() { docker inspect -f '{{.State.Paused}} {{.State.Running}}' "$1"; }
# Nach dem normalen Lauf: docker.sh vor-neustart, Rechner neu starten, docker.sh nach-neustart
if [ "${1:-}" = vor-neustart ]; then
  systemctl enable docker.service > /dev/null 2>&1; docker rm -f immer einmal > /dev/null 2>&1
  docker run -d --name immer --restart always -v daten:/daten --entrypoint /bin/bash probe -c "$warte" > /dev/null; docker run -d --name einmal -v daten:/daten --entrypoint /bin/bash probe -c "$warte" > /dev/null
  printf '#!/bin/sh\n[ "$1" != unpause ] || exit 1\nexec %s "$@"\n' "$(command -v docker)" > /usr/local/bin/docker; chmod 755 /usr/local/bin/docker
  soll "vor dem Neustart stehen beide und sind gemerkt" "$(sammeln) $(lage immer) $(lage einmal) $(cut -f2,3 $M | sort | tr '\t\n' '  ')" "success true true true true einmal angehalten immer angehalten"
  rm -f /usr/local/bin/docker; cat /proc/sys/kernel/random/boot_id > /root/start.alt; echo "ENDE rc $rc"; exit "$rc"
elif [ "${1:-}" = nach-neustart ]; then
  soll "wirklich neu gestartet" "$(cmp -s /root/start.alt /proc/sys/kernel/random/boot_id || echo ja)" ja
  for _ in {1..30}; do [ "$(lage immer)" = "false true" ] && break; sleep 1; done
  soll "keine Pause von Restwell übrig, mit automatischem Start läuft es" "$(lage immer)" "false true"; soll "ohne automatischen Start ist es beendet, nicht angehalten" "$(lage einmal)" "false false"
  docker pause immer > /dev/null; soll "nach dem Neustart selbst angehalten: bleibt stehen, der alte Eintrag ist weg" "$(sammeln) $(lage immer) $(cat $M 2>/dev/null)." "success true true ."
  docker rm -f immer einmal > /dev/null; echo "ENDE rc $rc"; exit "$rc"
fi
if command -v apt-get >/dev/null; then apt-get update; DEBIAN_FRONTEND=noninteractive apt-get install -y docker.io
elif command -v dnf >/dev/null; then dnf install -y moby-engine || dnf install -y docker
elif command -v pacman >/dev/null; then /usr/bin/pacman -S --noconfirm docker
else /usr/bin/zypper --non-interactive install docker; fi > /root/docker.log 2>&1
letzter() { restic -r "$R" snapshots --no-lock --json --latest 1 --tag system | python3 -Ic 'import json,sys; s=max(json.load(sys.stdin), key=lambda s: s["time"]); print("halb" if "unvollstaendig" in s["tags"] else "ganz")'; }
systemctl stop docker.socket docker.service 2>/dev/null; systemctl mask --runtime docker.socket docker.service > /dev/null 2>&1
soll "antwortet schon beim ersten Mal nicht: Lücke" "$(sammeln) $(cat $F/luecken 2>/dev/null)." "success Docker: Es antwortet nicht."
cp /etc/sicherung/system-ausnahmen.txt /root/ausnahmen.alt; echo /var/lib/docker >> /etc/sicherung/system-ausnahmen.txt
soll "ausdrücklich abgewählt: keine Lücke" "$(sammeln) $(cat $F/luecken 2>/dev/null)." "success ."; cp /root/ausnahmen.alt /etc/sicherung/system-ausnahmen.txt
systemctl unmask --runtime docker.socket docker.service > /dev/null 2>&1; systemctl start docker.service; soll "Docker läuft" "$(docker info > /dev/null 2>&1 && echo ja)" ja
# Ein Programm, das ständig in sein Volume schreibt. Ohne Netz gebaut, aus dem System der VM selbst
{ echo /bin/bash; ldd /bin/bash | grep -o '/[^ ]*'; } | sort -u | tar cf - -h -T - 2>/dev/null | docker import - probe > /dev/null 2>&1
docker run -d --name schreiber -v daten:/daten --entrypoint /bin/bash probe -c 'exec 3<> <(:); i=0; while :; do i=$((i+1)); echo $i >> /daten/zahlen; read -rt 0.01 -u 3; done' > /dev/null 2>>/root/docker.log
sleep 2; wo="$(docker info --format '{{.DockerRootDir}}')/volumes/daten/_data/zahlen"; soll "Programm schreibt" "$([ -s "$wo" ] && echo ja)" ja
soll "angehalten und vollständig gesammelt" "$(sammeln) $(cat $F/luecken $F/unstimmig 2>/dev/null). $(docker inspect -f '{{.State.Paused}} {{.State.Running}}' schreiber)" "success . false true"
soll "mit Zeitpunkt" "$(cat $F/docker-stand)" "$(date +%F)"; zahl="$(tar xOf $F/docker-volumes.tar ./daten/_data/zahlen | sha256sum)"
systemctl start sicherung-taeglich.service; soll "gesichert: vollständig" "$(letzter)" ganz; echo "2026-12-01 03:45:00" > $F/docker-stand
echo "--- Fortsetzen scheitert"
# Steht im Suchpfad vor dem echten Docker und lehnt nur das Fortsetzen ab
echtes="$(command -v docker)"; printf '#!/bin/sh\n[ "$1" != unpause ] || exit 1\nexec %s "$@"\n' "$echtes" > /usr/local/bin/docker; chmod 755 /usr/local/bin/docker
"$echtes" run -d --name pause --entrypoint /bin/bash probe -c 'exec 3<> <(:); while :; do read -rt 5 -u 3; done' > /dev/null; "$echtes" pause pause > /dev/null
steht() { "$echtes" inspect -f '{{.State.Paused}}' "$1"; }; gemerkt() { cut -f2 /var/lib/sicherung-system/docker-angehalten 2>/dev/null | paste -sd ' '; }
soll "gesammelt, das Programm steht aber und ist gemerkt" "$(sammeln) $(steht schreiber) $(gemerkt)." "success true schreiber."
systemctl start sicherung-taeglich.service; soll "der Lauf nennt es mit dem Befehl" "$(journalctl --no-pager _SYSTEMD_INVOCATION_ID="$(systemctl show -p InvocationID --value sicherung-taeglich)")" "sudo docker unpause schreiber"
rm -f /usr/local/bin/docker; soll "der nächste Lauf setzt es fort" "$(sammeln) $(steht schreiber) $(gemerkt)." "success false ."
soll "selbst Angehaltenes bleibt angehalten" "$(steht pause)" true; "$echtes" rm -f pause > /dev/null; systemctl start sicherung-taeglich.service
zahl="$(tar xOf $F/docker-volumes.tar ./daten/_data/zahlen | sha256sum)"; echo "2026-12-01 03:45:00" > $F/docker-stand
echo "--- Docker antwortet nicht"
systemctl stop docker.socket docker.service; systemctl mask --runtime docker.socket docker.service > /dev/null 2>&1
soll "Lücke, mit dem Zeitpunkt der alten Daten" "$(sammeln) $(cat $F/luecken)" "success Docker: Es antwortet nicht, die Daten der Programme darin sind noch vom 2026-12-01 03:45:00"
soll "die alten Daten bleiben, mit ihrem Zeitpunkt" "$(tar xOf $F/docker-volumes.tar ./daten/_data/zahlen | sha256sum) $(cat $F/docker-stand)" "$zahl 2026-12-01 03:45:00"
systemctl start sicherung-taeglich.service; soll "gesichert: unvollständig" "$(letzter)" halb
systemctl unmask --runtime docker.socket docker.service > /dev/null 2>&1; systemctl start docker.service; docker rm -f schreiber > /dev/null 2>&1
echo "--- Zurückholen aus dem Archiv"
k="$(restic -r "$R" snapshots --no-lock --json --tag system | python3 -Ic 'import json,sys; print(max((s for s in json.load(sys.stdin) if "unvollstaendig" not in s["tags"]), key=lambda s: s["time"])["id"])')"
rm -rf /root/hol; restic -r "$R" restore --no-lock "$k" --target /root/hol > /dev/null 2>&1; soll "im Archiv liegen genau die Daten von damals" "$(tar xOf /root/hol$F/docker-volumes.tar ./daten/_data/zahlen | sha256sum)" "$zahl"
zurueck() { runuser -l test -c "export RESTWELL_SPRACHE=de RESTIC_PASSWORD=geheim-nur-test ARBEIT=\$HOME/zurueck3; { echo; yes ja | head -n 40; } | bash /usr/local/lib/sicherung/wiederherstellen.sh $R" 2>&1; }
# Ein Programm läuft noch: Seine Daten fasst das Skript nicht an
docker volume rm daten > /dev/null; docker run -d --name laeuft -v daten:/daten --entrypoint /bin/bash probe -c 'echo neu > /daten/zahlen; exec 3<> <(:); while :; do read -rt 5 -u 3; done' > /dev/null; sleep 2
soll "Programm läuft noch: gesagt" "$(zurueck)" "In Docker laufen noch Programme"; soll "und nichts verändert" "$(cat "$wo") $(docker inspect -f '{{.State.Running}}' laeuft)" "neu true"; docker rm -f laeuft > /dev/null
docker volume rm daten > /dev/null; soll "Daten gelöscht" "$([ -e "$wo" ] || echo weg)" weg; systemctl stop docker.socket docker.service
a="$(zurueck)"
soll "Skript läuft durch" "$a" "=== Fertig ==="; soll "Docker lief nicht, die Daten sind trotzdem wieder da" "$(sha256sum < "$wo")" "$zahl"
soll "und Docker kennt sie" "$(docker run --rm -v daten:/daten --entrypoint /bin/bash probe -c 'read -r x < /daten/zahlen; echo "erste $x"' 2>&1)" "erste 1"
soll "Docker ist wieder da: keine Lücke" "$(sammeln) $(cat $F/luecken 2>/dev/null)." "success ."
echo "ENDE rc $rc"; exit "$rc"
