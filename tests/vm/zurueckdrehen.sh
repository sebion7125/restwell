#!/usr/bin/env bash
# Auf diesem Rechner, nach distribution.sh in der VM: Einstellungen zurückdrehen mit echten Neustarts, Strom weg mitten im Austausch,
# ein Austausch, der hängt (die Anmeldung muss trotzdem kommen), und Rückgängigmachen.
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
als() { runuser -u test -- env HOME="$H" bash -c "cd; $1"; }
stand() { als 'cat .config/kwinrc .config/katerc .config/kate/x .mozilla/firefox/p/places.sqlite Dokumente/dreh 2>&1; ls .config/kwinrulesrc 2>&1' | paste -sd ' '; cat $NM/heim.nmconnection; }
case "$1" in
  vor) als 'mkdir -p .config/kate .mozilla/firefox/p Dokumente; for f in .config/kwinrc .config/katerc .config/kate/x .mozilla/firefox/p/places.sqlite Dokumente/dreh; do echo damals > $f; done; rm -f .config/kwinrulesrc'
    mkdir -p $NM; chmod 700 $NM; echo damals-netz > $NM/heim.nmconnection; chmod 600 $NM/heim.nmconnection
    systemctl start sicherung-system; systemctl start sicherung-taeglich; systemctl show -p Result --value sicherung-taeglich
    als 'for f in .config/kwinrc .config/katerc .config/kate/x .mozilla/firefox/p/places.sqlite Dokumente/dreh; do echo heute > $f; done; echo heute > .config/kwinrulesrc; echo heute > .config/kate/dazu'; echo heute-netz > $NM/heim.nmconnection ;;
  holen) $V zurueckdrehen-liste "$ziel" < /dev/null | cat > /root/staende.json || exit 1
    id="$(python3 -c 'import json; print([s for s in json.load(open("/root/staende.json")) if "home" in s["tags"]][-1]["id"])')"
    $V zurueckdrehen-liste "$ziel" "$id" < /dev/null | cat > /root/inhalt.json || exit 1
    python3 - "$LIB" "$H" "$id" > /root/plan.json <<'P' || exit 1
import json, sys
sys.path.insert(0, sys.argv[1])
import zurueckdrehen as z
heim, stand = sys.argv[2:]
g = z.gruppen(z.aus_ls(open("/root/inhalt.json").read(), heim), z.heute(heim))
print([x["id"] for x in g], file=sys.stderr)
w = [x for x in g if x["id"] in ("plasma", "prog:kate", "daten:mozilla")]
print(json.dumps(z.plan_machen(w, ["netz"], stand, "damals", z.systemstand(json.load(open("/root/staende.json")), stand))))
P
    $V zurueckdrehen-holen "$ziel" < /root/plan.json ;;
  stand) stand ;;
  drin) als 'ls .config/kate .config/kwinrulesrc' 2>&1 | paste -sd ' ' ;;
  lage) python3 -I $LIB/zurueckdrehen.py lage; echo "Marke $([ -e /etc/sicherung/zurueck/wartet ] && echo da || echo weg)" ;;
  anmeldung) echo "$(systemctl is-active systemd-user-sessions) $([ -e /run/nologin ] && echo gesperrt || echo offen) fehlgeschlagen: $(systemctl show -p Result --value $D)"
    systemctl show -p ExecMainStartTimestampMonotonic,ExecMainExitTimestampMonotonic $D | paste -sd ' '; systemctl show -p ActiveEnterTimestampMonotonic systemd-user-sessions ;;
  reihe) d=$(systemctl show -p ExecMainExitTimestampMonotonic --value $D); u=$(systemctl show -p ExecMainStartTimestampMonotonic --value systemd-user-sessions); [ "$d" -gt 0 ] && [ "$d" -le "$u" ] && echo "vor der Anmeldung" || echo "falsch: $d $u" ;;
  rechte) echo "$(stat -c '%U %a' $NM/heim.nmconnection) $(stat -c %a $NM) $(find "$H/.config" "$H/.mozilla" ! -user test | wc -l)"; if command -v matchpathcon > /dev/null; then matchpathcon -V $NM $NM/heim.nmconnection "$H/.config/kwinrc"; else echo verified; fi ;;
  langsam) cp -p $LIB/zurueckdrehen.py /root/echt.py; sed -i 's/^    umbenennen(von, nach)$/    umbenennen(von, nach); time.sleep(2)/' $LIB/zurueckdrehen.py; grep -c 'time.sleep(2)' $LIB/zurueckdrehen.py; sync ;;
  haengt) cp -p $LIB/zurueckdrehen.py /root/echt.py; sed -i 's/^def tauschen(ort, richtung):$/&\n    time.sleep(1000)/' $LIB/zurueckdrehen.py; grep -c 'time.sleep(1000)' $LIB/zurueckdrehen.py; sync ;;
  echt) cp -p /root/echt.py $LIB/zurueckdrehen.py; sync ;;
  los) systemctl start --no-block $D; systemctl start --no-block sicherung-taeglich sicherung-system sicherung-status datensicherung-auftrag@bericht; sleep "$2"; stand; systemctl is-active $D
    echo "Sicherungen: $(systemctl is-active sicherung-taeglich sicherung-system sicherung-status sicherung-bericht | paste -sd ' ')" ;;
  ausschliessen) als 'echo wichtig > .config/kate/nurhier'; printf '%s\n' "$H/.config/kwinrules*" "$H/.config/kate/nurh*" >> /etc/sicherung/ausschluss.txt; systemctl start sicherung-system; systemctl start sicherung-taeglich; systemctl show -p Result --value sicherung-taeglich
    als 'rm -f .config/kate/dazu; echo heute > .config/kate/dazu2'; sed -i '/kwinrules/d; /nurh/d' /etc/sicherung/ausschluss.txt ;;
  loeschen) als 'rm .config/kate/nurhier .config/kate/dazu2' ;;
  umlenken) als 'mv .config Dokumente/echt; ln -s Dokumente/echt .config; for f in kwinrc katerc kate/x; do echo brief > Dokumente/echt/$f; done' ;;
  umgelenkt) als 'cat Dokumente/echt/{kwinrc,katerc,kate/x}; readlink .config' | paste -sd ' ' ;;
  geradeaus) als 'rm .config; mv Dokumente/echt .config' ;;
  weg) $V zurueckdrehen-rueckgaengig ;;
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
  reste) als 'ls .local/state/sicherung/zurueck | wc -l'; find /etc/sicherung/zurueck -mindepth 1 -maxdepth 1 -type d | wc -l ;;
  sichern) systemctl start sicherung-taeglich; restic -r /var/lib/sicherung/archiv/restic-archiv --no-lock ls latest --tag home 2>/dev/null | grep -c 'zurueck/.*/neu/' ;;
esac
I
DAMALS="damals damals damals damals heute ls: "; HEUTE="heute heute heute heute heute .config/kwinrulesrc"
soll "Sicherung" "$(t vor)" success
a="$(t holen)"; echo "$a" | head -n 3; soll "geholt und vorgemerkt" "$a" "Bereit. Ausgetauscht wird beim nächsten Neustart"
soll "noch nichts geändert" "$(t stand)" "$HEUTE"; soll "zweimal vormerken geht nicht" "$(t nochmal)" "schon etwas vorgemerkt"
soll "verwerfen" "$(t verwerfen; t lage)" "Marke weg"; soll "wieder vormerken" "$(t nochmal)" "rc 0"
neustart
a="$(t stand)"; soll "ausgetauscht, Dokumente nicht" "$a" "$DAMALS"; soll "Systemteil" "$a" damals-netz; a="$(t drin)"
soll "Dazugekommenes im Programmordner bleibt, einzelne Datei des Desktops nicht" "$a" "dazu x"; soll "das steht auch da" "$(t lage)" "bleiben wie sie sind"
soll "Meldung" "$(t lage)" "Zurückgedreht: KDE Plasma"; soll "Reihenfolge" "$(t reihe)" "vor der Anmeldung"; a="$(t rechte)"; soll "Rechte" "$a" "root 600 700 0"; soll "Kennzeichen" "$a" verified
soll "Zwischenordner nicht im Archiv" "$(t sichern)" 0
soll "rückgängig vormerken" "$(t weg)" "macht es rückgängig"; neustart
a="$(t stand)"; soll "rückgängig" "$a" "$HEUTE"; soll "Systemteil rückgängig" "$a" heute-netz; soll "Meldung rückgängig" "$(t lage)" "Rückgängig gemacht"
soll "Stand fehlt im Archiv" "$(t falsch)" "rc 1"; soll "gescheitertes Holen hinterlässt nichts" "$(t reste | paste -sd ' ') $(t lage)" "1 1 Rückgängig gemacht"
# Die zweite Sicherung des Tages hat die erste ersetzt, deshalb den Plan neu machen
soll "noch einmal" "$(t holen)" "Bereit. "; soll "alte Zwischenordner weg" "$(t reste | paste -sd ' ')" "1 1"
soll "verlangsamt" "$(t langsam)" 1; a="$(t los 7)"; echo "        mitten drin: ${a//$'\n'/ }"; soll "Austausch läuft noch" "$a" activating
soll "Sicherungen warten so lange" "$a" "Sicherungen: inactive inactive inactive inactive"
vm qmp "$N" '{"execute":"quit"}' > /dev/null; sleep 2; vm an "$N" || exit 1; bereit
a="$(t stand)"; soll "Strom weg: fortgesetzt" "$a" "$DAMALS"; soll "Strom weg: Systemteil" "$a" damals-netz; soll "Strom weg: Meldung" "$(t lage)" "Zurückgedreht: "
t echt; t weg > /dev/null; soll "hängt" "$(t haengt)" 1; s=$SECONDS; neustart
echo "        Neustart mit hängendem Austausch: $((SECONDS - s)) s"
a="$(t anmeldung)"; soll "hängt: Anmeldung kommt trotzdem" "$a" "active offen"; echo "        $((SECONDS - s)) s, ${a//$'\n'/ }"; soll "hängt: Meldung" "$(t lage)" "nächste Neustart versucht es noch einmal"
soll "hängt: nichts kaputt" "$(t stand)" "$DAMALS"
for _ in 1 2 3; do neustart; done
soll "nach drei Versuchen aufgegeben" "$(t lage)" "aufgegeben"; soll "keine Vormerkung mehr" "$(t lage)" "Marke weg"
t echt; soll "danach rückgängig" "$(t weg)" "macht es rückgängig"; neustart; soll "danach alles wie vorher" "$(t stand)" "$HEUTE"
a="$(t terminal)"; soll "im Terminal" "$a" "Bereit. Ausgetauscht"; soll "im Terminal mit Passwort" "$a" "rc 0 Passwort verlangt"
soll "nicht deinstallieren, solange etwas vorgemerkt ist" "$(t bleibt)" "Es wurde nichts entfernt"; soll "zum Schluss verwerfen" "$(t verwerfen; t lage)" "Marke weg"
soll "Einstellung war ausgeschlossen: sichern" "$(t ausschliessen)" success; soll "vormerken" "$(t holen)" "Bereit. "; soll "sie bleibt, und das steht da" "$(t lage)" "bleiben wie sie sind"
neustart; a="$(t drin)"; soll "im Programmordner bleibt das Ausgeschlossene" "$a" ".config/kwinrulesrc .config/kate: dazu2 nurhier x"; t loeschen
soll "auch das wird rückgängig" "$(t weg)" "macht es rückgängig"; neustart; soll "danach Gelöschtes ist wieder da" "$(t drin)" "dazu2 nurhier x"; soll "noch einmal vormerken" "$(t holen)" "Bereit. "
t umlenken; neustart; soll "Verknüpfung auf Dokumente: abgelehnt" "$(t lage)" "Verknüpfung auf einen anderen Ordner"; soll "Dokumente unberührt" "$(t umgelenkt)" "brief brief brief Dokumente/echt"
soll "keine Vormerkung übrig" "$(t lage)" "Marke weg"; t geradeaus
echo "ENDE rc $rc"; exit "$rc"
