# shellcheck shell=bash disable=SC2034
# Gemeinsame Funktionen von dienst.sh, helfer.sh, verwalten.sh und sicherung.sh: Was ist als Quelle
# und als Ziel eingetragen, und welche Laufwerke braucht ein Auftrag? Wird nach sicherung.conf
# eingelesen, auch von root. Führt beim Einlesen nichts aus, außer INTERN zu zerlegen.
[ -n "${QUELLEN+x}" ] || QUELLEN=()
[ -n "${EXTERNE+x}" ] || EXTERNE=()
[ -n "${KOEDER+x}" ] || KOEDER=()
[ -n "${CLOUD_BEHALTEN+x}" ] || CLOUD_BEHALTEN=()
[ -n "${BEHALTEN_TAEGLICH+x}" ] || BEHALTEN_TAEGLICH=(--keep-daily 60 --keep-monthly unlimited)
[ -n "${BEHALTEN_EXTERN+x}" ] || BEHALTEN_EXTERN=(--keep-daily unlimited)
ARCHIV_NAME="${ARCHIV_NAME:-restic-archiv}"

# Die interne Platte ist freiwillig: INTERN="NAME|WO|QUELLEN", leer = keine.
#   I_ART  ort     WO ist ein Einhängepunkt, den du selbst oder fstab bedient (auch VeraCrypt)
#          uuid    WO ist eine PARTUUID, eingehängt wird sie vom Helfer
#          system  WO ist das Wort "system": Archiv auf der Systemplatte selbst
#   I_ORT  dort liegt der Ordner ARCHIV_NAME. Der Dienst sieht ihn immer unter /run/sicherung/h.
I_NAME=""; I_WO=""; I_QUELLEN=""; I_ART=""; I_ORT=""
if [ -n "${INTERN:-}" ]; then
  IFS='|' read -r I_NAME I_WO I_QUELLEN <<< "$INTERN"
  case "$I_WO" in
    /*) I_ART=ort; I_ORT="$I_WO" ;;
    system) I_ART=system; I_ORT=/var/lib/sicherung/archiv ;;
    *) I_ART=uuid; I_ORT=/run/sicherung/intern ;;
  esac
fi

restic_grund() {   # restic_grund RÜCKGABEWERT FEHLERDATEI: 10 = dort liegt kein Archiv, 12 = falsches Passwort, sonst wie gehabt
  # restic meldet das erst seit 0.17 selbst so. Ältere (Ubuntu 24.04) geben immer 1 zurück, da hilft nur der Text
  if [ "$1" != 1 ]; then echo "$1"
  elif grep -q 'wrong password or no key found' "$2"; then echo 12
  elif grep -qE 'unable to open config file: .*(does not exist|no such file)' "$2"; then echo 10
  else echo 1; fi
}

quelle_lesen() {   # quelle_lesen NAME: setzt Q_PFAD Q_LAUFWERK Q_GRENZE Q_INODE, 1 = gibt es nicht
  local e name
  for e in "${QUELLEN[@]}"; do
    IFS='|' read -r name Q_PFAD Q_LAUFWERK Q_GRENZE Q_INODE <<< "$e"
    if [ "$name" = "$1" ]; then return 0; fi
  done
  Q_PFAD=""; Q_LAUFWERK=""; Q_GRENZE=""; Q_INODE=""
  return 1
}

platte_lesen() {   # platte_lesen NAME: setzt P_UUID und P_QUELLEN einer externen Platte, 1 = nicht eingetragen
  local e name
  for e in "${EXTERNE[@]}"; do
    IFS='|' read -r name P_UUID P_QUELLEN <<< "$e"
    if [ "$name" = "$1" ]; then return 0; fi
  done
  P_UUID=""; P_QUELLEN=""
  return 1
}

zuletzt_drin() {   # "NAME UHRZEIT" der Platte, die Restwell seit dem Start des Rechners zuletzt abgeschaltet hat, sonst nichts
  local f="${ANZEIGE:-/var/lib/sicherung/anzeige}/extern-aus" seit
  seit="$(stat -c %Y "$f" 2>/dev/null)" || return 0
  if [ "$seit" -gt "$(awk '$1=="btime"{print $2}' /proc/stat)" ]; then echo "$(cat "$f") $(date -d "@$seit" +%H:%M)"; fi
}

cloud_kennung() {   # welches Archiv in der Cloud eingestellt ist, bei SFTP samt Server: Der steht nicht in CLOUD_ARCHIV
  local z=""
  if [[ "$CLOUD_ARCHIV" == sftp:* ]]; then
    z="$(awk '$1=="HostName"{h=$2} $1=="User"{u=$2} $1=="Port"{p=$2} END{if (h) print " " u "@" h ":" p}' "${KONF_DIR:-/etc/sicherung}/ssh/config" 2>/dev/null)" || true
  fi
  echo "$CLOUD_ARCHIV$z"
}

heimordner() {   # heimordner HOME DOCUMENTS|PICTURES|DESKTOP VORGABE: wie der Ordner auf diesem Rechner heißt
  local o
  # shellcheck disable=SC2016
  o="$(sed -n 's/^XDG_'"$2"'_DIR="\$HOME\/\([^"$`\\]\{1,\}\)"$/\1/p' "$1/.config/user-dirs.dirs" 2>/dev/null | tail -n 1)" || true
  echo "$1/${o:-$3}"
}

auftraege() {   # auftraege [DIENST...]: Namen der Aufträge, die gerade laufen. Rückgabe 1: ließ sich nicht feststellen. Das heißt nie „es läuft nichts“
  local z; z="$(systemctl list-units --plain --no-legend --state=active,activating,deactivating "${@:-sicherung-*.service}")" || return 1
  printf '%s\n' "$z" | awk 'NF {print $1}'
}

eingehaengt() {   # eingehaengt ORT: 0 ja, 1 nein, 2 nicht feststellbar. mountpoint unterscheidet „nein“ nicht von einem Lesefehler, etwa einer Platte, die nicht mehr antwortet
  ORT="$1" awk '{o = $5; while (match(o, /\\[0-7][0-7][0-7]/)) {z = substr(o, RSTART + 1, 3); o = substr(o, 1, RSTART - 1) sprintf("%c", substr(z, 1, 1) * 64 + substr(z, 2, 1) * 8 + substr(z, 3, 1)) substr(o, RSTART + 4)}}
    o == ENVIRON["ORT"] {da = 1} END {exit NR == 0 ? 2 : !da}' "${MOUNTINFO:-/proc/self/mountinfo}"
}

ist_intern() { [ -n "$I_NAME" ] && { [ "$1" = "$I_NAME" ] || [ "$1" = intern ]; }; }

standard_ziel() {   # das Ziel, wenn keins genannt ist: interne Platte, sonst die erste externe, sonst die Cloud
  if [ -n "$I_NAME" ]; then echo "$I_NAME"
  elif [ ${#EXTERNE[@]} -gt 0 ]; then echo "${EXTERNE[0]%%|*}"
  else echo cloud; fi
}

alle_laufwerke() {   # jedes eingetragene Laufwerk einmal, das eingehängt sein muss
  local e l
  { for e in "${QUELLEN[@]}"; do IFS='|' read -r _ _ l _ <<< "$e"; echo "$l"; done
    if [ "$I_ART" = ort ]; then echo "$I_WO"; fi; } | awk 'NF && !gesehen[$0]++'
}

laufwerke_fuer() {   # laufwerke_fuer AUFTRAG [PLATTE]: Einhängepunkte, ohne die der Auftrag nicht laufen kann
  local q quellen="" l
  case "$1" in
    taeglich|vorab) quellen="$I_QUELLEN" ;;
    extern) if platte_lesen "${2:-}"; then quellen="$P_QUELLEN"; fi ;;
    cloud)
      while IFS= read -r l; do
        # auch dann, wenn das Laufwerk selbst und nicht nur ein Ordner darauf in der Liste steht
        if awk -v l="$l" '/^#/{next} $0==l || index($0, l "/")==1 {t=1} END{exit !t}' /etc/sicherung/cloud.txt /etc/sicherung/container.txt; then echo "$l"; fi
      done < <(alle_laufwerke)
      return 0 ;;
    *) return 0 ;;
  esac
  { for q in $quellen; do if quelle_lesen "$q"; then echo "$Q_LAUFWERK"; fi; done
    if [ "$I_ART" = ort ]; then echo "$I_WO"; fi; } | awk 'NF && !gesehen[$0]++'
}

laufwerke_da() {   # laufwerke_da AUFTRAG [PLATTE]: ist gerade alles eingehängt, was er braucht?
  local l
  while IFS= read -r l; do mountpoint -q "$l" || return 1; done < <(laufwerke_fuer "$@")
}

platz() {   # platz: liest die Ausgabe von "df -h" und warnt ab 85 % Belegung
  local groesse frei prozent
  read -r _ groesse _ frei prozent _ < <(tail -n 1)
  if ! [[ "${prozent:-}" =~ ^[0-9]+%$ ]]; then sag 'Freier Platz: unbekannt'; return 1; fi
  if [ "${prozent%\%}" -ge 85 ]; then sag '⚠️ WENIG PLATZ: %s von %s frei (%s belegt)' "$frei" "$groesse" "$prozent"
  else sag 'Frei: %s von %s (%s belegt)' "$frei" "$groesse" "$prozent"; fi
}

platz_intern() {   # freier Platz der internen Platte, wie ihn der Aufrufer sieht; leer = gerade nicht zu ermitteln
  local aus
  case "$I_ART" in
    ort|uuid) mountpoint -q "$I_ORT" 2>/dev/null || return 0 ;;     # sonst käme der Platz der Systemplatte heraus
    system) ;;
    *) return 0 ;;
  esac
  aus="$(LC_ALL=C timeout 5 df -h "$I_ORT" 2>/dev/null)" || return 0
  if aus="$(platz <<< "$aus")"; then echo "$aus"; fi
}

limit_jetzt() {   # Upload-Limit zur aktuellen Uhrzeit; das zweite Zeitfenster darf über Mitternacht gehen
  local jetzt von bis
  if [ -n "${CLOUD_LIMIT_ZWEI:-}" ]; then
    jetzt="$(date +%H%M)"; von="${CLOUD_ZWEI_VON/:/}"; bis="${CLOUD_ZWEI_BIS/:/}"
    if [ "$von" -lt "$bis" ]; then
      if [ "$jetzt" -ge "$von" ] && [ "$jetzt" -lt "$bis" ]; then echo "$CLOUD_LIMIT_ZWEI"; return; fi
    elif [ "$jetzt" -ge "$von" ] || [ "$jetzt" -lt "$bis" ]; then echo "$CLOUD_LIMIT_ZWEI"; return; fi
  fi
  echo "${CLOUD_LIMIT:-0}"
}

STROM="${STROM:-/sys/class/power_supply}"      # änderbar nur für Tests
auf_akku() {   # nur wenn es einen Akku gibt und kein Netzteil Strom liefert
  local d akku=""
  for d in "$STROM"/*; do
    [ -r "$d/type" ] || continue
    case "$(cat "$d/type")" in
      # Akkus von Maus oder Kopfhörer haben den Geltungsbereich "Device"
      Battery) if [ "$(cat "$d/scope" 2>/dev/null)" != Device ]; then akku=1; fi ;;
      *) if [ "$(cat "$d/online" 2>/dev/null || echo 0)" != 0 ]; then return 1; fi ;;
    esac
  done
  [ -n "$akku" ]
}

getaktet() {   # 1 = ja, 3 = vermutlich ja (z. B. Handy-Hotspot); ohne NetworkManager: nein
  case "$(busctl --timeout=5 get-property org.freedesktop.NetworkManager /org/freedesktop/NetworkManager \
    org.freedesktop.NetworkManager Metered 2>/dev/null)" in "u 1"|"u 3") return 0 ;; esac
  return 1
}

cloud_wartet() {   # nennt den Grund, warum gerade nicht hochgeladen werden soll; 1 = es spricht nichts dagegen
  if [ -e /var/lib/sicherung/anzeige/cloud-trotzdem ]; then return 1; fi      # von Hand gestartet
  if [ "${CLOUD_AKKU:-ja}" = nein ] && auf_akku; then sag 'Akkubetrieb'; return 0; fi
  if [ "${CLOUD_GETAKTET:-ja}" = nein ] && getaktet; then sag 'Handy-Hotspot oder Netz mit begrenztem Datenvolumen'; return 0; fi
  return 1
}
