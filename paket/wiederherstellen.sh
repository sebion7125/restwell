#!/usr/bin/env bash
# Stellt Linux nach einer Neuinstallation wieder her.
#
# Vorher: dieselbe Distribution in derselben Version installieren, denselben Benutzernamen anlegen,
# Archiv erreichbar machen (Platte einhängen). Dann:
#   ./wiederherstellen.sh /PFAD/restic-archiv
#   ./wiederherstellen.sh sftp:storagebox:restic-archiv
#   ./wiederherstellen.sh rclone:google:restic-archiv     (vorher: rclone config, Zugang "google" anlegen)
# Den Schritt "Home" in einer Textkonsole (Strg+Alt+F3) ausführen, nicht in Plasma.
# Jeder Schritt fragt nach und lässt sich wiederholen.
set -uo pipefail
PATH="$PATH:/usr/sbin:/sbin"      # restorecon und update-grub, bei Debian und openSUSE sonst nicht zu finden
# Liegt neben dem Archiv auf der externen Platte. Fehlt es, ist die Anleitung eben deutsch.
# shellcheck disable=SC2059
txt() { local t="$1"; shift; printf -- "$t" "$@"; }
sag() { txt "$@"; echo; }
ja_sagen() { local a; read -rp "$1 [j/N] " a; [[ "$a" == [jJ]* ]]; }
for f in "$(dirname "$(readlink -f "$0")")"/{texte.sh,restwell-sprache/texte.sh}; do
  # shellcheck source=texte.sh
  if [ -r "$f" ]; then source "$f"; break; fi
done
W="${WURZEL:-}"            # nur für Tests
[ $# -ge 1 ] || { sag 'Stellt Linux nach einer Neuinstallation wieder her.

Vorher: dieselbe Distribution in derselben Version installieren, denselben Benutzernamen anlegen,
Archiv erreichbar machen (Platte einhängen). Dann:
  ./wiederherstellen.sh /PFAD/restic-archiv
  ./wiederherstellen.sh sftp:storagebox:restic-archiv
  ./wiederherstellen.sh rclone:google:restic-archiv     (vorher: rclone config, Zugang "google" anlegen)
Den Schritt "Home" in einer Textkonsole (Strg+Alt+F3) ausführen, nicht in Plasma.
Jeder Schritt fragt nach und lässt sich wiederholen.'; exit 2; }
[ "$(id -u)" -ne 0 ] || { sag 'Bitte ohne sudo starten.'; exit 1; }
export RESTIC_REPOSITORY="$1"
OFFEN="$HOME/wiederherstellung-offen.txt"
# Liste vom vorigen Durchlauf aufheben, aber nicht mit der neuen vermischen
[ -e "$OFFEN" ] && mv "$OFFEN" "$HOME/wiederherstellung-offen-$(date +%H%M%S).txt"
frage() { ja_sagen "$1"; }
titel() { printf '\n=== %s ===\n' "$*"; }
offen() { sag '  OFFEN: %s' "$*"; printf '%s\n' "$*" >> "$OFFEN"; }

holen() {   # holen PROGRAMM: installieren, falls es fehlt
  command -v "$1" >/dev/null && return 0
  if command -v apt-get >/dev/null; then sudo apt-get update && sudo apt-get install -y "$1"
  elif command -v dnf >/dev/null; then sudo dnf install -y "$1"
  elif command -v pacman >/dev/null; then sudo pacman -S --needed "$1"
  elif command -v zypper >/dev/null; then sudo zypper install "$1"
  else sag 'Bitte zuerst selbst installieren: %s' "$1"; return 1; fi
}
holen restic || exit 1
# Ältere können das Archivformat nicht lesen. Nur ein Hinweis, und ohne texte.sh, die auf einer Platte fehlen oder älter sein kann
if [ "$(printf '%s\n' 0.14.0 "$(restic version | awk '{print $2}')" | sort -V | head -n 1)" != 0.14.0 ]; then
  sag 'Hinweis: Dieses restic ist wahrscheinlich zu alt für das Archiv, nötig ist mindestens 0.14.'; fi
if [[ "$RESTIC_REPOSITORY" == rclone:* ]]; then holen rclone || exit 1; fi
if [ -z "${RESTIC_PASSWORD:-}" ]; then
  read -rsp "$(txt 'restic-Passwort: ')" RESTIC_PASSWORD; echo; export RESTIC_PASSWORD
fi
# Auf ext4-Platten gehört das Archiv allein dem Sicherungsdienst. Dann mit sudo lesen, das
# Passwort geht dabei über stdin und taucht in keiner Befehlszeile auf.
MIT_SUDO=""
# Auf der Systemplatte ist schon der Ordner darüber verschlossen, dann sieht nur root, ob es ihn gibt.
if [[ "$RESTIC_REPOSITORY" == /* ]] && ! [ -r "$RESTIC_REPOSITORY/config" ] && { [ -d "$RESTIC_REPOSITORY" ] || sudo test -d "$RESTIC_REPOSITORY"; }; then
  MIT_SUDO=1
  restic() {
    printf '%s\n' "$RESTIC_PASSWORD" | sudo sh -c 'IFS= read -r RESTIC_PASSWORD; export RESTIC_PASSWORD; exec restic "$@"' sh -r "$RESTIC_REPOSITORY" "$@"
  }
fi
restic cat config >/dev/null || { sag 'Archiv lässt sich nicht öffnen.'; exit 1; }

titel "$(txt 'Stand wählen')"
# In der Cloud heißt die Quelle "cloud" und enthält nur die Auswahl aus cloud.txt.
QUELLE=home; fehl="$(mktemp)"; lesbar=()
if ! LISTE="$(restic snapshots --json 2>"$fehl")"; then
  # Ab restic 0.20 verhindert ein einziger beschädigter Eintrag die ganze Liste. Die übrigen Stände lassen sich trotzdem zurückholen.
  namen="$(restic list snapshots 2>/dev/null)" && ganz=ja || ganz=""      # reißt die Verbindung ab, kann schon ein Teil da sein
  mapfile -t kennungen < <(grep . <<< "$namen")
  if [ ${#kennungen[@]} -eq 0 ]; then cat "$fehl" >&2; rm -f "$fehl"; exit 1; fi
  sag 'Die Liste der Stände lässt sich nicht am Stück lesen. Sie werden einzeln gelesen, das dauert etwas: %s' "${#kennungen[@]}"
  LISTE="$(for k in "${kennungen[@]}"; do restic snapshots --json "$k" 2>/dev/null; done \
    | python3 -Ic 'import json,sys; print(json.dumps([s for z in sys.stdin if z.strip() for s in json.loads(z) or []]))')"
  mapfile -t lesbar < <(python3 -Ic 'import json,sys; print(*[s["id"] for s in json.load(sys.stdin)], sep="\n")' <<< "$LISTE" | grep .)
  if [ ${#lesbar[@]} -eq 0 ]; then cat "$fehl" >&2; rm -f "$fehl"; exit 1; fi
  if [ -z "$ganz" ] || [ ${#lesbar[@]} -lt ${#kennungen[@]} ]; then echo 'Ignoring "' > "$fehl"; else : > "$fehl"; fi
fi
python3 -Ic 'import json,sys; sys.exit(0 if any(t in ("home", "home-teil") for s in json.load(sys.stdin) or [] for t in s.get("tags") or []) else 1)' <<< "$LISTE" || QUELLE=cloud
[ "$QUELLE" = home ] || sag 'Cloud-Archiv: enthält nur die Auswahl aus cloud.txt, nicht das ganze Home.'
if [ ${#lesbar[@]} -gt 0 ]; then restic snapshots --compact "${lesbar[@]}"; else restic snapshots --tag "$QUELLE" --tag "$QUELLE-teil" --compact; fi || exit 1
if grep -qE '^(could not load snapshots|Ignoring ")' "$fehl"; then sag '⚠️ Einzelne Stände ließen sich nicht lesen. Womöglich gibt es einen neueren, der hier fehlt. Am besten abbrechen, Platte und Verbindung prüfen und neu starten.'; fi
rm -f "$fehl"
sag '"%s-teil" sind Zwischenstände abgebrochener Läufe: neuer, aber unvollständig. Dafür die Kennung eingeben.' "$QUELLE"
read -rp "$(txt 'Kennung (ID) des Home-Standes, leer = neuester vollständiger: ')" STAND
# Systemteil und Ausnahmen müssen zum gewählten Stand passen. Wer nach einem Trojaner bewusst einen alten Stand
# nimmt, bekäme sonst die neuesten und damit womöglich verschlüsselten Dateien dazu.
passend="$(python3 -Ic 'import datetime,json,re,sys
wahl, quelle = sys.argv[1:]
alle = json.load(sys.stdin) or []
for s in alle:
    s["t"] = datetime.datetime.fromisoformat(re.sub(r"\.\d+", "", s["time"]).replace("Z", "+00:00"))      # auch vor Python 3.11
    s["z"] = (s["t"], (re.findall(r"\.(\d+)", s["time"]) or ["0"])[0].ljust(9, "0"))      # dazu die Bruchteile der Sekunde
alle.sort(key=lambda s: s["z"])
gut = {t[13:] for s in alle for t in s.get("tags") or [] if t.startswith("vollstaendig-")}      # Vermerke aus der Cloud
halb = lambda s: "unvollstaendig" in s["tags"] or "unbestaetigt" in s["tags"] and s["id"] not in gut or quelle + "-teil" in s["tags"]
von = lambda tag: [s for s in alle if tag in (s.get("tags") or [])]
treffer = [s for s in von(quelle) + von(quelle + "-teil") if s["id"].startswith(wahl)] if wahl \
    else [s for s in von(quelle) if not halb(s)][-1:]
if not wahl and not treffer:
    sys.exit(3)
if len(treffer) != 1:
    sys.exit(4)
s = treffer[0]
zeit = lambda x: x["t"].astimezone().strftime("%d.%m.%Y_%H:%M")
print("home", s["id"], zeit(s), s["hostname"], "unvollstaendig" if halb(s) else "")
if not wahl and von(quelle) and von(quelle)[-1] is not s:
    print("neuer", von(quelle)[-1]["id"][:8], zeit(von(quelle)[-1]), von(quelle)[-1]["hostname"])
# Zum selben Lauf gehört alles bis zum nächsten Stand derselben Quelle auf demselben Rechner
ende = [x["z"] for x in von(quelle) if x["hostname"] == s["hostname"] and x["z"] > s["z"]][:1]
for tag in ("system", "ausnahmen"):
    t = [x for x in von(tag) if x["hostname"] == s["hostname"]]
    vor = [x for x in t if not ende or x["z"] < ende[0]]
    if t:
        # Auch hier geht ein vollständiger vor, sonst mit Warnung
        x = ([y for y in vor if not halb(y)] or vor)[-1] if vor else ([y for y in t if not halb(y)] or t)[0]
        print(tag, x["id"], zeit(x), x["hostname"], ("unvollstaendig" if halb(x) else "") + ("" if vor else "spaeter"))
        if vor and vor[-1] is not x:
            print("uebergangen", vor[-1]["id"][:8], zeit(vor[-1]), x["hostname"])' "$STAND" "$QUELLE" <<< "$LISTE")"
case $? in
  0) ;;
  3) sag 'Es gibt keinen vollständigen Stand. Bitte neu starten und die Kennung eines Standes aus der Liste eingeben.' >&2; exit 1 ;;
  4) sag 'Diesen Stand gibt es nicht, oder die Kennung ist zu kurz.' >&2; exit 1 ;;
  *) exit 1 ;;
esac
STAND=""; SYSTEM_ID=""; AUSNAHMEN_ID=""
while read -r was id zeit rechner zusatz; do
  case "$was" in
    home) STAND="$id"; sag 'Home:       %s von %s' "${zeit/_/ }" "$rechner" ;;
    neuer) sag '  Es gibt einen neueren, aber unvollständigen Stand: %s vom %s. Dafür neu starten und die Kennung eingeben.' "$id" "${zeit/_/ }" ;;
    uebergangen) sag '  Der neuere vom %s ist unvollständig und wird nicht benutzt.' "${zeit/_/ }" ;;
    system) SYSTEM_ID="$id"; sag 'Systemteil: %s' "${zeit/_/ }" ;;
    ausnahmen) AUSNAHMEN_ID="$id"; sag 'Ausnahmen:  %s' "${zeit/_/ }" ;;
  esac
  [[ "$zusatz" != *unvollstaendig* ]] || sag '  Dieser Stand ist unvollständig: Der Lauf brach ab, oder einzelne Dateien ließen sich nicht lesen.'
  [[ "$zusatz" != *spaeter* ]] || sag '  ACHTUNG: Ein älterer ist nicht vorhanden, dieser entstand erst nach dem gewählten Stand.'
done <<< "$passend"

# Jeder Durchlauf bekommt einen eigenen Ordner. Sonst blieben Dateien und .deb-Pakete aus einem anderen Stand liegen und kämen mit.
A="${ARBEIT:-$HOME/wiederherstellung}"; mkdir -p "$A"; chmod 700 "$A"
if [ -n "$(ls -A "$A")" ]; then sag 'In %s liegen noch Dateien von einem früheren Durchlauf. Sie werden nicht benutzt.' "$A"; fi
A="$(mktemp -d "$A/$(date +%F_%H%M)-XXXX")"
titel "$(txt 'Systemteil holen')"
if [ -n "$SYSTEM_ID" ]; then
  auszug=("$SYSTEM_ID")
else   # Archive aus Fassungen vor 17: der Systemteil liegt im Home
  auszug=("$STAND" --include '**/.local/share/sicherung-system')
fi
if ! restic restore "${auszug[@]}" --target "$A/auszug"; then sag 'Fehlgeschlagen.'; exit 1; fi
[ -z "$MIT_SUDO" ] || sudo chown -R "$(id -u):$(id -g)" "$A/auszug"
S="$(dirname "$(find "$A/auszug" -name listen.tar | head -n 1)")"
[ -f "$S/listen.tar" ] || { sag 'Der Stand enthält keinen Systemteil.'; exit 1; }
L="$A/listen"; mkdir -p "$L" "$A/deb"
tar xf "$S/listen.tar" -C "$L" || { sag 'Die Listen der Programme und Einstellungen lassen sich nicht entpacken. Bitte einen anderen Stand wählen.' >&2; exit 1; }
if [ -e "$S/deb.tar" ] && ! tar xf "$S/deb.tar" -C "$A/deb"; then
  rm -rf "${A:?}/deb"; mkdir "$A/deb"; offen "$(txt 'Die eigenen .deb-Pakete ließen sich nicht entpacken und wurden nicht installiert: %s' "$S/deb.tar")"
fi
sag 'Gesammelt am: %s' "$(cat "$S/stand")"

# --- Prüfungen --------------------------------------------------------------
# shellcheck disable=SC1091
# shellcheck disable=SC1090
system_ist() { ( VERSION_ID=""; . "$1"; echo "${NAME:-?}${VERSION_ID:+ $VERSION_ID}" ); }
alt="$(system_ist "$L/os-release")"; neu="$(system_ist /etc/os-release)"
[ "$alt" = "$neu" ] || { sag 'ACHTUNG: Sicherung stammt von %s, hier läuft %s.' "$alt" "$neu"
  frage "$(txt 'Trotzdem weiter? Pakete und Einstellungen passen dann evtl. nicht.')" || exit 1; }
[ "$(cat "$L/benutzer")" = "$(id -un)" ] || { sag 'Benutzer muss %s heißen.' "$(cat "$L/benutzer")"; exit 1; }
[ "$(cat "$L/uid")" = "$(id -u)" ] || sag 'Hinweis: Benutzernummer war %s, ist jetzt %s.' "$(cat "$L/uid")" "$(id -u)"

# --- 1 Pakete ----------------------------------------------------------------
titel "$(txt '1/6 Paketquellen und Pakete')"
kennung() { sed -n 's/^ID=//p' "$1" | tr -d '"'; }      # ubuntu, debian, fedora ...
# Paketquellen von Debian haben auf Ubuntu nichts zu suchen und umgekehrt
gleich=""; if [ "$(kennung "$L/os-release")" = "$(kennung /etc/os-release)" ]; then gleich=1; fi
art=""; for p in apt-get dnf pacman zypper; do if command -v "$p" >/dev/null; then art="$p"; break; fi; done
liste="$L/pakete-manuell"; if [ -e "$L/apt-manuell" ]; then liste="$L/apt-manuell"; fi

andere_pakete() {   # dnf, pacman, zypper: installieren, was die Quellen hergeben. Den Rest nennt die Liste am Ende
  local pk=() p
  # Zusätzliche Paketquellen, vorhandene Dateien bleiben. pacman.conf wird nicht ersetzt, sie gilt für das ganze System.
  # Unbekannte Schlüssel zeigt die Paketverwaltung selbst an und fragt nach.
  sudo tar xpf "$S/dateien.tar" -C "${W:-/}" --skip-old-files --wildcards \
    'etc/yum.repos.d/*' 'etc/pki/rpm-gpg/*' 'etc/zypp/repos.d/*' 2>/dev/null
  grep -vE '^(kernel|gpg-pubkey)(-|$)' "$liste" | sort -u > "$A/soll"
  einspielen() {
    case "$art" in
      dnf) sudo dnf install "$@" ;;
      pacman) sudo pacman -S --needed "$@" ;;
      zypper) sudo zypper install "$@" ;;
    esac
  }
  ist_da() { if [ "$art" = pacman ]; then pacman -Qq "$1"; else rpm -q "$1"; fi >/dev/null 2>&1; }
  if [ "$art" = pacman ]; then      # Arch verträgt keine neuen Pakete auf einem sonst alten System, deshalb alles zusammen
    if ! sudo pacman -Syu; then
      cp "$A/soll" "$HOME/pakete-manuell.txt"
      offen "$(txt 'Es wurden keine Pakete installiert, weil die Aktualisierung des Systems nicht geklappt hat. Zuerst: sudo pacman -Syu, danach die Pakete aus %s installieren' "$HOME/pakete-manuell.txt")"
      return 0
    fi
    pacman -Slq | sort -u > "$A/verfuegbar"
  elif [ "$art" = dnf ]; then dnf -q repoquery --available --queryformat '%{name}\n' | sort -u > "$A/verfuegbar"
  else sudo zypper refresh; zypper --quiet --xmlout search --type package | sed -n 's/.*<solvable [^>]*name="\([^"]*\)".*/\1/p' | sort -u > "$A/verfuegbar"; fi
  mapfile -t pk < <(comm -12 "$A/soll" "$A/verfuegbar" | while read -r p; do ist_da "$p" || echo "$p"; done)
  if [ ${#pk[@]} -gt 0 ] && ! einspielen "${pk[@]}"; then
    sag 'Im Ganzen ging es nicht, versuche einzeln ...'
    for p in "${pk[@]}"; do ist_da "$p" || einspielen "$p" || true; done
  fi
  while read -r p; do
    ist_da "$p" || offen "$(txt 'Paket nicht verfügbar: %s' "$p")"
  done < <(cat "$A/soll" "$L/pakete-fremd" 2>/dev/null)
}

if [ -z "$gleich" ] || [ -z "$art" ] || { [ "$art" = apt-get ] && [ ! -e "$L/apt-manuell" ]; }; then
  sag 'Hier läuft eine andere Distribution als auf dem alten System. Die Pakete heißen dort oft anders, deshalb installiert Restwell sie nicht.'
  if [ -e "$liste" ]; then
    cp "$liste" "$HOME/pakete-manuell.txt"; offen "$(txt 'Pakete selbst installieren, Liste: %s' "$HOME/pakete-manuell.txt")"
  fi
elif [ "$art" != apt-get ]; then
  if frage "$(txt 'Paketquellen übernehmen und %s Pakete installieren?' "$(wc -l < "$liste")")"; then andere_pakete; fi
elif frage "$(txt 'Paketquellen übernehmen und %s Pakete installieren?' "$(wc -l < "$L/apt-manuell")")"; then
  sudo tar xpf "$S/dateien.tar" -C "${W:-/}" --keep-newer-files --keep-directory-symlink --wildcards \
    'etc/apt/sources.list.d/*' 'etc/apt/keyrings/*' 'etc/apt/preferences.d/*' 'etc/apt/trusted.gpg.d/*' \
    'usr/share/keyrings/*' 2>/dev/null
  sudo apt update || offen "$(txt 'apt update meldete Fehler, Paketquellen prüfen')"
  apt-cache pkgnames | sort > "$A/verfuegbar"
  grep -vE '^linux-(image|headers|modules|tools)-[0-9]' "$L/apt-manuell" | sed 's/:.*//' | sort -u > "$A/soll"
  comm -12 "$A/soll" "$A/verfuegbar" > "$A/installieren"
  comm -23 "$A/soll" "$A/verfuegbar" > "$A/fehlt"
  mapfile -t pk < "$A/installieren"
  if ! sudo apt install -y "${pk[@]}"; then
    sag 'Im Ganzen ging es nicht, versuche einzeln ...'
    for p in "${pk[@]}"; do sudo apt install -y "$p" >/dev/null 2>&1 || offen "$(txt 'Paket nicht installiert: %s' "$p")"; done
  fi
  shopt -s nullglob; debs=("$A"/deb/*.deb); shopt -u nullglob
  if [ ${#debs[@]} -gt 0 ]; then
    sudo apt install -y "${debs[@]}" || offen "$(txt 'Eigene .deb-Pakete prüfen: %s/deb' "$A")"
  fi
  while read -r p; do
    dpkg -s "$p" >/dev/null 2>&1 || offen "$(txt 'Paket nicht verfügbar: %s' "$p")"
  done < "$A/fehlt"
fi

# --- 2 Snap und Flatpak ------------------------------------------------------
titel "$(txt '2/6 Snap und Flatpak')"
if frage "$(txt 'Snap- und Flatpak-Programme installieren?')"; then
  if [ -s "$L/snap" ] && command -v snap >/dev/null; then
    while IFS=$'\t' read -r name kanal notiz; do
      snap list "$name" >/dev/null 2>&1 && continue
      opt=(); [[ "$notiz" == *classic* ]] && opt=(--classic)
      sudo snap install "$name" --channel="${kanal//…/}" "${opt[@]}" </dev/null \
        || sudo snap install "$name" "${opt[@]}" </dev/null || offen "$(txt 'Snap: %s' "$name")"
    done < "$L/snap"
  elif [ -s "$L/snap" ]; then
    cp "$L/snap" "$HOME/snap-programme.txt"; offen "$(txt '%s ist nicht installiert. Programme dafür stehen in %s' snap "$HOME/snap-programme.txt")"
  fi
  if command -v flatpak >/dev/null; then
    while IFS=$'\t' read -r name url; do
      [ -n "$name" ] && sudo flatpak remote-add --system --if-not-exists "$name" \
        "$([ "$name" = flathub ] && echo https://dl.flathub.org/repo/flathub.flatpakrepo || echo "$url")" </dev/null
    done < <(cat "$L/flatpak-quellen" 2>/dev/null)
    while IFS=$'\t' read -r quelle app; do
      [ -n "$app" ] && { sudo flatpak install -y --system "$quelle" "$app" </dev/null || offen "$(txt 'Flatpak: %s' "$app")"; }
    done < <(cat "$L/flatpak-system" 2>/dev/null)
    # Flatpaks des Benutzers liegen samt Programm im Home und kommen mit Schritt 5.
  elif [ -s "$L/flatpak-system" ]; then
    cp "$L/flatpak-system" "$HOME/flatpak-programme.txt"
    offen "$(txt '%s ist nicht installiert. Programme dafür stehen in %s' flatpak "$HOME/flatpak-programme.txt")"
  fi
fi

# --- 3 Systemeinstellungen ---------------------------------------------------
titel "$(txt '3/6 Systemeinstellungen')"
sag 'Übernommen werden: VPN- und Netzprofile, udev, sudo-Regeln, Drucker, eigene Dienste,'
sag 'Anmeldebildschirm, Kernel- und Echtzeitgrenzen, /usr/local, /opt und /srv.'
if frage "$(txt 'Systemeinstellungen übernehmen?')"; then
  sudo_gut=""; if sudo visudo -c >/dev/null 2>&1; then sudo_gut=1; fi
  # Jeder Durchlauf bekommt einen eigenen Ordner, sonst käme auch mit, was von einem früheren Versuch dort liegt
  T="$(sudo mktemp -d "$W/root/etc-alt-$(date +%F)-XXXX")" || { sag 'Der Ordner für das alte /etc ließ sich nicht anlegen.'; exit 1; }
  sag 'Das vollständige alte /etc liegt zum Vergleichen in %s' "${T#"$W"}"
  sudo tar xpf "$S/dateien.tar" -C "$T" --strip-components=1 etc || offen "$(txt 'Das alte /etc ließ sich nicht vollständig entpacken')"
  for p in NetworkManager/system-connections NetworkManager/dispatcher.d NetworkManager/conf.d \
      openvpn udev/rules.d modprobe.d modules-load.d sysctl.d security/limits.d sudoers.d cups sddm.conf \
      sddm.conf.d systemd/system systemd/system.conf.d systemd/logind.conf.d tmpfiles.d ld.so.conf.d \
      X11/xorg.conf.d docker coolercontrol environment.d pipewire wireplumber sicherung; do
    sudo test -e "$T/$p" || continue
    # vorhandene andere Fassungen bleiben als Datei.vor-wiederherstellung liegen
    sudo mkdir -p "$(dirname "$W/etc/$p")"
    sudo cp -a --no-target-directory --backup=simple --suffix=.vor-wiederherstellung "$T/$p" "$W/etc/$p" \
      || offen "$(txt 'Einstellung nicht übernommen: /etc/%s' "$p")"
  done
  sudo find "$W/etc/sudoers.d" "$W/etc/NetworkManager/system-connections" "$W/etc/udev/rules.d" \
    "$W/etc/NetworkManager/dispatcher.d" -name '*.vor-wiederherstellung' -delete 2>/dev/null
  # openSUSE besteht die ganze Prüfung schon frisch installiert nicht (Dateirechte). Dann zählen nur die übernommenen Dateien
  regeln_gut() {
    if [ -n "$sudo_gut" ]; then sudo visudo -c >/dev/null
    else sudo find "$W/etc/sudoers.d" -type f -exec sh -c 'for d; do visudo -cf "$d" >/dev/null || exit 1; done' sh {} +; fi
  }
  if ! regeln_gut; then offen "$(txt 'sudo-Regeln fehlerhaft, bitte sofort mit visudo prüfen')"; fi
  # Ohne --keep-directory-symlink läuft das tar von openSUSE endlos, sobald es einen Ordner schon gibt
  sudo tar xpf "$S/dateien.tar" -C "${W:-/}" --keep-newer-files --keep-directory-symlink --acls --xattrs --wildcards \
    'usr/local/*' 'opt/*' 'srv/*' 'usr/share/sddm/themes/*' 'var/spool/cron/*' 2>/dev/null
  # fstab: nur eigene Laufwerke unter /mnt ergänzen, das neue System nicht anfassen
  while read -r zeile; do
    ort="$(awk '{print $2}' <<< "$zeile")"
    grep -qE "^[^#]*[[:space:]]${ort}[[:space:]]" "$W/etc/fstab" && continue
    sudo mkdir -p "$W$ort"; printf '%s\n' "$zeile" | sudo tee -a "$W/etc/fstab" >/dev/null
    sag '  fstab ergänzt: %s' "$ort"
  done < <(sudo awk '!/^[[:space:]]*#/ && $2 ~ /^\/mnt\//' "$T/fstab")
  # Leere Einhängepunkte für die Laufwerke, die beim Anmelden geöffnet werden
  while IFS='|' read -r _ ort _; do
    [[ "$ort" != /mnt/* ]] || sudo mkdir -p "$W$ort"
  done < <(sudo cat "$T/sicherung/laufwerke" 2>/dev/null)
  while read -r g; do
    getent group "$g" >/dev/null || { [ "$g" = "$(id -un)" ] || offen "$(txt 'Gruppe fehlt: %s' "$g")"; continue; }
    sudo usermod -aG "$g" "$(id -un)"
  done < "$L/gruppen"
  if command -v update-grub >/dev/null; then grub='sudo update-grub'
  elif [ -d /boot/grub2 ]; then grub='sudo grub2-mkconfig -o /boot/grub2/grub.cfg'
  else grub='sudo grub-mkconfig -o /boot/grub/grub.cfg'; fi
  offen "$(txt 'Kernel-Parameter in /etc/default/grub eintragen, dann %s. Bisher: %s' "$grub" "$(sudo grep -hs '^GRUB_CMDLINE_LINUX' "$T/default/grub" "$T"/default/grub.d/*.cfg | tr '\n' ' ')")"
  offen "$(txt 'Bei Bedarf vergleichen: %s' "${T#"$W"}/crypttab")"
  # SELinux (Fedora, openSUSE): kopierte Dateien brauchen die Kennzeichnung ihres neuen Ortes, sonst sperrt es Dienste aus
  if command -v restorecon >/dev/null; then sudo restorecon -R "$W/etc" "$W/usr/local" "$W/opt" "$W/srv" 2>/dev/null; fi
  sudo systemctl daemon-reload
  sudo udevadm control --reload 2>/dev/null
fi

# --- 4 Docker ----------------------------------------------------------------
titel "$(txt '4/6 Docker-Daten')"
if [ -f "$S/docker-volumes.tar" ] && command -v docker >/dev/null; then
  if frage "$(txt 'Docker-Volumes zurückspielen?')"; then
    wo="$(sudo docker info --format '{{.DockerRootDir}}')/volumes"
    sudo systemctl stop docker.socket docker.service
    sudo mkdir -p "$wo"
    sudo tar xpf "$S/docker-volumes.tar" -C "$wo" --acls --xattrs --skip-old-files --exclude=./metadata.db \
      || offen "$(txt 'Docker-Volumes prüfen')"
    sudo systemctl start docker.service
    cp "$L/docker-container.json" "$HOME/docker-container-alt.json" 2>/dev/null
    offen "$(txt 'Docker-Container neu anlegen. Die alten Startdaten stehen in ~/docker-container-alt.json')"
  fi
else sag 'Keine Docker-Daten oder Docker nicht installiert.'; fi

# --- 5 Home ------------------------------------------------------------------
titel "$(txt '5/6 Home')"
sag 'Ersetzt gleichnamige Dateien in %s durch den gesicherten Stand. Neue Dateien bleiben.' "$HOME"
if [ -n "${WAYLAND_DISPLAY:-}${DISPLAY:-}" ]; then
  sag 'ACHTUNG: Du bist grafisch angemeldet, Plasma würde Einstellungen wieder überschreiben.'
  sag 'Besser: abmelden, Strg+Alt+F3, dort anmelden und dieses Skript noch einmal starten.'
fi
if frage "$(txt 'Home jetzt zurückspielen?')"; then
  # Gleiche Dateien überspringen kann restic erst ab 0.17. Ältere (Ubuntu 24.04) kennen die Option nicht und ersetzen immer alles
  ueber=(); if grep -q -- --overwrite <<< "$(restic restore --help 2>&1)"; then ueber=(--overwrite if-changed); fi
  restic restore "$STAND" --target "${ZIEL_HOME:-/}" --include "$HOME" "${ueber[@]}" \
    || offen "$(txt 'Beim Zurückspielen des Home gab es Fehler')"
  if [ -n "$MIT_SUDO" ] && [ "$(cat "$L/uid")" != "$(id -u)" ]; then sudo chown -R "$(id -u):$(id -g)" "$HOME"; fi
  if command -v restorecon >/dev/null; then sudo restorecon -R "$HOME" 2>/dev/null; fi
  if [ -n "$AUSNAHMEN_ID" ]; then
    restic restore "$AUSNAHMEN_ID" --target "${ZIEL_HOME:-/}" --include "$HOME" \
      || offen "$(txt 'Ausnahmen (trotzdem-sichern.txt) prüfen')"
  fi
fi

# --- 6 Abschluss -------------------------------------------------------------
if [ "$QUELLE" = cloud ]; then
  offen "$(txt 'Daten von weiteren Laufwerken aus der Cloud holen: restic -r %s restore %s --target / --include /mnt' "$RESTIC_REPOSITORY" "$STAND")"
fi
offen "$(txt 'Restwell neu einrichten: bash /usr/local/lib/sicherung/paket/install.sh')"
titel "$(txt '6/6 Dienste')"
if frage "$(txt 'Eigene Systemdienste wieder einschalten?')"; then
  while read -r d; do
    [ -f "$W/etc/systemd/system/$d" ] && { sudo systemctl enable "$d" || offen "$(txt 'Dienst: %s' "$d")"; }
  done < "$L/dienste-aktiv"
fi
[ -s "$L/modelle-neu-laden" ] && { cp "$L/modelle-neu-laden" "$HOME/modelle-neu-laden.txt"
  offen "$(txt 'Modelle neu laden, Liste: ~/modelle-neu-laden.txt')"; }
if [ -s "$L/python-umgebungen" ]; then cp "$L/python-umgebungen" "$HOME/python-umgebungen.txt"
  offen "$(txt 'Python-Umgebungen (.venv) neu anlegen, Paketlisten: ~/python-umgebungen.txt')"; fi
titel "$(txt 'Fertig')"
sag 'Bitte neu starten. Noch offen:'; sort -u "$OFFEN" 2>/dev/null
sag 'Wenn alles läuft, kann %s gelöscht werden (enthält VPN-Schlüssel).' "${A%/*}"
