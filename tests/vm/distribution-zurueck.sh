#!/usr/bin/env bash
# In der VM, als root, nach distribution.sh: Holt wiederherstellen.sh ein entferntes Programm samt Paketquelle zurück?
#   distribution-zurueck.sh PROGRAMM [allein]      allein: nur das Skript, ohne den Ordner restwell-sprache. PROGRAMM ist ein kleines Paket aus den Quellen der Distribution, zum Beispiel cowsay
set -uo pipefail
[ "$(uname -n)" = testrechner ] || { echo "nur in der Test-VM"; exit 1; }
P="${1:-cowsay}"; rc=0; skript=/usr/local/lib/sicherung/wiederherstellen.sh
if [ "${2:-}" = allein ]; then rm -rf /var/tmp/allein; mkdir -m 755 /var/tmp/allein; cp "$skript" /var/tmp/allein/; skript=/var/tmp/allein/wiederherstellen.sh; fi
heim="$(echo ~test)"
laeuft() { systemctl start "$1.service" && systemctl show -p Result --value "$1"; }   # ohne den Dienst selbst wäre "Result" auch success
soll() { if [[ "$2" == *"$3"* ]]; then echo "ok      $1"; else echo "FEHLER  $1: erwartet \"$3\", bekommen: ${2:0:400}"; rc=1; fi; }
da() { if command -v dpkg >/dev/null; then dpkg -s "$P"; elif command -v pacman >/dev/null; then pacman -Qq "$P"; else rpm -q "$P"; fi >/dev/null 2>&1 && echo da || echo weg; }
paket() {   # paket an|weg
  if command -v apt-get >/dev/null; then if [ "$1" = an ]; then apt-get install -y "$P"; else apt-get purge -y "$P"; fi
  elif command -v dnf >/dev/null; then if [ "$1" = an ]; then dnf install -y "$P"; else dnf remove -y "$P"; fi
  elif command -v pacman >/dev/null; then if [ "$1" = an ]; then pacman -S --noconfirm "$P"; else pacman -Rs --noconfirm "$P"; fi
  elif [ "$1" = an ]; then zypper --non-interactive install "$P"; else zypper --non-interactive remove "$P"; fi >/dev/null 2>&1
}
# Rückfragen der Paketverwaltung beantwortet hier niemand
if command -v pacman >/dev/null; then printf '#!/bin/sh\nexec /usr/bin/pacman --noconfirm "$@"\n' > /usr/local/bin/pacman; chmod 755 /usr/local/bin/pacman; fi
if command -v zypper >/dev/null; then printf 'Defaults secure_path="/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"\n' > /etc/sudoers.d/test-pfad; chmod 440 /etc/sudoers.d/test-pfad; printf "#!/bin/sh\nexec /usr/bin/zypper --non-interactive \"\$@\"\n" > /usr/local/bin/zypper; chmod 755 /usr/local/bin/zypper; fi
if [ -e /etc/dnf/dnf.conf ]; then grep -q assumeyes /etc/dnf/dnf.conf || echo 'assumeyes=True' >> /etc/dnf/dnf.conf; fi
paket an; soll "Programm installiert" "$(da)" da
echo "kernel.printk_ratelimit = 7" > /etc/sysctl.d/99-restwell-test.conf
systemctl start sicherung-system.service
soll "gesichert" "$(laeuft sicherung-taeglich)" success
rm -f /etc/sysctl.d/99-restwell-test.conf; paket weg; soll "Programm entfernt" "$(da)" weg
summe() { (cd "$heim/Dokumente" && cat x/*.txt gross.bin | LC_ALL=C sha256sum) 2>&1; }
vorher="$(summe)"; rm -rf "${heim:?}/Dokumente/x"; echo kaputt > "$heim/Dokumente/gross.bin"      # gelöscht und verändert
# Reste eines früheren Durchlaufs aus einem anderen Stand dürfen nicht mitinstalliert werden
if command -v dpkg-deb >/dev/null; then
  install -d /tmp/fremd/DEBIAN; printf 'Package: restwell-fremd\nVersion: 1\nArchitecture: all\nMaintainer: Test <test@example.org>\nDescription: Test\n' > /tmp/fremd/DEBIAN/control
  install -d -o test "$heim/zurueck" "$heim/zurueck/deb"; dpkg-deb -b /tmp/fremd "$heim/zurueck/deb/fremd.deb" >/dev/null; chown test: "$heim/zurueck/deb/fremd.deb"
fi
# Ein anderes Programm hält die Paketverwaltung gesperrt, wie die Updates von Ubuntu kurz nach dem Hochfahren
if command -v dpkg >/dev/null; then rm -f /root/frei; systemd-run --quiet --collect /usr/bin/python3 -c 'import fcntl, os, time
f = open("/var/lib/dpkg/lock-frontend", "r+b"); fcntl.lockf(f, fcntl.LOCK_EX); open("/root/gesperrt", "w").close()
for _ in range(240):
    time.sleep(1)
    if os.path.exists("/root/frei"): break'; for _ in {1..20}; do [ ! -e /root/gesperrt ] || break; sleep 0.5; done; rm -f /root/ausgabe; touch /root/ausgabe; (for _ in {1..230}; do if grep -q "Restwell wartet" /root/ausgabe; then break; fi; sleep 1; done; sleep 15; touch /root/frei) & fi
a="$(runuser -l test -c "export RESTWELL_SPRACHE=de RESTIC_PASSWORD=geheim-nur-test ARBEIT=\$HOME/zurueck; { echo; yes ja | head -n 40; } | bash $skript /var/lib/sicherung/archiv/restic-archiv" 2>&1 | tee /root/ausgabe)"
echo "$a" | tail -n 40
if command -v dpkg >/dev/null; then soll "hat auf die gesperrte Paketverwaltung gewartet" "$a" "Restwell wartet, bis es fertig ist"; fi
soll "Programm wieder da" "$(da)" da
soll "Systemeinstellung wieder da" "$(cat /etc/sysctl.d/99-restwell-test.conf 2>&1)" "ratelimit = 7"
if command -v dpkg-deb >/dev/null; then soll "fremdes Paket nicht installiert" "$(dpkg -s restwell-fremd >/dev/null 2>&1 && echo da || echo weg)" weg; fi
soll "Home wieder da" "$(summe)" "$vorher"
soll "Ablauf fertig" "$a" "=== Fertig ==="
if [ "${2:-}" = allein ]; then soll "Hinweis auf die übrigen Ordner" "$(cat "$heim/wiederherstellung-offen.txt")" 'der Ordner "restwell-sprache"'; fi
soll "sudo-Regeln" "$(for d in /etc/sudoers.d/*; do visudo -cf "$d" >/dev/null || echo "$d fehlerhaft"; done; ! grep sudo-Regeln ~test/wiederherstellung-offen.txt && echo gut)" gut
soll "Dienst läuft danach" "$(laeuft sicherung-taeglich)" success
echo "Dateien: $(find "$heim/Dokumente" -type f | wc -l)"; echo "ENDE rc $rc"
