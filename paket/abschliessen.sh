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
wert() {   # Prüfsumme des Inhalts, bei einer Verknüpfung ihres Ziels, in WERT
  WERT=""; if [ -L "$1" ]; then WERT="$(readlink "$1" | sha256sum)"; else WERT="$(sha256sum < "$1")"; fi 2>/dev/null || { WERT=""; return 1; }
  WERT="${WERT%% *}"
}
aenderung_behalten() {   # aenderung_behalten DATEI SOLL: Hat jemand die Einstellungen noch geändert, als die neuen schon fertig dalagen? Dann bleibt seine Fassung daneben liegen
  local vorher ziel="$1.deine"; [ -e "$LIB/conf-vorher" ] && [ -e "$1" ] || return 0
  vorher="$(cat "$LIB/conf-vorher")" && wert "$1" || return 1
  if [ "$WERT" = "$vorher" ] || [ "$WERT" = "$2" ]; then return 0; fi
  if [ -e "$ziel" ]; then ziel+="-$(date +%s)"; fi      # eine frühere nie ersetzen
  cp -p "$1" "$ziel.neu" && sync "$ziel.neu" && mv -fT "$ziel.neu" "$ziel"       # dienst.sh sagt es dem Benutzer (erinnern)
}
reste() {   # Programmordner der vorigen Fassung. Arbeitet noch ein Upload damit, hält dienst.sh den Ordner gesperrt, und er bleibt bis zum nächsten Update oder Neustart
  local o; rm -rf --one-file-system "$LIB.neu"
  [ -e "$LIB" ] || return 0      # Dann ist einer davon vielleicht der einzige
  for o in "$LIB.alt" "$LIB".bisher-*; do if [ -d "$o" ]; then flock -n "$o" rm -rf --one-file-system "$o" || true; fi; done
}
alte_auftraege() {   # Aufträge bis Testversion 36 kennen weder die Sperre noch die Ablage der Merkdateien unter der Archivkennung. Läuft noch einer, steht er danach hier, mit
  # Prozessnummer und Startzeit. dienst.sh zieht so lange nichts um und löscht nichts (alter_auftrag). Gezählt wird der ganze Dienst, auch seine Vorbereitung. Wer erst nach dem
  # Tausch beginnt, bekommt schon das neue Programm. Nach einem Neustart läuft keiner mehr, und die Datei ist weg
  local f=/run/restwell-alte-auftraege liste u p s neu=""
  liste="$(systemctl list-units --plain --no-legend --state=active,activating,deactivating 'sicherung-*.service')" || return 1
  if [ -e "$f" ]; then neu="$(cat "$f")" || return 1; fi      # von einem früheren Update, der Auftrag läuft vielleicht immer noch
  while read -r u _; do
    [ -n "$u" ] || continue
    p="$(systemctl show -p MainPID --value "$u")" && [[ "$p" =~ ^[0-9]+$ ]] || return 1
    if [ "$p" = 0 ]; then continue; fi      # noch beim Einhängen der Platten oder gerade fertig
    s="$(cat "/proc/$p/stat" 2>/dev/null)" || { [ -e "/proc/$p" ] || continue; return 1; }
    if [ -r "/proc/$p/cmdline" ] && [[ "$(tr '\0' ' ' < "/proc/$p/cmdline")" != *dienst.sh* ]]; then continue; fi
    # Schon das neue Programm, oder eines, das die Sperre hält (12) oder an seinen Ordner gebunden ist (13)
    if [ "/proc/$p/fd/255" -ef "$LIB/dienst.sh" ] || [ "/proc/$p/fd/12" -ef /run/restwell-umschalten ] || [ -d "/proc/$p/fd/13" ]; then continue; fi
    neu+="${neu:+$'\n'}$p $(cut -d' ' -f20 <<< "${s##*) }") $u"
  done < <(printf '%s\n' "$liste")
  [ -n "$neu" ] || return 0
  rm -f "$f.neu"; ( umask 022; printf '%s\n' "$neu" > "$f.neu" ) && mv -fT "$f.neu" "$f"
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
    # Je Zeile Prüfsumme und Ort, am Ende „ganz“. Erst die ganze Liste lesen: Eine halbe sähe aus, als wäre schon alles erledigt
    liste="$(cat "$LIB/unfertig")" && [ "${liste##*$'\n'}" = ganz ] || exit 1
    while IFS= read -r z; do
      if [ "$z" = ganz ]; then continue; fi
      soll="${z%%  *}"; z="${z#*  }"
      if [ -e "$z.neu" ] || [ -L "$z.neu" ]; then
        if [ "$z" = /etc/sicherung/sicherung.conf ] && ! aenderung_behalten "$z" "$soll"; then rc=1; continue; fi
        if wert "$z.neu" && [ "$WERT" = "$soll" ] && mv -fT "$z.neu" "$z"; then continue; fi
        rc=1; continue
      fi
      wert "$z" && [ "$WERT" = "$soll" ] || rc=1      # Fehlt die bereitgelegte Datei, ist sie nur dann schon übernommen, wenn das Richtige am Ziel steht
    done < <(printf '%s\n' "$liste")
    [ "$rc" = 0 ] || exit 1
    sync -f "$LIB" && sync -f /etc/systemd/system && sync -f /etc/sicherung && sync -f /usr/local/bin || exit 1      # Erst muss alles auf der Platte stehen, dann darf die Liste weg
    systemctl daemon-reload || exit 1      # Sonst liefen die neuen Programme mit den alten Diensten
    alte_auftraege || exit 1      # Solange die Liste da ist, beginnt nichts. Deshalb steht es fest, bevor der erste neue Auftrag danach fragt
    rm -f "$LIB/conf-vorher" "$LIB/unfertig" || exit 1
  fi
  exec 9>&-
fi
if [ "${1:-}" = start ]; then      # Reste der vorigen Fassung, außer es läuft gerade ein Update
  ( exec 7>> /run/restwell-einrichten && flock -n 7 && reste ) || true
fi
if [ "${1:-}" = start ] && [ -s "$LIB/dienste-offen" ]; then wer="$(cat "$LIB/dienste-offen")" && exec "$LIB/dienste.sh" "$wer"; fi
exit 0
