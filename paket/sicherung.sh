#!/usr/bin/env bash
# Befehle für dich. Gibt nur Aufträge, gesichert wird im Dienst (dienst.sh). Die Übersicht steht in hilfe().
set -uo pipefail

KONF_DIR=/etc/sicherung
ANZEIGE=/var/lib/sicherung/anzeige
LIB=/usr/local/lib/sicherung
HELFER=/usr/local/sbin/sicherung-helfer
VERWALTEN=/usr/local/sbin/sicherung-verwalten
EIGENES="${XDG_STATE_HOME:-$HOME/.local/state}/sicherung"
TELEGRAM_API="${TELEGRAM_API:-https://api.telegram.org}"
# shellcheck source=texte.sh
source "$LIB/texte.sh"
[ "$(id -u)" -ne 0 ] || { sag 'Bitte ohne sudo starten.' >&2; exit 1; }
# shellcheck source=sicherung.conf
source "$KONF_DIR/sicherung.conf" || { sag 'Noch nicht eingerichtet: install.sh starten' >&2; exit 1; }
# shellcheck source=gemeinsam.sh
source "$LIB/gemeinsam.sh"
mkdir -p "$EIGENES"

log() { printf '%s  %s\n' "$(date '+%F %T')" "$*"; }
hilfe() {
  sag 'Datensicherung mit restic: Bedienung. Läuft ohne besondere Rechte. Gesichert wird vom
Dienst "sicherung" (dienst.sh), dieses Skript gibt ihm nur Aufträge.

Ohne Passwort:
  sicherung.sh einrichten      Assistent: was, wohin, Passwort (auch in der Oberfläche)
  sicherung.sh taeglich        auf die interne Platte, falls eine eingerichtet ist
  sicherung.sh extern [NAME]   auf eine externe Platte (ohne NAME: die angesteckte)
  sicherung.sh cloud           Auswahl aus cloud.txt in die Cloud
  sicherung.sh cloud-pause [MINUTEN]   Upload anhalten, ohne Angabe bis cloud-weiter
  sicherung.sh cloud-weiter    Upload fortsetzen
  sicherung.sh cloud-nachsehen sehen, ob Internet und Cloudspeicher gerade erreichbar sind
  sicherung.sh abbrechen ZIEL  laufende Sicherung abbrechen
  sicherung.sh bericht         Wochenbericht jetzt erstellen (und per Telegram schicken)
  sicherung.sh cloud-groesse   zeigt, wie groß die Auswahl für die Cloud ist
  sicherung.sh suchen          abgeschaltete, noch steckende Platte wieder anmelden
  sicherung.sh alarm           offenen Alarm anzeigen
  sicherung.sh platten         Platten und mögliche Quellen zeigen
  sicherung.sh schutz          prüfen, ob Dienst, Skripte und Passwort geschützt sind
  sicherung.sh protokoll [AUFTRAG] [ausfuehrlich]   was die Dienste gemeldet haben, auf Wunsch mit jedem Schritt
                               AUFTRAG: taeglich, extern, cloud, bericht oder alle
  sicherung.sh fassung         installierte Fassung zeigen
Mit deinem Linux-Passwort:
  sicherung.sh liste   [ZIEL]  vorhandene Stände zeigen
  sicherung.sh oeffnen [ZIEL]  Stände als Ordner einhängen und durchsehen
  sicherung.sh probe   [ZIEL [ORDNER]]  Test-Wiederherstellung mit Vergleich
  sicherung.sh pruefen [ZIEL [alles]]   Archiv prüfen, einen Teil davon (oder alles) einlesen
  sicherung.sh schluessel [ZIEL]        Passwörter des Archivs auflisten (nur Kennungen)
  sicherung.sh schluessel-neu [ZIEL]    ein weiteres Passwort für das Archiv festlegen
  sicherung.sh schluessel-weg ZIEL KENNUNG   ein Passwort aus dem Archiv entfernen
  sicherung.sh entwarnung      Alarm nach eigener Prüfung aufheben
  sicherung.sh notfallblatt    Notfallblatt mit deinem Passwort drucken
  sicherung.sh sprache [KÜRZEL]         Sprachen zeigen oder umstellen, z. B. de oder en
  sicherung.sh telegram        Telegram-Bot einrichten
  sicherung.sh update          neue Fassung suchen, Änderungen zeigen und auf Wunsch installieren
  sicherung.sh deinstallieren  Restwell entfernen. Archive bleiben immer liegen
  sicherung.sh platte-neu NAME SERIENNUMMER QUELLE...    formatieren (LÖSCHT ALLES) und eintragen
  sicherung.sh platte-aufnehmen NAME PARTUUID QUELLE...  unverändert eintragen
  sicherung.sh platte-quellen NAME QUELLE...  ändern, was auf die Platte kommt
  sicherung.sh platte-entfernen NAME          nur den Eintrag entfernen
  sicherung.sh ordner-neu NAME PFAD           eigenen Ordner als Quelle anlegen
  sicherung.sh ordner-weg NAME                Quelle wieder austragen
  sicherung.sh benutzer        andere Benutzer dieses Rechners und ob sie mitgesichert werden (ohne Passwort)
  sicherung.sh benutzer-neu NAME              das Home dieses Benutzers mitsichern
  sicherung.sh benutzer-ohne NAME             nicht oder nicht mehr mitsichern, auch nicht in die Cloud. Vorhandene Stände bleiben
  sicherung.sh benutzer-holen NAME ZIEL PFAD [STAND]   seine Dateien in einen neuen Ordner in seinem Home zurückholen
                               PFAD: innerhalb seines Homes, ein Punkt steht für alles. STAND: Kennung aus "liste"
  sicherung.sh rechner-zurueckholen [ZIEL]    alles zeigen, was eine Sicherung enthält, auch von anderen Laufwerken, und es in einen neuen Ordner holen
  sicherung.sh zurueckdrehen [ZIEL]           Einstellungen von Programmen und Desktop auf einen früheren Stand bringen (experimentell)
  sicherung.sh zurueckdrehen-rueckgaengig [NUMMER]     rückgängig machen oder wieder anwenden, ohne NUMMER das letzte Zurückdrehen
  sicherung.sh zurueckdrehen-ablage           was beim Zurückdrehen beiseitegelegt wurde, mit NUMMER (ohne Passwort)
  sicherung.sh zurueckdrehen-herausholen NUMMER        Beiseitegelegtes zum Nachsehen in einen neuen Ordner kopieren
  sicherung.sh zurueckdrehen-loeschen NUMMER           Beiseitegelegtes endgültig löschen
  sicherung.sh zurueckdrehen-verwerfen        doch nicht, solange noch nicht neu gestartet wurde
  sicherung.sh zurueckdrehen-nochmal          nach einem gescheiterten Austausch beim nächsten Neustart noch einmal versuchen
  sicherung.sh zurueckdrehen-reparieren       wenn Restwell „Reparatur nötig“ meldet
  sicherung.sh zurueckdrehen-bestaetigen      deine Einstellungen sind in Ordnung, wenn Restwell danach fragt
  sicherung.sh zurueckdrehen-lage             was vorgemerkt oder zurückgedreht ist (ohne Passwort)
  sicherung.sh intern-setzen NAME WO QUELLE...  interne Platte eintragen oder ändern
                               WO: PARTUUID, Einhängepunkt oder das Wort system (Systemplatte)
  sicherung.sh intern-neu NAME SERIENNUMMER QUELLE...    interne Platte formatieren (LÖSCHT ALLES) und eintragen
  sicherung.sh intern-weg      interne Platte austragen, das Archiv bleibt liegen
  sicherung.sh intern-loesen   Archiv freigeben, um die interne Platte auszuhängen
  sicherung.sh rclone-liste    vorhandene rclone-Zugänge, z. B. für Google Drive
  sicherung.sh rclone-uebernehmen NAME [ORDNER]   einen davon für die Cloudsicherung benutzen
  sicherung.sh rclone-neu      neuer Zugang zu Google Drive, der nur eigene Dateien sieht
  sicherung.sh sftp-neu        Zugang zu einer Hetzner Storage Box oder einem eigenen Server (SFTP)
  ZIEL: cloud oder der Name einer Platte. Ohne Angabe: interne Platte, sonst die erste externe'
  exit 2
}
helfer() { sudo -n "$HELFER" "$@"; }

grafik() {   # Anzeige-Variablen holen, falls als Dienst gestartet
  [ -n "${WAYLAND_DISPLAY:-}${DISPLAY:-}" ] && return 0
  local z
  while read -r z; do
    case "$z" in WAYLAND_DISPLAY=*|DISPLAY=*|XAUTHORITY=*) export "${z?}";; esac
  done < <(systemctl --user show-environment 2>/dev/null)
  [ -n "${WAYLAND_DISPLAY:-}${DISPLAY:-}" ]
}

zeigen() {   # zeigen info|fehler TEXT
  if grafik && command -v notify-send >/dev/null; then
    if [ "$1" = fehler ]; then notify-send -u critical -a Restwell Restwell "$2"
    else notify-send -a Restwell Restwell "$2"; fi
  fi
}
abbruch() { log "$1" >&2; if [ ! -t 2 ]; then zeigen fehler "$1"; fi; exit 1; }

mit_passwort() {   # im Terminal über sudo, sonst mit Passwortfenster
  if [ -t 0 ] || [ -t 1 ]; then sudo "$VERWALTEN" "$@"
  else grafik; pkexec "$VERWALTEN" "$@"; fi
}

benutzer_zeigen() {
  local name lage quelle heim voll ziele n=0
  local liste; liste="$(python3 -I "$LIB/benutzer.py" liste)" || { sag 'Welche Benutzer es auf diesem Rechner gibt, ließ sich nicht feststellen. Versuche es noch einmal.' >&2; return 1; }
  while IFS=$'\t' read -r name lage quelle heim _ _ voll ziele; do
    [ -n "$name" ] || continue
    n=1
    case "$lage" in
      dabei) sag '✅ %s: wird mitgesichert, Quelle "%s" (%s). Ziele: %s' "$name${voll:+ ($voll)}" "$quelle" "$heim" "$ziele" ;;
      ziellos) sag '⚠️ %s: ist eingetragen, wird aber noch nirgends gesichert. Wähle bei einer Platte die Quelle "%s" aus' "$name${voll:+ ($voll)}" "$quelle" ;;
      ohne) sag '➖ %s: wird nicht mitgesichert, so eingestellt' "$name${voll:+ ($voll)}" ;;
      *) sag '❓ %s: wird nicht mitgesichert. Mitsichern: sicherung.sh benutzer-neu %s, sonst: sicherung.sh benutzer-ohne %s' "$name${voll:+ ($voll)}" "$name" "$name" ;;
    esac
  done < <(printf '%s\n' "$liste")
  if [ "$n" = 0 ]; then sag 'Auf diesem Rechner gibt es keine weiteren Benutzer.'; fi
}

angesteckt() {   # angesteckt NAME
  local e name uuid
  for e in "${EXTERNE[@]}"; do
    IFS='|' read -r name uuid _ <<< "$e"
    if [ "$name" = "$1" ] && readlink -e "/dev/disk/by-partuuid/${uuid,,}" >/dev/null; then return 0; fi
  done
  return 1
}

EXTERN_LEER=""
ist_extern() { [ "$1" != cloud ] && ! ist_intern "$1"; }

selbst_offen() {   # selbst_offen NAME: nennt den Ort, wenn du die Platte gerade selbst eingehängt hast (Dolphin)
  local uuid; platte_lesen "$1" || return 1; uuid="${P_UUID,,}"
  lsblk -nro MOUNTPOINTS "/dev/disk/by-partuuid/$uuid" 2>/dev/null | grep -E '^/(run/)?media/' | head -n 1
}

umhaengen_erlaubt() {   # umhaengen_erlaubt NAME: nur auf Wunsch (EXTERN_FRAGEN) und nur, wenn sie gerade offen ist
  local ort frage a
  ort="$(selbst_offen "$1")"; WAR_OFFEN="$ort"
  if [ -z "$ort" ] || [ "${EXTERN_FRAGEN:-nein}" != ja ]; then return 0; fi
  frage="$(txt 'Die Platte "%s" ist gerade unter %s geöffnet. Für die Sicherung wird sie dort ausgehängt. Jetzt sichern?' "$1" "$(printf '%b' "$ort")")"
  if grafik; then kdialog --title "$(txt 'Sicherung')" --yes-label "$(txt 'Jetzt sichern')" --no-label "$(txt 'Nicht jetzt')" --yesno "$frage" </dev/null
  elif [ -t 0 ]; then ja_sagen "$frage"
  else return 1; fi
}

zurueckgeben() {   # zurueckgeben NAME: Platte wieder für dich einhängen, wenn sie es vorher war und nicht abgeschaltet wird
  [ -n "${WAR_OFFEN:-}" ] && [ "${EXTERN_ABSCHALTEN:-ja}" = nein ] || return 0
  platte_lesen "$1" || return 0
  for _ in {1..20}; do      # der Dienst hängt sie erst nach seinem Ende aus
    if udisksctl mount --no-user-interaction -b "/dev/disk/by-partuuid/${P_UUID,,}" >/dev/null 2>&1; then return 0; fi
    sleep 2
  done
  sag 'Die Platte "%s" ließ sich nicht wieder einhängen. Bitte in Dolphin anklicken.' "$1" >&2
}

einhaengen() {   # einhaengen NAME: fragt nach dem Passwort, falls die Platte eins braucht
  local e uuid="" pass="" aus rc frage
  frage="$(txt 'Passwort für die externe Platte "%s":' "$1")"
  for e in "${EXTERNE[@]}"; do if [ "${e%%|*}" = "$1" ]; then uuid="$(cut -d'|' -f2 <<< "$e")"; fi; done
  [ -n "$uuid" ] || abbruch "$(txt 'Platte "%s" ist nicht eingetragen.' "$1")"
  angesteckt "$1" || abbruch "$(txt 'Platte "%s" ist nicht angeschlossen.' "$1")"
  while true; do
    if [ -z "$(lsblk -dnro FSTYPE "/dev/disk/by-partuuid/${uuid,,}")" ]; then   # VeraCrypt
      grafik || abbruch "$(txt 'Keine grafische Sitzung für die Passwortabfrage.')"
      pass="$(kdialog --title "Sicherung" --password "$frage" </dev/null)" || { log "$(txt 'Abgebrochen.')" >&2; exit 0; }
    fi
    aus="$(printf '%s\n' "$pass" | helfer einhaengen "$1" 2>&1)"; rc=$?; pass=""
    if [ "$rc" -eq 0 ]; then [[ "$aus" != *NOCH_LEER* ]] || EXTERN_LEER=1; return 0; fi
    [ "$rc" -eq 3 ] || abbruch "$(txt 'Einhängen von "%s" fehlgeschlagen: %s' "$1" "$aus")"
    frage="$(txt 'Falsches Passwort. Bitte noch einmal (%s):' "$1")"
  done
}

zeiten() {   # Journal lesbar machen: Datum und Uhrzeit vorn, ohne Prozessnamen und ohne die eigene Uhrzeit mancher Meldungen
  sed -uE 's/^([0-9]{4}-[0-9]{2}-[0-9]{2})T([0-9:]{8})[^ ]* [^ ]+: ([0-9]{4}-[0-9]{2}-[0-9]{2} [0-9:]{8}  )?/\1 \2  /'
}

protokoll() {   # protokoll [AUFTRAG] [ausfuehrlich]: ausführlich zeigt auch die einzelnen Schritte, siehe phase() in dienst.sh
  local was="*" stufe=(-p info) zeilen=400 a
  for a in "$@"; do
    case "$a" in
      alle) was="*" ;; taeglich|cloud|bericht) was="$a" ;; extern) was="extern@*" ;;
      ausfuehrlich|ausführlich) stufe=(); zeilen=2000 ;;
      *) hilfe ;;
    esac
  done
  [ "$was" != cloud ] || stufe+=(-u sicherung-cloud-takt)      # er hält die Cloud an und startet sie neu
  journalctl -u "sicherung-$was" "${stufe[@]}" -n "$zeilen" --no-pager --no-hostname -o short-iso | zeiten
}

auftrag() {   # auftrag NAME [PLATTE]: starten, im Terminal das Protokoll zeigen, auf das Ende warten
  local unit="sicherung-$1${2:+@$2}.service" pid="" rc
  if [ -t 1 ]; then
    journalctl -f -n 0 -p info --no-hostname -o short-iso -u "$unit" 2>/dev/null > >(zeiten) & pid=$!
    sag 'Der Auftrag läuft als Dienst weiter, auch wenn du dieses Fenster schließt.'
    sag 'Strg+C bricht die Sicherung ab.'
  fi
  trap 'helfer stoppen "$@"' INT TERM
  helfer starten "$@" & wait $!; rc=$?
  trap - INT TERM
  if [ -n "$pid" ]; then sleep 1; kill "$pid" 2>/dev/null; fi
  return "$rc"
}

freigabe() {   # bei offenem Alarm nachfragen. Freigeben verlangt zusätzlich dein Passwort.
  [ -e "$ANZEIGE/alarm" ] || return 0
  local frage
  frage="$(txt 'Es gibt auffällige Änderungen an deinen Dateien:')"$'\n\n'"$(head -c 3000 "$ANZEIGE/alarm")"
  frage+=$'\n'"$(txt 'Wenn du dir das nicht erklären kannst: Abbrechen und die Platte abziehen.')"
  frage+=$'\n\n'"$(txt 'Trotzdem auf die externe Platte sichern?')"
  grafik || abbruch "$(txt 'Offener Alarm, externe Sicherung gestoppt.')"
  if ! kdialog --title "$(txt 'Sicherung: ALARM')" --yes-label "$(txt 'Trotzdem sichern')" --no-label "$(txt 'Abbrechen')" \
      --warningyesno "$frage" </dev/null || ! mit_passwort freigabe; then
    abbruch "$(txt 'Externe Sicherung wegen Alarm gestoppt. Bitte die Platte abziehen.')"
  fi
}

extern() {
  local name="${1:-}" e vorher=""
  # Die Platte wurde nur zum Durchsehen angesteckt (siehe sitzung)
  if [ -n "$(find "$EIGENES/nur-oeffnen" -mmin -3 2>/dev/null)" ]; then log "$(txt 'Nur zum Durchsehen geöffnet.')"; exit 0; fi
  if [ -z "$name" ]; then
    for e in "${EXTERNE[@]}"; do if angesteckt "${e%%|*}"; then name="${e%%|*}"; break; fi; done
  fi
  [ -n "$name" ] && angesteckt "$name" || abbruch "$(txt 'Externe Platte %sist nicht angeschlossen oder nicht eingetragen.' "${name:+"$name" }")"
  umhaengen_erlaubt "$name" || { log "$(txt 'Nicht gesichert, die Platte "%s" bleibt offen.' "$name")"; exit 0; }
  # Erst prüfen, dann die externe Platte öffnen: Köder, danach ein frischer Lauf auf die interne
  # Platte (falls eingerichtet), der die Änderungen seit dem letzten Stand zeigt.
  freigabe
  if [ -e "$ANZEIGE/alarm" ]; then vorher="$(cksum < "$ANZEIGE/alarm")"; fi
  auftrag vorab || log "$(txt 'Die Prüfung vorab hat nicht geklappt. Weiter mit der externen Platte.')"
  # nur noch einmal fragen, wenn etwas Neues dazugekommen ist
  if [ -e "$ANZEIGE/alarm" ] && [ "$vorher" != "$(cksum < "$ANZEIGE/alarm")" ]; then freigabe; fi
  einhaengen "$name"
  # Aushängen und Abschalten übernimmt der Dienst, auch wenn dieses Skript vorher endet
  local rc=0; auftrag extern "$name" || rc=$?
  zurueckgeben "$name"
  return "$rc"
}

einschalten() {   # einschalten NAME: abgeschaltete Platte wieder anmelden, ohne dass eine Sicherung anläuft
  local rc
  if angesteckt "$1"; then return 0; fi
  touch "$EIGENES/nur-oeffnen"      # sagt dem Dienst beim Einstecken: diesmal nicht sichern (siehe extern)
  sag 'Suche die Platte "%s". Falls sie nicht steckt, bitte jetzt einstecken ...' "$1" >&2
  helfer suchen
  for _ in {1..60}; do
    if angesteckt "$1"; then break; fi
    # Die Oberfläche schließt die Eingabe, wenn das Fenster zugeht. Dann nicht weiter auf die Platte lauern.
    if [ -p /dev/stdin ]; then
      rc=0; read -rt 2 _ || rc=$?
      if [ "$rc" -le 128 ]; then rm -f "$EIGENES/nur-oeffnen"; sag 'Abgebrochen.' >&2; exit 0; fi
    else sleep 2; fi
  done
  if ! angesteckt "$1"; then rm -f "$EIGENES/nur-oeffnen"; return 0; fi   # einhaengen meldet dann den Fehler
  # Plasma und dem Dienst einen Moment geben, die Platte zu bemerken
  touch "$EIGENES/nur-oeffnen"; sleep 3
}

mit_ziel() {   # mit_ziel ZIEL BEFEHL...: externe Platte vorher einschalten und einhängen, hinterher abgeben
  local rc
  if ist_extern "$1"; then
    MIT="$1"; WAR_OFFEN="$(selbst_offen "$1")"
    trap 'rm -f "$EIGENES/nur-oeffnen"' EXIT
    einschalten "$1"
    einhaengen "$1"
    if [ -n "$EXTERN_LEER" ]; then
      helfer abgeben an >&2      # eingeschaltet lassen, damit gleich gesichert werden kann
      sag 'Auf "%s" ist noch keine Sicherung. Bitte zuerst sichern ("Jetzt sichern").' "$1" >&2; exit 1
    fi
    trap 'helfer abgeben >&2; rm -f "$EIGENES/nur-oeffnen"; zurueckgeben "$MIT"' EXIT
  fi
  shift; "$@"; rc=$?
  return "$rc"
}

jetzt() {   # jetzt NAME: Platte notfalls wieder einschalten und die Sicherung anstoßen
  ist_extern "$1" || hilfe
  rm -f "$EIGENES/nur-oeffnen"      # diesmal soll gesichert werden
  if ! angesteckt "$1"; then
    helfer suchen
    for _ in {1..15}; do angesteckt "$1" && break; sleep 2; done
    angesteckt "$1" || { sag 'Die Platte "%s" wurde nicht gefunden. Bitte herausnehmen, kurz warten und neu einstecken.' "$1" >&2; exit 1; }
    sleep 2
  fi
  # Derselbe Dienst wie beim Einstecken: Läuft er dadurch schon, passiert hier nichts weiter
  systemctl --user start --no-block "sicherung-extern-$1.service"
}

sitzung() {   # sitzung ZIEL: für die Oberfläche, Protokoll siehe sitzung.py
  if ist_extern "$1" && ! angesteckt "$1"; then printf 'W 0\n'; fi
  mit_ziel "$1" mit_passwort sitzung "$@"
}

frisch() { [ -n "$(find "$1" -mmin -"$2" 2>/dev/null)" ]; }

cloud_nachsehen() {   # cloud_nachsehen [kurz]: 0 = erreichbar, 3 = nicht, und auch das Internet ließ sich nicht bestätigen, 1 = nicht erreichbar oder nicht lesbar
  # Die DNS-Frage (netz.py) ist nur ein Hinweis: Über VPN oder im eigenen Netz kann der Speicher auch ohne sie erreichbar sein. Nur mit „kurz“ erspart sie die
  # eigentliche Prüfung, und die Oberfläche lässt regelmäßig auch ganz nachsehen
  local d="$ANZEIGE/status-cloud.json" wirt grund netz="" marke="$EIGENES/gefragtcloud"
  [ -n "${CLOUD_ARCHIV:-}" ] || { sag 'Es ist kein Cloudspeicher eingerichtet.' >&2; return 1; }
  wirt="$(python3 -Ic 'import json,sys; print(json.load(open(sys.argv[1])).get("wirt") or "")' "$d" 2>/dev/null)"
  if [[ "$wirt" =~ ^[A-Za-z0-9][A-Za-z0-9.-]*\.[A-Za-z][A-Za-z0-9-]*$ ]] && ! timeout 20 python3 -I "$LIB/netz.py" "$wirt"; then netz=weg; fi
  if [ "$netz" = weg ] && [ "${1:-}" = kurz ]; then sag 'Die Internetverbindung ließ sich nicht bestätigen.'; return 3; fi
  touch "$marke"
  # Nur ein Ergebnis von jetzt zählt, nicht eines, das noch von früher daliegt
  if ! helfer starten status-cloud >&2 || ! [ "$d" -nt "$marke" ]; then sag 'Restwell konnte gerade nicht nachsehen. Einzelheiten: sicherung.sh protokoll cloud ausfuehrlich'; return 1; fi
  grund="$(python3 -Ic 'import json,sys; s=json.load(open(sys.argv[1])); print(s.get("grund") or ("" if s["erreichbar"] else "verbindung"))' "$d" 2>/dev/null || echo verbindung)"
  case "$grund" in
    "") sag 'Der Cloudspeicher ist erreichbar.'; return 0 ;;
    passwort) sag 'Der Cloudspeicher antwortet, aber das Archiv dort hat ein anderes Passwort.' ;;
    liste) sag 'Der Cloudspeicher antwortet, aber die Liste der Sicherungsstände ließ sich nicht ganz lesen.' ;;
    *) if [ "$netz" = weg ]; then sag 'Der Cloudspeicher antwortet nicht, und die Internetverbindung ließ sich nicht bestätigen.'; return 3; fi
      sag 'Der Cloudspeicher antwortet nicht.' ;;
  esac
  return 1
}

status() {   # status [cloud]: JSON für die Oberfläche. Liest nur, was der Dienst abgelegt hat.
  local d="$ANZEIGE/status${1:+-$1}.json" minuten=60 e
  [ "${1:-}" != cloud ] || minuten=360
  # Der Dienst frischt nach jedem Lauf selbst auf, hier nur gelegentlich
  # und immer dann, wenn die Einstellungen neuer sind als der angezeigte Zustand
  if [ "$KONF_DIR/sicherung.conf" -nt "$d" ] || { ! frisch "$d" "$minuten" && ! frisch "$EIGENES/gefragt${1:-}" 10; }; then
    touch "$EIGENES/gefragt${1:-}"; helfer starten "status${1:+-$1}" >&2
  fi
  # Abgelegt, als die interne Platte noch fehlte, inzwischen ist sie da: nicht bis zu einer Stunde falsch anzeigen
  if [ -z "${1:-}" ] && [ "$I_ART" = ort ] && mountpoint -q "$I_WO" && grep -q '"erreichbar": false' "$d" 2>/dev/null \
      && ! frisch "$EIGENES/gefragt" 1; then
    touch "$EIGENES/gefragt"; helfer starten status >&2
  fi
  local da=()
  for e in "${EXTERNE[@]}"; do if angesteckt "${e%%|*}"; then da+=("${e%%|*}"); fi; done
  local da_innen=1; if [ "$I_ART" = ort ] && ! mountpoint -q "$I_WO"; then da_innen=""; fi
  # Freier Platz jedes Mal frisch. Ein Laufwerk, das der Helfer einhängt (PARTUUID), ist für dich nicht
  # erreichbar, dort bleibt der Wert vom letzten Auffrischen stehen.
  local frei=""; [ "${1:-}" = cloud ] || frei="$(platz_intern)"
  # Immer noch alt, obwohl der Dienst gerade hätte auffrischen sollen: Das muss man der Übersicht ansehen
  local alt=""; if [ -e "$d" ] && ! frisch "$d" "$minuten"; then alt=1; fi
  python3 -I - "$d" "${1:-h}" "$da_innen" "$frei" "$ANZEIGE/alarm" "$([ -s "$KONF_DIR/passwort" ] && echo 1)" "$alt" "${da[@]}" <<'PY'
import datetime, json, os, sys
datei, was, h_da, frei, alarm, passwort, alt, *da = sys.argv[1:]
s = json.load(open(datei, encoding="utf-8"))
s["veraltet"] = datetime.datetime.fromtimestamp(os.stat(datei).st_mtime).isoformat(timespec="seconds") if alt else ""
if was == "h" and not h_da:
    s["erreichbar"] = False      # inzwischen ausgehängt
if was == "h" and frei and s["erreichbar"]:
    s["platz"] = frei
s["passwort"] = bool(passwort)
s["alarm"] = open(alarm, encoding="utf-8", errors="replace").read() if os.path.exists(alarm) else ""
for e in s["externe"]:
    e["angesteckt"] = e["name"] in da
json.dump(s, sys.stdout, ensure_ascii=False)
PY
}

melder() {   # neue Meldungen des Dienstes auf dem Bildschirm zeigen (sicherung-melder.path)
  local datei="$ANZEIGE/meldungen" marke="$EIGENES/gelesen" ab groesse art text
  exec 8> "$EIGENES/melder-sperre"; flock 8 || return 0
  groesse="$(stat -c %s "$datei" 2>/dev/null || echo 0)"
  ab="$(cat "$marke" 2>/dev/null || echo "$groesse")"
  if [ "$ab" -gt "$groesse" ]; then ab=0; fi
  while IFS=$'\t' read -r art text; do zeigen "$art" "${text//\\n/$'\n'}"
  done < <(tail -c +"$((ab + 1))" "$datei" | head -c "$((groesse - ab))")
  echo "$groesse" > "$marke"
}

zurueckdrehen_melden() {   # nach der Anmeldung einmal sagen, was der Neustart ausgetauscht hat (sicherung-zurueckgedreht.service)
  local marke="$EIGENES/zurueck-gemeldet" neu id art wichtig=normal
  neu="$(python3 -I "$LIB/zurueckdrehen.py" neues "$(cat "$marke" 2>/dev/null)")"
  [ -n "$neu" ] || return 0
  read -r id art <<< "$neu"
  if [ "$art" = fehler ]; then wichtig=critical; fi
  for _ in {1..10}; do      # Der Desktop nimmt Meldungen erst an, wenn er fertig geladen ist. -t 0: bleibt stehen, bis man sie schließt
    if grafik && notify-send -t 0 -u "$wichtig" -a Restwell Restwell "${neu#*$'\n'}"; then echo "$id" > "$marke"; return 0; fi
    sleep 3
  done
}

KOEDERTEXT='Diese Datei gehört zur Datensicherung (sicherung.sh).\nWird sie verändert oder gelöscht, gibt es Trojaner-Alarm.\n'
koeder() {   # fehlende Köderdateien anlegen. Das darf nur der Benutzer selbst, der Dienst nicht.
  local k
  for k in "${KOEDER[@]}"; do
    if [ -w "$(dirname "$k")" ] && [ ! -e "$k" ]; then
      printf '%b' "$KOEDERTEXT" > "$k"
    fi
  done
}

entwarnung() {
  local a
  if [ ! -e "$ANZEIGE/alarm" ]; then sag 'Kein offener Alarm.'; return 0; fi
  cat "$ANZEIGE/alarm"
  [ "${1:-}" = ja ] || ja_sagen "$(txt 'Geprüft und harmlos? Alarm aufheben und Köder neu erfassen?')" || { sag 'Alarm bleibt bestehen.'; return 1; }
  koeder
  mit_passwort entwarnung
}

vorherige_da() { grep -qs '"id"' /etc/sicherung-ablage/schritte.json; }

deinstallieren_hinweise() {   # was nach dem Entfernen anders ist, auch für die Oberfläche
  if grep -qs 'sicherung-helfer' "$HOME/.local/bin/mount-platten.sh"; then
    sag 'Achtung: Dein mount-platten.sh öffnet Laufwerke über Restwell und funktioniert danach nicht mehr.'
  fi
  if [ "$I_ART" = ort ]; then sag 'Das Archiv auf %s ist danach nicht mehr vor deinen eigenen Programmen geschützt.' "$I_ORT"; fi
  if [[ "${CLOUD_ARCHIV:-}" == sftp:* ]]; then sag 'Der Schlüssel von Restwell bleibt beim Cloudanbieter hinterlegt, bis du ihn dort entfernst.'; fi
  if vorherige_da; then
    sag 'Zurückgedrehte Einstellungen lassen sich danach nicht mehr mit Restwell rückgängig machen. Was vorher galt, bleibt in %s liegen. Der Ordner gehört dem System, löschen kannst du ihn dann nur mit sudo. Was du nicht mehr brauchst, lösche besser vorher in Restwell unter „Zurückholen“. Frühere WLAN-, VPN- und Druckereinstellungen bleiben ebenso in %s. Installierst du Restwell später wieder, findet es beides.' "$HOME/.local/state/sicherung/ablage" /etc/sicherung-ablage
  fi
}

deinstallieren() {   # deinstallieren [behalten|alles]: ohne Angabe fragt es, was mit den Einstellungen geschehen soll
  local art="$1" a geheim="" k f rc=0 units="${HOME:?}/.config/systemd/user" auto="${XDG_CONFIG_HOME:-${HOME:?}/.config}/autostart/sicherung.desktop"
  [[ "$art" =~ ^(|behalten|alles)$ ]] || hilfe
  if [ -t 0 ]; then
    sag 'Restwell wird von diesem Rechner entfernt: Programme, Dienste, Zeitplan und Oberfläche.'
    sag 'Alle Archive bleiben liegen, auf Platten und in der Cloud. Es wird aber nichts mehr gesichert.'
    deinstallieren_hinweise
    if [ -z "$art" ]; then
      echo
      sag '  1  Einstellungen und Passwort behalten. Nach einer neuen Installation geht es damit weiter'
      sag '  2  Auch Einstellungen und Passwort löschen'
      read -rp "$(txt 'Auswahl [1]: ')" a
      case "$a" in ""|1) art=behalten ;; 2) art=alles ;; *) sag 'Abgebrochen.'; return 1 ;; esac
    fi
    if [ "$art" = alles ] && [ -s "$KONF_DIR/passwort" ]; then
      sag 'Ohne das restic-Passwort lassen sich deine Archive nie wieder öffnen. Gib es zur Sicherheit ein, am besten von deinem Notfallblatt.'
      read -rsp "$(txt 'restic-Passwort: ')" geheim; echo
    fi
    ja_sagen "$(txt 'Restwell jetzt entfernen?')" || { sag 'Abgebrochen.'; return 1; }
    sudo -k; sudo true || return 1
    a=0; /usr/local/bin/sicherung-oberflaeche --ende || a=$?
    [ "$a" -ne 3 ] || return 1      # 3 = beschäftigt. Startet die Oberfläche gar nicht, läuft auch keine
  else
    [ -n "$art" ] || hilfe
    [ "$art" != alles ] || IFS= read -r geheim || true
  fi
  # Vorher merken: War das Sichern beim Einstecken an?
  if [ "$art" = behalten ] && ls -d "$units"/dev-disk-*.wants/sicherung-extern-*.service >/dev/null 2>&1; then touch "$EIGENES/einstecken"
  else rm -f "${EIGENES:?}/einstecken"; fi
  printf '%s\n' "$geheim" | mit_passwort deinstallieren "$art" || rc=$?
  unset geheim
  if [ -e "$VERWALTEN" ]; then      # abgelehnt oder abgebrochen, alles ist noch da
    rm -f "${EIGENES:?}/einstecken"; [ "$rc" -ne 0 ] || rc=1; return "$rc"
  fi
  # Ab hier nur noch eigene Dateien, dafür braucht es keine Rechte
  for f in "$units"/sicherung-extern-*.service "$units"/sicherung-melder.{path,service} "$units"/sicherung-zurueckgedreht.service; do
    [ -e "$f" ] || continue
    systemctl --user disable --now "$(basename "$f")" 2>/dev/null; rm -f "${f:?}"
  done
  systemctl --user daemon-reload 2>/dev/null
  # Köderdateien nur, wenn sie unverändert unsere sind
  for k in "${KOEDER[@]}"; do if [ -f "$k" ] && cmp -s "$k" <(printf '%b' "$KOEDERTEXT"); then rm -f "${k:?}"; fi; done
  if [ "$art" = behalten ]; then [ ! -e "$auto" ] || mv "$auto" "$EIGENES/autostart.desktop"
  else
    rm -f "${auto:?}"
    # Die Einstellungen von vor dem letzten Zurückdrehen bleiben: Darin können Lesezeichen oder Mails stecken, die es sonst nirgends gibt
    if vorherige_da; then find "${EIGENES:?}" -mindepth 1 -maxdepth 1 ! -name zurueck ! -name ablage -exec rm -rf {} +; else rm -rf "${EIGENES:?}"; fi
  fi
  echo
  if [ "$rc" -eq 0 ]; then sag 'Restwell ist entfernt.'; else sag 'Restwell ist entfernt, bis auf die oben genannten Reste.'; fi
  if [ "$art" = behalten ]; then sag 'Einstellungen und Passwort liegen weiter geschützt in /etc/sicherung.'; fi
  sag 'Programme wie restic und rclone bleiben installiert, weil auch andere sie brauchen könnten.'
  return "$rc"
}

dienste() {   # dienste [an]: für jede Platte den Dienst anlegen, der beim Einstecken startet
  local units="$HOME/.config/systemd/user" e name uuid quellen geraet f liste=()
  mkdir -p "$units"
  for e in "${EXTERNE[@]}"; do
    IFS='|' read -r name uuid quellen <<< "$e"
    if ! [[ "$name" =~ ^[A-Za-z0-9]+$ && "$uuid" =~ ^[0-9a-fA-F-]+$ && -n "$quellen" ]] \
        || [[ "$name" =~ ^(h|intern|cloud|bericht)$ ]]; then
      sag 'Ungültiger Eintrag in EXTERNE: %s' "$e" >&2; return 1
    fi
    geraet="$(systemd-escape -p --suffix=device "/dev/disk/by-partuuid/${uuid,,}")"
    cat > "$units/sicherung-extern-$name.service" <<U
[Unit]
Description=Restwell: Sicherung auf die externe Platte $name beim Einstecken

[Service]
Type=oneshot
ExecStart=/usr/local/bin/sicherung.sh extern $name

[Install]
WantedBy=$geraet
U
    liste+=("sicherung-extern-$name.service")
  done
  for f in "$units"/sicherung-extern-*.service; do   # entfernte Platten
    [ -e "$f" ] || continue
    if [[ " ${liste[*]} " != *" $(basename "$f") "* ]]; then
      systemctl --user disable "$(basename "$f")"; rm -f "$f"
    fi
  done
  cat > "$units/sicherung-melder.service" <<U
[Unit]
Description=Restwell: Meldungen der Sicherung anzeigen

[Service]
Type=oneshot
ExecStart=/usr/local/bin/sicherung.sh melder
LogLevelMax=notice
U
  cat > "$units/sicherung-melder.path" <<U
[Unit]
Description=Restwell: Meldungen der Sicherung anzeigen

[Path]
PathChanged=$ANZEIGE/meldungen

[Install]
WantedBy=default.target
U
  cat > "$units/sicherung-zurueckgedreht.service" <<U
[Unit]
Description=Restwell: Meldet nach der Anmeldung, ob Einstellungen ausgetauscht wurden
After=graphical-session.target
ConditionPathExists=/etc/sicherung-ablage/lage.json

[Service]
Type=oneshot
ExecStart=/usr/local/bin/sicherung.sh zurueckdrehen-melden

[Install]
WantedBy=graphical-session.target
U
  systemctl --user daemon-reload
  systemctl --user enable --now sicherung-melder.path
  systemctl --user enable --quiet sicherung-zurueckgedreht.service
  if [ "${1:-}" = an ] && [ ${#liste[@]} -gt 0 ]; then systemctl --user reenable "${liste[@]}"; fi
  if [ "${1:-}" = aus ] && [ ${#liste[@]} -gt 0 ]; then systemctl --user disable "${liste[@]}"; fi
}

loeschen_bestaetigen() {   # loeschen_bestaetigen SERIENNUMMER: vor dem Formatieren, im Terminal
  local a dev
  if [ "${BESTAETIGT:-}" = "$1" ]; then return 0; fi
  [ -t 0 ] || { sag 'Abgebrochen: nicht bestätigt.' >&2; return 1; }
  lsblk -o NAME,SIZE,FSTYPE,LABEL,MODEL,SERIAL
  dev="$(lsblk -dnpro NAME,SERIAL | awk -v s="$1" '$2==s{print $1; exit}')"
  if [ -z "$dev" ] || [ -z "$(lsblk -nro FSTYPE "$dev" | tr -d '[:space:]')" ]; then
    echo; sag 'ACHTUNG: Auf dieser Platte ist kein Dateisystem zu erkennen. Sie kann leer sein,'
    sag 'genauso sieht aber eine mit VeraCrypt verschlüsselte Platte voller Daten aus!'
  fi
  echo; sag 'ALLES auf der Platte mit der Seriennummer %s wird unwiderruflich gelöscht.' "$1"
  read -rp "$(txt 'Zur Bestätigung die Seriennummer eintippen: ')" a
  [ "$a" = "$1" ] || { sag 'Abgebrochen: Seriennummer stimmt nicht überein.' >&2; return 1; }
}

neu_lesen() {   # nach einer Änderung an den Zielen
  # shellcheck source=sicherung.conf
  source "$KONF_DIR/sicherung.conf"
  # shellcheck source=gemeinsam.sh
  source "$LIB/gemeinsam.sh"
  koeder
  dienste "${1:-an}" || return 1
  helfer starten status
}

platte_eintragen() {   # platte_eintragen platte-neu|platte-aufnehmen NAME KENNUNG QUELLE...
  if [ "$1" = platte-neu ]; then loeschen_bestaetigen "$3" || return 1; fi
  if [ -t 0 ]; then sudo -k; fi   # hier immer nach dem Passwort fragen
  mit_passwort "$@" || return 1
  neu_lesen || return 1
  sag 'Fertig: "%s" ist eingetragen. Erste Sicherung starten:  sicherung.sh extern %s' "$2" "$2"
}

intern_eintragen() {   # intern_eintragen intern-neu|intern-setzen NAME WO QUELLE...
  local dev sys
  if [ "$1" = intern-neu ]; then loeschen_bestaetigen "$3" || return 1; fi
  if [ "$1" = intern-setzen ]; then
    case "$3" in system) dev="$(findmnt -no SOURCE /var | head -n 1)"; [ -n "$dev" ] || dev="$(findmnt -no SOURCE /)" ;;
      /*) dev="$(findmnt -no SOURCE -T "$3")" ;; *) dev="$(readlink -e "/dev/disk/by-partuuid/${3,,}")" ;; esac
    sys="$(platte_von "$(findmnt -no SOURCE /)")"
    if [ "$3" = system ] || { [ -n "$sys" ] && [ "$(platte_von "$dev")" = "$sys" ]; }; then
      sag 'Hinweis: Das liegt auf derselben Platte wie dein System. Es hilft, wenn du etwas versehentlich löschst'
      sag 'oder überschreibst, aber nicht, wenn die Platte ausfällt. Bitte zusätzlich extern oder in die Cloud sichern.'
    fi
  fi
  if [ "$1" = intern-neu ] && [ -t 0 ]; then sudo -k; fi
  mit_passwort "$@" || return 1
  neu_lesen || return 1
  sag 'Fertig: "%s" ist als interne Platte eingetragen. Erste Sicherung starten:  sicherung.sh taeglich' "$2"
}

platte_von() { lsblk -nsro NAME,TYPE "${1%%[*}" 2>/dev/null | awk '$2=="disk"{print $1; exit}'; }

platten() {
  local e name quellen
  sag 'Quellen:'
  for e in "${QUELLEN[@]}"; do quelle_lesen "${e%%|*}"; echo "  ${e%%|*}: $Q_PFAD"; done
  sag 'Interne Platte:'
  if [ -n "$I_NAME" ]; then echo "  $I_NAME ($I_WO): $I_QUELLEN"; else sag '  keine eingerichtet'; fi
  sag 'Externe Platten:'
  local dran="" aus seit uuid geraet; read -r aus seit < <(zuletzt_drin) || true
  for e in "${EXTERNE[@]}"; do
    IFS='|' read -r _ uuid _ <<< "$e"; geraet="/dev/disk/by-partuuid/${uuid,,}"
    # Kam danach eine andere dazu, ist die abgeschaltete vermutlich heraus
    if [ -L "$geraet" ] && [ "$(stat -c %Y "$geraet")" -gt "$(stat -c %Y "$ANZEIGE/extern-aus" 2>/dev/null || echo 0)" ]; then dran=1; fi
  done
  for e in "${EXTERNE[@]}"; do
    IFS='|' read -r name _ quellen <<< "$e"; echo "  $name: $quellen"
    if angesteckt "$name"; then sag '    angeschlossen'
    elif [ -z "$dran" ] && [ "$name" = "$aus" ]; then sag '    um %s Uhr abgeschaltet, steckt vermutlich noch und kann heraus' "$seit"; fi
  done
  [ ${#EXTERNE[@]} -gt 0 ] || sag '  keine eingerichtet'
  sag 'Cloud:'; echo "  ${CLOUD_ARCHIV:-$(txt 'nicht eingerichtet')}"
  sag 'Systemteil, Container und Ausnahmen kommen auf jede Platte mit.'
}

rclone_uebernehmen() {   # rclone_uebernehmen NAME [ORDNER] [rclone-Optionen]
  local ordner="${2:-restic-archiv}"
  [[ "$1" =~ ^[A-Za-z0-9_.][A-Za-z0-9_.\ -]*$ && "$ordner" =~ ^[A-Za-z0-9_./\ -]+$ ]] || { sag 'Name oder Ordner enthält Zeichen, die hier nicht gehen.' >&2; return 1; }
  rclone "${@:3}" config show "$1" 2>/dev/null | mit_passwort rclone-speichern "$1" || return 1
  printf '{"conf":{"CLOUD_ARCHIV":"rclone:%s:%s"},"zeitplan":{"CLOUD":"ja"}}' "$1" "$ordner" | mit_passwort einstellen || return 1
  sag 'Fertig: Gesichert wird in den Ordner "%s" bei "%s". Prüfen:  sicherung.sh cloud-test' "$ordner" "$1"
}

rclone_anmelden() {   # rclone_anmelden DATEI: bei Google anmelden (Browser), Kennung und Schlüssel von stdin, leer = die von rclone
  local id="" geheim=""
  IFS= read -r id || true; IFS= read -r geheim || true
  # drive.file: Der Zugang sieht nur, was er selbst angelegt hat, nicht den Rest von Google Drive
  ( umask 077; { printf '[google]\ntype = drive\nscope = drive.file\n'
      [ -z "$id" ] || printf 'client_id = %s\nclient_secret = %s\n' "$id" "$geheim"; } > "$1" )
  grafik || true
  rclone --config "$1" config reconnect google: --auto-confirm </dev/null || return 1
  grep -q '^token = ' "$1" || { sag 'Die Anmeldung hat nicht geklappt.' >&2; return 1; }
}

rclone_neu() {
  local d rc=0 id geheim=""
  sag 'Es öffnet sich gleich dein Browser. Dort bei Google anmelden und zustimmen.'
  sag 'Mit einer eigenen Client-ID geht es schneller, siehe LIESMICH.md, "Google Drive".'
  read -rp "$(txt 'Eigene Client-ID (leer = die eingebaute von rclone): ')" id
  if [ -n "$id" ]; then read -rsp "$(txt 'Clientschlüssel (bleibt unsichtbar): ')" geheim; echo; fi
  d="$(mktemp -d)"
  { printf '%s\n%s\n' "$id" "$geheim" | rclone_anmelden "$d/rclone.conf" && rclone_uebernehmen google restic-archiv --config "$d/rclone.conf"; } || rc=$?
  rm -rf "${d:?}"; return "$rc"
}

einrichten() {   # der Assistent im Terminal; dieselben Schritte wie in der Oberfläche. Mit "sftp-fragen" nur der Zugang zur Cloud
  local plan
  plan="$(python3 -I "$LIB/assistent.py" "${1:-fragen}")" || return 1
  printf '%s' "$plan" | mit_passwort assistent || return 1
  plan=""
  neu_lesen
  echo; sag 'Eingerichtet. Prüfen, ob alles geschützt ist:  sicherung.sh schutz'
}

cloud_groesse() {
  local listen=("$KONF_DIR/cloud.txt")
  [ "$CLOUD_CONTAINER" != ja ] || listen+=("$KONF_DIR/container.txt")
  sag 'Größe vor Ausschlüssen und Komprimierung:'
  grep -hv -e '^#' -e '^$' "${listen[@]}" | tr '\n' '\0' | du -shc --files0-from=- 2>/dev/null
}

tg() {   # tg TOKEN METHODE [curl-Optionen]; der Token geht nicht über die sichtbare Befehlszeile
  curl -sS --fail-with-body --connect-timeout 10 --max-time 30 \
    -K <(printf 'url = "%s/bot%s/%s"\n' "$TELEGRAM_API" "$1" "$2") "${@:3}"
}

telegram_suchen() {   # liest den Token von stdin und wartet auf die erste Nachricht an den Bot: "CHAT NAME"
  local token a=""
  read -r token
  [[ "$token" =~ ^[0-9]+:[A-Za-z0-9_-]+$ ]] || { sag 'Das sieht nicht wie ein Token aus.' >&2; return 1; }
  tg "$token" getMe >/dev/null 2>&1 || { sag 'Telegram nimmt den Token nicht an oder ist nicht erreichbar.' >&2; return 1; }
  for _ in {1..60}; do
    a="$(tg "$token" getUpdates 2>/dev/null | python3 -Ic 'import json,sys
c=[u["message"]["chat"] for u in json.load(sys.stdin)["result"] if "message" in u]
c=[x for x in c if x["type"]=="private"]
if c: print(c[-1]["id"], c[-1].get("first_name",""), c[-1].get("last_name",""))' 2>/dev/null)"
    [ -z "$a" ] || { echo "$a"; return 0; }
    sleep "${TELEGRAM_PAUSE:-3}"
  done
  sag 'Keine Nachricht angekommen.' >&2; return 1
}

notfallblatt() {   # mit dem eingerichteten Passwort drucken. Es geht nur durch die Leitung, nicht in Befehlszeilen oder Dateien
  local e ziele=()
  for e in "${EXTERNE[@]}"; do ziele+=("$(txt 'Externe Platte "%s", Ordner %s' "${e%%|*}" "$ARCHIV_NAME")"); done
  if [ -n "$I_NAME" ]; then ziele+=("$(txt 'Interne Platte "%s" in diesem Rechner, Ordner %s' "$I_NAME" "$ARCHIV_NAME")"); fi
  if [ -n "${CLOUD_ARCHIV:-}" ]; then ziele+=("$(txt 'Cloud: %s. Konto: ______________________________' "$CLOUD_ARCHIV")"); fi
  if [ -t 0 ]; then sudo -k; fi   # hier immer nach dem Linux-Passwort fragen
  mit_passwort passwort-zeigen | python3 -I "$LIB/passwort.py" blatt "${ziele[@]}"
}

fuer_oberflaeche() {   # Befehle ohne Rückfragen, Geheimes kommt über stdin und nie in die Befehlszeile
  local token chat
  case "$1" in
    cloud-test) mit_passwort abfrage cloud-test ;;
    telegram-speichern)
      read -r token; read -r chat
      printf '%s\n%s\n' "$token" "$chat" | mit_passwort telegram-speichern || return 1
      helfer starten status
      tg "$token" sendMessage --data-urlencode "chat_id=$chat" \
        --data-urlencode "text=✅ $(txt 'Restwell meldet sich ab jetzt hier.')" >/dev/null \
        || { sag 'Gespeichert, aber die Testnachricht ging nicht hinaus.' >&2; return 1; } ;;
    assistent) mit_passwort assistent && neu_lesen ;;
    *) mit_passwort "$@" ;;
  esac
}

telegram_einrichten() {
  local token a wer
  sag '1. In Telegram den Bot @BotFather öffnen (mit blauem Haken), /newbot schicken'
  sag '   und einen Namen vergeben. Er antwortet mit einem Schlüssel (Token).'
  read -rsp "$(txt '2. Token hier einfügen (bleibt unsichtbar): ')" token; echo
  [[ "$token" =~ ^[0-9]+:[A-Za-z0-9_-]+$ ]] || abbruch "$(txt 'Das sieht nicht wie ein Token aus.')"
  tg "$token" getMe >/dev/null 2>&1 || abbruch "$(txt 'Telegram nimmt den Token nicht an oder ist nicht erreichbar.')"
  sag '3. Jetzt deinen neuen Bot in Telegram öffnen und ihm "Hallo" schicken. Ich warte ...'
  for _ in {1..60}; do
    a="$(tg "$token" getUpdates 2>/dev/null | python3 -c 'import json,sys
c=[u["message"]["chat"] for u in json.load(sys.stdin)["result"] if "message" in u]
c=[x for x in c if x["type"]=="private"]
if c: print(c[-1]["id"], c[-1].get("first_name",""), c[-1].get("last_name",""))' 2>/dev/null)"
    [ -n "$a" ] && break
    sleep "${TELEGRAM_PAUSE:-3}"
  done
  [ -n "$a" ] || abbruch "$(txt 'Keine Nachricht angekommen. Bitte noch einmal starten.')"
  wer="${a#* }"; local chat="${a%% *}"
  ja_sagen "$(txt 'Nachricht von "%s" erhalten. Bist du das?' "$wer")" || abbruch "$(txt 'Nicht eingerichtet.')"
  printf '%s\n%s\n' "$token" "$chat" | mit_passwort telegram-speichern || abbruch "$(txt 'Nicht gespeichert.')"
  tg "$token" sendMessage --data-urlencode "chat_id=$chat" \
    --data-urlencode "text=✅ $(txt 'Restwell meldet sich ab jetzt hier.')" >/dev/null || abbruch "$(txt 'Testnachricht ging nicht hinaus.')"
  sag 'Fertig, die Testnachricht müsste angekommen sein. Bericht ausprobieren: sicherung.sh bericht'
}

schutz() {   # Selbstprüfung: was könnte ein Programm mit deinen normalen Rechten anrichten?
  local rc=0 p f g
  gut() { echo "✅ $1"; }
  schlecht() { echo "❌ $1"; rc=1; }
  sag 'Skripte und Einstellungen'
  f=""
  for p in /etc/sicherung "$LIB" "$HELFER" "$VERWALTEN" /usr/local/bin/sicherung.sh /etc/systemd/system; do
    f+="$(find "$p" ! -type l \( -writable -o ! -user root \) 2>/dev/null)"
    while [ "$p" != / ]; do p="$(dirname "$p")"; if [ -w "$p" ]; then f+=" $p"; fi; done
  done
  if [ -z "$f" ]; then gut "$(txt 'gehören root, für dich nicht veränderbar')"; else schlecht "$(txt 'veränderbar: %s' "$f")"; fi
  sag 'Geheimnisse'
  for p in passwort telegram.env cloud.env rclone.conf ssh; do
    [ -e "$KONF_DIR/$p" ] || continue
    if [ -r "$KONF_DIR/$p" ]; then schlecht "$(txt '%s ist lesbar' "$p")"; else gut "$(txt '%s ist für dich nicht lesbar' "$p")"; fi
  done
  if [ -e "$HOME/.config/sicherung/passwort" ]; then schlecht "$(txt 'alte Passwortdatei liegt noch in ~/.config/sicherung')"; fi
  if [ -r /var/lib/sicherung/status ] || [ -r /var/lib/sicherung-system ]; then schlecht "$(txt 'interne Ordner sind lesbar')"; else gut "$(txt 'interne Ordner sind verschlossen')"; fi
  sag 'Archive'
  if [ "$I_ART" = ort ] && mountpoint -q "$I_ORT"; then
    if [ -e "$I_ORT/$ARCHIV_NAME/config" ]; then schlecht "$(txt 'Archiv auf der internen Platte ist offen zugänglich')"; else gut "$(txt 'Archiv auf der internen Platte ist verdeckt')"; fi
  elif [ "$I_ART" = ort ] && [ ! -e "$I_ORT/$ARCHIV_NAME" ]; then sag '  interne Platte ist gerade nicht eingehängt, ihr Archiv lässt sich nicht prüfen'
  elif [ -n "$I_NAME" ]; then
    if ls "$I_ORT" >/dev/null 2>&1; then schlecht "$(txt 'Archiv auf der internen Platte wäre zugänglich')"; else gut "$(txt 'Archiv auf der internen Platte ist unzugänglich')"; fi
  fi
  if ls /run/sicherung/extern >/dev/null 2>&1; then schlecht "$(txt 'externe Platten wären zugänglich')"; else gut "$(txt 'externe Platten sind unzugänglich')"; fi
  sag 'Umwege zu root ohne Passwort'
  g="$(id -nG | tr ' ' '\n' | grep -xE 'docker|lxd|incus|disk|libvirt|kvm-root' | tr '\n' ' ')"
  if [ -n "$g" ]; then schlecht "$(txt 'Du bist in der Gruppe: %s. Damit kann jedes deiner Programme root werden.' "${g% }")"; else gut "$(txt 'keine gefährliche Gruppe')"; fi
  g="$(sudo -n -l 2>/dev/null | grep NOPASSWD | grep -v 'NOPASSWD: /usr/local/sbin/sicherung-helfer *$')"
  if [ -n "$g" ]; then schlecht "$(txt 'weitere sudo-Regeln ohne Passwort, bitte ansehen:')"; printf '%s\n' "$g"; else gut "$(txt 'keine weiteren sudo-Regeln ohne Passwort')"; fi
  sag 'Dienst (dafür wird dein Passwort gebraucht)'
  # Startet der Dienst gar nicht, kommt von ihm auch kein ❌. Dann ist das selbst der Fehler.
  g="$(mit_passwort abfrage zugriff)" || rc=1
  if [ -n "$g" ]; then printf '%s\n' "$g"; fi
  if [[ "$g" != *[✅❌]* ]]; then schlecht "$(txt 'Der Dienst ließ sich nicht prüfen. Startet er nicht, wird auch nicht gesichert. Mehr dazu: journalctl -u "sicherung-*"')"; fi
  return "$rc"
}

case "${1:-}" in
  taeglich) auftrag taeglich ;;
  cloud)    helfer cloud-weiter && auftrag cloud ;;
  cloud-pause) helfer cloud-pause "${2:-0}" ;;
  cloud-weiter) helfer cloud-weiter ;;
  bericht)  auftrag bericht ;;
  extern)   extern "${2:-}" ;;
  starten)  helfer starten "${2:-}" "${3:-}" ;;   # für die Oberfläche
  abbrechen)
    if [ -n "${2:-}" ] && { ist_intern "$2" || [ "$2" = taeglich ] || [ "$2" = h ]; }; then helfer stoppen taeglich endgueltig; helfer stoppen vorab; exit; fi
    case "${2:-}" in cloud|bericht|abfrage|sitzung|staende) helfer stoppen "$2" ;;
      "") hilfe ;; *) helfer stoppen extern "$2" ;; esac ;;
  einstellen|cloud-test|telegram-speichern|assistent) fuer_oberflaeche "$@" ;;
  telegram-suchen) telegram_suchen ;;
  schluessel-weg) [ $# -eq 3 ] || hilfe
    ja_sagen "$(txt 'Passwort mit der Kennung %s aus "%s" entfernen? Es öffnet das Archiv dann nicht mehr.' "$3" "$2")" || exit 1
    mit_ziel "$2" mit_passwort abfrage schluessel-weg "$2" "$3" ;;
  liste|schluessel|schluessel-neu) mit_ziel "${2:-$(standard_ziel)}" mit_passwort abfrage "$1" "${2:-$(standard_ziel)}" ;;
  pruefen)  mit_ziel "${2:-$(standard_ziel)}" mit_passwort abfrage pruefen "${2:-$(standard_ziel)}" "${3:-}" ;;
  probe)    mit_ziel "${2:-$(standard_ziel)}" mit_passwort abfrage probe "${2:-$(standard_ziel)}" ${3:+"$(readlink -f -- "$3")"} ;;
  oeffnen)
    sag 'Die Stände liegen gleich unter /mnt/sicherung-staende/snapshots, nach Datum benannt.'
    sag 'Beenden mit Strg+C in diesem Fenster.'
    ( for _ in {1..60}; do sleep 2; if [ -d /mnt/sicherung-staende/snapshots ]; then
        command -v dolphin >/dev/null && dolphin /mnt/sicherung-staende/snapshots; break; fi; done ) >/dev/null 2>&1 &
    mit_ziel "${2:-$(standard_ziel)}" mit_passwort oeffnen "${2:-$(standard_ziel)}" ;;
  sitzung)    sitzung "${2:-$(standard_ziel)}" ${3:+schluessel} ;;
  suchen)     helfer suchen ;;
  jetzt)      jetzt "${2:-}" ;;                 # für die Oberfläche: Platte einschalten und sichern
  alarm)      if [ -e "$ANZEIGE/alarm" ]; then cat "$ANZEIGE/alarm"; else sag 'Kein offener Alarm.'; fi ;;
  entwarnung) entwarnung "${2:-}" ;;
  telegram)   telegram_einrichten ;;
  platten)    platten ;;
  platte-neu|platte-aufnehmen) [ $# -ge 4 ] || hilfe; platte_eintragen "$@" ;;
  platte-quellen)   [ $# -ge 3 ] || hilfe; mit_passwort "$@" && helfer starten status && sag 'Gespeichert. Gilt ab der nächsten Sicherung.' ;;
  platte-entfernen) [ $# -eq 2 ] || hilfe; mit_passwort "$@" || exit 1
    neu_lesen
    sag '"%s" ist nicht mehr eingetragen. Das Archiv auf der Platte bleibt erhalten.' "$2" ;;
  ordner-neu)       [ $# -eq 3 ] || hilfe; mit_passwort ordner-neu "$2" "$(readlink -f -- "$3")" && helfer starten status && sag 'Angelegt: %s' "$2" ;;
  ordner-weg) [ $# -eq 2 ] || hilfe; mit_passwort "$@" && helfer starten status && sag 'Ausgetragen: %s. Vorhandene Stände bleiben erhalten.' "$2" ;;
  zurueckdrehen) python3 -I "$LIB/zurueckdrehen.py" fragen "${2:-$(standard_ziel)}" ;;
  zurueckdrehen-lage) python3 -I "$LIB/zurueckdrehen.py" lage ;;
  zurueckdrehen-liste) mit_ziel "${2:-$(standard_ziel)}" mit_passwort zurueckdrehen-liste "${2:-$(standard_ziel)}" "${3:-}" "${4:-}" ;;      # für die Auswahl
  zurueckdrehen-holen) [ "${3:-}" != offen ] || { mit_passwort "$1" "$2"; exit; }      # die Oberfläche hat das Archiv gerade offen
    mit_ziel "${2:-$(standard_ziel)}" mit_passwort zurueckdrehen-holen "${2:-$(standard_ziel)}" ;;      # Plan auf stdin
  zurueckdrehen-rueckgaengig) python3 -I "$LIB/zurueckdrehen.py" rueckgaengig "${2:-}" ;;
  zurueckdrehen-sichern)      # vor jedem Zurückdrehen: dorthin, wo es am schnellsten geht. Was danach nachgewiesen werden soll, kommt über die Eingabe
    was=""; if [ ! -t 0 ]; then read -r -t 5 was || true; fi
    if [ -z "$was" ]; then was="$(python3 -I "$LIB/zurueckdrehen.py" vorsicherung-auftrag)" || exit 1; fi
    if [ -t 1 ] && { : < /dev/tty; } 2>/dev/null; then exec < /dev/tty; fi      # für die Fragen danach, etwa nach dem Passwort der Platte
    art=""; name=""
    if [ -n "$I_ART" ]; then art=taeglich
    else for e in "${EXTERNE[@]}"; do if angesteckt "${e%%|*}"; then art=extern; name="${e%%|*}"; break; fi; done
      if [ -z "$art" ] && [ -n "${CLOUD_ARCHIV:-}" ]; then art=cloud; fi; fi
    [ -n "$art" ] || { sag 'Es ist kein Ziel für die Sicherung erreichbar. Schließe zuerst deine externe Platte an.' >&2; exit 1; }
    ziel="$art${name:+-$name}"
    helfer vorsicherung "$ziel" <<< "$was" || exit 1
    # Hat kein Lauf den Auftrag übernommen, gilt er danach nicht mehr. Zurückgenommen wird nur der eigene
    trap 'helfer vorsicherung "$ziel" <<< "weg $was" 2>/dev/null' EXIT
    rc=0
    case "$art" in
      taeglich) auftrag taeglich || rc=$? ;;
      extern) ( extern "$name" ) || rc=$? ;;
      cloud) { helfer cloud-weiter && auftrag cloud; } || rc=$? ;;
    esac
    exit "$rc" ;;
  zurueckdrehen-nachsehen) python3 -I "$LIB/zurueckdrehen.py" nachsehen ;;      # für die Oberfläche
  zurueckdrehen-ablage) python3 -I "$LIB/zurueckdrehen.py" ablage ;;
  zurueckdrehen-loeschen) [ $# -eq 2 ] || hilfe; python3 -I "$LIB/zurueckdrehen.py" loeschen "$2" ;;
  zurueckdrehen-verwerfen|zurueckdrehen-nochmal) mit_passwort "$1" ;;
  zurueckdrehen-bestaetigen) python3 -I "$LIB/zurueckdrehen.py" inordnung ;;
  zurueckdrehen-reparieren) python3 -I "$LIB/zurueckdrehen.py" reparatur ;;
  zurueckdrehen-herausholen) [ $# -eq 2 ] || hilfe; mit_passwort "$@" ;;
  zurueckdrehen-wechseln|zurueckdrehen-entfernen|zurueckdrehen-reparatur|zurueckdrehen-inordnung) mit_passwort "$@" ;;      # ohne Rückfrage, für die Oberfläche und die Fragen in zurueckdrehen.py
  benutzer)   benutzer_zeigen ;;
  benutzer-neu) [ $# -eq 2 ] || hilfe
    if [ -t 0 ]; then
      sag 'Wer das restic-Passwort kennt, kann danach auch die gesicherten Dateien von %s lesen. Am besten vorher mit %s absprechen.' "$2" "$2"
      ja_sagen "$(txt '%s mitsichern?' "$2")" || exit 1
    fi
    mit_passwort "$@" && helfer starten status ;;
  benutzer-ohne) [ $# -eq 2 ] || hilfe; mit_passwort "$@" ;;
  benutzer-geben) mit_passwort "$@" ;;      # für die Oberfläche, tar auf stdin
  rechner-zurueckholen) z="${2:-$(standard_ziel)}"; mit_ziel "$z" python3 -I "$LIB/rechner.py" terminal sudo "$VERWALTEN" rechner "$z" ;;
  rechner-sitzung) [ $# -eq 2 ] || hilfe; mit_ziel "$2" mit_passwort rechner "$2" ;;      # für die Oberfläche
  benutzer-holen) [ $# -ge 4 ] || hilfe; mit_ziel "$3" mit_passwort benutzer-holen "$2" "$3" "${5:-}" "$4" ;;
  intern-neu|intern-setzen) [ $# -ge 4 ] || hilfe; intern_eintragen "$@" ;;
  intern-weg) mit_passwort intern-weg && neu_lesen && sag 'Die interne Platte ist ausgetragen. Das Archiv darauf bleibt erhalten.' ;;
  h-loesen|intern-loesen) mit_passwort intern-loesen ;;
  einrichten) einrichten ;;
  notfallblatt) notfallblatt ;;
  passwort-zeigen) if [ -t 0 ]; then sudo -k; fi; mit_passwort passwort-zeigen ;;      # für die Oberfläche: Notfallblatt
  rclone-liste) rclone listremotes --long ;;
  rclone-uebernehmen) [ $# -ge 2 ] || hilfe; rclone_uebernehmen "$2" "${3:-}" ;;
  rclone-neu) rclone_neu ;;
  sftp-neu) einrichten sftp-fragen ;;
  sftp-finger) python3 -I "$LIB/assistent.py" sftp-finger "${@:2}" ;;      # für die Oberfläche
  rclone-anmelden) rclone_anmelden "$2" ;;      # für die Oberfläche
  schutz)     schutz ;;
  protokoll)  protokoll "${@:2}" ;;
  sprache)
    if [ -n "${2:-}" ]; then mit_passwort sprache "$2" && echo "$(python3 -I "$LIB/sprache.py" namen | sed -n "s/^$2|//p")"
    else python3 -I "$LIB/sprache.py" namen | sed "s/^$(python3 -I "$LIB/sprache.py" welche)|/* &/; t; s/^/  /" | tr '|' ' '; fi ;;
  fassung)    "$LIB/update.py" fassung ;;
  update)     "$LIB/update.py" ;;
  update-suchen) "$LIB/update.py" suchen ;;      # für die Oberfläche
  update-fenster) "$LIB/update.py"; read -rp "$(txt 'Fertig. Eingabetaste schließt das Fenster. ')" _ ;;
  deinstallieren) deinstallieren "${2:-}"; exit ;;      # exit: Danach gibt es diese Datei nicht mehr
  deinstallieren-hinweise) deinstallieren_hinweise ;;      # für die Oberfläche
  koeder)     koeder ;;
  dienste)    dienste "${2:-}" ;;
  melder)     melder ;;
  zurueckdrehen-melden) zurueckdrehen_melden ;;      # von systemd nach der Anmeldung
  status)     status "${2:-}" ;;
  cloud-nachsehen) cloud_nachsehen "${2:-}" ;;
  cloud-groesse) cloud_groesse ;;
  *) hilfe ;;
esac
