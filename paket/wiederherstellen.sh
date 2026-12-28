#!/usr/bin/env bash
# Stellt Ubuntu nach einer Neuinstallation wieder her.
#
# Vorher: dieselbe Ubuntu-Version installieren, denselben Benutzernamen anlegen,
# Archiv erreichbar machen (Platte einhängen). Dann:
#   ./wiederherstellen.sh /PFAD/restic-archiv
#   ./wiederherstellen.sh sftp:storagebox:restic-archiv
#   ./wiederherstellen.sh rclone:google:restic-archiv     (vorher: rclone config, Zugang "google" anlegen)
# Den Schritt "Home" in einer Textkonsole (Strg+Alt+F3) ausführen, nicht in Plasma.
# Jeder Schritt fragt nach und lässt sich wiederholen.
set -uo pipefail
W="${WURZEL:-}"            # nur für Tests
[ $# -ge 1 ] || { sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }
[ "$(id -u)" -ne 0 ] || { echo "Bitte ohne sudo starten."; exit 1; }
export RESTIC_REPOSITORY="$1"
OFFEN="$HOME/wiederherstellung-offen.txt"
# Liste vom vorigen Durchlauf aufheben, aber nicht mit der neuen vermischen
[ -e "$OFFEN" ] && mv "$OFFEN" "$HOME/wiederherstellung-offen-$(date +%H%M%S).txt"
frage() { local a; read -rp "$1 [j/N] " a; [[ "$a" == [jJ]* ]]; }
titel() { printf '\n=== %s ===\n' "$*"; }
offen() { echo "  OFFEN: $*"; printf '%s\n' "$*" >> "$OFFEN"; }

command -v restic >/dev/null || { sudo apt update && sudo apt install -y restic; } || exit 1
if [[ "$RESTIC_REPOSITORY" == rclone:* ]] && ! command -v rclone >/dev/null; then sudo apt install -y rclone || exit 1; fi
if [ -z "${RESTIC_PASSWORD:-}" ]; then
  read -rsp "restic-Passwort: " RESTIC_PASSWORD; echo; export RESTIC_PASSWORD
fi
# Auf ext4-Platten gehört das Archiv allein dem Sicherungsdienst. Dann mit sudo lesen, das
# Passwort geht dabei über stdin und taucht in keiner Befehlszeile auf.
MIT_SUDO=""
if [ -d "$RESTIC_REPOSITORY" ] && ! [ -r "$RESTIC_REPOSITORY/config" ]; then
  MIT_SUDO=1
  restic() {
    printf '%s\n' "$RESTIC_PASSWORD" | sudo sh -c 'IFS= read -r RESTIC_PASSWORD; export RESTIC_PASSWORD; exec restic "$@"' sh -r "$RESTIC_REPOSITORY" "$@"
  }
fi
restic cat config >/dev/null || { echo "Archiv lässt sich nicht öffnen."; exit 1; }

titel "Stand wählen"
# In der Cloud heißt die Quelle "cloud" und enthält nur die Auswahl aus cloud.txt.
QUELLE=home
if ! grep -q '"id"' <<< "$(restic snapshots --tag home --tag home-teil --json)"; then QUELLE=cloud; fi
[ "$QUELLE" = home ] || echo "Cloud-Archiv: enthält nur die Auswahl aus cloud.txt, nicht das ganze Home."
restic snapshots --tag "$QUELLE" --tag "$QUELLE-teil" --compact || exit 1
echo "\"$QUELLE-teil\" sind Zwischenstände abgebrochener Läufe: neuer, aber unvollständig. Dafür die Kennung eingeben."
read -rp "Kennung (ID) des Home-Standes, leer = neuester vollständiger: " STAND
# Systemteil und Ausnahmen müssen zum gewählten Stand passen. Wer nach einem Trojaner bewusst einen alten Stand
# nimmt, bekäme sonst die neuesten und damit womöglich verschlüsselten Dateien dazu.
passend="$(restic snapshots --json | python3 -Ic 'import datetime,json,sys
wahl, quelle = sys.argv[1:]
alle = json.load(sys.stdin) or []
for s in alle:
    s["z"] = datetime.datetime.fromisoformat(s["time"])
alle.sort(key=lambda s: s["z"])
von = lambda tag: [s for s in alle if tag in (s.get("tags") or [])]
treffer = [s for s in von(quelle) + von(quelle + "-teil") if s["id"].startswith(wahl)] if wahl \
    else ([s for s in von(quelle) if "unvollstaendig" not in s["tags"]] or von(quelle) or von(quelle + "-teil"))[-1:]
if len(treffer) != 1:
    sys.exit("Diesen Stand gibt es nicht, oder die Kennung ist zu kurz.")
s = treffer[0]
zeit = lambda x: x["z"].astimezone().strftime("%d.%m.%Y_%H:%M")
print("home", s["id"], zeit(s), s["hostname"], "unvollstaendig" if {"unvollstaendig", quelle + "-teil"} & set(s["tags"]) else "")
if not wahl and von(quelle) and von(quelle)[-1] is not s:
    print("neuer", von(quelle)[-1]["id"][:8], zeit(von(quelle)[-1]), von(quelle)[-1]["hostname"])
# Zum selben Lauf gehört alles bis zum nächsten Stand derselben Quelle auf demselben Rechner
ende = [x["z"] for x in von(quelle) if x["hostname"] == s["hostname"] and x["z"] > s["z"]][:1]
for tag in ("system", "ausnahmen"):
    t = [x for x in von(tag) if x["hostname"] == s["hostname"]]
    vor = [x for x in t if not ende or x["z"] < ende[0]]
    if t:
        x = vor[-1] if vor else t[0]
        print(tag, x["id"], zeit(x), x["hostname"], "" if vor else "spaeter")' "$STAND" "$QUELLE")" || exit 1
STAND=""; SYSTEM_ID=""; AUSNAHMEN_ID=""
while read -r was id zeit rechner zusatz; do
  case "$was" in
    home) STAND="$id"; echo "Home:       ${zeit/_/ } von $rechner"
      [ -z "$zusatz" ] || echo "  Dieser Stand ist unvollständig: Der Lauf brach ab, oder einzelne Dateien ließen sich nicht lesen." ;;
    neuer) echo "  Es gibt einen neueren, aber unvollständigen Stand: $id vom ${zeit/_/ }. Dafür neu starten und die Kennung eingeben." ;;
    system) SYSTEM_ID="$id"; echo "Systemteil: ${zeit/_/ }" ;;
    ausnahmen) AUSNAHMEN_ID="$id"; echo "Ausnahmen:  ${zeit/_/ }" ;;
  esac
  [ "$zusatz" != spaeter ] || echo "  ACHTUNG: Ein älterer ist nicht vorhanden, dieser entstand erst nach dem gewählten Stand."
done <<< "$passend"

A="${ARBEIT:-$HOME/wiederherstellung}"; mkdir -p "$A"; chmod 700 "$A"
titel "Systemteil holen"
if [ -n "$SYSTEM_ID" ]; then
  auszug=("$SYSTEM_ID")
else   # Archive aus Fassungen vor 17: der Systemteil liegt im Home
  auszug=("$STAND" --include '**/.local/share/sicherung-system')
fi
if ! restic restore "${auszug[@]}" --target "$A/auszug"; then echo "Fehlgeschlagen."; exit 1; fi
[ -z "$MIT_SUDO" ] || sudo chown -R "$(id -u):$(id -g)" "$A/auszug"
S="$(dirname "$(find "$A/auszug" -name listen.tar | head -n 1)")"
[ -f "$S/listen.tar" ] || { echo "Der Stand enthält keinen Systemteil."; exit 1; }
L="$A/listen"; mkdir -p "$L" "$A/deb"
tar xf "$S/listen.tar" -C "$L"; tar xf "$S/deb.tar" -C "$A/deb"
echo "Gesammelt am: $(cat "$S/stand")"

# --- Prüfungen --------------------------------------------------------------
# shellcheck disable=SC1091
alt="$(. "$L/os-release"; echo "$VERSION_ID")"; neu="$(. /etc/os-release; echo "$VERSION_ID")"
[ "$alt" = "$neu" ] || { echo "ACHTUNG: Sicherung stammt von Ubuntu $alt, hier läuft $neu."
  frage "Trotzdem weiter? Pakete und Einstellungen passen dann evtl. nicht." || exit 1; }
[ "$(cat "$L/benutzer")" = "$(id -un)" ] || { echo "Benutzer muss $(cat "$L/benutzer") heißen."; exit 1; }
[ "$(cat "$L/uid")" = "$(id -u)" ] || echo "Hinweis: Benutzernummer war $(cat "$L/uid"), ist jetzt $(id -u)."

# --- 1 Pakete ----------------------------------------------------------------
titel "1/6 Paketquellen und Pakete"
if frage "Paketquellen übernehmen und $(wc -l < "$L/apt-manuell") Pakete installieren?"; then
  sudo tar xpf "$S/dateien.tar" -C "${W:-/}" --keep-newer-files --wildcards \
    'etc/apt/sources.list.d/*' 'etc/apt/keyrings/*' 'etc/apt/preferences.d/*' 'etc/apt/trusted.gpg.d/*' \
    'usr/share/keyrings/*' 2>/dev/null
  sudo apt update || offen "apt update meldete Fehler, Paketquellen prüfen"
  apt-cache pkgnames | sort > "$A/verfuegbar"
  grep -vE '^linux-(image|headers|modules|tools)-[0-9]' "$L/apt-manuell" | sed 's/:.*//' | sort -u > "$A/soll"
  comm -12 "$A/soll" "$A/verfuegbar" > "$A/installieren"
  comm -23 "$A/soll" "$A/verfuegbar" > "$A/fehlt"
  mapfile -t pk < "$A/installieren"
  if ! sudo apt install -y "${pk[@]}"; then
    echo "Im Ganzen ging es nicht, versuche einzeln ..."
    for p in "${pk[@]}"; do sudo apt install -y "$p" >/dev/null 2>&1 || offen "Paket nicht installiert: $p"; done
  fi
  shopt -s nullglob; debs=("$A"/deb/*.deb); shopt -u nullglob
  if [ ${#debs[@]} -gt 0 ]; then
    sudo apt install -y "${debs[@]}" || offen "Eigene .deb-Pakete prüfen: $A/deb"
  fi
  while read -r p; do
    dpkg -s "$p" >/dev/null 2>&1 || offen "Paket nicht verfügbar: $p"
  done < "$A/fehlt"
fi

# --- 2 Snap und Flatpak ------------------------------------------------------
titel "2/6 Snap und Flatpak"
if frage "Snap- und Flatpak-Programme installieren?"; then
  if [ -s "$L/snap" ] && command -v snap >/dev/null; then
    while IFS=$'\t' read -r name kanal notiz; do
      snap list "$name" >/dev/null 2>&1 && continue
      opt=(); [[ "$notiz" == *classic* ]] && opt=(--classic)
      sudo snap install "$name" --channel="${kanal//…/}" "${opt[@]}" </dev/null \
        || sudo snap install "$name" "${opt[@]}" </dev/null || offen "Snap: $name"
    done < "$L/snap"
  fi
  if command -v flatpak >/dev/null; then
    while IFS=$'\t' read -r name url; do
      [ -n "$name" ] && sudo flatpak remote-add --system --if-not-exists "$name" \
        "$([ "$name" = flathub ] && echo https://dl.flathub.org/repo/flathub.flatpakrepo || echo "$url")" </dev/null
    done < <(cat "$L/flatpak-quellen" 2>/dev/null)
    while IFS=$'\t' read -r quelle app; do
      [ -n "$app" ] && { sudo flatpak install -y --system "$quelle" "$app" </dev/null || offen "Flatpak: $app"; }
    done < <(cat "$L/flatpak-system" 2>/dev/null)
    # Flatpaks des Benutzers liegen samt Programm im Home und kommen mit Schritt 5.
  fi
fi

# --- 3 Systemeinstellungen ---------------------------------------------------
titel "3/6 Systemeinstellungen"
echo "Übernommen werden: VPN- und Netzprofile, udev, sudo-Regeln, Drucker, eigene Dienste,"
echo "Anmeldebildschirm, Kernel- und Echtzeitgrenzen, /usr/local, /opt und /srv."
echo "Das vollständige alte /etc liegt danach zum Vergleichen in /root/etc-alt."
if frage "Systemeinstellungen übernehmen?"; then
  sudo mkdir -p "$W/root/etc-alt"; sudo chmod 700 "$W/root/etc-alt"
  sudo tar xpf "$S/dateien.tar" -C "$W/root/etc-alt" --strip-components=1 etc
  T="$W/root/etc-alt"
  for p in NetworkManager/system-connections NetworkManager/dispatcher.d NetworkManager/conf.d \
      openvpn udev/rules.d modprobe.d modules-load.d sysctl.d security/limits.d sudoers.d cups sddm.conf \
      sddm.conf.d systemd/system systemd/system.conf.d systemd/logind.conf.d tmpfiles.d ld.so.conf.d \
      X11/xorg.conf.d docker coolercontrol environment.d pipewire wireplumber sicherung; do
    sudo test -e "$T/$p" || continue
    # vorhandene andere Fassungen bleiben als Datei.vor-wiederherstellung liegen
    sudo mkdir -p "$(dirname "$W/etc/$p")"
    sudo cp -a --no-target-directory --backup=simple --suffix=.vor-wiederherstellung "$T/$p" "$W/etc/$p" \
      || offen "Einstellung nicht übernommen: /etc/$p"
  done
  sudo find "$W/etc/sudoers.d" "$W/etc/NetworkManager/system-connections" "$W/etc/udev/rules.d" \
    "$W/etc/NetworkManager/dispatcher.d" -name '*.vor-wiederherstellung' -delete 2>/dev/null
  if ! sudo visudo -c >/dev/null; then offen "sudo-Regeln fehlerhaft, bitte sofort mit visudo prüfen"; fi
  sudo tar xpf "$S/dateien.tar" -C "${W:-/}" --keep-newer-files --acls --xattrs --wildcards \
    'usr/local/*' 'opt/*' 'srv/*' 'usr/share/sddm/themes/*' 'var/spool/cron/*' 2>/dev/null
  # fstab: nur eigene Laufwerke unter /mnt ergänzen, das neue System nicht anfassen
  while read -r zeile; do
    ort="$(awk '{print $2}' <<< "$zeile")"
    grep -qE "^[^#]*[[:space:]]${ort}[[:space:]]" "$W/etc/fstab" && continue
    sudo mkdir -p "$W$ort"; printf '%s\n' "$zeile" | sudo tee -a "$W/etc/fstab" >/dev/null
    echo "  fstab ergänzt: $ort"
  done < <(sudo awk '!/^[[:space:]]*#/ && $2 ~ /^\/mnt\//' "$T/fstab")
  # Leere Einhängepunkte für die Laufwerke, die beim Anmelden geöffnet werden
  while IFS='|' read -r _ ort _; do
    [[ "$ort" != /mnt/* ]] || sudo mkdir -p "$W$ort"
  done < <(sudo cat "$T/sicherung/laufwerke" 2>/dev/null)
  while read -r g; do
    getent group "$g" >/dev/null || { [ "$g" = "$(id -un)" ] || offen "Gruppe fehlt: $g"; continue; }
    sudo usermod -aG "$g" "$(id -un)"
  done < "$L/gruppen"
  offen "Kernel-Parameter in /etc/default/grub eintragen, dann sudo update-grub. Bisher: $(sudo grep -hs '^GRUB_CMDLINE_LINUX' "$T/default/grub" "$T"/default/grub.d/*.cfg | tr '\n' ' ')"
  offen "Bei Bedarf vergleichen: /root/etc-alt/crypttab"
  sudo systemctl daemon-reload
  sudo udevadm control --reload 2>/dev/null
fi

# --- 4 Docker ----------------------------------------------------------------
titel "4/6 Docker-Daten"
if [ -f "$S/docker-volumes.tar" ] && command -v docker >/dev/null; then
  if frage "Docker-Volumes zurückspielen?"; then
    wo="$(sudo docker info --format '{{.DockerRootDir}}')/volumes"
    sudo systemctl stop docker.socket docker.service
    sudo mkdir -p "$wo"
    sudo tar xpf "$S/docker-volumes.tar" -C "$wo" --acls --xattrs --skip-old-files --exclude=./metadata.db \
      || offen "Docker-Volumes prüfen"
    sudo systemctl start docker.service
    cp "$L/docker-container.json" "$HOME/docker-container-alt.json" 2>/dev/null
    offen "Docker-Container neu anlegen. Die alten Startdaten stehen in ~/docker-container-alt.json"
  fi
else echo "Keine Docker-Daten oder Docker nicht installiert."; fi

# --- 5 Home ------------------------------------------------------------------
titel "5/6 Home"
echo "Ersetzt gleichnamige Dateien in $HOME durch den gesicherten Stand. Neue Dateien bleiben."
if [ -n "${WAYLAND_DISPLAY:-}${DISPLAY:-}" ]; then
  echo "ACHTUNG: Du bist grafisch angemeldet, Plasma würde Einstellungen wieder überschreiben."
  echo "Besser: abmelden, Strg+Alt+F3, dort anmelden und dieses Skript noch einmal starten."
fi
if frage "Home jetzt zurückspielen?"; then
  restic restore "$STAND" --target "${ZIEL_HOME:-/}" --include "$HOME" --overwrite if-changed \
    || offen "Beim Zurückspielen des Home gab es Fehler"
  if [ -n "$MIT_SUDO" ] && [ "$(cat "$L/uid")" != "$(id -u)" ]; then sudo chown -R "$(id -u):$(id -g)" "$HOME"; fi
  if [ -n "$AUSNAHMEN_ID" ]; then
    restic restore "$AUSNAHMEN_ID" --target "${ZIEL_HOME:-/}" --include "$HOME" \
      || offen "Ausnahmen (trotzdem-sichern.txt) prüfen"
  fi
fi

# --- 6 Abschluss -------------------------------------------------------------
if [ "$QUELLE" = cloud ]; then
  offen "Daten von weiteren Laufwerken aus der Cloud holen: restic -r $RESTIC_REPOSITORY restore $STAND --target / --include /mnt"
fi
offen "Restwell neu einrichten: bash /usr/local/lib/sicherung/paket/install.sh"
titel "6/6 Dienste"
if frage "Eigene Systemdienste wieder einschalten?"; then
  while read -r d; do
    [ -f "$W/etc/systemd/system/$d" ] && { sudo systemctl enable "$d" || offen "Dienst: $d"; }
  done < "$L/dienste-aktiv"
fi
[ -s "$L/modelle-neu-laden" ] && { cp "$L/modelle-neu-laden" "$HOME/modelle-neu-laden.txt"
  offen "Modelle neu laden, Liste: ~/modelle-neu-laden.txt"; }
if [ -s "$L/python-umgebungen" ]; then cp "$L/python-umgebungen" "$HOME/python-umgebungen.txt"
  offen "Python-Umgebungen (.venv) neu anlegen, Paketlisten: ~/python-umgebungen.txt"; fi
titel "Fertig"
echo "Bitte neu starten. Noch offen:"; sort -u "$OFFEN" 2>/dev/null
echo "Wenn alles läuft, kann $A gelöscht werden (enthält VPN-Schlüssel)."
