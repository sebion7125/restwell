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
# Auf der externen Platte liegt daneben der Ordner restwell-sprache. Fehlt er, läuft alles auf Deutsch, und nur die Ordner von anderen Laufwerken fallen weg
# shellcheck disable=SC2059
txt() { local t="$1"; shift; printf -- "$t" "$@"; }
sag() { txt "$@"; echo; }
ja_sagen() { local a; read -rp "$1 [j/N] " a; [[ "$a" == [jJ]* ]]; }
NEBEN=""
for f in "$(dirname "$(readlink -f "$0")")"{,/restwell-sprache}; do
  # shellcheck source=texte.sh
  if [ -r "$f/texte.sh" ]; then source "$f/texte.sh"; fi
  if [ -r "$f/rechner.py" ] && [ -r "$f/staendewahl.py" ] && [ -r "$f/dateien.py" ] && [ -r "$f/haertung.conf" ] && [ -r "$f/sprache.py" ]; then NEBEN="$f"; break; fi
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
if [ -z "$NEBEN" ]; then
  sag 'Hinweis: Neben diesem Skript fehlt der Ordner "restwell-sprache", oder er ist unvollständig. Dein Home, Programme und Einstellungen lassen sich trotzdem zurückholen. Nur Ordner von anderen Laufwerken und VeraCrypt-Container holt das Skript so nicht.'
fi
export RESTIC_REPOSITORY="$1"
OFFEN="$HOME/wiederherstellung-offen.txt"
# Liste vom vorigen Durchlauf aufheben, aber nicht mit der neuen vermischen
[ -e "$OFFEN" ] && mv "$OFFEN" "$HOME/wiederherstellung-offen-$(date +%H%M%S).txt"
frage() { ja_sagen "$1"; }
titel() { printf '\n=== %s ===\n' "$*"; }
offen() { sag '  OFFEN: %s' "$*"; printf '%s\n' "$*" >> "$OFFEN" || NOTIERT=""; }
NOTIERT=1
fertig() {
  titel "$(txt 'Fertig')"
  sag 'Bitte neu starten. Noch offen:'; sort -u "$OFFEN" 2>/dev/null
  if [ -z "$NOTIERT" ]; then sag '⚠️ Diese Liste ist nicht vollständig, sie ließ sich nicht speichern. Sieh weiter oben nach allen Zeilen mit OFFEN.'; fi
}
inhalt() {   # inhalt DATEI: setzt INHALT. Gibt es sie nicht, ist er leer. Lässt sie sich nicht lesen, steht das unter Offen
  INHALT=""; if [ -e "$1" ] && ! INHALT="$(cat "$1")"; then INHALT=""; offen "$(txt 'Diese Datei ließ sich nicht lesen. Was darin steht, wurde nicht zurückgeholt: %s' "$1")"; fi
}
ablage() { if cp "$1" "$2"; then echo "$2"; else echo "$1"; fi; }      # ablage DATEI ZIEL: kopieren und sagen, wo sie jetzt wirklich liegt
kennzeichnen() {   # SELinux (Fedora, openSUSE): kopierte Dateien brauchen die Kennzeichnung ihres neuen Ortes, sonst sperrt es Dienste aus
  command -v restorecon >/dev/null || return 0
  sudo restorecon -R "$@" 2>/dev/null || offen "$(txt 'Die Sicherheitskennzeichen (SELinux) ließen sich nicht überall setzen, manches startet dann vielleicht nicht. Nachholen: sudo restorecon -R %s' "$*")"
}

# Kurz nach dem Hochfahren sucht das System oft selbst nach Updates und sperrt so lange die Paketverwaltung
apt_frei() { [ -x /usr/bin/python3 ] || return 0; sudo /usr/bin/python3 -Ic 'import fcntl, sys
for p in ("/var/lib/apt/lists/lock", "/var/lib/dpkg/lock-frontend", "/var/lib/dpkg/lock"):
    try:
        with open(p, "r+b") as f: fcntl.lockf(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except FileNotFoundError: pass
    except OSError: sys.exit(75)'; [ $? -ne 75 ]; }      # nur eine Sperre zählt, nicht ein falsches Passwort
APT_WARTEN=60
apt_los() {   # wie apt-get, wartet aber vorher, bis kein anderes Programm mehr installiert. Meldungen auch dann, wenn die Ausgabe sonst verschwindet
  if [ "$APT_WARTEN" -gt 5 ] && ! apt_frei; then
    sag 'Gerade installiert oder sucht ein anderes Programm Updates, zum Beispiel dein System selbst. Restwell wartet, bis es fertig ist, höchstens 10 Minuten ...' >&3
    for _ in {1..120}; do if apt_frei; then break; fi; sleep 5; done
    if ! apt_frei; then APT_WARTEN=5; offen "$(txt 'Ein anderes Programm hat die ganze Zeit Updates installiert. Starte das Skript noch einmal, wenn es fertig ist')" >&3; fi      # nicht bei jedem Paket wieder so lange
  fi
  sudo apt-get -o DPkg::Lock::Timeout="$APT_WARTEN" "$@"
}
exec 3>&1

holen() {   # holen PROGRAMM: installieren, falls es fehlt
  command -v "$1" >/dev/null && return 0
  if command -v apt-get >/dev/null; then apt_los update && apt_los install -y "$1"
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
# Kopie von staendewahl.py, damit dieses Skript auch allein läuft. Nicht hier ändern, tests/auswahl.py trägt sie ein
# shellcheck disable=SC2016
AUSWAHL='#!/usr/bin/env python3
"""Welche Sicherungsstände gehören zusammen? Eine Stelle für wiederherstellen.sh und rechner.py.
  staendewahl.py WAHL QUELLE [WEITERE...] < restic snapshots --json
WAHL ist eine Kennung oder leer für den neuesten vollständigen Stand von QUELLE. Ausgabe je Zeile, gelesen von wiederherstellen.sh:
  home KENNUNG ZEIT RECHNER [unvollstaendig] | neuer KENNUNG ZEIT RECHNER | ende SEKUNDEN SEKUNDEN
  WEITERE KENNUNG ZEIT RECHNER ZUGEHÖRIGKEIT halb|ganz ERSATZ ERSATZZEIT halb|ganz
Rückgabe 3: kein vollständiger Stand, 4: Kennung unbekannt oder nicht eindeutig. Eine Kopie steckt in wiederherstellen.sh, damit es allein läuft. Nach Änderungen hier: tests/auswahl.py eintragen. Kein einfaches Anführungszeichen benutzen."""
import datetime
import json
import re
import sys


class KeinStand(Exception):
    """args[0] ist der Rückgabewert, siehe oben"""


def vorbereiten(alle):
    """Zeiten ergänzen und sortieren. t: auf die Sekunde, z: genau, e: Ende, denn "time" ist nur der Anfang, und ein erster Lauf dauert Stunden"""
    for s in alle:
        s["t"] = datetime.datetime.fromisoformat(re.sub(r"\.\d+", "", s["time"]).replace("Z", "+00:00"))      # auch vor Python 3.11
        s["z"] = (s["t"], (re.findall(r"\.(\d+)", s["time"]) or ["0"])[0].ljust(9, "0"))
        von_bis = [datetime.datetime.fromisoformat((s.get("summary") or {}).get(k, "2000-01-01")[:19]) for k in ("backup_start", "backup_end")]
        s["e"] = s["t"] + max(von_bis[1] - von_bis[0], datetime.timedelta())
    alle.sort(key=lambda s: s["z"])
    return alle


class Staende:
    def __init__(self, alle, quelle):
        self.alle, self.quelle = vorbereiten(alle), quelle
        self.gut = {t[13:] for s in alle for t in s.get("tags") or [] if t.startswith("vollstaendig-")}      # Vermerke aus der Cloud

    def von(self, tag):
        return [s for s in self.alle if tag in (s.get("tags") or [])]

    def halb(self, s):
        return "unvollstaendig" in s["tags"] or "unbestaetigt" in s["tags"] and s["id"] not in self.gut or self.quelle + "-teil" in s["tags"]

    def haupt(self, wahl=""):
        """(Stand, neuerer unvollständiger oder None)"""
        von = self.von(self.quelle)
        if wahl:
            treffer = [s for s in von + self.von(self.quelle + "-teil") if s["id"].startswith(wahl)]
        else:
            treffer = [s for s in von if not self.halb(s)][-1:]
            if not treffer:
                raise KeinStand(3)
        if len(treffer) != 1:
            raise KeinStand(4)
        return treffer[0], von[-1] if not wahl and von and von[-1] is not treffer[0] else None

    def dazu(self, s, tag):
        """(Stand, Zugehörigkeit, Ersatz oder None) von tag, passend zum Hauptstand s. None = keiner.
        Was im selben Lauf entstand, trägt seit Testversion 35 dieselbe Kennung ("gleich"). Bei älteren Ständen ist das nicht sicher: Dann steht hier
        "vielleicht", und der Aufrufer sieht nach oder fragt. Etwas sicher Neueres ("neuer") darf er nie von selbst nehmen: Nach einem Trojaner wäre es womöglich
        verschlüsselt."""
        def lauf(x):
            return next((e for e in x.get("excludes") or [] if e.startswith("/restwell-lauf-")), None)
        halb = self.halb
        ende = [x["z"] for x in self.von(self.quelle) if x["hostname"] == s["hostname"] and x["z"] > s["z"]][:1]
        t = [x for x in self.von(tag) if x["hostname"] == s["hostname"]]
        gleich = [x for x in t if lauf(s) and lauf(x) == lauf(s)]
        davor, danach = [x for x in t if x["z"] < s["z"] and x not in gleich], [x for x in t if x["z"] >= s["z"] and x not in gleich]
        davor = [x for x in davor if not halb(x)] or davor
        offen = [x for x in danach if not lauf(s) and not lauf(x) and (not ende or x["z"] < ende[0])]
        if gleich:
            x, art = ([y for y in gleich if not halb(y)] or gleich)[-1], "gleich"
        elif offen:
            x, art = ([y for y in offen if not halb(y)] or offen)[0], "vielleicht"
        elif davor:
            x, art = davor.pop(), "davor"
        elif danach:
            x, art = ([y for y in danach if not halb(y)] or danach)[0], "neuer"
        else:
            return None
        return x, art, davor[-1] if davor else None


def main(wahl, quelle, *dazu):
    a = Staende(json.load(sys.stdin) or [], quelle)
    try:
        s, neuer = a.haupt(wahl)
    except KeinStand as x:
        sys.exit(x.args[0])

    def zeit(x):
        return x["t"].astimezone().strftime("%d.%m.%Y_%H:%M")

    def wie(x):
        return "halb" if a.halb(x) else "ganz"
    print("home", s["id"], zeit(s), s["hostname"], "unvollstaendig" if a.halb(s) else "")
    if neuer:
        print("neuer", neuer["id"][:8], zeit(neuer), neuer["hostname"])
    print("ende", int(s["e"].timestamp()), int(s["t"].timestamp()))
    for tag in dazu:
        if d := a.dazu(s, tag):
            x, art, e = d
            print(tag, x["id"], zeit(x), x["hostname"], art, wie(x), *([e["id"], zeit(e), wie(e)] if e else ["-", "-", "-"]))


if __name__ == "__main__":
    main(*sys.argv[1:])'
gesammelt() {   # gesammelt STAND: Wann die Systemeinstellungen darin wirklich eingesammelt wurden, als Sekunden. Der Stand selbst kann viel jünger sein
  restic ls --json "$1" 2>/dev/null | python3 -Ic 'import datetime, json, re, sys
for z in sys.stdin:
    d = json.loads(z)
    if d.get("type") == "file" and d["path"].endswith("/stand"):
        print(int(datetime.datetime.fromisoformat(re.sub(r"\.\d+", "", d["mtime"]).replace("Z", "+00:00")).timestamp()))' 2>/dev/null
}
dazu_waehlen() {   # dazu_waehlen NAME ZEILE (von AUSWAHL): setzt WAHL auf den Stand, leer = keiner
  local name="$1" was id zeit art halb eid ezeit ehalb wann=""
  read -r was id zeit _ art halb eid ezeit ehalb <<< "$2"
  WAHL="$id"
  if [ "$was" = system ]; then wann="$(gesammelt "$id")"; fi
  if [ "$art" = vielleicht ] && [ -n "$wann" ] && [ "$wann" -le "$HOME_ENDE" ]; then art=gleich; fi      # Der Inhalt ist nicht neuer als das Home
  case "$art" in
    vielleicht)
      sag '%s: Der Stand vom %s entstand nach deinem gewählten Home. Ob er dazugehört, ist bei älteren Sicherungen nicht vermerkt. Er kann also neuere Dateien enthalten.' "$name" "${zeit/_/ }"
      if [ "$eid" != - ]; then sag '  Bei Nein nimmt Restwell den vom %s, von vor dem Home.' "${ezeit/_/ }"; else sag '  Bei Nein wird davon nichts zurückgeholt, einen älteren gibt es nicht.'; fi
      if ! frage "$(txt 'Den vom %s nehmen?' "${zeit/_/ }")"; then WAHL="${eid#-}"; zeit="$ezeit"; halb="$ehalb"; eid=-; art=davor; fi ;;
    neuer)
      sag '%s: Hier gibt es nur einen neueren Stand, vom %s. Er gehört nicht zu deinem gewählten Home. Holst du Dateien nach einem Trojaner zurück, sind sie darin vielleicht schon verschlüsselt.' "$name" "${zeit/_/ }"
      if ! frage "$(txt 'Trotzdem den neueren nehmen? Bei Nein wird davon nichts zurückgeholt.')"; then WAHL=""; fi ;;
  esac
  [ -n "$WAHL" ] || return 0
  if [ "$halb" = halb ] && [ "$ehalb" = ganz ] && [ "$eid" != - ]; then
    sag '%s: Der passende Stand vom %s ist unvollständig. Der letzte vollständige ist älter, vom %s.' "$name" "${zeit/_/ }" "${ezeit/_/ }"
    if frage "$(txt 'Den älteren, vollständigen nehmen?')"; then WAHL="$eid"; zeit="$ezeit"; halb=ganz; art=davor; fi
  fi
  sag '%s: Stand vom %s' "$name" "${zeit/_/ }"
  if [ "$art" = davor ]; then sag '  ACHTUNG: Er stammt von vor dem gewählten Home, aus einer anderen Sicherung. Beides passt vielleicht nicht ganz zusammen.'; fi
  if [ "$halb" = halb ]; then sag '  Dieser Stand ist unvollständig: Der Lauf brach ab, einzelne Dateien ließen sich nicht lesen, oder beim Zurückdrehen von Einstellungen war noch eine Reparatur nötig.'; fi
  if [ "$was" = system ]; then
    if [ "$WAHL" != "$id" ]; then wann="$(gesammelt "$WAHL")"; fi
    # Auch im selben Lauf kann der Inhalt alt sein: Gesichert wird, was sammeln.sh zuletzt zustande brachte
    if [ -n "$wann" ]; then sag '  Eingesammelt wurden die Systemeinstellungen darin am %s.' "$(date -d "@$wann" '+%d.%m.%Y %H:%M')"
    else sag '  ACHTUNG: Wann die Systemeinstellungen darin eingesammelt wurden, ließ sich nicht feststellen. Sie können älter sein als das gewählte Home.'; fi
    if [ -n "$wann" ] && [ $((HOME_ANFANG - wann)) -gt 93600 ]; then      # gesammelt wird jede Nacht
      sag '  ACHTUNG: Das ist deutlich älter als das gewählte Home. Restwell konnte sie damals nicht neu einsammeln. Beides passt vielleicht nicht zusammen.'
    fi
  fi
}
passend="$(python3 -Ic "$AUSWAHL" "$STAND" "$QUELLE" system ausnahmen <<< "$LISTE")"
case $? in
  0) ;;
  3) sag 'Es gibt keinen vollständigen Stand. Bitte neu starten und die Kennung eines Standes aus der Liste eingeben.' >&2; exit 1 ;;
  4) sag 'Diesen Stand gibt es nicht, oder die Kennung ist zu kurz.' >&2; exit 1 ;;
  *) exit 1 ;;
esac
STAND=""; SYSTEM_ID=""; AUSNAHMEN_ID=""; HOME_ENDE=0; HOME_ANFANG=0
mapfile -t zeilen <<< "$passend"
for zeile in "${zeilen[@]}"; do      # nicht von der Eingabe lesen, dort antwortet der Benutzer
  read -r was id zeit rechner zusatz <<< "$zeile"
  case "$was" in
    home) STAND="$id"; sag 'Home:       %s von %s' "${zeit/_/ }" "$rechner"
      [[ "$zusatz" != *unvollstaendig* ]] || sag '  Dieser Stand ist unvollständig: Der Lauf brach ab, einzelne Dateien ließen sich nicht lesen, oder beim Zurückdrehen von Einstellungen war noch eine Reparatur nötig.' ;;
    neuer) sag '  Es gibt einen neueren, aber unvollständigen Stand: %s vom %s. Dafür neu starten und die Kennung eingeben.' "$id" "${zeit/_/ }" ;;
    ende) HOME_ENDE="$id"; HOME_ANFANG="$zeit" ;;
    system) dazu_waehlen "$(txt 'Systemteil')" "$zeile"; SYSTEM_ID="$WAHL" ;;
    ausnahmen) dazu_waehlen "$(txt 'Ausnahmen')" "$zeile"; AUSNAHMEN_ID="$WAHL" ;;
  esac
done      # Stände gewählt

# Jeder Durchlauf bekommt einen eigenen Ordner. Sonst blieben Dateien und .deb-Pakete aus einem anderen Stand liegen und kämen mit.
A="${ARBEIT:-$HOME/wiederherstellung}"; mkdir -p "$A"; chmod 700 "$A"
if [ -n "$(ls -A "$A")" ]; then sag 'In %s liegen noch Dateien von einem früheren Durchlauf. Sie werden nicht benutzt.' "$A"; fi
A="$(mktemp -d "$A/$(date +%F_%H%M)-XXXX")" || { sag 'Der Ordner für das Zurückholen ließ sich nicht anlegen. Ist die Platte voll?' >&2; exit 1; }
home_zurueck() {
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
    if [ -n "$MIT_SUDO" ] && [ "$(cat "$L/uid" 2>/dev/null)" != "$(id -u)" ]; then
      sudo chown -R "$(id -u):$(id -g)" "$HOME" || offen "$(txt 'Nicht alle Dateien im Home gehören dir. Nachholen: sudo chown -R %s %s' "$(id -u):$(id -g)" "$HOME")"
    fi
    kennzeichnen "$HOME"
    if [ -n "$AUSNAHMEN_ID" ]; then
      restic restore "$AUSNAHMEN_ID" --target "${ZIEL_HOME:-/}" --include "$HOME" \
        || offen "$(txt 'Ausnahmen (trotzdem-sichern.txt) prüfen')"
    fi
  fi
}

uebriges() {   # Ordner von anderen Laufwerken und VeraCrypt-Container. Sie kommen in einen neuen Ordner und ersetzen nichts
  local rc
  titel "$(txt 'Ordner von anderen Laufwerken')"
  if [ -z "$NEBEN" ]; then
    offen "$(txt 'Ordner von anderen Laufwerken und VeraCrypt-Container wurden nicht zurückgeholt, falls es in der Sicherung welche gibt. Dafür fehlt neben diesem Skript der Ordner "restwell-sprache". Er liegt auf jeder externen Sicherungsplatte: Kopiere ihn neben das Skript und starte es noch einmal. Oder richte Restwell wieder ein und wähle dort unter „Zurückholen“ den Knopf „Ganzen Rechner zurückholen ...“')"
    return 0
  fi
  sag 'Gibt es in der Sicherung noch mehr, kannst du es jetzt in einen neuen Ordner holen.'
  if ! command -v systemd-run >/dev/null || { rc=0; python3 -I "$NEBEN/rechner.py" frisch "$RESTIC_REPOSITORY" "$STAND" "$QUELLE" || rc=$?; [ "$rc" -ne 0 ] && [ "$rc" -ne 3 ]; }; then
    offen "$(txt 'Ordner von anderen Laufwerken sind nicht oder nicht vollständig zurückgeholt. Starte dieses Skript noch einmal, es fragt am Ende wieder danach')"
  elif [ "$rc" -eq 3 ]; then offen "$(txt 'Ordner von anderen Laufwerken sind zurückgeholt, aber es gibt etwas zu beachten. Was, steht im neuen Ordner in der Datei „Was hier liegt.txt“')"
  fi
}

ohne_system() {   # ohne_system GRUND: Programme und Einstellungen sind nicht zu bekommen. Die eigenen Dateien gibt es trotzdem
  sag '%s Programme und Systemeinstellungen kann Restwell aus diesem Stand deshalb nicht zurückholen, deine Dateien schon.' "$1"
  if ! python3 -Ic 'import json, sys
heim, stand = sys.argv[1:]
sys.exit(not any((p + "/").startswith(heim + "/") or (heim + "/").startswith(p.rstrip("/") + "/") for s in json.load(sys.stdin) if s["id"] == stand for p in s["paths"]))' \
      "$HOME" "$STAND" <<< "$LISTE"; then
    sag 'In diesem Stand liegt aber nichts aus %s. Melde dich mit demselben Benutzernamen an wie auf dem alten Rechner.' "$HOME" >&2; exit 1
  fi
  L="$A/listen"; mkdir -p "$L"
  titel "$(txt 'Nur deine Dateien')"; home_zurueck
  uebriges
  offen "$(txt 'Programme neu installieren und Systemeinstellungen neu vornehmen')"
  fertig
  exit 0
}

titel "$(txt 'Systemteil holen')"
if [ -n "$SYSTEM_ID" ]; then
  auszug=("$SYSTEM_ID")
else   # Archive aus Fassungen vor 17: der Systemteil liegt im Home
  auszug=("$STAND" --include '**/.local/share/sicherung-system')
fi
if ! restic restore "${auszug[@]}" --target "$A/auszug"; then ohne_system "$(txt 'Der Systemteil ließ sich nicht holen.')"; fi
[ -z "$MIT_SUDO" ] || sudo chown -R "$(id -u):$(id -g)" "$A/auszug"
S="$(dirname "$(find "$A/auszug" -name listen.tar | head -n 1)")"
[ -f "$S/listen.tar" ] || ohne_system "$(txt 'Zu diesem Stand gehört kein Systemteil.')"
L="$A/listen"; mkdir -p "$L" "$A/deb"
tar xf "$S/listen.tar" -C "$L" || ohne_system "$(txt 'Die Listen der Programme und Einstellungen lassen sich nicht entpacken. In einem anderen Stand sind sie vielleicht in Ordnung.')"
if [ -e "$S/deb.tar" ] && ! tar xf "$S/deb.tar" -C "$A/deb"; then
  rm -rf "${A:?}/deb"; mkdir "$A/deb"; offen "$(txt 'Die eigenen .deb-Pakete ließen sich nicht entpacken und wurden nicht installiert: %s' "$S/deb.tar")"
fi
sag 'Gesammelt am: %s' "$(cat "$S/stand")"
for f in luecken unstimmig; do      # Nach dem Verlust des Rechners weiß sonst niemand mehr davon
  rest="$(cat "$S/$f" 2>/dev/null)"
  if [ "$f" = luecken ] && [ -n "$rest" ] && [ -s "${L:-}/apt-ohne-quelle" ]; then
    # "Paket NAME": ein Programm aus keiner Paketquelle. Erkannt am Namen aus der Liste, denn das Wort davor steht in der Sprache von damals
    fehlt=(); aelter=()
    while read -r _ p; do
      if compgen -G "${A:-}/deb/${p%%:*}_*.deb" >/dev/null; then aelter+=("$p"); else fehlt+=("$p"); fi
    done < <(awk 'NR == FNR { p[$1]; next } NF == 2 && $1 !~ /\// && $2 in p' "$L/apt-ohne-quelle" "$S/$f")
    rest="$(awk 'NR == FNR { p[$1]; next } !(NF == 2 && $1 !~ /\// && $2 in p)' "$L/apt-ohne-quelle" "$S/$f")"
    if [ ${#fehlt[@]} -gt 0 ]; then offen "$(txt 'Diese Programme gab es in keiner Paketquelle, und sie fehlen in der Sicherung. Lade sie beim Hersteller herunter und installiere sie: %s' "${fehlt[*]}")"; fi
    if [ ${#aelter[@]} -gt 0 ]; then offen "$(txt 'Von diesen Programmen enthält die Sicherung nur eine ältere Fassung. Lade die neue beim Hersteller herunter: %s' "${aelter[*]}")"; fi
  fi
  if [ -n "$rest" ]; then
    case "$f" in
      luecken) sag '⚠️ Das fehlt im Systemteil oder ist nur teilweise da, es ließ sich damals nicht richtig lesen oder aufheben:' ;;
      unstimmig) sag '⚠️ Das änderte sich damals beim Sichern. Der Inhalt passt vielleicht nicht zusammen, prüfe es nach dem Zurückholen:' ;;
    esac
    head -n 20 <<< "$rest" | sed 's/^/  /'
    offen "$(txt 'Diese Daten prüfen, sie waren schon in der Sicherung nicht einwandfrei. Liste: %s' "$S/$f")"
  fi
done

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

ist_da() {
  case "$art" in
    apt-get)      # Eine Zeile je Architektur. Scheitert die Abfrage, gilt es als nicht da und wird höchstens noch einmal installiert
      local s; s="$(dpkg-query -W -f='${Status}\n' "$1" 2>/dev/null)" && [[ $'\n'"$s"$'\n' == *$'\ninstall ok installed\n'* ]] ;;
    pacman) pacman -Qq "$1" >/dev/null 2>&1 ;;
    *) rpm -q "$1" >/dev/null 2>&1 ;;
  esac
}
einspielen() {      # ohne "ja zu allem": Die Paketverwaltung zeigt selbst noch einmal, was sie vorhat
  case "$art" in
    apt-get) apt_los install "$@" ;;
    dnf) sudo dnf install "$@" ;;
    pacman) sudo pacman -S --needed "$@" ;;
    zypper) sudo zypper install "$@" ;;
  esac
}
verfuegbar() {      # Namen aller Pakete aus den Quellen dieses Systems
  case "$art" in
    apt-get) apt-cache dumpavail | sed -n 's/^Package: //p' ;;
    dnf) dnf -q repoquery --available --queryformat '%{name}\n' ;;
    pacman) pacman -Slq ;;
    zypper) zypper --quiet --xmlout search --type package | sed -n 's/.*<solvable [^>]*name="\([^"]*\)".*/\1/p' ;;
  esac | sort -u
}
einzeln_oder_ganz() {      # einzeln_oder_ganz PAKET...
  local p
  if [ $# -eq 0 ] || einspielen "$@"; then return 0; fi
  sag 'Im Ganzen ging es nicht, versuche einzeln ...'
  for p in "$@"; do ist_da "$p" || einspielen "$p" || true; done
}

# --- Umzug auf eine andere Distribution
# Kern, Treiber, Startvorgang, Paketverwaltung, Anmeldung und Bibliotheken bringt das neue System selbst mit. Die vom alten könnten es beschädigen
SYSTEMNAH='^(linux|kernel|grub2?|shim|systemd|dracut|initramfs|mkinitcpio|plymouth|nvidia|cuda|xserver|xorg|mesa|vulkan|firmware|intel|amd64|ubuntu|kubuntu|xubuntu|lubuntu|debian|fedora|arch|archlinux|opensuse|sle|suse|patterns|task|release|cloud|snapd|apt|dpkg|rpm|dnf5?|yum|pacman|zypper|libzypp|gpg-pubkey|base|basesystem|filesystem|glibc|openssh|cryptsetup|lvm2|mdadm|btrfs-progs|xfsprogs|e2fsprogs|efibootmgr|sudo|passwd|shadow|util-linux|selinux|apparmor|network-?manager|netplan|firewalld|ufw|iptables|nftables|sddm|gdm3?|lightdm|plasma|kde|gnome-(shell|session)|pam|polkit)([-_.0-9].*)?$|^lib([^r]|r[^e])|(^|-)(firmware|microcode|ucode|dkms|akmod)(-|$)'

programm_paket() {      # programm_paket STARTDATEI: Paket, das dieses grafische Programm hier mitbringt
  case "$art" in
    apt-get) if command -v appstreamcli >/dev/null; then { appstreamcli get "$1"; appstreamcli get "${1%.desktop}"; } 2>/dev/null | sed -n 's/^Package: //p'; fi ;;
    dnf) dnf -q repoquery --available --whatprovides "application($1)" --queryformat '%{name}\n' 2>/dev/null ;;
    pacman) pacman -Fq "usr/share/applications/$1" 2>/dev/null | sed 's,.*/,,' ;;
    zypper) zypper --quiet --xmlout search --provides --match-exact "application($1)" 2>/dev/null | sed -n 's/.*<solvable [^>]*name="\([^"]*\)".*/\1/p' ;;
  esac | awk '!n || length($0) < n {n = length($0); p = $0} END {if (p) print p}'      # mehrere: das mit dem kürzesten Namen ist meist das eigentliche
}

umzug_pakete() {      # Gleiche Namen und gleiche Programme suchen, zeigen, warnen, erst nach dem OK installieren
  local p s n neu=() rest="$HOME/pakete-manuell.txt"
  sed 's/:.*//' "$liste" | sort -u > "$A/soll"
  grep -iE "$SYSTEMNAH" "$A/soll" > "$A/systemnah"; grep -ivE "$SYSTEMNAH" "$A/soll" > "$A/gesucht"
  sag 'Suche, welche Programme es hier auch gibt. Das kann einige Minuten dauern.'
  case "$art" in
    apt-get) apt_los update ;;
    dnf) sudo dnf makecache ;;
    pacman) sudo pacman -Syu && sudo pacman -Fy ;;      # Arch verträgt keine neuen Pakete auf einem sonst alten System
    zypper) sudo zypper refresh ;;
  esac && verfuegbar > "$A/verfuegbar" && [ -s "$A/verfuegbar" ] \
    || { offen "$(txt 'Es wurden keine Pakete installiert, weil die Paketquellen nicht erreichbar waren. Liste: %s' "$(ablage "$A/soll" "$rest")")"; return 0; }
  comm -12 "$A/gesucht" "$A/verfuegbar" | while read -r p; do printf '%s\t%s\n' "$p" "$p"; done > "$A/treffer"
  inhalt "$L/programme"
  while IFS=$'\t' read -r s p; do      # was unter seinem Namen fehlt: über das Programm suchen
    if grep -qxF -- "$p" "$A/gesucht" && ! grep -qxF -- "$p" "$A/verfuegbar"; then
      n="$(programm_paket "$s" < /dev/null)"; if [ -n "$n" ]; then printf '%s\t%s\n' "$p" "$n"; fi
    fi
  done <<< "$INHALT" >> "$A/treffer"
  mapfile -t neu < <(cut -f2 "$A/treffer" | sort -u | while read -r p; do ist_da "$p" || echo "$p"; done)
  if [ ${#neu[@]} -gt 0 ]; then
    echo; sag 'Hier gibt es davon, noch nicht installiert: %s' "${#neu[@]}"
    printf '%s\n' "${neu[@]}" | paste -sd ' ' | fold -s -w 76 | sed 's/^/  /'
    if [ -n "$(awk -F'\t' '$1 != $2' "$A/treffer")" ]; then
      sag 'Unter anderem Namen gefunden:'; awk -F'\t' '$1 != $2 && !da[$0]++ {print "  " $1 " -> " $2}' "$A/treffer"
    fi
    echo; sag '⚠️ ACHTUNG: Das ist eine andere Distribution als vorher. Ein Paket mit gleichem Namen kann hier etwas anderes enthalten, eine ältere
Fassung sein oder einen Dienst starten. Sieh dir die Liste an. Vor dem Installieren zeigt die Paketverwaltung noch einmal, was sie
ändert. Will sie etwas entfernen, das du brauchst, lehne dort ab.'
    if frage "$(txt 'Diese %s Pakete installieren?' "${#neu[@]}")"; then einzeln_oder_ganz "${neu[@]}"; fi
  else sag 'Es gibt hier nichts davon, was noch fehlt.'; fi
  # Was jetzt noch fehlt, steht in der Liste, getrennt nach Programmen und Systemnahem
  while read -r p; do
    n="$(awk -F'\t' -v p="$p" '$1 == p {print $2; exit}' "$A/treffer")"; ist_da "${n:-$p}" || echo "$p"
  done < "$A/gesucht" > "$A/fehlt"
  { sag '# Nicht installiert. Hier heißen sie anders, es gibt sie nicht, oder du wolltest sie nicht:'; cat "$A/fehlt"
    echo; sag '# Gehören zum alten System, brauchst du hier normalerweise nicht:'; cat "$A/systemnah"; } > "$rest"
  offen "$(txt 'Pakete ansehen, die es hier nicht gibt oder die nicht installiert wurden (%s). Liste: %s' "$(wc -l < "$A/fehlt")" "$rest")"
}

andere_pakete() {   # dnf, pacman, zypper: installieren, was die Quellen hergeben. Den Rest nennt die Liste am Ende
  local pk=() p
  # Zusätzliche Paketquellen, vorhandene Dateien bleiben. pacman.conf wird nicht ersetzt, sie gilt für das ganze System.
  # Unbekannte Schlüssel zeigt die Paketverwaltung selbst an und fragt nach.
  sudo tar xpf "$S/dateien.tar" -C "${W:-/}" --skip-old-files --wildcards \
    'etc/yum.repos.d/*' 'etc/pki/rpm-gpg/*' 'etc/zypp/repos.d/*' 2>/dev/null
  grep -vE '^(kernel|gpg-pubkey)(-|$)' "$liste" | sort -u > "$A/soll"
  if [ "$art" = pacman ]; then      # Arch verträgt keine neuen Pakete auf einem sonst alten System, deshalb alles zusammen
    if ! sudo pacman -Syu; then
      offen "$(txt 'Es wurden keine Pakete installiert, weil die Aktualisierung des Systems nicht geklappt hat. Zuerst: sudo pacman -Syu, danach die Pakete aus %s installieren' "$(ablage "$A/soll" "$HOME/pakete-manuell.txt")")"
      return 0
    fi
  elif [ "$art" = zypper ]; then sudo zypper refresh; fi
  verfuegbar > "$A/verfuegbar"
  mapfile -t pk < <(comm -12 "$A/soll" "$A/verfuegbar" | while read -r p; do ist_da "$p" || echo "$p"; done)
  einzeln_oder_ganz "${pk[@]}"
  inhalt "$L/pakete-fremd"
  while read -r p; do
    [ -z "$p" ] || ist_da "$p" || offen "$(txt 'Paket nicht verfügbar: %s' "$p")"
  done < <(cat "$A/soll"; printf '%s\n' "$INHALT")
}

if [ -z "$gleich" ] && [ -n "$art" ] && [ -s "$liste" ]; then
  if frage "$(txt 'Auf dem alten System lief eine andere Distribution. Nachsehen, welche der %s Pakete es hier auch gibt? Installiert wird noch nichts.' "$(wc -l < "$liste")")"; then umzug_pakete
  else offen "$(txt 'Pakete selbst installieren, Liste: %s' "$(ablage "$liste" "$HOME/pakete-manuell.txt")")"; fi
elif [ -z "$gleich" ] || [ -z "$art" ] || { [ "$art" = apt-get ] && [ ! -e "$L/apt-manuell" ]; }; then
  sag 'Hier läuft eine andere Distribution als auf dem alten System. Die Pakete heißen dort oft anders, deshalb installiert Restwell sie nicht.'
  if [ -e "$liste" ]; then
    offen "$(txt 'Pakete selbst installieren, Liste: %s' "$(ablage "$liste" "$HOME/pakete-manuell.txt")")"
  fi
elif [ "$art" != apt-get ]; then
  if frage "$(txt 'Paketquellen übernehmen und %s Pakete installieren?' "$(wc -l < "$liste")")"; then andere_pakete; fi
elif frage "$(txt 'Paketquellen übernehmen und %s Pakete installieren?' "$(wc -l < "$L/apt-manuell")")"; then
  sudo tar xpf "$S/dateien.tar" -C "${W:-/}" --keep-newer-files --keep-directory-symlink --wildcards \
    'etc/apt/sources.list.d/*' 'etc/apt/keyrings/*' 'etc/apt/preferences.d/*' 'etc/apt/trusted.gpg.d/*' \
    'usr/share/keyrings/*' 2>/dev/null
  apt_los update || offen "$(txt 'apt update meldete Fehler, Paketquellen prüfen')"
  apt-cache pkgnames | sort > "$A/verfuegbar"
  grep -vE '^linux-(image|headers|modules|tools)-[0-9]' "$L/apt-manuell" | sed 's/:.*//' | sort -u > "$A/soll"
  comm -12 "$A/soll" "$A/verfuegbar" > "$A/installieren"
  comm -23 "$A/soll" "$A/verfuegbar" > "$A/fehlt"
  mapfile -t pk < "$A/installieren"
  if ! apt_los install -y "${pk[@]}"; then
    sag 'Im Ganzen ging es nicht, versuche einzeln ...'
    for p in "${pk[@]}"; do apt_los install -y "$p" >/dev/null 2>&1 || offen "$(txt 'Paket nicht installiert: %s' "$p")"; done
  fi
  shopt -s nullglob; debs=("$A"/deb/*.deb); shopt -u nullglob
  if [ ${#debs[@]} -gt 0 ]; then
    apt_los install -y "${debs[@]}" || offen "$(txt 'Eigene .deb-Pakete prüfen: %s/deb' "$A")"
  fi
  while read -r p; do
    dpkg -s "$p" >/dev/null 2>&1 || offen "$(txt 'Paket nicht verfügbar: %s' "$p")"
  done < "$A/fehlt"
fi

# --- 2 Snap und Flatpak ------------------------------------------------------
titel "$(txt '2/6 Snap und Flatpak')"
if frage "$(txt 'Snap- und Flatpak-Programme installieren?')"; then
  if [ -s "$L/snap" ] && command -v snap >/dev/null; then
    inhalt "$L/snap"
    while IFS=$'\t' read -r name kanal notiz; do
      [ -n "$name" ] || continue
      snap list "$name" >/dev/null 2>&1 && continue
      opt=(); [[ "$notiz" == *classic* ]] && opt=(--classic)
      sudo snap install "$name" --channel="${kanal//…/}" "${opt[@]}" </dev/null \
        || sudo snap install "$name" "${opt[@]}" </dev/null || offen "$(txt 'Snap: %s' "$name")"
    done <<< "$INHALT"
  elif [ -s "$L/snap" ]; then
    offen "$(txt '%s ist nicht installiert. Programme dafür stehen in %s' snap "$(ablage "$L/snap" "$HOME/snap-programme.txt")")"
  fi
  if command -v flatpak >/dev/null; then
    inhalt "$L/flatpak-quellen"
    while IFS=$'\t' read -r name url; do
      [ -n "$name" ] && sudo flatpak remote-add --system --if-not-exists "$name" \
        "$([ "$name" = flathub ] && echo https://dl.flathub.org/repo/flathub.flatpakrepo || echo "$url")" </dev/null
    done <<< "$INHALT"
    inhalt "$L/flatpak-system"
    while IFS=$'\t' read -r quelle app; do
      [ -n "$app" ] && { sudo flatpak install -y --system "$quelle" "$app" </dev/null || offen "$(txt 'Flatpak: %s' "$app")"; }
    done <<< "$INHALT"
    # Flatpaks des Benutzers liegen samt Programm im Home und kommen mit Schritt 5.
  elif [ -s "$L/flatpak-system" ]; then
    offen "$(txt '%s ist nicht installiert. Programme dafür stehen in %s' flatpak "$(ablage "$L/flatpak-system" "$HOME/flatpak-programme.txt")")"
  fi
fi

# --- 3 Systemeinstellungen ---------------------------------------------------
titel "$(txt '3/6 Systemeinstellungen')"
sag 'Übernommen werden: VPN- und Netzprofile, udev, sudo-Regeln, Drucker, eigene Dienste,'
sag 'Anmeldebildschirm, Kernel- und Echtzeitgrenzen, /usr/local, /opt und /srv.'
if [ -z "$gleich" ]; then sag '⚠️ ACHTUNG: Sie stammen von einer anderen Distribution. Eigene Dienste, Drucker und sudo-Regeln passen hier oft nicht. Sicherer ist
Nein. Einzelnes kannst du danach von Hand aus %s holen.' "$S/dateien.tar"; fi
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
  # tar meldet auch dann einen Fehler, wenn es zu einem Muster nichts gibt. Deshalb nur nach dem fragen, was da ist
  muster=()
  # shellcheck disable=SC2024
  sudo tar tf "$S/dateien.tar" > "$A/inhalt.liste" 2>/dev/null || offen "$(txt 'Die Sammlung der Systemeinstellungen ist beschädigt. Vielleicht fehlen Dateien aus /usr/local, /opt und /srv')"
  for p in usr/local opt srv usr/share/sddm/themes var/spool/cron; do if grep -q "^$p/." "$A/inhalt.liste"; then muster+=("$p/*"); fi; done
  if [ ${#muster[@]} -gt 0 ] && ! sudo tar xpf "$S/dateien.tar" -C "${W:-/}" --keep-newer-files --keep-directory-symlink --acls --xattrs --wildcards "${muster[@]}" 2> "$A/tar.log"; then
    offen "$(txt 'Nicht alle eigenen Programme und Dateien aus /usr/local, /opt und /srv kamen zurück, oft weil der Platz nicht reicht. Schaffe Platz und starte dieses Skript noch einmal. Einzelheiten: %s' "$A/tar.log")"
  fi
  # fstab: nur eigene Laufwerke unter /mnt ergänzen, das neue System nicht anfassen
  altes() {   # altes DATEI: setzt INHALT aus dem alten /etc. Was laut Sammlung da war, muss sich auch lesen lassen
    INHALT=""; grep -qxF "etc/$1" "$A/inhalt.liste" || return 0
    if ! INHALT="$(sudo cat "$T/$1")"; then INHALT=""; offen "$(txt 'Diese Datei ließ sich nicht lesen. Was darin steht, wurde nicht zurückgeholt: %s' "/etc/$1")"; fi
  }
  altes fstab
  while read -r zeile; do
    ort="$(awk '{print $2}' <<< "$zeile")"
    grep -qE "^[^#]*[[:space:]]${ort}[[:space:]]" "$W/etc/fstab" && continue
    # Endet die Datei ohne Zeilenende, hinge die neue Zeile sonst an der letzten. Nachgesehen wird, ob sie wirklich dasteht
    if sudo mkdir -p "$W$ort" && { [ -z "$(tail -c 1 "$W/etc/fstab")" ] || echo; printf '%s\n' "$zeile"; } | sudo tee -a "$W/etc/fstab" >/dev/null && grep -qxF -- "$zeile" "$W/etc/fstab"; then
      sag '  fstab ergänzt: %s' "$ort"
    else offen "$(txt 'Das Laufwerk %s ist nicht in /etc/fstab eingetragen und wird beim Start nicht eingehängt. Die Zeile dafür steht in %s' "$ort" "${T#"$W"}/fstab")"; fi
  done < <(awk '!/^[[:space:]]*#/ && $2 ~ /^\/mnt\//' <<< "$INHALT")
  # Leere Einhängepunkte für die Laufwerke, die beim Anmelden geöffnet werden
  altes sicherung/laufwerke
  while IFS='|' read -r _ ort _; do
    [[ "$ort" != /mnt/* ]] || sudo mkdir -p "$W$ort" || offen "$(txt 'Der Ordner %s für ein Laufwerk fehlt: sudo mkdir -p %s' "$ort" "$ort")"
  done <<< "$INHALT"
  inhalt "$L/gruppen"
  if [ -z "$INHALT" ]; then offen "$(txt 'Deine Gruppen prüfen. Welche es waren, steht nicht in der Sicherung')"; fi
  while read -r g; do
    [ -n "$g" ] || continue
    getent group "$g" >/dev/null || { [ "$g" = "$(id -un)" ] || offen "$(txt 'Gruppe fehlt: %s' "$g")"; continue; }
    sudo usermod -aG "$g" "$(id -un)" || offen "$(txt 'Du bist nicht in der Gruppe %s: sudo usermod -aG %s %s' "$g" "$g" "$(id -un)")"
  done <<< "$INHALT"
  if command -v update-grub >/dev/null; then grub='sudo update-grub'
  elif [ -d /boot/grub2 ]; then grub='sudo grub2-mkconfig -o /boot/grub2/grub.cfg'
  else grub='sudo grub-mkconfig -o /boot/grub/grub.cfg'; fi
  offen "$(txt 'Kernel-Parameter in /etc/default/grub eintragen, dann %s. Bisher: %s' "$grub" "$(sudo grep -hs '^GRUB_CMDLINE_LINUX' "$T/default/grub" "$T"/default/grub.d/*.cfg | tr '\n' ' ')")"
  offen "$(txt 'Bei Bedarf vergleichen: %s' "${T#"$W"}/crypttab")"
  kennzeichnen "$W/etc" "$W/usr/local" "$W/opt" "$W/srv"
  # Nur damit es schon vor dem Neustart gilt, der am Ende ohnehin verlangt wird
  sudo systemctl daemon-reload
  sudo udevadm control --reload 2>/dev/null
fi

# --- 4 Docker ----------------------------------------------------------------
titel "$(txt '4/6 Docker-Daten')"
docker_ort() { sudo docker info --format '{{.DockerRootDir}}' 2>/dev/null | grep '^/'; }
if [ ! -f "$S/docker-volumes.tar" ]; then sag 'In dieser Sicherung sind keine Docker-Daten.'
elif ! command -v docker >/dev/null || [[ "$(docker --version 2>/dev/null)" == *podman* ]]; then
  sag 'Docker ist hier nicht installiert.'
  offen "$(txt 'Docker-Daten: Docker installieren und dieses Skript noch einmal starten. Sie liegen auch in %s' "$S/docker-volumes.tar")"
else
  if [ -s "$S/docker-stand" ]; then
    z="$(cat "$S/docker-stand")"; if [[ "$z" == *\? ]]; then z="$(txt '%s oder von früher' "${z%\?}")"; fi
    sag 'Die Docker-Daten sind vom %s.' "$z"
  fi
  if frage "$(txt 'Docker-Volumes zurückspielen?')"; then
    # Ohne Antwort ist unbekannt, wohin. Nach einer frischen Installation läuft Docker oft noch nicht
    if ! wo="$(docker_ort)"; then sudo systemctl start docker.service; wo="$(docker_ort)" || wo=""; fi
    if [ -z "$wo" ]; then
      offen "$(txt 'Docker antwortet nicht, seine Daten wurden nicht zurückgeholt. Docker starten (sudo systemctl start docker) und dieses Skript noch einmal starten. Sie liegen auch in %s' "$S/docker-volumes.tar")"
    # Mit der Einstellung live-restore laufen Programme weiter, auch wenn der Dienst steht. Deshalb darf vorher keines laufen
    elif ! z="$(sudo docker ps -q)" || [ -n "$z" ]; then
      offen "$(txt 'In Docker laufen noch Programme, deshalb wurden die Docker-Daten nicht zurückgeholt. Beende sie (docker ps zeigt sie, docker stop NAME beendet eines) und starte dieses Skript noch einmal. Die Daten liegen auch in %s' "$S/docker-volumes.tar")"
    elif ! sudo systemctl stop docker.socket docker.service || sudo systemctl is-active --quiet docker.service; then
      offen "$(txt 'Docker ließ sich nicht anhalten, deshalb wurden seine Daten nicht zurückgeholt. Starte den Rechner neu und danach dieses Skript noch einmal. Die Daten liegen auch in %s' "$S/docker-volumes.tar")"
      sudo systemctl start docker.service || offen "$(txt 'Docker ließ sich nicht wieder starten: sudo systemctl start docker')"
    else
      wo="$wo/volumes"
      sudo mkdir -p "$wo"
      sudo tar xpf "$S/docker-volumes.tar" -C "$wo" --acls --xattrs --skip-old-files --exclude=./metadata.db \
        || offen "$(txt 'Docker-Volumes prüfen')"
      sudo systemctl start docker.service || offen "$(txt 'Docker ließ sich nicht wieder starten: sudo systemctl start docker')"
      if [ -s "$L/docker-container.json" ]; then
        offen "$(txt 'Docker-Container neu anlegen. Die alten Startdaten stehen in %s' "$(ablage "$L/docker-container.json" "$HOME/docker-container-alt.json")")"
      else offen "$(txt 'Docker-Container neu anlegen. Die alten Startdaten sind nicht in der Sicherung')"; fi
    fi
  fi
fi

# --- 5 Home ------------------------------------------------------------------
titel "$(txt '5/6 Home')"
home_zurueck

# --- Weitere Benutzer: Konto anlegen, wenn es fehlt, und das Home zurückholen
benutzer_zurueck() {      # benutzer_zurueck NAME QUELLE HOME NUMMER SHELL VOLLER_NAME
  local name="$1" quelle="$2" heim="$3" nr="$4" schale="$5" voll="$6" stand="" zeile ziel opt=()
  if ! [[ "$name" =~ ^[A-Za-z_][A-Za-z0-9_.-]{0,31}$ && "$nr" =~ ^[0-9]{4,}$ && "$heim" == /*/* ]] || [ "$name" = "$(id -un)" ]; then return 0; fi
  if [ "$QUELLE" = cloud ]; then stand="$STAND"
  else      # passend zum gewählten Stand, wie beim Systemteil
    zeile="$(python3 -Ic "$AUSWAHL" "$STAND" "$QUELLE" "$quelle" <<< "$LISTE" | grep "^$quelle " | tail -n 1)"
    if [ -n "$zeile" ]; then dazu_waehlen "$name" "$zeile"; stand="$WAHL"; fi
  fi
  if [ -z "$stand" ]; then offen "$(txt 'Von %s wurde nichts zurückgeholt, es gibt keinen passenden Stand' "$name")"; return 0; fi
  if getent passwd "$name" >/dev/null; then
    if [ "$(id -u "$name")" -lt 1000 ]; then offen "$(txt '%s ist hier ein Systemkonto, nichts zurückgeholt' "$name")"; return 0; fi
    frage "$(txt 'Das Home von %s zurückholen? Gleichnamige Dateien dort werden ersetzt.' "$name")" || return 0
  else
    frage "$(txt 'Den Benutzer %s anlegen und sein Home zurückholen?' "$name${voll:+ ($voll)}")" || return 0
    if ! getent passwd "$nr" >/dev/null; then opt=(-u "$nr"); fi
    [ -x "$schale" ] || schale=/bin/bash
    if ! sudo useradd -m -s "$schale" -c "$voll" "${opt[@]}" -- "$name"; then offen "$(txt 'Benutzer %s ließ sich nicht anlegen' "$name")"; return 0; fi
    sag 'Bitte ein neues Passwort für %s vergeben:' "$name"
    sudo passwd "$name" || offen "$(txt 'Passwort vergeben: sudo passwd %s' "$name")"
    offen "$(txt '%s hat keine besonderen Rechte, auch keine Verwaltungsrechte. Bei Bedarf in den Systemeinstellungen vergeben' "$name")"
  fi
  ziel="$(getent passwd "$name" | cut -d: -f6)"
  if ! sudo test -d "$ziel"; then offen "$(txt 'Das Home von %s fehlt: %s' "$name" "$ziel")"; return 0; fi
  # Geschrieben wird als dieser Benutzer, nie als root. Sonst könnte ein Verweis in seinem Home root woandershin schreiben lassen
  opt=(--strip-components="$(tr -cd / <<< "$heim" | wc -c)")
  if restic dump --archive tar "$stand" "$heim" | sudo -u "$name" -- tar -x -p --acls --xattrs -C "$ziel" --no-same-owner --delay-directory-restore "${opt[@]}"; then
    sag 'Fertig: %s' "$ziel"
    sag '  Hatte dort eine Datei mehrere Namen (Hardlinks), ist daraus jetzt je Name eine eigene Datei geworden. Der Inhalt ist gleich. Änderst du aber eine davon, ändern sich die anderen nicht mehr mit. Programme, die das brauchen, verhalten sich dann anders.'
  else offen "$(txt 'Beim Zurückholen des Homes von %s gab es Fehler' "$name")"; fi
  kennzeichnen "$ziel"
}
if [ -s "$L/weitere-benutzer" ]; then
  titel "$(txt 'Weitere Benutzer')"; inhalt "$L/weitere-benutzer"
  while IFS=$'\t' read -r -u 8 b_name _ b_quelle b_heim b_nr b_schale b_voll; do
    [ -n "$b_name" ] || continue
    benutzer_zurueck "$b_name" "$b_quelle" "$b_heim" "$b_nr" "$b_schale" "$b_voll"
  done 8<<< "$INHALT"
fi

# --- 6 Abschluss -------------------------------------------------------------
uebriges
offen "$(txt 'Restwell neu einrichten: bash /usr/local/lib/sicherung/paket/install.sh')"
titel "$(txt '6/6 Dienste')"
if frage "$(txt 'Eigene Systemdienste wieder einschalten?')"; then
  # Auf jedem System sind welche eingeschaltet. Eine leere Liste heißt also, dass die Abfrage damals scheiterte
  inhalt "$L/dienste-aktiv"
  if [ -z "$INHALT" ]; then offen "$(txt 'Eigene Systemdienste selbst einschalten. Welche es waren, steht nicht in der Sicherung')"; fi
  while read -r d; do
    [ -n "$d" ] && [ -f "$W/etc/systemd/system/$d" ] && { sudo systemctl enable "$d" || offen "$(txt 'Dienst: %s' "$d")"; }
  done <<< "$INHALT"
fi
if [ -s "$L/zu-gross-oder-modell" ]; then cut -f 2- "$L/zu-gross-oder-modell" | sed 's,^,/,' > "$A/nicht-gesichert.txt"
  offen "$(txt 'Diese Dateien waren zu groß für die Sicherung oder Modelle und fehlen deshalb, Liste: %s' "$(ablage "$A/nicht-gesichert.txt" "$HOME/nicht-gesichert.txt")")"; fi
if [ -s "$L/modelle-neu-laden" ]; then offen "$(txt 'Modelle neu laden, Liste: %s' "$(ablage "$L/modelle-neu-laden" "$HOME/modelle-neu-laden.txt")")"; fi
if [ -s "$L/python-umgebungen" ]; then
  offen "$(txt 'Python-Umgebungen (.venv) neu anlegen, Paketlisten: %s' "$(ablage "$L/python-umgebungen" "$HOME/python-umgebungen.txt")")"; fi
fertig
sag 'Wenn alles läuft, kann %s gelöscht werden (enthält VPN-Schlüssel).' "${A%/*}"
