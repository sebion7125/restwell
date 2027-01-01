#!/usr/bin/env bash
# Startet und steuert die Test-VM. Jede VM hat einen eigenen Namen, mehrere laufen nebeneinander.
#   vm.sh neu NAME [PORT]      frische VM aus dem Abbild, drei leere Platten (sda bis sdc)
#   vm.sh neu NAME PORT VON    Kopie des Zustands einer anderen, ausgeschalteten VM
#   vm.sh an|aus|weg NAME      starten (und warten) | herunterfahren | löschen
#   vm.sh root|du NAME BEFEHL  als root bzw. als Benutzer "test" ausführen, Skripte über stdin mit "bash -s"
#   vm.sh hin NAME DATEI... ZIEL | her NAME DATEI ZIEL      kopieren
#   vm.sh qmp NAME JSON        Befehl an qemu, z. B. zum Ausstecken einer Platte
# Der Ordner mit dem Abbild steht in VM_ORDNER.
set -euo pipefail
O="${VM_ORDNER:?VM_ORDNER ist nicht gesetzt}"
was="${1:?}"; NAME="${2:?Name der VM fehlt}"; shift 2
V="$O/vm-$NAME"
ssh_opt=(-i "$O/schluessel" -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o ConnectTimeout=20 -o ServerAliveInterval=30)
port() { cat "$V/port"; }
warten() {
  for _ in {1..300}; do
    if ssh "${ssh_opt[@]}" -p "$(port)" root@127.0.0.1 true 2>/dev/null; then return 0; fi
    kill -0 "$(cat "$V/pid")" 2>/dev/null || { echo "qemu ist beendet"; tail "$V/konsole"; return 1; }
    if grep -qaE 'Kernel panic|emergency mode' "$V/konsole"; then echo "Start fehlgeschlagen"; tail -n 20 "$V/konsole"; return 1; fi
    sleep 2
  done
  echo "VM antwortet nicht"; tail -n 20 "$V/konsole"; return 1
}
case "$was" in
  neu)
    mkdir "$V"; echo "${1:-2222}" > "$V/port"
    if [ -n "${2:-}" ]; then cp --sparse=always "$O/vm-$2"/*.qcow2 "$V/"
    else
      # Mit schon heruntergeladenen Paketen (abbild-geladen.sh), aber höchstens eine Woche alt, sonst testet man alte Programme
      b="$O/abbild.qcow2"; if [ "${VM_FRISCH:-}" != ja ] && [ -n "$(find "$O/abbild-geladen.qcow2" -mtime -7 2>/dev/null)" ]; then b="$O/abbild-geladen.qcow2"; fi
      qemu-img create -q -f qcow2 -F qcow2 -b "$b" "$V/system.qcow2"
      for p in a b c; do qemu-img create -q -f qcow2 "$V/platte-$p.qcow2" 3G; done
    fi ;;
  an)
    args=()
    for p in a b c; do args+=(-drive "file=$V/platte-$p.qcow2,if=none,id=p$p,discard=unmap,cache=unsafe" -device "scsi-hd,drive=p$p,id=sd$p,serial=TEST$p,bus=s.0"); done
    start=(-kernel "$O/kern" -append "root=/dev/vda1 rw console=ttyS0 mitigations=off quiet systemd.show_status=0")
    if [ -e "$O/initrd" ]; then start+=(-initrd "$O/initrd"); fi
    if [ ! -e "$O/kern" ]; then      # fertiges Abbild mit eigenem Startprogramm, eingerichtet über cloud-init
      start=(-drive "file=$O/seed.iso,if=virtio,format=raw,readonly=on"); platte=",bootindex=1"; fi
    # Mit KVM (Hardwarebeschleunigung) um ein Vielfaches schneller, ohne geht es auch
    accel=(-accel "tcg,thread=multi"); if [ "${VM_KVM:-ja}" = ja ] && [ -r /dev/kvm ] && [ -w /dev/kvm ]; then accel=(-accel kvm); fi
    qemu-system-x86_64 -machine q35 "${accel[@]}" -cpu max -smp "${VM_KERNE:-4}" -m "${VM_MB:-3000}" -display none -daemonize -pidfile "$V/pid" \
      -drive "file=$V/system.qcow2,if=none,id=sys,cache=unsafe" -device "virtio-blk-pci,drive=sys${platte:-}" "${start[@]}" -device virtio-scsi-pci,id=s "${args[@]}" \
      -netdev "user,id=n,hostfwd=tcp:127.0.0.1:$(port)-:22" -device virtio-net-pci,netdev=n \
      -device virtio-rng-pci -device virtio-keyboard-pci -serial "file:$V/konsole" -qmp "unix:$V/qmp,server=on,wait=off"
    warten ;;
  aus) ssh "${ssh_opt[@]}" -p "$(port)" root@127.0.0.1 systemctl poweroff 2>/dev/null || true
    for _ in {1..60}; do kill -0 "$(cat "$V/pid" 2>/dev/null)" 2>/dev/null || exit 0; sleep 1; done; kill "$(cat "$V/pid")" ;;
  weg) if [ -e "$V/pid" ]; then kill "$(cat "$V/pid")" 2>/dev/null || true; sleep 1; fi; rm -rf "${V:?}" ;;
  root) ssh "${ssh_opt[@]}" -p "$(port)" root@127.0.0.1 "$@" ;;
  du) ssh "${ssh_opt[@]}" -p "$(port)" test@127.0.0.1 "$@" ;;
  hin) scp -q -r "${ssh_opt[@]}" -P "$(port)" "${@:1:$#-1}" "root@127.0.0.1:${*: -1}" ;;
  her) scp -q -r "${ssh_opt[@]}" -P "$(port)" "root@127.0.0.1:$1" "$2" ;;
  qmp) python3 - "$V/qmp" "$1" <<'P' ;;
import socket, sys
s = socket.socket(socket.AF_UNIX)
s.connect(sys.argv[1])
f = s.makefile("rw")
f.readline()
for z in ('{"execute":"qmp_capabilities"}', sys.argv[2]):
    f.write(z + "\n")
    f.flush()
    print(f.readline().strip())
P
  *) sed -n '2,11p' "$0"; exit 2 ;;
esac
