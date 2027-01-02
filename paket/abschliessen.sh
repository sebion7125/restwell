#!/bin/bash -p
# Bringt ein Update zu Ende, das mitten im Umschalten unterbrochen wurde, zum Beispiel durch einen Stromausfall. Läuft als root.
# einrichten.sh legt zuerst alles fertig daneben und tauscht dann den ganzen Programmordner in einem Schritt. Von da an gilt die neue Fassung. Was außerhalb dieses Ordners
# liegt (Dienste, Startbefehle), steht als DATEI.neu bereit und in der Liste „unfertig“. Hier wird es nur noch umbenannt, das braucht keinen freien Platz und darf beliebig oft
# wiederholt werden. Solange die Liste da ist, sichert, sammelt und verwaltet Restwell nichts.
# Gestartet von einrichten.sh, vor jedem Dienst und jedem Verwaltungsauftrag und beim Hochfahren.
#   abschliessen.sh          Rückgabe 0: nichts mehr offen
#   abschliessen.sh reste    nur Ordner früherer Fassungen löschen, die niemand mehr benutzt
#   abschliessen.sh start    beim Hochfahren: auch den Zeitplan nachholen, falls er nicht fertig wurde
set -uo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C.UTF-8
LIB=/usr/local/lib/sicherung
reste() {   # Programmordner der vorigen Fassung. Arbeitet noch ein Upload damit, hält dienst.sh den Ordner gesperrt, und er bleibt bis zum nächsten Update oder Neustart
  local o; rm -rf --one-file-system "$LIB.neu"
  [ -e "$LIB" ] || return 0      # Dann ist einer davon vielleicht der einzige
  for o in "$LIB.alt" "$LIB".bisher-*; do if [ -d "$o" ]; then flock -n "$o" rm -rf --one-file-system "$o" || true; fi; done
}
if [ "${1:-}" = reste ]; then reste; exit 0; fi      # für einrichten.sh, das die Sperren schon hat
if [ -e "$LIB/unfertig" ]; then
  # Dieselbe Sperre wie beim Umschalten in einrichten.sh. So lange beginnt auch kein Auftrag
  if [ -z "${RESTWELL_UMSCHALTEN:-}" ]; then
    exec 9>> /run/restwell-umschalten || exit 1
    chown root:sicherung /run/restwell-umschalten; chmod 640 /run/restwell-umschalten; flock -w 60 9 || exit 1
  fi
  rc=0
  if [ -e "$LIB/unfertig" ]; then      # sonst war ein anderer schneller
    while IFS= read -r z; do
      if [ -e "$z.neu" ] || [ -L "$z.neu" ]; then mv -fT "$z.neu" "$z" || rc=1; fi
    done < "$LIB/unfertig"
    [ "$rc" = 0 ] || exit 1
    sync -f "$LIB" && sync -f /etc/systemd/system && sync -f /etc/sicherung && sync -f /usr/local/bin || exit 1      # Erst muss alles auf der Platte stehen, dann darf die Liste weg
    systemctl daemon-reload || exit 1      # Sonst liefen die neuen Programme mit den alten Diensten
    rm -f "$LIB/unfertig" || exit 1
  fi
  exec 9>&-
fi
if [ "${1:-}" = start ]; then      # Reste der vorigen Fassung, außer es läuft gerade ein Update
  ( exec 7>> /run/restwell-einrichten && flock -n 7 && reste ) || true
fi
if [ "${1:-}" = start ] && [ -s "$LIB/dienste-offen" ]; then exec "$LIB/dienste.sh" "$(cat "$LIB/dienste-offen")"; fi
exit 0
