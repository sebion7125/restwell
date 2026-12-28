#!/usr/bin/env bash
# Schnelle Prüfungen ohne root und ohne systemd. Aufruf: tests/pruefen.sh
# Braucht shellcheck und pyflakes (pip install shellcheck-py pyflakes).
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")/.." || exit 1
rc=0
ok() { echo "ok      $1"; }
schlecht() { echo "FEHLER  $1"; rc=1; }

aus="$(for f in bauen.sh tests/*.sh tests/vm/*.sh paket/*.sh; do bash -n "$f" 2>&1; done)"
if [ -z "$aus" ]; then ok "Syntax der Shell-Skripte"; else schlecht "Syntax"; echo "$aus"; fi
if aus="$(shellcheck -S warning bauen.sh tests/*.sh tests/vm/*.sh paket/*.sh 2>&1)"; then ok "shellcheck"; else schlecht "shellcheck"; echo "$aus"; fi
if aus="$(python3 -m pyflakes paket/*.py tests/*.py 2>&1)"; then ok "pyflakes"; else schlecht "pyflakes"; echo "$aus"; fi

# Keine Geheimnisse und nichts Persönliches. Geprüft wird alles, was git kennt oder aufnehmen würde.
mapfile -d '' -t dateien < <(git ls-files -z --cached --others --exclude-standard)
muster='[0-9]{8,}:[A-Za-z0-9_-]{30,}|BEGIN [A-Z ]*PRIVATE KEY|GOCSPX-|ya29\.|"refresh_token"|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|/home/[a-z]'
aus="$(grep -nEI -- "$muster" "${dateien[@]}" | grep -v '^tests/pruefen.sh:')"
if [ -z "$aus" ]; then ok "keine Geheimnisse, Plattenkennungen oder Benutzerpfade"; else schlecht "Verdächtiges gefunden"; echo "$aus"; fi
# Eigene Suchwörter (Namen, Ordner), eins pro Zeile. Die Datei selbst bleibt außerhalb von git.
if [ -s privat/woerter.txt ]; then
  if aus="$(grep -nFiI -f privat/woerter.txt -- "${dateien[@]}")"; then schlecht "Persönliches gefunden"; echo "$aus"; else ok "keine der eigenen Suchwörter"; fi
fi

if aus="$(bash tests/vorgaben.sh 2>&1)"; then ok "Update behält eigene Einstellungen"; else schlecht "Update behält eigene Einstellungen"; echo "$aus"; fi
if aus="$(bash tests/uebernahme.sh 2>&1)"; then ok "Übernahme aus Fassung 18"; else schlecht "Übernahme aus Fassung 18"; echo "$aus"; fi
if aus="$(bash tests/alarm.sh 2>&1)"; then ok "Trojaner-Alarm ($(tail -n 1 <<< "$aus"))"; else schlecht "Trojaner-Alarm"; echo "$aus"; fi
if aus="$(bash tests/platz.sh 2>&1)"; then ok "Freier Platz der internen Platte"; else schlecht "Freier Platz der internen Platte"; echo "$aus"; fi
if aus="$(bash tests/nachholen.sh 2>&1)"; then ok "Nachholen der täglichen Sicherung"; else schlecht "Nachholen der täglichen Sicherung"; echo "$aus"; fi
if aus="$(bash tests/staende.sh 2>&1)"; then ok "Stände: Aufbewahrung, Vorabvergleich, Rechner, Wiederherstellung"; else schlecht "Stände"; echo "$aus"; fi
if aus="$(bash tests/update.sh 2>&1)"; then ok "Update suchen und installieren"; else schlecht "Update suchen und installieren"; echo "$aus"; fi
if aus="$(python3 -I tests/anzeige.py 2>&1)"; then ok "Cloud-Anzeige"; else schlecht "Cloud-Anzeige"; echo "$aus"; fi
if aus="$(python3 tests/oberflaeche.py 2>&1)"; then ok "Oberfläche ($(tail -n 1 <<< "$aus"))"; else schlecht "Oberfläche"; echo "$aus"; fi
exit "$rc"
