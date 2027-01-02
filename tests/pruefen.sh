#!/usr/bin/env bash
# Schnelle Prüfungen ohne root und ohne systemd. Aufruf:
#   tests/pruefen.sh        alles. Pflicht vor jedem Commit
#   tests/pruefen.sh kurz   für zwischendurch: Die langsamen laufen nur, wenn sich seit dem letzten Commit etwas geändert hat, das sie prüfen
# Braucht shellcheck und pyflakes (pip install shellcheck-py==0.11.0.1 pyflakes). Andere Fassungen von shellcheck kennen andere Warnungen.
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")/.." || exit 1
export RESTWELL_SPRACHE=de   # die Tests vergleichen deutsche Texte
rc=0; KURZ="${1:-}"; [ -z "$KURZ" ] || [ "$KURZ" = kurz ] || { sed -n '2,5p' "$0"; exit 2; }
ok() { echo "ok      $1"; }
schlecht() { echo "FEHLER  $1"; rc=1; }

aus="$(for f in bauen.sh tests/*.sh tests/vm/*.sh paket/*.sh; do bash -n "$f" 2>&1; done)"
if [ -z "$aus" ]; then ok "Syntax der Shell-Skripte"; else schlecht "Syntax"; echo "$aus"; fi
if aus="$(printf '%s\0' bauen.sh tests/*.sh tests/vm/*.sh paket/*.sh | xargs -0 -n 3 -P 6 shellcheck -S warning 2>&1)"; then ok "shellcheck"; else schlecht "shellcheck (geprüft wird mit 0.11.0, hier ist $(shellcheck --version | sed -n 's/^version: //p'))"; echo "$aus"; fi
if aus="$(python3 -m pyflakes paket/*.py tests/*.py 2>&1)"; then ok "pyflakes"; else schlecht "pyflakes"; echo "$aus"; fi

if aus="$(python3 tests/auswahl.py)"; then ok "Auswahl der Stände in wiederherstellen.sh wie in staendewahl.py"; else schlecht "$aus"; fi

# grep -q hört beim ersten Treffer auf. Schreibt das Programm davor noch weiter, bricht es ab, und mit pipefail gilt der Treffer als Fehlschlag. Deshalb zählen: grep -c
aus="$(grep -nE "[^|]\\| *grep +(-[a-zA-Z]+ +)*-[a-zA-Z]*q" paket/*.sh tests/*.sh tests/vm/*.sh bauen.sh | grep -v '^tests/pruefen.sh:')"
if [ -z "$aus" ]; then ok "kein grep -q hinter einer Pipe"; else schlecht "grep -q hinter einer Pipe"; echo "$aus"; fi

# Keine Geheimnisse und nichts Persönliches. Geprüft wird alles, was git kennt oder aufnehmen würde.
mapfile -d '' -t dateien < <(git ls-files -z --cached --others --exclude-standard)
muster='[0-9]{8,}:[A-Za-z0-9_-]{30,}|BEGIN [A-Z ]*PRIVATE KEY|GOCSPX-|ya29\.|"refresh_token"|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|/home/[a-z]'
aus="$(grep -nEI -- "$muster" "${dateien[@]}" | grep -v '^tests/pruefen.sh:')"
if [ -z "$aus" ]; then ok "keine Geheimnisse, Plattenkennungen oder Benutzerpfade"; else schlecht "Verdächtiges gefunden"; echo "$aus"; fi
# Eigene Suchwörter (Namen, Ordner), eins pro Zeile. Die Datei selbst bleibt außerhalb von git.
if [ -s privat/woerter.txt ]; then
  if aus="$(grep -nFiI -f privat/woerter.txt -- "${dateien[@]}")"; then schlecht "Persönliches gefunden"; echo "$aus"; else ok "keine der eigenen Suchwörter"; fi
fi

# Unabhängig voneinander, deshalb nebeneinander. Ausgegeben wird in fester Reihenfolge.
A="$(mktemp -d)"; trap 'rm -rf "${A:?}"' EXIT; namen=(); pids=()
pruefe() {   # pruefe NAME BEFEHL...: hinter dem Namen steht die letzte Zeile der Ausgabe
  ( SECONDS=0; "${@:2}" > "$A/${#namen[@]}" 2>&1; r=$?; echo "$SECONDS" > "$A/${#namen[@]}.s"; exit "$r" ) & pids+=("$!"); namen+=("$1")
}
# Was sich seit dem letzten Commit geändert hat. Lässt es sich nicht feststellen oder kam im Programm eine Datei dazu oder fiel weg, läuft alles
GEAENDERT=""; AUSGELASSEN=()
if [ "$KURZ" = kurz ]; then
  if ! GEAENDERT="$(git diff --name-only HEAD && git ls-files --others --exclude-standard)" || ! neu="$(git diff --name-only --diff-filter=ADR HEAD -- paket && git ls-files --others --exclude-standard -- paket)" || [ -n "$neu" ]; then KURZ=""; fi
fi
betrifft() {   # betrifft NAME DATEI...: 0, wenn die langsame Prüfung laufen muss
  local f name="$1"; shift; [ "$KURZ" = kurz ] || return 0
  for f in tests/pruefen.sh "$@"; do if [[ $'\n'"$GEAENDERT"$'\n' == *$'\n'"$f"$'\n'* ]]; then return 0; fi; done
  AUSGELASSEN+=("$name"); return 1
}
AUSTAUSCH=(paket/{zurueckdrehen,austausch,schritte,dateien,sprache,konfig,einstellen}.py paket/verwalten.sh tests/{zurueckdrehen,austausch}.py)
INSTALLIEREN=(paket/{install,einrichten,abschliessen,dienste,gemeinsam,texte}.sh paket/{konfig,dateien,sprache}.py paket/haertung.conf tests/einrichten.sh)
STAENDE=(paket/{dienst,sammeln,wiederherstellen,helfer,gemeinsam,texte}.sh paket/{zurueckdrehen,austausch,schritte,dateien,rechner,staendewahl,benutzer,etappen,fortschritt,auffaellig,sprache}.py tests/staende.sh)
pruefe "Übersetzungen" python3 tests/texte.py
pruefe "Ältere Fassungen von Programmen" bash tests/versionen.sh
pruefe "Sprachwahl" bash tests/sprache.sh
pruefe "Update behält eigene Einstellungen" bash tests/vorgaben.sh
pruefe "Übernahme aus Fassung 18" bash tests/uebernahme.sh
pruefe "Jede Abfrage und Sperre ist bewertet" python3 tests/stellen.py
pruefe "Gescheiterte Abfragen gelten nie als leer" bash tests/abfragen.sh
pruefe "Trojaner-Alarm" bash tests/alarm.sh
pruefe "Freier Platz der internen Platte" bash tests/platz.sh
pruefe "Cloud erreichbar oder warum nicht" bash tests/wolke.sh
pruefe "Internetverbindung erkennen" python3 tests/netz.py
pruefe "Nachholen der täglichen Sicherung" bash tests/nachholen.sh
pruefe "Weitere Benutzer mitsichern und zurückholen" bash tests/benutzer.sh
if betrifft "Zurückdrehen" "${AUSTAUSCH[@]}"; then
  pruefe "Einstellungen zurückdrehen, ganzer Ablauf" python3 tests/zurueckdrehen.py ablauf
  pruefe "Einstellungen zurückdrehen, Strom weg an jeder Stelle" python3 tests/zurueckdrehen.py strom
  for n in 0 1 2 3 4; do pruefe "Zurückdrehen, Garantien nach jedem Vorgang bei zufälligen Fehlern hintereinander, Teil $((n + 1)) von 5" python3 tests/zurueckdrehen.py garantien "$n/5"; done
  pruefe "Einstellungen zurückdrehen, Auswahl und Vergleich" python3 tests/zurueckdrehen.py auswahl
  pruefe "Zurückdrehen: Reihenfolge der Schritte" python3 tests/schritte.py
  for n in 0 1 2 3; do pruefe "Zurückdrehen, Austausch: Abbruch an jeder Stelle, Teil $((n + 1)) von 4" python3 tests/austausch.py abbrueche "$n/4"; done
  for n in 0 1; do pruefe "Zurückdrehen, Austausch: Programme schreiben dazwischen, Teil $((n + 1)) von 2" python3 tests/austausch.py dazwischen "$n/2"; done
  for n in 0 1 2 3 4; do pruefe "Zurückdrehen, Austausch: Die erste geschützte Kopie bleibt, Teil $((n + 1)) von 5" python3 tests/austausch.py erste_kopie "$n/5"; done
  pruefe "Zurückdrehen, Austausch: Sonderfälle" python3 tests/austausch.py einzelnes
fi
if betrifft "Ganzen Rechner zurückholen" paket/{rechner,staendewahl,dateien,sprache}.py paket/wiederherstellen.sh tests/rechner.py; then pruefe "Ganzen Rechner zurückholen" python3 tests/rechner.py; fi
pruefe "Umzug auf eine andere Distribution" bash tests/umzug.sh
pruefe "Protokoll mit Uhrzeit und Schritten" bash tests/protokoll.sh
if betrifft "Stände" "${STAENDE[@]}"; then pruefe "Stände: Aufbewahrung, Vorabvergleich, Rechner, Wiederherstellung" bash tests/staende.sh; fi
pruefe "Update suchen und installieren" bash tests/update.sh
pruefe "Unterbrochene Installation fertigstellen" bash tests/unfertig.sh
if betrifft "Installieren, während anderes läuft" "${INSTALLIEREN[@]}" paket/{dienst,helfer,sammeln,verwalten}.sh; then pruefe "Installieren und Aktualisieren, während anderes läuft" bash tests/einrichten.sh gleichzeitig; fi
if betrifft "Installieren, an jeder Stelle gestört" "${INSTALLIEREN[@]}"; then
  for n in {0..19}; do pruefe "Installieren und Aktualisieren, an jeder Stelle gestört, Teil $((n + 1)) von 20" bash tests/einrichten.sh "$n/20"; done
fi
pruefe "Cloud-Anzeige" python3 -I tests/anzeige.py
pruefe "Oberfläche" python3 tests/oberflaeche.py
for n in "${!namen[@]}"; do
  if wait "${pids[$n]}"; then ok "${namen[$n]} ($(tail -n 1 "$A/$n"), $(cat "$A/$n.s") s)"; else schlecht "${namen[$n]}"; cat "$A/$n"; fi
done
if [ ${#AUSGELASSEN[@]} -gt 0 ]; then printf -v z '%s, ' "${AUSGELASSEN[@]}"; echo "---     Kurzprüfung, ausgelassen: ${z%, }. Vor dem Commit noch tests/pruefen.sh ohne den Zusatz kurz"; fi
exit "$rc"
