#!/bin/bash -p
# Entfernt Restwell. Root-Teil, gestartet von verwalten.sh. Aufruf: deinstallieren.sh behalten|alles
#   behalten   Einstellungen, Passwort und Zustand bleiben. Eine neue Installation macht dort weiter
#   alles      auch das löschen. Verlangt vorher das restic-Passwort (stdin): Wer es nicht hat, verlöre damit seine Archive
# ARCHIVE WERDEN NIE GELÖSCHT, auch nicht das auf der Systemplatte (/var/lib/sicherung/archiv).
# Installierte Pakete (restic, rclone, PyQt6 ...) bleiben, andere Programme könnten sie brauchen.
# Gelöscht wird nur mit ausgeschriebenen Pfaden: Eine leere Variable darf hier nie etwas anderes treffen.
set -uo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C.UTF-8
HELFER=/usr/local/sbin/sicherung-helfer
# shellcheck source=texte.sh
source /usr/local/lib/sicherung/texte.sh
[ "$(id -u)" -eq 0 ] || { sag 'nur als root' >&2; exit 1; }
# Namentlich, nicht mit Platzhalter: Andere Dienste, die auch mit "sicherung-" anfangen, gehen uns nichts an
ZEITGEBER=(sicherung-{taeglich,cloud,bericht,system,cloud-takt}.timer)
DIENSTE=(sicherung-{taeglich,cloud,vorab,extern@,bericht,status,status-cloud,system,aufgewacht,cloud-takt}.service
  datensicherung-zurueckdrehen.service datensicherung-abschliessen.service datensicherung-telegram.service datensicherung-auftrag@.path datensicherung-auftrag@.service)
EMPFANG=(datensicherung-telegram.service datensicherung-auftrag@{taeglich,bericht,cloud}.path)

laeuft_etwas() {
  local l; l="$(systemctl list-units --plain --no-legend --state=active,activating,deactivating 'sicherung-*.service')" || { txt 'nicht feststellbar'; return; }
  printf '%s\n' "$l" | awk '{print $1}' | grep -xE 'sicherung-(taeglich|cloud|vorab|extern@.*|bericht|status|status-cloud|system|abfrage|sitzung|staende)\.service'
}

abbruch() {   # noch ist nichts entfernt: Zeitgeber wieder einschalten
  local z
  for z in "${AN[@]}"; do systemctl start "$z" 2>/dev/null; done
  sag '%s. Es wurde nichts entfernt.' "$1" >&2
  exit 1
}

rest() { sag 'Nicht ganz entfernt: %s' "$1" >&2; REST=1; }

main() {      # als Funktion ganz im Speicher, denn das Skript löscht sich unterwegs selbst
  local art="${1:-}" geheim="" soll="" z was rc archiv="" ablage=/etc/sicherung-ablage
  AN=(); REST=""
  [[ "$art" =~ ^(behalten|alles)$ ]] || { echo "deinstallieren.sh behalten|alles" >&2; exit 2; }

  # --- Prüfen, solange noch alles da ist ---
  if [ "$art" = alles ] && [ -s /etc/sicherung/passwort ]; then
    IFS= read -r geheim || true
    IFS= read -r soll < /etc/sicherung/passwort || true
    [ "$geheim" = "$soll" ] || abbruch "$(txt 'Das restic-Passwort stimmt nicht')"
    unset geheim soll
  fi
  if [ -d "$ablage" ]; then      # Die Sperre gilt bis zum Ende: Holen, Austauschen und Löschen dürfen sich damit nicht überschneiden
    exec 8>> "$ablage/sperre"
    flock -n 8 || abbruch "$(txt 'Es läuft schon ein anderer Auftrag zum Zurückdrehen. Bitte warte, bis er fertig ist.')"
  fi
  if [ -e "$ablage/reparatur" ]; then
    abbruch "$(txt 'Beim Austausch von Einstellungen ging etwas schief, und die Reparatur steht noch aus. Klicke zuerst unter „Zurückholen“ auf „Reparieren“ (im Terminal: sicherung.sh zurueckdrehen-reparieren) und starte neu')"
  fi
  if [ -e "$ablage/wartet" ]; then
    if grep -q '"versuche": 0' "$ablage/wartet"; then abbruch "$(txt 'Für den nächsten Neustart ist noch ein Austausch von Einstellungen vorgemerkt. Du kannst ihn unter „Zurückholen“ mit „Verwerfen“ abbestellen (im Terminal: sicherung.sh zurueckdrehen-verwerfen) oder neu starten und ihn ausführen lassen')"; fi
    abbruch "$(txt 'Ein Austausch von Einstellungen ist noch nicht fertig. Bitte neu starten, damit Restwell ihn abschließt')"
  fi
  if [ -e "$ablage/gescheitert" ]; then
    abbruch "$(txt 'Ein Austausch von Einstellungen hat nicht geklappt und wartet noch auf deine Entscheidung. Klicke zuerst unter „Zurückholen“ auf „Verwerfen“ (im Terminal: sicherung.sh zurueckdrehen-verwerfen). Was dabei aufgehoben wurde, bleibt in der Ablage')"
  fi
  for z in "${ZEITGEBER[@]}"; do      # 3: aus, 4: gibt es nicht. Alles andere zählt als an, sonst bliebe er nach einem Abbruch aus
    rc=0; systemctl is-active --quiet "$z" || rc=$?; case "$rc" in 3|4) ;; *) AN+=("$z") ;; esac
  done
  systemctl stop "${ZEITGEBER[@]}" 2>/dev/null
  for _ in {1..20}; do [[ "$(laeuft_etwas)" == *sicherung-status* ]] || break; sleep 1; done      # dauert nur Sekunden
  # Erst die Sperre für sich allein, dann nachsehen: So beginnt auch danach kein Auftrag und kein Update mehr. verwalten.sh hat sie schon geöffnet
  { true >&6; } 2>/dev/null || exec 6>> /run/restwell-umschalten
  flock -w 20 6 || abbruch "$(txt 'Es läuft noch ein Auftrag der Sicherung (%s)' "$(laeuft_etwas | paste -sd ' ')")"
  export RESTWELL_UMSCHALTEN=gehalten      # für helfer.sh
  was="$(laeuft_etwas)"
  [ -z "$was" ] || abbruch "$(txt 'Es läuft noch ein Auftrag der Sicherung (%s)' "${was//$'\n'/, }")"
  env -u SUDO_UID "$HELFER" abgeben an || abbruch "$(txt 'Die externe Platte wird noch benutzt')"
  env -u SUDO_UID "$HELFER" intern-loesen || abbruch "$(txt 'Das Archiv auf der internen Platte wird noch benutzt')"
  # Hier darf nichts mehr eingehängt sein, sonst träfe das Aufräumen unten ein Archiv
  rc=0; grep -qE ' /run/sicherung(-staende)?[/ ]' /proc/mounts || rc=$?
  if [ "$rc" != 1 ]; then abbruch "$(txt 'Unter %s ist noch etwas eingehängt' /run/sicherung)"; fi

  # --- Ab hier wird entfernt. Klappt ein Schritt nicht, geht es trotzdem weiter ---
  sag 'Entferne Dienste und Zeitplan ...'
  systemctl disable --quiet --now "${ZEITGEBER[@]}" "${EMPFANG[@]}" sicherung-aufgewacht.service datensicherung-{zurueckdrehen,abschliessen}.service 2>/dev/null
  for z in "${ZEITGEBER[@]}" "${DIENSTE[@]}"; do rm -f "/etc/systemd/system/${z:?}" "/etc/systemd/system/${z:?}.neu" || rest "$z"; done
  for z in "${ZEITGEBER[@]}"; do rm -f "/var/lib/systemd/timers/stamp-${z:?}"; done
  systemctl daemon-reload; systemctl reset-failed "${DIENSTE[@]}" 2>/dev/null
  rm -f /etc/sudoers.d/sicherung || rest /etc/sudoers.d/sicherung
  if command -v semodule >/dev/null && [[ "$(semodule -l 2>/dev/null)" == *restwell* ]]; then semodule -r restwell || rest "SELinux: restwell"; fi
  rm -rf --one-file-system /run/sicherung /run/datensicherung-bot; rmdir /mnt/sicherung-staende /run/sicherung-staende 2>/dev/null

  sag 'Entferne gesammelte Daten ...'
  rm -rf --one-file-system /var/lib/sicherung-system || rest /var/lib/sicherung-system      # Kopie, die auch in den Archiven steckt
  rmdir /var/lib/sicherung/archiv/restic-archiv /var/lib/sicherung/archiv 2>/dev/null      # rmdir: nur wenn leer
  if [ -e /var/lib/sicherung/archiv ]; then archiv=/var/lib/sicherung/archiv; fi
  if [ "$art" = behalten ]; then rm -rf --one-file-system /var/lib/sicherung/cache /var/lib/sicherung/probe
  else
    # Die Nummer des gelöschten Benutzers könnte später ein fremder Dienst bekommen
    if [ -n "$archiv" ]; then chown -hR root:root "$archiv" || rest "$archiv"; fi
    rm -rf --one-file-system /var/lib/sicherung/{status,cache,probe,rclone,anzeige} || rest /var/lib/sicherung
    if [ -z "$archiv" ]; then rmdir /var/lib/sicherung || rest /var/lib/sicherung; fi
    if [ -n "$(find /etc/sicherung/zurueck -mindepth 1 -maxdepth 1 -type d 2>/dev/null)" ]; then      # Beiseitegelegtes aus der Zeit vor Testversion 33
      find /etc/sicherung -xdev -mindepth 1 -maxdepth 1 ! -name zurueck -exec rm -rf --one-file-system {} + || rest /etc/sicherung
    else rm -rf --one-file-system /etc/sicherung || rest /etc/sicherung; fi
    userdel sicherung || rest "sicherung"
  fi
  if getent passwd sicherung-bot >/dev/null; then userdel sicherung-bot || rest "sicherung-bot"; fi

  sag 'Entferne Programme ...'
  rm -f /usr/local/share/applications/sicherung.desktop /usr/local/bin/sicherung-oberflaeche /usr/local/bin/sicherung.sh \
    /usr/local/sbin/sicherung-verwalten /usr/local/sbin/sicherung-helfer || rest /usr/local
  rm -rf --one-file-system /usr/local/lib/sicherung.neu /usr/local/lib/sicherung.alt /usr/local/lib/sicherung.bisher-*
  rm -rf --one-file-system /usr/local/lib/sicherung || rest /usr/local/lib/sicherung
  if [ -n "$archiv" ]; then sag 'Das Archiv auf der Systemplatte bleibt: %s (nur mit sudo lesbar)' "$archiv"; fi
  if [ -d /etc/sicherung/zurueck ]; then sag 'Früher beiseitegelegte WLAN-, VPN- und Druckereinstellungen bleiben in %s.' /etc/sicherung/zurueck; fi
  if grep -qs '"id"' "$ablage/schritte.json"; then
    sag 'Du hast mit Restwell Einstellungen zurückgedreht. Was vorher galt, bleibt aufgehoben, auch mögliche WLAN- und VPN-Passwörter: in %s und in deinem Home unter %s. Beides ist nur mit sudo lesbar. Brauchst du es nicht mehr, kannst du diese Ordner löschen.' \
      "$ablage" .local/state/sicherung/ablage
  else rm -rf --one-file-system "$ablage" || rest "$ablage"; fi
  [ -z "$REST" ]
}
main "$@"; exit
