#!/bin/bash -p
# Alles, was dein Passwort verlangt. Wird von sicherung.sh und der Oberfläche über sudo bzw.
# das Passwortfenster (pkexec) gestartet. Abfragen laufen nicht als root, sondern in
# derselben Sandbox wie die Sicherung.
#   abfrage liste|probe|pruefen|schluessel|schluessel-neu|schluessel-weg|cloud-test|zugriff [ZIEL ...]
#   sitzung ZIEL [schluessel]    Archiv lesend öffnen bzw. Passwörter verwalten (für die Oberfläche)
#   oeffnen ZIEL                 Stände unter /mnt/sicherung-staende einhängen
#   freigabe | entwarnung        offenen Alarm übergehen bzw. aufheben
#   platte-neu NAME SERIENNUMMER QUELLE... | platte-aufnehmen NAME PARTUUID QUELLE...
#   platte-quellen NAME QUELLE... | platte-entfernen NAME | ordner-neu NAME PFAD | ordner-weg NAME
#   benutzer-neu NAME | benutzer-ohne NAME   anderen Benutzer dieses Rechners mitsichern bzw. nicht mehr daran erinnern
#   benutzer-geben NAME          tar von stdin in einen neuen Ordner in dessen Home legen
#   benutzer-holen NAME ZIEL STAND PFAD...   dasselbe direkt aus dem Archiv. STAND leer = der neueste
#   rechner ZIEL                 alles zeigen, was sich zurückholen lässt, und in einen neuen Ordner holen. Aufträge von stdin (rechner.py)
#   zurueckdrehen-liste ZIEL [STAND [SYSTEMSTAND]] | zurueckdrehen-holen ZIEL   Einstellungen aus einem früheren Stand, Plan von stdin
#   zurueckdrehen-wechseln NR [GESEHEN] | zurueckdrehen-verwerfen | zurueckdrehen-nochmal | zurueckdrehen-reparatur [kopie] | zurueckdrehen-inordnung GELESEN |
#   zurueckdrehen-entfernen NR [GESEHEN] | zurueckdrehen-herausholen NR   (zurueckdrehen.py)
#   intern-setzen NAME WO QUELLE...     interne Platte: PARTUUID, Einhängepunkt oder "system"
#   intern-neu NAME SERIENNUMMER QUELLE... | intern-weg
#   passwort-setzen              restic-Passwort von stdin, nur solange es noch keins gibt
#   passwort-zeigen              restic-Passwort ausgeben, nur für das Notfallblatt
#   assistent                    Plan des Einrichtungsassistenten von stdin ausführen (assistent.py)
#   rclone-speichern NAME        einen rclone-Zugang von stdin übernehmen
#   einstellen                   Einstellungen als JSON von stdin übernehmen (einstellen.py)
#   sftp-einrichten HOST BENUTZER PORT FINGERABDRUCK    Zugang per SFTP anlegen und ausprobieren. Passwort des
#                                Anbieters von stdin (darf leer sein), es wird nicht gespeichert
#   sprache KÜRZEL               Sprache für Oberfläche, Terminal und Berichte
#   telegram-speichern           Token und Chat von stdin übernehmen
#   deinstallieren behalten|alles   Restwell entfernen, Archive bleiben (deinstallieren.sh)
#   intern-loesen                Schutz des Archivs auf der internen Platte aufheben, um sie auszuhängen
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C.UTF-8
umask 022
KONF=/etc/sicherung/sicherung.conf
LIB=/usr/local/lib/sicherung
RUN=/run/sicherung
HELFER=/usr/local/sbin/sicherung-helfer
# Wie in dienst.sh: Diese Sperre hält jeder bis zu seinem Ende. Läuft gerade ein Update, erst danach weiter, und zwar mit der Fassung, die dann gilt.
# Wurde ein Update mitten im Umschalten unterbrochen, zuerst zu Ende bringen. Das braucht die Sperre für sich allein, deshalb davor
GESPERRT=""; unset RESTWELL_UMSCHALTEN
if [ -z "${RESTWELL_GEWARTET:-}" ]; then
  "$LIB/abschliessen.sh" || true      # ob es geklappt hat, zeigt unten die Liste „unfertig“
  { { exec 6>> /run/restwell-umschalten; } 2>/dev/null && chown root:sicherung /run/restwell-umschalten && chmod 640 /run/restwell-umschalten && flock -s -w 180 6; } || GESPERRT=1
  if [ -z "$GESPERRT" ] && ! [ "/proc/$$/fd/255" -ef "$LIB/verwalten.sh" ]; then export RESTWELL_GEWARTET=1; exec "$LIB/verwalten.sh" "$@"; fi
fi
unset RESTWELL_GEWARTET
mount() { command mount "$@" 6>&-; }      # kann einen Prozess laufen lassen, der sonst die Sperre behielte
# shellcheck source=texte.sh
source "$LIB/texte.sh"
fehler() { sag 'Abgebrochen: %s' "$*" >&2; exit 1; }
[ "$(id -u)" -eq 0 ] || fehler "$(txt 'nur als root')"
[ -z "$GESPERRT" ] || fehler "$(txt 'Restwell wird gerade aktualisiert, und das dauert länger als üblich. Deshalb beginnt jetzt nichts Neues. Versuche es in ein paar Minuten noch einmal. Bleibt das so, starte den Rechner neu.')"
[ ! -e "$LIB/unfertig" ] || fehler "$(txt 'Ein Update von Restwell wurde unterbrochen und ließ sich nicht zu Ende bringen. Starte den Rechner neu. Hilft das nicht, öffne ein Terminal und gib ein: sicherung.sh update')"
[ "$(stat -c '%u %a' "$KONF")" = "0 644" ] || fehler "$(txt '%s muss root gehören und Rechte 644 haben' "$KONF")"
# shellcheck source=sicherung.conf
source "$KONF"
# shellcheck source=gemeinsam.sh
source "$LIB/gemeinsam.sh"

sandbox() {   # sandbox UNITNAME PROGRAMM ARGUMENTE...
  local name="$1" z eig=() art=--pipe rc=0 regeln; shift
  # Ohne diese Regeln liefe die Abfrage mit mehr Rechten als nötig. Dann lieber gar nicht
  regeln="$(cat "$LIB/haertung.conf")" && [[ "$regeln" == *User=sicherung* ]] || fehler "$(txt 'Die Programme von Restwell sind unvollständig. Öffne ein Terminal und gib ein: sicherung.sh update')"
  while IFS= read -r z; do [ -z "$z" ] || eig+=(-p "$z"); done < <(printf '%s\n' "$regeln")
  if [ "${MIT_TASTATUR:-}" = 1 ]; then art=--pty; fi
  if systemctl is-active --quiet "$name.service"; then fehler "$(txt 'Es läuft schon eine andere Abfrage')"; fi
  trap 'systemctl stop "$name.service" 2>/dev/null' INT TERM HUP
  systemd-run --quiet --collect --wait "$art" --unit="$name" --description="Restwell: $(txt 'Abfrage des Archivs')" "${eig[@]}" \
    -p "ExecStartPre=+-$HELFER bereit abfrage" -- "$@" <&0 &
  wait $! || rc=$?
  # nach einem Signal kommt wait vorzeitig zurück, dann das Ende abwarten
  wait 2>/dev/null || true
  return "$rc"
}

eintragen() {   # Änderung an sicherung.conf, geprüft durch konfig.py
  python3 -I "$LIB/konfig.py" "$KONF" "$@"
  chown root:root "$KONF"; chmod 644 "$KONF"
}

vorab_pruefen() {   # vorab_pruefen platte|intern NAME QUELLE...: prüfen, ob der Eintrag gelingen wird, bevor etwas gelöscht ist
  local t; t="$(mktemp -d)"; cp "$KONF" "$t/probe.conf"
  if ! python3 -I "$LIB/konfig.py" "$t/probe.conf" "$1" "$2" 00000000-0000 "${@:3}"; then rm -rf "$t"; exit 1; fi
  rm -rf "$t"
}

formatieren() {   # formatieren NAME SERIENNUMMER [intern]: LÖSCHT DIE PLATTE, legt ext4 an, setzt UUID
  # Jede Abfrage muss gelungen sein, bevor ihre Antwort zählt. Nach einem Fehler kann sie leer sein oder nur ein Teil, und der sähe genauso gültig aus
  local name="$1" serie="$2" liste platten treffer dev teil u e a orte arten kennungen unklar rc
  unklar="$(txt 'Was auf der Platte ist, ließ sich nicht feststellen. Zur Sicherheit wird jetzt nichts formatiert')"
  # Verschlüsselte Laufwerke, die nicht offen sind, sehen aus wie leere Platten. Dann lieber gar nichts tun.
  liste="$(alle_laufwerke)" || fehler "$unklar"
  if [ -e /etc/sicherung/laufwerke ]; then a="$(cut -s -d'|' -f2 /etc/sicherung/laufwerke)" || fehler "$unklar"; liste+=$'\n'"$a"; fi
  platten="$(lsblk -dnpro NAME,SERIAL,TYPE)" || fehler "$unklar"
  while IFS= read -r a; do
    [ -z "$a" ] || mountpoint -q "$a" || fehler "$(txt '%s ist nicht eingehängt. Zur Sicherheit wird jetzt nichts formatiert' "$a")"
  done < <(printf '%s\n' "$liste")
  [ -n "$serie" ] || fehler "$(txt 'Seriennummer fehlt')"
  mapfile -t treffer < <(printf '%s\n' "$platten" | awk -v s="$serie" '$2==s && $3=="disk"{print $1}')
  [ ${#treffer[@]} -eq 1 ] || fehler "$(txt '%s Platten mit Seriennummer %s gefunden' "${#treffer[@]}" "$serie")"
  dev="${treffer[0]}"
  [[ "$dev" =~ ^/dev/sd[a-z]+$ ]] || { [ "${3:-}" = intern ] && [[ "$dev" =~ ^/dev/nvme[0-9]+n[0-9]+$ ]]; } || fehler "$(txt '%s ist keine SATA- oder USB-Platte' "$dev")"
  # nichts anfassen, was eingehängt, entschlüsselt oder schon Sicherungsplatte ist
  orte="$(lsblk -nro MOUNTPOINTS "$dev")" && arten="$(lsblk -nro TYPE "$dev")" && [ -n "$arten" ] && kennungen="$(lsblk -nro PARTUUID,UUID "$dev")" || fehler "$unklar"
  [[ "$orte" =~ ^[[:space:]]*$ ]] || fehler "$(txt 'auf %s ist noch etwas eingehängt' "$dev")"
  if ! [[ "$arten"$'\n' =~ ^((disk|part)$'\n')+$ ]]; then fehler "$(txt 'auf %s ist noch ein verschlüsseltes Volume offen' "$dev")"; fi
  while read -r u; do
    [ -n "$u" ] || continue
    for e in "${EXTERNE[@]}"; do
      if [[ "${e,,}" == *"|${u,,}|"* ]]; then fehler "$(txt 'das ist schon eine Sicherungsplatte')"; fi
    done
    if [ "${I_WO,,}" = "${u,,}" ]; then fehler "$(txt 'das ist die interne Sicherungsplatte')"; fi
    if [ -e /etc/sicherung/laufwerke ]; then
      rc=0; grep -qiF -- "$u|" /etc/sicherung/laufwerke || rc=$?      # 1: kommt nicht vor, 2: nicht lesbar
      case "$rc" in 0) fehler "$(txt 'das ist eins deiner eingetragenen Laufwerke')" ;; 1) ;; *) fehler "$unklar" ;; esac
    fi
    rc=0; grep -qiF -- "$u" /etc/fstab || rc=$?
    case "$rc" in 0) fehler "$(txt 'die Platte steht in /etc/fstab')" ;; 1) ;; *) fehler "$unklar" ;; esac
  done < <(printf '%s\n' "$kennungen" | tr ' ' '\n')
  wipefs -a "$dev" >/dev/null
  printf 'label: gpt\n,,L\n' | sfdisk --quiet --wipe always --wipe-partitions always "$dev" >&2
  udevadm settle
  teil="${dev}1"; [[ "$dev" != *nvme* ]] || teil="${dev}p1"
  [ -b "$teil" ] || fehler "$(txt 'Partition %s fehlt' "$teil")"
  mkfs.ext4 -q -m 0 -T largefile -L "$name" "$teil" >&2
  # Bis udev das neue Dateisystem kennt, sähe die Platte für die erste Sicherung verschlüsselt aus, und sie fragte nach einem Passwort
  udevadm trigger --settle "$teil" 2>/dev/null || udevadm settle
  UUID="$(blkid -p -o value -s PART_ENTRY_UUID "$teil")"
  [[ "$UUID" =~ ^[0-9a-fA-F-]+$ ]] || fehler "$(txt 'PARTUUID nicht lesbar')"
}

ziel_da() {   # externe Platte muss der Helfer schon eingehängt haben
  if ist_intern "$1"; then return 0; fi
  case "$1" in
    cloud) ;;
    *) [ "$(cat "$RUN/extern-name" 2>/dev/null)" = "$1" ] || fehler "$(txt 'Platte "%s" ist nicht eingehängt' "$1")" ;;
  esac
}

als_dienst() { setpriv --reuid=sicherung --regid=sicherung --clear-groups --no-new-privs "$@"; }

ziel_merken() {   # vor einem Wechsel festhalten, zu welchem Ziel der Merker gehört. Bis Testversion 17 war er leer
  local merker=/var/lib/sicherung/status/cloud-angelegt
  if [ -e "$merker" ] && [ ! -s "$merker" ]; then cloud_kennung | als_dienst tee "$merker" >/dev/null; fi
}

sftp_einrichten() {   # HOST BENUTZER PORT FINGERABDRUCK, Passwort von stdin. Der bisherige Zugang bleibt, bis der neue wirklich geht
  local S=/etc/sicherung/ssh such geheim="" befehl ssh_opt
  [[ "${1:-}" =~ ^[A-Za-z0-9][A-Za-z0-9.-]*$ && "${2:-}" =~ ^[A-Za-z0-9_][A-Za-z0-9._-]*$ && "${3:-}" =~ ^[0-9]{1,5}$ && "${4:-}" =~ ^SHA256:[A-Za-z0-9+/]{43}$ ]] \
    || fehler "HOST BENUTZER PORT FINGERABDRUCK"
  IFS= read -r geheim || true
  install -d -o root -g sicherung -m 750 "$S"
  if [ ! -f "$S/schluessel" ]; then ssh-keygen -q -t ed25519 -N "" -C "datensicherung@$(uname -n)" -f "$S/schluessel"; fi
  chown root:sicherung "$S/schluessel"; chmod 640 "$S/schluessel"
  # als Dienst lesen: bei root bemängelt ssh-keygen das Leserecht der Gruppe
  als_dienst ssh-keygen -y -f "$S/schluessel" > "$S/schluessel.pub"
  # Mit dem Server spricht nur ein Prozess ohne Rechte, die Antwort kommt schließlich von außen
  such="$1"; if [ "$3" != 22 ]; then such="[$1]:$3"; fi
  als_dienst ssh-keyscan -T 15 -p "$3" -t ed25519 "$1" 2>/dev/null | grep -F "$such ssh-ed25519 " | head -n 1 > "$S/known_hosts.neu" || true
  [ -s "$S/known_hosts.neu" ] || fehler "$(txt '%s antwortet nicht auf Port %s' "$1" "$3")"
  [ "$(ssh-keygen -lf "$S/known_hosts.neu" | awk '{print $2}')" = "$4" ] || fehler "$(txt 'Der Fingerabdruck passt nicht')"
  printf 'Host storagebox\n  HostName %s\n  User %s\n  Port %s\n  IdentityFile %s/schluessel\n  IdentitiesOnly yes\n  UserKnownHostsFile %s/known_hosts\n  StrictHostKeyChecking yes\n  ServerAliveInterval 60\n' \
    "$1" "$2" "$3" "$S" "$S" > "$S/config.neu"
  chown root:sicherung "$S"/*; chmod 640 "$S"/*
  ssh_opt=(-F "$S/config.neu" -o "UserKnownHostsFile=$S/known_hosts.neu" -o ConnectTimeout=20)
  # über sftp statt ssh: So klappt die Probe auch bei Servern, die gar keine Befehle annehmen
  schluessel_geht() { als_dienst timeout 60 sftp -q "${ssh_opt[@]}" -b - storagebox <<< pwd >/dev/null 2>&1; }
  if ! schluessel_geht; then
    [ -n "$geheim" ] || fehler "$(txt 'Der Schlüssel der Sicherung ist dort noch nicht hinterlegt, dafür wird einmal das Passwort des Anbieters gebraucht')"
    GEHEIM_ORT="$(mktemp -d /run/sicherung-XXXXXX)"; trap 'rm -rf "${GEHEIM_ORT:?}"' EXIT
    ( umask 077; printf '%s\n' "$geheim" > "$GEHEIM_ORT/antwort" ); geheim=""; chown -R sicherung: "$GEHEIM_ORT"
    if [[ "$1" == *.your-storagebox.de ]]; then befehl=install-ssh-key
    else befehl='umask 077; mkdir -p .ssh && { [ ! -s .ssh/authorized_keys ] || [ -z "$(tail -c 1 .ssh/authorized_keys)" ] || echo >> .ssh/authorized_keys; } && cat >> .ssh/authorized_keys'; fi
    SSH_ASKPASS="$LIB/antwort.sh" SSH_ASKPASS_REQUIRE=force SICHERUNG_ANTWORT="$GEHEIM_ORT/antwort" \
      als_dienst timeout 90 ssh "${ssh_opt[@]}" -o PubkeyAuthentication=no \
      -o PreferredAuthentications=password,keyboard-interactive -o NumberOfPasswordPrompts=1 storagebox "$befehl" \
      < "$S/schluessel.pub" > /dev/null 2> "$GEHEIM_ORT/fehler" || true
    if ! schluessel_geht; then
      if grep -q 'Permission denied' "$GEHEIM_ORT/fehler"; then fehler "$(txt 'Der Server lehnt die Anmeldung ab. Stimmen Benutzer und Passwort des Anbieters?')"; fi
      sag 'Diesen Schlüssel bitte selbst beim Anbieter hinterlegen und es dann noch einmal versuchen:' >&2; cat "$S/schluessel.pub" >&2
      fehler "$(txt 'Der Schlüssel ließ sich nicht von selbst hinterlegen')"
    fi
    rm -rf "${GEHEIM_ORT:?}"; trap - EXIT
  fi
  ziel_merken
  mv "$S/known_hosts.neu" "$S/known_hosts"; mv "$S/config.neu" "$S/config"
  sag 'Der Zugang funktioniert.'
  "$HELFER" starten status
  "$HELFER" starten status-cloud || true
}

nichts_laeuft() {   # Rückgabe 0: Kein Auftrag läuft, und bis freigeben beginnt auch keiner. Nur nachzusehen genügte nicht, gleich danach könnte einer beginnen
  local l
  if [ "${RESTWELL_UMSCHALTEN:-}" = gehalten ]; then return 0; fi
  # Für einen Augenblick ist die Sperre dabei frei, deshalb danach noch einmal nach der Fassung sehen
  flock -w 20 6 && [ "/proc/$$/fd/255" -ef "$LIB/verwalten.sh" ] && l="$(auftraege)" \
    && [ -z "$(printf '%s\n' "$l" | grep -vE '^$|aufgewacht|cloud-takt')" ] || fehler "$(txt 'Es läuft noch ein Auftrag der Sicherung')"
  export RESTWELL_UMSCHALTEN=gehalten      # für helfer.sh
}
freigeben() { unset RESTWELL_UMSCHALTEN; flock -s -w 180 6; }

helfer_intern() { env -u SUDO_UID "$HELFER" "$@"; }      # Handgriffe, die sonst nur die Dienste dürfen

# shellcheck disable=SC2016  # $RECYCLE.BIN heißt wirklich so
hat_eigene_daten() {   # hat_eigene_daten ORT: liegt dort mehr als ein Archiv?
  local z; z="$(find "$1" -mindepth 1 -maxdepth 1 ! -name "$ARCHIV_NAME" ! -name lost+found ! -name 'System Volume Information' \
    ! -iname '$RECYCLE.BIN' ! -name '.Trash-*' ! -name wiederherstellen.sh ! -name LIESMICH.md -print -quit)" || return 0      # nicht zu lesen: lieber ja
  [ -n "$z" ]
}

fest_einhaengen() {   # fest_einhaengen GERÄT PARTUUID NAME: setzt WO, wenn auf der Partition eigene Dateien liegen
  # Der Benutzer behält sie dann ganz normal unter /mnt (über /etc/fstab), verdeckt wird nur das Archiv.
  local dev="$1" art tmp ort opt=nosuid,nodev,nofail,x-systemd.device-timeout=15 typ daten="" orte inhalt
  ort="$(findmnt --fstab -rno TARGET --source "$dev" | head -n 1 || true)"
  if [ -n "$ort" ]; then mount "$ort" || fehler "$(txt '%s lässt sich nicht einhängen' "$ort")"; WO="$ort"; return 0; fi
  orte="$(lsblk -nro MOUNTPOINTS "$dev")" || fehler "$(txt 'Was auf der Platte eingehängt ist, ließ sich nicht feststellen. Es wurde nichts geändert')"
  while read -r ort; do
    [ -z "$ort" ] || umount "$(printf '%b' "$ort")" || fehler "$(txt 'Auf der Platte ist noch etwas geöffnet. Bitte schließen und noch einmal versuchen')"
  done < <(printf '%s\n' "$orte")
  art="$(blkid -p -o value -s TYPE "$dev")"; typ="$art"; [ "$art" != ntfs ] || typ=ntfs3
  tmp="$(mktemp -d)"
  if ! mount -t "$typ" -o ro,nosuid,nodev,noexec "$dev" "$tmp"; then
    rmdir "$tmp"; fehler "$(txt 'Die Platte lässt sich nicht einhängen. Bei einer Windows-Platte: Windows ganz herunterfahren und den Schnellstart ausschalten')"
  fi
  if hat_eigene_daten "$tmp"; then daten=1; fi
  umount "$tmp"; rmdir "$tmp"
  [ -n "$daten" ] || return 0
  case "$art" in ntfs|exfat|vfat) opt+=",uid=$(id -u "$BENUTZER"),gid=$(id -g sicherung),umask=007" ;; esac
  ort="$( (blkid -p -o value -s LABEL "$dev" || true) | tr -cd 'A-Za-z0-9_-')"; ort="/mnt/${ort:-$3}"
  if [ -e "$ort" ] && { mountpoint -q "$ort" || ! inhalt="$(ls -A "$ort")" || [ -n "$inhalt" ]; }; then ort="$ort-sicherung"; fi
  if findmnt --fstab -n --mountpoint "$ort" >/dev/null 2>&1; then fehler "$(txt '%s steht schon in /etc/fstab' "$ort")"; fi
  mkdir -p "$ort"
  cp -p /etc/fstab /etc/fstab.vor-sicherung
  { cat /etc/fstab.vor-sicherung; [ -z "$(tail -c 1 /etc/fstab.vor-sicherung)" ] || echo
    echo "# von der Datensicherung eingetragen (interne Platte mit eigenen Dateien)"
    echo "PARTUUID=${2,,} $ort $typ $opt 0 0"; } > /etc/fstab.neu
  chmod --reference=/etc/fstab /etc/fstab.neu; mv /etc/fstab.neu /etc/fstab
  systemctl daemon-reload
  if ! mount "$ort" || [[ ",$(findmnt -no OPTIONS "$ort")," != *,rw,* ]]; then
    umount "$ort" 2>/dev/null || true
    mv /etc/fstab.vor-sicherung /etc/fstab; systemctl daemon-reload
    fehler "$(txt 'Die Platte lässt sich nicht mit Schreibrecht einhängen, es wurde nichts geändert. Bei einer Windows-Platte: Windows ganz herunterfahren und den Schnellstart ausschalten')"
  fi
  sag 'Deine Dateien auf dieser Platte findest du ab jetzt unter %s' "$ort"
  WO="$ort"
}

intern_setzen() {   # intern_setzen NAME WO QUELLE...
  local wo="$2" art dort orte
  case "$wo" in
    system) ;;
    /*)
      wo="$(readlink -f -- "$wo")"
      mountpoint -q "$wo" && [ "$wo" != / ] || fehler "$(txt '%s ist kein eingehängtes Laufwerk' "$wo")"
      art="$(findmnt -no FSTYPE -T "$wo" | tail -n 1)"
      [[ "$art" =~ ^(ext4|xfs|btrfs|exfat|ntfs3|fuseblk|vfat)$ ]] || fehler "$(txt '%s ist kein Laufwerk in diesem Rechner (%s)' "$wo" "$art")" ;;
    *)
      [[ "$wo" =~ ^[0-9a-fA-F-]+$ ]] || fehler "$(txt 'ungültige PARTUUID')"
      dort="$(readlink -e "/dev/disk/by-partuuid/${wo,,}")" || fehler "$(txt 'Partition nicht gefunden')"
      art="$(blkid -p -o value -s TYPE "$dort" || true)"
      [[ "$art" =~ ^(ext4|xfs|btrfs|ntfs|exfat|vfat)$ ]] || fehler "$(txt 'Auf der Partition ist kein passendes Dateisystem. Verschlüsselte Laufwerke bitte über ihren Einhängepunkt eintragen')"
      orte="$(lsblk -nro MOUNTPOINTS "$dort")" || fehler "$(txt 'Was auf der Platte eingehängt ist, ließ sich nicht feststellen. Es wurde nichts geändert')"
      while read -r art; do
        case "$art" in ""|/run/media/*|/media/*|/run/sicherung/*) ;; *) fehler "$(txt 'Die Partition ist schon unter %s eingehängt. Bitte diesen Ort eintragen' "$art")" ;; esac
      done < <(printf '%s\n' "$orte") ;;
  esac
  nichts_laeuft
  helfer_intern intern-loesen || fehler "$(txt 'Das bisherige Archiv wird noch benutzt')"
  case "$wo" in system|/*) ;; *) WO="$wo"; fest_einhaengen "$dort" "$wo" "$1"; wo="$WO" ;; esac
  eintragen intern "$1" "$wo" "${@:3}"
  # Bei Laufwerken ohne eigene Rechte (exFAT, NTFS) braucht der Dienst Schreibrecht über seine Gruppe
  if [[ "$wo" == /* ]] && grep -qF "|$wo|" /etc/sicherung/laufwerke 2>/dev/null; then
    WO="$wo" G="$(id -g sicherung)" perl -pi -e 's/uid=(\d+),gid=\d+(,umask=\d+)?/uid=$1,gid=$ENV{G},umask=007/ if (split /\|/)[1] eq $ENV{WO}' /etc/sicherung/laufwerke
  fi
  helfer_intern bereit abfrage; freigeben
  if ! setpriv --reuid=sicherung --regid=sicherung --init-groups test -w "$RUN/h"; then
    sag 'Eingetragen, aber der Dienst darf dort noch nicht schreiben. Bitte das Laufwerk einmal neu einhängen (ab- und wieder anmelden).'
  fi
}

empfangen() {   # empfangen NAME: tar von stdin in einen neuen Ordner im Home dieses Benutzers
  # Geschrieben wird als dieser Benutzer, nie als root. Sonst könnte er root über einen Verweis in seinem Home woandershin schreiben lassen
  local heim muster
  heim="$(python3 -I "$LIB/benutzer.py" heim "$1")" || return 1
  muster="$(sed 's/[][\\.*^$,&]/\\&/g' <<< "${heim#/}")"
  cd /
  if [ "${2:-}" = melden ]; then echo bereit; fi
  # shellcheck disable=SC2016
  runuser -u "$1" -- env -i PATH=/usr/bin:/bin LC_ALL=C.UTF-8 bash -c 'umask 077; b="$1/$2"; o="$b/$3"; i=2
    mkdir -p -- "$b" || exit 1
    while [ -e "$o" ] || [ -L "$o" ]; do o="$b/$3 ($i)"; i=$((i + 1)); done
    mkdir -- "$o" && tar -x -i -p -C "$o" --no-same-owner --delay-directory-restore --transform "s,^$4/,,S" || exit 1
    printf "%s\n" "$o"' bash "$heim" "$(txt 'Wiederhergestellt')" "$(date '+%F %H.%M')" "$muster"
}

zurueck_allein() {   # Oberfläche und Terminal dürfen sich beim Zurückdrehen nicht überholen. Gilt, bis dieser Aufruf endet
  install -d -m 755 /etc/sicherung-ablage
  ( umask 077; : >> /etc/sicherung-ablage/sperre )
  exec 8>> /etc/sicherung-ablage/sperre
  flock -n 8 || fehler "$(txt 'Es läuft schon ein anderer Auftrag zum Zurückdrehen. Bitte warte, bis er fertig ist.')"
}

zurueck_holen() {   # zurueck_holen ZIEL: Plan von stdin. Holt alles in die Ablage und merkt den Austausch für den nächsten Start vor
  local plan teile nr z="$LIB/zurueckdrehen.py" platz="" platz_system="" doppelt rc=0
  plan="$(head -c 100000)"; nr="$(python3 -I "$z" kennung)" || exit 1      # sagt selbst, wenn schon etwas vorgemerkt ist
  mapfile -d '' -t teile < <(python3 -I "$z" pruefen <<< "$plan")
  [ ${#teile[@]} -ge 2 ] || fehler "$(txt 'Der Plan zum Zurückdrehen ist unlesbar.')"
  doppelt="$(python3 -I "$z" system-hardlinks <<< "$plan")" || fehler "$(txt 'Der Plan zum Zurückdrehen ist unlesbar.')"
  if [ -n "$doppelt" ]; then printf '%s\n' "$doppelt"; exit 4; fi      # Oberfläche und Terminal fragen nach und rufen noch einmal auf
  python3 -I "$z" reste "$BENUTZER"
  if [ ${#teile[@]} -gt 2 ]; then
    sag 'Hole die Einstellungen aus dem Archiv ...'
    # Geschrieben wird als der Benutzer selbst, nie als root
    platz="$(cd /; sandbox sicherung-abfrage "$LIB/dienst.sh" zurueck-holen "$1" "${teile[0]}" "${teile[@]:2}" < /dev/null | python3 -I "$z" holen "$BENUTZER" "$nr" home "$plan")" || rc=$?
    if [ "$rc" = 5 ]; then python3 -I "$z" reste "$BENUTZER"; printf '%s\n' "$platz"; exit 5; fi      # Gruppen, die sich nicht herstellen lassen: ebenso nachfragen
    [ "$rc" = 0 ] || { python3 -I "$z" reste "$BENUTZER"; fehler "$(txt 'Das Holen aus dem Archiv hat nicht geklappt.')"; }
  fi
  if [ -n "${teile[1]}" ]; then
    sag 'Hole die Systemeinstellungen aus dem Archiv ...'
    platz_system="$(sandbox sicherung-abfrage "$LIB/dienst.sh" zurueck-system "$1" "${teile[1]}" < /dev/null | python3 -I "$z" holen "$BENUTZER" "$nr" system "$plan")" \
      || { python3 -I "$z" reste "$BENUTZER"; fehler "$(txt 'Das Holen aus dem Archiv hat nicht geklappt.')"; }
  fi
  python3 -I "$z" vormerken "$BENUTZER" "$nr" "$plan" "$platz" "$platz_system" || { python3 -I "$z" reste "$BENUTZER"; exit 1; }
  sag 'Bereit. Ausgetauscht wird beim nächsten Neustart, vor der Anmeldung.'
}

was="${1:-}"; shift || true
case "$was" in
  abfrage)
    case "${1:-}" in
      zugriff) sandbox sicherung-abfrage "$LIB/dienst.sh" zugriff ;;
      cloud-test) sandbox sicherung-abfrage "$LIB/dienst.sh" cloud-test ;;
      liste|probe|pruefen|schluessel|schluessel-neu|schluessel-weg)
        [ "$1" != schluessel-weg ] || [[ "${3:-}" =~ ^[0-9a-f]{8,64}$ ]] || fehler "$(txt 'ungültige Kennung')"
        ziel_da "${2:-$(standard_ziel)}"
        if [ "$1" = schluessel-neu ]; then MIT_TASTATUR=1; fi
        sandbox sicherung-abfrage "$LIB/dienst.sh" "$@" ;;
      *) fehler "$(txt 'unbekannte Abfrage')" ;;
    esac ;;
  sitzung) ziel_da "${1:-$(standard_ziel)}"; sandbox sicherung-sitzung "$LIB/dienst.sh" sitzung "${1:-$(standard_ziel)}" ${2:+schluessel} ;;
  oeffnen)   # Einhängen als Ordner geht nur als root; lesbar ist, was du auch sonst lesen darfst
    ziel_da "${1:-$(standard_ziel)}"
    # Unter /mnt, weil Ubuntu seit 26.04 das Einhängen unter /run verbietet (AppArmor-Profil von fusermount3). Nicht unter
    # /run/user oder im Home: Dort könnte jemand ohne Rechte vorher einen Verweis hinlegen, dem root dann folgt.
    ort=/mnt/sicherung-staende; mkdir -p "$ort"
    ziel="${1:-$(standard_ziel)}"
    if [ "$ziel" = cloud ]; then fehler "$(txt 'Bitte die Oberfläche benutzen, um Dateien aus der Cloud zu holen')"; fi
    env -u SUDO_UID "$HELFER" bereit abfrage
    archiv="$RUN/h"; if ! ist_intern "$ziel"; then archiv="$RUN/extern/$ARCHIV_NAME"; fi
    systemctl is-active --quiet sicherung-staende.service && fehler "$(txt 'Es ist schon ein Archiv als Ordner geöffnet')"
    trap 'systemctl stop sicherung-staende.service 2>/dev/null' INT TERM HUP
    # Als eigener Dienst, damit ihn auch die Oberfläche beenden kann
    systemd-run --quiet --collect --wait --pipe --unit=sicherung-staende --description="Restwell: $(txt 'Abfrage des Archivs')" -p KillSignal=SIGINT \
      -p "ExecStopPost=-umount -q $ort" -p "ExecStopPost=-rmdir $ort" -E HOME=/root -- \
      restic -r "$archiv" --password-file /etc/sicherung/passwort --no-lock --no-cache mount --allow-other "$ort" <&0 &
    rc=0; wait $! || rc=$?; wait 2>/dev/null || true
    # 130 = mit Strg+C beendet, das ist hier der normale Weg
    [ "$rc" -eq 130 ] || exit "$rc" ;;
  einstellen)
    ziel_merken
    python3 -I "$LIB/einstellen.py"
    "$LIB/dienste.sh" "$BENUTZER" || fehler "$(txt 'Die Einstellungen sind gespeichert, aber der Zeitplan ließ sich nicht ganz umstellen.')"
    env -u SUDO_UID "$HELFER" cloud-takt || true   # ein neues Limit gilt sofort
    "$HELFER" starten status ;;
  sftp-einrichten) sftp_einrichten "$@" ;;
  freigabe) : > "$RUN/freigabe"; touch "$RUN/freigabe" ;;
  entwarnung) sandbox sicherung-abfrage "$LIB/dienst.sh" entwarnung ;;
  platte-neu)
    [ $# -ge 3 ] || fehler "NAME SERIENNUMMER QUELLE..."
    vorab_pruefen platte "$1" "${@:3}"
    formatieren "$1" "$2"
    eintragen platte "$1" "$UUID" "${@:3}" ;;
  platte-aufnehmen)
    [ $# -ge 3 ] || fehler "NAME PARTUUID QUELLE..."
    [[ "$2" =~ ^[0-9a-fA-F-]+$ ]] || fehler "$(txt 'ungültige PARTUUID')"
    readlink -e "/dev/disk/by-partuuid/${2,,}" >/dev/null || fehler "$(txt 'Partition nicht angeschlossen')"
    eintragen platte "$@" ;;
  platte-quellen) eintragen quellen "$@" ;;
  platte-entfernen) eintragen entfernen "$1" ;;
  ordner-neu) eintragen ordner "$@" ;;
  ordner-weg) pfad="$(python3 -I "$LIB/benutzer.py" pfad "$1")"; eintragen ordner-weg "$1"; python3 -I "$LIB/benutzer.py" abgleich "$pfad" ;;
  zurueckdrehen-liste)
    [[ "${2:-} ${3:-}" =~ ^([0-9a-f]{8,64})?\ ([0-9a-f]{8,64})?$ ]] || fehler "$(txt 'ungültige Kennung')"
    ziel_da "${1:-}"; sandbox sicherung-abfrage "$LIB/dienst.sh" zurueck-liste "$1" ${2:+"$2"} ${3:+"$3"} < /dev/null ;;
  zurueckdrehen-holen) zurueck_allein; ziel_da "${1:-}"; zurueck_holen "$1" ;;
  zurueckdrehen-wechseln) zurueck_allein; python3 -I "$LIB/zurueckdrehen.py" wechseln "${1:-}" "${2:-}" || exit; sag 'Vorgemerkt. Ausgetauscht wird beim nächsten Neustart, vor der Anmeldung.' ;;
  zurueckdrehen-entfernen) zurueck_allein; python3 -I "$LIB/zurueckdrehen.py" entfernen "${1:-}" "${2:-}" || exit; sag 'Gelöscht.' ;;
  zurueckdrehen-herausholen) zurueck_allein; python3 -I "$LIB/zurueckdrehen.py" herausholen "${1:-}" ;;
  zurueckdrehen-verwerfen) zurueck_allein; python3 -I "$LIB/zurueckdrehen.py" verwerfen || exit; sag 'Verworfen. Es ist nichts mehr vorgemerkt.' ;;
  zurueckdrehen-nochmal) zurueck_allein; python3 -I "$LIB/zurueckdrehen.py" nochmal || exit; sag 'Vorgemerkt. Ausgetauscht wird beim nächsten Neustart, vor der Anmeldung.' ;;
  zurueckdrehen-inordnung) zurueck_allein; python3 -I "$LIB/zurueckdrehen.py" bestaetigen "${1:-}" || exit; sag 'Bestätigt. Neue Sicherungen gelten wieder als vollständig.' ;;
  zurueckdrehen-reparatur) zurueck_allein; python3 -I "$LIB/zurueckdrehen.py" reparieren "${1:-}" || exit; sag 'Vorgemerkt. Repariert wird beim nächsten Neustart, vor der Anmeldung.' ;;
  benutzer-neu) python3 -I "$LIB/benutzer.py" dazu "${1:-}" ;;
  benutzer-ohne) python3 -I "$LIB/benutzer.py" ohne "${1:-}" ;;
  benutzer-geben) empfangen "${1:-}" melden ;;      # "bereit", sobald das Passwort stimmt
  rechner)
    ziel="${1:-$(standard_ziel)}"; ziel_da "$ziel"
    # Wo das Archiv wirklich liegt, damit nie etwas hineingeschrieben wird
    if [ "$ziel" = cloud ]; then case "${CLOUD_ARCHIV:-}" in /*) archiv="$CLOUD_ARCHIV" ;; local:*) archiv="${CLOUD_ARCHIV#local:}" ;; *) archiv="" ;; esac
    elif ist_intern "$ziel"; then env -u SUDO_UID "$HELFER" bereit abfrage; archiv="$RUN/h"
    else archiv="$RUN/extern/$ARCHIV_NAME"; fi
    exec python3 -I "$LIB/rechner.py" verwalter "$ziel" "$archiv" "$BENUTZER" ;;
  benutzer-holen)
    [ $# -ge 4 ] || fehler "NAME ZIEL STAND PFAD..."
    heim="$(python3 -I "$LIB/benutzer.py" heim "$1")" || exit 1
    quelle=cloud; if [ "$2" != cloud ]; then quelle="$(python3 -I "$LIB/benutzer.py" liste | awk -F'\t' -v n="$1" '$1 == n {print $3}')"; fi
    [ "$quelle" != - ] || fehler "$(txt '%s wird nicht mitgesichert' "$1")"
    pfade=(); for p in "${@:4}"; do if [[ "$p" == /* ]]; then pfade+=("${p%/}"); else p="${p%/}"; p="${p#.}"; pfade+=("$heim${p:+/${p#/}}"); fi; done
    ziel_da "$2"
    # Ohne Eingabe: Die einer SSH-Verbindung ohne Terminal darf der Systembus auf Fedora nicht weiterreichen (SELinux)
    wohin="$(sandbox sicherung-abfrage "$LIB/dienst.sh" ausgeben "$2" "$quelle" "$3" "${pfade[@]}" < /dev/null | empfangen "$1")" || fehler "$(txt 'Nicht alles hat geklappt. Was ankam, liegt in %s' "${wohin:-?}")"
    sag 'Zurückgeholt nach %s, die Dateien gehören %s.' "$wohin" "$1" ;;
  telegram-speichern)
    read -r token; read -r chat
    [[ "$token" =~ ^[0-9]+:[A-Za-z0-9_-]+$ && "$chat" =~ ^-?[0-9]+$ ]] || fehler "$(txt 'ungültige Angaben')"
    ( umask 077; printf 'TELEGRAM_TOKEN=%s\nTELEGRAM_CHAT=%s\n' "$token" "$chat" > /etc/sicherung/telegram.env.neu )
    chown root:sicherung /etc/sicherung/telegram.env.neu; chmod 640 /etc/sicherung/telegram.env.neu
    mv /etc/sicherung/telegram.env.neu /etc/sicherung/telegram.env
    "$LIB/dienste.sh" "$BENUTZER" || true ;;      # der Bot soll den neuen Zugang benutzen
  intern-setzen) [ $# -ge 3 ] || fehler "NAME WO QUELLE..."; intern_setzen "$@" ;;
  intern-neu)
    [ $# -ge 3 ] || fehler "NAME SERIENNUMMER QUELLE..."
    nichts_laeuft
    vorab_pruefen intern "$1" "${@:3}"
    formatieren "$1" "$2" intern
    intern_setzen "$1" "$UUID" "${@:3}" ;;
  intern-weg)
    nichts_laeuft; helfer_intern intern-loesen || fehler "$(txt 'Das Archiv wird noch benutzt')"
    eintragen intern-weg ;;
  passwort-zeigen) [ -s /etc/sicherung/passwort ] || fehler "$(txt 'Es gibt noch kein Passwort')"; cat /etc/sicherung/passwort ;;
  passwort-setzen)
    [ ! -s /etc/sicherung/passwort ] || fehler "$(txt 'Es gibt schon ein restic-Passwort')"
    IFS= read -r neu; [ -n "$neu" ] || fehler "$(txt 'leeres Passwort')"
    ( umask 077; printf '%s\n' "$neu" > /etc/sicherung/passwort.neu )
    chown root:sicherung /etc/sicherung/passwort.neu; chmod 640 /etc/sicherung/passwort.neu
    mv /etc/sicherung/passwort.neu /etc/sicherung/passwort ;;
  sprache)
    [[ "${1:-}" =~ ^[a-z]{2,3}(_[A-Z]{2})?$ ]] && { [ "$1" = de ] || [ -f "$LIB/sprachen/$1.po" ]; } || fehler "$(txt 'Diese Sprache gibt es nicht')"
    echo "$1" > /etc/sicherung/sprache.neu; chmod 644 /etc/sicherung/sprache.neu
    mv /etc/sicherung/sprache.neu /etc/sicherung/sprache
    "$LIB/dienste.sh" "$BENUTZER"                  # Beschreibungen der Dienste und der Empfang per Telegram
    env -u SUDO_UID "$HELFER" cloud-takt || true
    "$HELFER" starten status ;;
  assistent) exec 6>&-      # Jeden Schritt führt ein eigener Aufruf dieses Skripts aus, der die Sperre dann selbst nimmt
    python3 -I "$LIB/assistent.py" ausfuehren ;;
  rclone-speichern)   # enthält den Zugang im Klartext, deshalb von Anfang an nur für root und den Dienst
    install -o root -g sicherung -m 640 /dev/null /etc/sicherung/rclone.conf.neu
    python3 -I "$LIB/assistent.py" rclone-pruefen "${1:-}" > /etc/sicherung/rclone.conf.neu || { rm -f /etc/sicherung/rclone.conf.neu; exit 1; }
    mv /etc/sicherung/rclone.conf.neu /etc/sicherung/rclone.conf ;;
  h-loesen|intern-loesen)
    nichts_laeuft
    helfer_intern intern-loesen || fehler "$(txt 'Das Archiv wird noch benutzt')"
    sag 'Die interne Platte kann jetzt ausgehängt werden. Beim nächsten Einhängen ist das Archiv wieder geschützt.' ;;
  deinstallieren) exec "$LIB/deinstallieren.sh" "$@" ;;
  *) sed -n '2,32p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
