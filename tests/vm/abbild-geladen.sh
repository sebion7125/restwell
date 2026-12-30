#!/usr/bin/env bash
# Auf diesem Rechner: ein Abbild, in dem die Pakete für die Tests schon heruntergeladen, aber NICHT installiert sind. So bleibt echt, dass Restwell
# sie selbst erkennt und installiert, nur der Download entfällt. Arch bekommt zusätzlich alle Aktualisierungen. "vm.sh neu" nimmt es von selbst.
#   abbild-geladen.sh PAKET.tar.gz PORT      VM_ORDNER wie bei vm.sh
set -euo pipefail
P="$(readlink -f "${1:?}")"; PORT="${2:?}"; cd "$(dirname "$0")"; O="${VM_ORDNER:?}"; export VM_FRISCH=ja; v() { bash vm.sh "$@"; }
T="$(mktemp -d "$O/laden.XXXXXX")"; trap 'v weg laden > /dev/null 2>&1 || true; rm -rf "${T:?}"' EXIT
frisch() {
  v weg laden 2>/dev/null || true; v neu laden "$PORT"; v an laden; v root laden 'cloud-init status --wait > /dev/null 2>&1; true' < /dev/null
  v root laden 'bash -s' <<'I'      # Heruntergeladenes aufheben
if command -v apt-get > /dev/null; then printf 'APT::Keep-Downloaded-Packages "true";\nBinary::apt::APT::Keep-Downloaded-Packages "true";\n' > /etc/apt/apt.conf.d/99behalten
elif command -v dnf > /dev/null; then grep -q '^keepcache' /etc/dnf/dnf.conf || sed -i '/^\[main\]/a keepcache=True' /etc/dnf/dnf.conf
elif command -v zypper > /dev/null; then zypper -q modifyrepo --keep-packages --all; fi
I
}
neu_gestartet() { v root laden 'systemctl reboot' < /dev/null 2>/dev/null || true; sleep 15; for _ in {1..60}; do v root laden true < /dev/null 2>/dev/null && return; sleep 2; done; return 1; }
arch() { v root laden 'if command -v pacman > /dev/null; then pacman -Syu --noconfirm > /dev/null 2>&1 && echo arch; fi' < /dev/null; }
ORTE='var/cache/apt/archives var/cache/libdnf5 var/cache/zypp var/cache/pacman/pkg'
frisch; if [ "$(arch)" = arch ]; then neu_gestartet; fi
v hin laden "$P" distribution.sh /root/
v root laden "bash /root/distribution.sh /root/$(basename "$P")" < /dev/null > "$T/log" 2>&1 || { grep FEHLER "$T/log"; exit 1; }
v root laden "cd / && tar cf - --ignore-failed-read \$(ls -d $ORTE 2>/dev/null)" < /dev/null > "$T/pakete.tar"
frisch; v root laden 'tar xf - -C /' < "$T/pakete.tar"
if [ "$(arch)" = arch ]; then neu_gestartet; fi
v aus laden
mv "$O/vm-laden/system.qcow2" "$O/abbild-geladen.qcow2.neu"; mv "$O/abbild-geladen.qcow2.neu" "$O/abbild-geladen.qcow2"
echo "fertig: $(du -h "$O/abbild-geladen.qcow2" | cut -f1), Pakete $(du -h "$T/pakete.tar" | cut -f1)"
