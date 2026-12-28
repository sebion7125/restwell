#!/usr/bin/env bash
# In der VM, als root: stellt einen Desktop mit mehreren Laufwerken nach.
#   sda1 D (VeraCrypt, NTFS)   sda2 H (VeraCrypt, exFAT)   sda3 F (ext4, fstab)
#   sdb leer (wird mit platte-neu formatiert)              sdc1 VeraCrypt-Platte zum Aufnehmen
set -euo pipefail
[ "$(hostname)" = testrechner ] || { echo "nur in der Test-VM"; exit 1; }
printf 'label: gpt\n,900M,L\n,1200M,L\n,,L\n' | sfdisk -q /dev/sda
printf 'label: gpt\n,,L\n' | sfdisk -q /dev/sdc
udevadm settle
anlegen() {   # anlegen GERÄT: leeres VeraCrypt-Volume, Dateisystem kommt danach
  veracrypt --text --non-interactive --create "$1" --quick --volume-type=normal --encryption=AES --hash=sha-512 \
    --filesystem=none --password=geheim --pim=1 --keyfiles= --random-source=/dev/urandom --force >/dev/null
}
formatieren() {   # formatieren GERÄT BEFEHL...
  local g; g="$1"; shift
  printf 'geheim\n' | veracrypt --text --non-interactive --stdin --mount "$g" --filesystem=none --slot=9 >/dev/null
  "$@" /dev/mapper/veracrypt9 >/dev/null; sync
  veracrypt --text --non-interactive --dismount --slot=9 >/dev/null
}
# VeraCrypt ohne PIM rechnet lange, in der Emulation sehr lange. Attrappe ist es trotzdem nicht: PIM 1 ab hier als Vorgabe.
mv /usr/bin/veracrypt /usr/bin/veracrypt.echt 2>/dev/null || true
cat > /usr/bin/veracrypt <<'V'
#!/bin/bash
case " $* " in *" --mount "*) exec /usr/bin/veracrypt.echt --pim=1 --hash=sha-512 "$@" ;; esac
exec /usr/bin/veracrypt.echt "$@"
V
chmod 755 /usr/bin/veracrypt
for g in /dev/sda1 /dev/sda2 /dev/sdc1; do anlegen "$g"; done
formatieren /dev/sda1 mkfs.ntfs -Q -L D-Daten
formatieren /dev/sda2 mkfs.exfat -L H-Backups
formatieren /dev/sdc1 mkfs.ext4 -q -L tresor
mkfs.ext4 -q -L F-Volume /dev/sda3
mkdir -p /mnt/{D-Daten,H-Backups,F-Volume}
echo 'LABEL=F-Volume /mnt/F-Volume ext4 defaults,nofail 0 2' >> /etc/fstab; systemctl daemon-reload; mount /mnt/F-Volume
u() { blkid -p -o value -s PART_ENTRY_UUID "$1"; }
install -d -o test -g test ~test/.local ~test/.local/bin
cat > ~test/.local/bin/mount-platten.sh <<M
#!/usr/bin/env bash
# Hängt die verschlüsselten Laufwerke ein (nachgestellt)
VOLUMES=(
  "$(u /dev/sda1)|/mnt/D-Daten|--mount-options=kernelntfs"
  "$(u /dev/sda2)|/mnt/H-Backups|"
)
vc_mount() {
  mountpoint -q "\$3" && return 0
  local pass="\$1" dev="\$2" mnt="\$3"; shift 3; local args=("\$@")
  printf '%s\n' "\$pass" | sudo veracrypt --text --non-interactive --stdin \\
      --mount "\$dev" "\$mnt" "\${args[@]}" 2>&1
}
for v in "\${VOLUMES[@]}"; do
  IFS='|' read -r uuid ort opt <<< "\$v"
  vc_mount geheim "/dev/disk/by-partuuid/\$uuid" "\$ort" \${opt:+"\$opt"} || exit 1
done
M
cat > ~test/.local/bin/unmount-platten.sh <<'M'
#!/usr/bin/env bash
sudo veracrypt --text --non-interactive --dismount 2>/dev/null
M
chmod 755 ~test/.local/bin/*.sh; chown -R test:test ~test/.local
chown test:test /mnt/F-Volume
