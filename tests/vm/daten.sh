#!/usr/bin/env bash
# In der VM, als Benutzer "test": Testdaten. Aufruf: daten.sh ORDNER ANZAHL
set -euo pipefail
mkdir -p "$1"; cd "$1"
python3 - "$2" <<'P'
import os, random, sys
random.seed(1)
for i in range(int(sys.argv[1])):
    d = f"ordner{i % 7}"
    os.makedirs(d, exist_ok=True)
    kopf, end = [(b"%PDF-1.7\n", "pdf"), (b"PK\x03\x04", "odt"), (b"\xff\xd8\xff", "jpg"), (b"", "txt")][i % 4]
    with open(f"{d}/datei{i:04}.{end}", "wb") as f:
        f.write(kopf + random.randbytes(random.randint(200, 6000)))
P
