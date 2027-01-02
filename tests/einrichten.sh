#!/usr/bin/env bash
# Installieren und Aktualisieren, wenn die Platte voll wird. Das ganze einrichten.sh läuft samt dienste.sh in einer kleinen Welt, ohne root und ohne systemd.
# Beim N-ten Handgriff geht etwas schief, auf drei Arten: „voll“ ab da lässt sich nichts mehr schreiben (Umbenennen geht noch), „mv“ ab da scheitert jedes Umbenennen, auch der
# Austausch des Programmordners, „aus“ der Strom fällt aus, und alles endet sofort. Danach muss überall das Alte oder das Neue ganz dastehen. Gemischt darf es nur sein, solange
# die Liste „unfertig“ jede Benutzung sperrt. Ein Neustart oder ein zweiter Anlauf muss alles nachholen.
# Aufruf: tests/einrichten.sh [TEIL/TEILE]
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")/.." || exit 1
TEIL="${1:-0/1}"; T="$(mktemp -d)"; trap 'rm -rf "${T:?}"' EXIT; rc=0; W="$T/w"; trap '' XFSZ
fehler() { echo "FEHLER $*"; rc=1; }
mkdir -p "$T/bin" "$T/alt/heim" "$T/tmp"; ich="$(id -un)"
stub() { printf '#!/bin/bash\n%s\n' "$2" > "$T/bin/$1"; chmod 755 "$T/bin/$1"; }
# Zählt die Handgriffe. Beim N-ten wird die Platte für das Skript voll, das ihn aufgerufen hat, und für alles, was es danach startet
zaehlen='if [ ! -e "'"$T"'/voll" ]; then read -r n < "'"$T"'/zahl"; read -r g < "'"$T"'/grenze"; n=$((n + 1)); echo "$n" > "'"$T"'/zahl"; if [ "$g" = 99999 ]; then echo "${0##*/}" >> "'"$T"'/folge"; fi
  if [ "$n" = "$g" ]; then : > "'"$T"'/voll"; case "$ART" in voll) prlimit --pid "$PPID" --fsize=0:; prlimit --pid "$$" --fsize=0: ;; aus) kill -KILL 0 ;; esac; fi; fi
if [ "$ART" = mv ] && [ -e "'"$T"'/voll" ]; then case "${0##*/} $*" in mv\ *|python3*umbenennen*) echo "$0: geht nicht" >&2; exit 1 ;; esac; fi'
attrappen() {   # Ohne Störung muss nichts gezählt werden, das geht viel schneller
for b in cp mv sync sed chmod awk python3; do stub "$b" "$zaehlen"$'\n'"exec $(type -P "$b") \"\$@\""; done
stub install "$zaehlen"$'\na=(); while [ $# -gt 0 ]; do case "$1" in -o|-g) shift 2 ;; *) a+=("$1"); shift ;; esac; done; exec '"$(type -P install)"' "${a[@]}"'
stub id 'case "$1" in -u) echo 0 ;; *) echo 1000 ;; esac'
stub getent 'case "$2" in sicherung*) echo "$2:x:990:990::/:/x" ;; *) echo "$2:x:1000:1000::'"$W"'/heim:/bin/bash" ;; esac'
stub systemctl 'case "$1" in is-enabled) exit 1 ;; list-units) [ ! -e "'"$T"'/abfrage-kaputt" ] || exit 1; cat "'"$T"'/laeuft" 2>/dev/null; true ;; daemon-reload) ! { [ -e "'"$T"'/reload-kaputt" ] && [ -e "'"$W"'/usr/local/lib/sicherung/unfertig" ]; } ;; show) cat "'"$T"'/hauptprozess" 2>/dev/null || echo 0 ;; esac'
stub readlink 'case "$1" in /proc/*/ns/mnt) echo gleich ;; *) exec '"$(type -P readlink)"' "$@" ;; esac'
for b in chown useradd visudo semodule sleep; do stub "$b" ":"; done; stub selinuxenabled 'exit 1'
}
attrappen; mkdir "$T/schnell"; cp "$T"/bin/* "$T/schnell/"; rm "$T"/schnell/{cp,mv,sync,sed,chmod,awk,python3}; "$(type -P sed)" -i '/voll\|echo "$n"\|fi; fi\|ART/d' "$T/schnell/install"
welt() {   # welt ORDNER: das Paket, mit Pfaden in die kleine Welt
  cp -r paket "$1"; rm -rf "$1/__pycache__"
  sed -i -E "s#(^|[^A-Za-z0-9_.~}/])/(etc|usr/local|var/lib)/#\1$W/\2/#g; s#^export PATH=[^ ]*#export PATH=\$ATTRAPPEN:$PATH#; s#^python3 -I \"\\\$LIB/zurueckdrehen.py\" uebernahme.*#:#; s#/sys/class/power_supply#/gibtesnicht#; s#/run/restwell#$T/restwell#g; s#flock -s -w 180#flock -s -w 1#g" "$1"/*.sh
}
welt "$T/neu-p"; welt "$T/alt-p"
for f in "$T"/alt-p/*.{sh,py}; do echo "# vorige Fassung" >> "$f"; done; sed -i 's/^Description=Restwell: /&vorher /' "$T/alt-p/dienste.sh"; echo "Fassung 18, Stand 1.1.2026" > "$T/alt-p/fassung"
ART=voll; MIT=""
einrichten() {   # einrichten PAKET GRENZE. Eigene Sitzung, damit ein Stromausfall nicht auch diesen Test trifft
  echo 0 > "$T/zahl"; echo "$2" > "$T/grenze"; rm -f "$T/voll"
  ( cd "$T/$1" && printf '%s\n' "$PASSWORT" | TMPDIR="$T/tmp" ART="$ART" ATTRAPPEN="$T/$([ "$2" = 0 ] && echo schnell || echo bin)" setsid -w bash -p ./einrichten.sh "$ich" "$FRAGE" "$FRAGE" "$T/ssh" de 2>&1 ) | cat > "$T/aus"      # Was auf dem Bildschirm steht, braucht keinen Platz
  return "${PIPESTATUS[0]}"
}
frisch() { rm -rf "${W:?}"; cp -a "$T/alt" "$W"; mkdir -p "$W"/{etc/{sudoers.d,systemd/system},usr/local/{bin,sbin,lib,share},var/lib}; }
hochfahren() {   # was der Dienst datensicherung-abschliessen nach einem Neustart tut, samt seinen Bedingungen
  local l="$W/usr/local/lib/sicherung"; rm -f "$T/voll"; echo 0 > "$T/grenze"
  if [ -e "$W/etc/systemd/system/datensicherung-abschliessen.service" ] && { [ -e "$l/unfertig" ] || [ -e "$l/dienste-offen" ] || [ -e "$l.alt" ]; }; then
    [ -e "$l" ] || mv -T "$l.alt" "$l" || return 1
    if [ -e "$l/abschliessen.sh" ]; then ATTRAPPEN="$T/schnell" "$l/abschliessen.sh" start > "$T/aus" 2>&1; fi
  fi
}
bild() { ( cd "$W" && find . -type f ! -path './var/*' -print0 | sort -z | xargs -0r sha256sum ); }
mkdir "$T/ssh"; for f in config schluessel known_hosts; do head -c 3000 /dev/urandom | base64 > "$T/ssh/$f"; done

pruefen() {   # pruefen FALL [ART]: Ausgang ist $T/alt
  local n ende a b r datei wann summe halb nur_alt nur_neu i was="$1${2:+, $2}" gesperrt gleich; ART="${2:-voll}"
  frisch; bild > "$T/bild-alt"; rm -f "$T/folge"; einrichten neu-p 99999 || { fehler "$was: läuft ohne Störung nicht"; tail -5 "$T/aus"; return; }
  ende="$(cat "$T/zahl")"; bild > "$T/bild-neu"; i=0
  if grep -q '\.neu\|\.alt\|\.bisher\|/unfertig\|/conf-vorher\|/dienste-offen' "$T/bild-neu"; then fehler "$was: ohne Störung bleibt etwas liegen: $(grep -m3 '\.neu\|\.alt\|fertig\|offen' "$T/bild-neu")"; fi
  declare -A A=() N=() GESEHEN=(); while read -r summe datei; do A[$datei]="$summe"; done < "$T/bild-alt"; while read -r summe datei; do N[$datei]="$summe"; done < "$T/bild-neu"
  local -a folge; mapfile -t -O 1 folge < "$T/folge"; a=0
  for ((n = 1; n <= ende; n++)); do
    # Scheitern nur Umbenennungen, kommt es auf die Handgriffe dazwischen nicht an
    if [ "$ART" = mv ] && [[ "${folge[$n]}" != @(mv|python3) ]]; then continue; fi
    a=$((a + 1)); if [ $((a % ${TEIL#*/})) != "${TEIL%/*}" ]; then continue; fi
    frisch; einrichten neu-p "$n"; r=$?; bild > "$T/bild"; i=$((i + 1)); gesperrt=""; if grep -q '/sicherung/unfertig$' "$T/bild"; then gesperrt=1; fi
    if [ "$ART" != voll ] && [ "$r" = 0 ] && ! cmp -s "$T/bild" "$T/bild-neu" && ! grep -q '/sicherung/dienste-offen$' "$T/bild"; then fehler "$was ab $n: meldet Erfolg, es fehlt aber etwas: $(diff "$T/bild" "$T/bild-neu" | head -3 | cut -c1-160)"; fi
    halb=""; nur_alt=""; nur_neu=""; local -A da=()
    while read -r summe datei; do
      # Was noch danebenliegt, zählt nicht: nach einem Stromausfall immer, sonst nur solange die Liste „unfertig“ da ist
      if [[ "$datei" == */sicherung/@(unfertig|conf-vorher|dienste-offen) ]]; then continue; fi
      if [[ "$datei" == *.neu || "$datei" == *.neu/* || "$datei" == *.alt/* || "$datei" == *.bisher-*/* || "$datei" == */.restwell.* ]] && { [ "$ART" = aus ] || [ -n "$gesperrt" ]; }; then continue; fi
      da[$datei]=1
      if [ "$summe" != "${A[$datei]:-}" ] && [ "$summe" != "${N[$datei]:-}" ] && [ "$summe" != "${ZWISCHEN[$datei]:-}" ]; then halb+=" $datei"; fi
      if [[ "$datei" == ./usr/local/* || "$datei" == ./etc/systemd/* || "|$datei" == "${MIT:-nichts}" ]] && [[ "$datei" != */datensicherung-abschliessen.service ]] && [ "${A[$datei]:-}" != "${N[$datei]:-}" ]; then
        if [ "$summe" = "${N[$datei]:-}" ]; then nur_neu="$datei"; else nur_alt="$datei"; fi; fi
    done < "$T/bild"
    if [ "$ART" != aus ]; then for datei in "${!A[@]}"; do if [ -z "${da[$datei]:-}" ]; then halb+=" fehlt:$datei"; fi; done; fi
    if [ -z "$gesperrt" ] && [ "$ART" != aus ] && grep -q '/sicherung/conf-vorher$' "$T/bild"; then halb+=" conf-vorher"; fi      # gehört nur zu einem unfertigen Update
    if [ -n "$halb" ]; then fehler "$was ab $n: halb oder übrig:${halb:0:200}"; fi
    if [ -n "$nur_alt" ] && [ -n "$nur_neu" ] && [ -z "$gesperrt" ]; then fehler "$was ab $n: alte und neue Programme gemischt ($nur_alt, $nur_neu)"; fi
    if [ "$ART" != aus ] && [ -n "$(ls -A "$T/tmp")" ]; then fehler "$was ab $n: Zwischendateien bleiben liegen"; fi
    rm -rf "${T:?}/tmp"; mkdir "$T/tmp"
    # Sieht es danach genauso aus wie bei einer früheren Stelle, geht es auch genauso weiter
    b="$(sha256sum < "$T/bild") $(cd "$W" && find . -type d ! -name '.restwell.*' | sort | sha256sum)"; if [ -n "${GESEHEN[$b]:-}" ]; then continue; fi; GESEHEN[$b]=1
    rm -rf "$T/davor"; cp -a "$W" "$T/davor"; cp "$T/bild" "$T/bild-davor"
    # Neustart: Danach ist es ganz das Alte oder ganz das Neue, ohne dass jemand etwas tut
    hochfahren || fehler "$was ab $n: Neustart scheitert: $(tail -2 "$T/aus")"; bild > "$T/bild"; nur_alt=""; nur_neu=""
    gleich=""; if cmp -s "$T/bild" "$T/bild-davor"; then gleich=1; fi      # Der Neustart hatte nichts zu tun
    if grep -q '/sicherung/unfertig$\|/sicherung/conf-vorher$\|/sicherung/dienste-offen$' "$T/bild"; then fehler "$was ab $n: nach dem Neustart immer noch unfertig"; fi
    while read -r summe datei; do
      if [[ "$datei" != ./usr/local/* && "$datei" != ./etc/systemd/* && "|$datei" != "${MIT:-nichts}" ]] || [[ "$datei" == *.neu || "$datei" == *.neu/* || "$datei" == *.alt/* || "$datei" == *.bisher-*/* || "$datei" == */.restwell.* || "$datei" == */datensicherung-abschliessen.service ]]; then continue; fi
      if [ "${A[$datei]:-}" != "${N[$datei]:-}" ]; then if [ "$summe" = "${N[$datei]:-}" ]; then nur_neu="$datei"; else nur_alt="$datei"; fi; fi
    done < "$T/bild"
    if [ -n "$nur_alt" ] && [ -n "$nur_neu" ]; then fehler "$was ab $n: nach dem Neustart gemischt ($nur_alt, $nur_neu)"; fi
    for wann in Neustart sofort; do      # Ein zweiter Anlauf, nach dem Neustart oder gleich
      if [ "$wann" = sofort ] && [ -n "$gleich" ]; then continue; fi
      if [ "$wann" = sofort ]; then rm -rf "$W"; mv "$T/davor" "$W"; fi
      einrichten neu-p 0 || fehler "$was ab $n, $wann: zweiter Anlauf scheitert: $(tail -2 "$T/aus")"
      bild > "$T/bild"; if ! cmp -s "$T/bild" "$T/bild-neu"; then fehler "$was ab $n, $wann: nach dem zweiten Anlauf fehlt etwas: $(diff "$T/bild" "$T/bild-neu" | head -3 | cut -c1-160)"; fi
    done
    if [ "$rc" != 0 ]; then return; fi
  done
  echo "ok $was: $i Stellen, ${#GESEHEN[@]} verschiedene Zustände"
}
if [ "$TEIL" = gleichzeitig ]; then      # Was während eines Updates sonst noch geschieht
  soll() { if [ "$2" = "$3" ]; then echo "ok $1"; else fehler "$1: \"$2\" statt \"$3\""; fi; }
  warte() { local _; for _ in {1..400}; do if eval "$1"; then return 0; fi; "$(type -P sleep)" .05; done; return 1; }
  L="$W/usr/local/lib/sicherung"; FRAGE=ja; PASSWORT="ein-langes-Passwort"; : > "$T/sagt"
  # Der echte Anfang von dienst.sh. Danach wartet er und sagt, aus welcher Fassung er selbst und seine Hilfsprogramme sind
  cp "$T/neu-p/dienst.sh" "$T/echt.sh"
  for p in alt neu; do
    { "$(type -P sed)" '/^# --- Ab hier steht die Fassung fest/q' "$T/$p-p/dienst.sh"; echo ": > \"$T/lauf-\$1\"; for _ in {1..600}; do [ ! -e \"$T/los-\$1\" ] || break; $(type -P sleep) .05; done"; echo "echo \"\$1 $p \$(python3 -I \"\$LIB/marke.py\") \$(< \"\$LIB/fassung-probe\")\" >> \"$T/sagt\""; } > "$T/d"; cat "$T/d" > "$T/$p-p/dienst.sh"
    printf 'import os, sys\nsys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))\nimport marke2\nprint(marke2.x)\n' > "$T/$p-p/marke.py"; echo "x = '$p'" > "$T/$p-p/marke2.py"; echo "$p" > "$T/$p-p/fassung-probe"
    "$(type -P sed)" -i 's#^einlegen 644 gesperrt/ gesperrt/LIESMICH.txt#einlegen 644 "" marke.py marke2.py fassung-probe\n&#' "$T/$p-p/einrichten.sh"
  done
  dienst() { ( export ATTRAPPEN="$T/schnell"; unset RESTWELL_GEWARTET; exec "$L/dienst.sh" "$1" ) & }
  frisch; einrichten alt-p 0 || { fehler "vorige Fassung lässt sich nicht einrichten"; tail -5 "$T/aus"; }
  # Ein Auftrag läuft, dazu ein Upload. Das Update wartet auf den einen, nicht auf den anderen
  dienst cloud; warte '[ -e "$T/lauf-cloud" ]'; printf 'sicherung-cloud.service x\nsicherung-taeglich.service x\n' > "$T/laeuft"
  einrichten neu-p 0 & p=$!; warte 'grep -q "noch an etwas anderem" "$T/aus"' || fehler "sagt nicht, dass es wartet"
  soll "ein Auftrag läuft: noch die bisherige Fassung" "$(cat "$L/fassung-probe")" alt
  aus2="$( cd "$T/neu-p" && echo | TMPDIR="$T/tmp" ART=voll ATTRAPPEN="$T/schnell" timeout 20 bash -p ./einrichten.sh "$ich" "" "" "$T/ssh" de 2>&1 )"; soll "zweites Update zugleich: abgelehnt" "$? $(grep -c 'gerade schon installiert' <<< "$aus2")" "1 1"
  dienst dazwischen; warte '[ -e "$T/lauf-dazwischen" ]'; touch "$T/los-dazwischen"; warte 'grep -q dazwischen "$T/sagt"'; soll "ein neuer Auftrag, solange es wartet: läuft mit der bisherigen" "$(cat "$T/sagt")" "dazwischen alt alt alt"
  echo "sicherung-cloud.service x" > "$T/laeuft"; wait "$p"; soll "danach schaltet es um, das erste Update ist fertig" "$? $(cat "$L/fassung-probe") $([ -e "$L/unfertig" ] || echo fertig)" "0 neu fertig"
  soll "der Ordner der vorigen Fassung bleibt für den Upload" "$(find "$W/usr/local/lib" -maxdepth 1 -name 'sicherung.*' | wc -l)" 1
  : > "$T/sagt"; touch "$T/los-cloud"; warte 'grep -q cloud "$T/sagt"'; soll "  der nimmt bis zum Ende die Programme seiner Fassung" "$(cat "$T/sagt")" "cloud alt alt alt"
  einrichten neu-p 0; soll "  danach räumt das nächste Update ihn weg" "$? $(find "$W/usr/local/lib" -maxdepth 1 -name 'sicherung.*' | wc -l)" "0 0"
  # Die Sperre allein genügt, auch wenn systemd nichts meldet. Und umgekehrt heißt eine gescheiterte Abfrage nicht, dass nichts läuft
  : > "$T/laeuft"; : > "$T/sagt"; rm -f "$T"/lauf-* "$T"/los-*; dienst stumm; warte '[ -e "$T/lauf-stumm" ]'; export ALLEIN_WARTEN=1
  n="$(stat -c %i "$L")"; einrichten neu-p 0; soll "Auftrag läuft, systemd nennt ihn nicht: kein Update" "$? $([ "$(stat -c %i "$L")" = "$n" ] && echo unverändert)" "1 unverändert"; touch "$T/los-stumm"; warte 'grep -q stumm "$T/sagt"'
  touch "$T/abfrage-kaputt"; einrichten neu-p 0; soll "Abfrage der Dienste scheitert: kein Update" "$? $([ "$(stat -c %i "$L")" = "$n" ] && echo unverändert)" "1 unverändert"; rm "$T/abfrage-kaputt"
  stub pgrep 'exit 2'; cp "$T/bin/pgrep" "$T/schnell/"; einrichten neu-p 0; soll "Suche nach laufenden Befehlen scheitert: kein Update" "$? $([ "$(stat -c %i "$L")" = "$n" ] && echo unverändert)" "1 unverändert"
  stub pgrep 'echo "77 /bin/bash -p /usr/local/sbin/sicherung-helfer starten cloud"'; cp "$T/bin/pgrep" "$T/schnell/"; einrichten neu-p 0; soll "  wartet ein Befehl nur auf das Ende des Uploads, hält er nicht auf" "$?" 0
  stub pgrep 'echo "77 /bin/bash -p /usr/local/sbin/sicherung-verwalten sitzung"'; cp "$T/bin/pgrep" "$T/schnell/"; einrichten neu-p 0; soll "  ein anderer schon" "$?" 1; rm "$T"/{bin,schnell}/pgrep; unset ALLEIN_WARTEN
  # Während der Vorbereitung beginnt nichts, und niemand ändert Einstellungen: visudo läuft mittendrin und sieht nach
  stub visudo 'if flock -s -n "'"$T"'/restwell-umschalten" true; then echo frei; else echo gesperrt; fi > "'"$T"'/mitte"'; cp "$T/bin/visudo" "$T/schnell/"; einrichten neu-p 0; soll "Die Sperre gilt schon während der Vorbereitung" "$? $(cat "$T/mitte")" "0 gesperrt"
  # Der echte Helfer bei einem unfertigen Update: Er hält die Sperre erst nach der Reparatur, sonst wartete sie auf ihn
  echo ganz > "$L/unfertig"; SECONDS=0; ( export ATTRAPPEN="$T/schnell"; timeout 50 "$L/helfer.sh" laeuft ) > /dev/null 2>&1 < /dev/null; soll "Helfer bringt ein unfertiges Update zu Ende, ohne auf sich selbst zu warten" "$([ -e "$L/unfertig" ] || echo fertig) $([ "$SECONDS" -lt 15 ] && echo gleich)" "fertig gleich"
  # Die Liste der offenen Schritte ist nicht oder nur halb zu lesen, oder etwas Bereitgelegtes fehlt: Nie gilt das Update als fertig, auch nicht beim zweiten Mal
  z="$W/usr/local/bin/probe"; summe() { printf '%s\n' "$1" | sha256sum | cut -c1-64; }; reparatur() { ATTRAPPEN="$T/${1:-schnell}" "$L/abschliessen.sh" > /dev/null 2>&1; echo "$? $([ -e "$L/unfertig" ] && echo unfertig) $(cat "$z" 2>/dev/null)"; }
  offen_() { echo alt > "$z"; echo neu > "$z.neu"; printf '%s  %s\nganz\n' "$(summe neu)" "$z" > "$L/unfertig"; }
  offen_; chmod 000 "$L/unfertig"; soll "Liste nicht lesbar: bleibt unfertig" "$(reparatur) $(reparatur)" "1 unfertig alt 1 unfertig alt"; chmod 644 "$L/unfertig"; soll "  wieder lesbar: fertig" "$(reparatur)" "0  neu"
  mkdir "$T/halb"; cp "$T"/schnell/* "$T/halb/"; printf '#!/bin/bash\ncase "$*" in */unfertig) exit 1 ;; esac; exec %s "$@"\n' "$(type -P cat)" > "$T/halb/cat"; chmod 755 "$T/halb/cat"; offen_; soll "Lesefehler: bleibt unfertig" "$(reparatur halb)" "1 unfertig alt"
  # Alles ausgegeben, und trotzdem ein Fehler: Auch das gilt nicht als gelesen
  printf '#!/bin/bash\n%s "$@"; case "$*" in */unfertig) exit 1 ;; esac\n' "$(type -P cat)" > "$T/halb/cat"; soll "Lesefehler trotz vollständiger Ausgabe: bleibt unfertig" "$(reparatur halb)" "1 unfertig alt"
  "$(type -P sed)" -i '$d' "$L/unfertig"; soll "Ende der Liste fehlt: bleibt unfertig" "$(reparatur)" "1 unfertig alt"
  offen_; rm "$z.neu"; soll "Bereitgelegtes fehlt, am Ziel steht noch das Alte: bleibt unfertig" "$(reparatur) $(reparatur)" "1 unfertig alt 1 unfertig alt"
  offen_; echo kaputt > "$z.neu"; soll "Bereitgelegtes ist beschädigt: wird nicht übernommen" "$(reparatur)" "1 unfertig alt"; rm "$z.neu"
  einrichten neu-p 0; soll "  ein neues Update richtet dann alles ganz ein" "$? $([ -e "$L/unfertig" ] || echo fertig) $(grep -c 'noch einmal vollständig' "$T/aus")" "0 fertig 1"
  offen_; mv "$z.neu" "$z"; soll "schon übernommen, nur die Liste liegt noch da: fertig" "$(reparatur)" "0  neu"; rm "$z"
  # Gestört wird an zwei Stellen: wenn alles bereitliegt, kurz vor dem Umschalten, und gleich nachdem die Einstellungen zum Ergänzen kopiert sind
  cp -a "$T/neu-p" "$T/gestoert-p"; K="$W/etc/sicherung/sicherung.conf"; "$(type -P python3)" - "$T/gestoert-p/einrichten.sh" "$T" <<'P'
import sys
p, t = sys.argv[1:]; s = open(p).read()
for a, wo in (("umschalten || { sag", "bereit"), ("    zeilen=\"$(grep -E", "kopiert"), ("    cp -p \"$da\" \"$ARBEIT/ergaenzt\"", "umgestellt"), ('zeilen="$(cat "$ARBEIT/dienste")"', "dienste")):
    assert s.count(a) == 1, a
    s = s.replace(a, f'if [ -e {t}/stoer-{wo} ]; then source {t}/stoer-{wo}; fi\n' + a)
open(p, "w").write(s)
P
  ausgang() { frisch; einrichten alt-p 0; if [ "$1" = 18 ]; then "$(type -P sed)" -e "s|~HOME~|$W/heim|g; s|~BENUTZER~|$ich|g" tests/fassung-18.conf > "$K"; elif [ "$1" = fehlt ]; then "$(type -P sed)" -i '/^CLOUD_ARCHIV=/d' "$K"; fi; }
  lage() { n="$(stat -c %i "$L")"; einrichten gestoert-p 0; echo "$? $([ "$(stat -c %i "$L")" = "$n" ] && echo alt || echo neu) $([ ! -e "$L/unfertig" ] && [ ! -e "$L/dienste-offen" ] && echo fertig) $(find "$W/etc" "$W/usr" -name '*.neu' | wc -l)"; }
  ausgang 18; soll "Fassung 18 ohne Störung: umgestellt" "$(lage) $(grep -c '^QUELLEN=(' "$K")" "0 neu fertig 0 1"
  D="$W/etc/systemd/system/sicherung-taeglich.service"; B="$W/usr/local/bin/sicherung.sh"; O="$W/usr/local/bin/sicherung-oberflaeche"
  for was in "rm -f $K.neu" "echo kaputt > $K.neu" "rm -f $D.neu" "echo kaputt > $D.neu" "rm -f $B.neu" "rm -f $O.neu" "ln -sfT /falsch $O.neu" \
    "rm -f $L.neu/dienst.sh" "rm -f $L.neu/netz.py" "echo kaputt > $L.neu/konfig.py" "$(type -P chmod) 644 $L.neu/helfer.sh" "$(type -P chmod) 644 $B.neu" "rm -f $L.neu/paket/install.sh"; do
    ausgang 18; vorher="$(sha256sum "$K" "$D" "$B")"; echo "$was" > "$T/stoer-bereit"; soll "vor dem Umschalten: ${was//"$W"/}: nicht umgeschaltet, alles wie vorher" "$(lage) $([ "$(sha256sum "$K" "$D" "$B")" = "$vorher" ] && echo unverändert)" "1 alt fertig 0 unverändert"
    rm "$T/stoer-bereit"; soll "  der nächste Anlauf gelingt" "$(lage) $(grep -c '^QUELLEN=(' "$K")" "0 neu fertig 0 1"
  done
  for was in "umgestellt $(type -P sed) -i s/^CLOUD_LIMIT=.*/CLOUD_LIMIT=1245/ \"\$UMGESTELLT\"" "dienste $(type -P sed) -i /sicherung-taeglich.timer/d \"\$ARBEIT/dienste\"" "dienste $(type -P sed) -i \\\$d \"\$ARBEIT/dienste\""; do
    ausgang 18; vorher="$(sha256sum "$K" "$D" "$B")"; echo "${was#* }" > "$T/stoer-${was%% *}"; soll "zwischendurch verändert ($(echo "${was##* -i }" | cut -c1-40)): nicht umgeschaltet" "$(lage) $([ "$(sha256sum "$K" "$D" "$B")" = "$vorher" ] && echo unverändert)" "1 alt fertig 0 unverändert"
    rm "$T"/stoer-*; soll "  der nächste Anlauf gelingt" "$(lage) $(grep -c '^QUELLEN=(' "$K")" "0 neu fertig 0 1"
  done
  # Jemand ändert die Einstellungen genau dann, wenn das Update sie gerade kopiert hat. Einmal ist nichts zu ergänzen, einmal fehlt eine Einstellung
  for fall in ganz fehlt; do
    ausgang "$fall"; echo "$(type -P sed) -i 's/^CLOUD_LIMIT=.*/CLOUD_LIMIT=123/' $K" > "$T/stoer-kopiert"; soll "Änderung gleich nach dem Kopieren ($fall): nicht umgeschaltet, sie bleibt" "$(lage) $(grep -c '^CLOUD_LIMIT=123' "$K")" "1 alt fertig 0 1"
    rm "$T/stoer-kopiert"; soll "  der nächste Anlauf übernimmt sie" "$(lage) $(grep -c '^CLOUD_LIMIT=123' "$K") $(grep -c '^CLOUD_ARCHIV=' "$K")" "0 neu fertig 0 1 1"
  done
  ausgang fehlt; soll "nur das Update selbst ergänzt etwas: geht durch" "$(lage) $(grep -c '^CLOUD_ARCHIV=' "$K")" "0 neu fertig 0 1"
  # Erst nach dem Umschalten, zum Beispiel weil der Strom weg war und jemand die Datei vor der Reparatur ändert: Seine Fassung bleibt daneben liegen
  ausgang fehlt; "$(type -P sed)" 's/^BEREIT=.*VORZEITIG=""/&/; s/^if ! RESTWELL_UMSCHALTEN=gehalten/exit 9; &/' "$T/neu-p/einrichten.sh" > "$T/gestoert-p/einrichten.sh"; einrichten gestoert-p 0; echo "# meine" >> "$K"
  ATTRAPPEN="$T/schnell" "$L/abschliessen.sh"; soll "geändert zwischen Umschalten und Reparatur: nichts verloren" "$? $([ -e "$L/unfertig" ] || echo fertig) $(grep -c '^CLOUD_ARCHIV=' "$K") $(grep -c '^# meine' "$K.deine") $(find "$L" -name conf-vorher | wc -l)" "0 fertig 1 1 0"
  # Testversion 36 und älter: keine Sperre, keine Bindung an den Ordner
  cp -a "$T/alt-p" "$T/uralt-p"; printf '#!/bin/bash\n: > "%s/uralt-da"\nwhile [ ! -e "%s/uralt-los" ]; do %s .05; done\n' "$T" "$T" "$(type -P sleep)" > "$T/uralt-p/dienst.sh"; stub visudo :; cp "$T/bin/visudo" "$T/schnell/"
  frisch; einrichten uralt-p 0; "$L/dienst.sh" cloud & u=$!; warte '[ -e "$T/uralt-da" ]'; echo "sicherung-cloud.service x" > "$T/laeuft"; echo "$u" > "$T/hauptprozess"
  einrichten neu-p 0; soll "Upload ohne Sperre und Bindung läuft weiter und ist festgehalten" "$? $(kill -0 "$u" && echo läuft) $(cut -d' ' -f1,3 "$T/restwell-alte-auftraege")" "0 läuft $u sicherung-cloud.service"
  einrichten neu-p 0; soll "  auch nach einem weiteren Update" "$? $(cut -d' ' -f1,3 "$T/restwell-alte-auftraege" | sort -u)" "0 $u sicherung-cloud.service"
  touch "$T/uralt-los"; wait "$u"; rm -f "${T:?}/restwell-alte-auftraege" "${T:?}"/lauf-* "${T:?}"/los-*; : > "$T/sagt"; dienst cloud; u=$!; warte '[ -e "$T/lauf-cloud" ]'; echo "$u" > "$T/hauptprozess"
  einrichten neu-p 0; soll "  ein Upload dieser Fassung zählt nicht dazu" "$? $([ -e "$T/restwell-alte-auftraege" ] || echo leer)" "0 leer"; touch "$T/los-cloud"; wait "$u"; rm -f "${T:?}/hauptprozess"
  # Während der Vorbereitung beginnt trotzdem etwas Altes, oder es ändert jemand Einstellungen
  export ALLEIN_WARTEN=1; : > "$T/laeuft"; frisch; einrichten uralt-p 0; n="$(stat -c %i "$L")"; stub visudo 'echo "sicherung-taeglich.service x" > "'"$T"'/laeuft"'; cp "$T/bin/visudo" "$T/schnell/"
  einrichten neu-p 0; soll "alter Auftrag beginnt während der Vorbereitung: nicht umgeschaltet" "$? $([ "$(stat -c %i "$L")" = "$n" ] && echo unverändert)" "1 unverändert"; : > "$T/laeuft"
  stub visudo 'echo "# meine Änderung" >> "'"$W"'/etc/sicherung/sicherung.conf"'; cp "$T/bin/visudo" "$T/schnell/"
  einrichten neu-p 0; soll "Einstellung währenddessen geändert: nicht umgeschaltet, die Änderung bleibt" "$? $([ "$(stat -c %i "$L")" = "$n" ] && echo unverändert) $(grep -c "meine Änderung" "$W/etc/sicherung/sicherung.conf")" "1 unverändert 1"; stub visudo :; cp "$T/bin/visudo" "$T/schnell/"; unset ALLEIN_WARTEN
  frisch; einrichten neu-p 0
  # Sperre nicht zu bekommen: Jeder Auftrag hört auf, statt ohne sie weiterzumachen
  exec 8>> "$T/restwell-umschalten"; flock 8
  cp "$T/echt.sh" "$L/echt.sh"      # dienst.sh selbst ist hier nur der Anfang davon
  for s in "echt.sh taeglich" "echt.sh cloud" "sammeln.sh $ich" "helfer.sh laeuft" "verwalten.sh passwort-zeigen"; do
    # shellcheck disable=SC2086
    aus2="$( export RESTWELL_SPRACHE=de ATTRAPPEN="$T/schnell"; timeout 20 "$L"/$s 2>&1 8>&- < /dev/null )"; soll "Sperre nicht zu bekommen: $s beginnt nicht" "$? $(grep -c 'beginnt jetzt nichts Neues' <<< "$aus2")" "1 1"
  done; exec 8>&-
  # Ein Auftrag beginnt genau während des Umschaltens
  rm -rf "$T/n"; cp -a "$L" "$T/n"; rm -rf "$W"; cp -a "$T/alt" "$W" 2> /dev/null; frisch; einrichten alt-p 0; : > "$T/sagt"; exec 8>> "$T/restwell-umschalten"; flock 8; dienst mitten 8>&-; "$(type -P sleep)" .5
  soll "Auftrag beginnt beim Umschalten: wartet" "$([ -e "$T/lauf-mitten" ] || echo wartet)" wartet; mv "$L" "$L.weg"; mv "$T/n" "$L"; exec 8>&-; touch "$T/los-mitten"; warte 'grep -q mitten "$T/sagt"'; soll "  und nimmt dann ganz die neue Fassung" "$(cat "$T/sagt")" "mitten neu neu neu"; rm -rf "$L.weg"
  # Die neuen Dienste ließen sich nicht einlesen: Das Update ist nicht fertig, und auch Einstellungen werden nicht ausgetauscht
  frisch; einrichten alt-p 0; touch "$T/reload-kaputt"; einrichten neu-p 0; soll "Dienste nicht eingelesen: meldet es, bleibt unfertig" "$? $([ -e "$L/unfertig" ] && echo unfertig)" "1 unfertig"
  ATTRAPPEN="$T/schnell" "$L/abschliessen.sh" start; soll "  nächster Neustart scheitert auch: bleibt unfertig" "$? $([ -e "$L/unfertig" ] && echo unfertig)" "1 unfertig"
  austausch() { python3 -B -Ic 'import sys; sys.path.insert(0, sys.argv[1]); import zurueckdrehen as z
z.uebernahme = lambda: print("beginnt"); z.dateien.lesen = lambda *_: None
z.start()' "$L" 2>&1 | grep -o "beginnt\|wartet"; }
  soll "  vorgemerkter Austausch von Einstellungen wartet" "$(RESTWELL_SPRACHE=de austausch)" wartet
  rm "$T/reload-kaputt"; ATTRAPPEN="$T/schnell" "$L/abschliessen.sh" start; soll "  wieder in Ordnung: fertig, und der Austausch beginnt" "$? $([ -e "$L/unfertig" ] || echo fertig) $(austausch)" "0 fertig beginnt"
  wait; [ "$rc" != 0 ] || echo bestanden; exit "$rc"
fi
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
FRAGE=""; PASSWORT=""; for a in voll mv aus; do pruefen "Update" "$a"; done
if [ "$(cat "$W/etc/sicherung/cloud.txt")" = /mnt/Eigenes ]; then echo "ok eigene Liste bleibt"; else fehler "eigene Liste ersetzt"; fi
# Update von Fassung 18: Die umgestellte sicherung.conf gilt erst mit den neuen Programmen, die alte nur mit den alten
sed -e "s|~HOME~|$W/heim|g; s|~BENUTZER~|$ich|g" tests/fassung-18.conf > "$T/alt/etc/sicherung/sicherung.conf"
MIT='|./etc/sicherung/sicherung.conf'; pruefen "Update von Fassung 18" aus; MIT=""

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
