#!/usr/bin/env bash
# Prüft Restwell auf mehreren Distributionen nebeneinander: Abbild laden, VM anlegen, installieren, zurückholen, entfernen.
#   distributionen.sh [ubuntu26|ubuntu|debian|fedora|arch|suse]...      ohne Angabe alle
# Braucht qemu-system-x86_64, qemu-img, genisoimage (oder xorriso), curl und ssh, dazu je VM 2,5 GB Arbeitsspeicher und bis
# 14 GB Platz. Mit /dev/kvm schnell, ohne dauert es Stunden. Die Abbilder bleiben in VM_ORDNER liegen, die VMs werden neu angelegt.
# NEBENEINANDER=2 begrenzt, wie viele zugleich laufen. Protokolle: VM_ORDNER/DISTRIBUTION.log
# VM_KERNE=N: Kerne je VM, sonst 4
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/../.."
export VM_ORDNER="${VM_ORDNER:?VM_ORDNER ist nicht gesetzt}" VM_MB="${VM_MB:-2500}"
BASIS="$VM_ORDNER"; mkdir -p "$BASIS"
# In VirtualBox bleiben Test-VMs mit mehreren Kernen stehen ("soft lockup"), mit einem laufen sie
if [ -z "${VM_KERNE:-}" ] && [ "$(systemd-detect-virt 2>/dev/null)" = oracle ]; then export VM_KERNE=1; fi
abbild() {   # die offiziellen Cloud-Abbilder
  case "$1" in
    ubuntu26) echo https://cloud-images.ubuntu.com/releases/26.04/release/ubuntu-26.04-server-cloudimg-amd64.img ;;
    ubuntu) echo https://cloud-images.ubuntu.com/releases/24.04/release/ubuntu-24.04-server-cloudimg-amd64.img ;;
    debian) echo https://cloud.debian.org/images/cloud/trixie/latest/debian-13-generic-amd64.qcow2 ;;
    fedora) echo https://dl.fedoraproject.org/pub/fedora/linux/releases/44/Cloud/x86_64/images/Fedora-Cloud-Base-Generic-44-1.7.x86_64.qcow2 ;;
    arch) echo https://fastly.mirror.pkgbuild.com/images/latest/Arch-Linux-x86_64-cloudimg.qcow2 ;;
    suse) echo https://download.opensuse.org/tumbleweed/appliances/openSUSE-Tumbleweed-Minimal-VM.x86_64-Cloud.qcow2 ;;
    *) echo "unbekannt: $1" >&2; return 1 ;;
  esac
}
port() { case "$1" in ubuntu) echo 2351 ;; debian) echo 2352 ;; fedora) echo 2353 ;; arch) echo 2354 ;; suse) echo 2355 ;; ubuntu26) echo 2356 ;; esac; }
vorbereiten() {   # vorbereiten DISTRIBUTION: Abbild, Schlüssel und cloud-init-Daten
  local o="$BASIS/$1" k u; u="$(abbild "$1")"; mkdir -p "$o"
  if [ ! -e "$o/abbild.qcow2" ]; then
    curl -fL --retry 3 -sS -o "$o/laden" "$u"; qemu-img resize -q "$o/laden" 14G; mv "$o/laden" "$o/abbild.qcow2"
  fi
  [ -s "$o/schluessel" ] || ssh-keygen -q -t ed25519 -N "" -C test -f "$o/schluessel"
  k="$(cat "$o/schluessel.pub")"
  printf 'instance-id: t1\nlocal-hostname: testrechner\n' > "$o/meta-data"
  cat > "$o/user-data" <<U
#cloud-config
disable_root: false
users:
  - name: root
    ssh_authorized_keys: ["$k"]
  - name: test
    shell: /bin/bash
    lock_passwd: false
    plain_text_passwd: test
    sudo: "ALL=(ALL) ALL"
    ssh_authorized_keys: ["$k"]
growpart: {mode: auto, devices: ["/"]}
U
  if command -v genisoimage >/dev/null; then set -- genisoimage; else set -- xorriso -as mkisofs; fi
  (cd "$o" && "$@" -quiet -o seed.iso -V cidata -J -r user-data meta-data)
}
durchlauf() {   # durchlauf DISTRIBUTION
  local d="$1" i; vorbereiten "$d"
  export VM_ORDNER="$BASIS/$d"; local v=(bash tests/vm/vm.sh)
  "${v[@]}" weg test; "${v[@]}" neu test "$(port "$d")"; "${v[@]}" an test
  "${v[@]}" root test 'cloud-init status --wait >/dev/null 2>&1; [ ! -e /etc/arch-release ] || { sed -i "1i Server = https://fastly.mirror.pkgbuild.com/\$repo/os/\$arch" /etc/pacman.d/mirrorlist; pacman -Syu --noconfirm 2>&1 | tail -n 2; }'
  "${v[@]}" hin test "$BASIS/paket.tar.gz" tests/vm/distribution.sh tests/vm/distribution-zurueck.sh tests/vm/deinstallieren.sh /root/
  if [ "$d" = arch ]; then "${v[@]}" aus test; "${v[@]}" an test; fi      # nach der Aktualisierung läuft sonst noch der alte Kernel
  for i in 'distribution.sh /root/paket.tar.gz' 'distribution-zurueck.sh cowsay' 'deinstallieren.sh /root/paket.tar.gz'; do
    echo "##### $i"; "${v[@]}" root test "bash /root/$i" || true
  done
  "${v[@]}" aus test
  echo "DURCHLAUF FERTIG"
}
[ $# -gt 0 ] || set -- ubuntu26 ubuntu debian fedora arch suse
for d in "$@"; do abbild "$d" >/dev/null; done
# Der jetzige Stand der Dateien, auch wenn er noch nicht eingecheckt ist, aufgebaut wie das Archiv von GitHub
git ls-files -z | tar czf "$BASIS/paket.tar.gz" --null -T - --transform 's,^,restwell-main/,S'
[ -w /dev/kvm ] || echo "Hinweis: kein Zugriff auf /dev/kvm, das wird langsam"
for d in "$@"; do
  while [ "$(jobs -rp | wc -l)" -ge "${NEBENEINANDER:-3}" ]; do sleep 2; done
  echo "$d startet, Protokoll: $BASIS/$d.log"; (durchlauf "$d") > "$BASIS/$d.log" 2>&1 < /dev/null &
done
wait; rc=0
for d in "$@"; do
  if [ "$(grep -c "^ENDE rc 0" "$BASIS/$d.log")" = 3 ] && grep -q '^DURCHLAUF FERTIG' "$BASIS/$d.log" && ! grep -q '^FEHLER' "$BASIS/$d.log"; then echo "ok      $d"
  else echo "FEHLER  $d"; grep -A2 '^FEHLER' "$BASIS/$d.log" || tail -n 5 "$BASIS/$d.log"; rc=1; fi
done
exit "$rc"
