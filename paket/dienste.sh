#!/bin/bash -p
# Schreibt die systemd-Dienste und Zeitgeber der Sicherung nach /etc/sicherung/zeitplan und
# schaltet sie ein oder aus. Läuft als root, gestartet von einrichten.sh und einstellen.py.
# Aufruf: dienste.sh BENUTZER. Rückgabe 3: Im Zeitplan stimmt etwas nicht, oder etwas startet nicht. Alles andere: nicht fertig geworden.
# Solange es nicht ganz geklappt hat, liegt dienste-offen im Programmordner. Dann holt es der nächste Neustart nach, und das Update bietet an, es fertigzustellen.
#   dienste.sh BENUTZER bereitlegen    nur für einrichten.sh: alles als DATEI.neu danebenlegen und je Datei Prüfsumme und Ort nennen, am Ende „ganz“ und wie viele es sind, nichts einschalten
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C.UTF-8
umask 022
WER="$1"; KONF=/etc/sicherung; LIB=/usr/local/lib/sicherung; UNITS=/etc/systemd/system; NUR="${2:-}"
HIER="$(dirname "$(readlink -f "$0")")"      # beim Bereitlegen noch nicht $LIB
EINSTELLUNGEN="${RESTWELL_EINSTELLUNGEN:-$KONF/sicherung.conf}"
wert() { sed -n "s/^$1=\([A-Za-z0-9:]*\)$/\1/p" "$KONF/zeitplan"; }
# shellcheck source=texte.sh
source "$HIER/texte.sh"
if [ -z "$NUR" ] && [ ! -s "$LIB/dienste-offen" ]; then      # Liegt sie schon da, nicht noch einmal schreiben: Auf einer vollen Platte wäre sie danach leer
  { echo "$WER" > "$LIB/dienste-offen.neu" && mv -f "$LIB/dienste-offen.neu" "$LIB/dienste-offen"; } 2>/dev/null || rm -f "$LIB/dienste-offen.neu"
fi
uhr() { [[ "$2" =~ ^([01][0-9]|2[0-3]):[0-5][0-9]$ ]] || { sag 'zeitplan: %s ist keine Uhrzeit' "$1" >&2; exit 3; }; }
TAEGLICH="$(wert TAEGLICH)"; ZEIT="$(wert ZEIT)"; WECKEN="$(wert WECKEN)"; CLOUD="$(wert CLOUD)"; CLOUDZEIT="$(wert CLOUDZEIT)"
BERICHT="$(wert BERICHT)"; BERICHTSTAG="$(wert BERICHTSTAG)"; BERICHTSZEIT="$(wert BERICHTSZEIT)"
uhr ZEIT "$ZEIT"; uhr CLOUDZEIT "$CLOUDZEIT"; uhr BERICHTSZEIT "$BERICHTSZEIT"
[[ "$BERICHTSTAG" =~ ^(Mon|Tue|Wed|Thu|Fri|Sat|Sun)$ ]] || { sag 'zeitplan: BERICHTSTAG ungültig' >&2; exit 3; }
# Eine Viertelstunde vor der Sicherung aufwachen und die Systemeinstellungen einsammeln
minuten=$(( (10#${ZEIT%:*} * 60 + 10#${ZEIT#*:} + 1425) % 1440 ))
WECKZEIT="$(printf '%02d:%02d' $((minuten / 60)) $((minuten % 60)))"

HELFER=/usr/local/sbin/sicherung-helfer
# Erst alles hier hinein, dann umbenennen. Einem halben Dienst könnte die Härtung fehlen. Ordner mit Punkt beachtet systemd nicht
exec 8< "$UNITS"; flock -w 60 8 || { sag 'Die Dienste von Restwell werden gerade schon eingerichtet.' >&2; exit 1; }
rm -rf --one-file-system "${UNITS:?}"/.restwell.*      # Rest eines Stromausfalls
FERTIG="$(mktemp -d "$UNITS/.restwell.XXXXXX")"; trap 'rm -rf "${FERTIG:?}"' EXIT
# Jede Sicherung wartet, bis ein Austausch von Einstellungen beim Start fertig ist. Sonst sicherte eine nachgeholte einen halben Zustand
dienst() {   # dienst NAME BESCHREIBUNG ZUSATZ_UNIT ZUSATZ_SERVICE AUFTRAG...
  { printf '[Unit]\nDescription=Restwell: %s\nAfter=datensicherung-zurueckdrehen.service\n%s\n[Service]\nType=oneshot\n' "$2" "$3"
    cat "$HIER/haertung.conf"
    # Das Pluszeichen heißt: nur dieser Handgriff läuft als root
    printf 'ExecStartPre=+-%s bereit %s\nExecStart=%s/dienst.sh %s\nTimeoutStopSec=5min\n%s\n' \
      "$HELFER" "${*:5}" "$LIB" "${*:5}" "$4"
  } > "$FERTIG/sicherung-$1.service"
}
zeitgeber() {   # zeitgeber NAME BESCHREIBUNG ZEIT [ZUSATZ]
  printf '[Unit]\nDescription=Restwell: %s\n\n[Timer]\nOnCalendar=%s\nPersistent=true\n%s\n\n[Install]\nWantedBy=timers.target\n' \
    "$2" "$3" "${4:-}" > "$FERTIG/sicherung-$1.timer"
}
schlaf() { if [ "$WECKEN" = ja ]; then echo "ExecStopPost=+-$HELFER schlafen $1"; fi; }
dienst taeglich "$(txt 'Tägliche Sicherung')" "" "$(schlaf taeglich)" taeglich
dienst cloud "$(txt 'Sicherung in die Cloud')" "After=sicherung-taeglich.service" "SuccessExitStatus=130 3"$'\n'"$(schlaf cloud)" cloud
dienst vorab "$(txt 'Prüfung vor der Sicherung auf eine externe Platte')" "" "" vorab
dienst extern@ "$(txt 'Sicherung auf die externe Platte %%i')" "" "ExecStopPost=+-$HELFER fertig %i" extern %i
dienst bericht "$(txt 'Wochenbericht der Sicherung')" "" "" bericht
# Der Zustand wird öfter aufgefrischt und soll das Protokoll nicht füllen
dienst status "$(txt 'Zustand der Sicherung auffrischen')" "" "LogLevelMax=warning" status
dienst status-cloud "$(txt 'Zustand der Cloudsicherung auffrischen')" "" $'LogLevelMax=warning\nTimeoutStartSec=4min' status cloud
zeitgeber taeglich "$(txt 'Tägliche Sicherung')" "*-*-* $ZEIT:00"
zeitgeber cloud "$(txt 'Sicherung in die Cloud')" "*-*-* $CLOUDZEIT:00"
zeitgeber bericht "$(txt 'Wochenbericht der Sicherung')" "$BERICHTSTAG *-*-* $BERICHTSZEIT:00"
zusatz="AccuracySec=1s"
if [ "$WECKEN" = ja ]; then zusatz+=$'\n'"WakeSystem=true"; fi
zeitgeber system "$(txt 'Systemeinstellungen für die Sicherung einsammeln')" "*-*-* $WECKZEIT:00" "$zusatz"
# Muss root sein (fremde Einstellungen, Docker), darf aber nur in seinen eigenen Ordner schreiben
install -d -o root -g root -m 700 /var/lib/sicherung-system
cat > "$FERTIG/sicherung-system.service" <<U
[Unit]
Description=Restwell: $(txt 'Systemeinstellungen für die Sicherung einsammeln')
After=docker.service datensicherung-zurueckdrehen.service

[Service]
Type=oneshot
ExecStart=$LIB/sammeln.sh $WER
Nice=10
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=read-only
ReadWritePaths=/var/lib/sicherung-system
PrivateTmp=yes
DevicePolicy=closed
CapabilityBoundingSet=CAP_DAC_READ_SEARCH CAP_DAC_OVERRIDE CAP_CHOWN CAP_FOWNER CAP_SETUID CAP_SETGID
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectClock=yes
RestrictRealtime=yes
U
cat > "$FERTIG/sicherung-aufgewacht.service" <<U
[Unit]
Description=Restwell: $(txt 'Merkt sich nach dem Wecken zur Sicherung, ob jemand am Rechner ist')
After=suspend.target

[Service]
ExecStart=$LIB/eingabe.py $WECKZEIT
NoNewPrivileges=yes
ProtectSystem=strict
ReadWritePaths=/run
ProtectHome=yes
PrivateNetwork=yes
CapabilityBoundingSet=CAP_DAC_READ_SEARCH CAP_DAC_OVERRIDE

[Install]
WantedBy=suspend.target
U
cat > "$FERTIG/sicherung-cloud-takt.service" <<U
[Unit]
Description=Restwell: $(txt 'Unterbrochene Sicherungen nachholen, Pause und Upload-Limit der Cloud beachten')
After=datensicherung-zurueckdrehen.service
ConditionPathExists=|/var/lib/sicherung/anzeige/taeglich-offen
ConditionPathExists=|/var/lib/sicherung/anzeige/cloud-unfertig
ConditionPathExists=|/var/lib/sicherung/anzeige/cloud-pause

[Service]
Type=oneshot
ExecStart=$HELFER cloud-takt
# Ohne die täglich hunderten Start- und Endmeldungen, aber mit dem, was der Takt selbst sagt
LogLevelMax=notice
SyslogLevel=notice
U
printf '[Unit]\nDescription=Restwell: %s\n\n[Timer]\nOnCalendar=*:0/5\nAccuracySec=30s\n\n[Install]\nWantedBy=timers.target\n' \
  "$(txt 'Takt für unterbrochene Sicherungen')" > "$FERTIG/sicherung-cloud-takt.timer"
# Tauscht vorgemerkte Einstellungen aus, bevor sich jemand anmelden kann (zurueckdrehen.py). Nichts hängt von seinem Erfolg ab, und er hat
# eine Zeitgrenze: Die Anmeldung kommt also in jedem Fall. Ohne Vormerkung läuft er gar nicht.
STARTBILD="$(txt 'Restwell tauscht Einstellungen aus. Die Anmeldung kommt gleich, spätestens in 5 Minuten')"
cat > "$FERTIG/datensicherung-zurueckdrehen.service" <<U
[Unit]
Description=Restwell: $(txt 'Tauscht vorgemerkte Einstellungen vor der Anmeldung aus')
ConditionPathExists=|/etc/sicherung-ablage/wartet
ConditionPathExists=|/etc/sicherung/zurueck-stand.json
RequiresMountsFor=$(getent passwd "$WER" | cut -d: -f6)
Before=systemd-user-sessions.service display-manager.service NetworkManager.service cups.service

[Service]
Type=oneshot
# Text unter dem Startbild, damit niemand vor einem scheinbar hängenden Rechner sitzt. Ohne Startbild passiert nichts
ExecStartPre=-/usr/bin/timeout 5 /usr/bin/plymouth display-message "--text=$STARTBILD"
ExecStart=/usr/bin/python3 -I $LIB/zurueckdrehen.py start
ExecStopPost=-/usr/bin/timeout 5 /usr/bin/plymouth hide-message "--text=$STARTBILD"
SyslogIdentifier=restwell
Environment=RESTWELL_SPRACHE=$(cat "$KONF/sprache" 2>/dev/null || echo de)
TimeoutStartSec=290
# Kein Netz, nur Verbindungen im Rechner selbst: So spricht man mit dem Startbild
RestrictAddressFamilies=AF_UNIX
PrivateTmp=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictSUIDSGID=yes
CapabilityBoundingSet=CAP_DAC_READ_SEARCH CAP_DAC_OVERRIDE CAP_CHOWN CAP_FOWNER CAP_SETUID CAP_SETGID CAP_KILL

[Install]
WantedBy=multi-user.target
U
# Stromausfall mitten in einem Update: abschliessen.sh macht dort weiter. Kann das Dateisystem Ordner nicht in einem Schritt tauschen, gibt es einen Augenblick lang gar
# keinen Programmordner. Dann kommt der vorige zurück. Auch ein Ordner der vorigen Fassung, den beim Update noch ein Auftrag benutzte, verschwindet so beim Hochfahren
cat > "$FERTIG/datensicherung-abschliessen.service" <<U
[Unit]
Description=Restwell: $(txt 'Bringt ein unterbrochenes Update zu Ende')
ConditionPathExists=|$LIB/unfertig
ConditionPathExists=|$LIB/dienste-offen
ConditionPathExists=|$LIB.alt
ConditionPathExistsGlob=|$LIB.bisher-*
Before=datensicherung-zurueckdrehen.service

[Service]
Type=oneshot
ExecStartPre=/bin/sh -c 'test -e $LIB || mv -T $LIB.alt $LIB'
ExecStart=-$LIB/abschliessen.sh start
TimeoutStartSec=120
SyslogIdentifier=restwell

[Install]
WantedBy=multi-user.target
U
MITINTERN=nein; if grep -qE '^INTERN="[^"]' "$EINSTELLUNGEN"; then MITINTERN=ja; fi
MITCLOUD=nein; if grep -qE '^CLOUD_ARCHIV="[^"]' "$EINSTELLUNGEN"; then MITCLOUD=ja; fi
# Befehle per Telegram: Der Bot hat einen eigenen Benutzer ohne jedes Recht und sieht weder
# Archiv noch Passwort. Er legt nur eine leere Datei an, gestartet wird von systemd (auftrag@).
# Der Name beginnt absichtlich nicht mit "sicherung-", er läuft ständig und zählt nicht als Auftrag.
cat > "$FERTIG/datensicherung-telegram.service" <<U
[Unit]
Description=Restwell: $(txt 'Nimmt die Befehle Bericht, Sichern und Cloud per Telegram an')
ConditionPathExists=/etc/sicherung/telegram.env
StartLimitIntervalSec=0

[Service]
ExecStart=/usr/bin/python3 -I $LIB/botschaft.py
Environment=CLOUD=$MITCLOUD INTERN=$MITINTERN RESTWELL_SPRACHE=$(cat "$KONF/sprache" 2>/dev/null || echo de)
Restart=always
RestartSec=60
User=sicherung-bot
Group=sicherung-bot
RemoveIPC=yes
LoadCredential=telegram:/etc/sicherung/telegram.env
RuntimeDirectory=datensicherung-bot
RuntimeDirectoryMode=0700
InaccessiblePaths=-/etc/sicherung -/var/lib/sicherung -/var/lib/sicherung-system -/run/sicherung -/mnt -/media -/run/media -/srv
ProtectHome=yes
ProtectSystem=strict
PrivateTmp=yes
PrivateDevices=yes
CapabilityBoundingSet=
NoNewPrivileges=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectKernelLogs=yes
ProtectControlGroups=yes
ProtectClock=yes
ProtectHostname=yes
RestrictNamespaces=yes
RestrictRealtime=yes
RestrictSUIDSGID=yes
LockPersonality=yes
MemoryDenyWriteExecute=yes
SystemCallArchitectures=native
SystemCallFilter=@system-service
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
MemoryMax=150M
Nice=10

[Install]
WantedBy=multi-user.target
U
cat > "$FERTIG/datensicherung-auftrag@.path" <<U
[Unit]
Description=Restwell: $(txt 'Wartet auf den Auftrag %%i per Telegram')

[Path]
PathExists=/run/datensicherung-bot/%i

[Install]
WantedBy=multi-user.target
U
cat > "$FERTIG/datensicherung-auftrag@.service" <<U
[Unit]
Description=Restwell: $(txt 'Startet den Auftrag %%i nach einem Befehl per Telegram')
After=datensicherung-zurueckdrehen.service

[Service]
Type=oneshot
ExecStart=/usr/bin/rm -f /run/datensicherung-bot/%i
ExecStart=/usr/bin/systemctl start --no-block --job-mode=ignore-dependencies sicherung-%i.service
U
if [ -n "$NUR" ]; then
  # Je Zeile Prüfsumme und Ort. Die Summe stammt von hier, bevor etwas dazwischenkommen kann
  summen="$(cd "$FERTIG" && sha256sum -- *)"
  for f in "$FERTIG"/*; do mv -fT "$f" "$UNITS/${f##*/}.neu"; done
  while IFS= read -r z; do printf '%s  %s\n' "${z%%  *}" "$UNITS/${z#*  }"; done < <(printf '%s\n' "$summen")
  echo "ganz $(grep -c . <<< "$summen")"      # So fällt auf, wenn davon etwas verloren geht
  sync -f "$UNITS"; exit 0
fi
sync -f "$FERTIG"; mv -f "$FERTIG"/* "$UNITS/"
# Gab es nur in Testversion 33: löschte Originale nach einem Neustart. Das geschieht nicht mehr von selbst
if [ -e "$UNITS/datensicherung-ablage.service" ]; then systemctl disable --quiet datensicherung-ablage.service; rm -f "$UNITS/datensicherung-ablage.service"; fi
systemctl daemon-reload
rc=0
schalten() {   # schalten NAME ja|nein; neu starten, damit eine geänderte Uhrzeit gilt
  if [ "$2" = ja ]; then systemctl enable --quiet "sicherung-$1.timer"; systemctl restart "sicherung-$1.timer" || { sag 'Zeitgeber sicherung-%s startet nicht' "$1" >&2; rc=3; }
  else systemctl disable --quiet --now "sicherung-$1.timer"; fi
}
schalten system "$TAEGLICH"; schalten taeglich "$TAEGLICH"; schalten bericht "$BERICHT"
if grep -qE '^CLOUD_ARCHIV="[^"]' "$EINSTELLUNGEN"; then schalten cloud "$CLOUD"; else schalten cloud nein; fi
schalten cloud-takt ja
systemctl enable --quiet datensicherung-zurueckdrehen.service datensicherung-abschliessen.service
if [ "$WECKEN" = ja ] && [ "$TAEGLICH" = ja ]; then
  systemctl enable --quiet sicherung-aufgewacht.service
  # läuft der Wächter schon, mit der neuen Weckzeit neu starten
  systemctl try-restart sicherung-aufgewacht.service
else systemctl disable --quiet --now sicherung-aufgewacht.service; fi
BOT=(datensicherung-telegram.service datensicherung-auftrag@{taeglich,bericht,cloud}.path)
if [ "$(wert BOT)" = ja ] && [ -s "$KONF/telegram.env" ]; then
  systemctl enable --quiet "${BOT[@]}"
  systemctl restart "${BOT[@]}" || { sag 'Der Empfang per Telegram startet nicht' >&2; rc=3; }
else systemctl disable --quiet --now "${BOT[@]}"; fi
if [ "$rc" = 0 ]; then rm -f "$LIB/dienste-offen"; fi
exit "$rc"
