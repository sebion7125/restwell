#!/usr/bin/env bash
# Update suchen und installieren, mit nachgestellter Adresse und Attrappe statt install.sh. Ohne root, ohne Netz.
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")/.." || exit 1
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT; rc=0
soll() { if [[ "$2" == *"$3"* ]]; then echo "ok $1"; else echo "FEHLER $1: erwartet \"$3\", bekommen: $2"; rc=1; fi; }
nicht() { if [[ "$2" != *"$3"* ]]; then echo "ok $1"; else echo "FEHLER $1: \"$3\" kommt vor"; rc=1; fi; }
mkdir -p "$T/lib/paket" "$T/web/x-main/paket"
cp paket/update.py paket/sprache.py "$T/lib/"
echo "Fassung 19 (Testversion 13), Stand 1.1.2027" > "$T/lib/paket/fassung"
P="$T/web/x-main/paket"; touch "$P/einrichten.sh"
echo "touch '$T/gelaufen'; exit 7" > "$P/install.sh"
printf '# Ä\n\n## Fassung 19\n- fertig\n\n## Fassung 19 (Testversion 14)\n- vierzehn\n\n## Fassung 19 (Testversion 13)\n- dreizehn\n' > "$P/AENDERUNGEN.md"
export UPDATE_QUELLE="file://$T/neu.tar.gz"
packen() { echo "$1, Stand 2.1.2027" > "$P/fassung"; tar czf "$T/neu.tar.gz" -C "$T/web" x-main; }
u() { python3 -I "$T/lib/update.py" "$@" 2>&1; }

soll "Fassung" "$(u fassung)" "Restwell 19 (Testversion 13)"
packen "Fassung 19 (Testversion 13)"; soll "gleich" "$(u < /dev/null)" "nichts Neueres"
packen "Fassung 19 (Testversion 9)"; soll "älter" "$(u < /dev/null)" "nichts Neueres"
packen "Fassung 19"; a="$(u suchen)"
soll "fertige Fassung ist neuer als ihre Testversion" "$a" '"vorhanden": true'
soll "alle Änderungen dazwischen" "$a" vierzehn; nicht "nicht die schon installierten" "$a" dreizehn
a="$(u <<< n)"; soll "Schritte beim Laden" "$a" "Schritt 1 von 3"; soll "Menge" "$a" "KiB"; soll "Vergleich" "$a" "Schritt 3 von 3"
soll "Schritte stören das JSON nicht" "$(python3 -I "$T/lib/update.py" suchen 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["neu"])')" "Restwell 19, Stand"
soll "Ablehnen" "$(u <<< n)" "Nichts geändert"
[ ! -e "$T/gelaufen" ] || { echo "FEHLER trotz Nein installiert"; rc=1; }
a="$(u <<< j)"; r=$?; soll "Hinweis nach gescheiterter Installation" "$a" "nicht fertig geworden"
if [ "$r" = 7 ] && [ -e "$T/gelaufen" ]; then echo "ok installiert, Rückgabe kommt durch"; else echo "FEHLER Installation: $r"; rc=1; fi
head -c 300 "$T/neu.tar.gz" > "$T/halb"; mv "$T/halb" "$T/neu.tar.gz"
soll "halber Download" "$(u suchen)" "beschädigt"
rm "$P/install.sh"; packen "Fassung 20"; soll "unvollständig" "$(u suchen)" "kein vollständiges Paket"
soll "nicht erreichbar" "$(UPDATE_QUELLE="file://$T/fehlt" u suchen)" "Keine Verbindung"
# Im Repo müssen Fassung und Änderungen zusammenpassen
f="$(cat paket/fassung)"; soll "oberster Eintrag in AENDERUNGEN.md" "$(grep -m1 '^## ' paket/AENDERUNGEN.md)" "## ${f%%,*}"
exit "$rc"
