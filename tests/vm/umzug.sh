#!/usr/bin/env bash
# Umzug auf eine andere Distribution, in zwei VMs und jeweils als root:
#   umzug.sh alt        nach distribution.sh: Programme installieren, sichern, Archiv nach /root/archiv.tar
#   umzug.sh neu        auf einer frischen anderen Distribution, daneben liegen wiederherstellen.sh und archiv.tar
set -uo pipefail
[ "$(uname -n)" = testrechner ] || { echo "nur in der Test-VM"; exit 1; }
rc=0; H="$(echo ~test)"; soll() { if [[ "$2" == *"$3"* ]]; then echo "ok      $1"; else echo "FEHLER  $1: erwartet \"$3\", bekommen: ${2:0:500}"; rc=1; fi; }
summe() { (export LC_ALL=C; cd "$H/Dokumente" && cat x/*.txt gross.bin | sha256sum) 2>&1; }      # LC_ALL auch für die Reihenfolge
if [ "$1" = alt ]; then
  export DEBIAN_FRONTEND=noninteractive; apt-get update -q > /dev/null
  apt-get install -y --no-install-recommends htop cowsay build-essential python3-pip featherpad kcalc > /root/apt.log 2>&1 || tail -n 5 /root/apt.log
  systemctl start sicherung-system; tar xOf /var/lib/sicherung-system/fertig/listen.tar ./programme | tee /root/programme
  soll "Startdatei mit Paket" "$(cat /root/programme)" $'org.kde.kcalc.desktop\tkcalc'
  systemctl start sicherung-taeglich; soll "gesichert" "$(systemctl show -p Result --value sicherung-taeglich)" success
  summe > /root/summe; tar cf /root/archiv.tar -C /var/lib/sicherung/archiv restic-archiv; tar rf /root/archiv.tar -C /root summe
  if [ -e /root/summe-anna ]; then tar rf /root/archiv.tar -C /root summe-anna; fi      # von benutzer.sh
else
  . /etc/os-release; echo "=== $PRETTY_NAME"
  [ -e /etc/pam.d/sudo ] || cp /usr/lib/pam.d/sudo /etc/pam.d/sudo
  grep -q pam_permit /etc/pam.d/sudo || sed -i '1a auth sufficient pam_permit.so' /etc/pam.d/sudo
  tar xf /root/archiv.tar -C "$H" --no-same-owner; cp /root/wiederherstellen.sh "$H/"; chown -R test: "$H/restic-archiv" "$H/wiederherstellen.sh"
  cat > /usr/local/bin/antworten.py <<'P'
import os, pty, re, select, sys, time
# Beantwortet die Fragen wie ein Mensch, der auf die Warnung hört: Systemeinstellungen nein, sonst ja
antwort = [(r"Systemeinstellungen übernehmen\?[^\n]*$", "n"), (r"\[j/N\] $", "j"), (r"vollständiger: $", ""), (r"\[y/N\]:? ?$", "y"),
           (r"\[Y/n\]:? ?$", "y"), (r"\[y/n/[^\]]*\][^\n]*: $", "y"), (r"\[J/n\] ?$", "j"), (r"default=\d+\):? ?$", ""), (r"(?i)(passwor[dt])[^\n]*: ?$", "test")]
pid, fd = pty.fork()
if pid == 0:
    os.execvp(sys.argv[1], sys.argv[1:])
puffer, zuletzt = "", time.time()
while True:
    if select.select([fd], [], [], 1)[0]:
        try:
            neu = os.read(fd, 65536).decode(errors="replace")
        except OSError:
            break
        if not neu:
            break
        sys.stdout.write(neu); sys.stdout.flush(); puffer, zuletzt = (puffer + neu)[-2000:], time.time(); continue
    for muster, text in antwort:
        if re.search(muster, re.sub(r"\x1b(\][^\x07\x1b]*(\x07|\x1b\\)|\[[0-9;?]*[A-Za-z])", "", puffer)):      # ohne Steuerzeichen
            os.write(fd, (text + "\n").encode()); puffer = ""; break
    if time.time() - zuletzt > 400:
        print("\nFEHLER  keine Ausgabe mehr, zuletzt: " + puffer[-300:]); os.kill(pid, 9); break
P
  runuser -l test -c "export RESTWELL_SPRACHE=de LC_ALL=C.UTF-8 RESTIC_PASSWORD=geheim-nur-test; python3 /usr/local/bin/antworten.py bash $H/wiederherstellen.sh $H/restic-archiv" < /dev/null 2>&1 | tr '\r' '\n' > /root/umzug.log
  a="$(cat /root/umzug.log)"; sed -n '/^Suche, welche/,/Snap und Flatpak/p' /root/umzug.log | grep -aE '^  |ACHTUNG|Hier gibt|Unter anderem|FEHLER' | head -n 40
  soll "Warnung" "$a" "ACHTUNG: Das ist eine andere Distribution"; soll "Warnung bei den Einstellungen" "$a" "Sie stammen von einer anderen Distribution"
  da() { if command -v dpkg > /dev/null; then dpkg -s "$1"; elif command -v pacman > /dev/null; then pacman -Q "$1"; else rpm -q "$1"; fi > /dev/null 2>&1 && echo da || echo weg; }
  for p in htop cowsay featherpad kcalc; do soll "$p" "$(da $p)" da; done
  soll "kein Systempaket vorgeschlagen" "$(sed -n '/^Hier gibt es davon/,/ACHTUNG/p' /root/umzug.log | grep -cE ' (linux|grub|systemd|openssh|cloud)[-a-z0-9]* ')" 0
  echo "--- Liste danach"; head -n 60 "$H/pakete-manuell.txt" | cut -c1-120
  soll "Home gleich" "$(summe)" "$(cat "$H/summe")"; if [ -e "$H/summe-anna" ]; then
    A="$(getent passwd anna | cut -d: -f6)"; soll "Benutzer anna angelegt, paul nicht" "$(getent passwd anna | cut -d: -f5) $(id paul 2>&1)" "Anna Muster id:"
    soll "Home von anna" "$(export LC_ALL=C; cd "$A/Dokumente" && find . -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum)" "$(cat "$H/summe-anna")"
    soll "gehört anna, Rechte bleiben" "$(find "$A" ! -user anna | wc -l) $(stat -c '%U %a' "$A/Dokumente/privat") $(readlink "$A/Dokumente/verweis")" "0 anna 600 gross.bin"
    soll "Passwort vergeben" "$(passwd -S anna)" " P"; soll "keine Verwaltungsrechte" "$(id -nG anna | grep -cwE 'sudo|wheel|admin')" 0
  fi
  soll "bis zum Ende" "$a" "=== Fertig ==="
fi
echo "ENDE rc $rc"; exit "$rc"
