#!/usr/bin/env bash
# Trojaner-Alarm: Zwischenspeicher von Programmen zählen nicht, alles andere schon.
# Mit echtem restic, falls vorhanden.
set -euo pipefail
cd "$(dirname "$0")/../paket"
command -v restic >/dev/null || { echo "alarm: übersprungen, restic fehlt"; exit 0; }
PAKET="$PWD"; T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
export RESTIC_PASSWORD=test RESTIC_REPOSITORY="$T/archiv" RESTIC_CACHE_DIR="$T/cache"
restic -q init
H="$T/heim"; mkdir -p "$H"; cd "$H"
viele() { mkdir -p "$1"; for ((i = 0; i < $2; i++)); do echo "$1 $i" > "$1/$i${3:-}"; done; }
stand() { restic backup -q --json "$@" "$H" | python3 -c 'import json,sys
for z in sys.stdin:
    d = json.loads(z)
    if d.get("snapshot_id"): print(d["snapshot_id"])'; }
pruefe() {   # pruefe WAS ERWARTET [Option für restic ...]
  local was="$1" soll="$2" rc=0; shift 2
  neu="$(stand "$@")"
  aus="$(restic diff --json "$alt" "$neu" | python3 "$PAKET/auffaellig.py" home 100 20)" || rc=$?
  alt="$neu"
  [ "$rc" = "$soll" ] || { echo "FEHLER: $was: $rc statt $soll"; echo "$aus"; exit 1; }
  echo "ok: $was"
}
D=snap/discord
viele "$D/326/.config/discord/Cache/Cache_Data" 150; viele "$D/326/.config/discord/Code Cache/js" 30
viele .config/Claude/Cache/Cache_Data 120; viele Dokumente/Cache 150; viele Dokumente/Briefe 150 .txt
viele Fotos/.config 150
alt="$(stand)"
mv "$D/326" "$D/328"; pruefe "Snap-Update leert Zwischenspeicher" 0
sed -e "s|~HOME~|$H|g" "$PAKET/ausschluss.txt" > "$T/raus"
pruefe "Zwischenspeicher neu ausgeschlossen" 0 --iexclude-file "$T/raus"
inhalt="$(restic ls latest)"
if grep -q "Cache_Data\|Code Cache" <<< "$inhalt"; then echo "FEHLER: Zwischenspeicher noch im Stand"; exit 1; fi
grep -q "Dokumente/Cache/1$" <<< "$inhalt" || { echo "FEHLER: eigener Ordner Cache fehlt"; exit 1; }
rm -r Dokumente/Cache; pruefe "eigener Ordner namens Cache verschwindet" 10
for f in Dokumente/Briefe/*.txt; do mv "$f" "$f.locked"; done; pruefe "Dateien mit angehängter Endung" 10
viele Dokumente/Briefe 150 .txt; pruefe "neue Dateien" 0
for f in Dokumente/Briefe/*.txt; do echo verschluesselt > "$f"; done; pruefe "Inhalt vieler Dateien geändert" 10
rm -r Fotos; pruefe "Ordner .config ohne Zwischenspeicher verschwindet" 10
echo "alarm: alles in Ordnung"
