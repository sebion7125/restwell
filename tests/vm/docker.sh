#!/usr/bin/env bash
# In der VM, als root, nach distribution.sh: echtes Docker. Werden seine Daten gesichert, fällt auf, wenn es nicht antwortet, und kommen sie zurück?
set -uo pipefail
[ "$(uname -n)" = testrechner ] || { echo "nur in der Test-VM"; exit 1; }
rc=0; soll() { if [[ "$2" == *"$3"* ]]; then echo "ok      $1"; else echo "FEHLER  $1: erwartet \"$3\", bekommen: ${2:0:600}"; rc=1; fi; }
export RESTIC_PASSWORD=geheim-nur-test RESTWELL_SPRACHE=de; R=/var/lib/sicherung/archiv/restic-archiv; F=/var/lib/sicherung-system/fertig
if command -v apt-get >/dev/null; then apt-get update; DEBIAN_FRONTEND=noninteractive apt-get install -y docker.io
elif command -v dnf >/dev/null; then dnf install -y moby-engine || dnf install -y docker
elif command -v pacman >/dev/null; then /usr/bin/pacman -S --noconfirm docker
else /usr/bin/zypper --non-interactive install docker; fi > /root/docker.log 2>&1
sammeln() { systemctl start sicherung-system.service; systemctl show -p Result --value sicherung-system; }
letzter() { restic -r "$R" snapshots --no-lock --json --latest 1 --tag system | python3 -Ic 'import json,sys; s=max(json.load(sys.stdin), key=lambda s: s["time"]); print("halb" if "unvollstaendig" in s["tags"] else "ganz")'; }
systemctl stop docker.socket docker.service 2>/dev/null; systemctl mask --runtime docker.socket docker.service > /dev/null 2>&1
soll "installiert, aber nie benutzt: keine Lücke" "$(sammeln) $(cat $F/luecken 2>/dev/null)." "success ."
systemctl unmask --runtime docker.socket docker.service > /dev/null 2>&1; systemctl start docker.service; soll "Docker läuft" "$(docker info > /dev/null 2>&1 && echo ja)" ja
# Ein Programm, das ständig in sein Volume schreibt. Ohne Netz gebaut, aus dem System der VM selbst
{ echo /bin/bash; ldd /bin/bash | grep -o '/[^ ]*'; } | sort -u | tar cf - -h -T - 2>/dev/null | docker import - probe > /dev/null 2>&1
docker run -d --name schreiber -v daten:/daten --entrypoint /bin/bash probe -c 'exec 3<> <(:); i=0; while :; do i=$((i+1)); echo $i >> /daten/zahlen; read -rt 0.01 -u 3; done' > /dev/null 2>>/root/docker.log
sleep 2; wo="$(docker info --format '{{.DockerRootDir}}')/volumes/daten/_data/zahlen"; soll "Programm schreibt" "$([ -s "$wo" ] && echo ja)" ja
soll "angehalten und vollständig gesammelt" "$(sammeln) $(cat $F/luecken $F/unstimmig 2>/dev/null). $(docker inspect -f '{{.State.Paused}} {{.State.Running}}' schreiber)" "success . false true"
soll "mit Zeitpunkt" "$(cat $F/docker-stand)" "$(date +%F)"; zahl="$(tar xOf $F/docker-volumes.tar ./daten/_data/zahlen | sha256sum)"
systemctl start sicherung-taeglich.service; soll "gesichert: vollständig" "$(letzter)" ganz; echo "2026-12-01 03:45:00" > $F/docker-stand
echo "--- Docker antwortet nicht"
systemctl stop docker.socket docker.service; systemctl mask --runtime docker.socket docker.service > /dev/null 2>&1
soll "Lücke, mit dem Zeitpunkt der alten Daten" "$(sammeln) $(cat $F/luecken)" "success Docker: Es antwortet nicht, die Daten der Programme darin sind noch vom 2026-12-01 03:45:00"
soll "die alten Daten bleiben, mit ihrem Zeitpunkt" "$(tar xOf $F/docker-volumes.tar ./daten/_data/zahlen | sha256sum) $(cat $F/docker-stand)" "$zahl 2026-12-01 03:45:00"
systemctl start sicherung-taeglich.service; soll "gesichert: unvollständig" "$(letzter)" halb
systemctl unmask --runtime docker.socket docker.service > /dev/null 2>&1; systemctl start docker.service; docker rm -f schreiber > /dev/null 2>&1
soll "Docker ist wieder da: keine Lücke" "$(sammeln) $(cat $F/luecken 2>/dev/null)." "success ."
echo "ENDE rc $rc"; exit "$rc"
