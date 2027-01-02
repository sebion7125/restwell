#!/bin/bash -p
# Die wenigen Handgriffe der Sicherung, für die Linux root verlangt. Dieses Skript darf
# ohne Passwort gestartet werden (sudo-Regel), kann deshalb nur genau das hier:
#   starten AUFTRAG [NAME]   einen der festen Aufträge starten und auf das Ende warten
#   stoppen AUFTRAG [NAME]   ihn abbrechen
#   cloud-pause MINUTEN | cloud-weiter   Upload anhalten (0 = bis auf Weiteres) bzw. fortsetzen
#   anmelden ORT             Laufwerk aus /etc/sicherung/laufwerke einhängen (Passwort von stdin)
#   stoppen taeglich endgueltig   ... und auch nicht nachholen (sonst geschieht das von selbst)
#   abmelden                 beim Abmelden alle VeraCrypt-Laufwerke aushängen
#   einhaengen NAME          eingetragene externe Platte unzugänglich einhängen (Passwort von stdin)
#   abgeben                  externe Platte aushängen und abschalten, wenn nichts mehr läuft
#   vorsicherung ZIEL        die nächste Sicherung nach taeglich, cloud oder extern-NAME behalten und danach nachweisen, was darin ist (Auftrag von
#                            stdin, siehe zurueckdrehen.py). Höchstens zehnmal am Tag
#   suchen                   abgeschaltete, noch steckende Platte wieder anmelden
# Nur für die Dienste: bereit AUFTRAG [NAME] | fertig NAME | schlafen AUFTRAG | meldung ART TEXT | cloud-takt | intern-loesen
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C.UTF-8
umask 022
KONF=/etc/sicherung/sicherung.conf
LIB=/usr/local/lib/sicherung
RUN=/run/sicherung
EXT="$RUN/extern"
ANZEIGE=/var/lib/sicherung/anzeige
# Wie in dienst.sh: Diese Sperre hält jeder bis zu seinem Ende. Läuft gerade ein Update, erst danach weiter, und zwar mit der Fassung, die dann gilt. Beide Variablen kommen
# nur von Restwell selbst, sudo lässt sie nicht durch. „gehalten“: verwalten.sh oder deinstallieren.sh hat die Sperre schon für sich allein
GESPERRT=""
# Aus einem Dienst heraus gestartet, stecken wir in dessen eigener Sicht auf das Dateisystem.
# Ein- und Aushängen muss aber im echten System geschehen.
if [ "$(id -u)" -eq 0 ] && [ "$(readlink /proc/self/ns/mnt)" != "$(readlink /proc/1/ns/mnt)" ]; then exec nsenter -t 1 -m -- "$0" "$@"; fi
# Wurde ein Update mitten im Umschalten unterbrochen, zuerst zu Ende bringen. Das braucht die Sperre für sich allein, deshalb davor.
# Gelingt es nicht, sichert dienst.sh nichts und sagt es. Laufwerke gehen trotzdem
if [ "$(id -u)" -eq 0 ] && [ -z "${RESTWELL_GEWARTET:-}" ]; then "$LIB/abschliessen.sh" || true; fi
if [ "${RESTWELL_UMSCHALTEN:-}" != gehalten ] && [ -z "${RESTWELL_GEWARTET:-}" ]; then
  { { exec 6>> /run/restwell-umschalten; } 2>/dev/null && chown root:sicherung /run/restwell-umschalten && chmod 640 /run/restwell-umschalten && flock -s -w 180 6; } || GESPERRT=1
  if [ -z "$GESPERRT" ] && ! [ "/proc/$$/fd/255" -ef "$LIB/helfer.sh" ]; then export RESTWELL_GEWARTET=1; exec "$LIB/helfer.sh" "$@"; fi
fi
unset RESTWELL_GEWARTET
# Diese beiden lassen manchmal einen Prozess laufen, der sonst die Sperren behielte
veracrypt() { command veracrypt "$@" 6>&- 9>&-; }
mount() { command mount "$@" 6>&- 9>&-; }
# shellcheck source=texte.sh
source "$LIB/texte.sh"
fehler() { echo "$*" >&2; exit 1; }
[ -z "$GESPERRT" ] || fehler "$(txt 'Restwell wird gerade aktualisiert, und das dauert länger als üblich. Deshalb beginnt jetzt nichts Neues. Versuche es in ein paar Minuten noch einmal. Bleibt das so, starte den Rechner neu.')"
[ "$(id -u)" -eq 0 ] || fehler "$(txt 'nur als root')"
[ "$(stat -c '%u %a' "$KONF")" = "0 644" ] || fehler "$(txt '%s muss root gehören und Rechte 644 haben' "$KONF")"
# shellcheck source=sicherung.conf
source "$KONF"
# shellcheck source=gemeinsam.sh
source "$LIB/gemeinsam.sh"
SUID="$(id -u sicherung)"; SGID="$(id -g sicherung)"
install -d -o root -g sicherung -m 750 "$RUN"
[ -d "$RUN/h" ] || mkdir "$RUN/h"; [ -d "$EXT" ] || mkdir "$EXT"

als_dienst() { setpriv --reuid="$SUID" --regid="$SGID" --init-groups --no-new-privs -- "$@"; }
meldung() {   # erscheint über "sicherung.sh melder" auf dem Bildschirm
  echo "$2"
  # shellcheck disable=SC2016
  printf '%s\t%s\n' "$1" "${2//$'\n'/\\n}" | als_dienst sh -c 'umask 027; cat >> /var/lib/sicherung/anzeige/meldungen'
}

unit() {   # unit AUFTRAG [NAME]
  case "$1" in
    taeglich|vorab|cloud|bericht|status|status-cloud|system) echo "sicherung-$1.service" ;;
    abfrage|sitzung|staende) echo "sicherung-$1.service" ;;
    extern) eintrag "${2:-}"; echo "sicherung-extern@$NAME.service" ;;
    *) fehler "$(txt 'unbekannter Auftrag: %s' "$1")" ;;
  esac
}
eintrag() {   # setzt NAME und UUID einer eingetragenen Platte
  NAME=""; if platte_lesen "$1"; then NAME="$1"; UUID="$P_UUID"; fi
  [[ "$NAME" =~ ^[A-Za-z0-9]+$ && "$UUID" =~ ^[0-9a-fA-F-]+$ ]] || fehler "$(txt 'Platte "%s" ist nicht eingetragen' "$1")"
}
beschaeftigt() {   # läuft etwas, das eine externe Platte benutzt? Lässt es sich nicht feststellen, gilt das als Ja
  local l; l="$(auftraege 'sicherung-extern@*.service' sicherung-abfrage.service sicherung-sitzung.service sicherung-staende.service)" || return 0
  [ -n "$l" ]
}
geraet() { readlink -e "/dev/disk/by-partuuid/${1,,}" || fehler "$(txt 'Platte ist nicht angeschlossen')"; }

veracrypt_einhaengen() {   # veracrypt_einhaengen GERÄT ORT ART OPTIONEN; Passwort von stdin, Rückgabe 3 = falsches Passwort
  local aus rc=0 geheim
  IFS= read -r geheim || true
  aus="$(printf '%s\n' "$geheim" | veracrypt --text --non-interactive --stdin --mount "$1" "$2" ${3:+"--mount-options=$3"} "--fs-options=$4" 2>&1)" || rc=$?
  if [ "$rc" -ne 0 ] && ! grep -qiE 'incorrect|passwor' <<< "$aus"; then
    # Das Passwort stimmt, nur das Einhängen nicht: ältere VeraCrypt-Versionen kennen "kernelntfs" nicht,
    # und ext4 verträgt keine Angaben zum Besitzer. Dann nur entschlüsseln und selbst einhängen.
    rc=0; aus+=$'\n'"$(veracrypt_selbst "$1" "$2" "$4" "$geheim" 2>&1)" || rc=$?
  fi
  if [ "$rc" -ne 0 ]; then
    printf '%s\n' "$aus" >&2
    if grep -qiE 'incorrect|passwor' <<< "$aus"; then exit 3; fi
    exit 1
  fi
}

veracrypt_selbst() {   # veracrypt_selbst GERÄT ORT OPTIONEN PASSWORT
  local ab art
  veracrypt --text --non-interactive --dismount "$1" >/dev/null 2>&1 || true      # Rest des ersten Versuchs
  printf '%s\n' "$4" | veracrypt --text --non-interactive --stdin --filesystem=none --mount "$1" || return 1
  ab="$(veracrypt --text --non-interactive --list "$1" | awk '{for (i=1; i<=NF; i++) if ($i ~ "^/dev/mapper/") {print $i; exit}}')"
  if [ -b "$ab" ]; then
    art="$(blkid -p -o value -s TYPE "$ab" || true)"
    case "$art" in
      ntfs) mount -t ntfs3 -o "$3" "$ab" "$2" && return 0 ;;
      exfat|vfat) mount -t "$art" -o "$3" "$ab" "$2" && return 0 ;;
      ext4|xfs|btrfs) mount -o nosuid,nodev "$ab" "$2" && return 0 ;;
      *) sag 'In dem VeraCrypt-Volume ist kein bekanntes Dateisystem' ;;
    esac
  fi
  veracrypt --text --non-interactive --dismount "$1" >/dev/null 2>&1 || true
  return 1
}

archiv_vorbereiten() {   # Ordner anlegen; auf Dateisystemen mit Besitzern gehört er allein dem Dienst
  [ ! -L "$1" ] || fehler "$(txt '%s ist eine Verknüpfung, das ist nicht erlaubt' "$1")"
  [ -d "$1" ] || mkdir "$1"
  # ntfs3 merkt sich ebenfalls Besitzer: Was root anlegt, gehört trotz uid= beim Einhängen root
  case "$(findmnt -no FSTYPE -T "$1" | tail -n 1)" in
    ext4|xfs|btrfs|ntfs3)
      if [ "$(stat -c %u "$1")" != "$SUID" ]; then
        sag 'Übergebe %s an den Sicherungsdienst ...' "$1"
        chown -hR sicherung:sicherung "$1"
      fi
      chmod 700 "$1" ;;
  esac
}

leeren() {   # leeren ORT: alles aushängen, auch mehrfach übereinander. 0 nur, wenn danach sicher nichts mehr dort hängt
  local da
  while true; do
    da=0; eingehaengt "$1" || da=$?
    if [ "$da" = 2 ]; then return 1; fi      # nicht festzustellen
    if [ "$da" = 1 ] && ! mountpoint -q "$1"; then return 0; fi
    umount "$1" || return 1
  done
}

innen_loesen() {   # Abdeckung und Zugang des Dienstes entfernen, auch mehrfach übereinander liegende
  local p orte=("$RUN/h")
  case "$I_ART" in ort) orte=("$I_ORT/$ARCHIV_NAME" "$RUN/h") ;; uuid) orte=("$RUN/h" "$I_ORT") ;; esac
  for p in "${orte[@]}"; do leeren "$p" || return 1; done
}

partition_einhaengen() {   # partition_einhaengen GERÄT ORT: unverschlüsselt formatierte Partition, nur für den Dienst
  local opt=nosuid,nodev,noexec eigen="uid=$SUID,gid=$SGID,umask=077" art
  art="$(blkid -p -o value -s TYPE "$1" || true)"
  case "$art" in
    ext4|xfs|btrfs) mount -o "$opt" "$1" "$2" ;;
    ntfs) mount -t ntfs3 -o "$opt,$eigen" "$1" "$2" ;;
    exfat|vfat) mount -t "$art" -o "$opt,$eigen" "$1" "$2" ;;
    *) fehler "$(txt 'unbekanntes Dateisystem auf %s' "$1")" ;;
  esac
}

fremd_aushaengen() {   # fremd_aushaengen GERÄT NAME: Plasma hängt unverschlüsselte Platten gern selbst ein (/run/media/...).
  # Dort aushängen, damit das Archiv nicht offen liegt. Geht nicht, wenn etwas darauf offen ist.
  local wo liste; liste="$(lsblk -nro MOUNTPOINTS "$1")" || fehler "$(txt 'Ob die Platte "%s" schon irgendwo eingehängt ist, ließ sich nicht feststellen. Stecke sie neu an und versuche es noch einmal' "$2")"
  while read -r wo; do
    wo="$(printf '%b' "$wo")"
    case "$wo" in
      "") ;;
      /run/media/*|/media/*) umount "$wo" || fehler "$(txt 'Auf der Platte "%s" ist noch etwas geöffnet (%s). Bitte schließen und noch einmal starten' "$2" "$wo")" ;;
      *) fehler "$(txt 'Die Platte "%s" ist schon unter %s eingehängt. Bitte dort aushängen und noch einmal starten' "$2" "$wo")" ;;
    esac
  done < <(printf '%s\n' "$liste")
}

innen_schuetzen() (   # Archiv der internen Platte für den Dienst nach $RUN/h holen und am alten Ort verdecken
  ort="$I_ORT/$ARCHIV_NAME"
  exec 8> "$RUN/h-sperre"; flock 8 || exit 1
  case "$I_ART" in
    "") innen_loesen; exit 0 ;;
    ort) mountpoint -q "$I_ORT" || exit 0 ;;
    uuid)
      if ! mountpoint -q "$I_ORT"; then
        dev="$(readlink -e "/dev/disk/by-partuuid/${I_WO,,}")" || { sag 'Interne Platte "%s" nicht gefunden' "$I_NAME"; exit 0; }
        leeren "$RUN/h" || exit 1
        install -d -o root -g root -m 755 "$I_ORT"      # erreichbar nur über $RUN, das ist zu
        fremd_aushaengen "$dev" "$I_NAME"
        partition_einhaengen "$dev" "$I_ORT" || exit 1
      fi ;;
    system) install -d -o sicherung -g sicherung -m 700 "$I_ORT" ;;
  esac
  h="$(stat -c %d "$I_ORT")"
  if [ "$I_ART" != ort ]; then   # liegt schon an einem Ort, an den niemand sonst kommt: nur bereitstellen
    # Kam an diesem Ort inzwischen ein anderes Laufwerk dazu, zeigt $RUN/h noch auf das alte. Dort weiterzusichern und „fertig“ zu melden wäre falsch
    if mountpoint -q "$RUN/h" && [ "$(stat -c %d "$RUN/h")" != "$h" ]; then leeren "$RUN/h" || exit 1; fi
    if ! mountpoint -q "$RUN/h"; then
      archiv_vorbereiten "$ort"
      mount --bind "$ort" "$RUN/h" && mount --make-private "$RUN/h" || exit 1
    fi
    [ "$(stat -c %d "$RUN/h")" = "$h" ] || { sag 'Das Archiv der internen Platte ließ sich nicht bereitstellen' >&2; exit 1; }
    exit 0
  fi
  # Schon richtig? Der Dienst sieht die Platte, am alten Ort liegt etwas anderes darüber.
  if ! mountpoint -q "$RUN/h" || [ "$(stat -c %d "$RUN/h")" != "$h" ] || [ "$(stat -c %d "$ort")" = "$h" ]; then
    innen_loesen || exit 1
    archiv_vorbereiten "$ort"
    mount --bind "$ort" "$RUN/h" || exit 1
    # Ohne diese Zeile gibt der Kernel die Abdeckung an die Kopie weiter und sperrt auch den Dienst aus
    mount --make-private "$RUN/h"
    mount --bind "$LIB/gesperrt" "$ort"
    mount -o remount,bind,ro "$ort"
  fi
  [ "$(stat -c %d "$RUN/h")" = "$h" ] && [ "$(stat -c %d "$ort")" != "$h" ] || { sag 'Das Archiv auf der internen Platte ließ sich nicht richtig abdecken' >&2; exit 1; }
)

extern_einhaengen() {
  local dev rc da
  exec 9> "$RUN/extern-sperre"; flock -w 30 9 || fehler "$(txt 'Eine andere Platte wird gerade eingehängt')"
  eintrag "$1"; dev="$(geraet "$UUID")"
  da=0; eingehaengt "$EXT" || da=$?
  if [ "$da" != 1 ]; then
    if [ "$(cat "$RUN/extern-name")" = "$NAME" ]; then return 0; fi
    fehler "$(txt 'Es ist noch die Platte "%s" eingehängt' "$(cat "$RUN/extern-name")")"
  fi
  fremd_aushaengen "$dev" "$NAME"
  case "$(blkid -p -o value -s TYPE "$dev" || true)" in
    "") veracrypt_einhaengen "$dev" "$EXT" kernelntfs "uid=$SUID,gid=$SGID,umask=077,nosuid,nodev"; echo veracrypt > "$RUN/extern-art" ;;
    *) partition_einhaengen "$dev" "$EXT"; echo normal > "$RUN/extern-art" ;;
  esac
  mountpoint -q "$EXT" || fehler "$(txt 'Die Platte wurde nicht eingehängt')"
  echo "$NAME" > "$RUN/extern-name"
  rc=0; ( archiv_vorbereiten "$EXT/$ARCHIV_NAME" ) || rc=$?
  if [ "$rc" -ne 0 ]; then extern_loesen; exit 1; fi
  [ -e "$EXT/$ARCHIV_NAME/config" ] || echo "NOCH_LEER"      # für sicherung.sh
  # Anleitung und Wiederherstellung griffbereit neben das Archiv legen
  beilegen
}

beilegen() {   # Die Platte kann an einem fremden Rechner gewesen sein. Liegt dort statt einer Datei oder eines Ordners eine Verknüpfung, schriebe root sonst
  # an deren Ziel. Deshalb entsteht alles neu daneben (mktemp folgt keiner Verknüpfung) und wird an seinen Platz umbenannt (-T: nie in etwas hinein)
  # Das Skript kommt auch dann auf die Platte, wenn der Ordner nicht klappt: Home, Programme und Einstellungen holt es allein zurück
  local f neu="" alt=""
  if { neu="$(mktemp -d "$EXT/.restwell.XXXXXX")" && chmod 755 "$neu" && mkdir "$neu/sprachen" && cp "$LIB"/{texte.sh,sprache.py,staendewahl.py,rechner.py,dateien.py,haertung.conf} "$neu/" \
      && cp "$LIB"/sprachen/*.po "$neu/sprachen/"; } 2>/dev/null; then
    if [ -e "$EXT/restwell-sprache" ] || [ -L "$EXT/restwell-sprache" ]; then
      alt="$(mktemp -d "$EXT/.restwell.XXXXXX")" && mv -T "$EXT/restwell-sprache" "$alt/alt"
    fi 2>/dev/null
    if ! mv -T "$neu" "$EXT/restwell-sprache" 2>/dev/null; then
      rm -rf --one-file-system "$neu"; neu=""
      if [ -n "$alt" ]; then mv -T "$alt/alt" "$EXT/restwell-sprache" 2>/dev/null; fi
    fi
    if [ -n "$alt" ]; then rm -rf --one-file-system "$alt"; fi
  else [ -z "$neu" ] || rm -rf --one-file-system "$neu"; neu=""; fi
  if [ -z "$neu" ]; then sag 'Hinweis: %s nicht kopiert' "restwell-sprache"; fi
  for f in wiederherstellen.sh LIESMICH.md; do
    neu=""
    { neu="$(mktemp "$EXT/.restwell.XXXXXX")" && cp -T "$LIB/$f" "$neu" && chmod --reference="$LIB/$f" "$neu" && mv -fT "$neu" "$EXT/$f"; } 2>/dev/null \
      || { [ -z "$neu" ] || rm -f "$neu"; sag 'Hinweis: %s nicht kopiert' "$f"; }
  done
}

stilllegen() {   # Platte anhalten und abmelden, danach darf sie heraus
  local dev platte orte arten
  dev="$(geraet "$1")"; platte="$(lsblk -dnro PKNAME "$dev")"
  [[ "$platte" =~ ^sd[a-z]+$ ]] || fehler "$(txt 'keine SATA- oder USB-Platte: %s' "$platte")"
  # Nichts darf mehr eingehängt oder entschlüsselt sein (auch andere Partitionen).
  orte="$(lsblk -nro MOUNTPOINTS "/dev/$platte")" && arten="$(lsblk -nro TYPE "/dev/$platte")" && [ -n "$arten" ] || fehler "$(txt 'noch in Benutzung')"
  [[ "$orte" =~ ^[[:space:]]*$ ]] || fehler "$(txt 'noch eingehängt')"
  [[ "$arten"$'\n' =~ ^((disk|part)$'\n')+$ ]] || fehler "$(txt 'noch in Benutzung')"
  # Als Teil des Dienstes ist der direkte Zugriff auf das Gerät gesperrt, dann genügt sync: Alles ist
  # schon ausgehängt, und beim Abmelden leert der Kernel den Schreibpuffer der Platte selbst.
  sync; blockdev --flushbufs "/dev/$platte" 2>/dev/null || true
  echo 1 > "/sys/block/$platte/device/delete"
  sleep 8   # Auslaufen abwarten
}

extern_loesen() {
  local da; sync
  for _ in 1 2 3 4 5 6; do
    if [ "$(cat "$RUN/extern-art" 2>/dev/null)" = veracrypt ]; then
      veracrypt --text --non-interactive --dismount "$EXT" >/dev/null 2>&1 || true
    else umount "$EXT" 2>/dev/null || true; fi
    da=0; eingehaengt "$EXT" || da=$?      # Nur ein sicheres Nein zählt, sonst hieße es, die Platte dürfe heraus
    if [ "$da" = 1 ]; then rm -f "$RUN/extern-name" "$RUN/extern-art" "$RUN/freigabe"; return 0; fi
    sleep 5
  done
  return 1
}

extern_fertig() {
  local da=0; eingehaengt "$EXT" || da=$?
  [ "$da" != 1 ] || return 0
  local name; name="$(cat "$RUN/extern-name")"
  if ! extern_loesen; then
    meldung fehler "$(txt 'Externe Platte ließ sich NICHT aushängen. Noch nicht abziehen!')"; return 1
  fi
  if [ "${EXTERN_ABSCHALTEN:-ja}" = nein ]; then
    meldung info "$(txt 'Platte "%s" ist fertig und bleibt angeschlossen. Vor dem Abziehen bitte auswerfen.' "$name")"; return 0
  fi
  eintrag "$name"
  if (stilllegen "$UUID"); then
    anzeige_datei "echo $name > extern-aus" || true      # welche Platte vermutlich noch im Gehäuse steckt
    meldung info "$(txt 'Platte "%s" ist abgeschaltet und kann heraus.' "$name")"
  else meldung info "$(txt 'Platte "%s" ist ausgehängt, läuft aber noch. Am besten erst nach dem Herunterfahren herausnehmen.' "$name")"; fi
}

warten_auf_laufwerke() {   # warten_auf_laufwerke AUFTRAG [NAME]
  local noetig p t=0 text=""
  mapfile -t noetig < <(laufwerke_fuer "$@")
  for p in "${noetig[@]}"; do
    # Die Platten kommen erst mit deiner Anmeldung. Die Wartezeit läuft deshalb erst ab dann.
    until mountpoint -q "$p"; do
      if [ "$text" != "$p" ]; then      # sonst sieht es aus, als hinge der Start
        text="$p"
        if [ "$1" = extern ]; then meldung info "$(txt 'Die Sicherung auf "%s" wartet auf das Laufwerk %s. Sobald es eingehängt ist, geht es weiter.' "$2" "$p")" || true
        else sag 'Warte auf das Laufwerk %s. Sobald es eingehängt ist, geht es weiter.' "$p"; fi
      fi
      [ "$t" -lt "$WARTEN" ] || return 0
      sleep 5
      case "$(loginctl show-user "$BENUTZER" -p State --value 2>/dev/null)" in active|online) t=$((t + 5)) ;; esac
    done
  done
}

bereit() {   # vor dem Start eines Auftrags: auf Laufwerke warten, Archiv der internen Platte vorbereiten
  case "$1" in
    # Schon jetzt vormerken: Wird der Rechner während des Wartens ausgeschaltet, holt der Takt sie nach
    taeglich) anzeige_datei "touch taeglich-offen" ;;
    cloud) cloud_grund_merken ;;
  esac
  if [ "$1" != cloud ] || [ ! -s "$ANZEIGE/cloud-wartet" ]; then warten_auf_laufwerke "$@"; fi
  innen_schuetzen || sag 'Das Archiv der internen Platte ließ sich nicht vorbereiten'
}

# Fortsetzen, ohne auf die tägliche Sicherung zu warten (After= in der Unit gilt nur für den Zeitplan).
# Sonst stünde der Upload stundenlang, wenn die selbst hinter einer externen Platte wartet.
cloud_los() { systemctl start --no-block --job-mode=ignore-dependencies sicherung-cloud.service; }

anzeige_datei() { als_dienst sh -c "umask 027; cd $ANZEIGE && $1"; }

cloud_grund_merken() {   # steht in cloud-wartet etwas, wird gerade nicht hochgeladen, und die Oberfläche zeigt den Grund
  local g
  if g="$(cloud_wartet)"; then
    [ "$g" = "$(cat "$ANZEIGE/cloud-wartet" 2>/dev/null)" ] || anzeige_datei "echo '${g//\'/’}' > cloud-wartet"      # ein Apostroph beendete sonst den Befehl
  elif [ -e "$ANZEIGE/cloud-wartet" ]; then anzeige_datei "rm -f cloud-wartet"; fi
}

laeuft() { case "$(systemctl show -p ActiveState --value "$1")" in active|activating|deactivating|reloading) return 0 ;; esac; return 1; }

gerade_beendet() {   # gerade_beendet DIENST: vor weniger als einer Viertelstunde zu Ende gegangen, egal wie
  local t; t="$(systemctl show -p InactiveEnterTimestamp --value "$1")"
  [ -n "$t" ] && t="$(date -d "$t" +%s 2>/dev/null)" && [ $(( $(date +%s) - t )) -lt 900 ]
}

gestartet() { awk '$1=="btime"{print $2}' /proc/stat; }      # Start des Rechners als Unixzeit
abgewartet() {   # abgewartet DATEI: Viertelstunde seit dem letzten Versuch vorbei. War er vor einem Neustart, gleich weiter
  [ -z "$(find "$1" -mmin -15)" ] || [ "$(stat -c %Y "$1")" -lt "$(gestartet)" ]
}

takt() {   # alle fünf Minuten, falls etwas offen ist
  # Verpasste oder abgebrochene tägliche Sicherung nachholen, sobald alles da ist. Frühestens eine Viertelstunde nach
  # dem Abbruch, sonst käme sie einem Aushängen der Laufwerke in die Quere.
  if [ -e "$ANZEIGE/taeglich-offen" ] && abgewartet "$ANZEIGE/taeglich-offen" \
      && ! laeuft sicherung-taeglich.service && ! gerade_beendet sicherung-taeglich.service && laufwerke_da taeglich; then
    sag 'Hole die tägliche Sicherung nach.'
    systemctl start --no-block sicherung-taeglich.service
  fi
  if [ -z "$(find "$ANZEIGE/cloud-trotzdem" -mmin -720 2>/dev/null)" ]; then rm -f "$ANZEIGE/cloud-trotzdem"; fi
  if [ -n "${CLOUD_ARCHIV:-}" ]; then cloud_takt; fi
}

cloud_takt() {   # Unterbrochenes fortsetzen, abgelaufene Pause beenden, Limit nach Uhrzeit wechseln
  local a="$ANZEIGE" bis aktiv=""
  if laeuft sicherung-cloud.service; then aktiv=1; fi
  cloud_grund_merken
  if [ -e "$a/cloud-pause" ]; then
    bis="$(cat "$a/cloud-pause")"; [[ "$bis" =~ ^[0-9]+$ ]] || bis=0
    if [ "$bis" -eq 0 ] || [ "$bis" -gt "$(date +%s)" ]; then return 0; fi
    anzeige_datei "rm -f cloud-pause"
    [ -n "$aktiv" ] || cloud_los
  elif [ -s "$a/cloud-wartet" ]; then   # Akku oder getaktetes Netz: anhalten, es geht später von selbst weiter
    if [ -n "$aktiv" ] && [ -e "$a/fortschritt-cloud.json" ]; then
      sag 'Halte die Cloudsicherung an: %s' "$(cat "$a/cloud-wartet")"
      systemctl stop sicherung-cloud.service
      touch -d '-20 min' "$a/cloud-unfertig"      # danach ohne Wartezeit weiter
    fi
  elif [ -n "$aktiv" ]; then
    if [ -e /var/lib/sicherung/status/cloud-limit ] && [ -e "$a/fortschritt-cloud.json" ] \
        && [ "$(cat /var/lib/sicherung/status/cloud-limit)" != "$(limit_jetzt)" ]; then
      sag 'Neues Upload-Limit: %s KiB/s. Starte die Cloudsicherung dafür kurz neu.' "$(limit_jetzt)"
      : > "$RUN/cloud-neustart"      # sonst ginge der Rechner danach in den Standby
      systemctl stop sicherung-cloud.service; rm -f "$RUN/cloud-neustart"
      cloud_los
    fi
  # nach einem Fehlschlag eine Viertelstunde warten; die Datei wird bei jedem Versuch neu datiert
  elif [ -e "$a/cloud-unfertig" ] && abgewartet "$a/cloud-unfertig" && laufwerke_da cloud; then
    cloud_los
  fi
}

niemand_da() {   # nur, wenn der Wecker geweckt hat und seitdem keine Eingabe kam
  local s art typ fern liste gesperrt=""
  if [ ! -e /run/sicherung-geweckt ] || ! systemctl is-active --quiet sicherung-aufgewacht.service; then
    sag 'Nicht vom Wecker geweckt oder jemand war am Rechner.'; return 1
  fi
  liste="$(loginctl list-sessions --no-legend)" || return 1
  while read -r s _; do
    [ -n "$s" ] || continue
    art="$(loginctl show-session "$s" -p Class --value)" || return 1      # unbekannt: dann ist vielleicht jemand da
    [[ "$art" == user || "$art" == user-early ]] || continue
    fern="$(loginctl show-session "$s" -p Remote --value)" || return 1
    if [ "$fern" != no ]; then sag 'Jemand ist aus der Ferne angemeldet.'; return 1; fi
    typ="$(loginctl show-session "$s" -p Type --value)"
    if [[ "$typ" == wayland || "$typ" == x11 ]] \
        && [ "$(loginctl show-session "$s" -p LockedHint --value)" = yes ]; then gesperrt=1
    else sag 'Der Bildschirm ist nicht gesperrt.'; return 1; fi
  done < <(printf '%s\n' "$liste")
  [ -n "$gesperrt" ] || { sag 'Keine gesperrte Sitzung gefunden.'; return 1; }
}

schlafen() {   # nach der nächtlichen Sicherung zurück in den Standby, wenn niemand da ist
  local ich andere; ich="$(unit "$1")"
  if [ -e "$RUN/cloud-neustart" ]; then return 0; fi
  if [ "$1" = taeglich ] && systemctl is-active --quiet sicherung-cloud.timer && [ ! -s "$ANZEIGE/cloud-wartet" ]; then sag 'Danach folgt noch die Cloud.'; return 0; fi
  andere="$(auftraege)" || { sag 'Rechner bleibt an.'; return 0; }
  andere="$(printf '%s\n' "$andere" | awk -v ich="$ich" '$1 != ich && $1 != "sicherung-aufgewacht.service" && $1 != "sicherung-cloud-takt.service" {print $1}')"
  if [ -n "$andere" ]; then sag 'Es läuft noch: %s. Der Rechner bleibt an.' "$andere"; return 0; fi
  niemand_da || { sag 'Rechner bleibt an.'; return 0; }
  sag 'Gehe in einer Minute zurück in den Standby, falls niemand etwas eingibt.'
  sleep 60
  niemand_da || { sag 'Rechner bleibt an.'; return 0; }
  # laufende Programme mit Standby-Sperre (z. B. ein Video) werden beachtet
  systemctl suspend --check-inhibitors=yes
}

case "${1:-}" in
  starten) u="$(unit "${2:-}" "${3:-}")"
    case "$2" in abfrage|sitzung|staende) fehler "$(txt 'nur mit Passwort: sicherung.sh')" ;; esac
    if [ "$2" = cloud ]; then anzeige_datei "touch cloud-trotzdem"; fi      # von Hand gestartet gilt auch im Akkubetrieb
    if [ "$2" = extern ] && { ! mountpoint -q "$EXT" || [ "$(cat "$RUN/extern-name" 2>/dev/null)" != "$3" ]; }; then fehler "$(txt 'Platte "%s" ist nicht eingehängt' "$3")"; fi
    # Das wartet bis zum Ende des Auftrags, bei einem Upload tagelang. Die Sperre hält der Auftrag selbst, hier darf sie kein Update aufhalten
    exec 6>&-; exec systemctl start "$u" ;;
  stoppen)
    if [ "${2:-}" = taeglich ] && [ "${3:-}" = endgueltig ]; then anzeige_datei "rm -f taeglich-offen"; fi
    # von Hand abgebrochen: nicht gleich wieder fortsetzen, erst zur nächsten geplanten Zeit
    if [ "${2:-}" = cloud ]; then anzeige_datei "rm -f cloud-unfertig cloud-trotzdem"; fi
    u="$(unit "${2:-}" "${3:-}")"; systemctl stop "$u" 2>/dev/null ;;
  vorsicherung)      # Geprüft und abgelegt wird mit den Rechten des Dienstes, nicht als root
    [[ "${2:-}" =~ ^(taeglich|cloud|extern-[A-Za-z0-9]+)$ ]] || fehler "$(txt 'unbekannter Befehl')"
    head -c 200000 | als_dienst python3 -I "$LIB/zurueckdrehen.py" vorsicherung-annehmen "$2" ;;
  cloud-pause)
    [[ "${2:-}" =~ ^[0-9]{1,5}$ ]] || fehler "$(txt 'cloud-pause MINUTEN (0 = bis auf Weiteres)')"
    bis=0; if [ "$2" -gt 0 ]; then bis=$(( $(date +%s) + $2 * 60 )); fi
    anzeige_datei "echo $bis > cloud-pause.neu && mv cloud-pause.neu cloud-pause && touch cloud-unfertig"
    systemctl stop sicherung-cloud.service 2>/dev/null ;;
  cloud-weiter) anzeige_datei "rm -f cloud-pause"; cloud_los ;;
  anmelden)
    zeile="$(awk -F'|' -v o="${2:-}" '$2 == o' /etc/sicherung/laufwerke 2>/dev/null)" || true
    [ -n "$zeile" ] || fehler "$(txt '%s steht nicht in /etc/sicherung/laufwerke' "${2:-}")"
    IFS='|' read -r uuid ort art fsopt <<< "$zeile"
    mountpoint -q "$ort" && fehler "$(txt '%s ist schon eingehängt' "$ort")"
    veracrypt_einhaengen "$(geraet "$uuid")" "$ort" "$art" "$fsopt"
    [ "$I_ART" != ort ] || [ "$ort" != "$I_ORT" ] || innen_schuetzen || sag 'Hinweis: Das Archiv auf %s ist noch nicht geschützt' "$ort" ;;
  abmelden)
    l="$(auftraege)" && [[ "$l" != *sicherung-* || -z "$(printf '%s\n' "$l" | grep -vE 'aufgewacht|cloud-takt')" ]] \
      || fehler "$(txt 'Es läuft noch ein Auftrag der Sicherung, die Laufwerke bleiben eingehängt')"
    innen_loesen || fehler "$(txt 'Das Archiv auf der internen Platte wird noch benutzt')"
    rc=0; veracrypt --text --non-interactive --dismount || rc=$?
    innen_schuetzen || true   # falls die Platte noch benutzt wurde und eingehängt blieb
    exit "$rc" ;;
  einhaengen) extern_einhaengen "${2:-}" ;;
  abgeben) beschaeftigt && fehler "$(txt 'Die Platte wird noch benutzt')"
    if [ "${2:-}" = an ]; then extern_loesen; else extern_fertig; fi ;;   # an: nicht abschalten
  suchen) for h in /sys/class/scsi_host/host*/scan; do echo '- - -' > "$h"; done ;;
  bereit|fertig|schlafen|meldung|cloud-takt|intern-loesen)
    [ -z "${SUDO_UID:-}" ] || fehler "$(txt 'nur für die Dienste')"
    case "$1" in cloud-takt) takt ;; intern-loesen) innen_loesen ;; bereit) bereit "$2" "${3:-}" ;; fertig) extern_fertig ;; schlafen) schlafen "$2" ;; meldung) meldung "$2" "$3" ;; esac ;;
  *) fehler "$(txt 'unbekannter Befehl')" ;;
esac
