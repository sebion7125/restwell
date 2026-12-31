#!/usr/bin/env bash
# Auf diesem Rechner, nach distribution.sh in der VM: Einstellungen zurückdrehen mit echten Neustarts, Strom weg mitten im Austausch,
# ein Austausch, der hängt (die Anmeldung muss trotzdem kommen), Reparatur, Rückgängig, mehrmals hintereinander, Ablage. Siehe docs/zurueckdrehen.md.
#   zurueckdrehen.sh NAME      VM_ORDNER wie bei vm.sh
set -uo pipefail
cd "$(dirname "$0")" || exit 1; N="${1:?}"; vm() { bash vm.sh "$@"; }; rc=0
soll() { if [[ "$2" == *"$3"* ]]; then echo "ok      $1"; else echo "FEHLER  $1: erwartet \"$3\", bekommen: ${2:0:700}"; rc=1; fi; }
# Durch cat, denn SELinux auf Fedora lässt den Systembus keine Pipe einer SSH-Verbindung weiterreichen, auch nicht die für Fehlertexte
t() { vm root "$N" "bash /root/dreh.sh $* < /dev/null 2>&1 | cat" 2>&1; }
# root kommt per SSH schon hinein, während der Austausch noch läuft. Geprüft wird erst, wenn sich jeder anmelden darf
bereit() { for _ in {1..90}; do [[ "$(t anmeldung)" == "active offen"* ]] && return; sleep 2; done; }
neustart() { vm aus "$N"; vm an "$N" || exit 1; bereit; }
vm root "$N" 'cat > /root/dreh.sh' <<'I'
[ "$(uname -n)" = testrechner ] || exit 1
set -o pipefail; export RESTWELL_SPRACHE=de; H="$(echo ~test)"; V=/usr/local/sbin/sicherung-verwalten; LIB=/usr/local/lib/sicherung; D=datensicherung-zurueckdrehen; NM=/etc/NetworkManager/system-connections
ziel="$(. /etc/sicherung/sicherung.conf; echo "${INTERN%%|*}")"
R="restic -r /var/lib/sicherung/archiv/restic-archiv --password-file /etc/sicherung/passwort --no-lock"
als() { runuser -u test -- env HOME="$H" bash -c "cd; $1"; }
stand() { als 'cat .config/kwinrc .config/katerc .config/kate/x .mozilla/firefox/p/places.sqlite Dokumente/dreh 2>&1; ls .config/kwinrulesrc 2>&1' | paste -sd ' '; cat $NM/heim.nmconnection; }
kennung() { python3 -c "import json; print(json.load(open('/etc/sicherung-ablage/schritte.json'))['liste'][${1:--1}]['nr'])"; }
case "$1" in
  vor) als 'mkdir -p .config/kate .mozilla/firefox/p Dokumente; for f in .config/kwinrc .config/katerc .config/kate/x .mozilla/firefox/p/places.sqlite Dokumente/dreh; do echo damals > $f; done; rm -f .config/kwinrulesrc'
    usermod -aG audio test; chgrp audio "$H/.config/kate/x"; chmod 640 "$H/.config/kate/x"
    mkdir -p $NM; chmod 700 $NM; echo damals-netz > $NM/heim.nmconnection; chmod 600 $NM/heim.nmconnection
    systemctl start sicherung-system; systemctl start sicherung-taeglich; systemctl show -p Result --value sicherung-taeglich
    als 'for f in .config/kwinrc .config/katerc .config/kate/x .mozilla/firefox/p/places.sqlite Dokumente/dreh; do echo heute > $f; done; echo heute > .config/kwinrulesrc; echo heute > .config/kate/dazu'; chgrp test "$H/.config/kate/x" 2>/dev/null || chgrp "$(id -g test)" "$H/.config/kate/x"; chmod 600 "$H/.config/kate/x"; echo heute-netz > $NM/heim.nmconnection ;;
  holen) # holen [exakt|behalten]
    $V zurueckdrehen-liste "$ziel" < /dev/null | cat > /root/staende.json || exit 1
    read -r id sys < <(python3 - "$LIB" <<'P'
import json, sys
sys.path.insert(0, sys.argv[1])
import zurueckdrehen as z
s = json.load(open("/root/staende.json"))
h = [x for x in s if "home" in x["tags"]][-1]["id"]
print(h, z.systemstand(s, h))
P
)
    $V zurueckdrehen-liste "$ziel" "$id" "$sys" < /dev/null | cat > /root/inhalt.json || exit 1
    python3 - "$LIB" "$H" "$id" "$sys" "${2:-exakt}" > /root/plan.json <<'P' || exit 1
import json, sys
sys.path.insert(0, sys.argv[1])
import zurueckdrehen as z
heim, stand, sysstand, modus = sys.argv[2:]
text, staende = open("/root/inhalt.json").read(), json.load(open("/root/staende.json"))
damals = z.aus_ls(text, heim)
g = z.gruppen(damals, z.heute(heim))
print([x["id"] for x in g], file=sys.stderr)
w = [x for x in g if x["id"] in ("plasma", "prog:kate", "daten:mozilla")]
listen = z.listen_aus(text)
ab = z.abweichungen(heim, w, ["netz"], {k for k, _ in damals}, listen, False)
print("Listen", "da" if listen else "fehlen", "fragen", ab["fragen"], "weg", ab["weg"], file=sys.stderr)
print(json.dumps(z.plan_machen(w, ["netz"], stand, "damals", sysstand, modus, [k for k, _ in ab["fragen"]] if modus == "behalten" else [])))
P
    $V zurueckdrehen-holen "$ziel" < /root/plan.json ;;
  benutzen) als 'echo spaeter > .config/kate/x; echo spaeter > .config/kate/spaeter; rm .config/katerc; echo spaeter >> .mozilla/firefox/p/places.sqlite'; if [ "${2:-}" = netz ]; then echo spaeter-netz > $NM/heim.nmconnection; fi ;;
  geaendert) als "python3 -I -c 'import sys; sys.path.insert(0, \"$LIB\"); import zurueckdrehen as z; e = z.register()[-1]; print(z.aenderungen(e))'" ;;
  gruppe) stat -c '%G %a' "$H/.config/kate/x" ;;
  zuerst) # zuerst sichern wie in der Oberfläche, mit echtem Helfer und Dienst. Danach nachsehen, dann etwas ändern
    was() { als "python3 -I -c 'import sys; sys.path.insert(0, \"$LIB\"); import zurueckdrehen as z; print(z.vorsicherung_auftrag([\".config/kate\"]))'"; }
    nach() { als "sicherung.sh zurueckdrehen-nachsehen <<< '{\"pfade\": [\".config/kate\"], \"auftrag\": $1}'" | python3 -c 'import json,sys; print(json.load(sys.stdin)[0])'; }
    a="$(was)"; als "sicherung.sh zurueckdrehen-sichern <<< '$a'" > /dev/null; echo "rc $?"
    nach "$a"; nach "$(was)"; als 'echo x > .config/kate/danach'; nach "$a"; als 'rm .config/kate/danach'
    systemctl start sicherung-taeglich      # eine gewöhnliche Sicherung danach bekommt das Kennzeichen nicht
    $R snapshots --json --tag vor-zurueckdrehen | grep -o '"home"' | wc -l; find /var/lib/sicherung/status -name 'vorsicherung-*' | wc -l ;;
  getrennt) # ein echtes Laufwerk im Home: nicht dabei, aber genannt, und der Stand gilt als vollständig
    truncate -s 40M /root/daten.img; mkfs.ext4 -q /root/daten.img; als 'mkdir -p Daten'; mount -o loop /root/daten.img "$H/Daten"; echo wichtig > "$H/Daten/steuer"
    systemctl start sicherung-taeglich; systemctl show -p Result --value sicherung-taeglich; grep -c "Nicht mitgesichert: $H/Daten" /var/lib/sicherung/anzeige/meldungen
    $R snapshots --latest 1 --tag home --json | grep -c unvollstaendig; umount "$H/Daten"; rmdir "$H/Daten"; rm /root/daten.img ;;
  kurz) unshare -m python3 "$H/paket/restwell-main/tests/austausch.py" einhaengen ;;      # hängt mitten im Kopieren wirklich etwas ein
  hardlink) als 'echo vorhin > .config/katerc; ln -f .config/katerc Dokumente/zweiter-name' ;;
  hartlesen) als 'cat .config/katerc Dokumente/zweiter-name' | paste -sd ' ' ;;
  hartaendern) als 'echo "woanders geändert" > Dokumente/zweiter-name' ;;
  systemlink) ln $NM/heim.nmconnection /root/zweiter-name; $V zurueckdrehen-holen "$ziel" < /root/plan.json; echo "rc $? $([ -e /etc/sicherung-ablage/wartet ] && echo da || echo weg)"
    sed 's/^{/{"hardlinks": true, /' /root/plan.json | $V zurueckdrehen-holen "$ziel" ;;
  systemnennen) $V zurueckdrehen-wechseln "$(kennung)"; echo "rc $?"; rm -f /root/zweiter-name ;;
  hartnennen) als "python3 -I -c 'import sys; sys.path.insert(0, \"$LIB\"); import zurueckdrehen as z; print(z.hardlinks(z.register()[-1]))'" ;;
  proc) # ein Prozess mit den Rechten des Benutzers in der Ablage, ein anderer Prozess des Benutzers will hinterher
    cd "$(ls -d "$H"/.local/state/sicherung/ablage/2* | head -n 1)" || exit 1
    python3 -I -c "import sys, time; sys.path.insert(0, '$LIB'); import zurueckdrehen as z; z.rechte_ablegen('test'); open('plan.json').read(); print('drin', flush=True); time.sleep(4)" & sleep 1.5
    runuser -u test -- ls "/proc/$!/cwd/" 2>&1; wait ;;
  ablage) python3 -I $LIB/zurueckdrehen.py ablage ;;
  geschuetzt) als 'ls .local/state/sicherung/ablage; rm -rf .local/state/sicherung/ablage; echo x > .local/state/sicherung/ablage/x' 2>&1; stat -c '%U %a' "$H/.local/state/sicherung/ablage"; stat -c '%U %a' "$H"/.local/state/sicherung/ablage/2* ;;
  heraus) aus="$($V zurueckdrehen-herausholen "$(kennung)")" || exit 1; als "cat '$aus/config/katerc' '$aus/config/kate/'*; stat -c %U '$aus'" | paste -sd ' ' ;;
  loeschen) aus="$($V zurueckdrehen-entfernen "$(kennung)" 2>&1)"; rc=$?; echo "$aus"; [ "$rc" != 4 ] || $V zurueckdrehen-entfernen "$(kennung)" "$(head -n 1 <<< "$aus")"; python3 -I $LIB/zurueckdrehen.py ablage ;;
  stand) stand ;;
  drin) als 'ls .config/kate .config/kwinrulesrc' 2>&1 | paste -sd ' ' ;;
  lage) python3 -I $LIB/zurueckdrehen.py lage; echo "Marke $([ -e /etc/sicherung-ablage/wartet ] && echo da || echo weg)" ;;
  anmeldung) echo "$(systemctl is-active systemd-user-sessions) $([ -e /run/nologin ] && echo gesperrt || echo offen) fehlgeschlagen: $(systemctl show -p Result --value $D)"
    systemctl show -p ExecMainStartTimestampMonotonic,ExecMainExitTimestampMonotonic $D | paste -sd ' '; systemctl show -p ActiveEnterTimestampMonotonic systemd-user-sessions ;;
  reihe) d=$(systemctl show -p ExecMainExitTimestampMonotonic --value $D); u=$(systemctl show -p ExecMainStartTimestampMonotonic --value systemd-user-sessions); [ "$d" -gt 0 ] && [ "$d" -le "$u" ] && echo "vor der Anmeldung" || echo "falsch: $d $u" ;;
  rechte) echo "$(stat -c '%U %a' $NM/heim.nmconnection) $(stat -c %a $NM) $(find "$H/.config" "$H/.mozilla" ! -user test | wc -l)"; if command -v matchpathcon > /dev/null; then matchpathcon -V $NM $NM/heim.nmconnection "$H/.config/kwinrc"; else echo verified; fi ;;
  langsam) cp -p $LIB/dateien.py /root/echt.py; sed -i 's/^def umbenennen(von, nach, wie=NICHT_ERSETZEN):$/&\n    __import__("time").sleep(2)/' $LIB/dateien.py; grep -c 'sleep(2)' $LIB/dateien.py; sync ;;
  haengt) cp -p $LIB/austausch.py /root/echt.py; sed -i 's/^    def tauschen(self, b):$/&\n        time.sleep(1000)/' $LIB/austausch.py; grep -c 'time.sleep(1000)' $LIB/austausch.py; sync ;;
  klemmt) cp -p $LIB/austausch.py /root/echt.py; sed -i -E 's/^    def (vergleichen|zuruecktauschen)\(self, b\):$/&\n        raise Problem("klemmt")/' $LIB/austausch.py; grep -c 'Problem("klemmt")' $LIB/austausch.py; sync ;;
  reparieren) $V zurueckdrehen-reparatur "${2:-}" ;;
  unklar) echo '{}' > /etc/sicherung-ablage/unklar; $V zurueckdrehen-holen "$ziel" < /root/plan.json; echo "rc $?"; systemctl start sicherung-taeglich
    echo "unvollständig: $($R snapshots --latest 1 --json --tag home,unvollstaendig,zurueckdrehen-unfertig | grep -c '"id"')"; $V zurueckdrehen-inordnung falsch 2>&1 | head -c 300; $V zurueckdrehen-inordnung "$(python3 -c "import sys; sys.path.insert(0, '$LIB'); import zurueckdrehen as z; print(z.unklar_summe())")"; ls /etc/sicherung-ablage/unklar 2>&1 ;;
  offen) ls /etc/sicherung-ablage | grep -xE 'unfertig|reparatur|wartet' || echo "nichts offen" ;;
  wiederholen) $V zurueckdrehen-nochmal ;;
  sichernoffen) systemctl start sicherung-taeglich; $R snapshots --tag home,unvollstaendig,zurueckdrehen-unfertig 2>&1 | tail -n 1 ;;
  mount) als 'mkdir -p Dokumente/anderswo; echo brief > Dokumente/anderswo/b'; mount --bind "$H/Dokumente/anderswo" "$H/.config/kate"; $V zurueckdrehen-holen "$ziel" < /root/plan.json; echo "rc $?"; umount "$H/.config/kate"; cat "$H/Dokumente/anderswo/b" ;;
  originale) echo "$(ls /etc/systemd/system/datensicherung-ablage.service 2>/dev/null | wc -l) tausch $(find "$H"/.local/state/sicherung/ablage/2*/tausch -type f 2>/dev/null | grep -c .)" ;;
  echt) for f in dateien austausch; do if head -n 5 /root/echt.py | cmp -s - <(head -n 5 $LIB/$f.py); then cp -p /root/echt.py $LIB/$f.py; fi; done; grep -cE 'sleep\(2\)|sleep\(1000\)|"klemmt"' $LIB/dateien.py $LIB/austausch.py; sync ;;
  los) systemctl start --no-block $D; systemctl start --no-block sicherung-taeglich sicherung-system sicherung-status datensicherung-auftrag@bericht; sleep "$2"; stand; systemctl is-active $D
    echo "Sicherungen: $(systemctl is-active sicherung-taeglich sicherung-system sicherung-status sicherung-bericht | paste -sd ' ')" ;;
  ausschliessen) als 'echo wichtig > .config/kate/nurhier'; printf '%s\n' "$H/.config/kwinrules*" "$H/.config/kate/nurh*" >> /etc/sicherung/ausschluss.txt; systemctl start sicherung-system; systemctl start sicherung-taeglich; systemctl show -p Result --value sicherung-taeglich
    als 'rm -f .config/kate/dazu; echo heute > .config/kate/dazu2'; sed -i '/kwinrules/d; /nurh/d' /etc/sicherung/ausschluss.txt ;;
  umlenken) als 'mv .config Dokumente/echt; ln -s Dokumente/echt .config; for f in kwinrc katerc kate/x; do echo brief > Dokumente/echt/$f; done' ;;
  umgelenkt) als 'cat Dokumente/echt/{kwinrc,katerc,kate/x}; readlink .config' | paste -sd ' ' ;;
  geradeaus) als 'rm .config; mv Dokumente/echt .config' ;;
  weg) # rückgängig oder wieder anwenden, weg [NUMMER] [bestaetigt]: Änderungen am Systemteil werden erst genannt
    aus="$($V zurueckdrehen-wechseln "$(kennung "${2:--1}")" 2>&1)"; rc=$?; echo "$aus"
    if [ "$rc" = 4 ] && [ "${3:-}" = bestaetigt ]; then $V zurueckdrehen-wechseln "$(kennung "$2")" "$(head -n 1 <<< "$aus")"; fi; echo "rc $rc" ;;
  verwerfen) $V zurueckdrehen-verwerfen ;;
  nochmal) $V zurueckdrehen-holen "$ziel" < /root/plan.json; echo "rc $?" ;;
  falsch) sed "s/\"stand\": \"[0-9a-f]*\"/\"stand\": \"$(printf '0%.0s' {1..64})\"/" /root/plan.json | $V zurueckdrehen-holen "$ziel"; echo "rc $?" ;;
  terminal) # wie ein Mensch: echtes Terminal, sudo verlangt das Passwort (distribution.sh schaltet das sonst ab)
    cat > /root/mensch.py <<'Q'
import os, pty, re, select, sys, time
antwort = [(r"Nummer: $", "1"), (r"leer = abbrechen: $", "1"), (r"\[j/N\] $", "j"), (r"(?i)passwor[dt][^\n]*: ?$", "test")]
pid, fd = pty.fork()
if pid == 0:
    os.chdir(os.path.expanduser("~test"))
    os.execvp("setpriv", ["setpriv", "--reuid=test", "--regid=test", "--init-groups", "env", "-i", "HOME=" + os.getcwd(), "USER=test", "TERM=dumb", "LANG=C.UTF-8",
                          "PATH=/usr/local/bin:/usr/bin:/bin", "RESTWELL_SPRACHE=de", "bash", "-c", "sudo -k; sicherung.sh zurueckdrehen"])
puffer, ende, gefragt = "", time.time() + 120, 0
while time.time() < ende:
    if select.select([fd], [], [], 1)[0]:
        try:
            d = os.read(fd, 4096).decode("utf-8", "replace")
        except OSError:
            break
        sys.stdout.write(d)
        puffer += d
        continue
    for m, a in antwort:
        if re.search(m, re.sub(r"\x1b\[[0-9;?]*[a-zA-Z]", "", puffer)):
            gefragt += a == "test"
            os.write(fd, (a + "\n").encode())
            puffer = ""
            break
else:
    os.kill(pid, 15)
print("rc", os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), "Passwort", "verlangt" if gefragt else "nie verlangt")
Q
    printf 'test:test\nroot:test\n' | chpasswd 2>/dev/null      # openSUSE fragt bei sudo nach dem Passwort von root
    cp -p /etc/pam.d/sudo /root/pam-sudo; sed -i '/pam_permit/d' /etc/pam.d/sudo; python3 /root/mensch.py; cp -p /root/pam-sudo /etc/pam.d/sudo ;;
  bleibt) /usr/local/sbin/sicherung-verwalten deinstallieren behalten; echo "rc $?" ;;
  reste) find "$H/.local/state/sicherung/ablage" -mindepth 1 -maxdepth 1 -type d | wc -l; find /etc/sicherung-ablage/system -mindepth 1 -maxdepth 1 -type d 2>/dev/null | wc -l ;;
  sichern) systemctl start sicherung-taeglich; $R ls latest --tag home > /root/ls; grep -c 'sicherung/ablage/2' /root/ls; grep -c 'Dokumente/dreh$' /root/ls; tar -tf /var/lib/sicherung-system/fertig/dateien.tar | grep -c '^etc/sicherung-ablage' ;;
esac
I
DAMALS="damals damals damals damals heute ls: "; HEUTE="heute heute heute heute heute .config/kwinrulesrc"
soll "Laufwerk nur kurz während des Kopierens eingehängt: abgelehnt" "$(t kurz)" "alles in Ordnung"
soll "Sicherung" "$(t vor)" success
a="$(t holen)"; echo "$a" | head -n 4; soll "geholt und vorgemerkt" "$a" "Bereit. Ausgetauscht wird beim nächsten Neustart"; soll "Neueres erkannt, keine Rückfrage" "$a" "Listen da fragen [] weg ['.config/kate/dazu', '.config/kwinrulesrc']"
soll "noch nichts geändert" "$(t stand)" "$HEUTE"; soll "zweimal vormerken geht nicht" "$(t nochmal)" "schon etwas vorgemerkt"
soll "verwerfen" "$(t verwerfen; t lage)" "Marke weg"; soll "Verworfenes ist weg" "$(t reste | paste -sd ' ')" "0 0"; soll "wieder vormerken" "$(t nochmal)" "rc 0"
neustart
a="$(t stand)"; soll "ausgetauscht, Dokumente nicht" "$a" "$DAMALS"; soll "Systemteil" "$a" damals-netz; soll "Programmordner genau wie damals" "$(t drin | tail -n 1 | tr -d '\n')." ": x."
soll "Meldung" "$(t lage)" "Zurückgedreht: KDE Plasma"; soll "Reihenfolge" "$(t reihe)" "vor der Anmeldung"; a="$(t rechte)"; soll "Rechte" "$a" "root 600 700 0"; soll "Kennzeichen" "$a" verified
soll "Kennzeichen ohne Fehler gesetzt" "$([[ "$(t lage)" == *Zugriffsschutz* ]] && echo Warnung || echo gut)" gut; soll "weitere Gruppe und Rechte wie damals" "$(t gruppe)" "audio 640"
a="$(t geschuetzt)"; soll "Ablage gehört dem System" "$a" "root 700"; soll "der Benutzer kommt nicht hinein" "$a" "/ablage'"; soll "und kann nichts löschen" "$(t reste | paste -sd ' ')" "1 1"
soll "Ablage nicht im Archiv, auch nicht der Systemteil" "$(t sichern | paste -sd " ")" "0 1 0"; soll "Zuerst sichern: im Archiv nachgesehen" "$(t zuerst | paste -sd ' ')" "rc 0 Gesichert Nicht bestätigt Nicht alles gesichert 1 0"
soll "eigenes Laufwerk im Home wird genannt" "$(t getrennt | paste -sd ' ')" "success 1 0";  soll "noch nichts geändert seitdem" "$(t geaendert)" "[]"
t benutzen netz; a="$(t geaendert)"; soll "Änderungen seitdem werden genannt" "$a" "('.config/kate/spaeter', 'neu'), ('.config/kate/x', 'geändert'), ('.config/katerc', 'gelöscht')"; soll "auch in Firefox" "$a" "('.mozilla/firefox/p/places.sqlite', 'geändert')"
a="$(t weg)"; soll "Änderung am WLAN wird zuerst genannt" "$a" "heim.nmconnection"; soll "ohne Bestätigung nichts vorgemerkt" "$(t lage)" "Marke weg"
soll "rückgängig vormerken" "$(t weg -1 bestaetigt)" "Vorgemerkt."; neustart
a="$(t stand)"; soll "rückgängig, auch Gelöschtes" "$a" "$HEUTE"; soll "Systemteil rückgängig" "$a" heute-netz; soll "Meldung rückgängig" "$(t lage)" "Rückgängig gemacht"; soll "auch das Neuere ist wieder da" "$(t drin)" "dazu x"; soll "Rechte wie vorher" "$(t gruppe)" " 600"
soll "die Änderungen liegen in der Ablage" "$(t heraus)" "spaeter spaeter test"
soll "Wieder anwenden vormerken" "$(t weg)" "Vorgemerkt."; neustart; a="$(t stand)"; soll "wieder angewendet, samt Änderungen" "$a" "spaeter-netz"; soll "auch im Programmordner" "$(t drin)" "spaeter x"
soll "wieder rückgängig" "$(t weg)" "Vorgemerkt."; neustart; soll "wie vorher" "$(t stand)" "$HEUTE"
a="$(t originale)"; echo "        $a"; soll "nichts löscht Originale von selbst" "$([[ "$a" == "0 tausch "[1-9]* ]] && echo da)" da; soll "Stand fehlt im Archiv" "$(t falsch)" "rc 1"; soll "gescheitertes Holen hinterlässt nichts" "$(t reste | paste -sd ' ') $(t lage)" "4 4 Rückgängig gemacht"
# Die zweite Sicherung des Tages hat die erste ersetzt, deshalb den Plan neu machen
soll "noch einmal" "$(t sichern; t vor > /dev/null; t holen)" "Bereit. "; soll "die früheren Einträge bleiben" "$(t reste | paste -sd ' ')" "5 5"
soll "verlangsamt" "$(t langsam)" 1; a="$(t los 7)"; echo "        mitten drin: ${a//$'\n'/ }"; soll "Austausch läuft noch" "$a" activating
soll "Sicherungen warten so lange" "$a" "Sicherungen: inactive inactive inactive inactive"
vm qmp "$N" '{"execute":"quit"}' > /dev/null; sleep 2; vm an "$N" || exit 1; bereit
a="$(t stand)"; soll "Strom weg: fortgesetzt" "$a" "$DAMALS"; soll "Strom weg: Systemteil" "$a" damals-netz; soll "Strom weg: Meldung" "$(t lage)" "Zurückgedreht: "
soll "der ältere Schritt lässt sich nicht mehr anwenden" "$(t weg 0)" "Seitdem wurde an denselben Einstellungen"
soll "nach dem Stromausfall: nichts geändert" "$(t geaendert)" "[]"
t echt; t weg -1 bestaetigt > /dev/null; soll "hängt" "$(t haengt)" 1; s=$SECONDS; neustart
a="$(t anmeldung)"; soll "hängt: Anmeldung kommt trotzdem" "$a" "active offen"; echo "        $((SECONDS - s)) s, ${a//$'\n'/ }"; a="$(t lage)"; soll "hängt: Meldung" "$a" "es ist alles wie vorher"; soll "hängt: keine Vormerkung mehr" "$a" "Marke weg"
soll "hängt: nichts kaputt" "$(t stand)" "$DAMALS"; t echt; soll "noch einmal versuchen" "$(t wiederholen)" "Vorgemerkt."; neustart; soll "danach alles wie vorher" "$(t stand)" "$HEUTE"
# Austausch und Rückweg klemmen beide: Reparatur, auf beiden Wegen
for womit in "" kopie; do
  soll "vor der Reparatur: vormerken" "$(t holen)" "Bereit. "; soll "klemmt" "$(t klemmt)" 2; neustart; soll "Anmeldung kommt trotzdem" "$(t anmeldung)" "active offen"; soll "Reparatur nötig" "$(t lage)" "Reparatur nötig"
  if [ "$womit" = kopie ]; then      # Auch der Reparaturversuch scheitert, danach muss trotzdem der Zustand von ganz am Anfang kommen
    soll "Reparaturversuch vormerken" "$(t reparieren kopie)" "Vorgemerkt. Repariert"; neustart; soll "Reparaturversuch gescheitert: weiter Reparatur nötig" "$(t lage)" "Reparatur nötig"
  fi
  t echt; soll "bis dahin ist anderes gesperrt" "$(t nochmal)" "noch eine Reparatur nötig"; a="$(t sichernoffen)"; soll "Sicherung ist gekennzeichnet" "$a" " snapshots"; echo "        $a"
  soll "Reparatur vormerken ${womit:-nochmal}" "$(t reparieren $womit)" "Vorgemerkt. Repariert"; neustart; soll "repariert: alles wie vorher" "$(t stand)" "$HEUTE"; soll "repariert: Meldung" "$(t lage)" "Repariert"
  soll "repariert: nichts mehr offen" "$(t offen)" "nichts offen"; t vor > /dev/null
done
a="$(t unklar)"; soll "unklarer Zustand: erst bestätigen" "$a" "rc 1"; soll "bis dahin ist die Sicherung gekennzeichnet" "$a" "unvollständig: 1"; soll "bestätigt" "$a" "Bestätigt."; soll "Marke ist weg" "$a" "unklar'"
soll "neuer Plan" "$(t holen; t verwerfen)" "Verworfen."; a="$(t mount)"; soll "Laufwerk im betroffenen Ordner: abgelehnt" "$a" "rc 1"; soll "mit diesem Grund" "$a" "Laufwerk"; soll "Laufwerk unberührt" "$a" brief
a="$(t terminal)"; soll "im Terminal" "$a" "Bereit. Ausgetauscht"; soll "im Terminal mit Passwort" "$a" "rc 0 Passwort verlangt"
soll "nicht deinstallieren, solange etwas vorgemerkt ist" "$(t bleibt)" "Es wurde nichts entfernt"; soll "zum Schluss verwerfen" "$(t verwerfen; t lage)" "Marke weg"
soll "Einstellung war ausgeschlossen: sichern" "$(t ausschliessen)" success; a="$(t holen)"; soll "danach wird gefragt, nach dem Neuen nicht" "$a" "fragen [('.config/kate/nurhier', 'war von der Sicherung ausgeschlossen'), ('.config/kwinrulesrc', 'war von der Sicherung ausgeschlossen')] weg ['.config/kate/dazu2']"
neustart; soll "genau wie gesichert" "$(t drin)" ".config/kate: dazu x"; soll "vormerken" "$(t weg)" "Vorgemerkt."; neustart; soll "rückgängig: Ausgeschlossenes wieder da" "$(t drin)" ".config/kwinrulesrc  .config/kate: dazu2 nurhier x"
soll "auf Wunsch behalten" "$(t holen behalten)" "Bereit. "; soll "die Mischung steht da" "$(t lage)" "Alt und Neu sind also gemischt"; neustart; soll "Ausgeschlossenes blieb, Neueres nicht" "$(t drin)" ".config/kwinrulesrc  .config/kate: dazu nurhier x"
# Zweimal hintereinander, dann rückwärts
t benutzen; soll "zweites Mal darüber" "$(t holen)" "Bereit. "; neustart; soll "wieder der gesicherte Stand" "$(t stand)" "heute heute heute heute"; soll "zuerst das Letzte" "$(t weg -2)" "Zuerst ist ein anderer Schritt an der Reihe"
soll "ein Schritt zurück" "$(t weg)" "Vorgemerkt."; neustart; soll "samt dem, was dazwischen geändert war" "$(t stand)" "spaeter"; soll "noch einer" "$(t weg -2)" "Vorgemerkt."; neustart; soll "ganz am Anfang" "$(t drin)" "dazu2 nurhier x"
a="$(t loeschen; t reste)"; soll "gelöscht wird nur, was man auswählt" "$a" "Gelöscht."; soll "das Aktive bleibt" "$(t drin)" "dazu2 nurhier x"
soll "andere Programme kommen auch über /proc nicht hinein" "$(t proc)" "Permission denied"
# Ein zweiter Name für eine Datei (Hardlink)
a="$(t systemlink)"; soll "Hardlink am WLAN: erst warnen" "$a" "Gemeinsam genutzte Dateien erkannt"; soll "mit Namen, nichts vorgemerkt" "$a" "rc 4 weg"; soll "nach Bestätigung" "$a" "Bereit. "
neustart; a="$(t systemnennen)"; soll "auch vor dem Rückgängigmachen" "$a" '"/etc/NetworkManager/system-connections/heim.nmconnection", "hardlink"'; soll "Rückgängig wartet auf Bestätigung" "$a" "rc 4"
t hardlink; soll "Hardlink: zurückgedreht" "$(t holen)" "Bereit. "; neustart; soll "Hardlink: zurückgedreht, anderer Name unberührt" "$(t hartlesen)" "heute vorhin"
soll "Hardlink wird genannt" "$(t hartnennen)" "['.config/katerc']"; t hartaendern; soll "Hardlink: rückgängig" "$(t weg -1 bestaetigt)" "Vorgemerkt."; neustart
soll "Hardlink: hier gilt der alte Inhalt, dort der neue" "$(t hartlesen)" "vorhin woanders geändert"
soll "noch einmal vormerken" "$(t holen)" "Bereit. "
t umlenken; neustart; soll "Verknüpfung auf Dokumente: abgelehnt" "$(t lage)" "Verknüpfung auf einen anderen Ordner"; soll "Dokumente unberührt" "$(t umgelenkt)" "brief brief brief Dokumente/echt"
soll "keine Vormerkung übrig" "$(t lage)" "Marke weg"; t geradeaus
echo "ENDE rc $rc"; exit "$rc"
