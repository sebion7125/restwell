#!/usr/bin/env bash
# In der VM, als root: Stände in den Archiven kurz und vergleichbar zeigen.  staende.sh h|cloud|/PFAD
case "$1" in h) r=/run/sicherung/h ;; cloud) r=~wolke/restic-archiv ;; *) r="$1" ;; esac
restic -r "$r" --password-file /etc/sicherung/passwort --no-lock --no-cache snapshots --json | python3 -Ic '
import json, sys
for s in sorted(json.load(sys.stdin) or [], key=lambda s: s["time"]):
    z = s.get("summary") or {}
    print(s["time"][5:19], ",".join(s.get("tags") or []), "+".join(s["paths"][:3]), "parent" if s.get("parent") else "-",
          "neu", z.get("files_new"), "geändert", z.get("files_changed"), "gleich", z.get("files_unmodified"))'
