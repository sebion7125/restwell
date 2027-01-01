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

# --- Wenn der Platz ausgeht -----------------------------------------------------------------------
# Alles wird zuerst vollständig danebengelegt und dann nur noch umbenannt. Scheitert das Schreiben, gilt überall noch das Bisherige
ARBEIT="$(mktemp -d)"; BEREIT=(); TAKT=""
ende() {
  local rc=$? z
  for z in "${BEREIT[@]}"; do rm -f "$z.neu"; done
  rm -f "${KONF:?}/sprache.neu"
  rm -rf "${ARBEIT:?}"
  if [ "$rc" != 0 ]; then platz_da 50 /usr/local /etc /var/lib "${TMPDIR:-/tmp}" || true; fi
  if [ -n "$TAKT" ] && systemctl is-enabled --quiet sicherung-cloud-takt.timer 2>/dev/null; then systemctl start sicherung-cloud-takt.timer || true; fi
}
trap ende EXIT
ganz() {   # ganz QUELLE ZIEL: eine einzelne Datei mit ihren Rechten ablegen, vollständig oder gar nicht
  if cp -p "$1" "$2.neu" && sync "$2.neu" && mv -fT "$2.neu" "$2"; then return 0; fi
  rm -f "$2.neu"; return 1
}
geheim() {   # geheim QUELLE ZIEL: dasselbe, lesbar nur für root und den Dienst
  if install -o root -g sicherung -m 640 "$1" "$2.neu" && sync "$2.neu" && mv -fT "$2.neu" "$2"; then return 0; fi
  rm -f "$2.neu"; return 1
}

# --- Einstellungen aus Fassung 18 und älter: erst auf einer Kopie umstellen -----------------------
# Klappt das nicht eindeutig, hört das Update hier auf, bevor irgendetwas geändert ist. Läuft nebenher
# noch ein Upload, stört ihn das nicht: Er hat seine Einstellungen schon beim Start gelesen.
UMGESTELLT=""
if [ -e "$KONF/sicherung.conf" ] && ! grep -q '^QUELLEN=(' "$KONF/sicherung.conf"; then
  UMGESTELLT="$ARBEIT/umgestellt"
  python3 -I konfig.py "$KONF/sicherung.conf" umstellen "$UMGESTELLT" \
    || { sag 'Es wurde nichts geändert, Fassung 18 läuft weiter wie bisher.'; exit 1; }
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
# Erst alle daneben schreiben, dann alle umbenennen: So gibt es nie alte und neue Programme durcheinander, nur weil der Platz ausging.
# Ein laufender Upload arbeitet mit seiner alten dienst.sh weiter, bash liest das Skript nämlich nach und nach.
hinlegen() {   # hinlegen RECHTE DATEI ... ZIEL (ZIEL mit / am Ende = Ordner). Gültig wird es erst unten
  local rechte="$1" ziel="${*: -1}" f z; shift
  while [ $# -gt 1 ]; do
    f="$1"; shift; z="$ziel"; if [[ "$ziel" == */ ]]; then z="$ziel${f##*/}"; fi
    BEREIT+=("$z"); install -m "$rechte" "$f" "$z.neu"
  done
}
install -d -o root -g root -m 755 "$LIB" "$LIB/gesperrt" "$LIB/sprachen" "$LIB/paket" "$LIB/paket/gesperrt" "$LIB/paket/sprachen"
hinlegen 644 sprachen/*.po "$LIB/sprachen/"; hinlegen 644 sprache.py texte.sh "$LIB/"      # zuerst, die anderen brauchen sie
hinlegen 755 antwort.sh dienst.sh dienste.sh sammeln.sh wiederherstellen.sh deinstallieren.sh eingabe.py oberflaeche.py einrichtung.py assistent.py passwort.py update.py "$LIB/"
hinlegen 644 gemeinsam.sh auffaellig.py fortschritt.py konfig.py einstellen.py benutzer.py zurueckdrehen.py austausch.py dateien.py schritte.py rechner.py staendewahl.py etappen.py netz.py sitzung.py botschaft.py haertung.conf LIESMICH.md "$LIB/"
hinlegen 644 gesperrt/LIESMICH.txt "$LIB/gesperrt/"
# Kopie des ganzen Pakets, damit es nach einer Wiederherstellung gleich da ist
for f in *; do if [ -f "$f" ]; then hinlegen 644 "$f" "$LIB/paket/"; fi; done
hinlegen 644 gesperrt/LIESMICH.txt "$LIB/paket/gesperrt/"
hinlegen 644 sprachen/*.po "$LIB/paket/sprachen/"
if [ -n "$UMGESTELLT" ]; then
  if [ ! -e "$KONF/sicherung.conf.fassung-18.bak" ]; then ganz "$KONF/sicherung.conf" "$KONF/sicherung.conf.fassung-18.bak"; fi
  hinlegen 644 "$UMGESTELLT" "$KONF/sicherung.conf"
fi
hinlegen 755 helfer.sh /usr/local/sbin/sicherung-helfer
hinlegen 755 verwalten.sh /usr/local/sbin/sicherung-verwalten
hinlegen 755 sicherung.sh /usr/local/bin/sicherung.sh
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
hinlegen 644 "$ARBEIT/sicherung.desktop" /usr/local/share/applications/
# Ab hier gelten die neuen Programme. Umbenennen braucht keinen Platz. Nur die Fassung kommt ganz zuletzt: Bricht vorher etwas ab,
# bietet die Suche nach Updates diese noch einmal an, statt zu sagen, es gebe nichts Neueres
sync -f "$LIB"; sync -f "$KONF"
for z in "${BEREIT[@]}"; do if [ "$z" != "$LIB/paket/fassung" ]; then mv -fT "$z.neu" "$z"; fi; done
BEREIT=("$LIB/paket/fassung")
ln -sf "$LIB/oberflaeche.py" /usr/local/bin/sicherung-oberflaeche
if [ -n "$UMGESTELLT" ]; then sag 'umgestellt: sicherung.conf (die alte Datei bleibt als sicherung.conf.fassung-18.bak)'; fi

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
  if [ ! -e "$KONF/$f" ]; then ganz "$neu" "$KONF/$f"; sag 'angelegt: %s' "$KONF/$f"      # nie halb, sonst gälte der Rest beim nächsten Mal als deine Liste
  elif ! cmp -s "$neu" "$KONF/$f"; then sag 'behalten: deine %s' "$f"; fi
  if [ "$f" = sicherung.conf ]; then   # neue Einstellungen ergänzen, vorhandene nicht anfassen
    cp -p "$KONF/$f" "$ARBEIT/ergaenzt"
    while IFS= read -r z; do
      if ! grep -q "^${z%%=*}=" "$ARBEIT/ergaenzt"; then printf '%s\n' "$z" >> "$ARBEIT/ergaenzt"; sag 'ergänzt: %s' "${z%%=*}"; fi
    done < <(grep -E '^[A-Za-z_]+=([^(]|$|\(.*\))' "$neu")
    if ! cmp -s "$ARBEIT/ergaenzt" "$KONF/$f"; then ganz "$ARBEIT/ergaenzt" "$KONF/$f"; fi
  fi
  ganz "$neu" "$alt"
done
nur_zuweisungen "$KONF/sicherung.conf"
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
H="$(sed -n 's/^INTERN="[^"|]*|\(\/[^"|]*\)|.*/\1/p' "$KONF/sicherung.conf")"      # Einhängepunkt der internen Platte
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
# Vor den Diensten: Blieb mit Testversion 31 ein Austausch von Einstellungen halb stehen, dürfen sie davon keine alten Sicherungsstände löschen
python3 -I "$LIB/zurueckdrehen.py" uebernahme || sag 'Früher Zurückgedrehtes ließ sich nicht übernehmen. Es bleibt liegen, und Restwell versucht es beim nächsten Neustart noch einmal.'
rc=0; "$LIB/dienste.sh" "$WER" || rc=$?
if [ "$rc" = 3 ]; then sag 'Der Zeitplan ließ sich nicht ganz einrichten, siehe oben.'
elif [ "$rc" != 0 ]; then sag 'Die Dienste von Restwell ließen sich nicht einrichten, es gelten noch die bisherigen. Deine Einstellungen und Archive sind unversehrt.'; exit 1; fi
TAKT=""; sync -f "$KONF"; mv -fT "$LIB/paket/fassung.neu" "$LIB/paket/fassung"; BEREIT=()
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
wait "$auftrag" || sag 'Fehlgeschlagen: journalctl -u sicherung-system'
sag 'Lese den Zustand der Sicherungen ...'
systemctl start sicherung-status.service || sag 'Fehlgeschlagen: journalctl -u sicherung-status'
# Python legt beim Einrichten Zwischendateien an, die hier root gehören. Der Benutzer soll den Ordner löschen können.
rm -rf ./__pycache__
