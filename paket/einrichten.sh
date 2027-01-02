#!/bin/bash -p
# Root-Teil von install.sh. Aufruf: einrichten.sh BENUTZER WECKEN AUTOMATIK SSH_ORDNER SPRACHE
# (ein neues restic-Passwort kommt über stdin, leer = keins)
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C.UTF-8
umask 022
WER="$1"; WECKEN="$2"; AUTOMATIK="$3"; SSH="$4"; SPRACHE="${5:-de}"
# Auf einem schon eingerichteten Rechner gilt, was dort eingestellt ist
if [ ! -e /etc/sicherung/sprache ] && [ ! -e /etc/sicherung/sicherung.conf ]; then export RESTWELL_SPRACHE="$SPRACHE"; fi
# shellcheck source=texte.sh
source ./texte.sh
# shellcheck source=gemeinsam.sh
source ./gemeinsam.sh
[ "$(id -u)" -eq 0 ] || { sag 'nur als root'; exit 1; }
HEIM="$(getent passwd "$WER" | cut -d: -f6)"; GRUPPE="$(id -gn "$WER")"
[ -d "$HEIM" ] && [ "$WER" != root ] || { sag 'Unbekannter Benutzer: %s' "$WER"; exit 1; }
KONF=/etc/sicherung; LIB=/usr/local/lib/sicherung; VAR=/var/lib/sicherung; ALT="$HEIM/.config/sicherung"
STAND="$HEIM/.local/state/sicherung"
read -r NEUES_PASSWORT || true
# Immer nur eine Installation. Die Sperre gilt bis zum Ende dieses Skripts
exec 7>> /run/restwell-einrichten
flock -n 7 || { sag 'Restwell wird gerade schon installiert oder aktualisiert. Warte bitte, bis das fertig ist. Hier wurde nichts geändert.'; exit 1; }

# --- Wenn der Platz ausgeht oder der Strom -----------------------------------------------------------
# Zuerst wird alles vollständig danebengelegt: der ganze Programmordner als $NEU, alles andere als DATEI.neu. Dann tauscht umschalten() den Ordner in einem Schritt. Vorher gilt
# überall noch die bisherige Fassung, danach die neue, und abschliessen.sh benennt den Rest um, notfalls nach einem Stromausfall beim nächsten Hochfahren
NEU="$LIB.neu"; ARBEIT="$(mktemp -d)"; BEREIT=(); declare -A SOLL=() MODUS=(); ORDNER=(); ORDNER_SUMMEN=""; ORDNER_RECHTE=""; VORZEITIG=""; TAKT=""
NR=""; umgeschaltet() { [ -n "$NR" ] && [ "$(stat -c %i "$LIB" 2>/dev/null)" = "$NR" ]; }      # Gilt schon der Ordner dieses Updates?
wert() {   # Prüfsumme des Inhalts, bei einer Verknüpfung ihres Ziels, in WERT
  WERT=""; if [ -L "$1" ]; then WERT="$(readlink "$1" | sha256sum)"; else WERT="$(sha256sum < "$1")"; fi 2>/dev/null || { WERT=""; return 1; }
  WERT="${WERT%% *}"
}
ende() {
  local rc=$? z
  if [ ! -e "$LIB" ] && [ -e "$LIB.alt" ]; then mv -T "$LIB.alt" "$LIB"; fi
  if ! umgeschaltet; then for z in "${BEREIT[@]}"; do rm -f "$z.neu"; done; fi
  bash -p ./abschliessen.sh reste
  rm -f "${KONF:?}/sprache.neu"
  rm -rf "${ARBEIT:?}"
  if [ "$rc" != 0 ]; then platz_da 50 /usr/local /etc /var/lib "${TMPDIR:-/tmp}" || true; fi
  if [ -n "$TAKT" ] && systemctl is-enabled --quiet sicherung-cloud-takt.timer 2>/dev/null; then systemctl start sicherung-cloud-takt.timer || true; fi
}
trap ende EXIT
trap 'exit 130' INT TERM HUP
if [ ! -e "$LIB" ] && [ -e "$LIB.alt" ]; then mv -T "$LIB.alt" "$LIB"; fi      # Der Strom fiel genau im Austausch aus
# Auch ein Update, das schon umgeschaltet hatte, zuerst zu Ende bringen. Ist davon etwas verloren gegangen, hilft nur, alles noch einmal ganz einzurichten. Bis dahin bleibt Restwell gesperrt
if [ -e "$LIB/unfertig" ] && ! bash -p ./abschliessen.sh; then sag 'Ein früheres Update wurde unterbrochen und ließ sich nicht zu Ende bringen. Restwell wird deshalb jetzt noch einmal vollständig eingerichtet.'; fi
ganz() {   # ganz QUELLE ZIEL: eine einzelne Datei mit ihren Rechten ablegen, vollständig oder gar nicht
  rm -f "$2.neu"      # Rest eines Stromausfalls
  if cp -p "$1" "$2.neu" && sync "$2.neu" && mv -fT "$2.neu" "$2"; then return 0; fi
  rm -f "$2.neu"; return 1
}
geheim() {   # geheim QUELLE ZIEL: dasselbe, lesbar nur für root und den Dienst
  if install -o root -g sicherung -m 640 "$1" "$2.neu" && sync "$2.neu" && mv -fT "$2.neu" "$2"; then return 0; fi
  rm -f "$2.neu"; return 1
}

# --- Niemand sonst arbeitet mit Restwell ------------------------------------------------------------
# Ab hier bis nach dem Umschalten. Jeder Auftrag hält dieselbe Sperre bis zu seinem Ende, und wer jetzt beginnen will, wartet. So bekommt keiner mittendrin Programme einer
# anderen Fassung, und keine Einstellung geht verloren, die jemand während der Vorbereitung ändert. Nur ein Upload darf weiterlaufen, er kann Tage dauern (siehe dienst.sh).
# Aufträge bis Testversion 37 kennen die Sperre nicht, deshalb wird auch systemd gefragt
beschaeftigt() {   # Rückgabe 0: es läuft etwas, 1: nichts, 2: ließ sich nicht feststellen
  local l rc=0
  l="$(auftraege 'sicherung-*.service' datensicherung-zurueckdrehen.service)" || return 2
  if [ "$(printf '%s\n' "$l" | grep -cvE '^$|^sicherung-cloud\.service$|aufgewacht')" != 0 ]; then return 0; fi
  l="$(pgrep -af '^/bin/bash -p (/usr/local/lib/sicherung/(verwalten|helfer)\.sh|/usr/local/sbin/sicherung-(verwalten|helfer))')" || rc=$?
  if [ "$rc" -gt 1 ]; then return 2; fi
  [ "$(printf '%s\n' "$l" | grep -cvE '^$| starten cloud *$')" != 0 ]      # Der wartet nur auf den Upload
}
allein() {
  local gesagt="" rc bis=$((SECONDS + ${ALLEIN_WARTEN:-600}))
  exec 8>> /run/restwell-umschalten || return 1
  while true; do
    if flock -w 2 8; then
      rc=0; beschaeftigt || rc=$?
      if [ "$rc" = 1 ]; then return 0; fi
      flock -u 8      # Was gerade erst beginnen will, käme sonst nie zum Ende
    fi
    [ "$SECONDS" -lt "$bis" ] || return 1
    if [ -z "$gesagt" ]; then sag 'Restwell arbeitet gerade noch an etwas anderem. Das Update wartet, bis das fertig ist, höchstens 10 Minuten ...'; gesagt=1; fi
    sleep 2
  done
}
allein || { sag 'Es läuft noch etwas anderes von Restwell, oder es ließ sich nicht feststellen. Das Update wurde deshalb nicht eingeschaltet, es läuft alles weiter wie vor diesem Versuch. Versuche es später noch einmal.'; exit 1; }

VORHER=""; if [ -e "$KONF/sicherung.conf" ]; then VORHER="$(sha256sum < "$KONF/sicherung.conf")"; fi

# --- Einstellungen aus Fassung 18 und älter: erst auf einer Kopie umstellen -----------------------
# Klappt das nicht eindeutig, hört das Update hier auf, bevor irgendetwas geändert ist. Läuft nebenher
# noch ein Upload, stört ihn das nicht: Er hat seine Einstellungen schon beim Start gelesen.
UMGESTELLT=""
if [ -e "$KONF/sicherung.conf" ] && ! grep -q '^QUELLEN=(' "$KONF/sicherung.conf"; then
  UMGESTELLT="$ARBEIT/umgestellt"
  python3 -I konfig.py "$KONF/sicherung.conf" umstellen "$UMGESTELLT" \
    || { sag 'Es wurde nichts geändert, Fassung 18 läuft weiter wie bisher.'; exit 1; }
  wert "$UMGESTELLT"; UMGESTELLT_SUMME="$WERT"
fi
# Der Takt darf nicht mitten im Austausch der Programme loslaufen. dienste.sh schaltet ihn wieder ein.
systemctl stop sicherung-cloud-takt.timer 2>/dev/null || true
TAKT=an      # auch nach einem Fehler, siehe ende

# --- Der Dienstbenutzer: kein Login, kein Passwort, keine Gruppen -------------
# useradd gibt es überall, adduser bedeutet je nach Distribution etwas anderes
dienstbenutzer() { useradd --system --user-group --no-create-home --home-dir "$1" --shell /usr/sbin/nologin "$2"; }
if ! getent passwd sicherung >/dev/null; then
  dienstbenutzer "$VAR" sicherung
fi
# Eigener Benutzer für Befehle per Telegram: gehört zu nichts und darf nichts
if ! getent passwd sicherung-bot >/dev/null; then
  dienstbenutzer /nonexistent sicherung-bot
fi
chown root:sicherung /run/restwell-umschalten; chmod 640 /run/restwell-umschalten      # Der Dienst muss sie sehen, sonst niemand
install -d -o root -g root -m 755 "$VAR"
install -d -o sicherung -g sicherung -m 700 "$VAR/status" "$VAR/cache" "$VAR/probe" "$VAR/rclone"
install -d -o sicherung -g "$GRUPPE" -m 2750 "$VAR/anzeige"
[ -e "$VAR/anzeige/meldungen" ] || install -o sicherung -g "$GRUPPE" -m 640 /dev/null "$VAR/anzeige/meldungen"
install -d -o root -g root -m 755 "$KONF"
install -d -o root -g root -m 700 "$KONF/.paket"
# Die Sprache gilt für Oberfläche, Terminal und Berichte. Wer schon eingerichtet ist, behält Deutsch, bis er sie umstellt.
if [ ! -e "$KONF/sprache" ]; then
  if [ -e "$KONF/sicherung.conf" ] || [ -e "$ALT/sicherung.conf" ]; then SPRACHE=de; fi
  [[ "$SPRACHE" =~ ^[a-z]{2,3}(_[A-Z]{2})?$ ]] || SPRACHE=de
  echo "$SPRACHE" > "$KONF/sprache.neu"; chmod 644 "$KONF/sprache.neu"; mv -f "$KONF/sprache.neu" "$KONF/sprache"
fi

# --- Programme: gehören root -------------------------------------------------
# Erst alles in einen neuen Ordner. Ein laufender Upload arbeitet mit seiner alten dienst.sh weiter, bash liest das Skript nämlich nach und nach.
hinlegen() {   # hinlegen RECHTE DATEI ZIEL: für alles außerhalb des Programmordners. Gültig wird es erst mit dem Umschalten
  # Die Prüfsumme kommt von der Vorlage. Umgeschaltet wird nur, wenn dann noch genau das daliegt
  BEREIT+=("$3"); wert "$2"; SOLL[$3]="$WERT"; MODUS[$3]="$1"; install -m "$1" "$2" "$3.neu"
}
einlegen() {   # einlegen RECHTE ORDNER DATEI...: in den neuen Programmordner, ORDNER leer oder mit / am Ende. Was dort liegen muss, steht danach in ORDNER_RECHTE und ORDNER_SUMMEN
  local m="$1" o="$2" z summen; shift 2
  summen="$(sha256sum -- "$@")"; install -m "$m" "$@" "$NEU/$o"
  while IFS= read -r z; do
    ORDNER+=("$o${z##*[ /]}"); ORDNER_SUMMEN+="${z%%  *}  $o${z##*[ /]}"$'\n'; ORDNER_RECHTE+="$m $o${z##*[ /]}"$'\n'
  done < <(printf '%s\n' "$summen")
}
rm -rf --one-file-system "$NEU"
install -d -o root -g root -m 755 "$NEU" "$NEU/gesperrt" "$NEU/sprachen" "$NEU/paket" "$NEU/paket/gesperrt" "$NEU/paket/sprachen"
einlegen 644 sprachen/ sprachen/*.po
einlegen 755 "" abschliessen.sh antwort.sh dienst.sh dienste.sh helfer.sh sammeln.sh sicherung.sh verwalten.sh wiederherstellen.sh deinstallieren.sh \
  eingabe.py oberflaeche.py einrichtung.py assistent.py passwort.py update.py
einlegen 644 "" sprache.py texte.sh gemeinsam.sh auffaellig.py fortschritt.py konfig.py einstellen.py benutzer.py zurueckdrehen.py austausch.py dateien.py schritte.py rechner.py staendewahl.py \
  etappen.py netz.py sitzung.py botschaft.py haertung.conf LIESMICH.md
einlegen 644 gesperrt/ gesperrt/LIESMICH.txt
# Kopie des ganzen Pakets, damit es nach einer Wiederherstellung gleich da ist und sich eine unfertige Einrichtung auch ohne Netz wiederholen lässt
dateien=(); for f in *; do if [ -f "$f" ]; then dateien+=("$f"); fi; done; einlegen 644 paket/ "${dateien[@]}"
einlegen 644 paket/gesperrt/ gesperrt/LIESMICH.txt
einlegen 644 paket/sprachen/ sprachen/*.po sprachen/*.md
if [ -n "$UMGESTELLT" ]; then
  if [ ! -e "$KONF/sicherung.conf.fassung-18.bak" ]; then ganz "$KONF/sicherung.conf" "$KONF/sicherung.conf.fassung-18.bak"; fi
fi
# Die drei Befehle verweisen nur auf den Programmordner. So wechseln sie mit ihm die Fassung
for z in helfer:/usr/local/sbin/sicherung-helfer verwalten:/usr/local/sbin/sicherung-verwalten sicherung:/usr/local/bin/sicherung.sh; do
  printf '#!/bin/bash%s\n# Restwell. Das eigentliche Programm liegt im Ordner unten\nexec %s/%s.sh "$@"\n' "$([ "${z%%:*}" = sicherung ] || echo ' -p')" "$LIB" "${z%%:*}" > "$ARBEIT/befehl"
  hinlegen 755 "$ARBEIT/befehl" "${z#*:}"
done
install -d -m 755 /usr/local/share/applications
cat > "$ARBEIT/sicherung.desktop" <<U
[Desktop Entry]
Type=Application
Name=Restwell
GenericName=Backup
GenericName[de]=Datensicherung
Comment=View and start backups, restore files
Comment[de]=Sicherungen ansehen, starten und Dateien zurückholen
Exec=/usr/local/bin/sicherung-oberflaeche
Icon=drive-harddisk
Categories=System;Utility;
Keywords=Backup;Datensicherung;Sicherung;restic;Wiederherstellen;Restore;
U
hinlegen 644 "$ARBEIT/sicherung.desktop" /usr/local/share/applications/sicherung.desktop
BEREIT+=(/usr/local/bin/sicherung-oberflaeche); ln -sfT "$LIB/oberflaeche.py" /usr/local/bin/sicherung-oberflaeche.neu
wert /usr/local/bin/sicherung-oberflaeche.neu; SOLL[/usr/local/bin/sicherung-oberflaeche]="$WERT"

# --- Einstellungen --------------------------------------------------------------
nur_zuweisungen() {   # sicherung.conf wird auch von root gelesen, darf also keine Befehle enthalten
  python3 -I - "$1" <<'PY'
import re, sys
wert = r'"(?:[^"`$\\]|\$[A-Za-z_]+)*"'
wort = rf'(?:{wert}|[\w./:=+@%,-]+)'
gut = [r'\s*(#.*)?', rf'[A-Za-z_]+=({wort})?\s*(#.*)?', rf'[A-Za-z_]+=\((\s*{wort})*\s*\)?\s*(#.*)?',
       rf'\s*{wert}\s*(#.*)?', r'\)\s*(#.*)?']
# Diese Namen würden das Verhalten von bash selbst ändern
tabu = r'(PATH|IFS|BASH\w*|ENV|LD_\w*|PYTHON\w*|KONF|LIB|RUN|EXT|HELFER|SUID|SGID)='
schlecht = [f"  Zeile {n}: {z}" for n, z in enumerate(open(sys.argv[1], encoding="utf-8").read().split("\n"), 1)
            if not any(re.fullmatch(g, z) for g in gut) or re.match(tabu, z)]
if schlecht:
    sys.exit("In sicherung.conf sind nur einfache Zuweisungen erlaubt. Bitte ändern:\n" + "\n".join(schlecht))
PY
}
# Beim ersten Mal deine bisherigen Einstellungen aus ~/.config/sicherung übernehmen
if [ ! -e "$KONF/sicherung.conf" ] && [ -e "$ALT/sicherung.conf" ]; then
  t="$ARBEIT/uebernahme"
  sed -e "s|\$HOME\b|$HEIM|g" -e '/^PASSWORTDATEI=/d' -e '/^EXTERN_MNT=/d' "$ALT/sicherung.conf" > "$t"
  printf '\nBENUTZER="%s"\n' "$WER" >> "$t"
  nur_zuweisungen "$t"
  python3 -I konfig.py "$t" umstellen "$t.neu"; if [ -s "$t.neu" ]; then t="$t.neu"; fi
  for f in ausschluss.txt trotzdem-sichern.txt container.txt cloud.txt cloud.env; do
    if [ -f "$ALT/$f" ]; then install -m 640 "$ALT/$f" "$ARBEIT/alt"; ganz "$ARBEIT/alt" "$KONF/$f"; sag 'übernommen: %s' "$f"; fi
    if [ -f "$ALT/.paket/$f" ]; then install -m 600 "$ALT/.paket/$f" "$ARBEIT/alt"; ganz "$ARBEIT/alt" "$KONF/.paket/$f"; fi
  done
  # Zuletzt: Ist sie da, gilt die Übernahme als erledigt, und was noch fehlte, käme aus den Vorlagen
  chmod 644 "$t"; ganz "$t" "$KONF/sicherung.conf"; sag 'übernommen: sicherung.conf'
fi
# Vorhandene Dateien werden nie ersetzt, auch dann nicht, wenn sie noch genau so aussehen, wie sie
# einmal mitgeliefert wurden: Die Vorlagen im Repo sind neutral, und wer eine Liste aus einer früheren
# Fassung unverändert benutzt, würde sonst beim Update seine Auswahl verlieren.
for f in sicherung.conf ausschluss.txt trotzdem-sichern.txt container.txt cloud.txt system-ausnahmen.txt cloud.env; do
  neu="$ARBEIT/$f"; sed -e "s|~HOME~|$HEIM|g" -e "s|~BENUTZER~|$WER|g" "$f" > "$neu"
  alt="$KONF/.paket/$f"
  if [ "$f" = sicherung.conf ]; then   # die Köderdatei gehört in den Ordner, den es hier wirklich gibt
    # heimordner lässt keine Zeichen durch, die in dieser Datei etwas ausführen könnten
    ORT="$(heimordner "$HEIM" DOCUMENTS Dokumente)" ALTORT="$HEIM/Dokumente" awk '
      {i = index($0, "\"" ENVIRON["ALTORT"] "/!Koeder"); if (i) $0 = substr($0, 1, i) ENVIRON["ORT"] substr($0, i + 1 + length(ENVIRON["ALTORT"]))} 1' "$neu" > "$neu.2"
    mv "$neu.2" "$neu"
  fi
  if [ "$f" = cloud.txt ]; then     # auf einem englischen System heißen die Ordner Documents, Pictures und Desktop
    for o in "DOCUMENTS Dokumente" "PICTURES Bilder" "DESKTOP Schreibtisch"; do
      ORT="$(heimordner "$HEIM" $o)" ALTORT="$HEIM/${o#* }" awk '$0 == ENVIRON["ALTORT"] {$0 = ENVIRON["ORT"]} 1' "$neu" > "$neu.2"; mv "$neu.2" "$neu"
    done
  fi
  # Neu auf einem Gerät mit Akku: Hochladen nur am Netzteil und nicht über das Handy
  if [ "$f" = sicherung.conf ] && [ ! -e "$KONF/$f" ] && grep -qx Battery /sys/class/power_supply/*/type 2>/dev/null; then
    sed -i -e 's/^CLOUD_AKKU="ja"/CLOUD_AKKU="nein"/' -e 's/^CLOUD_GETAKTET="ja"/CLOUD_GETAKTET="nein"/' "$neu"
  fi
  da="$KONF/$f"; if [ "$f" = sicherung.conf ] && [ -n "$UMGESTELLT" ]; then da="$UMGESTELLT"; fi      # umgestellt gilt sie erst mit den neuen Programmen
  if [ ! -e "$KONF/$f" ]; then ganz "$neu" "$KONF/$f"; sag 'angelegt: %s' "$KONF/$f"      # nie halb, sonst gälte der Rest beim nächsten Mal als deine Liste
  elif ! cmp -s "$neu" "$KONF/$f"; then sag 'behalten: deine %s' "$f"; fi
  if [ "$f" = sicherung.conf ]; then   # neue Einstellungen ergänzen, vorhandene nicht anfassen
    # Die Datei, die gerade gilt, bleibt unberührt. Auch die ergänzte gilt erst mit dem Umschalten, und nur, wenn bis dahin niemand etwas geändert hat
    cp -p "$da" "$ARBEIT/ergaenzt"; if [ -z "$VORHER" ]; then VORHER="$(sha256sum < "$ARBEIT/ergaenzt")"; fi
    if [ -n "$UMGESTELLT" ]; then wert "$ARBEIT/ergaenzt"; [ "$WERT" = "$UMGESTELLT_SUMME" ]; fi      # noch genau das, was die Umstellung ergab
    zeilen="$(grep -E '^[A-Za-z_]+=([^(]|$|\(.*\))' "$neu")"
    while IFS= read -r z; do
      if ! grep -q "^${z%%=*}=" "$ARBEIT/ergaenzt"; then printf '%s\n' "$z" >> "$ARBEIT/ergaenzt"; sag 'ergänzt: %s' "${z%%=*}"; fi
    done < <(printf '%s\n' "$zeilen")
    if [ -n "$UMGESTELLT" ] || [ "$(sha256sum < "$ARBEIT/ergaenzt")" != "$VORHER" ]; then hinlegen 644 "$ARBEIT/ergaenzt" "$KONF/$f"; fi
  fi
  ganz "$neu" "$alt"
done
EINSTELLUNGEN="$KONF/sicherung.conf"; if [ -n "${SOLL[$KONF/sicherung.conf]:-}" ]; then EINSTELLUNGEN+=.neu; fi
nur_zuweisungen "$EINSTELLUNGEN"
chown root:root "$KONF"/*.conf "$KONF"/*.txt; chmod 644 "$KONF"/*.conf "$KONF"/*.txt

# --- Geheimnisse: nur für root und den Dienst lesbar -----------------------------
if [ -s "$ALT/passwort" ] && [ ! -s "$KONF/passwort" ]; then
  geheim "$ALT/passwort" "$KONF/passwort"; sag 'übernommen: restic-Passwort'
elif [ -s "$ALT/passwort" ] && ! cmp -s "$ALT/passwort" "$KONF/passwort"; then
  sag 'In ~/.config/sicherung und /etc/sicherung liegen verschiedene Passwörter. Bitte erst klären.'; exit 1
elif [ -n "$NEUES_PASSWORT" ]; then
  # Ein halbes Passwort sähe aus wie ein richtiges
  if ! ( umask 077; printf '%s\n' "$NEUES_PASSWORT" > "$KONF/passwort.neu" && sync "$KONF/passwort.neu" && mv -f "$KONF/passwort.neu" "$KONF/passwort" ); then rm -f "$KONF/passwort.neu"; exit 1; fi
fi
unset NEUES_PASSWORT
[ -s "$KONF/passwort" ] || sag 'Noch kein restic-Passwort, das legt der Assistent fest.'
if [ -f "$ALT/telegram.env" ] && [ ! -e "$KONF/telegram.env" ]; then
  if grep -qvE '^TELEGRAM_(TOKEN|CHAT)=[A-Za-z0-9:_-]+$' "$ALT/telegram.env"; then
    sag 'telegram.env sieht unerwartet aus, bitte neu einrichten: sicherung.sh telegram'
  else geheim "$ALT/telegram.env" "$KONF/telegram.env"; sag 'übernommen: Telegram'; fi
fi
if [ -f "$SSH/config" ] && [ ! -e "$KONF/ssh/config" ]; then
  install -d -o root -g sicherung -m 750 "$KONF/ssh"
  for f in schluessel known_hosts config; do geheim "$SSH/$f" "$KONF/ssh/$f"; done      # config zuletzt, sie heißt: fertig übernommen
  sag 'übernommen: Zugang zur Storage Box'
fi
for f in passwort telegram.env cloud.env cloud.env.bak rclone.conf; do
  if [ -e "$KONF/$f" ]; then chown root:sicherung "$KONF/$f"; chmod 640 "$KONF/$f"; fi
done
# Nach einer Wiederherstellung kann die Nummer des Dienstbenutzers eine andere sein
if [ -d "$KONF/ssh" ]; then chown -R root:sicherung "$KONF/ssh"; chmod 750 "$KONF/ssh"; chmod 640 "$KONF/ssh"/*; fi

# --- Bisheriger Zustand (wann zuletzt gesichert, offener Alarm usw.) -------------
if [ -d "$STAND" ] && [ ! -e "$VAR/status/uebernommen" ]; then
  for f in "$STAND"/zuletzt-* "$STAND"/aufgeraeumt-* "$STAND"/platz-extern-* "$STAND"/{cloud-angelegt,erinnert,koeder.sha256,telegram-offen}; do
    if [ -f "$f" ] && [ ! -L "$f" ]; then cp -p "$f" "$VAR/status/"; fi
  done
  if [ -f "$STAND/alarm" ] && [ ! -L "$STAND/alarm" ]; then cp "$STAND/alarm" "$VAR/anzeige/alarm"; fi
  touch "$VAR/status/uebernommen"
fi
# Ein laufender Upload legt hier ständig Dateien an und ab, verschwundene stören nicht
chown -R sicherung:sicherung "$VAR/status" "$VAR/cache" 2>/dev/null || true
find "$VAR/anzeige" -type f -exec chown "sicherung:$GRUPPE" {} + -exec chmod 640 {} + 2>/dev/null || true

# --- Laufwerke, die beim Anmelden eingehängt werden --------------------------------
H="$(sed -n 's/^INTERN="[^"|]*|\(\/[^"|]*\)|.*/\1/p' "$EINSTELLUNGEN")"      # Einhängepunkt der internen Platte
if [ -f "$HEIM/.local/bin/mount-platten.sh" ] && [ ! -e "$KONF/laufwerke" ]; then
  if zeilen="$(python3 -I mount_anpassen.py liste "$HEIM/.local/bin/mount-platten.sh" "$H" "$(id -u "$WER")" "$(id -g sicherung)")"; then
    printf '%s\n' "$zeilen" > "$ARBEIT/laufwerke"; ganz "$ARBEIT/laufwerke" "$KONF/laufwerke"
    sag 'Diese Laufwerke darf mount-platten.sh ohne sudo-Passwort einhängen:'; cut -d'|' -f1,2 "$KONF/laufwerke" | sed 's/^/  /'
  fi
fi
if [ -e "$KONF/laufwerke" ]; then
  # Die Nummer der Gruppe kann sich nach einer Wiederherstellung geändert haben
  sed -i "s/gid=[0-9]*,umask=007/gid=$(id -g sicherung),umask=007/" "$KONF/laufwerke"
  chown root:root "$KONF/laufwerke"; chmod 644 "$KONF/laufwerke"
fi

# --- sudo-Regel: ohne Passwort nur der Helfer ---------------------------------------
regel="$ARBEIT/sudo"
echo "$WER ALL=(root) NOPASSWD: /usr/local/sbin/sicherung-helfer" > "$regel"
visudo -cf "$regel" >/dev/null || { sag 'sudo-Regel ungültig, abgebrochen'; exit 1; }
chmod 440 "$regel"; ganz "$regel" /etc/sudoers.d/sicherung      # Eine halbe Regel kann sudo ganz lahmlegen. Namen mit Punkt liest sudo nicht

# --- SELinux (Fedora und Verwandte) ---------------------------------------------------
# haertung.conf verdeckt dem Dienst /etc/shadow und /etc/gshadow. Dafür muss systemd dort etwas darüberhängen dürfen, was die
# Vorgaben von Fedora verbieten. Die Regel erlaubt nur das Verdecken, kein Lesen. Entfernen: sudo semodule -r restwell
if command -v selinuxenabled >/dev/null && selinuxenabled && [[ "$(semodule -l)" != *restwell* ]]; then
  regel="$(mktemp -d)"; echo '(allow init_t shadow_t (file (mounton)))' > "$regel/restwell.cil"
  semodule -i "$regel/restwell.cil" || sag 'Die SELinux-Regel ließ sich nicht eintragen. Die Sicherung startet dann vermutlich nicht.'
  rm -rf "${regel:?}"
fi

# --- Dienste ----------------------------------------------------------------------
# Zeitplan: beim ersten Mal nach den Antworten in install.sh, danach zählt die Datei
# (ändern in der Oberfläche unter "Einstellungen")
if [ -n "$WECKEN" ]; then
  printf 'TAEGLICH=%s\nZEIT=05:00\nWECKEN=%s\nCLOUD=%s\nCLOUDZEIT=05:10\nBERICHT=%s\nBERICHTSTAG=Sun\nBERICHTSZEIT=18:00\n' \
    "$AUTOMATIK" "$WECKEN" "$AUTOMATIK" "$AUTOMATIK" > "$ARBEIT/zeitplan"
  ganz "$ARBEIT/zeitplan" "$KONF/zeitplan"
fi
chown root:root "$KONF/zeitplan"; chmod 644 "$KONF/zeitplan"

# --- Umschalten --------------------------------------------------------------------
# Die Dienste gehören zur neuen Fassung, also auch bereitlegen. Stimmt im Zeitplan etwas nicht, hört es hier auf, und die bisherige Fassung läuft weiter
if ! RESTWELL_EINSTELLUNGEN="$EINSTELLUNGEN" "$NEU/dienste.sh" "$WER" bereitlegen > "$ARBEIT/dienste"; then
  rm -f /etc/systemd/system/{sicherung,datensicherung}-*.neu
  sag 'Die Dienste von Restwell ließen sich nicht einrichten. Es läuft alles weiter wie vor diesem Versuch. Deine Einstellungen und Archive sind unversehrt.'; exit 1
fi
zeilen="$(cat "$ARBEIT/dienste")"; n=0
while IFS= read -r z; do
  if [[ "$z" == ganz\ * ]]; then break; fi
  BEREIT+=("${z#*  }"); SOLL[${z#*  }]="${z%%  *}"; MODUS[${z#*  }]=644; n=$((n + 1))
done < <(printf '%s\n' "$zeilen")
if [ "${zeilen##*$'\n'}" != "ganz $n" ]; then
  rm -f /etc/systemd/system/{sicherung,datensicherung}-*.neu
  sag 'Die Dienste von Restwell ließen sich nicht einrichten. Es läuft alles weiter wie vor diesem Versuch. Deine Einstellungen und Archive sind unversehrt.'; exit 1
fi
# Dieser Dienst hilft nach einem Stromausfall, deshalb muss es ihn schon vorher geben. Ohne etwas Unfertiges tut er nichts
f=/etc/systemd/system/datensicherung-abschliessen.service
mv -fT "$f.neu" "$f"; VORZEITIG="$f"; systemctl daemon-reload; systemctl enable --quiet datensicherung-abschliessen.service
umschalten() {
  local nr bisher z da alle=() erwartet="" rechte=""
  # Erst nachsehen, ob noch alles so daliegt, wie es hingelegt wurde. Fehlt etwas oder ist es beschädigt, wird gar nicht umgeschaltet. Dass am Ziel schon etwas steht, genügt
  # nicht, das ist das Bisherige. Die eine Ausnahme ist der Dienst, der schon vorher eingerichtet wurde
  for z in "${BEREIT[@]}"; do
    da="$z.neu"; if [ "$z" = "$VORZEITIG" ]; then da="$z"; fi
    if [ -L "$da" ]; then wert "$da" && [ "$WERT" = "${SOLL[$z]}" ] || return 1
    else alle+=("$da"); erwartet+="${SOLL[$z]}  $da"$'\n'; rechte+="${MODUS[$z]} $da"$'\n'; fi
  done
  # Genauso der Programmordner selbst: jede Datei, mit Inhalt und Rechten. Ohne das Recht zum Ausführen startete kein Dienst
  [ "$(cd "$NEU" && sha256sum -- "${ORDNER[@]}")" = "${ORDNER_SUMMEN%$'\n'}" ] && [ "$(cd "$NEU" && stat -c '%a %n' -- "${ORDNER[@]}")" = "${ORDNER_RECHTE%$'\n'}" ] || return 1
  [ "$(stat -c '%a %n' "${alle[@]}")" = "${rechte%$'\n'}" ] || return 1
  [ "$(sha256sum "${alle[@]}")" = "${erwartet%$'\n'}" ] || return 1
  if [ -n "${SOLL[$KONF/sicherung.conf]:-}" ]; then echo "${VORHER%% *}" > "$NEU/conf-vorher" || return 1; fi      # für abschliessen.sh: was galt, als die neue entstand
  { for z in "${BEREIT[@]}"; do printf '%s  %s\n' "${SOLL[$z]}" "$z" || return 1; done; echo ganz; } > "$NEU/unfertig" && echo "$WER" > "$NEU/dienste-offen" \
    && sync -f "$NEU" && sync -f /etc/systemd/system && sync -f "$KONF" && sync -f /usr/local/bin || return 1
  nr="$(stat -c %i "$NEU")" && [ -n "$nr" ] || return 1; NR="$nr"
  if [ ! -e "$LIB" ]; then mv -T "$NEU" "$LIB"; return; fi
  # Nach dem Tausch liegt das Bisherige gleich unter dem Namen, den es behält. Ein Upload, der es noch benutzt, merkt nichts davon
  bisher="$LIB.bisher-$(stat -c %i "$LIB")"; rm -rf --one-file-system "$bisher"; mv -T "$NEU" "$bisher" || return 1; NEU="$bisher"
  python3 -Ic 'import sys
sys.path.insert(0, sys.argv[1]); sys.dont_write_bytecode = True
import dateien
dateien.umbenennen(sys.argv[2], sys.argv[3], dateien.TAUSCHEN)' "$PWD" "$NEU" "$LIB" 2>/dev/null || true
  if [ "$(stat -c %i "$LIB")" = "$nr" ]; then return 0; fi      # Was gilt, sagt der Ordner selbst, nicht die Rückgabe
  # Dieses Dateisystem kann nicht tauschen. Dann in zwei Schritten, mit einem winzigen Augenblick dazwischen
  rm -rf --one-file-system "$LIB.alt"; mv -T "$LIB" "$LIB.alt" || return 1
  if ! mv -T "$NEU" "$LIB"; then mv -T "$LIB.alt" "$LIB"; return 1; fi
  sync; mv -T "$LIB.alt" "$NEU" || true      # liegt jetzt wie nach einem Tausch
}
# Aufträge bis Testversion 37 hält die Sperre nicht auf. Hat inzwischen einer begonnen, warten, bis er fertig ist. Beginnt genau jetzt noch einer, hält abschliessen.sh ihn fest
if [ -e "$LIB/dienst.sh" ] && ! grep -q restwell-umschalten "$LIB/dienst.sh"; then
  bis=$((SECONDS + ${ALLEIN_WARTEN:-600}))
  while rc=0; beschaeftigt || rc=$?; [ "$rc" != 1 ]; do
    if [ "$SECONDS" -ge "$bis" ]; then sag 'Es läuft noch etwas anderes von Restwell, oder es ließ sich nicht feststellen. Das Update wurde deshalb nicht eingeschaltet, es läuft alles weiter wie vor diesem Versuch. Versuche es später noch einmal.'; exit 1; fi
    sleep 2
  done
fi
if [ -n "$VORHER" ] && [ "$(sha256sum < "$KONF/sicherung.conf")" != "$VORHER" ]; then      # sonst ginge die Änderung verloren
  sag 'Während des Updates wurden Einstellungen geändert. Das Update wurde deshalb nicht eingeschaltet, und deine Änderung gilt. Starte das Update noch einmal.'; exit 1
fi
umschalten || { sag 'Die neuen Programme ließen sich nicht einschalten. Es läuft alles weiter wie vor diesem Versuch. Deine Einstellungen und Archive sind unversehrt.'; exit 1; }
# Dieser Ordner verdeckt vielleicht gerade das Archiv der internen Platte (helfer.sh). Er soll derselbe bleiben
if [ -d "$NEU/gesperrt" ]; then
  python3 -Ic 'import sys
sys.path.insert(0, sys.argv[1]); sys.dont_write_bytecode = True
import dateien
dateien.umbenennen(sys.argv[2], sys.argv[3], dateien.TAUSCHEN)' "$PWD" "$NEU/gesperrt" "$LIB/gesperrt" 2>/dev/null && mv -f "$NEU/gesperrt/LIESMICH.txt" "$LIB/gesperrt/" || true
fi
if ! RESTWELL_UMSCHALTEN=gehalten "$LIB/abschliessen.sh"; then
  sag 'Die neue Fassung ist da, aber noch nicht ganz eingeschaltet. Bis dahin wird nichts gesichert. Starte den Rechner neu, dann holt Restwell den Rest nach.'; exit 1
fi
BEREIT=(); exec 8>&-      # Aufträge dürfen wieder beginnen
for f in "$KONF/sicherung.conf.deine"*; do
  [ -e "$f" ] || continue
  sag 'Während eines Updates wurden Einstellungen geändert. Es gelten die von vor der Änderung. Deine geänderten liegen in %s. Trage die Änderung in Restwell unter „Einstellungen“ noch einmal ein und lösche dann diese Datei.' "$f"
done
if [ -n "$UMGESTELLT" ]; then sag 'umgestellt: sicherung.conf (die alte Datei bleibt als sicherung.conf.fassung-18.bak)'; fi
# Vor den Diensten: Blieb mit Testversion 31 ein Austausch von Einstellungen halb stehen, dürfen sie davon keine alten Sicherungsstände löschen
python3 -I "$LIB/zurueckdrehen.py" uebernahme || sag 'Früher Zurückgedrehtes ließ sich nicht übernehmen. Es bleibt liegen, und Restwell versucht es beim nächsten Neustart noch einmal.'
# Klappt das nicht ganz, bleibt dienste-offen liegen. Dann holt es der nächste Neustart nach, und install.sh meldet es am Ende
if "$LIB/dienste.sh" "$WER"; then TAKT=""; else sag 'Der Zeitplan ließ sich nicht ganz einrichten, siehe oben.'; fi
# Reste früherer Fassungen
rm -f /usr/local/sbin/sicherung-platte.sh /usr/local/sbin/sicherung-neue-platte.sh \
  /usr/local/sbin/sicherung-system.sh /usr/local/sbin/sicherung-eingabe.py /etc/sicherung-platten
sag 'Sammle den Systemteil, das kann ein paar Minuten dauern ...'
SCHRITTE=/var/lib/sicherung-system/schritt; rm -f "$SCHRITTE"; gezeigt=0
schritte_zeigen() {   # alle neuen Zeilen, denn manche Schritte dauern kürzer als eine Pause unten
  local z=(); if [ -e "$SCHRITTE" ]; then mapfile -t z < "$SCHRITTE"; fi
  while [ "$gezeigt" -lt "${#z[@]}" ]; do echo "  ${z[$gezeigt]}"; gezeigt=$((gezeigt + 1)); done
}
systemctl start sicherung-system.service & auftrag=$!
while kill -0 "$auftrag" 2>/dev/null; do schritte_zeigen; sleep 0.3; done
schritte_zeigen
wait "$auftrag" || sag 'Die Systemeinstellungen ließen sich jetzt nicht einsammeln. Gab es schon welche, gelten die weiter, und Restwell versucht es in der nächsten Nacht wieder. Den Grund zeigt dieser Befehl im Terminal: journalctl -u sicherung-system'
sag 'Lese den Zustand der Sicherungen ...'
systemctl start sicherung-status.service || sag 'Fehlgeschlagen: journalctl -u sicherung-status'
# Python legt beim Einrichten Zwischendateien an, die hier root gehören. Der Benutzer soll den Ordner löschen können.
rm -rf ./__pycache__
