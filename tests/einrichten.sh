#!/usr/bin/env bash
# Installieren und Aktualisieren, wenn die Platte voll wird. Das ganze einrichten.sh läuft samt dienste.sh in einer kleinen Welt, ohne root und ohne systemd.
# Ab dem N-ten Handgriff lässt sich nichts mehr schreiben. Danach muss überall das Alte oder das Neue ganz dastehen, und ein zweiter Anlauf muss alles nachholen.
# Aufruf: tests/einrichten.sh [TEIL/TEILE]
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")/.." || exit 1
TEIL="${1:-0/1}"; T="$(mktemp -d)"; trap 'rm -rf "${T:?}"' EXIT; rc=0; W="$T/w"; trap '' XFSZ
fehler() { echo "FEHLER $*"; rc=1; }
mkdir -p "$T/bin" "$T/alt/heim" "$T/tmp"; ich="$(id -un)"
stub() { printf '#!/bin/bash\n%s\n' "$2" > "$T/bin/$1"; chmod 755 "$T/bin/$1"; }
# Zählt die Handgriffe. Beim N-ten wird die Platte für das Skript voll, das ihn aufgerufen hat, und für alles, was es danach startet
zaehlen='if [ ! -e "'"$T"'/voll" ]; then read -r n < "'"$T"'/zahl"; read -r g < "'"$T"'/grenze"; n=$((n + 1)); echo "$n" > "'"$T"'/zahl"
  if [ "$n" = "$g" ]; then : > "'"$T"'/voll"; prlimit --pid "$PPID" --fsize=0:; prlimit --pid "$$" --fsize=0:; fi; fi'
attrappen() {   # Ohne Störung muss nichts gezählt werden, das geht viel schneller
for b in cp mv sync sed chmod awk; do stub "$b" "$zaehlen"$'\n'"exec $(type -P "$b") \"\$@\""; done
stub install "$zaehlen"$'\na=(); while [ $# -gt 0 ]; do case "$1" in -o|-g) shift 2 ;; *) a+=("$1"); shift ;; esac; done; exec '"$(type -P install)"' "${a[@]}"'
stub id 'case "$1" in -u) echo 0 ;; *) echo 1000 ;; esac'
stub getent 'case "$2" in sicherung*) echo "$2:x:990:990::/:/x" ;; *) echo "$2:x:1000:1000::'"$W"'/heim:/bin/bash" ;; esac'
stub systemctl 'case "$1" in is-enabled) exit 1 ;; esac'
for b in chown useradd visudo semodule sleep; do stub "$b" ":"; done; stub selinuxenabled 'exit 1'
}
attrappen; mkdir "$T/schnell"; cp "$T"/bin/* "$T/schnell/"; rm "$T"/schnell/{cp,mv,sync,sed,chmod,awk}; "$(type -P sed)" -i '/voll\|echo "$n"\|fi; fi/d' "$T/schnell/install"
welt() {   # welt ORDNER: das Paket, mit Pfaden in die kleine Welt
  cp -r paket "$1"; rm -rf "$1/__pycache__"
  sed -i -E "s#(^|[^A-Za-z0-9_.~}/])/(etc|usr/local|var/lib)/#\1$W/\2/#g; s#^export PATH=[^ ]*#export PATH=\$ATTRAPPEN:$PATH#; s#^python3 -I \"\\\$LIB/zurueckdrehen.py\" uebernahme.*#:#; s#/sys/class/power_supply#/gibtesnicht#" "$1"/*.sh
}
welt "$T/neu-p"; welt "$T/alt-p"
for f in "$T"/alt-p/*.{sh,py}; do echo "# vorige Fassung" >> "$f"; done; sed -i 's/^Description=Restwell: /&vorher /' "$T/alt-p/dienste.sh"; echo "Fassung 18, Stand 1.1.2026" > "$T/alt-p/fassung"
einrichten() {   # einrichten PAKET GRENZE
  echo 0 > "$T/zahl"; echo "$2" > "$T/grenze"; rm -f "$T/voll"
  ( cd "$T/$1" && printf '%s\n' "$PASSWORT" | TMPDIR="$T/tmp" ATTRAPPEN="$T/$([ "$2" = 0 ] && echo schnell || echo bin)" bash -p ./einrichten.sh "$ich" "$FRAGE" "$FRAGE" "$T/ssh" de 2>&1 ) | cat > "$T/aus"      # Was auf dem Bildschirm steht, braucht keinen Platz
  return "${PIPESTATUS[0]}"
}
frisch() { rm -rf "$W"; cp -a "$T/alt" "$W"; mkdir -p "$W"/{etc/{sudoers.d,systemd/system},usr/local/{bin,sbin,lib,share},var/lib}; }
bild() { ( cd "$W" && find . -type f ! -path './var/*' -print0 | sort -z | xargs -0r sha256sum ); }
mkdir "$T/ssh"; for f in config schluessel known_hosts; do head -c 3000 /dev/urandom | base64 > "$T/ssh/$f"; done

pruefen() {   # pruefen FALL: Ausgang ist $T/alt
  local n ende a b r datei summe halb nur_alt nur_neu i
  frisch; bild > "$T/bild-alt"; einrichten neu-p 99999 || { fehler "$1: läuft ohne Störung nicht"; tail -5 "$T/aus"; return; }
  ende="$(cat "$T/zahl")"; bild > "$T/bild-neu"; i=0
  declare -A A=() N=() GESEHEN=(); while read -r summe datei; do A[$datei]="$summe"; done < "$T/bild-alt"; while read -r summe datei; do N[$datei]="$summe"; done < "$T/bild-neu"
  for ((n = 1; n <= ende; n++)); do
    if [ $((n % ${TEIL#*/})) != "${TEIL%/*}" ]; then continue; fi
    # Das Danebenlegen der Programme ist immer derselbe Ablauf. Jede Stelle davon prüft nur „Update“
    if [ "$1" != Update ] && [ "$n" -le 150 ] && [ $((n % 7)) != 0 ]; then continue; fi
    frisch; einrichten neu-p "$n"; r=$?; bild > "$T/bild"; i=$((i + 1)); halb=""; nur_alt=""; nur_neu=""; local -A da=()
    while read -r summe datei; do da[$datei]=1
      if [ "$summe" != "${A[$datei]:-}" ] && [ "$summe" != "${N[$datei]:-}" ] && [ "$summe" != "${ZWISCHEN[$datei]:-}" ]; then halb+=" $datei"; fi
      if [[ "$datei" == ./usr/local/* ]] && [[ "$datei" != */paket/fassung ]] && [ "${A[$datei]:-}" != "${N[$datei]:-}" ]; then if [ "$summe" = "${N[$datei]:-}" ]; then nur_neu="$datei"; else nur_alt="$datei"; fi; fi
    done < "$T/bild"
    for datei in "${!A[@]}"; do if [ -z "${da[$datei]:-}" ]; then halb+=" fehlt:$datei"; fi; done
    if [ -n "$halb" ]; then fehler "$1, voll ab $n: halb oder übrig:${halb:0:200}"; fi
    if [ -n "$nur_alt" ] && [ -n "$nur_neu" ]; then fehler "$1, voll ab $n: alte und neue Programme gemischt ($nur_alt, $nur_neu)"; fi
    a="$(grep '/paket/fassung$' "$T/bild")"; b="$(grep '/paket/fassung$' "$T/bild-neu")"
    if [ "$r" != 0 ] && [ "$a" = "$b" ]; then fehler "$1, voll ab $n: gescheitert, gilt aber als installiert"; fi
    if [ "$r" = 0 ] && ! cmp -s "$T/bild" "$T/bild-neu"; then fehler "$1, voll ab $n: meldet Erfolg, es fehlt aber etwas: $(diff "$T/bild" "$T/bild-neu" | head -3 | cut -c1-160)"; fi
    if [ -n "$(ls -A "$T/tmp")" ]; then fehler "$1, voll ab $n: Zwischendateien bleiben liegen"; rm -rf "${T:?}/tmp"; mkdir "$T/tmp"; fi
    # Sieht es danach genauso aus wie bei einer früheren Stelle, ist auch der zweite Anlauf derselbe
    b="$(sha256sum < "$T/bild") $(cd "$W" && find . -type d | sort | sha256sum)"; if [ -n "${GESEHEN[$b]:-}" ]; then continue; fi; GESEHEN[$b]=1
    einrichten neu-p 0 || fehler "$1, voll ab $n: zweiter Anlauf scheitert: $(tail -2 "$T/aus")"
    bild > "$T/bild"; if ! cmp -s "$T/bild" "$T/bild-neu"; then fehler "$1, voll ab $n: nach dem zweiten Anlauf fehlt etwas: $(diff "$T/bild" "$T/bild-neu" | head -3 | cut -c1-160)"; fi
    if [ "$rc" != 0 ]; then return; fi
  done
  echo "ok $1: $i Stellen, ${#GESEHEN[@]} verschiedene Zustände"
}
declare -A ZWISCHEN=()      # übernommen, aber noch nicht ergänzt: auch das ist vollständig
FRAGE=ja; PASSWORT="ein-langes-Passwort-mit-Ende"; pruefen "neu installiert"
# Umstieg von einer Fassung, bei der noch alles im Home lag
a="$T/alt/heim/.config/sicherung"; mkdir -p "$a/.paket"; PASSWORT=""
printf 'BEHALTEN_TAEGLICH=(--keep-daily 7)\nCLOUD_LIMIT=123\nQUELLEN=("home|%s")\n' "$W/heim" > "$a/sicherung.conf"; echo /mnt/Eigenes | tee "$a/cloud.txt" > "$a/.paket/cloud.txt"; echo altes-Passwort > "$a/passwort"; echo "TELEGRAM_CHAT=1" > "$a/telegram.env"
ZWISCHEN[./etc/sicherung/.paket/cloud.txt]="$(sha256sum < "$a/cloud.txt" | cut -d' ' -f1)"
ZWISCHEN[./etc/sicherung/sicherung.conf]="$({ cat "$a/sicherung.conf"; printf '\nBENUTZER="%s"\n' "$ich"; } | sha256sum | cut -d' ' -f1)"
pruefen "Einstellungen übernommen"; rm -r "$a"; ZWISCHEN=()
# Update: eigene Liste, und eine Einstellung fehlt noch
PASSWORT=Geheim; frisch; einrichten alt-p 0 || { fehler "vorige Fassung lässt sich nicht einrichten"; tail -5 "$T/aus"; }
echo "/mnt/Eigenes" > "$W/etc/sicherung/cloud.txt"; "$(type -P sed)" -i '/^CLOUD_LIMIT=/d' "$W/etc/sicherung/sicherung.conf"; rm -rf "$T/alt"; cp -a "$W" "$T/alt"
FRAGE=""; PASSWORT=""; pruefen "Update"
if [ "$(cat "$W/etc/sicherung/cloud.txt")" = /mnt/Eigenes ]; then echo "ok eigene Liste bleibt"; else fehler "eigene Liste ersetzt"; fi

# Vorher nachsehen, ob genug Platz da ist
source paket/texte.sh
aus="$(df() { printf 'Kopf\n%s\n' "$DF"; }; for DF in "60000 1000 5000" "40000 1000 5000" "60000 9000 10" "60000 0 0" "60000 - -" "- - -" ""; do if platz_da 50 /x > /dev/null; then printf 'ja '; else printf 'nein '; fi; done)"
if [ "$aus" = "ja nein nein ja ja ja ja " ]; then echo "ok Platz vorher geprüft, Unbekanntes hält nicht auf"; else fehler "Platz vorher: $aus"; fi
# mount-platten.sh gehört dem Benutzer: ganz oder gar nicht, und die Kopie des Originals bleibt
# shellcheck disable=SC1090
source <("$(type -P sed)" -n '/^ersetzen() {/,/^}/p' paket/install.sh)
head -c 9000 /dev/urandom | base64 > "$T/original"; head -c 20000 /dev/urandom | base64 > "$T/neues"; cp "$T/original" "$T/mount.sh"
( set -e; ulimit -f 5; ersetzen "$T/mount.sh" "$T/neues" ) > /dev/null 2>&1
if cmp -s "$T/mount.sh" "$T/original"; then echo "ok mount-platten.sh: kein Platz, unverändert"; else fehler "mount-platten.sh halb geschrieben"; fi
( set -e; ulimit -f 15; ersetzen "$T/mount.sh" "$T/neues" ) > /dev/null 2>&1
if cmp -s "$T/mount.sh" "$T/original" && [ ! -e "$T/mount.sh.neu" ]; then echo "ok mount-platten.sh: nur für die Kopie Platz, unverändert"; else fehler "mount-platten.sh halb umgestellt"; fi
( set -e; ersetzen "$T/mount.sh" "$T/neues"; ersetzen "$T/mount.sh" "$T/neues" ) > /dev/null 2>&1
if cmp -s "$T/mount.sh" "$T/neues" && cmp -s "$T/mount.sh.vor-sicherung-17" "$T/original"; then echo "ok mount-platten.sh: später umgestellt, Original aufgehoben"; else fehler "Kopie von mount-platten.sh"; fi
if [ "$rc" = 0 ]; then echo "bestanden"; fi
exit "$rc"
