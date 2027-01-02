#!/usr/bin/env bash
# Sammelt alles vom System, was nicht im Home liegt, und legt es für den Sicherungsdienst
# bereit. Läuft als root, weil es fremde Einstellungen und Docker-Daten lesen muss, darf aber
# nur in /var/lib/sicherung-system schreiben (sicherung-system.service).
# Aufruf: sammeln.sh BENUTZER
set -uo pipefail
export LC_ALL=C.UTF-8
HIER="$(dirname "$(readlink -f "$0")")"
# Wie in dienst.sh: Diese Sperre hält jeder Auftrag bis zu seinem Ende. Läuft gerade ein Update, erst danach beginnen, und zwar mit der Fassung, die dann gilt
GESPERRT=""
if [ -z "${RESTWELL_GEWARTET:-}" ] && [ -e /run/restwell-umschalten ]; then
  { { exec 12< /run/restwell-umschalten; } 2>/dev/null && flock -s -w 180 12; } || GESPERRT=1
  if [ -z "$GESPERRT" ] && [ -x "$HIER/sammeln.sh" ] && ! [ "/proc/$$/fd/255" -ef "$HIER/sammeln.sh" ]; then export RESTWELL_GEWARTET=1; exec "$HIER/sammeln.sh" "$@"; fi
fi
unset RESTWELL_GEWARTET
# shellcheck source=texte.sh
source "$HIER/texte.sh"
if [ -e "$HIER/unfertig" ]; then      # siehe abschliessen.sh
  sag 'Ein Update von Restwell wurde unterbrochen. Bis es fertig ist, wird nichts gesichert. Starte den Rechner neu. Hilft das nicht, öffne ein Terminal und gib ein: sicherung.sh update' >&2; exit 1
fi
if [ -n "$GESPERRT" ]; then
  sag 'Restwell wird gerade aktualisiert, und das dauert länger als üblich. Deshalb beginnt jetzt nichts Neues. Versuche es in ein paar Minuten noch einmal. Bleibt das so, starte den Rechner neu.' >&2; exit 1
fi
W="${WURZEL:-}"            # nur für Tests
WER="${1:?Benutzername fehlt}"
HEIM="$(getent passwd "$WER" | cut -d: -f6)"
[ -d "$HEIM" ] || { sag 'Kein Home für %s' "$WER" >&2; exit 1; }
[ "$(id -u)" -eq 0 ] || { sag 'Bitte als root starten.' >&2; exit 1; }
A="$W/var/lib/sicherung-system"
ZIEL="$A/fertig"
mkdir -p "$A" && chmod 700 "$A" || exit 1; umask 077
# Nur ein Lauf zur Zeit, und vor allem anderen: Alle benutzen dieselben Ordner. Gesperrt wird der Ordner selbst, das geht auch ohne freien Platz. Programme, die vielleicht
# länger laufen als Restwell, bekommen die Sperre nicht mit (6<&-)
exec 6< "$A" || exit 1
if ! flock -w "${SAMMELN_WARTEN:-10}" 6; then sag 'Restwell sammelt die Systemeinstellungen gerade schon ein.' >&2; exit 1; fi
T=""
NICHT_VERMERKT=""; PLATZ=""; BELEGT=""
vermerken() {   # vermerken luecken|unstimmig|unlesbar TEXT: Ginge ein Eintrag verloren, sähe die Sammlung vollständig aus. Dann gilt sie am Ende nicht
  printf '%s\n' "$2" >> "$T/$1" || NICHT_VERMERKT=1
}
platz_fuer() {   # platz_fuer KILOBYTE [streng]: Passt das noch auf die Systemplatte, mit dem, was am Ende noch dazukommt, und bleiben 500 MB für die anderen Programme?
  # Lässt es sich nicht feststellen, hält das nur mit „streng“ auf. Sonst merkt es tar
  local frei rest; frei="$(df -k --output=avail "${A:-$T}" 2>/dev/null | tail -n 1 | tr -dc 0-9)"
  rest="$(du -sk "${L:-}" "${P:-}" 2>/dev/null | awk '{s += $1} END {print s + 0}')"
  if [[ ! "$frei" =~ ^[0-9]+$ ]] || [[ ! "$1" =~ ^[0-9]+$ ]]; then [ -z "${2:-}" ]; return; fi
  if [ "$frei" -ge $(($1 + rest + 500000)) ]; then return 0; fi
  PLATZ=1; return 1
}
hat() { command -v "$1" >/dev/null 2>&1; }
# Was Restwell in Docker angehalten hat, mit Tab getrennt: KENNUNG NAME ZUSTAND START. Eingetragen wird vor dem Anhalten, damit auch ein hart abgebrochener Lauf
# Spuren hinterlässt. Zustand: angefragt, angehalten (von Docker bestätigt), beobachten (Antwort blieb aus, läuft aber), unklar (vielleicht hat es jemand anderes angehalten).
# START ist die Kennung des Rechnerstarts: Ein Neustart beendet jedes Anhalten, deshalb muss die Liste auch keinen Stromausfall überstehen
# Die Datei ist nur das Gedächtnis für den nächsten Lauf und den Bericht. Fortsetzen darf Restwell allein, was in DARF steht: Scheitert das Schreiben, erlaubt das nichts
ANGEHALTEN="$A/docker-angehalten"; START="$(cat /proc/sys/kernel/random/boot_id)"; declare -A DARF=(); MERKLISTE_KAPUTT=""
merkliste() { if ! { awk -F'\t' -v OFS='\t' "$@" "$ANGEHALTEN" > "$ANGEHALTEN.neu" && mv "$ANGEHALTEN.neu" "$ANGEHALTEN"; }; then MERKLISTE_KAPUTT=1; return 1; fi; }
fortsetzen() {   # Was Restwell angehalten hat, läuft wieder. Es zählt der Zustand danach. Lässt er sich nicht feststellen, bleibt alles eingetragen
  local v c pausiert
  for v in 1 2 3; do
    if [ ! -s "$ANGEHALTEN" ] && [ ${#DARF[@]} = 0 ]; then rm -f "${ANGEHALTEN:?}"; return 0; fi
    if [ "$v" != 1 ]; then sleep "${DOCKER_WARTEN:-3}"; fi
    if [ ${#DARF[@]} -gt 0 ]; then timeout -k 2 10 docker unpause "${!DARF[@]}" >/dev/null 2>&1 </dev/null; fi      # läuft eines schon wieder, ist das hier ein Fehler
    if pausiert="$(timeout -k 2 10 docker ps -q --filter status=paused 2>/dev/null)"; then
      pausiert=" ${pausiert//$'\n'/ } "
      for c in "${!DARF[@]}"; do if [[ "$pausiert" != *" $c "* ]]; then unset "DARF[$c]"; fi; done      # lief es einmal wieder, hält es danach jemand anderes an
      # Kam auf das Anhalten keine Antwort, könnte es noch nachträglich wirken. Solche bleiben bis zum nächsten Lauf in der Liste
      if merkliste -v p="$pausiert" 'BEGIN {n = split(p, a, " "); for (i = 1; i <= n; i++) steht[a[i]] = 1}
        $1 in steht {if ($3 == "beobachten") $3 = "unklar"; print; next}
        $3 == "angefragt" {$3 = "beobachten"}
        $3 == "beobachten"' && [ ${#DARF[@]} = 0 ] && [ -z "$(stehende)" ]; then [ -s "$ANGEHALTEN" ] || rm -f "${ANGEHALTEN:?}"; return 0; fi
      # Alles läuft, es ließ sich nur nicht austragen: Dann lieber ganz vergessen, sonst setzte der nächste Lauf fort, was inzwischen der Benutzer angehalten hat
      if [ ${#DARF[@]} = 0 ] && awk -F'\t' '$3 == "angehalten" {da = 1} END {exit !da}' "$ANGEHALTEN"; then rm -f "${ANGEHALTEN:?}"; fi
    fi
  done
  return 1      # bleibt eingetragen: erinnern in dienst.sh nennt es, der nächste Lauf versucht es wieder
}
stehende() { awk -F'\t' '$3 != "beobachten" {print $2}' "$ANGEHALTEN" | paste -sd ' '; }
ende() {
  local rc=$?
  trap '' INT TERM      # Ein zweites Abbrechen soll das Fortsetzen nicht verhindern
  # Der Sicherungsdienst liest das und weist täglich darauf hin (erinnern in dienst.sh)
  # Der Vermerk liegt schon seit dem Anfang da und wird nur umbenannt. Das geht auch auf einer vollen Platte
  if [ "$rc" -eq 0 ]; then rm -f "${A:?}/fehler"; mv -f "$A/fehler-vorab" "$A/fehler-reserve" 2>/dev/null      # So ist beim nächsten Mal schon eine Datei da
  else
    platz_fuer 0
    if ! mv -f "$A/fehler-vorab" "$A/fehler" 2>/dev/null; then date '+%F %T' > "$A/fehler"; fi
  fi
  if ! fortsetzen; then sag 'Diese Programme in Docker ließen sich nach der Sicherung nicht fortsetzen: %s' "$(stehende)" >&2; fi
  if [ -n "$T" ]; then rm -rf "${T:?}"; fi
  if [ "$rc" -ne 0 ] && [ -n "$PLATZ" ]; then echo platz >> "$A/fehler"; fi      # der Grund, für erinnern
  if [ "$rc" -ne 0 ] && [ -n "$BELEGT" ]; then echo belegt >> "$A/fehler"; fi
}
trap ende EXIT
trap 'exit 130' INT TERM
if [ -e "$A/fehler-vorab" ]; then mv -f "$A/fehler-vorab" "$A/fehler"; fi      # Der vorige Lauf endete hart
mv -f "$A/fehler-reserve" "$A/fehler-vorab" 2>/dev/null || date '+%F %T' > "$A/fehler-vorab" || exit 1
reste_klaeren() {   # Was vom vorigen Lauf daliegt. Zuerst, denn es kann die ganze Platte füllen. Weg darf es erst, wenn feststeht, welche Sammlung gilt: Nur eine fertige hat „stand“
  local f
  if [ ! -e "$ZIEL" ] && [ -d "$A/alt" ]; then mv -T "$A/alt" "$ZIEL" || return 1; fi      # Der Rechner ging zwischen den beiden Umbenennungen unten aus
  for f in alt neu; do
    if [ ! -s "$ZIEL/stand" ] && [ -s "$A/$f/stand" ]; then
      if [ -e "$ZIEL" ]; then mv -T "$ZIEL" "$(mktemp -u "$A/lauf.XXXXXX")" || return 1; fi
      mv -T "$A/$f" "$ZIEL" || return 1
    fi
  done
  if [ -e "$ZIEL" ] && ! { sync -f "$ZIEL" && sync "$A"; }; then return 1; fi
  rm -rf "${A:?}/alt" "$A/neu"; find "$A" -mindepth 1 -maxdepth 1 -name 'lauf.*' -exec rm -rf {} +
}
reste_klaeren || { sag 'Was vom vorigen Einsammeln übrig ist, ließ sich nicht klären. Restwell hat nichts davon gelöscht.' >&2; exit 1; }
mkdir -p "$ZIEL" && chmod 700 "$ZIEL" || exit 1
T="$(mktemp -d "$A/lauf.XXXXXX")" || exit 1
{ : > "$T/luecken" && : > "$T/unstimmig" && : > "$T/unlesbar"; } || exit 1
# Falls der vorige Lauf es nicht geschafft hat. Bestätigtes setzt Restwell fort. Bei allem anderen kann inzwischen der Benutzer selbst angehalten haben, das entscheidet er
if [ -s "$ANGEHALTEN" ]; then
  while IFS=$'\t' read -r c _ z s; do if [ "$z" = angehalten ] && [ -n "$START" ] && [ "$s" = "$START" ]; then DARF[$c]=1; fi; done < "$ANGEHALTEN"
  merkliste -v s="$START" 's == "" || $4 == "" || $4 == s {if ($3 != "angehalten") $3 = "unklar"; print}'
fi
fortsetzen
als() { runuser -u "$WER" -- env HOME="$HEIM" "$@" 6<&- 12<&-; }
# Für die Anzeige beim Installieren (einrichten.sh)
schritt() { sag 'Schritt %s von 5: %s' "$1" "$2"; sag 'Schritt %s von 5: %s' "$1" "$2" >> "$A/schritt"; }      # einrichten.sh zeigt die Datei an
# Ohne Paketliste wäre der neue Systemteil beim Zurückholen fast wertlos. Dann lieber den vorigen behalten.
abfrage_kaputt() { sag 'Die Liste der installierten Pakete ließ sich nicht lesen (%s). Der vorige Systemteil bleibt.' "$1" >&2; exit 1; }
austausch_offen() {   # Sind Einstellungen gerade vielleicht nur halb ausgetauscht? Wie zurueck_offen in dienst.sh
  local f
  for f in sicherung-ablage/unfertig sicherung-ablage/reparatur sicherung-ablage/unklar sicherung/zurueck-stand.json; do if [ -e "${W:-}/etc/$f" ]; then return 0; fi; done
  return 1
}
HALB=""; if austausch_offen; then HALB=1; fi      # vor dem Einsammeln und noch einmal danach
vorige_liste() {   # vorige_liste DATEI WAS: Die Abfrage scheiterte. Eine leere Liste hieße beim Zurückholen "gibt es nicht", deshalb bleibt die vorige, und es gilt als Lücke
  if tar xOf "$ZIEL/listen.tar" "./$1" > "$L/$1" 2>/dev/null; then vermerken luecken "$(txt '%s (noch vom %s oder von früher)' "$2" "$(cat "$ZIEL/stand" 2>/dev/null)")"
  else rm -f "${L:?}/$1"; vermerken luecken "$(txt '%s (fehlt)' "$2")"; fi
}

unlesbares() {   # unlesbares alle|eigenes DATEI: Pfade aus den Fehlern von find, zum Beispiel: find: ‘srv/x’: Permission denied
  local z p
  while IFS= read -r z; do
    case "$z" in *": No such file or directory") continue ;; esac      # gerade gelöscht
    z="${z#find: }"; p="${z%: *}"; p="${p#‘}"; p="/${p%’}"; p="${p/#\/\///}"
    if [ "$1" = eigenes ] && grep -qF " $p " /proc/self/mountinfo; then continue; fi      # ein fremdes Laufwerk, das nur sein Besitzer lesen darf. Es gehört ohnehin nicht dazu
    printf '%s\n' "$p" || return 1
  done < "$2"
}

# --- Listen ----------------------------------------------------------------
: > "$A/schritt"; schritt 1 "$(txt 'Listen der installierten Programme')"
L="$T/listen"; mkdir -p "$L" || exit 1
cp /etc/os-release "$L/os-release" || exit 1
printf '%s\n' "$WER" > "$L/benutzer" || exit 1
id -u "$WER" > "$L/uid" || exit 1
gruppen_lesen() {   # Jede Nummer einzeln: Eine Gruppe ohne Namen (getent: 2) ist erlaubt, jeder andere Fehler nicht
  local nummern n g
  nummern="$(id -G "$WER")" && [ -n "$nummern" ] || return 1
  for n in $nummern; do g="$(getent group "$n")"; case $? in 0) echo "${g%%:*}" || return 1 ;; 2) ;; *) return 1 ;; esac; done
}
if ! gruppen_lesen > "$L/gruppen" || [ ! -s "$L/gruppen" ]; then vorige_liste gruppen "$(txt 'Liste deiner Gruppen')"; fi
# Nur zum Nachsehen. Antwortet ein Programm nicht, fehlt es. Halb soll aber nichts daliegen
printf '%s\n' "$(uname -n)" > "$L/rechnername" || exit 1
# Mitgesicherte andere Benutzer, damit sich ihre Konten beim Neuaufsetzen wieder anlegen lassen. Passwörter sind nicht dabei
# "streng": Fehlende oder unlesbare Einstellungen sind hier ein Fehler. Sammeln kommt erst nach ihnen dran (einrichten.sh), es muss sie also geben
if ! python3 -I "$HIER/benutzer.py" liste streng | awk -F'\t' 'NF < 7 {exit 1} ($2 == "dabei" || $2 == "ziellos") && $3 != "-"' | cut -f1-7 > "$L/weitere-benutzer"; then
  vorige_liste weitere-benutzer "$(txt 'Liste der weiteren Benutzer')"
fi
printf '%s\n' "$(uname -a)" > "$L/kernel" || exit 1
printf '%s\n' "$(lsblk -f 2>/dev/null)" > "$L/laufwerke" || exit 1
if hat apt-mark; then
  apt-mark showmanual | sort > "$L/apt-manuell" && [ -s "$L/apt-manuell" ] || abfrage_kaputt apt-mark
  dpkg-query -W -f='${Package}\t${Version}\t${Status}\n' > "$L/apt-alle" || abfrage_kaputt dpkg-query
  apt list '?obsolete' 2>/dev/null | sed -n 's,/.*,,p' | sort -u > "$L/apt-ohne-quelle" || abfrage_kaputt apt
# Andere Paketverwaltungen: selbst gewählte Pakete, bei Arch getrennt nach Paketquellen und AUR (gibt es in keiner Quelle)
elif hat pacman; then
  pacman -Qqen > "$L/pakete-manuell" && [ -s "$L/pakete-manuell" ] || abfrage_kaputt pacman
  # Gibt es keine, meldet pacman 1 und schreibt nichts dazu, höchstens eine Warnung. Alles andere ist ein Fehler
  rc=255; { pacman -Qqem; rc=$?; } > "$L/pakete-fremd" 2> "$T/pacman.log"      # bleibt bei 255, wenn sich schon eine der Dateien nicht anlegen ließ
  if [ $rc = 1 ] && [ ! -s "$L/pakete-fremd" ]; then grep -qv '^warning:' "$T/pacman.log"; if [ $? = 1 ]; then rc=0; fi; fi      # 1: nichts Unerwartetes, 2: nicht lesbar
  [ $rc = 0 ] || abfrage_kaputt pacman
elif hat dnf; then      # ohne Netz: mit den zuletzt geladenen Paketquellen
  { dnf -q repoquery --userinstalled --queryformat '%{name}\n' 2>/dev/null || dnf -q -C repoquery --userinstalled --queryformat '%{name}\n'; } \
    | sort -u > "$L/pakete-manuell" && [ -s "$L/pakete-manuell" ] || abfrage_kaputt dnf
elif hat zypper; then   # zypper merkt sich, was nur als Abhängigkeit kam
  rpm -qa --queryformat '%{NAME}\n' | sort -u | comm -23 - <(grep -v '^#' /var/lib/zypp/AutoInstalled 2>/dev/null | sort -u) > "$L/pakete-manuell" \
    && [ -s "$L/pakete-manuell" ] || abfrage_kaputt rpm
fi
# Welches grafische Programm aus welchem dieser Pakete kommt. Beim Umzug auf eine andere Distribution heißt das Paket dort oft anders,
# die Startdatei des Programms (org.kde.kate.desktop) aber meist gleich.
gewaehlt="$L/pakete-manuell"; if [ -e "$L/apt-manuell" ]; then gewaehlt="$L/apt-manuell"; fi
find /usr/share/applications -maxdepth 1 -name '*.desktop' 2>/dev/null | sort > "$T/startdateien"
[ "${PIPESTATUS[1]}" = 0 ] || exit 1
if hat dpkg-query; then xargs -r -d '\n' dpkg-query -S < "$T/startdateien" 2>/dev/null | sed -nE 's,^([^:, ]+)[^/]*: /.*/([^/]+)$,\2\t\1,p'
else while IFS= read -r f; do
    if hat pacman; then p="$(pacman -Qoq "$f" 2>/dev/null)"; else p="$(rpm -qf --queryformat '%{NAME}\n' "$f" 2>/dev/null)"; fi || continue
    printf '%s\t%s\n' "${f##*/}" "${p%%$'\n'*}"
  done < "$T/startdateien"; fi \
  | awk -F'\t' 'NR==FNR{sub(/:.*/, "", $1); da[$1]=1; next} $2 in da' "$gewaehlt" - > "$L/programme"
# Dass zu einer Startdatei kein Paket gehört, ist normal. Zählen darf nur, ob die Liste ganz geschrieben ist
if [ "${PIPESTATUS[1]}" != 0 ]; then rm -f "${L:?}/programme"; vermerken luecken "$(txt 'Zuordnung der Programme zu Paketen, für den Umzug auf eine andere Distribution')"; fi
if hat snap && ! snap list 2>/dev/null | awk 'NR>1{print $1"\t"$4"\t"$6}' > "$L/snap"; then
  # Abgeschaltet und nie benutzt ist keine Lücke
  if [ -n "$(find "$W/var/lib/snapd/snaps" -maxdepth 1 -name '*.snap' -print -quit 2>/dev/null)" ]; then vorige_liste snap "$(txt 'Liste der Snap-Programme')"; else rm -f "${L:?}/snap"; fi
fi
if hat flatpak; then
  flatpak remotes --system --columns=name,url > "$L/flatpak-quellen" || vorige_liste flatpak-quellen "$(txt 'Quellen der Flatpak-Programme')"
  flatpak list --system --app --columns=origin,application > "$L/flatpak-system" || vorige_liste flatpak-system "$(txt 'Liste der Flatpak-Programme')"
  # Die des Benutzers liegen samt Programm im Home. Die Liste ist nur zum Nachsehen
  als flatpak list --user --app --columns=origin,application > "$L/flatpak-benutzer" 2>/dev/null || rm -f "${L:?}/flatpak-benutzer"
fi
systemctl list-unit-files --state=enabled --no-legend | awk '{print $1}' > "$L/dienste-aktiv" || vorige_liste dienste-aktiv "$(txt 'Liste der eingeschalteten Dienste')"
# Beides wird nicht gesichert. Die Listen sind das Einzige, was sagt, was fehlt
find "$HEIM" -xdev \( -name .cache -prune \) -o -type f \
  \( -iname '*.gguf' -o -iname '*.safetensors' -o -iname '*.ckpt' \) -printf '%s\t%p\n' \
  > "$L/modelle-neu-laden" 2> "$T/modelle.log"; rc=$?
if [ -n "$(unlesbares eigenes "$T/modelle.log")" ] || { [ $rc != 0 ] && [ ! -s "$T/modelle.log" ]; }; then vermerken luecken "$(txt 'Liste der Modelle (vielleicht nicht vollständig)')"; fi
find "$HEIM" /srv -xdev -name pyvenv.cfg -not -path '*/.cache/*' 2> "$T/python.log" > "$T/umgebungen"; rc=$?
kaputt=""
while IFS= read -r v; do
  v="${v%/*}"; version="$(sed -n '/^version[_info]* *=/{s/^[^=]*= *//p;q}' "$v/pyvenv.cfg")" || kaputt=1
  echo "# $v ($version)" || kaputt=1
  for z in "$v"/lib/python*/site-packages; do
    [ -d "$z" ] || continue
    find "$z" -maxdepth 1 -name '*.dist-info' -printf '%f\n' | sed -E 's/\.dist-info$//; s/-([^-]+)$/==\1/' | sort || kaputt=1
  done
  echo || kaputt=1
done < "$T/umgebungen" > "$L/python-umgebungen" || kaputt=1
if [ -n "$kaputt" ] || [ -n "$(unlesbares eigenes "$T/python.log")" ] || { [ $rc != 0 ] && [ ! -s "$T/python.log" ]; }; then
  vermerken luecken "$(txt 'Liste der Python-Umgebungen (vielleicht nicht vollständig)')"
fi

# --- Pakete ohne Paketquelle (von Hand installierte .deb) als .deb sichern --
schritt 2 "$(txt 'von Hand installierte Pakete')"
P="$A/deb"; mkdir -p "$P" || exit 1
paket_fehlt() {   # paket_fehlt NAME: Es gibt dafür keine Paketquelle, zurückholen lässt es sich also nur aus dieser Kopie. Eine ältere Kopie bleibt
  local f; vermerken luecken "$(txt 'Paket %s' "$1")"
  for f in "$P/${1%%:*}"_*.deb; do SOLL[${f##*/}]=1; done
}
if [ -e "$L/apt-ohne-quelle" ]; then
  declare -A SOLL=()      # nicht in einer Datei: Fehlte dort etwas, würden gleich unten die falschen gelöscht
  while read -r p; do
    [ -n "$p" ] || continue
    case "$p" in linux-image*|linux-headers*|linux-modules*|linux-tools*) continue ;; esac
    # Abwählen lässt es sich mit genau der Zeile, die der Hinweis nennt
    if grep -qxF -e "Paket $p" -e "$(txt 'Paket %s' "$p")" "$W/etc/sicherung/system-ausnahmen.txt" 2>/dev/null; then continue; fi
    if ! v="$(dpkg-query -W -f='${db:Status-Status} ${Version}_${Architecture}' "$p" 2>/dev/null)" || [ -z "$v" ]; then paket_fehlt "$p"; continue; fi
    [ "${v%% *}" = installed ] || continue      # nur noch Einstellungen davon da
    v="${v#* }"; n="${p%%:*}_${v//:/%}.deb"; SOLL[$n]=1
    if [ ! -e "$P/$n" ]; then
      rm -rf "${T:?}/repack"      # sonst läge noch das halbe Paket von vorhin da und bekäme diesen Namen
      if hat dpkg-repack && mkdir "$T/repack" && (cd "$T/repack" && dpkg-repack "$p" >/dev/null 2>&1) && f="$(find "$T/repack" -name '*.deb' -print -quit)" && [ -n "$f" ] \
        && dpkg-deb --contents "$f" >/dev/null 2>&1 && sync "$f" && mv "$f" "$P/$n"; then :
      else paket_fehlt "$p"; sag 'Hinweis: %s ließ sich nicht als .deb sichern' "$p"; fi
    fi
  done < "$L/apt-ohne-quelle"
  for f in "$P"/*.deb; do   # überholte Versionen weg
    if [ -e "$f" ] && [ -z "${SOLL[${f##*/}]:-}" ]; then rm -f "$f"; fi
  done
fi

# --- Dateien ---------------------------------------------------------------
# Kennwort-Hashes, Rechnerkennung und Host-Schlüssel gehören nicht auf ein neues System.
schritt 3 "$(txt 'Einstellungen und eigene Programme')"
grenze="${MAX_MB:-1000}"
# eigene Ausnahmen aus system-ausnahmen.txt, ein Pfad pro Zeile, auch mit * (gilt dann über Ordner hinweg)
regeln=""; if [ -e "$W/etc/sicherung/system-ausnahmen.txt" ]; then regeln="$(cat "$W/etc/sicherung/system-ausnahmen.txt")" || exit 1; fi      # sonst käme mit, was der Benutzer ausgenommen hat
EIGENE=(); DOCKER_AUS=""      # /var/lib/docker in der Liste: Der Benutzer will die Docker-Daten ausdrücklich nicht gesichert haben
while IFS= read -r z || [ -n "$z" ]; do
  z="${z#/}"; z="${z%/}"; if [ "$z" = var/lib/docker ]; then DOCKER_AUS=1; fi
  if [ -n "$z" ] && [[ "$z" != \#* ]]; then EIGENE+=(-o -path "$z"); fi
done <<< "$regeln"
# Was es auf diesem Rechner nicht gibt, ist keine Lücke. Was es gibt und sich nicht lesen lässt, schon
orte=(); for p in etc usr/local opt root srv var/spool/cron usr/share/keyrings usr/share/sddm/themes; do if [ -e "${W:-}/$p" ]; then orte+=("$p"); fi; done
( cd "${W:-/}" && find "${orte[@]}" \
    -xdev \( -path root/.cache -o -path etc/shadow -o -path 'etc/shadow-' -o -path etc/gshadow \
      -o -path 'etc/gshadow-' -o -path etc/machine-id -o -path 'etc/sicherung/zurueck*' -o -path etc/sicherung-ablage -o -name 'ssh_host_*_key' -o -name __pycache__ -o -name .venv -o -name node_modules "${EIGENE[@]}" \) -prune \
    -o \( -type f -a \( -size +"${grenze}M" -o -iname '*.gguf' -o -iname '*.safetensors' -o -iname '*.ckpt' \) \
      -fprintf "$L/zu-gross-oder-modell" '%s\t%p\n' \) \
    -o \( -type f -o -type l -o -type d \) -print0 ) 2>"$T/find.log" | sort -z > "$T/alle.liste"
teile=("${PIPESTATUS[@]}")
if [ "${teile[1]}" != 0 ] || [ ! -s "$T/alle.liste" ] || { [ "${teile[0]}" != 0 ] && [ ! -s "$T/find.log" ]; }; then
  sag 'Die Liste der Systemdateien ließ sich nicht erstellen. Der vorige Systemteil bleibt.' >&2; tail -n 5 "$T/find.log" >&2; exit 1
fi
while IFS= read -r p; do
  vermerken unlesbar "$p"      # sonst bräche tar daran ab, und der ganze Systemteil bliebe der alte
done < <(unlesbares alle "$T/find.log" | sed 's,^/,,')
unlesbares eigenes "$T/find.log" >> "$T/luecken" || NICHT_VERMERKT=1
# Was in /opt und /usr aus einem Paket stammt, bringt das Paket wieder mit.
if [ -d "$W/var/lib/dpkg/info" ]; then cat "$W"/var/lib/dpkg/info/*.list 2>/dev/null
elif hat pacman; then pacman -Qlq | sed 's,/$,,'
elif hat rpm; then rpm -qa --list; fi | sed -n 's,^/\(opt/\|usr/\|srv/\),\1,p' | sort -u > "$T/aus-paketen"
[ "${PIPESTATUS[2]}" = 0 ] || exit 1      # Scheitert nur die Abfrage, kommt höchstens zu viel mit
python3 - "$T" "$L/zu-gross-oder-modell" "${W:-/}" <<'PY' || exit 1
import os, stat, sys
t = sys.argv[1]
pakete = set(open(t + "/aus-paketen", "rb").read().splitlines())
ohne = pakete | set(open(t + "/unlesbar", "rb").read().splitlines())
alle = open(t + "/alle.liste", "rb").read().split(b"\0")
alle = [p for p in alle if p and p not in ohne]
with open(t + "/dateien.liste", "wb") as f:
    f.write(b"".join(p + b"\0" for p in alle))
menge = 0      # so viel braucht tar ungefähr
for p in alle:
    try:
        s = os.lstat(os.path.join(os.fsencode(sys.argv[3]), p))
    except OSError:
        continue
    menge += 1024 + (s.st_size if stat.S_ISREG(s.st_mode) else 0)
with open(t + "/platz", "w") as f:
    f.write(str(menge // 1024))
# Was zu groß war: Auch hier bringt das Paket seine Dateien selbst wieder mit
name = sys.argv[2]
gross = [z for z in open(name, "rb").read().splitlines() if z.partition(b"\t")[2] not in pakete]
with open(name, "wb") as f:
    f.write(b"".join(z + b"\n" for z in gross))
with open(t + "/zu-gross", "wb") as f:
    f.write(b"".join(b"/" + z.partition(b"\t")[2] + b"\n" for z in gross))
PY
[ -s "$T/dateien.liste" ] || exit 1
platz_fuer "$(cat "$T/platz")" || { sag 'Auf der Systemplatte ist zu wenig Platz, um die Systemeinstellungen einzusammeln. Es bleiben die vorigen.' >&2; exit 1; }
einpacken() {   # einpacken VERSUCHE ORT ARCHIV [tar-Optionen]: Rückgabe 1 von tar heißt, dass sich etwas währenddessen änderte. Dann noch einmal
  local v z rc=0 erkannt=""
  for ((v = 0; v < $1; v++)); do
    tar --create --file "$3" "${@:4}" 2>"$T/tar.log"; rc=$?
    [ $rc = 1 ] || return $rc
  done
  while IFS= read -r z; do
    z="${z#tar: }"; [ -n "$z" ] || continue
    case "$z" in
      "Exiting with failure status"*|"Removing leading"*|*": socket ignored") ;;
      # Auch bei .log keine Ausnahme: So heißen ebenso Dateien, ohne die eine Datenbank nicht mehr lesbar ist
      *": file changed as we read it") erkannt=1; z="${z%: *}"; vermerken unstimmig "$2/${z#./}" ;;
      *) erkannt=1; z="${z%%: *}"; vermerken luecken "$2/${z#./}" ;;      # vor allem "File shrank by ...": Den Rest füllte tar mit Nullen auf
    esac
  done < "$T/tar.log"
  # tar war nicht zufrieden, und der Grund steht nirgends
  if [ -z "$erkannt" ]; then vermerken luecken "${2:-/etc, /root, /usr/local, /opt, /srv}"; fi
  return 0
}
einpacken 3 "" "$T/dateien.tar" -C "${W:-/}" --null --no-recursion --acls --xattrs --files-from "$T/dateien.liste"
rc=$?; [ $rc = 0 ] || { sag 'tar-Fehler %s:' "$rc"; tail -n 5 "$T/tar.log"; exit 1; }

# --- Docker ----------------------------------------------------------------
schritt 4 "$(txt 'Docker, falls vorhanden')"
docker_luecke() {   # docker_luecke GRUND: nennt auch, von wann die Daten sind, die stattdessen in der Sammlung bleiben
  local von
  if [ -e "$ZIEL/docker-volumes.tar" ] && [ ! -e "$T/docker-volumes.tar" ]; then
    von="$(docker_stand)"; if [[ "$von" == *\? ]]; then von="$(txt '%s oder von früher' "${von%\?}")"; fi
    vermerken luecken "$(txt 'Docker: %s, die Daten der Programme darin sind noch vom %s' "$1" "$von")"
  else vermerken luecken "$(txt 'Docker: %s' "$1")"; fi
  DOCKER_GENANNT=1
}
docker_kb() {   # Was das laufende Programm gerade löscht, darf du übersehen. Jeder andere Fehler heißt, dass die Größe nicht stimmt
  local aus
  if ! aus="$(du -sk --apparent-size --exclude='*.gguf' --exclude='*.safetensors' --exclude='*.ckpt' "$wo" 2> "$T/du.log")"; then
    if [ ! -s "$T/du.log" ] || grep -qv ': No such file or directory$' "$T/du.log"; then return 1; fi
  fi
  printf '%s\n' "${aus%%[!0-9]*}"
}
docker_stand() { cat "$ZIEL/docker-stand" 2>/dev/null || echo "$(cat "$ZIEL/stand" 2>/dev/null)?"; }      # Fragezeichen: aus der Zeit, als nur der ganze Systemteil ein Datum hatte
DOCKER_GENANNT=""
# podman gibt sich auf manchen Systemen als docker aus. Seine Daten liegen woanders und gehören nicht dazu (docs/offen.md)
if [ -z "${DOCKER_AUS:-}" ] && hat docker && [[ "$(docker --version 2>/dev/null)" != *podman* ]]; then
  # Ob es Daten gibt, weiß nur Docker selbst: Ihr Ordner lässt sich verlegen
  if ! timeout 60 docker info >/dev/null 2>&1; then docker_luecke "$(txt 'Es antwortet nicht')"
  else
    if ! docker ps -aq > "$T/alle" || ! docker ps --filter status=running --format '{{.ID}} {{.Names}}' > "$T/laufend" || ! docker network ls -q --filter type=custom > "$T/netze" \
        || ! docker images --format '{{.Repository}}:{{.Tag}}' > "$L/docker-images" || ! wo="$(docker info --format '{{.DockerRootDir}}')" || [ -z "$wo" ]; then
      rm -f "${L:?}/docker-images"; docker_luecke "$(txt 'Die Abfrage brach ab')"
    else
      mapfile -t alle < "$T/alle"; mapfile -t laufend < "$T/laufend"; mapfile -t netze < "$T/netze"; wo="$wo/volumes"
      if [ ${#alle[@]} -gt 0 ] && ! docker inspect "${alle[@]}" > "$L/docker-container.json"; then rm -f "${L:?}/docker-container.json"; docker_luecke "$(txt 'Die Startdaten der Programme ließen sich nicht lesen')"; fi
      if [ ${#netze[@]} -gt 0 ] && ! docker network inspect "${netze[@]}" > "$L/docker-netze.json"; then rm -f "${L:?}/docker-netze.json"; docker_luecke "$(txt 'Die Netzwerke ließen sich nicht lesen')"; fi
      if [ ! -d "$wo" ]; then docker_luecke "$(txt 'Der Ordner mit den Daten ist nicht zu finden')"
      # Vorher nachsehen: Liefe die Platte erst beim Einsammeln voll, träfe das auch alle anderen Programme, und die in Docker stünden solange still
      elif ! kb="$(docker_kb)" || ! platz_fuer "$kb" streng; then
        if [ -n "$PLATZ" ]; then docker_luecke "$(txt 'Auf der Systemplatte ist zu wenig Platz, um die Daten der Programme einzusammeln')"
        else docker_luecke "$(txt 'Wie viel Platz die Daten der Programme brauchen, ließ sich nicht feststellen')"; fi
      else
        # kurz anhalten, damit Datenbanken nicht mitten im Schreiben kopiert werden
        for z in "${laufend[@]}"; do
          c="${z%% *}"; rc=1
          # Lässt es sich nicht merken, wird auch nicht angehalten
          if [ -z "$MERKLISTE_KAPUTT" ] && ! printf '%s\t%s\tangefragt\t%s\n' "$c" "${z#* }" "$START" >> "$ANGEHALTEN"; then MERKLISTE_KAPUTT=1; fi
          if [ -z "$MERKLISTE_KAPUTT" ]; then
            timeout -k 2 60 docker pause "$c" >/dev/null 2> "$T/pause.log"; rc=$?
            if [ $rc = 0 ]; then DARF[$c]=1; merkliste -v c="$c" '$1 == c {$3 = "angehalten"} 1'
            # Ausdrücklich abgelehnt: Dann hat es jemand anderes angehalten oder beendet, und Restwell setzt es nicht fort. Bei jedem anderen Fehler ist das offen, der Eintrag bleibt
            elif grep -qiE 'already paused|not running|no such container' "$T/pause.log"; then merkliste -v c="$c" '$1 != c'
            else DARF[$c]=1; fi
          fi
          if [ $rc = 0 ]; then :
          elif [ "$(docker inspect -f '{{.State.Running}}' "$c" 2>/dev/null)" != false ]; then      # schreibt vielleicht weiter
            vermerken unstimmig "Docker $(docker inspect -f '{{.Name}}' "$c" 2>/dev/null | sed 's,^/,,')"
          fi
        done
        einpacken 1 "$wo" "$T/docker-volumes.tar" -C "$wo" --acls --xattrs --sort=name \
          --exclude='*.gguf' --exclude='*.safetensors' --exclude='*.ckpt' .
        rc=$?
        fortsetzen      # gelingt es nicht, versucht es ende noch einmal und meldet es
        if [ -n "$MERKLISTE_KAPUTT" ]; then docker_luecke "$(txt 'Welche Programme angehalten wurden, ließ sich nicht speichern. Prüfe mit „sudo docker ps“, ob alle laufen')"; fi
        [ $rc = 0 ] || { sag 'Docker-Volumes: tar-Fehler %s' "$rc"; exit 1; }
        date '+%F %T' > "$T/docker-stand" || exit 1
      fi
    fi
  fi
fi
# Bleiben alte Daten in der Sammlung, wird das immer gesagt, egal warum
if [ -z "${DOCKER_AUS:-}$DOCKER_GENANNT" ] && [ -e "$ZIEL/docker-volumes.tar" ] && [ ! -e "$T/docker-volumes.tar" ]; then
  docker_luecke "$(txt 'Es ist nicht mehr da oder hat keine Daten mehr')"
fi

# --- Ablage (nur root und der Sicherungsdienst können sie lesen) -------------
# Erst alles fertigstellen, und zwar in einem eigenen Ordner, dann den ganzen Ordner in einem Schritt austauschen. Es gilt also immer das vollständige Alte oder das
# vollständige Neue, auch wenn der Rechner mittendrin ausgeht. Zu jeder Sammlung gehören ihr Zeitpunkt (stand) und, ob sie vollständig ist (unvollstaendig).
# Eine Sicherung, die den Systemteil gerade liest, hält so lange die Sperre.
schritt 5 "$(txt 'zusammenstellen und ablegen')"
if [ -n "${NICHT_VERMERKT:-}" ]; then sag 'Restwell konnte sich nicht merken, was in der neuen Sammlung fehlt. Es bleibt die vorige.' >&2; exit 1; fi
tar --create --file "$T/listen.tar" -C "$L" --sort=name . || exit 1
tar --create --file "$T/deb.tar" -C "$P" --sort=name . || exit 1
NEU="$A/neu"; rm -rf "${NEU:?}"; mkdir "$NEU" || exit 1
for f in listen.tar deb.tar dateien.tar docker-volumes.tar; do      # Unverändertes nicht neu schreiben, es bekommt nur einen zweiten Namen
  if [ "$f" = docker-volumes.tar ] && [ -n "${DOCKER_AUS:-}" ]; then continue; fi      # in früheren Sicherungen bleiben sie
  if [ -e "$T/$f" ] && ! cmp -s "$T/$f" "$ZIEL/$f"; then mv "$T/$f" "$NEU/$f" || exit 1
  elif [ -e "$ZIEL/$f" ]; then ln "$ZIEL/$f" "$NEU/$f" || exit 1; fi
done
# Übernommene Docker-Daten behalten ihren eigenen Zeitpunkt. Sonst sähen alte wie frische aus. Vor Testversion 35 gab es nur den der ganzen Sammlung
if [ -e "$T/docker-stand" ]; then mv "$T/docker-stand" "$NEU/docker-stand" || exit 1
elif [ -e "$NEU/docker-volumes.tar" ]; then docker_stand > "$NEU/docker-stand" || exit 1; fi
for f in zu-gross luecken unstimmig; do      # nennt der Dienst
  if [ -s "$T/$f" ]; then sort -u "$T/$f" > "$NEU/$f" || exit 1; fi
done
if [ -n "${HALB:-}" ] || austausch_offen; then echo 1 > "$NEU/unvollstaendig" || exit 1; fi
date '+%F %T' > "$NEU/stand" || exit 1
sync -f "$NEU" || exit 1
exec 7>> "$A/sperre" || exit 1
if ! flock -w "${SPERRE_WARTEN:-120}" 7; then
  sag 'Der Systemteil wird gerade gesichert. Es bleibt beim vorigen vom %s.' "$(cat "$ZIEL/stand" 2>/dev/null)"; rm -rf "${NEU:?}"
  BELEGT=1; exit 1      # Die neue Sammlung gilt nicht, also auch kein Erfolg. Sonst stünde nirgends, dass die Sicherung danach die vorige enthält
fi
# Ein Fehler heißt nicht, dass nicht getauscht wurde: Auch das Festschreiben danach kann scheitern. Was gilt, sagt nur, welcher Ordner jetzt wo liegt
kennung() { stat -c %d:%i "$1" 2>/dev/null; }
neue="$(kennung "$NEU")" && vorige="$(kennung "$ZIEL")" || exit 1
python3 -I -c 'import sys
sys.path.insert(0, sys.argv[1])
import dateien
try:
    dateien.umbenennen(sys.argv[2], sys.argv[3], dateien.TAUSCHEN)
except dateien.Problem:
    sys.exit(3)' "$HIER" "$NEU" "$ZIEL" 2>/dev/null
rc=$?
if [ "$rc" = 3 ] && [ "$(kennung "$ZIEL")" = "$vorige" ] && [ "$(kennung "$NEU")" = "$neue" ]; then
  # Das Dateisystem kann nicht tauschen. Dann fehlt der Systemteil einen Augenblick lang, gemischt ist er nie
  rm -rf "${A:?}/alt"; mv -T "$ZIEL" "$A/alt" || exit 1
  mv -T "$NEU" "$ZIEL" || { mv -T "$A/alt" "$ZIEL"; exit 1; }
  sync "$A"; rc=$?
fi
if [ "$rc" != 0 ] || [ "$(kennung "$ZIEL")" != "$neue" ]; then      # Beide Sammlungen bleiben liegen. reste_klaeren räumt auf, sobald die Platte wieder zuverlässig schreibt
  sag 'Die neue Sammlung ließ sich nicht sicher ablegen. Restwell hat nichts gelöscht und versucht es beim nächsten Mal wieder.' >&2; exit 1
fi
exec 7>&-
rm -rf "${NEU:?}" "${A:?}/alt"      # die vorige Sammlung
sag 'System gesammelt: %s in %s' "$(du -sh "$ZIEL" | cut -f1)" "$ZIEL"
