#!/usr/bin/env bash
# Prüft das Paket und packt sicherung-NN.tar.gz (NN aus paket/fassung). Aufruf: ./bauen.sh
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
bash tests/pruefen.sh
nr="$(grep -oE '[0-9]+' paket/fassung | head -n 1)"
find paket -name __pycache__ -prune -exec rm -rf {} +
# Im Archiv heißt der Ordner "sicherung", so wie bisher
tar czf "sicherung-$nr.tar.gz" --owner=0 --group=0 --transform 's,^paket,sicherung,' paket
echo "Fertig: sicherung-$nr.tar.gz ($(cat paket/fassung))"
