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
texte_laden() {
  local k="${RESTWELL_SPRACHE:-}" aus
  if [ -z "$k" ] && [ -r /etc/sicherung/sprache ]; then read -r k < /etc/sicherung/sprache; fi
  if [ "$k" = de ]; then return 0; fi
  if aus="$(python3 -I "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/sprache.py" shell 2>/dev/null)"; then eval "$aus" 2>/dev/null || TXT=(); fi
  return 0
}
texte_laden || true
