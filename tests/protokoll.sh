#!/usr/bin/env bash
# Protokoll: Uhrzeit vor jeder Zeile, keine doppelte, einzelne Schritte nur im ausführlichen. journalctl ist eine Attrappe.
# shellcheck disable=SC2034,SC2317
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/../paket"
T="$(mktemp -d)"; trap 'rm -rf "${T:?}"' EXIT
soll() { [ "$2" = "$3" ] || { echo "$1: \"$2\" statt \"$3\""; exit 1; }; }
# shellcheck source=/dev/null
source <(sed -n '/^zeiten() /,/^}/p; /^protokoll() /,/^}/p' sicherung.sh)
hilfe() { echo Hilfe; exit 2; }
journalctl() { echo "$*" > "$T/aufruf"; cat "$T/journal"; }
cat > "$T/journal" <<'E'
2026-01-02T10:29:04+01:00 systemd[1]: Starting sicherung-cloud.service - Sicherung in die Cloud...
2026-01-02T10:31:20+01:00 dienst.sh[8713]: 2026-01-02 10:31:19  Setze die Cloudsicherung fort.
2026-01-02T10:34:00+01:00 dienst.sh[8724]: Dateien: 616 neu, 110 geändert
-- Boot 0123 --
E
soll "Zeilen" "$(protokoll cloud)" "2026-01-02 10:29:04  Starting sicherung-cloud.service - Sicherung in die Cloud...
2026-01-02 10:31:20  Setze die Cloudsicherung fort.
2026-01-02 10:34:00  Dateien: 616 neu, 110 geändert
-- Boot 0123 --"
grep -q -- '-u sicherung-cloud -p info -u sicherung-cloud-takt' "$T/aufruf" || { echo "normal: falsche Auswahl"; exit 1; }
protokoll alle ausfuehrlich >/dev/null; grep -q -- '-p info' "$T/aufruf" && { echo "ausführlich zeigt nicht alles"; exit 1; }
grep -q -- '-u sicherung-\* ' "$T/aufruf" || { echo "alle: falsche Auswahl"; exit 1; }
soll "Unbekanntes" "$( (protokoll quatsch) || true)" "Hilfe"
# shellcheck source=/dev/null
source <(sed -n '/^phase() /,/^}/p' dienst.sh)
FORT="$T/fort"; ZIELNAME=cloud
soll "Schritt im Journal" "$(JOURNAL_STREAM=1:2 phase "Verbinde" 2>&1)" "<7>Verbinde"
soll "Schritt ohne Journal" "$(unset JOURNAL_STREAM; phase "Verbinde" 2>&1)" ""
soll "Schritt in der Übersicht" "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["text"], d["schritt_seit"] > 0)' "$FORT")" "Verbinde True"
echo "alles in Ordnung"
