#!/usr/bin/env bash
# Richtet die Sicherung ein. Kann gefahrlos mehrfach ausgeführt werden.
# Alles, was root braucht, steht in einrichten.sh.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
# shellcheck source=texte.sh
source ./texte.sh
[ "$(id -u)" -ne 0 ] || { sag 'Bitte ohne sudo starten.'; exit 1; }
[ -d "${HOME:?}" ] || exit 1
# Aus dem eingerichteten Restwell heraus gestartet: Dieser Ordner wird gleich ersetzt, deshalb aus einer Kopie weiter
if [[ "$PWD/" == /usr/local/lib/sicherung/* ]]; then
  if ! { k="$(mktemp -d)" && cp -r . "$k/paket"; }; then rm -rf "${k:-/dev/null/fehlt}"; platz_da 50 "${TMPDIR:-/tmp}" || true; sag 'Es wurde nichts geändert.'; exit 1; fi
  RESTWELL_KOPIE="$k" exec bash "$k/paket/install.sh"
fi
SSH=""; KOPIE=""; if [ -n "${RESTWELL_KOPIE:-}" ] && [ "$PWD" = "$(readlink -f "$RESTWELL_KOPIE")/paket" ]; then KOPIE="$RESTWELL_KOPIE"; fi; unset RESTWELL_KOPIE
weg() { if [ -n "$SSH" ]; then rm -rf "${SSH:?}"; fi; if [ -n "$KOPIE" ]; then rm -rf "${KOPIE:?}"; fi; }
trap weg EXIT
ALT="$HOME/.config/sicherung"; UNITS="$HOME/.config/systemd/user"; STAND="$HOME/.local/state/sicherung"
MOUNT="$HOME/.local/bin/mount-platten.sh"; UNMOUNT="$HOME/.local/bin/unmount-platten.sh"
NEU=""; if [ ! -e /etc/sicherung/sicherung.conf ] && [ ! -e "$ALT/sicherung.conf" ]; then NEU=1; fi      # hier noch nie eingerichtet
frage() { ja_sagen "$1"; }

# --- Läuft gerade etwas? ----------------------------------------------------
# Immer nur eine Installation. Der Teil mit root hat dafür noch eine eigene Sperre
if { mkdir -p "$STAND" && exec 7>> "$STAND/einrichtung-sperre"; } 2>/dev/null && ! flock -n 7; then
  sag 'Restwell wird gerade schon installiert oder aktualisiert. Warte bitte, bis das fertig ist. Hier wurde nichts geändert.'; exit 1
fi
for f in "$STAND/sperre" "$STAND/sperre-cloud"; do
  if [ -e "$f" ] && ! flock -n "$f" true; then sag 'Es läuft gerade eine Sicherung. Bitte warten, bis sie fertig ist.'; exit 1; fi
done
# Einmal vorab fragen, bevor irgendetwas angehalten wird. Ohne Anmeldung hier aufhören, sonst
# sähe es weiter unten so aus, als gäbe es noch kein restic-Passwort.
if ! sudo -n true 2>/dev/null; then
  sag 'Zum Einrichten wird dein Benutzerpasswort gebraucht.'
  sudo true || { sag 'Ohne Passwort geht es nicht. Es wurde nichts geändert.'; exit 1; }
fi
# Ein Upload in die Cloud läuft einfach weiter, die Programme werden ihm nicht unter den Füßen
# geändert (siehe einrichten.sh). Alles andere muss fertig sein.
offen() {   # Lässt es sich nicht feststellen, steht das da. Leer heißt wirklich: Es läuft nichts
  local l; l="$(systemctl list-units --plain --no-legend --state=active,activating,deactivating 'sicherung-*.service')" || { txt 'nicht feststellbar'; return 0; }
  printf '%s\n' "$l" | awk '{print $1}' | grep -vE '^$|aufgewacht|sicherung-cloud' || true
}
if [[ "$(offen)" == *sicherung-status* ]]; then sag 'Warte kurz, bis der Zustand der Sicherungen gelesen ist ...'; fi
for _ in {1..15}; do [[ "$(offen)" == *sicherung-status* ]] || break; sleep 2; done      # dauert nur Sekunden
laeuft="$(offen)"
case "$laeuft" in
  "") ;;
  *sitzung*|*staende*)
    sag 'In der Oberfläche ist noch ein Archiv zum Zurückholen geöffnet. Bitte dort schließen oder die Oberfläche beenden'
    sag '(Symbol in der Leiste, "Beenden") und noch einmal starten.'; exit 1 ;;
  *) sag 'Es läuft gerade ein Auftrag der Sicherung (%s). Bitte warten, bis er fertig ist.' "${laeuft//$'\n'/, }"; exit 1 ;;
esac
cloud_ist() { systemctl show -p "$1" --value sicherung-cloud.service; }
UPLOAD=""; if [ "$(cloud_ist ActiveState)" = activating ]; then UPLOAD="$(cloud_ist InvocationID)"; fi   # Kennung dieses Laufs

# --- Programme --------------------------------------------------------------
# Paketverwaltung und die Namen, die sich unterscheiden
polkit=polkit; qt=python3-pyqt6; ssh=openssh-clients; meldung=libnotify
if command -v apt-get >/dev/null; then art=apt; polkit=pkexec; ssh=openssh-client; meldung=libnotify-bin
elif command -v dnf >/dev/null; then art=dnf
elif command -v pacman >/dev/null; then art=pacman; qt=python-pyqt6; ssh=openssh
elif command -v zypper >/dev/null; then art=zypper; meldung=libnotify-tools; qt="python3$(/usr/bin/python3 -c 'import sys; print(sys.version_info[1])')-PyQt6"
else art=""; fi
[ -d /run/systemd/system ] || { sag 'Restwell braucht systemd. Auf diesem System läuft es nicht. Es wurde nichts geändert.'; exit 1; }
# Was Restwell benutzt, gibt es erst ab diesen Fassungen. Welche Funktion das ist, steht in docs/testumgebung.md
mindestens systemd "$(systemctl --version | awk 'NR==1{print $2}')" 247 || exit 1
mindestens python3 "$(/usr/bin/python3 -c 'import platform; print(platform.python_version())')" 3.9 || exit 1
pakete=()
command -v restic >/dev/null || pakete+=(restic)
command -v curl >/dev/null || pakete+=(curl)
command -v rclone >/dev/null || pakete+=(rclone)      # für Google Drive und andere Cloudspeicher
command -v kdialog >/dev/null || pakete+=(kdialog)
command -v ssh-keyscan >/dev/null || pakete+=("$ssh")      # für Storage Box und eigenen Server
command -v notify-send >/dev/null || pakete+=("$meldung")
command -v pkexec >/dev/null || pakete+=("$polkit")
if [ "$art" = apt ]; then command -v dpkg-repack >/dev/null || pakete+=(dpkg-repack); fi
/usr/bin/python3 -c 'import PyQt6.QtWidgets, PyQt6.QtNetwork' 2>/dev/null || pakete+=("$qt")
# Grundprogramme. Meist sind sie da, aber nicht überall: Fedora kommt ohne perl, das kleinste openSUSE ohne cmp und diff
fdisk="util-linux"; perl="perl"; fuse=fuse
# fusermount braucht restic, um Stände als Ordner zu öffnen. openSUSE und Arch bringen nur fusermount3 mit
case "$art" in apt) fdisk=fdisk; fuse=fuse3 ;; dnf) perl="perl-interpreter" ;; pacman) fuse=fuse2 ;; esac
while read -r prog paket; do
  # sfdisk und mkfs.ext4 liegen oft nur im Suchpfad von root
  if ! PATH="$PATH:/usr/sbin:/sbin" command -v "$prog" >/dev/null && [[ " ${pakete[*]} " != *" $paket "* ]]; then pakete+=("$paket"); fi
done <<< "awk gawk
sed sed
grep grep
find findutils
tar tar
cmp diffutils
diff diffutils
perl $perl
flock util-linux
lsblk util-linux
blkid util-linux
findmnt util-linux
fusermount $fuse
sfdisk $fdisk
mkfs.ext4 e2fsprogs"
# Vorher nachsehen: Geht der Platz mitten in der Paketverwaltung aus, ist danach vielleicht mehr kaputt als Restwell
if [ ${#pakete[@]} -gt 0 ]; then brauche=500; else brauche=50; fi
{ platz_da "$brauche" /usr /var && platz_da 50 /etc /usr/local "${TMPDIR:-/tmp}"; } || { sag 'Es wurde nichts geändert.'; exit 1; }
if [ ${#pakete[@]} -gt 0 ]; then
  case "$art" in
    apt)
      # Kurz nach dem Hochfahren sucht das System oft selbst nach Updates und sperrt so lange die Paketverwaltung
      frei() { sudo /usr/bin/python3 -Ic 'import fcntl, sys
for p in ("/var/lib/apt/lists/lock", "/var/lib/dpkg/lock-frontend", "/var/lib/dpkg/lock"):
    try:
        with open(p, "r+b") as f: fcntl.lockf(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except FileNotFoundError: pass
    except OSError: sys.exit(1)'; }
      if ! frei; then
        sag 'Gerade installiert oder sucht ein anderes Programm Updates, zum Beispiel dein System selbst. Restwell wartet, bis es fertig ist, höchstens 10 Minuten ...'
        for _ in {1..120}; do if frei; then break; fi; sleep 5; done
        frei || { sag 'Das andere Programm ist noch nicht fertig. Bitte warte, bis die Updates durch sind, und starte die Installation dann noch einmal. Es wurde nichts geändert.'; exit 1; }
      fi
      sudo apt-get update -q || true; sudo apt-get -o DPkg::Lock::Timeout=300 install -y "${pakete[@]}" ;;
    dnf) sudo dnf install -y "${pakete[@]}" ;;
    # Bewusst ohne -y: Neue Pakete auf einem sonst alten System können es unter Arch beschädigen
    pacman) sudo pacman -S --needed --noconfirm "${pakete[@]}" \
      || { sag 'Das hat nicht geklappt. Meist hilft es, zuerst das System zu aktualisieren: sudo pacman -Syu'; exit 1; } ;;
    zypper) sudo zypper --non-interactive install "${pakete[@]}" ;;
    *) sag 'Bitte zuerst selbst installieren: %s' "${pakete[*]}"; exit 1 ;;
  esac
fi
mindestens restic "$(restic version | awk '{print $2}')" 0.16.0 || exit 1
mindestens curl "$(curl --version | awk 'NR==1{print $2}')" 7.76.0 || exit 1

# --- Fragen -----------------------------------------------------------------
UMSTELLEN=nein
if [ -z "$NEU" ] && [ -f "$MOUNT" ] && ! grep -q 'sicherung-helfer anmelden' "$MOUNT"; then
  neu="$(mktemp)"
  if python3 -I mount_anpassen.py anpassen "$MOUNT" > "$neu"; then
    echo
    sag 'Die Sicherung läuft jetzt unter einem eigenen Benutzer. Damit der auf die'
    sag 'Sicherungsplatte schreiben darf, muss mount-platten.sh die Laufwerke anders einhängen. Geändert wird nur das hier:'
    diff "$MOUNT" "$neu" || true
    neu_ab=""
    if [ -f "$UNMOUNT" ] && ! grep -q 'sicherung-helfer abmelden' "$UNMOUNT"; then
      neu_ab="$(mktemp)"
      if python3 -I mount_anpassen.py anpassen "$UNMOUNT" > "$neu_ab"; then
        sag 'Und passend dazu in unmount-platten.sh:'; diff "$UNMOUNT" "$neu_ab" || true
      else
        neu_ab=""
        sag 'unmount-platten.sh bitte selbst umstellen. Zum Aushängen dort nur noch aufrufen:'
        echo "  sudo -n /usr/local/sbin/sicherung-helfer abmelden"
      fi
    fi
    if frage "$(txt 'So ändern (die alten Fassungen bleiben mit der Endung .vor-sicherung-17)?')"; then UMSTELLEN=ja
    else sag 'Ohne diese Änderung kann nicht auf die interne Platte gesichert werden. Nichts wurde verändert.'; exit 1; fi
  else
    sag 'mount-platten.sh kann ich nicht selbst umstellen. Statt "sudo veracrypt" muss es je Laufwerk aufrufen:'
    sag '  sudo -n /usr/local/sbin/sicherung-helfer anmelden EINHÄNGEORT      (VeraCrypt-Passwort über die Standardeingabe)'
    sag 'Die Laufwerke stehen dafür in /etc/sicherung/laufwerke: PARTUUID|EINHÄNGEORT|VeraCrypt-Optionen|Dateisystem-Optionen'
    frage "$(txt 'Trotzdem weiter?')" || exit 1
  fi
fi
WECKEN=""; AUTOMATIK=""   # leer = Zeitplan behalten
if [ -n "$NEU" ]; then WECKEN=nein; AUTOMATIK=nein      # fragt gleich der Assistent
elif [ ! -e /etc/sicherung/zeitplan ]; then
WECKEN=nein
if frage "$(txt 'Nachts zum Sichern aus dem Standby aufwachen und danach wieder schlafen?')"; then WECKEN=ja; fi
AUTOMATIK=nein
if frage "$(txt 'Automatik einschalten (täglich 5 Uhr und beim Einstecken)?')"; then AUTOMATIK=ja; fi
fi

NEUES_PASSWORT=""
# nur bei der Umstellung von ganz alten Fassungen; sonst legt es der Assistent fest
if [ -e "$ALT/sicherung.conf" ] && [ ! -s "$ALT/passwort" ] && ! sudo test -s /etc/sicherung/passwort; then
  echo
  sag 'Passwort für die restic-Archive festlegen. OHNE dieses Passwort sind alle'
  sag 'Sicherungen verloren: unbedingt auch außerhalb dieses Rechners aufbewahren.'
  while true; do
    read -rsp "$(txt 'Passwort: ')" NEUES_PASSWORT; echo; read -rsp "$(txt 'Wiederholen: ')" p2; echo
    [ -n "$NEUES_PASSWORT" ] && [ "$NEUES_PASSWORT" = "$p2" ] && break
    sag 'Leer oder nicht gleich, bitte noch einmal.'
  done
  unset p2
fi

# Zugang zur Storage Box übernehmen, falls es in ~/.ssh/config eine Kurzwahl gibt
SSH="$(mktemp -d)"
if grep -qiE '^[[:space:]]*Host[[:space:]].*\bstoragebox\b' "$HOME/.ssh/config" 2>/dev/null; then
  eintrag() { ssh -G storagebox 2>/dev/null | awk -v k="$1" '$1==k && !n++ {print $2}'; }
  wirt="$(eintrag hostname)"; tuer="$(eintrag port)"; key="$(eintrag identityfile)"; key="${key/#\~/$HOME}"
  such="$wirt"; if [ "$tuer" != 22 ]; then such="[$wirt]:$tuer"; fi
  if [ -f "$key" ]; then
    cp "$key" "$SSH/schluessel"
    ssh-keygen -F "$such" -f "$HOME/.ssh/known_hosts" | grep -v '^#' > "$SSH/known_hosts" || sag 'Hinweis: %s ist noch nicht in known_hosts' "$wirt"
    cat > "$SSH/config" <<U
Host storagebox
  HostName $wirt
  User $(eintrag user)
  Port $tuer
  IdentityFile /etc/sicherung/ssh/schluessel
  IdentitiesOnly yes
  UserKnownHostsFile /etc/sicherung/ssh/known_hosts
  StrictHostKeyChecking yes
  ServerAliveInterval 60
U
  fi
fi

# --- Einrichten (root) --------------------------------------------------------
# Bis zum Schluss gemerkt: Bleibt danach etwas liegen, bietet das Update an, es fertigzustellen, auch wenn es nichts Neueres gibt (update.py)
MERK="${XDG_STATE_HOME:-$HOME/.local/state}/sicherung"
{ mkdir -p "$MERK" && date '+%F %T' > "$MERK/einrichtung-offen"; } || { platz_da 50 "$HOME" || true; sag 'Es wurde nichts geändert.'; exit 1; }
echo; sag 'Richte ein ...'
printf '%s\n' "$NEUES_PASSWORT" | sudo bash -p ./einrichten.sh "$(id -un)" "$WECKEN" "$AUTOMATIK" "$SSH" "$(python3 -I sprache.py welche)"
unset NEUES_PASSWORT

# --- Eigener Teil -------------------------------------------------------------
ersetzen() {   # ersetzen DATEI NEU: ganz oder gar nicht. Die erste Kopie des Originals wird nie überschrieben, auch nicht bei einem zweiten Anlauf
  local d; d="$(readlink -f "$1")"
  if [ ! -e "$1.vor-sicherung-17" ]; then cp -p "$d" "$1.vor-sicherung-17.neu"; sync "$1.vor-sicherung-17.neu"; mv -f "$1.vor-sicherung-17.neu" "$1.vor-sicherung-17"; fi
  if cp -p "$d" "$d.neu" && cat "$2" > "$d.neu" && sync "$d.neu" && mv -f "$d.neu" "$d"; then return 0; fi
  rm -f "$d.neu"; return 1
}
if [ "$UMSTELLEN" = ja ]; then
  ersetzen "$MOUNT" "$neu"
  sag 'umgestellt: mount-platten.sh'
  if [ -n "$neu_ab" ]; then
    ersetzen "$UNMOUNT" "$neu_ab"; sag 'umgestellt: unmount-platten.sh'
  fi
fi
# Zeitgeber und Skripte früherer Fassungen, sie liefen unter deinem Benutzer
for u in taeglich cloud bericht; do
  if [ -e "$UNITS/sicherung-$u.timer" ]; then systemctl --user disable --now "sicherung-$u.timer" || true; fi
  rm -f "$UNITS/sicherung-$u.timer" "$UNITS/sicherung-$u.service"
done
for f in sicherung.sh sicherung-auffaellig.py sicherung-fortschritt.py sicherung-konfig.py sicherung-oberflaeche; do
  rm -f "$HOME/.local/bin/$f"
done
rm -f "$HOME/.local/share/applications/sicherung.desktop"
if [ -f "$HOME/.config/autostart/sicherung.desktop" ]; then
  sed -i 's|[^ ="]*/sicherung-oberflaeche|/usr/local/bin/sicherung-oberflaeche|' "$HOME/.config/autostart/sicherung.desktop"
fi
if [ -d "$ALT" ]; then   # Geheimnisse liegen jetzt geschützt in /etc/sicherung (geprüft von einrichten.sh)
  rm -f "$ALT/passwort" "$ALT/telegram.env" "$ALT/cloud.env" "$ALT/.paket/cloud.env"
  ziel="$HOME/.config/sicherung-alt"; if [ -e "$ziel" ]; then ziel+="-$(date +%Y%m%d%H%M%S)"; fi
  mv "$ALT" "$ziel"; sag 'Alte Einstellungen (ohne Passwörter) liegen in %s und können weg.' "$ziel"
fi
# Der Systemteil liegt jetzt in /var/lib/sicherung-system
if [ -d "$HOME/.local/share/sicherung-system" ] && sudo test -s /var/lib/sicherung-system/fertig/stand; then      # erst wenn es dort wirklich einen gibt
  for f in listen.tar deb.tar dateien.tar docker-volumes.tar stand; do
    rm -f "$HOME/.local/share/sicherung-system/$f"
  done
fi
rmdir "$HOME/.local/share/sicherung-system" 2>/dev/null || true

/usr/local/bin/sicherung.sh koeder
# Nach dem Entfernen mit behaltenen Einstellungen (deinstallieren in sicherung.sh) so weitermachen wie vorher
if [ -e "$STAND/autostart.desktop" ]; then mkdir -p "$HOME/.config/autostart"; mv "$STAND/autostart.desktop" "$HOME/.config/autostart/sicherung.desktop"; fi
if [ -e "$STAND/einstecken" ]; then rm -f "${STAND:?}/einstecken"; AUTOMATIK=ja; fi
# Automatik beim Einstecken: neu eingerichtet immer an, beim Umstieg nach der Antwort, danach so lassen, wie sie ist
if [ -n "$NEU" ] || [ "$AUTOMATIK" = ja ] || { [ -z "$AUTOMATIK" ] && ls -d "$UNITS"/dev-disk-*.wants >/dev/null 2>&1; }; then
  /usr/local/bin/sicherung.sh dienste an
else /usr/local/bin/sicherung.sh dienste; fi

if [ -n "$UPLOAD" ]; then   # nachsehen, nicht annehmen
  if [ "$(cloud_ist InvocationID)" != "$UPLOAD" ] || [ "$(cloud_ist Result)" != success ]; then
    sag 'Der Upload in die Cloud wurde unterbrochen. Er geht später ab dem letzten Zwischenstand weiter.'
  elif [ "$(cloud_ist ActiveState)" = activating ]; then sag 'Der Upload in die Cloud ist ohne Unterbrechung weitergelaufen.'
  else sag 'Der Upload in die Cloud ist inzwischen fertig.'; fi
fi
# Läuft die Oberfläche, soll sie gleich die neue Fassung zeigen
/usr/local/bin/sicherung-oberflaeche --neustart 7>&- || true
rm -f "$MERK/einrichtung-offen"
echo
sag 'Installiert: %s' "$(python3 -I sprache.py fassung < fassung)"
if [ -e /usr/local/lib/sicherung/dienste-offen ]; then
  sag 'Fast fertig: Der Zeitplan für die Sicherungen ließ sich nicht ganz einschalten, der Grund steht oben. Restwell versucht es beim nächsten Neustart noch einmal. Du kannst es auch gleich tun: sicherung.sh update'
fi
if [ ! -s /etc/sicherung/passwort ]; then
  sag 'Noch ist nichts eingerichtet. Das macht der Assistent: Was, wohin, Passwort, fertig.'
  if [ -n "${WAYLAND_DISPLAY:-}${DISPLAY:-}" ]; then
    sag 'Er öffnet sich jetzt. Später: im Startmenü "Restwell".'
    setsid /usr/local/bin/sicherung-oberflaeche >/dev/null 2>&1 < /dev/null 7>&- &
  else sag 'Hier starten mit:  sicherung.sh einrichten'; fi
  exit 0
fi
sag 'Oberfläche: im Startmenü unter "Restwell"'
if [ "$UMSTELLEN" = ja ]; then
  sag 'WICHTIG: Bitte jetzt neu starten. Erst danach kann wieder auf die interne Platte gesichert werden.'
  sag 'Anschließend prüfen:  sicherung.sh schutz'
else sag 'Prüfen, ob alles geschützt ist:  sicherung.sh schutz'; fi
