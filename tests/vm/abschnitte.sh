#!/usr/bin/env bash
# Die VM-Prüfungen nebeneinander statt nacheinander: Je System wird eine Vorlage eingerichtet, und jeder Abschnitt bekommt davon eine eigene Kopie.
#   abschnitte.sh SYSTEM...              alle Abschnitte. Systeme: ubuntu26 ubuntu debian fedora arch suse
#   NUR="strom platz" abschnitte.sh …    nur diese Abschnitte
#   SEIT=COMMIT abschnitte.sh …          nur Abschnitte, die zu den seitdem geänderten Dateien gehören
# Das erste System läuft allein. Ist dort etwas rot, starten die übrigen nicht (WEITER=ja: trotzdem). Vollständige Stromausfälle nur auf dem ersten, auf den
# übrigen zwei Haltestellen (STROM=ganz: überall alle). Vor einer Veröffentlichung auf main: ohne NUR und SEIT, mit STROM=ganz QUOTE=ja,
# auf allen Systemen. Ohne QUOTE=ja fehlt die Benutzerquote, restic versucht es dort eine Viertelstunde lang.
# „vollstaendig“ braucht die Benutzerin, die benutzer.sh anlegt, und lässt es deshalb vorher selbst laufen.
# Braucht VM_ORDNER mit den Abbildern von distributionen.sh. ALT=PAKET.tar.gz prüft auch den Übergang von dieser Fassung. Protokolle: VM_ORDNER/abschnitte/
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")/../.." || exit 1
B="${VM_ORDNER:?VM_ORDNER ist nicht gesetzt}"; L="$B/abschnitte"; PORT=2800; export VM_MB="${VM_MB:-2500}" VM_KERNE="${VM_KERNE:-2}"
ALLE=(benutzer zurueck vollstaendig docker rechner rclone strom platz)
[ $# -gt 0 ] || { sed -n "2,13p" "$0"; exit 2; }
mkdir -p "$L"; exec 8>> "$L/sperre"; flock -n 8 || { echo "Es läuft schon ein Durchgang"; exit 1; }
auswahl() {   # welche Abschnitte zu den Änderungen gehören. Was hier nicht steht, betrifft alle
  local f w="" liste
  liste="$(git diff --name-only "$SEIT" && git ls-files --others --exclude-standard)" || return 1
  while IFS= read -r f; do
    case "$f" in
      ""|docs/*|*.md|paket/sprachen/*|paket/fassung|tests/*.sh|tests/*.py|tests/*.txt) case "$f" in tests/vm/vm.sh|tests/vm/distribution.sh|tests/vm/abschnitte.sh) w="${ALLE[*]}" ;; tests/vm/*) w+=" $(eigener "$f")" ;; esac ;;
      paket/einrichten.sh|paket/abschliessen.sh|paket/dienste.sh|paket/install.sh) w+=" strom platz rclone" ;;
      paket/sammeln.sh|paket/wiederherstellen.sh) w+=" zurueck vollstaendig docker platz" ;;
      paket/rechner.py|paket/staendewahl.py) w+=" rechner rclone" ;;
      paket/benutzer.py) w+=" benutzer" ;;
      paket/etappen.py|paket/fortschritt.py) w+=" rclone" ;;
      paket/oberflaeche.py|paket/einrichtung.py|paket/update.py) w+=" vollstaendig" ;;
      *) w="${ALLE[*]}" ;;
    esac
  done <<< "$liste"
  for f in "${ALLE[@]}"; do [[ " $w " != *" $f "* ]] || printf '%s ' "$f"; done
}
eigener() { case "${1##*/}" in benutzer.sh) echo benutzer ;; distribution-zurueck.sh) echo zurueck ;; vollstaendig.sh|eigene-pakete.sh) echo vollstaendig ;; docker.sh) echo docker ;; rechner.sh) echo rechner ;; rclone.sh) echo rclone ;; update-abbruch.sh) echo strom ;; platzmangel.sh) echo platz ;; esac; }
if [ -n "${SEIT:-}" ]; then NUR="$(auswahl)" || { echo "Was sich seit $SEIT geändert hat, lässt sich nicht feststellen"; exit 1; }; [ -n "$NUR" ] || { echo "Keine Änderung, die eine VM braucht"; exit 0; }; fi
read -ra was <<< "${NUR:-${ALLE[*]}}"; for a in "${was[@]}"; do [[ " ${ALLE[*]} " == *" $a "* ]] || { echo "unbekannter Abschnitt: $a"; exit 2; }; done
git ls-files -z | tar czf "$L/paket.tar.gz" --null -T - --transform 's,^,restwell-main/,S' || exit 1
vm() { local o="$1"; shift; VM_ORDNER="$B/$o" nice -n 5 bash tests/vm/vm.sh "$@" 7>&- 8>&-; }
platz() {   # so viele VMs, wie Arbeitsspeicher und Platz hergeben
  while [ "$(awk '/^MemAvailable/{print int($2/1024)}' /proc/meminfo)" -lt $((VM_MB + 2500)) ] || [ "$(df --output=avail -BG "$B" | tail -n 1 | tr -dc 0-9)" -lt 14 ] \
    || [ "$(pgrep -fc "qemu-system.*/vm-ab-")" -ge "${NEBENEINANDER:-8}" ]; do sleep 3; done
}
hoch() { vm "$1" root "$2" true > /dev/null 2>&1; }
neustart() { vm "$1" root "$2" 'systemctl reboot' > /dev/null 2>&1; sleep 15; for _ in {1..60}; do if hoch "$1" "$2"; then return 0; fi; sleep 2; done; }
weg() { [ ! -d "$B/$1/vm-$2" ] || vm "$1" weg "$2"; }
vorlage() {   # vorlage SYSTEM PORT: frische VM mit eingerichtetem Restwell und gelaufener Sicherung, danach ausgeschaltet
  local o="$1" n=ab-vorlage; weg "$o" "$n"
  vm "$o" neu "$n" "$2" && qemu-img resize -q "$B/$o/vm-$n/system.qcow2" 30G && vm "$o" an "$n" || { echo "FEHLER  Vorlage startet nicht"; return 1; }
  vm "$o" root "$n" 'cloud-init status --wait' > /dev/null 2>&1
  if [ "$o" = arch ]; then vm "$o" root "$n" 'pacman -Syu --noconfirm > /dev/null 2>&1'; neustart "$o" "$n"; fi
  vm "$o" hin "$n" "$L/paket.tar.gz" ${ALT:+"$ALT"} tests/vm/*.sh /root/
  VM_ORDNER="$B/$o" timeout 1200 bash tests/vm/vm.sh root "$n" 'bash /root/distribution.sh /root/paket.tar.gz' 2>&1
  vm "$o" aus "$n"
}
abschnitt() {   # abschnitt SYSTEM NAME VM
  local o="$1" n="$3" z=1500 b=""
  case "$2" in
    benutzer) b='bash /root/benutzer.sh' ;; zurueck) b='bash /root/distribution-zurueck.sh cowsay' ;; vollstaendig) b='bash /root/benutzer.sh && bash /root/vollstaendig.sh' ;;
    docker) b='bash /root/docker.sh </dev/null; r=$?; bash /root/docker.sh vor-neustart </dev/null || r=1; exit $r' ;;
    rechner) b='bash /root/rechner.sh ~test/paket/restwell-main/paket </dev/null' ;;
    rclone) b="bash /root/rclone.sh /root/paket.tar.gz ${ALT:+/root/${ALT##*/}} </dev/null" ;;
    platz) b='command -v setquota || { if command -v apt-get; then apt-get -qq update; apt-get -qq -y install quota; apt-get -qq -y install "linux-modules-extra-$(uname -r)"; elif command -v dnf; then dnf -qy install quota; elif command -v zypper; then zypper -nq install quota; else pacman -S --noconfirm quota-tools; fi; } > /dev/null 2>&1
      OHNE_QUOTE='"$([ "${QUOTE:-}" = ja ] || echo ja)"' bash /root/platzmangel.sh /root/paket.tar.gz </dev/null'; z=2700 ;;      # restic versucht es bei erreichter Quote eine Viertelstunde lang
    strom) local st=""; [ "$o" = "$ERSTES" ] || [ "${STROM:-}" = ganz ] || st="vor-tausch halb-umbenannt"
      STELLEN="$st" VM_ORDNER="$B/$o" timeout 3000 bash tests/vm/update-abbruch.sh "$n" "$L/paket.tar.gz" 2>&1 < /dev/null; return ;;
  esac
  VM_ORDNER="$B/$o" timeout "$z" bash tests/vm/vm.sh root "$n" "$b" 2>&1; local r=$?
  [ "$r" != 124 ] || echo "FEHLER  nach $((z / 60)) Minuten abgebrochen"
  if [ "$2" = docker ]; then neustart "$o" "$n"; VM_ORDNER="$B/$o" timeout 600 bash tests/vm/vm.sh root "$n" 'bash /root/docker.sh nach-neustart </dev/null' 2>&1 || r=1; fi
  return "$r"
}
einer() {   # einer SYSTEM ABSCHNITT PORT: Kopie anlegen, prüfen, melden. Bei Rot bleibt sie ausgeschaltet stehen
  local o="$1" a="$2" n="ab-$2" p="$L/$1-$2" s=$SECONDS r d
  weg "$o" "$n"; mkdir "$B/$o/vm-$n"; echo "$3" > "$B/$o/vm-$n/port"
  for d in "$B/$o/vm-ab-vorlage"/*.qcow2; do qemu-img create -q -f qcow2 -F qcow2 -b "$d" "$B/$o/vm-$n/${d##*/}" || return 1; done
  vm "$o" an "$n" > "$p" 2>&1 || { echo "FEHLER  $o $a: VM startet nicht"; echo 1 > "$p.rc"; return; }
  abschnitt "$o" "$a" "$n" >> "$p" 2>&1; r=$?; vm "$o" aus "$n"
  if [ "$r" = 0 ] && ! grep -qa '^FEHLER' "$p" && grep -qa '^ok' "$p"; then weg "$o" "$n"; echo "ok      $o $a: $(grep -ca '^ok' "$p") Punkte, $((SECONDS - s)) s"
  else r=1; echo "FEHLER  $o $a: $(grep -ca '^ok' "$p") gut, $((SECONDS - s)) s, VM $n, Protokoll $p"; grep -a '^FEHLER' "$p" | cut -c1-250 | head -n 12; fi
  grep -a '^---     ausgelassen' "$p"; echo "$r" > "$p.rc"
}
still() {   # meldet, was fünf Minuten lang nichts Neues geschrieben hat
  local p; while sleep 60; do for p in "$L"/*-*; do [[ "$p" != *.rc ]] && [ ! -e "$p.rc" ] && [ -n "$(find "$p" -mmin +4 ! -mmin +5)" ] && echo "STILL   ${p##*/} seit 5 Minuten: $(tail -n 1 "$p" | tr -d '\r' | cut -c1-150)"; done; done
}
system() {   # system NAME PORT
  local o="$1" p="$2" a pids=(); platz
  vorlage "$o" "$p" > "$L/$o-vorlage" 2>&1; echo 0 > "$L/$o-vorlage.rc"
  if grep -qa '^FEHLER' "$L/$o-vorlage" || ! grep -qa '^ok' "$L/$o-vorlage"; then echo "FEHLER  $o: schon die Einrichtung, Protokoll $L/$o-vorlage"; grep -a '^FEHLER' "$L/$o-vorlage" | cut -c1-250 | head -n 12; echo 1 > "$L/$o-vorlage.rc"; return 1; fi
  echo "ok      $o eingerichtet: $(grep -ca '^ok' "$L/$o-vorlage") Punkte"
  for a in "${was[@]}"; do p=$((p + 1)); ( flock 7; platz; einer "$o" "$a" "$p" 7>&- & sleep 8; exec 7>&-; wait ) 7>> "$L/start" & pids+=("$!"); done; wait "${pids[@]}"
  for a in "${was[@]}"; do [ "$(cat "$L/$o-$a.rc" 2>/dev/null)" = 0 ] || return 1; done      # Fehlt das Ergebnis, gilt es als rot
}
ERSTES="$1"; find "$L" -maxdepth 1 -name '*-*' -type f -delete; still 8>&- & st=$!; trap 'kill "$st" 2>/dev/null' EXIT; rc=0
echo "Abschnitte: ${was[*]}"; system "$1" "$PORT" || rc=1; shift
if [ "$rc" = 1 ] && [ $# -gt 0 ] && [ "${WEITER:-}" != ja ]; then echo "---     $ERSTES ist nicht grün, die übrigen starten nicht: $*"; exit 1; fi
pids=(); for o in "$@"; do PORT=$((PORT + 20)); system "$o" "$PORT" & pids+=("$!"); sleep 5; done
for p in "${pids[@]}"; do wait "$p" || rc=1; done
echo "FERTIG nach $((SECONDS / 60)) Minuten, rc $rc"; exit "$rc"
