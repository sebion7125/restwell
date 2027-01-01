# shellcheck shell=bash
# Übersetzte Texte für die Shell-Skripte. Die deutschen Texte stehen im Skript, die anderen Sprachen in sprachen/*.po.
#   txt 'Text mit %s' "$wert"   gibt den Text ohne Zeilenende aus
#   sag 'Text mit %s' "$wert"   dasselbe mit Zeilenende, statt echo
# Der Text steht immer in einfachen Anführungszeichen, ein Prozentzeichen darin als %%, ein \ als \\.
# Fehlt etwas oder ist die Übersetzung kaputt, bleibt es bei Deutsch. Die Sicherung läuft in jedem Fall weiter.
#   ja_sagen "$(txt 'Frage?')"   fragt im Terminal, alles außer Ja ist Nein
declare -gA TXT=()
txt() {
  local t="${TXT[$1]:-$1}"; shift
  # shellcheck disable=SC2059
  printf -- "$t" "$@"
}
sag() { txt "$@"; echo; }
ja_sagen() { local a; read -rp "$1 $(txt '[j/N]') " a; [[ "${a,,}" == "$(txt 'j')"* ]]; }      # ja_sagen FRAGE
mindestens() {   # mindestens PROGRAMM FASSUNG NÖTIG: sagt Bescheid und gibt 1 zurück, wenn es zu alt ist. Leere Fassung = unbekannt, geht durch
  if [ -z "$2" ] || [ "$(printf '%s\n' "$3" "$2" | sort -V | head -n 1)" = "$3" ]; then return 0; fi
  sag '%s ist zu alt: Vorhanden ist %s, nötig ist mindestens %s.' "$1" "$2" "$3"; return 1
}
platz_da() {   # platz_da MEGABYTE ORDNER...: Sind dort überall so viel Platz und 1000 weitere Dateien frei? Sagt sonst Bescheid. Unbekanntes geht durch
  local mb="$1" o frei alle dateien; shift
  for o; do
    read -r frei alle dateien < <(df -k --output=avail,itotal,iavail "$o" 2>/dev/null | tail -n 1) || continue
    if { [[ "$frei" =~ ^[0-9]+$ ]] && [ "$frei" -lt $((mb * 1024)) ]; } || { [[ "$alle $dateien" =~ ^[1-9][0-9]*\ [0-9]+$ ]] && [ "$dateien" -lt 1000 ]; }; then
      sag 'Auf dem Laufwerk mit dem Ordner %s ist zu wenig Platz, oder es liegen dort zu viele Dateien. Restwell braucht mindestens %s MB. Lösche dort etwas oder leere den Papierkorb und starte dann noch einmal.' "$o" "$mb"; return 1
    fi
  done
}
texte_laden() {
  local k="${RESTWELL_SPRACHE:-}" aus
  if [ -z "$k" ] && [ -r /etc/sicherung/sprache ]; then read -r k < /etc/sicherung/sprache; fi
  if [ "$k" = de ]; then return 0; fi
  if aus="$(python3 -I "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/sprache.py" shell 2>/dev/null)"; then eval "$aus" 2>/dev/null || TXT=(); fi
  return 0
}
texte_laden || true
