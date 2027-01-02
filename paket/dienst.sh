#!/bin/bash
# Der eigentliche Sicherungsdienst. Läuft als Benutzer "sicherung" ohne root-Rechte in
# einer Sandbox (haertung.conf) mit genau einem Sonderrecht: alle Dateien lesen.
# Wird nur von systemd gestartet. Für dich gedacht ist der Befehl sicherung.sh.
#   taeglich | vorab | extern NAME | cloud | bericht | status [cloud]
#   liste | pruefen | probe | schluessel | schluessel-neu | schluessel-weg | entwarnung | zugriff | rechner
set -uo pipefail

export PATH=/usr/sbin:/usr/bin:/sbin:/bin
LIB="$(dirname "$(readlink -f "$0")")"
# Diese Sperre hält jeder Auftrag bis zu seinem Ende, ein Update braucht sie für sich allein (einrichten.sh). Läuft gerade eines, erst danach beginnen, und zwar mit der
# Fassung, die dann gilt. Gibt es die Datei nicht, gab es seit dem Hochfahren kein Update, und ein neues sieht diesen Dienst in der Liste von systemd
GESPERRT=""; UNGEBUNDEN=""
if [ -z "${RESTWELL_GEWARTET:-}" ] && [ -e /run/restwell-umschalten ]; then { { exec 12< /run/restwell-umschalten; } 2>/dev/null && flock -s -w 180 12; } || GESPERRT=1; fi
if [ -z "$GESPERRT" ] && [ -z "${RESTWELL_GEWARTET:-}" ] && [ -x "$LIB/dienst.sh" ] && ! [ "/proc/$$/fd/255" -ef "$LIB/dienst.sh" ]; then export RESTWELL_GEWARTET=1; exec "$LIB/dienst.sh" "$@"; fi
unset RESTWELL_GEWARTET
# Nur ein Upload darf während eines Updates weiterlaufen, er kann Tage dauern. Dafür bleibt er bis zum Ende bei seiner Fassung: Er hält seinen eigenen Ordner offen und ruft
# alles über ihn auf, auch die Programme, die er startet, erben ihn. Solange er gesperrt ist, löscht abschliessen.sh ihn nicht
if { exec 13< "$LIB"; } 2>/dev/null && flock -s -n 13; then LIB=/proc/self/fd/13; else UNGEBUNDEN=1; fi
if [ "${1:-}" = cloud ]; then exec 12<&-; fi
# --- Ab hier steht die Fassung fest
KONF_DIR=/etc/sicherung
AUSSCHLUSS=""      # um andere Benutzer ergänzte ausschluss.txt, siehe vorbereiten
STATUS_DIR=/var/lib/sicherung/status      # nur für den Dienst
ANZEIGE=/var/lib/sicherung/anzeige        # lesbar für dich: Zustand, Fortschritt, Meldungen
ALTE_AUFTRAEGE=/run/restwell-alte-auftraege      # schreibt abschliessen.sh, siehe alter_auftrag
LAUFZEIT=/run/sicherung                   # Einhängepunkte, für andere Programme unzugänglich
SYSTEMTEIL=/var/lib/sicherung-system/fertig
SYSTEMSPERRE=/var/lib/sicherung-system/sperre   # hält sammeln.sh auf, solange der Systemteil gelesen wird
# Ein Lauf bleibt bei einer Sprache, auch wenn sie mittendrin umgestellt wird. Die Hilfsprogramme lesen sie sonst neu.
if [ -z "${RESTWELL_SPRACHE:-}" ] && read -r RESTWELL_SPRACHE 2>/dev/null < "$KONF_DIR/sprache"; then export RESTWELL_SPRACHE; fi
# shellcheck source=texte.sh
source "$LIB/texte.sh"
if [ -e "$LIB/unfertig" ]; then      # siehe abschliessen.sh
  sag 'Ein Update von Restwell wurde unterbrochen. Bis es fertig ist, wird nichts gesichert. Starte den Rechner neu. Hilft das nicht, öffne ein Terminal und gib ein: sicherung.sh update' >&2; exit 1
fi
if [ -n "$GESPERRT" ] || { [ -n "$UNGEBUNDEN" ] && [ "${1:-}" = cloud ]; }; then
  sag 'Restwell wird gerade aktualisiert, und das dauert länger als üblich. Deshalb beginnt jetzt nichts Neues. Versuche es in ein paar Minuten noch einmal. Bleibt das so, starte den Rechner neu.' >&2; exit 1
fi
# shellcheck source=sicherung.conf
source "$KONF_DIR/sicherung.conf" || { sag 'Konfiguration fehlt: %s' "$KONF_DIR" >&2; exit 1; }
# shellcheck source=gemeinsam.sh
source "$LIB/gemeinsam.sh"
PASSWORTDATEI="$KONF_DIR/passwort"
INNEN="$LAUFZEIT/h"                       # das Archiv der internen Platte, wo auch immer sie eingehängt ist
RCLONE_ORT=/var/lib/sicherung/rclone      # Arbeitskopie des rclone-Zugangs, nur für den Dienst
EXTERN_ORT="$LAUFZEIT/extern"
ALARM="$ANZEIGE/alarm"
ZURUECK_ABLAGE=/etc/sicherung-ablage
ZURUECK_FRUEHER=/etc/sicherung/zurueck-stand.json      # bis Testversion 32. Liegt es noch da, hat zurueckdrehen.py es noch nicht übernommen
KOEDER_SUMMEN="$STATUS_DIR/koeder.sha256"
AUFFAELLIG="$LIB/auffaellig.py"
export RESTIC_PASSWORD_FILE="$PASSWORTDATEI" RESTIC_CACHE_DIR=/var/lib/sicherung/cache

TMP="$(mktemp -d)" || TMP=/dev/null/fehlt      # dann scheitert jedes Schreiben dorthin, und vorbereiten sagt es
PROBE=""; PROBE_ORT=/var/lib/sicherung/probe
SCHON_GEPRUEFT=""
VERGLICHEN=()  # Quellen, deren neuer Stand wirklich mit dem vorigen verglichen wurde
LAUF="$(cat /proc/sys/kernel/random/uuid)"      # Was in einem Lauf entstand, gehört beim Zurückholen zusammen, siehe sichern
UNVOLL=""      # Quellen, deren Stand in diesem Lauf unvollständig blieb
LUECKE=""      # Quelle, der diesmal etwas fehlt, obwohl restic alles Übrige sichern konnte. Ihr Stand gilt als unvollständig
ZWISCHEN_FERTIG=()  # Quellen, deren Zwischenstände der neue Stand ersetzt. Weg dürfen sie erst nach Vergleich und Prüfung
UNVERGLICHEN=""  # gesetzt, wenn ein Vergleich für den Trojaner-Alarm nicht möglich war
VORSICHERUNG=""   # Auftrag „Zuerst sichern“ beim Zurückdrehen, den dieser Lauf übernommen hat, siehe vorsicherung_uebernehmen
NEU_STAND=""   # Kennung des Standes, den sichern gerade angelegt hat, von restic selbst genannt. Leer: unbekannt
MERKEN_KAPUTT=""  # gesetzt, wenn sich eine Merkdatei nicht schreiben ließ, zum Beispiel weil die Systemplatte voll ist
UNMARKIERT=""  # gesetzt, wenn sich ein unvollständiger Stand nicht kennzeichnen ließ
FEHLER=()
HINWEISE=()
FORT=""        # Datei mit dem Fortschritt, gesetzt bei Sicherungsläufen
ZIELNAME=""
OFFEN=""       # Merkzettel des laufenden Auftrags: Solange die Datei da ist, versucht es der Takt weiter
FORTSCHRITT="$LIB/fortschritt.py"
FERN=""   # bei Sicherungsläufen gesetzt: Fehler auch per Telegram melden
TELEGRAM_KONF="$KONF_DIR/telegram.env"
TELEGRAM_API="${TELEGRAM_API:-https://api.telegram.org}"
TELEGRAM_OFFEN="$STATUS_DIR/telegram-offen"

log() { printf '%s  %s\n' "$(date '+%F %T')" "$*"; }

phase() {   # phase TEXT: Zwischenstand für die Oberfläche
  [ -n "$FORT" ] || return 0
  printf '{"ziel":"%s","quelle":"","text":"%s","pid":%d,"schritt_seit":%d}\n' "$ZIELNAME" "$1" "$$" "$(date +%s)" > "$FORT.neu" \
    && mv "$FORT.neu" "$FORT"
  # Für das ausführliche Protokoll: <7> macht daraus im Journal eine Meldung der untersten Stufe
  if [ -n "${JOURNAL_STREAM:-}" ]; then printf '<7>%s\n' "$1" >&2; fi
}

tg_aufruf() {   # tg_aufruf METHODE [curl-Optionen]; die Adresse enthält den
  # Schlüssel und geht deshalb nicht über die sichtbare Befehlszeile
  local m="$1"; shift
  curl -sS --fail-with-body --connect-timeout 10 --max-time 30 --retry 2 \
    -K <(printf 'url = "%s/bot%s/%s"\n' "$TELEGRAM_API" "$TELEGRAM_TOKEN" "$m") "$@"
}

nachts() { local h; h="$(date +%-H)"; [ "$h" -ge 22 ] || [ "$h" -lt 8 ]; }

telegram() {   # Nachricht schicken; ohne Netz aufheben und beim nächsten Mal nachreichen
  [ -r "$TELEGRAM_KONF" ] || return 0
  local TELEGRAM_TOKEN="" TELEGRAM_CHAT=""
  # shellcheck source=/dev/null
  source "$TELEGRAM_KONF"
  [ -n "$TELEGRAM_TOKEN" ] && [ -n "$TELEGRAM_CHAT" ] || return 0
  local leise=false; if nachts; then leise=true; fi   # kommt an, klingelt aber nicht
  # Ohne Zwischendatei: Gerade wenn kein Platz mehr frei ist, muss die Nachricht ankommen
  if { if [ -s "$TELEGRAM_OFFEN" ]; then sag 'Nachgereicht:'; tail -c 1500 "$TELEGRAM_OFFEN" | iconv -c -f UTF-8 -t UTF-8; echo; fi
      printf '%s\n' "$1"; } | tg_aufruf sendMessage --data-urlencode "chat_id=$TELEGRAM_CHAT" \
      --data-urlencode "disable_notification=$leise" \
      --data-urlencode "text@-" >/dev/null 2>&1; then
    rm -f "$TELEGRAM_OFFEN"; return 0
  fi
  if { printf '%s  %s\n' "$(date '+%d.%m. %H:%M')" "$1" >> "$TELEGRAM_OFFEN"; } 2>/dev/null; then log "$(txt 'Telegram nicht erreichbar, Nachricht wird später nachgereicht.')"
  else log "$(txt 'Telegram nicht erreichbar, und die Nachricht ließ sich auch nicht aufheben, meist weil die Systemplatte voll ist. Sie wird nicht nachgereicht und steht nur hier im Protokoll.')"; fi
  return 1
}

melden() {   # melden info|fehler TEXT [TEXT_FÜR_TELEGRAM]
  log "$2"
  if [ "$1" = fehler ] && [ -n "$FERN" ]; then telegram "⚠️ ${3:-$2}"; fi
  # Der Dienst hat keinen Zugang zum Bildschirm. "sicherung.sh melder" zeigt es dort an.
  if [ "$(stat -c %s "$ANZEIGE/meldungen" 2>/dev/null || echo 0)" -gt 100000 ]; then : > "$ANZEIGE/meldungen"; fi
  printf '%s\t%s\n' "$1" "${2//$'\n'/\\n}" >> "$ANZEIGE/meldungen"
  return 0
}

probe_weg() {   # Ausgepackte Ordner haben ihre Rechte von damals. Ohne Schreibrecht ließe sich ihr Inhalt nicht löschen
  chmod -R u+rwX -- "$@" 2>/dev/null; rm -rf -- "$@" || true
}

probe_anfangen() {   # probe_anfangen [SEKUNDEN]: Vor jedem Holen auf die Systemplatte. Nur ein Lauf zur Zeit, sonst hielte jeder denselben freien Platz für seinen.
  # Wer die Sperre hat, ist allein. Was dann noch daliegt, stammt von einem harten Abbruch oder Stromausfall und kommt weg
  local reste=()
  { exec 6>> "$STATUS_DIR/probe-sperre"; } 2>/dev/null || return 1
  if ! flock -n 6; then
    if [ "${1:-1800}" != 0 ]; then log "$(txt 'Restwell holt gerade schon etwas anderes aus einem Archiv. Ich warte, höchstens 30 Minuten.')" >&2; fi
    if [ "${1:-1800}" = 0 ] || ! flock -w "${1:-1800}" 6; then exec 6>&-; return 1; fi
  fi
  mapfile -d '' -t reste < <(find "$PROBE_ORT" -mindepth 1 -maxdepth 1 -print0 2>/dev/null)
  if [ ${#reste[@]} -gt 0 ]; then probe_weg "${reste[@]}"; fi
}

probe_ende() {
  if [ -n "$PROBE" ]; then probe_weg "$PROBE"; PROBE=""; fi
  exec 6>&-
}

ende() {
  local rc=$?
  trap - EXIT
  pruefung_ende
  if [ -n "$FORT" ]; then rm -f "$FORT" "$FORT.neu"; fi
  rm -rf "$TMP"
  if [ -n "$PROBE" ]; then probe_weg "$PROBE"; fi
  exit "$rc"
}
trap ende EXIT
trap 'exit 130' INT TERM

abbruch() {   # etwas, das sich nicht von selbst gibt: melden und nicht alle Viertelstunde wiederholen
  if [ -n "$OFFEN" ]; then rm -f "$OFFEN"; fi
  melden fehler "$1"; exit 1
}

brauche() {   # gewartet hat schon "sicherung-helfer bereit", hier wird nur noch geprüft
  local p
  while IFS= read -r p; do
    mountpoint -q "$p" || abbruch "$(txt '%s ist nicht eingehängt, Sicherung abgebrochen.' "$p")"
  done < <(laufwerke_fuer "$@")
}

innen_da() {   # ist das Archiv der internen Platte erreichbar?
  [ -n "$I_NAME" ] && mountpoint -q "$INNEN" && { [ "$I_ART" != ort ] || mountpoint -q "$I_WO"; }
}

innen_pruefen() {   # innen_pruefen [lesen]
  innen_da || abbruch "$(txt 'Das Archiv auf der internen Platte ist nicht vorbereitet: journalctl -u '\''sicherung-*'\''')"
  if [ -w "$INNEN" ] || [ "${1:-}" = lesen ]; then return 0; fi
  if [ "$I_ART" = ort ]; then abbruch "$(txt 'Die Sicherung darf auf der internen Platte (%s) nicht schreiben. Bitte ab- und wieder anmelden. Hilft das nicht, passen die Rechte beim Einhängen nicht, siehe LIESMICH.md, Interne Platte.' "$I_WO")"; fi
  if [[ "$(findmnt -no OPTIONS -T "$INNEN" | tail -n 1)" =~ (^|,)ro(,|$) ]]; then abbruch "$(txt 'Die interne Platte lässt sich nur lesen. Bei einer Windows-Platte: Windows ganz herunterfahren und den Schnellstart ausschalten.')"; fi
  abbruch "$(txt 'Die Sicherung darf auf der internen Platte nicht schreiben.')"
}

warte_auf() {   # warte_auf AUFTRAG WAS: Fehlt ein Laufwerk, einmal ruhig melden und aufhören. Der Takt holt es nach.
  local p fehlt=() marke="$STATUS_DIR/wartet-$1" text
  while IFS= read -r p; do mountpoint -q "$p" || fehlt+=("$p"); done < <(laufwerke_fuer "$1")
  if [ ${#fehlt[@]} -eq 0 ] && [ "$1" = taeglich ] && [ "$I_ART" = uuid ] && ! innen_da; then fehlt=("$(txt 'die interne Platte "%s"' "$I_NAME")"); fi
  if [ ${#fehlt[@]} -eq 0 ]; then rm -f "$marke"; return 0; fi
  text="$(txt '%s wartet auf %s und wird dann von selbst nachgeholt.' "$2" "$(printf '%s, ' "${fehlt[@]}" | sed 's/, $//')")"
  if [ -z "$(find "$marke" -mmin -1440 2>/dev/null)" ]; then
    touch "$marke"; melden info "$text"; telegram "⏳ $text"
  else log "$text"; fi
  exit 1
}

liste_lesen() {   # Datei ohne Kommentare und Leerzeilen, nur vorhandene Pfade
  local z liste; liste="$(cat "$KONF_DIR/$1")" || return 1      # eine halb gelesene Liste sähe vollständig aus
  while IFS= read -r z; do
    [[ -z "$z" || "$z" == \#* ]] && continue
    if [ -e "$z" ]; then printf '%s\n' "$z" || return 1
    else log "$(txt 'Hinweis: %s gibt es nicht (aus %s)' "$z" "$1")" >&2; fi
  done < <(printf '%s\n' "$liste")
}

sperren_weg() {   # Endet restic hart (Stromausfall, vor 0.17 auch beim Anhalten), bleibt seine Sperre liegen und blockiert Aufräumen und Prüfung
  # unlock entfernt nur Sperren, deren Prozess nicht mehr läuft oder die älter als 30 Minuten sind (laufende werden erneuert).
  # Sicherungsdaten fasst es nicht an, deshalb gilt es auch für die Cloud. Nie --remove-all, das nähme auch laufende.
  local n aus merker="$STATUS_DIR/sperren-entfernt"
  phase "$(txt 'Suche alte Sperren im Archiv und entferne sie')"
  if ! aus="$(restic unlock 2>&1)"; then
    HINWEISE+=("$(txt '⚠️ Alte Sperren im Archiv ließen sich nicht entfernen. Aufräumen und Archivprüfung können deshalb scheitern: %s' "$(tail -n 1 <<< "$aus")")")
    log "${HINWEISE[-1]}"; return 0
  fi
  n="$(sed -n 's/.*removed \([1-9][0-9]*\) lock.*/\1/p' <<< "$aus")"      # seit 0.15 nur, wenn wirklich etwas entfernt wurde
  [ -n "$n" ] || return 0
  printf '%s\t%s\t%s\n' "$(date '+%F %H:%M')" "$n" "$ZIELNAME" >> "$merker"      # für den Bericht
  HINWEISE+=("$(txt 'Alte Sperren im Archiv entfernt: %s. Ein früherer Lauf wurde angehalten oder hart beendet, zum Beispiel durch einen Stromausfall' "$n")")
  log "${HINWEISE[-1]}"
}

ablegen() {   # ablegen DATEI TEXT: ganz oder gar nicht schreiben, das Bisherige bleibt bei einem Fehler stehen
  # Cloud und Platten sichern gleichzeitig, deshalb jedes Mal eine eigene Zwischendatei. Sonst landete der Inhalt der einen in der anderen
  local neu
  neu="$(mktemp "$STATUS_DIR/.merken.XXXXXX" 2>/dev/null)" || return 1
  if { printf '%s\n' "$2" > "$neu" && sync "$neu" && mv "$neu" "$1" && sync "${1%/*}"; } 2>/dev/null; then return 0; fi
  rm -f "$neu"; return 1
}

merken() {   # merken DATEI TEXT: Rückgabe 1: ging nicht, dann wird in diesem Lauf nichts gelöscht
  ablegen "$1" "$2" || merken_kaputt
}
merken_kaputt() {
  MERKEN_KAPUTT=1
  hinweis "$(txt '⚠️ Restwell konnte sich einen Zwischenstand nicht merken. Ist die Systemplatte voll? Alte Stände werden deshalb diesmal nicht gelöscht')"
  return 1
}

merk_allein() {   # merk_allein BEFEHL...: Merkdateien lesen und danach ändern darf immer nur einer. Zwei Ziele können dasselbe Archiv sein, und Cloud und Platten laufen zugleich
  local rc; if [ -n "${MERK_GESPERRT:-}" ]; then "$@"; return; fi
  if ! { exec 14< "$STATUS_DIR"; } 2>/dev/null || ! flock -w "${MERK_WARTEN:-60}" 14; then exec 14<&-; merken_kaputt; return 1; fi
  MERK_GESPERRT=1; "$@"; rc=$?; MERK_GESPERRT=""; exec 14<&-
  return "$rc"
}

merk_dazu() {   # merk_dazu DATEI ZEILE [vorhanden]: eine Zeile anhängen, mit „vorhanden“ nur an eine, die es schon gibt. Nur über merk_allein aufrufen
  # Lässt sich das Bisherige nicht ganz lesen, bleibt es, wie es ist
  local da=""
  if [ -e "$1" ]; then da="$(cat "$1" 2>/dev/null)" || { merken_kaputt; return 1; }
  elif [ -n "${3:-}" ]; then return 0; fi
  merken "$1" "${da:+$da$'\n'}$2"
}

merk_weg() {   # merk_weg DATEI ZEILE: eine Zeile entfernen, mit der letzten auch die Datei. Nur über merk_allein aufrufen
  local da rest="" z; [ -e "$1" ] || return 0
  da="$(cat "$1" 2>/dev/null)" || { merken_kaputt; return 1; }
  while IFS= read -r z; do if [ -n "$z" ] && [ "$z" != "$2" ]; then rest+="${rest:+$'\n'}$z"; fi; done < <(printf '%s\n' "$da")
  if [ -n "$rest" ]; then merken "$1" "$rest"; else rm -f "$1"; fi
}

merk_erledigt() {   # merk_erledigt DATEI INHALT: entfernen, aber nur, wenn inzwischen nichts dazukam. Nur über merk_allein aufrufen
  local da; [ -e "$1" ] || return 0
  da="$(cat "$1" 2>/dev/null)" || return 1
  if [ "$da" = "$2" ]; then rm -f "$1"; fi
}

arbeitsplatz_da() {   # Lässt sich im Arbeitsordner noch schreiben? Ein anderes Programm kann den Platz jederzeit belegen
  { printf '%0100000d' 0 > "$TMP/platzprobe"; } 2>/dev/null || return 1
  rm -f "$TMP/platzprobe"
}

platz_fehlt() {   # Etwas Nötiges ließ sich nicht schreiben: lieber gar nicht sichern als Lückenhaftes oder zu viel. Der Takt holt es nach, gemeldet wird einmal am Tag
  local marke="$STATUS_DIR/wartet-platz" text
  text="$(txt 'Restwell musste abbrechen, weil es sich etwas Nötiges nicht merken konnte. Meist ist die Systemplatte voll. Deine bisherigen Sicherungen sind davon nicht betroffen. Schaffe auf der Systemplatte Platz, zum Beispiel im Papierkorb.')"
  # Nachgeholt wird nur, wenn der Merkzettel wirklich daliegt. Sonst nichts versprechen, und jedes Mal melden
  if [ -n "$OFFEN" ]; then touch "$OFFEN" 2>/dev/null; fi
  if [ -z "$OFFEN" ] || [ ! -e "$OFFEN" ]; then melden fehler "$text $(txt 'Starte den Vorgang danach noch einmal.')"; exit 1; fi
  text+=" $(txt 'Die Sicherung holt Restwell danach von selbst nach.')"
  if [ -n "$(find "$marke" -mmin -1440 2>/dev/null)" ]; then log "$text"; else touch "$marke" 2>/dev/null; melden fehler "$text"; fi
  exit 1
}

staende_lesen() {   # staende_lesen [Optionen]: Stände als JSON. Rückgabe 0 = vollständig, 1 = nicht lesbar, 2 = einzelne Stände fehlen in der Liste
  # restic meldet beides nur als Text und endet trotzdem mit 0. Jede Entscheidung über Stände muss deshalb hier durch.
  # Was restic dazu schreibt, wird nicht erst in einer Datei abgelegt: Ohne freien Platz fehlte es dort, und eine lückenhafte Liste sähe vollständig aus
  local rc=0 f="$TMP/staende-fehler" namen meldung=""
  # Bis 0.19 überspringt restic einen beschädigten Eintrag, ab 0.20 bricht es ab. Sind die Namen aller Einträge trotzdem lesbar, steht die
  # Verbindung, und es liegt an einzelnen. Dann kommt eine leere Liste mit Rückgabe 2, sonst hielte ein Schaden jede Cloudsicherung auf.
  { meldung="$(restic snapshots --json "$@" 2>&1 >&4)" || rc=1; } 4>&1
  { printf '%s\n' "$meldung" > "$f" || rm -f "$f"; } 2>/dev/null      # nur für die Begründung, und dafür ganz oder gar nicht
  meldung=$'\n'"$meldung"
  # Nur wenn restic auch die Namen ohne Fehler geliefert hat, eine abgerissene Verbindung kann mittendrin aufhören.
  if [ "$rc" = 1 ] && namen="$(restic list snapshots --no-lock 2>/dev/null)" && [ -n "$namen" ]; then echo '[]'; return 2; fi
  if [[ "$meldung" == *$'\n''could not load snapshots'* ]]; then rc=1; elif [ "$rc" = 0 ] && [[ "$meldung" == *$'\n''Ignoring "'* ]]; then rc=2; fi
  return "$rc"
}

loeschliste() {   # loeschliste [Optionen]: alle Stände als JSON in LOESCH_LISTE. Jede Entscheidung, was gelöscht wird, beruht auf dieser Liste und keiner anderen
  # Ohne Zwischenspeicher: Daraus nennt restic einen Stand auch dann noch ohne Fehler, wenn er im Archiv beschädigt ist. Aufgeräumt würde dann der lesbare, und der kaputte bliebe
  # War sie auch nur einmal nicht ganz zu lesen, löscht dieser Lauf in diesem Archiv nichts mehr (loeschen_erlaubt), auch wenn es danach wieder klappt
  if LOESCH_LISTE="$(staende_lesen --no-cache "$@")"; then return 0; fi
  LOESCH_LISTE=""; LISTE_LUECKE="$RESTIC_REPOSITORY"
  hinweis "$(txt '⚠️ Die Liste der Stände ist nicht vollständig lesbar. Alte Stände werden deshalb diesmal nicht gelöscht. Bleibt das so, bitte das ganze Archiv prüfen')"; return 1
}

archiv_kurz() {   # Name des gewählten Archivs für Merkdateien
  if in_der_cloud; then echo cloud
  elif [ "$RESTIC_REPOSITORY" = "${INNEN:-}" ]; then echo taeglich
  else echo "extern-${EXTERN_NAME:-}"; fi
}

# Was über den Zustand eines Archivs gemerkt ist, liegt fest unter der Kennung, die restic jedem Archiv bei der Anlage gibt: archive/KENNUNG/. So gilt es immer für genau dieses
# Archiv, egal unter welcher Adresse, auf welcher Platte oder unter welchem Namen es gerade zu finden ist. archiv_erkennen stellt sie fest. Vorher gibt es hier nichts zu
# lesen und nichts zu schreiben, und gelöscht wird auch nichts (loeschen_erlaubt)
archiv_ort() { if [ -n "${ARCHIV_ORT:-}" ] && [ "${ARCHIV_FUER:-}" = "$RESTIC_REPOSITORY" ]; then echo "$ARCHIV_ORT"; else echo /dev/null/unbekannt; fi; }

gemerkt() {   # gemerkt NAME DATEI: nur zum Anzeigen, ohne das Archiv zu öffnen: die Merkdatei des Archivs, das zuletzt unter diesem Namen lag (Name wie archiv_kurz)
  local id f; id="$(cat "$STATUS_DIR/archiv-$1" 2>/dev/null)"; f="$STATUS_DIR/archive/${id:-unbekannt}/$2"
  if [ ! -e "$f" ] && [ ! -e "$STATUS_DIR/archive/${id:-unbekannt}/von-anfang" ]; then if [ "$2" = unbestaetigt ]; then f="$STATUS_DIR/$1-$2"; else f="$STATUS_DIR/$2-$1"; fi; fi      # bis Testversion 37
  echo "$f"
}

schaden_marke() { echo "$(archiv_ort)/beschaedigt"; }   # Datei, die an einen festgestellten Schaden in diesem Archiv erinnert

hinweis() {   # in Meldung und Protokoll, je Lauf nur einmal
  local h; for h in "${HINWEISE[@]}"; do [ "$h" != "$1" ] || return 0; done
  HINWEISE+=("$1"); log "$1"
}

loeschen_erlaubt() {   # Jedes Löschen von Ständen fragt zuerst hier. Im Zweifel bleibt alles stehen.
  if [ -e "$ALARM" ]; then log "$(txt 'Alarm ist offen: Es werden keine alten Stände gelöscht.')"; return 1; fi
  # Ohne neuen Stand sind die alten alles, was der Benutzer hat
  if [ ${#FEHLER[@]} -gt 0 ]; then log "$(txt 'Die Sicherung ist nicht gelungen. Alte Stände bleiben deshalb alle stehen.')"; return 1; fi
  if [ -e "$ZURUECK_ABLAGE/unklar" ]; then
    hinweis "$(txt '⚠️ Ein früherer Austausch von Einstellungen wurde vielleicht nicht fertig. Bis du bestätigst, dass alles in Ordnung ist, werden keine alten Stände gelöscht. Das geht in Restwell unter „Zurückholen“ mit „Einstellungen sind in Ordnung“')"
    return 1
  fi
  if zurueck_offen; then
    hinweis "$(txt '⚠️ Ein Austausch von Einstellungen wurde nicht richtig fertig. Bis das behoben ist, werden keine alten Stände gelöscht. Starte den Rechner neu. Hilft das nicht, klicke in Restwell unter „Zurückholen“ auf „Reparieren“')"
    return 1
  fi
  if [ ! -d "$(archiv_ort)" ]; then log "$(txt 'Alte Stände bleiben diesmal alle stehen.')"; return 1; fi      # Welches Archiv das ist, steht nicht fest
  if [ -n "${LISTE_LUECKE:-}" ] && [ "$LISTE_LUECKE" = "$RESTIC_REPOSITORY" ]; then log "$(txt 'Alte Stände bleiben diesmal alle stehen.')"; return 1; fi      # siehe loeschliste
  # Dasselbe Archiv kann auch unter einem anderen Ziel eingetragen sein. Dort liegen vielleicht noch Vermerke, die für dieses hier gelten
  if alter_auftrag; then log "$(txt 'Ein Auftrag läuft noch, der vor dem letzten Update von Restwell begonnen hat. Bis er fertig ist, werden keine alten Stände gelöscht.')"; return 1; fi
  if fremde_vermerke; then
    hinweis "$(txt '⚠️ Bei „%s“ war vor dem Update auf diese Testversion noch etwas offen. Bis dort wieder gesichert wurde, werden nirgends alte Stände gelöscht. Schließe die Platte dafür einmal an, oder entferne das Ziel in den Einstellungen, wenn du es nicht mehr benutzt' "$FREMD")"; return 1
  fi
  if [ -e "$(schaden_marke)" ]; then
    hinweis "$(txt '⚠️ Im Archiv wurde am %s ein Schaden festgestellt. Alte Stände werden deshalb nicht gelöscht, bis eine Prüfung des ganzen Archivs ohne Fehler durchläuft' "$(cat "$(schaden_marke)")")"
    return 1
  fi
  if pruefung_offen; then
    hinweis "$(txt '⚠️ Eine Prüfung des Archivs läuft noch oder wurde unterbrochen. Ob das Archiv in Ordnung ist, steht deshalb nicht fest, und alte Stände werden nicht gelöscht. Die nächste Prüfung sieht an derselben Stelle noch einmal nach. Kommt dieser Hinweis länger als eine Woche, prüfe in Restwell das ganze Archiv')"; return 1
  fi
  # Beides steht in Dateien und gilt damit auch über Läufe hinweg, in denen die Quelle gar nicht an der Reihe war
  if [ -s "$(archiv_ort)/unbestaetigt" ]; then
    hinweis "$(txt '⚠️ Ein neuer Stand ist noch nicht als vollständig bestätigt. Alte Stände werden deshalb diesmal nicht gelöscht')"; return 1
  fi
  local f; for f in "$(archiv_ort)/vergleich-offen-"*; do
    if [ -e "$f" ]; then unverglichen "${f##*-}"; return 1; fi
  done
  if [ -n "$UNMARKIERT$UNVERGLICHEN$MERKEN_KAPUTT" ]; then log "$(txt 'Alte Stände bleiben diesmal alle stehen.')"; return 1; fi
}

schaden_melden() {   # sofort auf den Bildschirm und per Telegram, ohne Netz wird es nachgereicht
  local wo FERN=1
  case "$(archiv_kurz)" in
    cloud) wo="$(txt 'Cloud')" ;;
    taeglich) wo="$(txt 'Interne Platte (%s)' "${I_NAME:-}")" ;;
    *) wo="$(txt 'Externe Platte (%s)' "${EXTERN_NAME:-}")" ;;
  esac
  melden fehler "$(txt 'ARCHIV BESCHÄDIGT: %s. Die Prüfung hat einen Schaden gefunden. Restwell löscht dort keine alten Stände mehr. Bitte selbst auch nichts Altes löschen und in Restwell das ganze Archiv prüfen.' "$wo")"
}

# Die Sperre gegen das Löschen liegt schon da, bevor restic zu prüfen beginnt. Aufgehoben wird sie nur durch eine gelungene Prüfung derselben Daten. So kann weder eine
# volle Platte noch ein Stromausfall oder ein Verbindungsabbruch einen gefundenen Schaden verschwinden lassen. Der Name sagt, was geprüft wurde: „struktur“ steckt in jeder Prüfung,
# „teil-3-17“ ist der dritte von 17 Teilen (restic teilt nach den Namen der Pakete ein, es sind also immer dieselben), „daten“ ist das ganze Archiv
pruefung_offen() { compgen -G "$(archiv_ort)/pruefung-offen.*" >/dev/null; }

pruefung_ende() {   # Ohne gelungene Prüfung, auch wenn der Benutzer abbricht oder den Rechner herunterfährt. Weg darf die Sperre nur, wenn feststeht, dass restic noch nichts gelesen hatte:
  # Jede Zeile seiner Ausgabe muss eine sein, die vorher kommt. Keine Ausgabe oder eine unbekannte beweist das nicht
  local z da=""
  [ -n "${PRUEF_OFFEN:-}" ] || return 0
  while IFS= read -r z; do
    [ -n "$z" ] || continue
    if [[ "$z" =~ ^(using temporary cache in |created new cache in |repository [0-9a-f]+ opened|create exclusive lock for repository|repo already locked, waiting|unable to create lock in backend: |Fatal: (unable to create lock in backend: |unable to open (repository|config file)|wrong password )|lock was created at |storage ID [0-9a-f]+|the .unlock. command can be used) ]]; then da=1
    else PRUEF_OFFEN=""; return 0; fi
  done <<< "${PRUEF_TEXT/#unbekannt/?}"
  if [ -n "$da" ]; then rm -f "$PRUEF_OFFEN"; fi
  PRUEF_OFFEN=""
}

schaden_gemeldet() { [[ "$PRUEF_TEXT" =~ repository\ contains\ errors|LoadIndex\ returned\ errors|ciphertext\ verification\ failed|invalid\ data\ returned ]]; }

mit_pruefsperre() {   # mit_pruefsperre BEFEHL...: Ob gelöscht werden darf und das Löschen selbst gehören zusammen. Dazwischen darf keine Prüfung einen Schaden finden
  local rc
  if [ -n "${PRUEF_GESPERRT:-}" ]; then "$@"; return; fi
  if ! { exec 5>> "$(archiv_ort)/pruefung-sperre"; } 2>/dev/null; then
    hinweis "$(txt '⚠️ Restwell konnte sich einen Zwischenstand nicht merken. Ist die Systemplatte voll? Alte Stände werden deshalb diesmal nicht gelöscht')"; return 0
  fi
  if ! flock -n 5; then
    phase "$(txt 'Warte auf das Ende einer Archivprüfung, höchstens 10 Minuten')"
    if ! flock -w "${PRUEFEN_WARTEN:-600}" 5; then exec 5>&-; hinweis "$(txt 'Das Archiv wird gerade geprüft. Alte Stände räumt Restwell deshalb erst beim nächsten Mal auf')"; return 0; fi
  fi
  PRUEF_GESPERRT=1; "$@"; rc=$?; PRUEF_GESPERRT=""; exec 5>&-
  return "$rc"
}

stichprobe_waehlen() {   # stichprobe_waehlen MEGABYTE: setzt STICHPROBE auf „n/t“, ungefähr so groß. Zuerst die, deren Ergebnis noch aussteht, sonst reihum, so kommt jeder Teil einmal dran
  # Gemerkt ist „n t“: der nächste Teil und wie viele es in dieser Runde sind. Die Zahl bleibt bis zum Ende der Runde, denn mit ihr ändert sich, welche Pakete ein Teil enthält.
  # Weiter zählt erst eine gelungene Prüfung (stichprobe_weiter). Nur unter der Prüfsperre aufrufen
  local f pakete t=256 n=0 alt=0; f="$(archiv_ort)/stichprobe"
  STICHPROBE="$(compgen -G "$(archiv_ort)/pruefung-offen.teil-*" | sed -nE 's#.*\.teil-([0-9]+)-([0-9]+)\..*#\1/\2#p' | sed -n 1p)"
  [ -z "$STICHPROBE" ] || return 0
  if pakete="$(restic list packs --no-lock 2>/dev/null | wc -l)"; then t=$(((pakete * 17 + $1 - 1) / $1)); fi      # Ein Paket hat etwa 17 MB
  if [ "$t" -lt 1 ]; then t=1; elif [ "$t" -gt 256 ]; then t=256; fi      # mehr Teile kann restic nicht
  if [[ "$(cat "$f" 2>/dev/null)" =~ ^([1-9][0-9]{0,2})\ ([1-9][0-9]{0,2})$ ]]; then n="${BASH_REMATCH[1]}"; alt="${BASH_REMATCH[2]}"; fi
  # Neue Runde, wenn die vorige fertig ist. Oder das Archiv ist inzwischen mehr als doppelt so groß: Sonst würde aus der Cloud viel mehr geladen als vorgesehen
  if [ "$n" -lt 1 ] || [ "$n" -gt "$alt" ] || [ "$alt" -gt 256 ] || { [ -n "${pakete:-}" ] && [ "$t" -gt $((alt * 2)) ]; }; then n=1; ablegen "$f" "1 $t"; else t="$alt"; fi
  STICHPROBE="$n/$t"
}

stichprobe_weiter() {   # stichprobe_weiter N T: Dieser Teil ist in Ordnung. War er in der Runde an der Reihe, kommt als Nächstes der folgende
  local f; f="$(archiv_ort)/stichprobe"
  if [ "$(cat "$f" 2>/dev/null)" = "$1 $2" ]; then ablegen "$f" "$(($1 + 1)) $2"; fi
}

archiv_erkennen() {   # archiv_erkennen [neu]: stellt fest, welches Archiv das ist. neu: eben erst angelegt
  # Rückgabe 1: nicht zu öffnen oder ohne Kennung, Grund in $TMP/fehler. 2: Restwell kann sich dazu nichts merken. 3: Ein Auftrag der vorigen Fassung läuft noch.
  # In allen drei Fällen gilt nichts, und gelöscht wird nichts
  local k id ort konf f=""
  ARCHIV_ORT=""; ARCHIV_FUER=""; k="$(archiv_kurz)"
  # Erst in den Speicher: Ohne freien Platz ließe sich $TMP/fehler nicht anlegen
  if ! konf="$(restic cat config --no-lock 2>&1)"; then { printf '%s\n' "$konf" > "$TMP/fehler"; } 2>/dev/null; return 1; fi
  { : > "$TMP/fehler"; } 2>/dev/null
  [[ "$konf" =~ \"id\":\ *\"([0-9a-f]{64})\" ]] || return 1
  id="${BASH_REMATCH[1]}"; ort="$STATUS_DIR/archive/$id"
  if alter_auftrag "$([ "$k" = cloud ] && echo cloud || echo andere)"; then return 3; fi
  if [ ! -d "$ort" ] && [ "${1:-}" != neu ]; then f="$(restic list snapshots --no-lock 2>"$TMP/fehler")" || return 1; fi
  merk_allein archiv_einrichten "$k" "$id" "$ort" "$f" || return 2
  ARCHIV_ORT="$ort"; ARCHIV_FUER="$RESTIC_REPOSITORY"
}

# Was vor dem Update auf Testversion 38 begann, läuft danach vielleicht weiter und kennt nur die Merkdateien mit den alten Namen. Zögen sie um, sähe es seine eigenen Sperren nicht
# mehr. Bis es fertig ist, bleiben sie deshalb liegen. abschliessen.sh hält beim Umschalten fest, welche Prozesse das sind. An einer Sperre ließe es sich nicht sicher erkennen, denn
# die nimmt der alte Upload erst nach seiner Vorbereitung
alter_auftrag() {   # alter_auftrag [cloud|andere]: läuft noch so einer? Im Zweifel ja
  local liste p s art stat; [ -e "$ALTE_AUFTRAEGE" ] || return 1
  liste="$(cat "$ALTE_AUFTRAEGE" 2>/dev/null)" || return 0
  while read -r p s art; do
    if [ "$art" = sicherung-cloud.service ]; then art=cloud; else art=andere; fi
    if [ -z "$p" ] || { [ -n "${1:-}" ] && [ "$1" != "$art" ]; } || [ ! -e "/proc/$p" ]; then continue; fi
    stat="$(cat "/proc/$p/stat" 2>/dev/null)" || { [ -e "/proc/$p" ] || continue; return 0; }
    if [ "$(cut -d' ' -f20 <<< "${stat##*) }")" = "$s" ]; then return 0; fi      # sonst hat inzwischen ein anderer Prozess diese Nummer
  done < <(printf '%s\n' "$liste")
  return 1
}

alte_vermerke() {   # alte_vermerke NAME: die Merkdateien eines Ziels mit den Namen bis Testversion 37
  local f; for f in "$STATUS_DIR/beschaedigt-$1" "$STATUS_DIR/$1-unbestaetigt" "$STATUS_DIR/pruefung-offen-$1."* "$STATUS_DIR/vergleich-offen-$1-"*; do if [ -e "$f" ]; then printf '%s\n' "$f"; fi; done
}

ziele_namen() {   # alle eingetragenen Ziele, benannt wie in archiv_kurz
  local k; for k in ${I_NAME:+taeglich} "${EXTERNE[@]/#/extern-}" ${CLOUD_ARCHIV:+cloud}; do printf '%s\n' "${k%%|*}"; done
}

fremde_vermerke() {   # Gibt es noch alte Vermerke eines anderen Ziels, von dem nicht feststeht, welches Archiv dort liegt? Es könnte dasselbe sein wie hier. Setzt FREMD
  # Dass unter dem Namen inzwischen ein Archiv geöffnet wurde (archiv-NAME), klärt nichts: Es kann ein anderes sein als das, von dem die Vermerke stammen
  local k f hier da=""; hier="$(archiv_kurz)"; FREMD=""
  if [ -e "$(archiv_ort)/von-anfang" ]; then return 1; fi      # Dieses Archiv ist neuer als jeder alte Vermerk
  if [ -e "$(archiv_ort)/mitgenommen" ]; then da="$(cat "$(archiv_ort)/mitgenommen" 2>/dev/null)" || da=""; fi
  while IFS= read -r k; do
    if [ -z "$k" ] || [ "$k" = "$hier" ]; then continue; fi
    while IFS= read -r f; do
      if [ -z "$f" ] || [[ $'\n'"$da"$'\n' == *$'\n'"${f##*/}"$'\n'* ]]; then continue; fi
      case "$k" in cloud) FREMD="$(txt 'Cloud')" ;; taeglich) FREMD="$I_NAME" ;; *) FREMD="${k#extern-}" ;; esac; return 0
    done < <(alte_vermerke "$k")
  done < <(ziele_namen)
  return 1
}

# Unter dem Namen eines anderen Ziels liegt inzwischen ein ganz neues Archiv, und die alten Vermerke dort können nicht von ihm sein. Dann gehören sie vielleicht zu diesem hier.
# Es übernimmt sie deshalb als seine eigenen: Ein Schaden gilt, bis eine ganze Prüfung ihn widerlegt, und ein offener Vergleich findet hier statt. So löst es sich von selbst, und
# niemand muss raten. Die Vorlage bleibt liegen, denn sie könnte auch zu einem dritten Archiv gehören
archiv_mitnehmen() {   # archiv_mitnehmen ORDNER NAME: nur über merk_allein aufrufen
  local k f id da=""
  if [ -e "$1/mitgenommen" ]; then da="$(cat "$1/mitgenommen" 2>/dev/null)" || return 1; fi
  while IFS= read -r k; do
    if [ -z "$k" ] || [ "$k" = "$2" ] || [ ! -e "$STATUS_DIR/archiv-$k" ]; then continue; fi
    id="$(cat "$STATUS_DIR/archiv-$k" 2>/dev/null)" && [ -n "$id" ] || return 1
    [ -e "$STATUS_DIR/archive/$id/von-anfang" ] || continue      # sonst ziehen sie dorthin um, sobald das Ziel wieder an der Reihe ist
    while IFS= read -r f; do
      if [ -z "$f" ] || [[ $'\n'"$da"$'\n' == *$'\n'"${f##*/}"$'\n'* ]]; then continue; fi
      # Bricht es nach dem Umziehen ab, kommt dasselbe noch einmal dazu. Das schadet nicht
      { mkdir -p "$1/kopie" && cp "$f" "$1/kopie/${f##*/}" && sync "$1/kopie/${f##*/}"; } 2>/dev/null || return 1
      archiv_umziehen "$1/kopie/${f##*/}" "$1" "$k" && merk_dazu "$1/mitgenommen" "${f##*/}" || return 1
    done < <(alte_vermerke "$k")
  done < <(ziele_namen)
}

archiv_einrichten() {   # archiv_einrichten NAME KENNUNG ORDNER STÄNDE: Teil von archiv_erkennen, nur über merk_allein aufrufen
  local k="$1" id="$2" ort="$3" f="$4"
  if [ ! -d "$ort" ]; then
    # Zum ersten Mal hier. Ist noch kein Stand darin, kann auch nichts von früher gemeint sein. Der Ordner erscheint erst, wenn das mit darin steht
    { rm -rf "${ort:?}.neu" && mkdir -p "$ort.neu" && { [ -n "$f" ] || : > "$ort.neu/von-anfang"; } && sync "$ort.neu" && { mv -T "$ort.neu" "$ort" || [ -d "$ort" ]; } && sync "$STATUS_DIR/archive"; } 2>/dev/null || return 2
  fi
  # Merkdateien bis Testversion 37 hießen nach Platte oder Cloud und nicht nach dem Archiv. Jede einzelne zieht hierher um, und solange noch eine übrig ist, gilt das Archiv
  # als nicht erkannt. Deshalb darf es an jeder Stelle abbrechen
  if [ ! -e "$ort/von-anfang" ]; then
    while IFS= read -r f; do
      if [ -n "$f" ]; then archiv_umziehen "$f" "$ort" "$k" || return 2; fi
    done < <(alte_vermerke "$k")
    archiv_mitnehmen "$ort" "$k" || return 2
  fi
  if [ "$(cat "$STATUS_DIR/archiv-$k" 2>/dev/null)" != "$id" ]; then      # nur für die Anzeige, siehe gemerkt
    if [ -e "$STATUS_DIR/archiv-$k" ]; then
      log "$(txt 'Hier liegt jetzt ein anderes Archiv als bisher.')"
      if [ "$k" = cloud ]; then rm -f "$STATUS_DIR/zuletzt-cloud" "$STATUS_DIR/aufgeraeumt-cloud"; fi
    fi
    ablegen "$STATUS_DIR/archiv-$k" "$id" 2>/dev/null || return 2
  fi
}

archiv_umziehen() {   # archiv_umziehen DATEI ORDNER NAME: nur über merk_allein aufrufen
  local z="${1##*/}" hier dort
  case "$z" in
    beschaedigt-*) z=beschaedigt ;;
    *-unbestaetigt) z=unbestaetigt ;;
    pruefung-offen-*) z="pruefung-offen.${z#"pruefung-offen-$3."}" ;;
    *) z="vergleich-offen-${z#"vergleich-offen-$3-"}"
      # Die erste Zeile nennt den Stand, mit dem zu vergleichen ist, die übrigen kamen danach. Aneinandergehängt ginge einer von zwei Vergleichen verloren. Deshalb bleibt jeder für sich
      if [ -e "$2/$z" ]; then
        dort=2; while [ -e "$2/vergleich-offen-weitere$dort-${z##*-}" ]; do dort=$((dort + 1)); done; z="vergleich-offen-weitere$dort-${z##*-}"
      fi ;;
  esac
  # Gibt es dort schon eine, kam die alte von einem Lauf, den das Update nicht unterbrochen hat. Dann gilt beides
  # Erst müssen beide ganz gelesen sein, dann muss das Ergebnis auf der Platte stehen, und erst dann darf die alte weg
  if [ -s "$2/$z" ]; then
    { dort="$(cat "$2/$z")" && hier="$(cat "$1")"; } 2>/dev/null || return 1
    ablegen "$2/$z" "$dort"$'\n'"$hier" 2>/dev/null && rm -f "$1" && [ ! -e "$1" ]; return
  fi
  mv -f "$1" "$2/$z" 2>/dev/null && sync "$2" && [ ! -e "$1" ]
}

archiv_pruefen() {   # archiv_pruefen [Optionen]: 0 = in Ordnung, 1 = beschädigt, 2 = Prüfung nicht möglich, Grund in PRUEF_GRUND
  # stichprobe=MEGABYTE statt der Optionen von restic: den Teil, der an der Reihe ist. Welcher es war, steht danach in STICHPROBE
  local rc art=struktur sperre PRUEF_GESPERRT=1; PRUEF_GRUND=""; PRUEF_TEXT=""; PRUEF_OFFEN=""
  # Erst feststellen, welches Archiv das ist. Steht das nicht fest, wird gar nicht geprüft: Eine gelungene Prüfung höbe sonst Sperren auf, die zu einem anderen gehören
  archiv_erkennen; rc=$?
  if [ "$rc" = 1 ]; then
    PRUEF_TEXT="$(cat "$TMP/fehler" 2>/dev/null)"; PRUEF_GRUND="$(sed -nE '/already locked by|^Fatal/p' <<< "$PRUEF_TEXT" | sed -n 1p | cut -c1-300)"
    PRUEF_GRUND="${PRUEF_GRUND:-$(txt 'Das Archiv lässt sich gerade nicht öffnen.')}"; return 2
  elif [ "$rc" = 3 ]; then PRUEF_GRUND="$(txt 'Ein Auftrag läuft noch, der vor dem letzten Update von Restwell begonnen hat, zum Beispiel ein Upload. Geprüft wird erst danach.')"; return 2
  elif [ "$rc" != 0 ]; then PRUEF_GRUND="$(txt 'Restwell könnte sich das Ergebnis nicht merken. Meist ist die Systemplatte voll, schaffe dort bitte Platz.')"; return 2; fi
  sperre="$(archiv_ort)/pruefung-sperre"
  # Nacheinander, sonst höbe die eine die Sperre der anderen auf
  if { exec 5>> "$sperre"; } 2>/dev/null; then
    if ! flock -w "${PRUEFEN_WARTEN:-600}" 5; then exec 5>&-; PRUEF_GRUND="$(txt 'Dieses Archiv wird gerade schon geprüft.')"; return 2; fi
  else art=""; fi
  if [[ "${1:-}" == stichprobe=* ]]; then stichprobe_waehlen "${1#*=}"; set -- --read-data-subset="$STICHPROBE" "${@:2}"; fi
  if [ -z "$art" ]; then :
  elif [[ " $* " =~ \ --read-data-subset=([0-9]+)/([0-9]+)\  ]]; then art="teil-${BASH_REMATCH[1]}-${BASH_REMATCH[2]}"; elif [[ " $* " == *" --read-data"* ]]; then art=daten; fi
  if [ -n "$art" ] && [ ! -e "$(schaden_marke)" ]; then
    PRUEF_OFFEN="$(archiv_ort)/pruefung-offen.$art.$LAUF"; PRUEF_TEXT=unbekannt
    while [ -e "$PRUEF_OFFEN" ]; do PRUEF_OFFEN+=x; done      # nie die einer früheren Prüfung nehmen, sie würde mit dieser aufgehoben
    if ! ablegen "$PRUEF_OFFEN" "$(date '+%F %H:%M')"; then rm -f "$PRUEF_OFFEN"; PRUEF_OFFEN=""; art=""; fi
  fi
  if [ -z "$art" ]; then      # Was sich nicht merken lässt, wäre beim nächsten Lauf vergessen
    exec 5>&-; PRUEF_GRUND="$(txt 'Restwell könnte sich das Ergebnis nicht merken. Meist ist die Systemplatte voll, schaffe dort bitte Platz.')"; return 2
  fi
  if [ "$BASH_SUBSHELL" -gt 0 ]; then trap pruefung_ende EXIT; trap 'exit 130' INT TERM; fi      # dort gilt das trap von oben nicht
  archiv_pruefen_jetzt "$art" "$@"; rc=$?
  if [ "$rc" = 0 ]; then PRUEF_OFFEN=""; else pruefung_ende; fi
  exec 5>&-
  return "$rc"
}

archiv_pruefen_jetzt() {
  # "Beschädigt" nur, wenn restic das selbst sagt. Sperre, Passwort oder Verbindung sagen nichts über den Zustand.
  local rc marke ort z art="$1"; marke="$(schaden_marke)"; ort="$(archiv_ort)"; shift
  # Wer liest, lässt sich nicht beenden. So fehlt auch beim Herunterfahren nichts von dem, was restic noch gesagt hat
  { PRUEF_TEXT="$(restic check --retry-lock 10m "$@" 2>&1 | { trap '' INT TERM; while IFS= read -r z || [ -n "$z" ]; do printf '%s\n' "$z" >&4; printf '%s\n' "$z"; done; }; exit "${PIPESTATUS[0]}")"; rc=$?; } 4>&1
  if [ "$rc" = 0 ]; then
    rm -f "$ort/pruefung-offen.struktur."* ${PRUEF_OFFEN:+"$PRUEF_OFFEN"}
    if [[ "$art" == teil-* ]]; then rm -f "$ort/pruefung-offen.$art."*; z="${art#teil-}"; stichprobe_weiter "${z%-*}" "${z#*-}"; fi
    # Eine Stichprobe widerlegt keinen früheren Fund, das kann nur die Prüfung des ganzen Archivs
    if [[ " $* " == *" --read-data "* ]]; then rm -f "$marke" "$ort/pruefung-offen."*; fi
    return 0
  fi
  PRUEF_GRUND="$(printf '%s\n' "$PRUEF_TEXT" | sed -nE '/already locked by|^Fatal/p' | sed -n 1p | cut -c1-300)"; PRUEF_GRUND="${PRUEF_GRUND:-restic: $rc}"
  if schaden_gemeldet; then
    # Ob es am Archiv liegt, ist in diesen beiden Fällen offen. Die Sperre gegen das Löschen bleibt dann (pruefung_ende). Reißt mittendrin die Verbindung ab oder verschwindet die Platte, zählt restic das auch als Fehler im Archiv
    if ! restic cat config --no-lock >/dev/null 2>&1; then PRUEF_GRUND="$(txt 'Die Verbindung zum Archiv ist abgebrochen.')"; return 2; fi
    if [[ "$RESTIC_REPOSITORY" != /* ]] && ! [[ "${PRUEF_TEXT,,}" =~ does\ not\ match|invalid\ data|ciphertext\ verification|does\ not\ exist|not\ found|missing ]]; then return 2; fi
    if [ -n "$PRUEF_OFFEN" ]; then      # sonst ist der Schaden schon vermerkt
      # Umbenennen braucht keinen freien Platz. Ginge nicht einmal das, bliebe die Sperre von oben liegen
      if ! { mv "$PRUEF_OFFEN" "$marke" && sync "$ort"; } 2>/dev/null; then MERKEN_KAPUTT=1; fi
      PRUEF_OFFEN=""
      # Sicherungsläufe melden den Schaden selbst als Fehler. Bericht und Prüfung von Hand tun das nicht, deshalb hier, je Schaden einmal
      if [ -z "$FERN" ]; then schaden_melden; fi
    fi
    return 1
  fi
  return 2
}

archiv_bereit() {   # legt das Archiv beim ersten Mal an
  local neu="" rc
  [ -r "$PASSWORTDATEI" ] || abbruch "$(txt 'Passwortdatei fehlt, bitte install.sh ausführen.')"
  if [ ! -f "$RESTIC_REPOSITORY/config" ]; then
    if [ -d "$RESTIC_REPOSITORY" ] && [ -n "$(ls -A "$RESTIC_REPOSITORY")" ]; then
      abbruch "$(txt '%s ist nicht leer, aber kein restic-Archiv.' "$RESTIC_REPOSITORY")"
    fi
    log "$(txt 'Lege neues Archiv an: %s' "$RESTIC_REPOSITORY")"
    restic init || abbruch "$(txt 'Archiv konnte nicht angelegt werden.')"
    neu=neu
  fi
  archiv_erkennen "$neu"; rc=$?
  if [ "$rc" = 2 ]; then platz_fehlt; fi
  if [ "$rc" = 3 ]; then abbruch "$(txt 'Ein Auftrag läuft noch, der vor dem letzten Update von Restwell begonnen hat. Danach geht es wieder.')"; fi
  [ "$rc" = 0 ] || { cat "$TMP/fehler" >&2; abbruch "$(txt 'Archiv lässt sich nicht öffnen (Passwort?).')"; }
  sperren_weg
  bestaetigen
}

sichern() {   # sichern NAME [restic-Optionen und Pfade]
  # Welcher Stand der neue ist, sagt restic. Der zeitlich neueste muss es nicht sein, zum Beispiel nach einer Korrektur der Uhr.
  local name="$1" rc tag=(--tag "${TAG:-$1}") liste=0 halb="" knapp=""; shift
  # restic merkt sich zu jedem Stand die Ausschlüsse. Dieser trifft keine Datei, er nennt nur den Lauf. Ein Tag ginge nicht: Aufgeräumt wird nach Tags getrennt
  tag+=(--exclude "/restwell-lauf-$LAUF")
  if [ -z "${TAG:-}" ]; then tag+=(--tag unbestaetigt); fi
  if [ -z "${TAG:-}" ] && [ -n "$VORSICHERUNG" ]; then tag+=(--tag vor-zurueckdrehen); fi      # diese Stände löscht aufraeumen nie
  # Vielleicht sind Einstellungen nur halb ausgetauscht. Der Grund steht gleich beim Anlegen im Stand, denn in der Cloud wird keiner nachträglich verändert
  if { zurueck_offen && [[ "$name" =~ ^(home|cloud|system)$ ]]; } || { [ "$name" = system ] && [ -e "${SYSTEMTEIL:-}/unvollstaendig" ]; }; then      # Beim Systemteil zählt auch, was beim Einsammeln galt
    halb=1; tag+=(--tag zurueckdrehen-unfertig)
  fi
  log "$(txt 'Sichere %s ...' "$name")"
  phase "$(txt 'Sichere %s' "$name")"
  while :; do
  NEU_STAND=""; : > "$TMP/neuer-stand"
  # Fällt die Anzeige aus, läuft die Sicherung trotzdem weiter.
  RESTIC_PROGRESS_FPS=1 restic backup --json "${tag[@]}" --retry-lock 10m "$@" 2>&1 \
    | { { [ -n "$FORT" ] && [ -r "$FORTSCHRITT" ] && FORTSCHRITT_STAND="$TMP/neuer-stand" python3 "$FORTSCHRITT" "$FORT" "$ZIELNAME" "$name" "$$"; } \
      || grep -v '"message_type":"status"' | tee -a "$TMP/neuer-stand" | grep -v '"message_type":"summary"'; } \
    | tee "$TMP/restic-sagt"      # ins Protokoll, und für den Grund, falls es scheitert
  rc=${PIPESTATUS[0]}
  NEU_STAND="$(grep -ohE '"snapshot_id": ?"[0-9a-f]{64}"' "$TMP/neuer-stand" | tail -n 1 | cut -d'"' -f4)"
  # Ab restic 0.20 scheitert an einem einzigen beschädigten Eintrag schon die Suche nach dem vorigen Stand. Dann noch einmal ohne ihn:
  # restic liest alle Dateien neu ein, gespeichert wird trotzdem nur, was fehlt.
  [ "$rc" = 1 ] && [ -z "$NEU_STAND" ] && [[ " $* " != *" --force "* && " $* " != *" --parent "* ]] || break
  staende_lesen --no-lock >/dev/null || liste=$?
  [ "$liste" = 2 ] || break
  hinweis "$(txt '⚠️ %s: Im Archiv ist ein Eintrag beschädigt. Gesichert wird trotzdem, es dauert aber länger. Bitte das ganze Archiv prüfen' "$name")"
  set -- --force "$@"
  done
  if [ -z "${TAG:-}" ] && [ -n "$NEU_STAND" ]; then      # Was seit dem Vergleichsstand dazukam, gehört zum offenen Vergleich
    merk_allein merk_dazu "$(archiv_ort)/vergleich-offen-$name" "$NEU_STAND" vorhanden
  fi
  listen_vermerken "$name"
  case $rc in
    0) if [ -n "${TAG:-}" ]; then :
      elif [ -n "$halb" ]; then
        HINWEISE+=("$(txt '%s: Ein Austausch von Einstellungen wurde nicht richtig fertig. Der neue Stand gilt deshalb als unvollständig' "$name")")
        UNVOLL+=" $name "; unvollstaendig "$name"
      elif [ "$LUECKE" = "$name" ]; then UNVOLL+=" $name "; unvollstaendig "$name"
      else
        bestaetigen "$name"
        if [ -n "$VORSICHERUNG" ] && [[ "$UNVOLL" != *" $name "* ]]; then echo "$name $NEU_STAND" >> "$TMP/gesichert"; fi
      fi ;;
    3) HINWEISE+=("$(txt '%s: Stand ist unvollständig, einzelne Dateien waren nicht lesbar oder verschwanden währenddessen' "$name")")
      if [ -z "${TAG:-}" ]; then UNVOLL+=" $name "; unvollstaendig "$name"; fi ;;
    *) knapp="$(grep -iE 'no space left on device|disk quota exceeded|not enough space' "$TMP/restic-sagt" 2>/dev/null)"
      if [[ "${knapp,,}" == *quota* ]]; then
        FEHLER+=("$(txt '%s: Die Grenze ist erreicht, wie viel Speicher hier belegt werden darf (Quota), am Ort des Archivs oder auf der Systemplatte. Der neue Sicherungsstand ist nicht fertig geworden, die früheren sind unverändert da. Schaffe dort Platz, oder lass die Grenze erhöhen' "$name")")
      elif [[ "$RESTIC_REPOSITORY" == /* ]] && [[ "$knapp" == *"$RESTIC_REPOSITORY/"* ]]; then      # Nur wenn restic den Ort nennt, steht er fest
        FEHLER+=("$(txt '%s: Auf der Platte mit dem Archiv ist kein Platz mehr frei. Der neue Sicherungsstand ist nicht fertig geworden, die früheren sind unverändert da. Schaffe dort Platz, oder nimm eine größere Platte' "$name")")
      elif [ -n "$knapp" ]; then
        FEHLER+=("$(txt '%s: Beim Sichern ging der Platz aus, am Ort des Archivs oder auf der Systemplatte. Der neue Sicherungsstand ist nicht fertig geworden, die früheren sind unverändert da. Schaffe dort Platz' "$name")")
      elif ziel_voll; then      # Der Platz ist knapp, gesagt hat restic aber etwas anderes oder nichts
        FEHLER+=("$(txt '%s: restic-Fehler %s. Den genauen Grund nennt das Protokoll. Vielleicht liegt es am Platz, auf der Platte mit dem Archiv ist nur noch wenig frei' "$name" "$rc")")
      else FEHLER+=("$(txt '%s: restic-Fehler %s' "$name" "$rc")"); fi ;;
  esac
}

ziel_voll() {   # Nur bei Platten. Scheitert restic daran, räumt es sein letztes Stück wieder weg, ganz auf null steht der freie Platz deshalb nicht
  local frei; [[ "$RESTIC_REPOSITORY" == /* ]] || return 1
  frei="$(df -k --output=avail "$RESTIC_REPOSITORY" 2>/dev/null | tail -n 1 | tr -dc 0-9)"
  [ -n "$frei" ] && [ "$frei" -lt 200000 ]
}

listen_vermerken() {   # Mit welchen Ausschlusslisten dieser Stand entstand. Nur so weiß das Zurückdrehen später, ob eine Datei fehlte oder ausgelassen war
  local o="$STATUS_DIR/listen" neu=""
  if [ -n "${TAG:-}" ] || [ -z "$NEU_STAND" ] || [ -z "${AUSSCHLUSS:-}" ] || [[ "$1" =~ ^(system|container|ausnahmen)$ ]]; then return 0; fi
  # Ein eigener Name: Sicherungen auf die Platte und in die Cloud laufen auch gleichzeitig
  { mkdir -p "$o" && neu="$(mktemp "$o/neu.XXXXXX")" && python3 -I "$LIB/zurueckdrehen.py" listen-merken "$AUSSCHLUSS" "$TMP/container" > "$neu" && mv "$neu" "$o/$NEU_STAND" \
    && find "$o" -type f -mtime +1100 -delete; } 2>/dev/null \
    || log "$(txt '%s: Die benutzten Ausschlusslisten ließen sich nicht vermerken. Gesichert ist trotzdem alles, beim Zurückdrehen von Einstellungen fragt Restwell dann öfter nach.' "$1")"
}

zurueck_offen() {   # Ist ein Austausch von Einstellungen begonnen und nicht abgeschlossen, muss er repariert werden, oder ist das unklar? Die Dateien schreibt zurueckdrehen.py
  [ -e "$ZURUECK_ABLAGE/unfertig" ] || [ -e "$ZURUECK_ABLAGE/reparatur" ] || [ -e "$ZURUECK_ABLAGE/unklar" ] || [ -e "$ZURUECK_FRUEHER" ]
}

unvollstaendig() {   # Zusätzliches Tag. Aufgeräumt wird nach Tags getrennt, so verdrängt der Stand keinen vollständigen.
  if in_der_cloud && [ ${#CLOUD_BEHALTEN[@]} -eq 0 ]; then return 0; fi     # bleibt dort einfach unbestätigt
  if [ -z "$NEU_STAND" ] || ! tag_aendern "$NEU_STAND" unbestaetigt unvollstaendig; then
    UNMARKIERT=1; log "$(txt '%s: Der unvollständige Stand ließ sich nicht kennzeichnen.' "$1")"
  fi
}

tag_aendern() {   # tag_aendern KENNUNG WEG [DAZU]: restic endet auch dann mit 0, wenn es nichts ändern konnte. Deshalb im Archiv nachsehen.
  # Ab 0.20 meldet es umgekehrt einen Fehler, wenn der Stand nach einem Ausfall schon geändert ist und eine neue Kennung hat. Es zählt nur,
  # was im Archiv steht.
  local da rc=0
  restic tag --quiet --retry-lock 10m --remove "$2" ${3:+--add "$3"} "$1" >/dev/null || true
  da="$(staende_lesen --retry-lock 10m)" || rc=$?
  [ "$rc" != 1 ] || return 1
  python3 -Ic 'import json,sys
was, weg, dazu, ganz = sys.argv[1:]
t = [s.get("tags") or [] for s in json.load(sys.stdin) or [] if was in (s["id"], s.get("original"))]
gut = any(weg not in x and (not dazu or dazu in x) for x in t)
sys.exit(0 if gut or not t and not dazu and ganz == "0" else 1)' "$1" "$2" "${3:-}" "$rc" < <(printf '%s\n' "$da")      # gar nicht mehr da: von Hand gelöscht, erledigt
}

# Jeder neue Stand ist zuerst "unbestaetigt". Erst der Vermerk danach macht ihn vollständig. Fällt der Rechner
# dazwischen aus, hält ihn so auch ein neuer Rechner nicht für vollständig. Ältere Stände ohne das Tag gelten wie bisher.
bestaetigen() {   # bestaetigen [NAME]: ohne NAME nur nachholen, was beim letzten Mal nicht mehr ging
  local id offen; offen="$(archiv_ort)/unbestaetigt"
  if [ -n "${1:-}" ]; then
    # Ohne Kennung nicht raten: Der Stand bleibt unbestätigt, der nächste vollständige löst ihn ab
    if [ -z "$NEU_STAND" ]; then
      UNMARKIERT=1; UNVOLL+=" $1 "; hinweis "$(txt '⚠️ %s: restic hat die Kennung des neuen Standes nicht genannt. Er gilt deshalb als unvollständig' "$1")"
    elif ! merk_allein merk_dazu "$offen" "$NEU_STAND"; then UNVOLL+=" $1 "; return 0; fi
  fi
  if [ -s "$offen" ]; then phase "$(txt 'Vermerke im Archiv, welche Sicherungsstände vollständig sind')"; fi
  while [ -s "$offen" ]; do
    id="$(cat "$offen" 2>/dev/null)" || { merken_kaputt; return 0; }      # nicht zu lesen heißt nicht erledigt
    id="${id%%$'\n'*}"
    if [[ "$id" =~ ^[0-9a-f]{64}$ ]]; then      # sonst Rest einer beschädigten Merkdatei
      if ! in_der_cloud || [ ${#CLOUD_BEHALTEN[@]} -gt 0 ]; then tag_aendern "$id" unbestaetigt
      else   # Hier wird nie etwas ersetzt. Deshalb ein winziger Stand daneben, der den anderen nennt.
        printf 'Der Stand %s ist vollständig.\n' "$id" | restic backup --quiet --retry-lock 10m --tag "vollstaendig-$id" \
          --stdin --stdin-filename vollstaendig.txt >/dev/null
      fi || { hinweis "$(txt '⚠️ Der neue Stand ließ sich noch nicht als vollständig bestätigen. Das holt der nächste Lauf nach.')"; return 0; }
    fi
    merk_allein merk_weg "$offen" "$id" || return 0
  done
}

in_der_cloud() { [ -n "${CLOUD_ARCHIV:-}" ] && [ "${RESTIC_REPOSITORY:-}" = "$CLOUD_ARCHIV" ]; }

letzter_stand() {   # Kennung des neuesten Standes einer Quelle, leer falls keiner da ist. Rückgabe wie staende_lesen
  # Ein Archiv kann mehreren Rechnern gehören: eigene Stände gehen vor. Auf Platten zählen sonst auch fremde,
  # damit nach dem Umbenennen des Rechners weiter verglichen wird. In der Cloud zählen nur eigene.
  local nur=""; if in_der_cloud; then nur=1; fi
  staende_lesen --retry-lock 10m --tag "$1" --latest 1 \
    | python3 -c 'import json,sys
d=json.load(sys.stdin) or []
eigene=[x for x in d if x.get("hostname")==sys.argv[1]]
d=eigene if eigene or sys.argv[2] else d
print(max(d,key=lambda x:x["time"])["id"] if d else "")' "$(uname -n)" "$nur" 2>/dev/null
}

alarm_ausloesen() {
  # Rückgabe 1: Der Alarm ließ sich nicht speichern. Gemeldet wird er trotzdem, der Vergleich bleibt aber offen.
  local rc=0
  { printf '%s\n%s\n\n' "$(date '+%F %T')" "$1" >> "$ALARM" && sync "$ALARM"; } 2>/dev/null || { rc=1; MERKEN_KAPUTT=1; }
  if [ -n "${EXTERN_NAME:-}" ]; then   # hier wird erst nach dem Sichern verglichen: Der neue Stand ist also schon da
    melden fehler "$(txt 'AUFFÄLLIGE ÄNDERUNGEN beim Sichern auf "%s". Der neue Stand liegt schon dort, die älteren bleiben erhalten, solange der Alarm offen ist. Bitte prüfen, bevor du eine weitere externe Platte ansteckst:' "$EXTERN_NAME")"$'\n'"$1"$'\n'"$(txt 'Erklärbar? Dann in Restwell unter „Übersicht“ auf „Ansehen“ klicken und den Alarm aufheben.')" \
      "$(txt 'ALARM: Auffällige Änderungen an deinen Dateien. Keine weitere externe Platte anstecken! Einzelheiten am Rechner: sicherung.sh alarm')"
    return "$rc"
  fi
  melden fehler "$(txt 'AUFFÄLLIGE ÄNDERUNGEN, bitte prüfen, bevor du die externe Platte ansteckst:')"$'\n'"$1"$'\n'"$(txt 'Erklärbar? Dann in Restwell unter „Übersicht“ auf „Ansehen“ klicken und den Alarm aufheben.')" \
    "$(txt 'ALARM: Auffällige Änderungen an deinen Dateien. Externe Platte nicht anstecken! Einzelheiten am Rechner: sicherung.sh alarm')"
  return "$rc"
}

# Offene Vergleiche stehen in vergleich-offen-ARCHIV-QUELLE: zuerst der Stand, mit dem zu vergleichen ist (oder "unbekannt"), danach alle, die
# seitdem dazukamen. Die Datei entsteht vor der Sicherung. Weg darf sie nur nach einem gelungenen Vergleich, nach einer Entwarnung, oder
# wenn das vollständig gelesene Archiv keinen anderen Stand dieser Quelle enthält. Restwell selbst löscht bis dahin nichts.
vergleichen() {   # vergleichen NAME ALTER_STAND [GRENZE [DATEI]]
  local name="$1" merk="$2" alt neu grenze="${3:-}" aus rc offen da
  offen="${4:-$(archiv_ort)/vergleich-offen-$1}"
  if [ -e "$offen" ]; then merk="$(cat "$offen" 2>/dev/null)" || { unverglichen "$name"; return 0; }; elif [ -z "$merk" ]; then return 0; fi
  if [ -z "$NEU_STAND" ] && [ -z "${NACHHOLEN:-}" ]; then unverglichen "$name"; return 0; fi
  phase "$(txt 'Vergleiche mit der vorigen Sicherung: %s' "$name")"
  if ! da="$(staende_lesen --retry-lock 10m)" || ! da="$(printf '%s\n' "$da" | vergleichspaar "$merk" "$name")"; then unverglichen "$name"; return 0; fi
  { read -r alt; read -r neu; } <<< "$da"
  if [ -z "$alt" ] || [ "$alt" = "$neu" ]; then merk_allein merk_erledigt "$offen" "$merk"; return 0; fi      # kein früherer Stand da, oder seitdem kam nichts dazu
  if [ -z "$grenze" ]; then quelle_lesen "$name"; grenze="$Q_GRENZE"; fi
  aus="$(restic diff --retry-lock 10m --json "$alt" "$neu" 2>/dev/null \
    | python3 "$AUFFAELLIG" "$name" "${grenze:-2000}" "${GRENZE_KAPUTT:-20}")"
  rc=$?
  log "$aus"
  case $rc in
    0) VERGLICHEN+=("$name"); merk_allein merk_erledigt "$offen" "$merk" ;;
    10) VERGLICHEN+=("$name"); if alarm_ausloesen "$aus"; then merk_allein merk_erledigt "$offen" "$merk"; fi ;;      # erst wenn der Alarm sicher gespeichert ist
    *) unverglichen "$name" ;;
  esac
}

vergleichspaar() {   # vergleichspaar MERKTEXT NAME: liest Stände als JSON, gibt den alten und den neuen Stand aus. Rückgabe 1: nicht feststellbar
  # "restic tag" gibt einem Stand eine neue Kennung, die erste steht dann unter "original".
  # Ist der alte unbekannt oder gelöscht: der neueste andere, der nicht zu den seitdem dazugekommenen gehört. Unbestätigte nur, wenn es
  # sonst keinen gibt, denn sie können von einem abgestürzten Lauf danach stammen.
  local nur=""; if in_der_cloud; then nur=1; fi
  python3 -Ic 'import datetime,json,re,sys
merk, name, jetzt, rechner, nur = sys.argv[1:]
alle = json.load(sys.stdin) or []
zeilen = merk.split("\n")
ist = lambda z: re.fullmatch("[0-9a-f]{64}", z)
basis, seit = zeilen[0], [z for z in zeilen[1:] + [jetzt] if ist(z)]
finde = lambda k: next((s for s in alle if s["id"] == k), None) or next((s for s in alle if s.get("original") == k), None)
def zeit(s):
    t = re.sub(r"\.\d+", "", s["time"]).replace("Z", "+00:00")
    bruch = re.search(r"\.(\d+)", s["time"])
    return datetime.datetime.fromisoformat(t).timestamp(), (bruch[1] if bruch else "").ljust(9, "0")
hier = [s for s in alle if name in (s.get("tags") or [])]
eigene = [s for s in hier if s.get("hostname") == rechner]
hier = sorted(eigene if eigene or nur else hier, key=zeit)
if jetzt:
    neu = finde(jetzt)
else:
    neu = next((s for s in map(finde, reversed(seit)) if s), None) or (hier[-1] if hier else None)
if not neu:
    sys.exit(1 if jetzt else 0)
alt = finde(basis) if ist(basis) else None
if not alt:
    dort = {t[13:] for s in alle for t in s.get("tags") or [] if t.startswith("vollstaendig-")}
    rest = [s for s in hier if s is not neu and s["id"] not in seit and s.get("original") not in seit]
    fest = [s for s in rest if "unbestaetigt" not in s["tags"] or s["id"] in dort]
    alt = fest[-1] if fest else rest[0] if rest else None
print(alt["id"] if alt else "", neu["id"], sep="\n")' "$1" "$2" "$NEU_STAND" "$(uname -n)" "$nur" 2>/dev/null
}

vergleich_merken() { merk_allein vergleich_merken_jetzt "$@"; }
vergleich_merken_jetzt() {   # vergleich_merken NAME ALTER_STAND: vor der Sicherung, damit auch ein Ausfall danach den Vergleich nicht verschluckt
  local offen; offen="$(archiv_ort)/vergleich-offen-$1"
  # Ein älterer, noch offener Vergleich geht vor. Rückgabe 1: nicht vorgemerkt, dann darf es keinen neuen Stand geben, sonst wüsste später niemand vom Vergleich
  if [ -n "$2" ] && [ ! -e "$offen" ]; then ablegen "$offen" "$2"; fi
}

vergleiche_nachholen() {   # für Quellen, die diesmal nicht an der Reihe waren oder gar nicht mehr gesichert werden
  local f NEU_STAND="" NACHHOLEN=1
  if in_der_cloud || [ -n "$UNVERGLICHEN" ] || [ -e "$ALARM" ]; then return 0; fi
  for f in "$(archiv_ort)/vergleich-offen-"*; do
    if [ -e "$f" ]; then vergleichen "${f##*-}" "" "" "$f"; fi
  done
}

unverglichen() {
  UNVERGLICHEN=1
  hinweis "$(txt '⚠️ %s: Der Vergleich mit dem vorigen Stand (Trojaner-Alarm) war nicht möglich. Er wird beim nächsten Mal nachgeholt, bis dahin bleiben alte Stände stehen' "$1")"
}

koeder_erfassen() {   # koeder_erfassen [DATEI...]: Prüfsummen merken, ohne Angabe von allen neu. Angelegt werden die Köder von sicherung.sh, nicht hier.
  # Mit Angabe kommen nur diese dazu. Die vorhandenen Prüfsummen bleiben, wie sie sind, sonst wäre ein veränderter Köder damit gutgeheißen
  local k neu dazu=("$@")      # eigene Zwischendatei, Cloud und Platten laufen gleichzeitig
  if neu="$(mktemp "$KOEDER_SUMMEN.XXXXXX" 2>/dev/null)"; then
    if [ ${#dazu[@]} -gt 0 ] && ! cat "$KOEDER_SUMMEN" > "$neu"; then rm -f "$neu"; neu=""; dazu=(); set --; fi
    if [ $# = 0 ] && [ -n "$neu" ]; then dazu=("${KOEDER[@]}"); fi
    for k in "${dazu[@]}"; do
      if [ ! -f "$k" ]; then log "$(txt 'Köder fehlt noch: %s' "$k")"
      elif ! sha256sum "$k" >> "$neu"; then rm -f "$neu"; neu=""; break; fi      # Eine halbe Liste bliebe für immer so, und die übrigen Köder wären unbewacht
    done
    if [ -n "$neu" ] && sync "$neu" && mv "$neu" "$KOEDER_SUMMEN"; then return 0; fi
    if [ -n "$neu" ]; then rm -f "$neu"; fi
  fi
  hinweis "$(txt '⚠️ Restwell konnte sich die Köderdateien nicht merken, mit denen es Trojaner bemerkt. Bis das klappt, fehlt dieser Teil des Schutzes. Ist die Systemplatte voll? Die nächste Sicherung versucht es wieder')"
}

koeder_ergaenzen() {   # Köder, die es beim ersten Erfassen noch nicht gab oder die erst später eingetragen wurden, überwachte sonst nie jemand
  local k liste z fehlt=() da=()
  liste="$(cat "$KOEDER_SUMMEN")" || return 0
  while IFS= read -r z; do da+=("${z#*  }"); done < <(printf '%s\n' "$liste")
  for k in "${KOEDER[@]}"; do
    if [ -f "$k" ] && z="$(sha256sum "$k" 2>/dev/null)" && ! printf '%s\n' "${da[@]}" | grep -xF -- "${z#*  }" > /dev/null; then fehlt+=("$k"); fi
  done
  if [ ${#fehlt[@]} -gt 0 ]; then koeder_erfassen "${fehlt[@]}"; fi
}

koeder_pruefen() {
  local aus
  [ ${#KOEDER[@]} -gt 0 ] || return 0
  if [ ! -s "$KOEDER_SUMMEN" ]; then koeder_erfassen; return 0; fi
  aus="$(LC_ALL=C sha256sum --check --quiet "$KOEDER_SUMMEN" 2>/dev/null)" && { koeder_ergaenzen; return 0; }
  alarm_ausloesen "$(txt 'Köderdatei verändert oder verschwunden:')"$'\n'"$aus"
}

fremde_mounts() {   # FUSE-Ordner anderer Benutzer sperrt der Kernel für alle, sogar für root. Auslassen.
  findmnt -rno TARGET,FSTYPE | python3 -Ic 'import codecs,os,re,sys
for z in sys.stdin:
    ort, _, art = z.rstrip("\n").rpartition(" ")
    ort = codecs.escape_decode(ort.encode())[0].decode("utf-8", "replace")
    if art.startswith("fuse"):
        try:
            os.stat(ort)
        except OSError:
            print(re.sub(r"([\\*?\[\]$])", lambda m: "$$" if m[1] == "$" else "\\" + m[1], ort))' > "$TMP/fuse"
}

zwischenstaende() {   # zwischenstaende NAME GRENZE LISTE SICHERN [Optionen und Pfade]
  # Vor großen Läufen: alle paar GB ein Stand mit dem Tag NAME-teil. Bricht der Lauf ab, kommt man damit an alles bis
  # dahin heran. Ein eigenes Tag, damit Vergleich, Aufbewahrung und "neuester Stand" ihn nie für vollständig halten.
  # Rückgabe 1 nur, wenn die Sicherung selbst scheitert. Klappt das Planen nicht, geht es ohne weiter.
  local name="$1" grenze="$2" liste="$3" befehl="$4" d="$TMP/zwischen-$1" seit=0 beginn offen f alle hinweise=("${HINWEISE[@]}"); shift 4
  local merk="$STATUS_DIR/zwischen-$ZIELNAME-$name"
  unset FORTSCHRITT_TEIL
  rm -rf "$d"; mkdir "$d" || return 0
  f="$(letzter_stand "$name")" || return 0
  if [ -n "$f" ]; then
    seit="$(restic snapshots --json --no-lock "$f" 2>/dev/null | python3 -Ic 'import datetime,json,re,sys
t = re.sub(r"\.\d+", "", json.load(sys.stdin)[0]["time"]).replace("Z", "+00:00")      # so kann es auch Python vor 3.11
print(datetime.datetime.fromisoformat(t).timestamp())' 2>/dev/null)" || return 0
  fi
  if alle="$(letzter_stand "$name-teil")" && [ -z "$alle" ]; then rm -f "$merk"; fi
  phase "$(txt 'Prüfe, wie viel neu ist: %s' "$name")"
  python3 -I "$LIB/etappen.py" --neu "$liste" "${AUSSCHLUSS:-$KONF_DIR/ausschluss.txt}" "$seit" "$merk" "$d" "$grenze" || return 0
  alle="$(find "$d" -name '???' | wc -l)"
  [ "$alle" -gt 0 ] || return 0
  log "$(txt '%s: viel Neues, Zwischenstände unterwegs: %s' "$name" "$alle")"
  for f in "$d"/???; do
    beginn="$(date +%s)"
    FORTSCHRITT_TEIL="$(txt 'Teil %s von %s' "$((10#${f##*/}))" "$((alle + 1))")"; export FORTSCHRITT_TEIL
    TAG="$name-teil" "$befehl" "$name" --exclude-file "$f" "$@"
    HINWEISE=("${hinweise[@]}")
    [ ${#FEHLER[@]} -eq 0 ] || { unset FORTSCHRITT_TEIL; return 1; }
    if offen="$(cat "$f.json")"; then printf '{"zeit": %s, "offen": %s}\n' "$beginn" "$offen" > "$merk.neu" && mv "$merk.neu" "$merk"; fi
    if [ "$ZIELNAME" = cloud ]; then touch "$STATUS_DIR/cloud-voran"; fi
  done
  FORTSCHRITT_TEIL="$(txt 'Teil %s von %s' "$((alle + 1))" "$((alle + 1))")"; export FORTSCHRITT_TEIL
}

zwischenstaende_weg() { mit_pruefsperre zwischenstaende_weg_jetzt "$@"; }

zwischenstaende_weg_jetzt() {   # zwischenstaende_weg NAME [gelesen]: Der vollständige Stand enthält alles. Entfernt werden nur Einträge, Daten löscht das keine.
  # Blieb der neue Stand unvollständig, können in den Zwischenständen Dateien stecken, die ihm fehlen. Dann bleiben sie. gelesen: LOESCH_LISTE ist schon da
  local ids
  if [[ "$UNVOLL" == *" $1 "* ]] || ! loeschen_erlaubt; then return 0; fi
  if [ -z "${2:-}" ]; then loeschliste --no-lock || return 0; fi
  mapfile -t ids < <(python3 -Ic 'import json,sys
print(*[s["id"] for s in json.load(sys.stdin) or [] if s.get("hostname") == sys.argv[1] and sys.argv[2] in (s.get("tags") or [])], sep="\n")' "$(uname -n)" "$1-teil" \
    2>/dev/null < <(printf '%s\n' "$LOESCH_LISTE") | grep .)
  if [ ${#ids[@]} -gt 0 ]; then phase "$(txt 'Entferne Zwischenstände: %s' "${#ids[@]}")"; restic forget --quiet --retry-lock 1m "${ids[@]}" || log "$(txt 'Zwischenstände bleiben vorerst stehen.')"; fi
}

eigenes_archiv() {   # Der Ort des eigenen Archivs, in der Form einer Quelle. Es wird nie mitgesichert, und das ist keine Lücke, die jemand schließen müsste
  # Über dem Archivordner liegt eine Abdeckung (helfer.sh), deshalb sieht er wie ein eigenes Laufwerk aus. Enthält das ganze Laufwerk nur das Archiv, gilt es als Ganzes
  local z; [ "$I_ART" = ort ] || return 0
  echo "archiv|$I_ORT/$ARCHIV_NAME||1|auto"
  if z="$(ls -A "$I_ORT" 2>/dev/null)" && [ -z "$(grep -vxF -e "$ARCHIV_NAME" -e lost+found -e 'System Volume Information' -e '$RECYCLE.BIN' <<< "$z")" ]; then echo "archiv|$I_ORT||1|auto"; fi
}

ausgelassen_nennen() {   # ausgelassen_nennen NAME: Eigene Laufwerke und abgetrennte Bereiche (Btrfs-Unterlaufwerke) in einer Quelle lässt restic wegen
  # --one-file-system aus. Das ist gewollt, sonst käme jede angesteckte Platte mit. Der Benutzer muss es aber wissen
  # Was für dieses Ziel nicht ausgewählt ist, steht im Vermerk, auch wenn es für ein anderes eine eigene Quelle ist. Gemeldet wird in der Übersicht, im
  # Wochenbericht und bei jeder Sicherung nur, was nirgends eine Quelle ist. Was der Benutzer abgewählt hat, zeigt ihm „Was wird gesichert?“ als leeres Kästchen
  local ziel=taeglich merk orte e hier=()
  if [ -n "${EXTERN_NAME:-}" ]; then ziel="extern-$EXTERN_NAME"; fi
  merk="$STATUS_DIR/ausgelassen-$ziel-$1"
  [ -e "$TMP/zwischen-$1/anders" ] || return 0      # diesmal nicht nachgesehen
  for e in "${QUELLEN[@]}"; do if [[ " ${EXTERN_QUELLEN:-$I_QUELLEN} " == *" ${e%%|*} "* ]]; then hier+=("$e"); fi; done
  mapfile -t -O "${#hier[@]}" hier < <(eigenes_archiv)
  if ! findmnt -rno TARGET,FSTYPE | python3 -I "$LIB/etappen.py" --anders "$TMP/zwischen-$1/anders" "${hier[@]}" > "$merk.neu"; then rm -f "$merk.neu"; return 0; fi
  if [ -s "$merk.neu" ]; then mv "$merk.neu" "$merk"; else rm -f "$merk.neu" "$merk"; return 0; fi
  orte="$(ausgelassen_orte "$merk")"
  if [ -n "$orte" ]; then hinweis "$(ausgelassen_text "$orte")"; fi
}

ausgelassen_orte() {   # ausgelassen_orte DATEI...: Orte, die nirgends eine Quelle sind
  local z e ist orte=()
  while IFS= read -r z; do
    ist=""; for e in "${QUELLEN[@]}"; do e="${e#*|}"; if [ "${e%%|*}" = "$z" ]; then ist=quelle; fi; done
    if [ "$I_ART" = ort ] && [ "$z" = "$I_ORT/$ARCHIV_NAME" ]; then ist=archiv; fi      # aus einem Vermerk von vor dem Update
    if [ -z "$ist" ]; then orte+=("$z"); fi
  done < <(cat "$@" 2>/dev/null | sort -u)
  [ ${#orte[@]} -gt 0 ] || return 0
  z="$(printf '%s, ' "${orte[@]}")"; echo "${z%, }"
}

ausgelassen_dateien() {   # ausgelassen_dateien ZIEL QUELLE...: die Vermerke zu den Quellen, die dort jetzt ausgewählt sind
  local q; for q in "${@:2}"; do if [ -e "$STATUS_DIR/ausgelassen-$1-$q" ]; then echo "$STATUS_DIR/ausgelassen-$1-$q"; fi; done
}

ausgelassen_bericht() {
  local e z orte=() da=()
  if [ -n "$I_NAME" ]; then read -ra da <<< "$I_QUELLEN"; mapfile -t da < <(ausgelassen_dateien taeglich "${da[@]}"); orte+=("${da[@]}"); fi
  for e in "${EXTERNE[@]}"; do read -ra da <<< "${e##*|}"; mapfile -t da < <(ausgelassen_dateien "extern-${e%%|*}" "${da[@]}"); orte+=("${da[@]}"); done
  z="$(ausgelassen_orte "${orte[@]}" < /dev/null)"
  if [ -n "$z" ]; then echo; ausgelassen_text "$z"; echo; fi
}

ausgelassen_text() {
  txt 'ℹ️ Nicht mitgesichert: %s. Das ist ein eigenes Laufwerk oder ein abgetrennter Bereich (Btrfs-Unterlaufwerk), und so etwas sichert Restwell nur, wenn du es auswählst. Soll es mit, klicke in Restwell bei deiner Platte unter „Mehr“ auf „Was wird gesichert? ...“ und dort auf „Eigenen Ordner hinzufügen ...“ (im Terminal: sicherung.sh ordner-neu NAME PFAD, danach sicherung.sh platte-quellen). Soll es nicht mit, trage es in den Einstellungen in die Liste ein, was nicht gesichert wird. Dann verschwindet dieser Hinweis' "$1"
}

orte_nennen() {   # orte_nennen DATEI: die ersten fünf Zeilen als Aufzählung
  local z n; n="$(wc -l < "$1")"
  z="$(head -n 5 "$1" | sed 's/$/, /' | tr -d '\n')"; z="${z%, }"
  if [ "$n" -gt 5 ]; then z+="$(txt ' und %s weitere' "$((n - 5))")"; fi
  echo "$z"
}

zu_gross_nennen() {   # Was sammeln.sh ausließ und der Benutzer auch nicht selbst eingetragen hat
  local z orte=() n=0
  while IFS= read -r z; do
    if grep -qxF "$z" "$KONF_DIR/trotzdem-sichern.txt" 2>/dev/null; then continue; fi
    n=$((n + 1)); if [ "$n" -le 5 ]; then orte+=("$z"); fi
  done < <(cat "$SYSTEMTEIL/zu-gross" 2>/dev/null)
  [ "$n" -gt 0 ] || return 0
  z="$(printf '%s, ' "${orte[@]}")"; z="${z%, }"; if [ "$n" -gt 5 ]; then z+="$(txt ' und %s weitere' "$((n - 5))")"; fi
  txt 'ℹ️ Nicht mitgesichert, weil sehr groß oder ein Sprach- oder Bildmodell: %s. Soll es mit, trage es in den Einstellungen bei den Dateien ein, die trotzdem gesichert werden (Datei /etc/sicherung/trotzdem-sichern.txt). Soll es nicht mit, trage es in /etc/sicherung/system-ausnahmen.txt ein. Dann verschwindet dieser Hinweis' "$z"
}

normal() {   # Quelle mit Ausschlussliste und ohne Container
  local name="$1" vorher fehler=${#FEHLER[@]} bisher=("${FEHLER[@]}"); shift
  local opt=(--one-file-system --exclude-caches --iexclude-file "${AUSSCHLUSS:-$KONF_DIR/ausschluss.txt}" --exclude-file "$TMP/container"
    --exclude-file "$TMP/fuse" "$@")
  vorher="$(letzter_stand "$name")" || vorher=unbekannt
  # Auf der externen Platte kann der letzte Stand Monate alt sein. Was schon beim
  # Lauf auf die interne Platte geprüft wurde, hier nicht noch einmal vergleichen.
  if [[ " $SCHON_GEPRUEFT " != *" $name "* ]]; then vergleich_merken "$name" "$vorher" || platz_fehlt; fi
  printf '%s\n' "${@: -1}" > "$TMP/wurzel"
  FEHLER=()      # Fehler einer anderen Quelle sollen diese nicht aufhalten
  if zwischenstaende "$name" "${ETAPPE_PLATTE:-21474836480}" "$TMP/wurzel" sichern "${opt[@]}"; then sichern "$name" "${opt[@]}"; fi
  unset FORTSCHRITT_TEIL
  ausgelassen_nennen "$name"
  if [ ${#FEHLER[@]} -eq 0 ]; then rm -f "$STATUS_DIR/zwischen-$ZIELNAME-$name"; ZWISCHEN_FERTIG+=("$name"); fi
  FEHLER=("${bisher[@]}" "${FEHLER[@]}")
  if [ ${#FEHLER[@]} -gt "$fehler" ]; then return; fi
  if [ -e "$(archiv_ort)/vergleich-offen-$name" ]; then vergleichen "$name" "$vorher"; fi
}

netz_mounts() {   # netz_mounts LISTE: eingehängte Netz- und Cloudordner (z. B. Google Drive über rclone), die
  # irgendwo unterhalb der Auswahl liegen, gehen nicht mit in die Cloud. Wer so einen Ordner
  # ausdrücklich in die Liste schreibt, bekommt ihn. Echte Laufwerke bleiben immer dabei.
  findmnt -rno TARGET,FSTYPE | python3 -Ic 'import codecs,re,sys
wahl = [z.rstrip("\n").rstrip("/") for z in open(sys.argv[1], encoding="utf-8", errors="surrogateescape") if z.strip()]
for z in sys.stdin:
    ort, _, art = z.rstrip("\n").rpartition(" ")
    ort = codecs.escape_decode(ort.encode())[0].decode("utf-8", "surrogateescape")
    if not re.fullmatch(r"fuse\..*|nfs.*|cifs|smb.*|9p|davfs.*|ceph.*|autofs", art):
        continue
    if any(ort.startswith(w + "/") for w in wahl) and not any((w + "/").startswith(ort + "/") for w in wahl):
        sys.stdout.buffer.write(re.sub(r"([\\*?\[\]$])", lambda m: "$$" if m[1] == "$" else "\\" + m[1], ort).encode("utf-8", "surrogateescape") + b"\n")' "$1"
}

quelle_sichern() {   # quelle_sichern NAME: eine eingetragene Quelle ins gewählte Archiv
  local opt=()
  if ! quelle_lesen "$1"; then FEHLER+=("$(txt 'Unbekannte Quelle "%s"' "$1")"); return; fi
  # Ein leerer Einhängepunkt sähe aus, als wäre alles gelöscht
  if [ -n "$Q_LAUFWERK" ] && ! mountpoint -q "$Q_LAUFWERK"; then FEHLER+=("$(txt '%s: %s ist nicht eingehängt' "$1" "$Q_LAUFWERK")"); return; fi
  if [ ! -d "$Q_PFAD" ]; then FEHLER+=("$(txt '%s: %s gibt es nicht' "$1" "$Q_PFAD")"); return; fi
  # exFAT hat keine dauerhaften Dateinummern. Ohne --ignore-inode würde nach jedem Einhängen alles neu gelesen.
  if [ "$Q_INODE" = nein ] || [[ "$(findmnt -no FSTYPE -T "$Q_PFAD")" =~ ^(exfat|vfat)$ ]]; then opt=(--ignore-inode); fi
  if [ "$I_ART" = ort ]; then opt+=(--exclude "$I_ORT/$ARCHIV_NAME"); fi
  normal "$1" "${opt[@]}" "$Q_PFAD"
}

systemteil() {   # systemteil BEFEHL: /etc, Paketlisten, Docker-Daten usw., gesammelt von sammeln.sh. BEFEHL ist sichern oder cloud_sichern
  if [ ! -e "$SYSTEMTEIL/stand" ]; then
    hinweis "$(txt '⚠️ In dieser Sicherung fehlen die Systemeinstellungen und die Liste deiner Programme, weil Restwell sie noch nie einsammeln konnte. Deine Dateien sind gesichert. Starte den Rechner neu, Restwell versucht es dann vor der nächsten Sicherung wieder. Bleibt das so, zeigt dieser Befehl im Terminal den Grund: journalctl -u sicherung-system')"
    UNVOLL+=" system "; return 0
  fi
  # Unveränderte Dateien bekommen bei jedem Einsammeln nur einen neuen Namen. Ohne --ignore-ctime läse restic sie jedes Mal ganz neu ein
  local z
  if system_festhalten; then
    z="$(zu_gross_nennen)"; if [ -n "$z" ]; then hinweis "$z"; fi
    if [ -s "$SYSTEMTEIL/luecken" ]; then
      LUECKE=system
      hinweis "$(txt '⚠️ Die gesicherten Systemeinstellungen sind unvollständig, weil sich das nicht richtig lesen ließ: %s. Der letzte vollständige Sicherungsstand bleibt erhalten. Brauchst du diese Dateien nicht, trage sie in /etc/sicherung/system-ausnahmen.txt ein. Steht dort Docker, starte es, dann holt die nächste nächtliche Sicherung das nach. Brauchst du die Daten von Docker nicht, trage dort /var/lib/docker ein. Steht dort eine Liste, versucht Restwell es in der nächsten Nacht wieder. Den Grund zeigt im Terminal: journalctl -u sicherung-system' "$(orte_nennen "$SYSTEMTEIL/luecken")")"
    fi
    if [ -s "$SYSTEMTEIL/unstimmig" ]; then
      LUECKE=system
      hinweis "$(txt '⚠️ Diese Daten änderten sich, während Restwell sie las: %s. Sie sind gesichert, passen aber vielleicht nicht zusammen, und ein Programm kann sie dann womöglich nicht lesen. Der letzte einwandfreie Sicherungsstand bleibt deshalb erhalten. Beende das Programm dazu vor der Sicherung, oder trage die Daten in /etc/sicherung/system-ausnahmen.txt ein, wenn du sie nicht brauchst' "$(orte_nennen "$SYSTEMTEIL/unstimmig")")"
    fi
    "$1" system --ignore-ctime "$SYSTEMTEIL"
  else
    HINWEISE+=("$(txt '⚠️ Die Systemeinstellungen sind diesmal nicht mitgesichert, weil Restwell sie gerade neu einsammelte und damit nicht fertig wurde. Die nächste Sicherung holt das nach. Bleibt das so, starte den Rechner neu')")
    UNVOLL+=" system "
  fi
  exec 7<&-
}

system_festhalten() {   # Solange gelesen wird, tauscht sammeln.sh nichts aus. Sonst passten die Dateien nicht zusammen. Rückgabe 1: ging nicht
  [ -e "$SYSTEMSPERRE" ] || return 0     # noch nie mit einer Fassung gesammelt, die sperrt
  { exec 7< "$SYSTEMSPERRE"; } 2>/dev/null || return 1
  flock -s -w "${SPERRE_WARTEN:-300}" 7
}

sonderfaelle() {
  systemteil sichern
  liste_luecken container container.txt
  if [ -s "$TMP/container" ]; then sichern container --force --files-from-verbatim "$TMP/container"; fi
  liste_luecken ausnahmen trotzdem-sichern.txt
  if [ -s "$TMP/ausnahmen" ]; then sichern ausnahmen --files-from-verbatim "$TMP/ausnahmen"; fi
}

liste_luecken() {   # liste_luecken NAME LISTE: Fehlt etwas, das in einem früheren vollständigen Stand noch dabei war, gilt der neue als unvollständig
  # und verdrängt den früheren nicht. liste_lesen lässt Fehlendes weg. Wer es absichtlich gelöscht hat, nimmt es aus der Liste
  local da rc=0 dabei=0 namen vorlage WEG
  fehlende_suchen "$2" "$TMP/$1"
  [ ${#WEG[@]} -gt 0 ] || return 0
  namen="$(printf '%s, ' "${WEG[@]}" | sed 's/, $//')"
  da="$(staende_lesen --no-lock --host "$(uname -n)")" || rc=$?
  if [ "$rc" = 0 ]; then printf '%s\n' "$da" | zuletzt_dabei "$1" alle "${WEG[@]}" || dabei=$?; fi
  if [ "$dabei" = 5 ]; then
    # Die mitgelieferte Vorlage nennt Ordner, die nicht jede Distribution hat. Alles andere hat der Benutzer selbst eingetragen, dann gilt es von Anfang an als Lücke
    vorlage="$LIB/paket/$2"; [ -e "$vorlage" ] || vorlage="$LIB/$2"
    if [ "$(printf '%s\n' "${WEG[@]}" | grep -cvxFf <(grep '^/' "$vorlage" 2>/dev/null))" = 0 ]; then      # Zählen statt grep -q, siehe docs/aufrufe.md
      hinweis "$(txt 'Nicht gesichert, weil es das nicht gibt: %s. Bitte prüfe die Liste %s' "$namen" "$KONF_DIR/$2")"; return 0
    fi
    LUECKE="$1"
    if [ ! -s "$TMP/$1" ]; then UNVOLL+=" $1 "; fi
    hinweis "$(txt '⚠️ Das hast du zum Sichern ausgewählt, es ist aber nicht da: %s. Die Sicherung ist deshalb unvollständig. Ist es auf einem Laufwerk, das gerade nicht angeschlossen ist, schließe es an. Gibt es das nicht, nimm es aus der Liste %s' "$namen" "$KONF_DIR/$2")"; return 0
  fi
  LUECKE="$1"
  if [ ! -s "$TMP/$1" ]; then UNVOLL+=" $1 "; fi      # dann gibt es gar keinen neuen Stand, der das sagen könnte
  hinweis "$(txt '⚠️ Das fehlt diesmal in der Sicherung, war früher aber dabei: %s. Die früheren Sicherungsstände damit bleiben erhalten. Ist es auf einem Laufwerk, das gerade nicht angeschlossen ist, schließe es an. Gibt es das absichtlich nicht mehr, nimm es aus der Liste %s' "$namen" "$KONF_DIR/$2")"
}

fehlende_suchen() {   # fehlende_suchen LISTE GELESEN: setzt WEG auf alles aus der Liste, das nicht in GELESEN steht
  local z liste
  WEG=(); liste="$(cat "$KONF_DIR/$1")" || { WEG=("$KONF_DIR/$1"); return 0; }
  while IFS= read -r z; do
    if [[ -n "$z" && "$z" != \#* ]] && ! grep -qxF -- "$z" "$2"; then WEG+=("$z"); fi
  done < <(printf '%s\n' "$liste")
}

zuletzt_dabei() {   # zuletzt_dabei TAG letzter|alle PFAD...: War einer davon im letzten oder in irgendeinem vollständigen Stand? Stände als JSON von stdin
  # Rückgabe 5: nein. Alles andere heißt, dass es nicht festzustellen war, dann gilt es als Lücke
  python3 -Ic 'import json, sys
tag, welche, *weg = sys.argv[1:]
alle = json.load(sys.stdin) or []
gut = {t[13:] for s in alle for t in s.get("tags") or [] if t.startswith("vollstaendig-")}
voll = sorted((s for s in alle if tag in (t := s.get("tags") or []) and "unvollstaendig" not in t and ("unbestaetigt" not in t or s["id"] in gut)), key=lambda s: s["time"])
wege = {p.rstrip("/") for s in (voll if welche == "alle" else voll[-1:]) for p in s["paths"]}
sys.exit(0 if any(w.rstrip("/") in wege for w in weg) else 5)' "$@"
}

aufraeumen() { mit_pruefsperre aufraeumen_jetzt "$@"; }

aufraeumen_jetzt() {   # aufraeumen NAME AUFBEWAHRUNG...
  # Nur die Stände dieses Rechners: Ein anderer im selben Archiv hat vielleicht gerade einen Alarm, von dem hier niemand weiß
  local marke="$STATUS_DIR/aufgeraeumt-$1" opt=() z; shift
  vergleiche_nachholen
  loeschen_erlaubt || return 0
  phase "$(txt 'Räume alte Sicherungsstände auf')"
  loeschliste --retry-lock 10m || return 0
  for z in "${ZWISCHEN_FERTIG[@]}"; do zwischenstaende_weg "$z" gelesen; done
  if [ ! -e "$marke" ]; then touch "$marke"
  elif [ -n "$(find "$marke" -mtime +"$AUFRAEUMEN_TAGE")" ]; then opt=(--prune); fi
  # Was der Benutzer ausdrücklich vor einem Zurückdrehen gesichert hat, bleibt immer
  if restic forget --retry-lock 10m --host "$(uname -n)" --group-by host,tags --keep-tag vor-zurueckdrehen "$@" "${opt[@]}" >/dev/null; then
    if [ ${#opt[@]} -gt 0 ]; then touch "$marke"; fi
  else FEHLER+=("$(txt 'Aufräumen alter Stände')"); fi
}

vorsicherung_uebernehmen() {   # vorsicherung_uebernehmen ZIEL: Hat der Benutzer genau hierher vor einem Zurückdrehen sichern wollen? Den Auftrag legt der Helfer ab.
  # Umbenennen kann ihn nur ein einziger Lauf, danach gibt es ihn nicht mehr. Auch ein verwaister gilt damit höchstens einmal
  # Erst danach zählt das Alter, sonst träfe das Verwerfen vielleicht einen neuen, der gerade eintrifft
  local f="$STATUS_DIR/vorsicherung-$1"
  if mv "$f" "$f.$$" 2>/dev/null; then
    if [ -n "$(find "$f.$$" -mmin -1440 2>/dev/null)" ] && mv "$f.$$" "$TMP/vorsicherung" 2>/dev/null; then VORSICHERUNG="$TMP/vorsicherung"; else rm -f "$f.$$"; fi
  fi
  return 0
}

gesichert_vermerken() {   # Steht im Archiv wirklich, was der Benutzer vor dem Zurückdrehen sichern wollte? Geholt werden genau diese Einstellungen, und nur aus Ständen,
  # die dort als vollständig gelten und nie aufgeräumt werden. Größe und Zeiten allein beweisen nichts: Wer eine Datei wie Arbeitsspeicher beschreibt
  # (mmap), ändert sie nicht unbedingt. Der Benutzer bekommt keine Namen, sondern Prüfwerte, die nur er mit seiner Zufallszahl nachrechnen kann.
  # Klappt etwas nicht, fehlt der Vermerk, und Restwell sagt nicht „Gesichert“
  local name id da staende p pfade=() einschluss=() z="$LIB/zurueckdrehen.py" neu=""
  [ -n "$VORSICHERUNG" ] && [ -s "$TMP/gesichert" ] || return 0
  phase "$(txt 'Sehe im Archiv nach, ob deine jetzigen Einstellungen darin sind')"
  quelle_lesen home
  da="$(staende_lesen --no-cache --retry-lock 10m)" && staende="$(python3 -I "$z" bestaetigte "$TMP/gesichert" < <(printf '%s\n' "$da"))" || return 0
  mapfile -d '' -t pfade < <(python3 -I "$z" vorsicherung-pfade "$VORSICHERUNG" "$Q_PFAD" && printf 'ganz\0')
  [ ${#pfade[@]} -gt 0 ] && [ "${pfade[-1]}" = ganz ] || return 0
  unset "pfade[-1]"
  for p in "${pfade[@]}"; do einschluss+=(--include "$(printf '%s' "$p" | sed 's/[][*?\\]/\\&/g')"); done
  mkdir -p "$TMP/inhalt"; : > "$TMP/inhalt/leer.ls"
  while read -r name id; do
    if [ -z "$id" ] || [ "$name" = system ] || [ ${#pfade[@]} -eq 0 ]; then continue; fi
    restic ls --no-lock --json --recursive "$id" "${pfade[@]}" > "$TMP/inhalt/$id.ls" 2>/dev/null || return 0
  done <<< "$staende"
  # Geholt wird auf die Systemplatte, die dabei nicht volllaufen darf
  if ! probe_anfangen; then log "$(txt 'Im Archiv nachsehen ging nicht: Restwell holte zu lange etwas anderes.')"; return 0; fi
  if ! cat "$TMP/inhalt"/*.ls | python3 -I "$z" passt-hin "$PROBE_ORT"; then log "$(txt 'Zum Nachsehen im Archiv ist auf der Systemplatte zu wenig Platz frei.')"; probe_ende; return 0; fi
  if ! PROBE="$(mktemp -d "$PROBE_ORT/XXXXXX")"; then PROBE=""; probe_ende; return 0; fi
  for p in "$TMP/inhalt"/*.ls; do
    id="$(basename "$p" .ls)"
    if [ "$id" != leer ]; then restic restore --quiet --no-lock "$id" "${einschluss[@]}" --target "$PROBE/$id" >/dev/null 2>&1 || { probe_ende; return 0; }; fi
  done
  neu="$ANZEIGE/gesichert.$$"
  if python3 -I "$z" inhalt "$VORSICHERUNG" "$Q_PFAD" "$TMP/inhalt" "$PROBE" <<< "$staende" > "$neu" 2>/dev/null && name="$(python3 -I "$z" vorsicherung-name "$VORSICHERUNG")"; then
    chmod 640 "$neu"; mv "$neu" "$ANZEIGE/gesichert-$name.json"
  else rm -f "$neu"; fi
  probe_ende
  find "$ANZEIGE" -maxdepth 1 -name 'gesichert*' -mmin +1440 -delete 2>/dev/null
  return 0
}

abschluss() {   # abschluss NAME
  local text
  if [ ${#FEHLER[@]} -gt 0 ]; then
    text="$(txt '%s FEHLGESCHLAGEN:' "$1")"$'\n'"$(printf '%s\n' "${FEHLER[@]}" "${HINWEISE[@]}")"
    melden fehler "$text"; return 1
  fi
  # Beides in einer Datei, damit Zeitpunkt und was fehlt immer zum selben Lauf gehören. Erste Zeile: wann, zweite: was fehlt
  if ablegen "$STATUS_DIR/zuletzt-$2" "$(date '+%F %T')"$'\n'"$UNVOLL"; then rm -f "$STATUS_DIR/teilweise-$2"
  else
    hinweis "$(txt '⚠️ Die Sicherung ist gelaufen, aber Restwell konnte sich den Zeitpunkt nicht merken. In Übersicht und Bericht steht vielleicht noch der vorige. Meist ist die Systemplatte voll, schaffe dort bitte Platz')"
  fi
  gesichert_vermerken
  if [[ "$2" == extern-* ]]; then rm -f "$STATUS_DIR/erinnert"; fi
  text="$(txt '%s fertig.' "$1")"
  [ ${#HINWEISE[@]} -gt 0 ] && text+=$'\n'"$(printf '%s\n' "${HINWEISE[@]}")"
  # Nach langen Läufen auch aufs Handy. Der tägliche kurze Lauf soll nicht stören.
  if [ "$SECONDS" -ge "${MELDEN_AB:-1800}" ]; then
    text+=$'\n'"$(txt 'Dauer: %s h %s min' "$((SECONDS / 3600))" "$((SECONDS % 3600 / 60))")"
    telegram "✅ $text"
  fi
  melden info "$text"
  return 0
}

zuletzt() { head -n 1 "$STATUS_DIR/zuletzt-$1" 2>/dev/null; }   # zuletzt ZIEL: wann dort zuletzt gesichert wurde

teilweise() {   # teilweise ZIEL: was dabei fehlte. Bis Testversion 37 stand das in einer eigenen Datei
  local zeilen; mapfile -t zeilen < <(cat "$STATUS_DIR/zuletzt-$1" 2>/dev/null)
  if [ ${#zeilen[@]} -ge 2 ]; then echo "${zeilen[1]}"; else cat "$STATUS_DIR/teilweise-$1" 2>/dev/null; fi
}

extern_waehlen() {   # setzt EXTERN_NAME und EXTERN_QUELLEN
  platte_lesen "${1:-}" || abbruch "$(txt 'Platte "%s" ist nicht eingetragen.' "${1:-}")"
  EXTERN_NAME="$1"; EXTERN_QUELLEN="$P_QUELLEN"
  [ "$(cat "$LAUFZEIT/extern-name" 2>/dev/null)" = "$EXTERN_NAME" ] && mountpoint -q "$EXTERN_ORT" \
    || abbruch "$(txt 'Platte "%s" ist nicht eingehängt.' "$EXTERN_NAME")"
}

cloud_vorbereiten() {   # Rückgabe 1: Der eingerichtete Zugang ließ sich nicht übernehmen. Dann nichts mit der Cloud anfangen
  [ -n "${CLOUD_ARCHIV:-}" ] || abbruch "$(txt 'Kein Cloudspeicher eingerichtet (CLOUD_ARCHIV ist leer).')"
  if [ -f "$KONF_DIR/cloud.env" ]; then
    set -a
    # shellcheck source=cloud.env
    source "$KONF_DIR/cloud.env"
    set +a
  fi
  export RESTIC_REPOSITORY="$CLOUD_ARCHIV"
  CLOUD_VERBINDUNG=()
  case "$CLOUD_ARCHIV" in
    sftp:*) CLOUD_VERBINDUNG=(-o "sftp.args=-F $KONF_DIR/ssh/config -o BatchMode=yes") ;;
    rclone:*)
      # rclone erneuert den Zugang ab und zu und will ihn dann speichern. /etc ist für den Dienst
      # nicht schreibbar, deshalb arbeitet er mit einer Kopie. Ein neu eingerichteter Zugang gewinnt.
      if [ -s "$KONF_DIR/rclone.conf" ]; then
        ( umask 077; mkdir -p "$RCLONE_ORT" )
        if [ ! -s "$RCLONE_ORT/rclone.conf" ] || [ "$KONF_DIR/rclone.conf" -nt "$RCLONE_ORT/uebernommen" ]; then
          # Als übernommen gilt der Zugang erst, wenn er ganz da ist. Sonst ginge alles weiter in den alten Cloudspeicher
          ( umask 077; neu="$(mktemp "$RCLONE_ORT/neu.XXXXXX")" || exit 1
            if touch "$neu.zeit" && cat "$KONF_DIR/rclone.conf" > "$neu" && sync "$neu" && mv "$neu" "$RCLONE_ORT/rclone.conf" && mv "$neu.zeit" "$RCLONE_ORT/uebernommen"; then exit 0; fi
            rm -f "$neu" "$neu.zeit"; exit 1 ) || return 1
        fi
        export RCLONE_CONFIG="$RCLONE_ORT/rclone.conf"
      fi
      # Gelöschtes soll bei Google keinen Platz mehr belegen, sonst füllen alte Sperrdateien den Papierkorb
      CLOUD_VERBINDUNG=(-o "rclone.args=serve restic --stdio --b2-hard-delete --drive-use-trash=false") ;;
  esac
  if [ ${#CLOUD_VERBINDUNG[@]} -gt 0 ]; then restic() { command restic "${CLOUD_VERBINDUNG[@]}" "$@"; }; fi
  return 0
}

ziel() {   # ziel [NAME [lesen]]: Archiv für liste/probe/pruefen wählen; externe Platten hängt vorher der Helfer ein
  local z="${1:-$(standard_ziel)}"
  if ist_intern "$z"; then innen_pruefen "${2:-}"; export RESTIC_REPOSITORY="$INNEN"
  elif [ "$z" = cloud ]; then cloud_vorbereiten || abbruch "$(txt 'Der eingerichtete Cloud-Zugang ließ sich nicht übernehmen, meist weil die Systemplatte voll ist. Schaffe dort Platz und versuche es noch einmal.')"; return 0
  else extern_waehlen "$z"; export RESTIC_REPOSITORY="$EXTERN_ORT/$ARCHIV_NAME"; fi
  [ -f "$RESTIC_REPOSITORY/config" ] || abbruch "$(txt 'Noch kein Archiv auf diesem Ziel.')"
}

nur_einmal() {   # die Cloud hat eine eigene Sperre, weil sie tagelang laufen kann
  if probe_anfangen 0; then probe_ende; fi      # räumt weg, was nach einem Stromausfall noch daliegt
  exec 9>> "$STATUS_DIR/sperre${1:-}" || platz_fehlt
  if ! flock -n 9; then
    log "$(txt 'Eine andere Sicherung läuft noch, diese wartet auf ihr Ende.')"
    flock -w 21600 9 || abbruch "$(txt 'Es läuft bereits eine andere Sicherung.')"
  fi
}

vorbereiten() {   # Jede Liste muss nachweislich ganz dastehen. Eine leere ist in Ordnung, eine gescheiterte nicht: Es fehlte etwas, oder es käme mit, was der Benutzer ausgenommen hat
  { liste_lesen container.txt > "$TMP/container" && liste_lesen trotzdem-sichern.txt > "$TMP/ausnahmen"; } || platz_fehlt
  # Eine eigene Kopie: Wer die Liste während einer langen Sicherung ändert, ändert sonst auch, was für den Vermerk zu diesem Stand gilt
  cat "$KONF_DIR/ausschluss.txt" > "$TMP/ausschluss-eigen" || platz_fehlt
  # Was im eigenen Home nicht gesichert wird, gilt auch für mitgesicherte andere Benutzer
  python3 -I "$LIB/benutzer.py" ausschluss "$TMP/ausschluss-eigen" > "$TMP/ausschluss" || platz_fehlt
  AUSSCHLUSS="$TMP/ausschluss"
  fremde_mounts || platz_fehlt
  arbeitsplatz_da || platz_fehlt      # zusätzlich: Auch für das, was erst während der Sicherung geschrieben wird, soll Platz da sein
  touch -d @0 "$STATUS_DIR/wartet-platz"      # liegt so schon da, wenn einmal kein Platz mehr ist, und wird dann nur neu datiert
}

nach_innen() {   # die eingetragenen Quellen ins Archiv auf der internen Platte
  local q
  export RESTIC_REPOSITORY="$INNEN"
  if [ "$I_ART" = system ] && [ "$(df --output=avail -B1M "$I_ORT" | tail -n 1)" -lt 5000 ]; then
    FEHLER+=("$(txt 'Auf der Systemplatte sind weniger als 5 GB frei, das Archiv darauf wächst nicht weiter')"); return
  fi
  archiv_bereit
  for q in $I_QUELLEN; do quelle_sichern "$q"; done
  sonderfaelle
  aufraeumen taeglich "${BEHALTEN_TAEGLICH[@]}"
}

lauf_taeglich() {
  # Solange diese Datei da ist, holt der Takt eine unterbrochene oder verpasste Sicherung nach
  OFFEN="$ANZEIGE/taeglich-offen"; touch "$OFFEN"
  if [ -n "$I_NAME" ]; then warte_auf taeglich "$(txt 'Die tägliche Sicherung')"; innen_pruefen; fi
  nur_einmal; ZIELNAME="${I_NAME:-taeglich}"; FORT="$ANZEIGE/fortschritt-lokal.json"; phase "$(txt 'Bereite vor')"; vorbereiten
  koeder_pruefen
  vorsicherung_uebernehmen taeglich
  if [ -n "$I_NAME" ]; then
    melden info "$(txt 'Tägliche Sicherung auf die interne Platte läuft.')"
    nach_innen
  fi
  erinnern
  # Bei einem echten Fehler nicht alle Viertelstunde neu versuchen, nur wenn unterwegs ein Laufwerk verschwand
  if [ ${#FEHLER[@]} -eq 0 ] || { laufwerke_da taeglich && innen_da; }; then rm -f "$OFFEN"; fi
  if [ -z "$I_NAME" ]; then   # ohne interne Platte nur Köder und Erinnerung
    [ ${#HINWEISE[@]} -eq 0 ] || melden info "$(printf '%s\n' "${HINWEISE[@]}")"
    return 0
  fi
  abschluss "$(txt 'Tägliche Sicherung')" taeglich
}

erinnern() {   # Hinweise: Systemteil veraltet, lange keine externe Platte dran, beiseitegelegte Einstellungen
  local neueste stand="$SYSTEMTEIL/stand" wann="" f
  for f in "$KONF_DIR/sicherung.conf.deine"*; do      # von abschliessen.sh
    if [ -e "$f" ] && [[ "$f" != *.neu ]]; then
      HINWEISE+=("$(txt 'Während eines Updates wurden Einstellungen geändert. Es gelten die von vor der Änderung. Deine geänderten liegen in %s. Trage die Änderung in Restwell unter „Einstellungen“ noch einmal ein und lösche dann diese Datei.' "$f")")
    fi
  done
  if [ -e "$stand" ]; then wann="$(date -r "$stand" "+$(txt '%%d.%%m.%%Y %%H:%%M')" 2>/dev/null)"; fi
  if [ -e "$stand" ] && [ -z "$(find "$stand" -mtime -7 2>/dev/null)" ]; then      # Fehlt er ganz, sagt das schon systemteil
    HINWEISE+=("$(txt 'Die gesicherten Systemeinstellungen sind älter als 7 Tage, weil Restwell sie seitdem nicht neu einsammeln konnte. Den Grund zeigt dieser Befehl im Terminal: journalctl -u sicherung-system')")
  fi
  # Hält niemand die Sperre, sammelt gerade auch niemand. Dann ist der Vermerk von einem Lauf, der hart endete
  if [ -e "${SYSTEMTEIL%/*}/fehler-vorab" ] && ( exec 8< "${SYSTEMTEIL%/*}" && flock -n -s 8 ) 2>/dev/null; then
    HINWEISE+=("$(txt 'Das Einsammeln der Systemeinstellungen wurde unterbrochen, zum Beispiel durch einen Stromausfall. Gesichert werden die vorigen. Beim nächsten Mal versucht Restwell es wieder')")
  elif [ -e "${SYSTEMTEIL%/*}/fehler" ] && grep -qx platz "${SYSTEMTEIL%/*}/fehler"; then
    HINWEISE+=("$(txt '⚠️ Die Systemeinstellungen ließen sich zuletzt nicht neu einsammeln, weil auf der Systemplatte zu wenig Platz frei ist. Gesichert werden die vorigen. Schaffe dort Platz, zum Beispiel im Papierkorb. Danach geht es von selbst weiter')")
  elif [ -e "${SYSTEMTEIL%/*}/fehler" ] && grep -qx belegt "${SYSTEMTEIL%/*}/fehler"; then
    HINWEISE+=("$(txt 'Die Systemeinstellungen ließen sich zuletzt nicht erneuern, weil gerade eine Sicherung die vorigen las, zum Beispiel ein langer Upload. Gesichert sind die vom %s. In der nächsten Nacht versucht Restwell es wieder' "${wann:-?}")")
  elif [ -e "${SYSTEMTEIL%/*}/fehler" ]; then
    HINWEISE+=("$(txt 'Die Systemeinstellungen ließen sich zuletzt nicht neu einsammeln. Gesichert sind die vom %s. Den Grund zeigt dieser Befehl im Terminal: journalctl -u sicherung-system' "${wann:-?}")")
  fi
  neueste="$(awk -F'\t' '$3 == "angehalten" {print $2}' "${SYSTEMTEIL%/*}/docker-angehalten" 2>/dev/null | paste -sd ' ')"
  if [ -n "$neueste" ]; then
    HINWEISE+=("$(txt '⚠️ Diese Programme in Docker stehen vielleicht still: %s. Restwell hat sie für die Sicherung kurz angehalten und konnte sie danach nicht fortsetzen. Starte den Rechner neu, oder gib im Terminal ein: sudo docker unpause %s' "$neueste" "$neueste")")
  fi
  neueste="$(awk -F'\t' '$3 == "unklar" || $3 == "angefragt" {print $2}' "${SYSTEMTEIL%/*}/docker-angehalten" 2>/dev/null | paste -sd ' ')"
  if [ -n "$neueste" ]; then
    HINWEISE+=("$(txt '⚠️ Diese Programme in Docker sind angehalten: %s. Restwell weiß nicht sicher, ob es das bei einer Sicherung selbst war, und lässt sie deshalb stehen. Sollen sie laufen, gib im Terminal ein: sudo docker unpause %s. Hast du sie selbst angehalten, ist nichts zu tun' "$neueste" "$neueste")")
  fi
  [ ${#EXTERNE[@]} -gt 0 ] || return 0
  neueste="$(find "$STATUS_DIR" -name 'zuletzt-extern-*' -mtime -"${ERINNERN_TAGE:-14}" | head -n 1)"
  [ -z "$neueste" ] || return 0
  neueste="$(txt 'Seit über %s Tagen keine externe Sicherung. Bitte eine Platte anstecken.' "${ERINNERN_TAGE:-14}")"
  if [ -z "$(find "$STATUS_DIR" -name 'zuletzt-extern-*' -print -quit)" ]; then neueste="$(txt 'Auf die externe Platte wurde noch nie gesichert. Bitte anstecken.')"; fi
  HINWEISE+=("$neueste")
  # per Telegram nicht täglich, sondern alle drei Tage
  if [ -z "$(find "$STATUS_DIR/erinnert" -mmin -4300 2>/dev/null)" ]; then
    if telegram "💾 $neueste"; then touch "$STATUS_DIR/erinnert"; fi
  fi
}

staende_zeiten() {   # liest Stände als JSON, gibt {"quellen": {NAME: neuester vollständiger}, "unvollstaendig": {NAME: neuerer unvollständiger},
  # "ausstehend": [NAME, deren neuester vollständiger Stand nur hier als vollständig bekannt ist, noch nicht in der Cloud]} aus
  python3 -Ic 'import json,sys
merk = set(open(sys.argv[1]).read().split()) if sys.argv[1] else set()
voll, halb, nurhier = {}, {}, {}
alle = json.load(sys.stdin) or []
hier = set(open(sys.argv[2]).read().split()) if sys.argv[2] else set()
dort = {t[13:] for s in alle for t in s.get("tags") or [] if t.startswith("vollstaendig-")}
for s in alle:
    tags = s.get("tags") or []
    ziel = halb if "unvollstaendig" in tags or s["id"] in merk or "unbestaetigt" in tags and s["id"] not in hier | dort else voll
    for k in tags:
        if k not in ("unvollstaendig", "unbestaetigt", "zurueckdrehen-unfertig", "vor-zurueckdrehen") and not k.startswith("vollstaendig-") and not k.endswith("-teil"):
            if ziel is voll and s["time"] > voll.get(k, ""):
                nurhier[k] = "unbestaetigt" in tags and s["id"] not in dort
            ziel[k] = max(ziel.get(k, ""), s["time"])
json.dump({"quellen": voll, "ausstehend": [k for k, n in nurhier.items() if n], "unvollstaendig": {k: t for k, t in halb.items() if t > voll.get(k, "")}}, sys.stdout)' \
    "$(if [ -e "$STATUS_DIR/unvollstaendig-cloud" ]; then echo "$STATUS_DIR/unvollstaendig-cloud"; fi)" \
    "$(z="$(gemerkt cloud unbestaetigt)"; if [ -e "$z" ]; then echo "$z"; fi)"    # das eine von Testversion 16
}

alter() {   # alter ZEITPUNKT HÖCHSTALTER_IN_TAGEN, setzt ZEICHEN und ALTER
  local t tage
  if [ -z "$1" ] || ! t="$(date -d "$1" +%s 2>/dev/null)"; then ZEICHEN="❌"; ALTER="$(txt 'noch nie')"; return; fi
  tage=$(( ($(date +%s) - t) / 86400 ))
  ZEICHEN="✅"; if [ "$tage" -ge "$2" ]; then ZEICHEN="❌"; fi
  ALTER="$(date -d "@$t" "+$(txt '%%d.%%m.%%Y %%H:%%M')")"
  case $tage in 0) ;; 1) ALTER+="$(txt ' (vor 1 Tag)')" ;; *) ALTER+="$(txt ' (vor %s Tagen)' "$tage")" ;; esac
}

archiv_bericht() {   # archiv_bericht TITEL MAXTAGE SPERRE MENGE QUELLE...
  local titel="$1" max="$2" sperre="$3" menge="$4" q z halb offen json zeiten eigene=() STICHPROBE rc; shift 4
  echo; echo "$titel"
  if in_der_cloud; then eigene=(--host "$(uname -n)"); fi   # die Stände eines anderen Rechners sagen nichts über diesen
  json="$(staende_lesen --retry-lock 5m "${eigene[@]}")"
  case $? in
    0) ;;
    2) sag '⚠️ Einzelne Stände ließen sich nicht lesen. Bitte das ganze Archiv prüfen' ;;
    *) sag '❌ Archiv lässt sich nicht lesen'; return ;;
  esac
  zeiten="$(printf '%s\n' "$json" | staende_zeiten)"
  for q in "$@"; do   # aus dem Archiv selbst gelesen, nicht aus eigenen Notizen
    { read -r z; read -r halb; read -r offen; } < <(python3 -Ic 'import json,sys
d=json.loads(sys.argv[2])
print(d["quellen"].get(sys.argv[1], ""), d["unvollstaendig"].get(sys.argv[1], ""), "ja" if sys.argv[1] in d["ausstehend"] else "", sep="\n")' "$q" "$zeiten")
    alter "$z" "$max"
    if [ -n "$halb" ]; then   # Frisch, aber lückenhaft: weder in Ordnung noch ausgefallen
      z="$ALTER"; alter "$halb" "$max"; if [ "$ZEICHEN" = ✅ ]; then ZEICHEN="⚠️"; fi
      sag '%s %s: vollständig %s, danach nur unvollständig (%s)' "$ZEICHEN" "$q" "$z" "$ALTER"
    elif [ -n "$offen" ]; then
      if [ "$ZEICHEN" = ✅ ]; then ZEICHEN="⚠️"; fi
      sag '%s %s: %s, in der Cloud noch nicht als vollständig bestätigt. Das holt der nächste Upload nach' "$ZEICHEN" "$q" "$ALTER"
    else echo "$ZEICHEN $q: $ALTER"; fi
  done
  exec 8>> "$STATUS_DIR/sperre$sperre"
  if ! flock -w "${BERICHT_WARTEN:-3600}" 8; then sag '⏳ Sicherung läuft gerade, Prüfung entfällt'
  else
    ZIELNAME="$titel" sperren_weg >/dev/null
    STICHPROBE=""; archiv_pruefen stichprobe="$menge" >/dev/null; rc=$?; menge="$(txt 'Teil %s von %s' "${STICHPROBE%/*}" "${STICHPROBE#*/}")"
    case "$rc" in
      0) if [ -e "$(schaden_marke)" ]; then sag '⚠️ Stichprobe ohne Fehler (%s gelesen), am %s wurde aber ein Schaden festgestellt. Bitte das ganze Archiv prüfen' "$menge" "$(cat "$(schaden_marke)")"
        elif pruefung_offen; then sag '⚠️ Stichprobe ohne Fehler (%s gelesen), eine frühere Prüfung wurde aber unterbrochen, und ihr Ergebnis ist unbekannt. Bitte das ganze Archiv prüfen' "$menge"
        else sag '✅ Prüfung bestanden (%s gelesen)' "$menge"; fi ;;
      1) sag '❌ ARCHIV BESCHÄDIGT. Bitte nichts Altes löschen'; printf '%s\n' "$PRUEF_TEXT" >&2 ;;
      *) sag '⚠️ Prüfung nicht möglich, über den Zustand des Archivs sagt das nichts: %s' "$PRUEF_GRUND"; printf '%s\n' "$PRUEF_TEXT" >&2 ;;
    esac
  fi
  exec 8>&-
}

bericht_text() {
  local e name z container=() quellen=()
  if [ -s "$TMP/container" ]; then container=(container); fi
  sag 'Sicherungsbericht %s' "$(date "+$(txt '%%d.%%m.%%Y')")"
  if [ -e "$ALARM" ]; then echo; sag '🚨 OFFENER ALARM, bitte am Rechner prüfen'; fi
  if [ -n "$I_NAME" ]; then
    if innen_da && [ -f "$INNEN/config" ]; then
      read -ra quellen <<< "$I_QUELLEN"
      RESTIC_REPOSITORY="$INNEN" archiv_bericht "$(txt 'Interne Platte (%s)' "$I_NAME")" 2 "" 5000 "${quellen[@]}" "${container[@]}"
      df -h "$INNEN" | platz
    else echo; sag 'Interne Platte (%s)' "$I_NAME"; sag '❌ nicht eingehängt oder noch kein Archiv'; fi
  fi
  if [ ${#EXTERNE[@]} -gt 0 ]; then echo; sag 'Externe Platten'; fi
  for e in "${EXTERNE[@]}"; do
    name="${e%%|*}"
    z="$(zuletzt "extern-$name")"
    alter "$z" "${ERINNERN_TAGE:-14}"
    z="$(teilweise "extern-$name")"
    if [ -n "$z" ]; then
      if [ "$ZEICHEN" = ✅ ]; then ZEICHEN="⚠️"; fi
      ALTER+="$(txt ', unvollständig:%s' "$(tr -s ' ' <<< "$z")")"
    fi
    if [ -s "$(gemerkt "extern-$name" unbestaetigt)" ]; then
      if [ "$ZEICHEN" = ✅ ]; then ZEICHEN="⚠️"; fi
      ALTER+="$(txt ', noch nicht als vollständig bestätigt. Das holt die nächste Sicherung nach')"
    fi
    if [ -e "$(gemerkt "extern-$name" beschaedigt)" ]; then
      ZEICHEN="❌"; ALTER+="$(txt ', ARCHIV BESCHÄDIGT (festgestellt am %s). Bitte nichts Altes löschen und das ganze Archiv prüfen' "$(cat "$(gemerkt "extern-$name" beschaedigt)")")"
    fi
    echo "$ZEICHEN $name: $ALTER"
  done
  if [ -n "${CLOUD_ARCHIV:-}" ]; then
    [ "$CLOUD_CONTAINER" = ja ] || container=()
    ( cloud_vorbereiten || { echo; sag '❌ Cloud: Der eingerichtete Zugang ließ sich nicht übernehmen. Meist ist die Systemplatte voll'; exit; }
      BERICHT_WARTEN=5
      archiv_bericht "$(txt 'Cloud')" 3 -cloud 500 cloud "${container[@]}"
      cloud_platz )
  fi
  echo
  z="$(stat -c %y "$SYSTEMTEIL/stand" 2>/dev/null)"
  alter "$z" 7; sag '%s Systemteil: %s' "$ZEICHEN" "$ALTER"
  z="$(zu_gross_nennen)"; if [ -n "$z" ]; then echo; echo "$z"; fi
  ausgelassen_bericht
  z="$(python3 -I "$LIB/benutzer.py" offen 2>/dev/null | paste -sd ' ')"
  if [ -n "$z" ]; then echo; sag 'ℹ️ Nicht mitgesichert werden die Dateien dieser Benutzer: %s. Entscheiden kannst du das in den Einstellungen unter „Weitere Benutzer“.' "$z"; fi
  if z="$(python3 -I "$LIB/benutzer.py" hinweise 2>/dev/null)"; then
    while IFS=$'\t' read -r _ z; do if [ -n "$z" ]; then echo; echo "⚠️ $z"; fi; done < <(printf '%s\n' "$z")
  else echo; sag '⚠️ Ob es auf diesem Rechner weitere Benutzer gibt, die noch nicht mitgesichert werden, ließ sich nicht feststellen'; fi
  sperren_bericht
}

sperren_bericht() {   # was sperren_weg in den letzten 7 Tagen entfernt hat
  local wann n wo ab; ab="$(date -d '7 days ago' '+%F %H:%M')"
  while IFS=$'\t' read -r wann n wo; do
    if [[ "$wann" > "$ab" ]]; then sag 'ℹ️ %s, %s: %s alte Sperren entfernt, weil ein früherer Lauf angehalten oder hart beendet wurde' "$wann" "$wo" "$n"; fi
  done < <(tail -n 20 "$STATUS_DIR/sperren-entfernt" 2>/dev/null)
}

cloud_platz() {   # freier Platz des Cloudspeichers, soweit der Anbieter ihn verrät (SSH und rclone)
  if [[ "$CLOUD_ARCHIV" =~ ^sftp:([^:/]+): ]]; then
    timeout -k 5 "${PLATZ_FRIST:-60}" ssh -n -F "$KONF_DIR/ssh/config" -o BatchMode=yes -o ConnectTimeout=20 "${BASH_REMATCH[1]}" df -h 2>/dev/null | platz
  elif [[ "$CLOUD_ARCHIV" =~ ^rclone:([^:]+): ]]; then
    timeout -k 5 "${PLATZ_FRIST:-60}" rclone about "${BASH_REMATCH[1]}:" --json 2>/dev/null | python3 -Ic 'import json,sys
d=json.load(sys.stdin); g,f=d["total"],d["free"]
print("x %.0fG %.0fG %.0fG %d%% x" % (g/2**30, (g-f)/2**30, f/2**30, (g-f)*100//g))' 2>/dev/null | platz
  fi
}

cloud_wirt() {   # Name des Rechners, bei dem der Cloudspeicher liegt, ohne Zugangsdaten. Daran prüft sicherung.sh, ob das Internet geht. Leer = unbekannt
  local art="" name
  case "$CLOUD_ARCHIV" in
    sftp:*) awk '$1=="HostName"{print $2; exit}' "$KONF_DIR/ssh/config" 2>/dev/null ;;
    rclone:*) name="${CLOUD_ARCHIV#rclone:}"; name="${name%%:*}"
      art="$(awk -v n="[$name]" '/^\[/{an=($0==n)} an && $1=="type"{print $3; exit}' "$KONF_DIR/rclone.conf" 2>/dev/null)"
      case "$art" in drive) echo www.googleapis.com ;; dropbox) echo api.dropboxapi.com ;; onedrive) echo graph.microsoft.com ;; esac ;;
  esac
}

lauf_bericht() {
  local text
  ZIELNAME=bericht; FORT="$ANZEIGE/fortschritt-bericht.json"
  phase "$(txt 'Prüfe eine Stichprobe des Archivs und erstelle den Bericht')"
  vorbereiten
  text="$(bericht_text)"
  printf '%s\n' "$text"
  [ -r "$TELEGRAM_KONF" ] || { log "$(txt 'Telegram ist nicht eingerichtet: sicherung.sh telegram')"; return 0; }
  telegram "$text" || return 0   # wird nachgereicht
}

lauf_vorab() {   # vor jeder externen Sicherung: Köder prüfen und, falls eingerichtet, frisch auf die interne Platte
  local q alle=1
  rm -f "$STATUS_DIR/vorab"        # gilt immer nur für den Lauf, der gerade beginnt
  if [ -n "$I_NAME" ]; then brauche vorab; innen_pruefen; fi
  nur_einmal; ZIELNAME="${I_NAME:-taeglich}"; FORT="$ANZEIGE/fortschritt-lokal.json"
  phase "$(txt 'Prüfe auf Auffälligkeiten')"; vorbereiten
  koeder_pruefen
  if [ -z "$I_NAME" ]; then
    log "$(txt 'Keine interne Platte: Verglichen wird gleich mit dem letzten Stand auf der externen.')"; return 0
  fi
  export RESTIC_REPOSITORY="$INNEN"
  for q in $I_QUELLEN; do [ -f "$INNEN/config" ] && [ -n "$(letzter_stand "$q")" ] || alle=""; done
  if [ -n "$alle" ]; then
    nach_innen
    # Nur was wirklich verglichen wurde. Den Rest vergleicht die externe Platte mit ihrem eigenen letzten Stand.
    echo "${VERGLICHEN[*]}" > "$STATUS_DIR/vorab"
    [ ${#FEHLER[@]} -eq 0 ] || { melden fehler "$(txt 'Sicherung auf die interne Platte FEHLGESCHLAGEN:')"$'\n'"$(printf '%s\n' "${FEHLER[@]}")"; return 1; }
  else
    log "$(txt 'Noch kein Stand auf der internen Platte, die Vorabprüfung entfällt.')"
  fi
}

lauf_extern() {
  local q
  extern_waehlen "${1:-}"
  # Ein offener Alarm lässt sich nur mit deinem Passwort übergehen (sicherung-verwalten freigabe)
  if [ -e "$ALARM" ] && ! [ "$LAUFZEIT/freigabe" -nt "$ALARM" ]; then
    abbruch "$(txt 'Offener Alarm, nichts auf "%s" geschrieben.' "$EXTERN_NAME")"
  fi
  # Ist eine interne Platte eingerichtet, muss sie da sein: Über sie läuft der Vergleich vorab.
  brauche extern "$EXTERN_NAME"
  if [ -n "$I_NAME" ]; then innen_pruefen; fi
  nur_einmal; ZIELNAME="$EXTERN_NAME"; FORT="$ANZEIGE/fortschritt-lokal.json"; phase "$(txt 'Bereite vor')"; vorbereiten
  if [ -n "$(find "$STATUS_DIR/vorab" -mmin -720 2>/dev/null)" ]; then SCHON_GEPRUEFT="$(cat "$STATUS_DIR/vorab")"; fi
  export RESTIC_REPOSITORY="$EXTERN_ORT/$ARCHIV_NAME"
  archiv_bereit
  vorsicherung_uebernehmen "extern-$EXTERN_NAME"
  melden info "$(txt 'Sicherung auf "%s" läuft, Platte bitte nicht abziehen.' "$EXTERN_NAME")"
  for q in $EXTERN_QUELLEN; do quelle_sichern "$q"; done
  sonderfaelle
  log "$(txt 'Prüfe die Struktur des Archivs ...')"
  phase "$(txt 'Prüfe das Archiv')"
  archiv_pruefen
  case $? in      # erst prüfen, dann löschen
    0) aufraeumen "extern-$EXTERN_NAME" "${BEHALTEN_EXTERN[@]}" ;;
    1) FEHLER+=("$(txt 'Archivprüfung: Das Archiv ist beschädigt. Alte Stände bleiben stehen')") ;;
    *) HINWEISE+=("$(txt '⚠️ Die Archivprüfung war nicht möglich, über den Zustand des Archivs sagt das nichts. Alte Stände bleiben diesmal stehen: %s' "$PRUEF_GRUND")") ;;
  esac
  df -B1 --output=size,avail "$EXTERN_ORT" | tail -n 1 > "$STATUS_DIR/platz-extern-$EXTERN_NAME"
  abschluss "$(txt 'Sicherung auf "%s"' "$EXTERN_NAME")" "extern-$EXTERN_NAME"
}

cloud_pausiert() {   # in cloud-pause steht, bis wann (Unixzeit), 0 = bis auf Weiteres
  local bis; bis="$(cat "$ANZEIGE/cloud-pause" 2>/dev/null)" || return 1
  [ "$bis" = 0 ] || [ "$bis" -gt "$(date +%s)" ]
}

cloud_sichern() {   # cloud_sichern NAME ...: mit dem gerade gültigen Limit
  local l; l="$(limit_jetzt)"
  echo "$l" > "$STATUS_DIR/cloud-limit"      # daran erkennt der Takt, ob ein anderes gelten müsste
  # Zeitplan der Limits: So rechnet die Restzeit mit, dass später ein anderes Tempo gilt
  export FORTSCHRITT_PLAN="${CLOUD_LIMIT:-0} ${CLOUD_LIMIT_ZWEI:-} ${CLOUD_LIMIT_ZWEI:+$CLOUD_ZWEI_VON $CLOUD_ZWEI_BIS}"
  export FORTSCHRITT_LIMIT="$l"               # nach einem Wechsel misst die Anzeige das Tempo neu
  if [ "$l" -gt 0 ]; then sichern "$1" --limit-upload "$l" "${@:2}"; else sichern "$@"; fi
}

cloud_tempo() {   # "TEMPO FAKTOR" laut den Zwischenständen: Bytes pro Sekunde und wie viel das Packen spart
  restic snapshots --json --no-lock --host "$(uname -n)" --tag cloud-teil 2>/dev/null | python3 -Ic 'import datetime,json,sys
def z(t): return datetime.datetime.fromisoformat(t[:19]).timestamp()
try:
    d=sorted((x["summary"] for x in json.load(sys.stdin) or [] if x.get("summary")), key=lambda s: s["backup_start"])
    alt=0
    paare=[]
    for s in d:
        paare.append((max(0,s["total_bytes_processed"]-alt), z(s["backup_end"])-z(s["backup_start"])))
        alt=s["total_bytes_processed"]
    paare=paare[-10:]
    roh=sum(s.get("data_added",0) for s in d); gepackt=sum(s.get("data_added_packed",0) for s in d)
    print(int(sum(p[0] for p in paare)/max(1,sum(p[1] for p in paare))), round(roh/gepackt,3) if gepackt else 0)
except (ValueError,KeyError,TypeError): print(0, 0)' || echo 0 0
}

cloud_etappen() {   # erster Upload: alle paar GB ein Zwischenstand, damit Pausen fast nichts kosten
  local f teil hinweise=("${HINWEISE[@]}")
  phase "$(txt 'Teile den ersten Upload in Etappen ein')"
  teil="$(letzter_stand cloud-teil)"
  if [ -n "$teil" ]; then restic snapshots --json --no-lock "$teil" 2>/dev/null; fi \
    | python3 -Ic 'import json,sys
try: print(json.dumps(json.load(sys.stdin)[0]["paths"]))
except (ValueError,IndexError): print("[]")' > "$TMP/schon"
  mkdir "$TMP/etappen"
  python3 -I "$LIB/etappen.py" "$TMP/cloud" "${AUSSCHLUSS:-$KONF_DIR/ausschluss.txt}" "$TMP/schon" "$TMP/etappen" "${CLOUD_ETAPPE:-5368709120}" || return 0
  FORTSCHRITT_GESAMT="$(cat "$TMP/etappen/gesamt")"; export FORTSCHRITT_GESAMT
  for f in "$TMP/etappen"/[0-9]*; do
    [ -e "$f" ] || break
    # Für die Anzeige: was schon oben ist, und Erfahrungswerte der letzten Etappen
    FORTSCHRITT_BASIS="$(cat "$TMP/etappen/basis-${f##*/}")"
    read -r FORTSCHRITT_TEMPO FORTSCHRITT_FAKTOR < <(cloud_tempo)
    export FORTSCHRITT_BASIS FORTSCHRITT_TEMPO FORTSCHRITT_FAKTOR
    TAG=cloud-teil cloud_sichern cloud ${teil:+--parent "$teil"} "${CLOUD_OPT[@]}" --files-from-raw "$f"
    HINWEISE=("${hinweise[@]}")
    [ ${#FEHLER[@]} -eq 0 ] || return 1
    touch "$STATUS_DIR/cloud-voran"
    teil="$(letzter_stand cloud-teil)"
  done
  CLOUD_TEIL="$teil"
}

cloud_unterbrochen() {   # Netz weg o. Ä.: der Takt versucht es weiter, gemeldet wird erst nach einem Tag ohne Fortschritt
  log "$(txt '%s Wird automatisch fortgesetzt.' "$1")"
  if [ -z "$(find "$STATUS_DIR/cloud-voran" "$STATUS_DIR/cloud-gewarnt" -mmin -1440 2>/dev/null)" ]; then
    touch "$STATUS_DIR/cloud-gewarnt"
    melden fehler "$(txt 'Die Sicherung in die Cloud kommt seit einem Tag nicht voran: %s' "$1")"
  fi
  exit 1
}

weitere_vergleiche() {   # weitere_vergleiche GRENZE: für die Cloud alles außer ihrem eigenen Vergleich: was beim Umzug eigenständig blieb (archiv_umziehen) und was sie von Platten
  # übernahm (archiv_mitnehmen), auch unter deren Quellnamen. Platten erledigen das in vergleiche_nachholen
  local f q NEU_STAND="" NACHHOLEN=1
  for f in "$(archiv_ort)/vergleich-offen-"*; do
    if [ ! -e "$f" ] || [ "${f##*/}" = vergleich-offen-cloud ]; then continue; fi
    q="${f##*-}"; vergleichen "$q" "" "$([ "$q" != cloud ] || echo "$1")" "$f"
  done
}

cloud_vergleichen() {   # cloud_vergleichen ALTER_STAND: gleiche Prüfung wie bei Platten, Grenze der großzügigsten Quelle
  local e grenze=0
  # Was gerade erst als harmlos bestätigt wurde, soll hier nicht noch einmal Alarm geben
  if [ "$STATUS_DIR/entwarnt" -nt "$STATUS_DIR/zuletzt-cloud" ]; then log "$(txt 'Nach der Entwarnung entfällt der Vergleich dieses Mal.')"; rm -f "$(archiv_ort)/vergleich-offen-cloud" "$(archiv_ort)/vergleich-offen-weitere"*-cloud; return 0; fi
  for e in "${QUELLEN[@]}"; do
    quelle_lesen "${e%%|*}"
    if [ "${Q_GRENZE:-0}" -gt "$grenze" ]; then grenze="$Q_GRENZE"; fi
  done
  vergleichen cloud "$1" "$grenze"
  weitere_vergleiche "$grenze"
}

cloud_luecken() {   # Ordner aus cloud.txt, die es gerade nicht gibt. liste_lesen lässt sie weg.
  # Waren sie im letzten vollständigen Stand noch dabei, ist der neue nicht vollständig. Sonst gab es sie dort nie, dann reicht ein Hinweis.
  # Verglichen wird mit der Liste, die restic gleich bekommt. Ein zweiter Blick auf die Platte könnte inzwischen anders ausfallen.
  local da rc=0 dabei=0 WEG
  fehlende_suchen cloud.txt "$TMP/cloud"
  [ ${#WEG[@]} -gt 0 ] || return 0
  # Ohne diese Liste bliebe offen, ob etwas fehlt. Dann lieber gleich noch einmal versuchen als eine Lücke bestätigen.
  # Fehlen nur einzelne Stände in der Liste, kann das ein Schaden sein, der bleibt: weiter sichern, aber im Zweifel als unvollständig.
  da="$(staende_lesen --no-lock --host "$(uname -n)")" || rc=$?
  [ "$rc" != 1 ] || cloud_unterbrochen "$(txt 'Cloudarchiv nicht erreichbar: %s.' "$(tail -n 2 "$TMP/staende-fehler")")"
  printf '%s\n' "$da" | zuletzt_dabei cloud letzter "${WEG[@]}" || dabei=$?
  if [ "$rc" = 2 ]; then
    LUECKE=cloud
    hinweis "$(txt '⚠️ In der Cloud fehlen diesmal Ordner: %s. Ob sie zuletzt noch dabei waren, ist nicht feststellbar, weil sich einzelne Stände nicht lesen lassen. Der neue Stand gilt deshalb als unvollständig' "$(printf '%s, ' "${WEG[@]}" | sed 's/, $//')")"
  elif [ "$dabei" != 5 ]; then
    LUECKE=cloud
    hinweis "$(txt '⚠️ In der Cloud fehlen diesmal Ordner, die zuletzt noch dabei waren: %s. Der neue Stand gilt deshalb als unvollständig. Gibt es sie absichtlich nicht mehr, nimm sie aus der Cloud-Auswahl' "$(printf '%s, ' "${WEG[@]}" | sed 's/, $//')")"
  else
    hinweis "$(txt 'Nicht in der Cloud, weil es diese Ordner nicht gibt: %s. Bitte die Cloud-Auswahl prüfen' "$(printf '%s, ' "${WEG[@]}" | sed 's/, $//')")"
  fi
}

cloud_aufbewahren() { mit_pruefsperre cloud_aufbewahren_jetzt; }

cloud_aufbewahren_jetzt() {   # nur wenn ausdrücklich eingestellt, sonst wird in der Cloud nie etwas gelöscht
  [ ${#CLOUD_BEHALTEN[@]} -gt 0 ] || return 0
  aufraeumen cloud "${CLOUD_BEHALTEN[@]}"
  # Vermerke aus der Zeit ohne Aufbewahrung, deren Stand es nicht mehr gibt
  local ids
  loeschen_erlaubt && loeschliste --no-lock || return 0      # sonst sähe ein nicht lesbarer Stand wie ein gelöschter aus
  mapfile -t ids < <(python3 -Ic 'import json,sys
alle = json.load(sys.stdin) or []
da = {s["id"] for s in alle}
print(*[s["id"] for s in alle if len(t := s.get("tags") or []) == 1 and t[0].startswith("vollstaendig-") and t[0][13:] not in da], sep="\n")' \
    2>/dev/null < <(printf '%s\n' "$LOESCH_LISTE") | grep .)
  if [ ${#ids[@]} -gt 0 ] && loeschen_erlaubt; then restic forget --quiet --retry-lock 1m "${ids[@]}" || log "$(txt 'Alte Vermerke bleiben vorerst stehen.')"; fi
}

cloud_gewechselt() {   # andere Adresse. Ob dort auch ein anderes Archiv liegt, zeigt sich erst beim Öffnen (archiv_erkennen). Bis dahin bleibt jede Sperre
  local merker="$STATUS_DIR/cloud-angelegt"
  local da; [ -s "$merker" ] && da="$(cat "$merker")" && [ "$da" != "$(cloud_kennung)" ] || return 0      # leer: von Testversion 17 oder älter
  rm -f "$merker" "$STATUS_DIR"/{zuletzt-cloud,aufgeraeumt-cloud}
}

lauf_cloud() {
  local CLOUD_TEIL="" CLOUD_OPT neu=1 vorher platz
  if cloud_pausiert; then log "$(txt 'Die Cloudsicherung ist pausiert.')"; exit 3; fi   # 3: für botschaft.py
  rm -f "$ANZEIGE/cloud-pause"
  OFFEN="$ANZEIGE/cloud-unfertig"
  cloud_vorbereiten || platz_fehlt
  # Solange cloud-unfertig da ist, versucht es der Takt (sicherung-cloud-takt) weiter
  if [ -s "$ANZEIGE/cloud-wartet" ]; then   # schreibt der Helfer: Akkubetrieb oder getaktetes Netz
    log "$(txt 'Die Cloudsicherung wartet: %s.' "$(cat "$ANZEIGE/cloud-wartet")")"
    [ -e "$ANZEIGE/cloud-unfertig" ] || touch "$STATUS_DIR/cloud-voran"
    touch "$ANZEIGE/cloud-unfertig"; exit 3
  fi
  if [ -n "$(laufwerke_fuer cloud)" ] && ! laufwerke_da cloud; then
    [ -e "$ANZEIGE/cloud-unfertig" ] || touch "$STATUS_DIR/cloud-voran"
    touch "$ANZEIGE/cloud-unfertig"
  fi
  warte_auf cloud "$(txt 'Die Sicherung in die Cloud')"
  nur_einmal -cloud
  rm -f "$STATUS_DIR/cloud-limit"      # vom vorigen Lauf. Der Takt hielte es sonst für das jetzige und startete schon das Vorbereiten neu
  ZIELNAME=cloud; FORT="$ANZEIGE/fortschritt-cloud.json"; phase "$(txt 'Bereite vor')"; vorbereiten
  koeder_pruefen
  if [ -e "$ALARM" ]; then abbruch "$(txt 'Offener Alarm, es wird nichts in die Cloud geladen.')"; fi
  vorsicherung_uebernehmen cloud
  liste_lesen cloud.txt > "$TMP/cloud" || platz_fehlt
  [ -s "$TMP/cloud" ] || abbruch "$(txt 'cloud.txt enthält keine vorhandenen Pfade.')"
  # Solange diese Datei da ist, setzt der Takt (sicherung-cloud-takt) einen unterbrochenen Lauf fort
  if [ -e "$ANZEIGE/cloud-unfertig" ]; then neu=""; else touch "$STATUS_DIR/cloud-voran"; fi
  touch "$ANZEIGE/cloud-unfertig"
  cloud_gewechselt
  phase "$(txt 'Verbinde mit dem Cloudspeicher')"
  archiv_erkennen; platz=$?
  if [ "$platz" = 2 ]; then platz_fehlt; fi
  if [ "$platz" = 3 ]; then cloud_unterbrochen "$(txt 'Ein Auftrag läuft noch, der vor dem letzten Update von Restwell begonnen hat. Danach geht es wieder.')"; fi
  if [ "$platz" != 0 ]; then
    # Nur beim allerersten Mal anlegen, nicht bei einer Netzstörung.
    if [ -e "$STATUS_DIR/cloud-angelegt" ]; then
      cloud_unterbrochen "$(txt 'Cloudarchiv nicht erreichbar: %s.' "$(tail -n 2 "$TMP/fehler")")"
    fi
    restic init || abbruch "$(txt 'Cloudarchiv konnte nicht angelegt werden.')"
    archiv_erkennen neu; platz=$?
    if [ "$platz" = 2 ]; then platz_fehlt; fi
    [ "$platz" = 0 ] || cloud_unterbrochen "$(txt 'Cloudarchiv nicht erreichbar: %s.' "$(tail -n 2 "$TMP/fehler")")"
  fi
  sperren_weg
  ablegen "$STATUS_DIR/cloud-angelegt" "$(cloud_kennung)" || true
  if [ -n "$neu" ]; then melden info "$(txt 'Sicherung in die Cloud läuft.')"; else log "$(txt 'Setze die Cloudsicherung fort.')"; fi
  netz_mounts "$TMP/cloud" > "$TMP/netz" || platz_fehlt      # sonst gingen eingehängte Netzordner mit in die Cloud
  if [ -s "$TMP/netz" ]; then log "$(txt 'Nicht mit in die Cloud, weil selbst aus dem Netz: %s' "$(paste -sd ' ' "$TMP/netz")")"; fi
  CLOUD_OPT=(--exclude-caches --iexclude-file "${AUSSCHLUSS:-$KONF_DIR/ausschluss.txt}" --exclude-file "$TMP/container"
    --exclude-file "$TMP/netz" --exclude-file "$TMP/fuse")
  bestaetigen
  phase "$(txt 'Lies die vorhandenen Sicherungsstände in der Cloud')"
  cloud_luecken
  vorher="$(letzter_stand cloud)"
  case $? in
    0) ;;
    2) vorher=unbekannt ;;      # einzelne Stände nicht lesbar
    *) cloud_unterbrochen "$(txt 'Cloudarchiv nicht erreichbar: %s.' "$(tail -n 2 "$TMP/staende-fehler")")" ;;
  esac
  if [ -z "$vorher" ]; then cloud_etappen
  else zwischenstaende cloud "${CLOUD_ETAPPE:-5368709120}" "$TMP/cloud" cloud_sichern "${CLOUD_OPT[@]}" --files-from-verbatim "$TMP/cloud"; fi
  unset FORTSCHRITT_GESAMT FORTSCHRITT_BASIS FORTSCHRITT_TEMPO FORTSCHRITT_FAKTOR
  if [ ${#FEHLER[@]} -eq 0 ]; then
    vergleich_merken cloud "$vorher" || platz_fehlt
    cloud_sichern cloud ${CLOUD_TEIL:+--parent "$CLOUD_TEIL"} "${CLOUD_OPT[@]}" --files-from-verbatim "$TMP/cloud"
    if [ ${#FEHLER[@]} -eq 0 ]; then cloud_vergleichen "$vorher"; fi
  fi
  if [ ${#FEHLER[@]} -eq 0 ]; then systemteil cloud_sichern; fi
  if [ ${#FEHLER[@]} -eq 0 ] && [ "$CLOUD_CONTAINER" = ja ]; then liste_luecken container container.txt; fi
  if [ ${#FEHLER[@]} -eq 0 ] && [ "$CLOUD_CONTAINER" = ja ] && [ -s "$TMP/container" ]; then
    cloud_sichern container --force --files-from-verbatim "$TMP/container"
  fi
  if [ ${#FEHLER[@]} -gt 0 ]; then cloud_unterbrochen "${FEHLER[*]}."; fi
  rm -f "$ANZEIGE/cloud-unfertig" "$ANZEIGE/cloud-trotzdem" "$STATUS_DIR/cloud-gewarnt"
  rm -f "$STATUS_DIR/zwischen-cloud-cloud"
  zwischenstaende_weg cloud
  cloud_aufbewahren
  phase "$(txt 'Frage den freien Platz in der Cloud ab')"
  platz="$(cloud_platz)"
  if [[ "$platz" == ⚠️* ]]; then HINWEISE+=("$(txt 'Cloudspeicher: %s' "$platz")"); fi
  abschluss "$(txt 'Cloudsicherung')" cloud
}

status() {   # status [cloud]. Rückgabe 1: Etwas ließ sich nicht zwischenspeichern. Dann bleibt die vorige Übersicht stehen, sonst hieße es zum Beispiel „nicht erreichbar“
  local e name da marke rc=0
  rm -f "$TMP/grund" "$TMP/wirt" "$TMP/cloud-rc" "$TMP/staende-fehler"
  { echo '[]' > "$TMP/snap" && : > "$TMP/platz"; } || return 1
  if [ "${1:-}" = cloud ]; then
    if [ -n "${CLOUD_ARCHIV:-}" ]; then
      # Alles zusammen dauert höchstens etwa drei Minuten: 140 Sekunden für restic, 30 für den freien Platz. restic selbst versucht es ohne Netz eine
      # Viertelstunde lang, und so lange stünde in der Übersicht ein alter Zustand
      ( cloud_vorbereiten || exit 1; rc=0; frist=$((SECONDS + ${CLOUD_FRIST:-140})); opt=("${CLOUD_VERBINDUNG[@]}")
        if [[ "$CLOUD_ARCHIV" == sftp:* ]]; then opt=(-o "sftp.args=-F $KONF_DIR/ssh/config -o BatchMode=yes -o ConnectTimeout=20"); fi
        # shellcheck disable=SC2033
        restic() { local rc=0 rest=$((frist - SECONDS)); [ "$rest" -gt 0 ] || { [ -e "$TMP/cloud-rc" ] || echo 124 > "$TMP/cloud-rc"; return 124; }
          timeout -k 5 "$rest" restic "${opt[@]}" "$@" || rc=$?; [ -e "$TMP/cloud-rc" ] || echo "$rc" > "$TMP/cloud-rc"; return "$rc"; }
        # Warum es nicht ging, in der Übersicht steht dazu Verständliches. 2: Die Verbindung steht, einzelne Stände ließen sich nicht lesen
        da="$(staende_lesen --no-lock --host "$(uname -n)")" || rc=$?
        if [ "$rc" = 0 ]; then printf '%s\n' "$da" > "$TMP/snap"; exit; fi
        if [ "$rc" = 2 ]; then [ "${da:0:3}" = '[{"' ] || da=null; echo liste > "$TMP/grund" && printf '%s\n' "$da" > "$TMP/snap"; exit; fi
        [ -s "$TMP/cloud-rc" ] && [ -s "$TMP/staende-fehler" ] || exit 1      # Ohne beides wäre der Grund geraten
        case "$(restic_grund "$(cat "$TMP/cloud-rc")" "$TMP/staende-fehler")" in
          10) echo '[]' > "$TMP/snap"; exit ;;      # noch kein Archiv
          12) echo passwort > "$TMP/grund" ;;
          *) echo verbindung > "$TMP/grund" ;; esac && echo null > "$TMP/snap" ) || return 1
      # Scheitert nur das, ist die Cloud trotzdem erreichbar
      if [ "$(cat "$TMP/snap")" != null ]; then da="$(cloud_vorbereiten && PLATZ_FRIST=30 && cloud_platz)"; printf '%s\n' "$da" > "$TMP/platz" || return 1; fi
      da="$(cloud_wirt)"; printf '%s\n' "$da" > "$TMP/wirt" || return 1
    else echo '"aus"' > "$TMP/snap" || return 1; fi
  elif [ -z "$I_NAME" ]; then echo '"aus"' > "$TMP/snap" || return 1
  elif innen_da; then
    if [ -f "$INNEN/config" ]; then
      da="$(RESTIC_REPOSITORY="$INNEN" staende_lesen --no-lock)" || rc=$?
      if [ "$rc" != 0 ] && [ "${da:0:3}" != '[{"' ]; then da=null; fi
      printf '%s\n' "$da" > "$TMP/snap" || return 1
    fi
    da="$(df -h "$INNEN" | platz)"; printf '%s\n' "$da" > "$TMP/platz" || return 1
  else echo null > "$TMP/snap" || return 1; fi
  # ob eine Platte gerade steckt, ergänzt sicherung.sh; der Dienst sieht keine Geräte
  { printf '%s\n' "${QUELLEN[@]}" > "$TMP/quellen" && : > "$TMP/externe"; } || return 1
  da="$(staende_zeiten < "$TMP/snap" 2>/dev/null)" || da='{"quellen": {}, "unvollstaendig": {}}'
  printf '%s\n' "$da" > "$TMP/zeiten" || return 1
  for e in "${EXTERNE[@]}"; do
    name="${e%%|*}"
    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$name" "$(cut -d'|' -f2 <<< "$e")" "${e##*|}" "" \
      "$(zuletzt "extern-$name")" "$(cat "$STATUS_DIR/platz-extern-$name" 2>/dev/null)" \
      "$(teilweise "extern-$name")" "$(cat "$(gemerkt "extern-$name" beschaedigt)" 2>/dev/null)" \
      "$([ ! -s "$(gemerkt "extern-$name" unbestaetigt)" ] || echo ja)" >> "$TMP/externe" || return 1
  done
  marke="$(gemerkt "$([ "${1:-}" = cloud ] && echo cloud || echo taeglich)" beschaedigt)"
  : > "$TMP/beschaedigt" || return 1
  if [ -e "$marke" ]; then cat "$marke" > "$TMP/beschaedigt" || return 1; fi
  # Wohin der eingerichtete SFTP-Zugang führt (ohne Geheimnisse)
  da="$(awk '$1=="HostName"{h=$2} $1=="User"{u=$2} $1=="Port"{p=$2} END{if (h) print u, h, p}' "$KONF_DIR/ssh/config" 2>/dev/null)"
  printf '%s\n' "$da" > "$TMP/zugang" || return 1
  python3 - "$TMP" "$ALARM" "$SYSTEMTEIL/stand" "${ERINNERN_TAGE:-14}" "$TELEGRAM_KONF" "$I_NAME" "$I_ART" "$I_WO" "$I_QUELLEN" "$STATUS_DIR" "$ARCHIV_NAME" <<'PY'
import json, os, sys
t, alarm, stand, tage, tg, i_name, i_art, i_wo, i_quellen, merk, archiv_name = sys.argv[1:]
lies = lambda p: open(p, encoding="utf-8", errors="replace").read() if os.path.exists(p) else ""
snap = json.loads(lies(t + "/snap") or "null")
# Eigene Laufwerke, die nirgends gesichert werden. Was eine Quelle ist, hat der Benutzer hier bewusst abgewählt. Das eigene Archiv kann noch in einem älteren Vermerk stehen
egal = {z.split("|")[1] for z in lies(t + "/quellen").splitlines() if "|" in z} | ({i_wo.rstrip("/") + "/" + archiv_name} if i_art == "ort" else set())
fehlt = lambda ziel, quellen: sorted({z for q in quellen for z in lies(f"{merk}/ausgelassen-{ziel}-{q}").splitlines()} - egal)
zeiten = json.loads(lies(t + "/zeiten"))
ext = []
for z in lies(t + "/externe").splitlines():
    name, uuid, q, da, zuletzt, platz, halb, kaputt, offen = (z.split("\t") + [""] * 9)[:9]
    ext.append({"name": name, "partuuid": uuid, "quellen": q.split(), "angesteckt": bool(da), "zuletzt": zuletzt,
                "unvollstaendig": halb.split(), "beschaedigt": kaputt, "ausstehend": bool(offen), "nicht_dabei": fehlt("extern-" + name, q.split()),
                "platz": [int(x) for x in platz.split()] if platz.strip() else None})
json.dump({"erreichbar": snap is not None, "grund": lies(t + "/grund").strip(), "wirt": lies(t + "/wirt").strip(), "eingerichtet": snap != "aus", **zeiten,
           "platz": lies(t + "/platz").strip(), "beschaedigt": lies(t + "/beschaedigt").strip(), "externe": ext, "erinnern_tage": int(tage),
           "moeglich": [z.split("|")[:2] for z in lies(t + "/quellen").splitlines() if "|" in z],
           "intern": {"name": i_name, "art": i_art, "wo": i_wo, "quellen": i_quellen.split(), "nicht_dabei": fehlt("taeglich", i_quellen.split())} if i_name else None,
           "alarm": lies(alarm), "system": lies(stand).strip(), "telegram": os.path.exists(tg),
           "zugang": lies(t + "/zugang").split()},
          sys.stdout, ensure_ascii=False)
PY
}

entwarnung() {
  [ -e "$ALARM" ] || return 0
  mv "$ALARM" "$STATUS_DIR/alarm-erledigt-$(date +%Y%m%d-%H%M%S)"
  koeder_erfassen
  touch "$STATUS_DIR/entwarnt"
  rm -f "$STATUS_DIR"/vergleich-offen-* "$STATUS_DIR"/archive/*/vergleich-offen-*      # Was bis hierher geschah, ist damit als harmlos bestätigt
  sag 'Alarm aufgehoben.'
}

pruefen() {   # pruefen ZIEL [alles]; ohne "alles" nur eine Stichprobe der Daten
  ZIELNAME="$1" sperren_weg      # sonst sähe eine alte Sperre wie ein Fehler im Archiv aus
  local rc=0 opt STICHPROBE
  if [ "${2:-}" != alles ]; then
    opt=(stichprobe="$(if [ "$1" = cloud ]; then echo 500; else echo 5000; fi)")      # aus der Cloud muss es heruntergeladen werden
  else
    opt=(--read-data)
    log "$(txt 'Lese das ganze Archiv ein und vergleiche alle Prüfsummen. Das kann Stunden dauern.')"
  fi
  archiv_pruefen "${opt[@]}" || rc=$?
  case "$rc" in
    0) if [ "${2:-}" = alles ]; then sag 'BESTANDEN: Das ganze Archiv ist lesbar und unbeschädigt.'; else sag 'BESTANDEN: Die Stichprobe ist lesbar und unbeschädigt.'; fi ;;
    1) sag 'FEHLER im Archiv, bitte nichts Altes löschen!' ;;
    *) sag 'NICHT GEPRÜFT, über den Zustand des Archivs sagt das nichts: %s' "$PRUEF_GRUND" ;;
  esac
  return "$rc"
}

probe() {   # probe ZIEL [ORDNER]: Ordner zurückholen und mit dem Original vergleichen
  local quelle tag brauche frei
  quelle_lesen home
  quelle="$(readlink -f -- "${2:-$(heimordner "$Q_PFAD" DOCUMENTS Dokumente)}")"
  [ -d "$quelle" ] || abbruch "$(txt '%s gibt es nicht.' "$quelle")"
  # die Quelle, die am genauesten passt und auf diesem Ziel auch gesichert wird
  local e name pfad lang=0
  tag=""
  for e in "${QUELLEN[@]}"; do
    IFS='|' read -r name pfad _ <<< "$e"
    if [[ "$quelle/" == "$pfad"/* && " ${EXTERN_QUELLEN:-$I_QUELLEN} " == *" $name "* ]] && [ ${#pfad} -gt "$lang" ]; then tag="$name"; lang=${#pfad}; fi
  done
  [ "$RESTIC_REPOSITORY" != "${CLOUD_ARCHIV:-}" ] || tag=cloud
  [ -n "$tag" ] || abbruch "$(txt '%s wird auf diesem Ziel nicht gesichert.' "$quelle")"
  probe_anfangen || abbruch "$(txt 'Restwell holt seit 30 Minuten etwas anderes aus einem Archiv. Bitte versuche es später noch einmal.')"
  brauche="$(du -sk "$quelle" | cut -f1)"; frei="$(df -k --output=avail /var/lib/sicherung | tail -n 1)"
  [ $((brauche + 5000000)) -lt "$frei" ] \
    || abbruch "$(txt 'Für %s ist nicht genug Platz auf der Systemplatte. Bitte einen kleineren Ordner nehmen.' "$quelle")"
  PROBE="$(mktemp -d "$PROBE_ORT/XXXXXX")"
  restic restore latest --tag "$tag" --include "$(printf '%s' "$quelle" | sed 's/[][*?\\]/\\&/g')" --target "$PROBE" \
    || abbruch "$(txt 'Test-Wiederherstellung fehlgeschlagen.')"
  [ -d "$PROBE$quelle" ] || abbruch "$(txt '%s ist in diesem Archiv nicht enthalten.' "$quelle")"
  if diff -r --no-dereference "$quelle" "$PROBE$quelle"; then
    sag 'Test bestanden: %s stimmt vollständig überein (%s Dateien).' "$quelle" "$(find "$PROBE$quelle" -type f | wc -l)"
  else
    sag 'Es gibt Unterschiede (siehe oben). Normal ist das nur bei Dateien, die seit der'
    sag 'Sicherung geändert wurden oder in ausschluss.txt stehen.'; return 1
  fi
}

cloud_test() {   # Verbindung prüfen, ohne etwas anzulegen
  local rc=0 opt
  cloud_vorbereiten || abbruch "$(txt 'Der eingerichtete Cloud-Zugang ließ sich nicht übernehmen, meist weil die Systemplatte voll ist. Schaffe dort Platz und versuche es noch einmal.')"
  opt=("${CLOUD_VERBINDUNG[@]}")
  if [[ "$CLOUD_ARCHIV" == sftp:* ]]; then opt=(-o "sftp.args=-F $KONF_DIR/ssh/config -o BatchMode=yes -o ConnectTimeout=20"); fi
  # mit Zeitgrenze, restic selbst versucht es sonst eine Viertelstunde lang
  # shellcheck disable=SC2033
  timeout 60 restic "${opt[@]}" cat config --no-lock >/dev/null 2>"$TMP/fehler" || rc=$?
  case "$(restic_grund "$rc" "$TMP/fehler")" in
    0) sag 'Die Verbindung steht. Dort liegt schon ein Archiv, und das Passwort passt.' ;;
    10) sag 'Die Verbindung steht. Dort liegt noch kein Archiv, es wird bei der ersten Sicherung angelegt.' ;;
    12) sag 'Die Verbindung steht, aber das Archiv dort hat ein anderes Passwort.'; return 1 ;;
    *) cat "$TMP/fehler"; sag 'Keine Verbindung.'; return 1 ;;
  esac
}

zugriff() {   # Selbsttest für sicherung.sh schutz: kann der Dienst alles Nötige, und nur das?
  local rc=0 p
  ja() { if "${@:2}" 2>/dev/null; then echo "✅ $1"; else echo "❌ $1"; rc=1; fi; }
  nein() { if "${@:2}" 2>/dev/null; then echo "❌ $1"; rc=1; else echo "✅ $1"; fi; }
  quelle_lesen home
  ja "$(txt 'Dienst kann das Home lesen')" test -r "$Q_PFAD/.bashrc" -o -r "$Q_PFAD/."
  while IFS= read -r p; do
    [ -d "$p" ] && nein "$(txt 'Dienst kann in %s nichts ändern' "$p")" touch "$p/.sicherung-schreibtest"
  done < <( (for p in "${QUELLEN[@]}"; do cut -d'|' -f2 <<< "$p"; done; if [ "$I_ART" = ort ]; then echo "$I_WO"; fi; printf '%s\n' /etc /usr/local/lib/sicherung) | awk '!da[$0]++')
  if innen_da; then ja "$(txt 'Dienst kann ins Archiv auf der internen Platte schreiben')" test -w "$INNEN"; fi
  nein "$(txt 'Dienst läuft nicht als root')" test "$(id -u)" -eq 0
  return "$rc"
}

status_ablegen() {   # status_ablegen [cloud]: Mehrere Läufe dürfen das zugleich tun. Jeder schreibt für sich, und es gilt, wer zuletzt nachzusehen begann
  local d="$ANZEIGE/status${1:+-$1}.json" neu beginn zuvor rc=0
  find "$ANZEIGE" -maxdepth 1 -name '.status.*' -mmin +60 -delete 2>/dev/null      # Reste nach einem Stromausfall
  neu="$(mktemp "$ANZEIGE/.status.XXXXXX")" || return 1
  beginn="$(date +%s%N)"
  if ! status "${1:-}" > "$neu" || ! chmod 640 "$neu"; then rm -f "$neu"; return 1; fi
  { flock -w 30 8 || rc=1
    zuvor="$(cat "$STATUS_DIR/status-beginn${1:+-$1}" 2>/dev/null)"; [[ "$zuvor" =~ ^[0-9]+$ ]] || zuvor=0
    if [ "$zuvor" -gt "$(date +%s%N)" ]; then zuvor=0; fi      # die Uhr wurde zurückgestellt
    if [ "$rc" = 0 ] && [ "$beginn" -ge "$zuvor" ]; then mv "$neu" "$d" && echo "$beginn" > "$STATUS_DIR/status-beginn${1:+-$1}" || rc=1; fi
  } 8>> "$STATUS_DIR/status-sperre"
  rm -f "$neu"
  return "$rc"
}

danach() {   # danach BEFEHL...: ausführen und den angezeigten Zustand auffrischen
  local rc
  "$@"; rc=$?
  if [ -n "$FORT" ]; then rm -f "$FORT" "$FORT.neu"; fi
  status_ablegen
  if [ "$1" = lauf_cloud ]; then status_ablegen cloud; fi
  return "$rc"
}

case "${1:-}" in
  taeglich) FERN=1; danach lauf_taeglich ;;
  vorab)    FERN=1; danach lauf_vorab ;;
  extern)   FERN=1; danach lauf_extern "${2:-}" ;;
  cloud)    FERN=1; danach lauf_cloud ;;
  bericht)  danach lauf_bericht ;;
  status)   status_ablegen "${2:-}"; exit ;;
  liste)    ziel "${2:-}"; restic snapshots --no-lock ;;
  probe)    ziel "${2:-}"; probe "${2:-}" "${3:-}" ;;
  pruefen)  ziel "${2:-}"; pruefen "${2:-}" "${3:-}"; rc=$?
    if [ "$2" = cloud ]; then status_ablegen cloud; else status_ablegen; fi; exit "$rc" ;;
  schluessel)     ziel "${2:-}"; restic key list ;;
  schluessel-neu) ziel "${2:-}"; restic key add ;;
  schluessel-weg) ziel "${2:-}"; restic key remove --retry-lock 1m "${3:-}" ;;
  cloud-test) cloud_test; rc=$?
    if [ "$rc" = 0 ]; then status_ablegen cloud; fi; exit "$rc" ;;      # sonst stünde in der Übersicht weiter „Nicht erreichbar“
  entwarnung) entwarnung; status_ablegen ;;
  zugriff)  zugriff ;;
  sitzung)  ziel "${2:-}" >&2
    zusatz=(); if [ "$RESTIC_REPOSITORY" = "${CLOUD_ARCHIV:-}" ]; then zusatz=("${CLOUD_VERBINDUNG[@]}"); fi
    if [ "${3:-}" = schluessel ]; then zusatz=(--schluessel "${zusatz[@]}"); fi
    python3 -I "$LIB/sitzung.py" "${zusatz[@]}" ;;
  rechner)   # rechner ZIEL: Auftrag von stdin, siehe rechner.py. Zusätzliche Rechte und der Zielordner kommen nur beim Holen dazu, vom Verwalter. Das Archiv kann er nur lesen
    ziel "${2:-}" lesen >&2
    zusatz=(); if [ "$RESTIC_REPOSITORY" = "${CLOUD_ARCHIV:-}" ]; then zusatz=("${CLOUD_VERBINDUNG[@]}"); fi
    python3 -I "$LIB/rechner.py" arbeiten -- "${zusatz[@]}" ;;
  ausgeben)  # ausgeben ZIEL QUELLE STAND PFAD...: als tar auf die Standardausgabe, für benutzer-holen in verwalten.sh
    ziel "${2:-}" >&2; stand="${4:-}"
    if [ -z "$stand" ]; then stand="$(letzter_stand "$3")" || stand=""; [ -n "$stand" ] || abbruch "$(txt 'Es gibt noch keinen Stand von "%s".' "$3")" >&2; fi
    zusatz=(); if [ "$RESTIC_REPOSITORY" = "${CLOUD_ARCHIV:-}" ]; then zusatz=("${CLOUD_VERBINDUNG[@]}"); fi
    python3 -I "$LIB/sitzung.py" --tar "$stand" "${@:5}" -- "${zusatz[@]}" ;;
  zurueck-liste)      # zurueck-liste ZIEL [STAND [SYSTEMSTAND]]: Stände, oder was ein Stand an Einstellungen enthält, und die Ausschlusslisten von damals
    ziel "${2:-}" >&2
    if [ -z "${3:-}" ]; then restic snapshots --no-lock --json; exit; fi
    quelle_lesen home
    # Klappt etwas nicht, dann lieber gar keine Antwort: Mit einer lückenhaften Liste sähe alles Fehlende neu aus
    oben="$(restic ls --no-lock --json "$3" "$Q_PFAD")" || exit 1
    printf '%s\n' "$oben"
    mapfile -d '' -t ordner < <(printf '%s\n' "$oben" | python3 -I "$LIB/zurueckdrehen.py" ordner "$Q_PFAD" && printf 'ganz\0')
    [ "${ordner[-1]:-}" = ganz ] || exit 1
    unset "ordner[-1]"
    for o in "${ordner[@]}"; do restic ls --no-lock --json --recursive "$3" "$o" 2>/dev/null || exit 1; done      # Fehlt ein Ordner, ist das kein Fehler
    # Vermerkt sind die Listen unter der Kennung beim Sichern. Durch das Bestätigen hat der Stand inzwischen vielleicht eine andere
    stand="$(restic cat snapshot --no-lock "$3" 2>/dev/null | python3 -Ic 'import json,sys; print(json.load(sys.stdin).get("original") or sys.argv[1])' "$3" 2>/dev/null)"
    { if [ -n "${4:-}" ]; then restic dump --no-lock "$4" "$SYSTEMTEIL/dateien.tar" 2>/dev/null; fi; } | python3 -I "$LIB/zurueckdrehen.py" listen "$STATUS_DIR/listen/${stand:-$3}"; exit 0 ;;
  zurueck-holen)      # zurueck-holen ZIEL STAND PFAD_IM_HOME...: als tar auf die Standardausgabe
    ziel "${2:-}" >&2; quelle_lesen home
    pfade=("${@:4}"); pfade=("${pfade[@]/#/$Q_PFAD/}")
    probe_anfangen || abbruch "$(txt 'Restwell holt seit 30 Minuten etwas anderes aus einem Archiv. Bitte versuche es später noch einmal.')" >&2
    restic ls --no-lock --json --recursive "$3" "${pfade[@]}" 2>/dev/null | python3 -I "$LIB/zurueckdrehen.py" passt-hin "$PROBE_ORT" \
      || abbruch "$(txt 'Auf der Systemplatte ist zu wenig Platz, um die Einstellungen aus dem Archiv zu holen, oder das Archiv antwortet nicht. Es wurde nichts geändert. Schaffe Platz und versuche es noch einmal.')" >&2
    PROBE="$(mktemp -d "$PROBE_ORT/XXXXXX")"; einschluss=()
    for p in "${@:4}"; do einschluss+=(--include "$(printf '%s' "$Q_PFAD/$p" | sed 's/[][*?\\]/\\&/g')"); done
    # In einem Durchgang, denn einzeln müsste restic jedes Mal das Verzeichnis des ganzen Archivs lesen
    restic restore --quiet --no-lock "$3" "${einschluss[@]}" --target "$PROBE" > "$PROBE/meldungen" 2>&1 \
      || { cat "$PROBE/meldungen" >&2; abbruch "$(txt 'Das Holen aus dem Archiv hat nicht geklappt.')" >&2; }
    # Ausgepackt gehört hier alles dem Dienst. Zu welcher Gruppe es damals gehörte, steht nur im Archiv und kommt als erste Zeile vor das tar
    muster=(); for p in "${@:4}"; do muster+=("$(printf '%s' "$Q_PFAD/$p" | sed 's/[][*?\\]/\\&/g')"); done
    restic find --json --no-lock -s "$3" "${muster[@]}" 2> "$PROBE/meldungen" | python3 -I "$LIB/zurueckdrehen.py" gruppen "$Q_PFAD" > "$PROBE/gruppen" \
      || { cat "$PROBE/meldungen" >&2; abbruch "$(txt 'Das Holen aus dem Archiv hat nicht geklappt.')" >&2; }
    cat "$PROBE/gruppen"
    tar -c --acls --xattrs -C "$PROBE$Q_PFAD" . ;;
  zurueck-system)     # zurueck-system ZIEL STAND: die eingesammelten Systemdateien als tar
    ziel "${2:-}" >&2; restic dump --no-lock "$3" "$SYSTEMTEIL/dateien.tar" ;;
  *) sed -n '2,7p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
