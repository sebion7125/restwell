#!/usr/bin/env bash
# Der Ernstfall mit Ubuntu 26.04: Ein eingerichteter Rechner sichert auf eine externe Platte, sie kommt an ein frisches System,
# dort geht es genau nach der Anleitung „Linux neu aufsetzen“ (LIESMICH.md) weiter.
#   neuaufsetzen.sh            außerhalb, VM_ORDNER wie bei distributionen.sh (das Abbild ubuntu26 muss schon da sein)
#   neuaufsetzen.sh alt|neu|danach      in der VM, als root
# Programme: GIMP und VLC (Ubuntu), VS Code (fremde Paketquelle), ein eigenes .deb, Snap (normal und classic), Flatpak (System und Benutzer)
set -uo pipefail
if [ $# -eq 0 ]; then
  set -e; cd "$(dirname "$(readlink -f "$0")")/../.."
  B="${VM_ORDNER:?VM_ORDNER ist nicht gesetzt}"; export VM_ORDNER="$B/ubuntu26" VM_MB="${VM_MB:-4000}"
  if [ -z "${VM_KERNE:-}" ] && [ "$(systemd-detect-virt 2>/dev/null)" = oracle ]; then export VM_KERNE=1; fi
  v=(bash tests/vm/vm.sh)
  git ls-files -z | tar czf "$B/paket-neu.tar.gz" --null -T - --transform 's,^,restwell-main/,S'
  frisch() {   # frisch NAME PORT
    "${v[@]}" weg "$1"; "${v[@]}" neu "$1" "$2"; qemu-img resize -q "$VM_ORDNER/vm-$1/system.qcow2" 30G
    qemu-img create -q -f qcow2 "$VM_ORDNER/vm-$1/platte-a.qcow2" 12G; "${v[@]}" an "$1"
    "${v[@]}" root "$1" 'cloud-init status --wait >/dev/null 2>&1; true'; "${v[@]}" hin "$1" tests/vm/neuaufsetzen.sh "$B/paket-neu.tar.gz" /root/
  }
  (frisch alt 2361; "${v[@]}" root alt 'bash /root/neuaufsetzen.sh alt') & a=$!
  # Schritt 1 der Anleitung: installieren, aktualisieren, neu starten
  (frisch neu 2362; "${v[@]}" root neu 'export DEBIAN_FRONTEND=noninteractive; apt-get update -q >/dev/null; apt-get upgrade -y >/dev/null 2>&1; echo aktualisiert'; "${v[@]}" aus neu) & n=$!
  wait "$a"; wait "$n"
  "${v[@]}" her alt /root/soll "$VM_ORDNER/"; "${v[@]}" aus alt
  echo "##### externe Platte umstecken"; cp --sparse=always "$VM_ORDNER/vm-alt/platte-a.qcow2" "$VM_ORDNER/vm-neu/platte-a.qcow2"
  "${v[@]}" an neu; "${v[@]}" hin neu "$VM_ORDNER/soll" /root/
  "${v[@]}" root neu 'bash /root/neuaufsetzen.sh neu'; "${v[@]}" aus neu; "${v[@]}" an neu
  "${v[@]}" root neu 'bash /root/neuaufsetzen.sh danach'
  echo "DURCHLAUF FERTIG"; exit
fi

[ "$(uname -n)" = testrechner ] || { echo "nur in der Test-VM"; exit 1; }
rc=0; H="$(echo ~test)"; export LC_ALL=C.UTF-8 DEBIAN_FRONTEND=noninteractive
soll() { if [[ "$2" == *"$3"* ]]; then echo "ok      $1"; else echo "FEHLER  $1: erwartet \"$3\", bekommen: ${2:0:500}"; rc=1; fi; }
du() { runuser -l test -c "export RESTWELL_SPRACHE=de XDG_RUNTIME_DIR=/run/user/$(id -u test) DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u test)/bus; $1" </dev/null 2>&1; }
# Beantwortet Fragen in einem echten Terminal wie ein Mensch. Unerwartete Fragen fallen auf, statt still zu hängen.
cat > /usr/local/share/antworten.py <<'P'
import os, pty, re, select, sys, time
antwort = [(r"restic-Passwort: $", "geheim-nur-test"), (r"\[j/N\] $", "j"), (r"vollständiger: $", ""),
           (r"(?i)(passwor[dt])[^\n]*: ?$", "test"), (r"\(Y/I/N/O/D/Z\)[^\n]*$", "")]
pid, fd = pty.fork()
if pid == 0:
    os.execvp(sys.argv[1], sys.argv[1:])
puffer, zuletzt = "", time.time()
while True:
    if select.select([fd], [], [], 2)[0]:
        try:
            neu = os.read(fd, 65536).decode(errors="replace")
        except OSError:
            break
        if not neu:
            break
        sys.stdout.write(neu); sys.stdout.flush()
        puffer, zuletzt = (puffer + neu)[-2000:], time.time()
        continue
    for muster, text in antwort:
        if re.search(muster, puffer):
            if "Y/I/N" in muster:
                print("\nFEHLER  Rückfrage der Paketverwaltung zu einer Einstellungsdatei")
            os.write(fd, (text + "\n").encode()); puffer = ""; break
    if time.time() - zuletzt > 900:
        print("\nFEHLER  15 Minuten keine Ausgabe, zuletzt: " + puffer[-300:]); os.kill(pid, 9); break
sys.exit(os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]))
P
tty_du() { du "python3 /usr/local/share/antworten.py $1" | tr '\r' '\n'; }
einrichten() { rm -rf $H/paket; install -d -o test $H/paket; tar xzf /root/paket-neu.tar.gz -C $H/paket; chown -R test: $H/paket; }
sichern() {   # auf die externe Platte, danach schaltet Restwell sie ab
  du 'sicherung.sh extern rettung' | tail -n 4
  for _ in {1..150}; do systemctl is-active --quiet 'sicherung-extern@rettung' || [ "$(systemctl show -p ActiveState --value sicherung-extern@rettung)" = activating ] || break; sleep 2; done
  systemctl show -p Result --value sicherung-extern@rettung
}
aufnahme() {   # Rechte, Eigentümer, Ziele, Zeiten und Inhalt des ganzen Home, ohne das, was bewusst nicht gesichert wird
  (cd $H && find . -xdev \( -path ./.cache -o -path ./paket -o -path './.var/app/*/cache' -o -path './snap/*/*/.cache' -o -path ./.local/state/sicherung -o -path ./.local/share/Trash \) -prune \
    -o -type f -printf 'f %m %U:%G %TY-%Tm-%Td_%TH:%TM %p\n' -o -type l -printf 'l %p -> %l\n' -o -type d -printf 'd %m %U:%G %p\n' | sort -k2 > "$1/liste"
   find . -xdev \( -path ./.cache -o -path ./paket -o -path './.var/app/*/cache' -o -path './snap/*/*/.cache' -o -path ./.local/state/sicherung -o -path ./.local/share/Trash \) -prune -o -type f -print0 | sort -z | xargs -0 sha256sum > "$1/summen")
}

if [ "$1" = alt ]; then
  echo "##### alter Rechner: Programme"; loginctl enable-linger test; sleep 2
  apt-get update -q >/dev/null; apt-get install -y gimp vlc flatpak dbus-x11 > /root/apt.log 2>&1 || { echo "FEHLER  apt"; tail -n 5 /root/apt.log; }
  curl -fsSL https://packages.microsoft.com/keys/microsoft.asc | gpg --dearmor > /usr/share/keyrings/microsoft.gpg
  printf 'Types: deb\nURIs: https://packages.microsoft.com/repos/code\nSuites: stable\nComponents: main\nArchitectures: amd64\nSigned-By: /usr/share/keyrings/microsoft.gpg\n' > /etc/apt/sources.list.d/vscode.sources
  apt-get update -q >/dev/null; apt-get install -y code >> /root/apt.log 2>&1 || { echo "FEHLER  code"; tail -n 5 /root/apt.log; }
  mkdir -p /root/deb/DEBIAN /root/deb/opt/eigenes; printf 'Package: eigenes-paket\nVersion: 1.2\nArchitecture: all\nMaintainer: Test <test@example.org>\nDescription: von Hand installiert\n' > /root/deb/DEBIAN/control
  echo eigenes > /root/deb/opt/eigenes/datei; dpkg-deb -b /root/deb /tmp/eigenes.deb >/dev/null; apt-get install -y /tmp/eigenes.deb >> /root/apt.log 2>&1
  for i in hello-world btop; do snap install "$i" 2>&1 | tail -n 1; done; snap install nvim --classic 2>&1 | tail -n 1
  flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
  flatpak install -y --noninteractive flathub org.gnome.Calculator > /root/flatpak.log 2>&1 || { echo "FEHLER  flatpak System"; tail -n 5 /root/flatpak.log; }
  du 'flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo; flatpak install -y --noninteractive --user flathub org.gnome.clocks' | tail -n 2
  flatpak list --columns=application,installation,runtime

  echo "##### alter Rechner: Einstellungen und Daten"
  groupadd werkstatt; usermod -aG dialout test
  printf '#!/bin/sh\necho mein-programm laeuft\n' > /usr/local/bin/mein-programm; chmod 755 /usr/local/bin/mein-programm
  printf '[Service]\nType=oneshot\nRemainAfterExit=yes\nExecStart=/usr/local/bin/mein-programm\n[Install]\nWantedBy=multi-user.target\n' > /etc/systemd/system/mein-dienst.service
  systemctl enable -q --now mein-dienst; echo 'KERNEL=="test-geraet", MODE="0666"' > /etc/udev/rules.d/99-test.rules
  echo 'test ALL=(root) NOPASSWD: /usr/local/bin/mein-programm' > /etc/sudoers.d/mein-programm; chmod 440 /etc/sudoers.d/mein-programm
  echo 'vm.swappiness = 17' > /etc/sysctl.d/99-test.conf; echo '5 4 * * * /usr/local/bin/mein-programm' | crontab -u test -
  mkdir -p /opt/handarbeit; echo hand > /opt/handarbeit/datei
  du 'mkdir -p ~/Dokumente/"Ordner mit Leerzeichen" ~/Bilder ~/.config/GIMP/3.0 ~/.ssh ~/bin ~/leer; echo "Übung – ÄÖÜß" > ~/Dokumente/"Ordner mit Leerzeichen"/"Grüße an Größe.txt"
    for i in $(seq 500); do echo "Datei $i" > ~/Dokumente/$i.txt; done; head -c 80000000 /dev/urandom > ~/Bilder/gross.raw
    echo "(theme \"Test\")" > ~/.config/GIMP/3.0/gimprc; echo geheim > ~/.ssh/config; chmod 700 ~/.ssh; chmod 600 ~/.ssh/config
    printf "#!/bin/sh\necho hallo\n" > ~/bin/hallo; chmod 755 ~/bin/hallo; ln -s ../Dokumente/1.txt ~/Bilder/verweis; touch -d "2019-03-04 05:06" ~/Dokumente/2.txt
    echo "alias ll=\"ls -la\"" >> ~/.bashrc; snap run hello-world; snap run btop --version; mkdir -p ~/snap/btop/common; echo einstellung > ~/snap/btop/common/meins'
  a="$(du 'timeout 300 code --install-extension editorconfig.editorconfig')"; soll "VS Code, Erweiterung installiert" "$(du 'code --list-extensions')$a" "editorconfig.editorconfig"

  echo "##### alter Rechner: Restwell"; einrichten
  a="$(tty_du 'bash paket/restwell-main/paket/install.sh')"; soll "Installation" "$a" "Noch ist nichts eingerichtet"
  serie="$(lsblk -dno SERIAL /dev/sda)"
  p="$(printf '{"passwort":"geheim-nur-test","extern":{"art":"neu","name":"rettung","wo":"%s","quellen":["home"]},"einstellen":{"conf":{},"zeitplan":{"TAEGLICH":"ja"}}}' "$serie" | /usr/local/sbin/sicherung-verwalten assistent 2>&1)"
  soll "Platte eingerichtet" "$p" "Alles eingerichtet"
  systemctl start sicherung-system; soll "Systemteil" "$(systemctl show -p Result --value sicherung-system)" success
  mkdir -p /root/soll; aufnahme /root/soll
  apt-mark showmanual | sort > /root/soll/pakete; snap list | awk 'NR>1{print $1, $4, $6}' > /root/soll/snaps; flatpak list --system --app --columns=application,installation | sort > /root/soll/flatpaks; du 'flatpak list --user --app --columns=application,installation' | sort >> /root/soll/flatpaks
  s="$(sichern)"; echo "$s"; soll "Sicherung auf die Platte" "$s" success
  journalctl -u sicherung-extern@rettung -o cat --no-pager | tail -n 8; echo "ENDE rc $rc"

elif [ "$1" = neu ]; then
  echo "##### frisches System: $(sed -n 's/^PRETTY_NAME=//p' /etc/os-release), Pakete vorher: $(dpkg-query -W | wc -l)"
  for i in gimp vlc code flatpak restic; do command -v $i && echo "FEHLER  $i war schon da"; done
  P=/media/test/rettung; mkdir -p $P; mount LABEL=rettung $P; ls -la $P      # wie ein Klick im Dateimanager
  tty_du "bash $P/wiederherstellen.sh $P/restic-archiv" > /root/zurueck.log
  grep -aE '^===|FEHLER|OFFEN|^E:|rror:|ACHTUNG' /root/zurueck.log | cut -c1-300
  soll "bis zum Ende" "$(cat /root/zurueck.log)" "=== Fertig ==="; umount $P
  echo "--- offen:"; cat $H/wiederherstellung-offen.txt; echo "ENDE rc $rc"

else
  echo "##### nach dem Neustart"; loginctl enable-linger test; sleep 5
  for i in gimp vlc code eigenes-paket flatpak; do soll "Paket $i" "$(dpkg -s $i 2>&1)" "Status: install ok installed"; done
  fehlt="$(comm -23 /root/soll/pakete <(apt-mark showmanual | sort))"; [ -z "$fehlt" ] && echo "ok      alle selbst gewählten Pakete" || printf 'nicht als selbst gewählt da: %s\n' "$(tr '\n' ' ' <<< "$fehlt")"
  soll "GIMP startet" "$(du 'gimp --version')" "GNU Image Manipulation"; soll "VLC startet" "$(du 'cvlc --version')" "VLC version"
  soll "VS Code startet" "$(du 'code --version')" "x64"; soll "VS Code, Erweiterung" "$(du 'code --list-extensions')" "editorconfig.editorconfig"
  soll "fremde Paketquelle" "$(apt-get update 2>&1; apt-cache policy code)" "packages.microsoft.com"
  a="$(diff /root/soll/snaps <(snap list | awk 'NR>1{print $1, $4, $6}'))"; [ -z "$a" ] && echo "ok      Snaps gleich" || echo "Snaps anders: $a"
  for i in hello-world btop nvim; do soll "Snap $i" "$(snap list $i 2>&1)" "$i "; done
  soll "Snap hello-world startet" "$(du 'snap run hello-world')" "Hello World"; soll "Snap btop startet" "$(du 'snap run btop --version')" "btop"; soll "Snap nvim startet" "$(du 'snap run nvim --version')" "NVIM"
  a="$(diff /root/soll/flatpaks <(flatpak list --system --app --columns=application,installation | sort; du 'flatpak list --user --app --columns=application,installation' | sort) )"
  echo "Flatpak-Liste: ${a:-gleich}"
  soll "Flatpak System startet" "$(du 'flatpak run --command=echo org.gnome.Calculator rechner-gut')" rechner-gut
  soll "Flatpak Benutzer startet" "$(du 'flatpak run --user --command=echo org.gnome.clocks uhr-gut')" uhr-gut
  soll "eigener Dienst" "$(systemctl is-enabled mein-dienst; systemctl is-active mein-dienst)" $'enabled\nactive'
  soll "sudo-Regel" "$(du 'sudo -n /usr/local/bin/mein-programm')" "mein-programm laeuft"; soll "udev-Regel" "$(cat /etc/udev/rules.d/99-test.rules)" test-geraet
  soll "sysctl" "$(sysctl -n vm.swappiness)" 17; soll "cron" "$(crontab -u test -l)" mein-programm; soll "/opt" "$(cat /opt/handarbeit/datei /opt/eigenes/datei)" $'hand\neigenes'
  soll "Gruppe" "$(id -nG test)" dialout; systemctl --failed --no-legend
  mkdir -p /root/ist; aufnahme /root/ist
  a="$(diff /root/soll/summen /root/ist/summen | grep '^<' )"; [ -z "$a" ] && echo "ok      Home, alle Inhalte ($(wc -l < /root/soll/summen) Dateien)" || { echo "FEHLER  Home, Inhalte anders oder weg: $(wc -l <<< "$a")"; head -n 15 <<< "$a"; rc=1; }
  a="$(diff /root/soll/liste /root/ist/liste | grep '^<')"; [ -z "$a" ] && echo "ok      Home, Rechte, Zeiten und Verweise" || { echo "Home, Rechte, Zeiten oder Verweise anders: $(wc -l <<< "$a")"; head -n 15 <<< "$a"; }
  echo "--- Restwell nach Anleitung wieder einrichten"
  a="$(tty_du 'bash /usr/local/lib/sicherung/paket/install.sh')"; echo "$a" | tail -n 12
  soll "Einstellungen da" "$(cat /etc/sicherung/sicherung.conf)" "rettung|"
  s="$(sichern)"; echo "$s"; soll "sichert weiter" "$s" success
  mkdir -p /mnt/p; mount LABEL=rettung /mnt/p 2>/dev/null || { for i in /sys/class/scsi_host/host*/scan; do echo '- - -' > "$i"; done; sleep 3; mount LABEL=rettung /mnt/p; }
  export RESTIC_PASSWORD=geheim-nur-test; restic -r /mnt/p/restic-archiv snapshots --compact | tail -n 12
  soll "alte und neue Stände" "$(restic -r /mnt/p/restic-archiv snapshots --tag home --json | python3 -c 'import json,sys; print(len(json.load(sys.stdin)))')" 2; soll "Archiv in Ordnung" "$(restic -r /mnt/p/restic-archiv check 2>&1)" "no errors were found"; umount /mnt/p
  df -h / | tail -n 1; echo "ENDE rc $rc"
fi
