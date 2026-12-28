#!/usr/bin/env bash
# Baut das Abbild für die Test-VM: Ubuntu 26.04 (andere: UBUNTU=24.04) mit allem, was die Sicherung braucht.
# Installiert wird per chroot in das Abbild, nicht auf diesem Rechner. Braucht root, qemu-utils, gdisk
# und Netz. Nur in einer Wegwerf-Umgebung ausführen, nie auf einem Rechner mit echten Archiven.
#   abbild.sh ORDNER          (dort landen abbild.qcow2 und der SSH-Schlüssel)
set -euo pipefail
O="$(readlink -f "${1:?Ordner fehlt}")"; mkdir -p "$O"; cd "$O"
U="${UBUNTU:-26.04}"
QUELLE=https://cloud-images.ubuntu.com/releases/$U/release/ubuntu-$U-server-cloudimg-amd64.img
VC="${VERACRYPT:-1.26.30}"
[ -s server.img ] || curl -fsSL -o server.img "$QUELLE"
[ -s "vc-$VC.deb" ] || curl -fsSL -o "vc-$VC.deb" \
  "https://github.com/veracrypt/VeraCrypt/releases/download/VeraCrypt_$VC/veracrypt-console-$VC-Ubuntu-$U-amd64.deb"
[ -s schluessel ] || ssh-keygen -q -t ed25519 -N "" -C test -f schluessel
qemu-img convert -O raw server.img basis.raw
truncate -s 14G basis.raw
anfang="$(sgdisk -i 1 basis.raw | awk '/First sector/{print $3}')"
sgdisk -e -d 1 -n "1:$anfang:0" -c 1:cloudimg-rootfs basis.raw >/dev/null
R="$O/wurzel"; mkdir -p "$R"
laenge="$(sgdisk -i 1 basis.raw | awk '/Partition size/{print $3}')"
dev="$(losetup -f --show -o $((anfang * 512)) --sizelimit $((laenge * 512)) basis.raw)"
ende() {
  local p
  for p in dev proc sys boot run ""; do if mountpoint -q "$R/$p"; then umount -R "$R/$p" || umount -Rl "$R/$p"; fi; done
  losetup -d "$dev"
  if [ -n "${bdev:-}" ]; then losetup -d "$bdev"; fi
}
trap ende EXIT
e2fsck -fp "$dev" >/dev/null || true; resize2fs "$dev" >/dev/null 2>&1
mount "$dev" "$R"
# eigene /boot-Partition, falls es eine gibt
nr="$(sgdisk -p basis.raw | awk '$NF=="BOOT" || $6=="EA00"{print $1; exit}')"
if [ -n "$nr" ]; then
  b="$(sgdisk -i "$nr" basis.raw | awk '/First sector/{print $3}')"
  bdev="$(losetup -f --show -o $((b * 512)) basis.raw)"; mount "$bdev" "$R/boot"
fi
mount -t proc proc "$R/proc"; mount -t sysfs sys "$R/sys"; mount --rbind /dev "$R/dev"; mount --make-rslave "$R/dev"
mount -t tmpfs tmpfs "$R/run"; mkdir -p "$R/run/systemd/resolve"
cp --remove-destination /etc/resolv.conf "$R/run/systemd/resolve/stub-resolv.conf"
cp "vc-$VC.deb" "$R/root/vc.deb"
printf '#!/bin/sh\nexit 101\n' > "$R/usr/sbin/policy-rc.d"; chmod 755 "$R/usr/sbin/policy-rc.d"
cat > "$R/root/packen.sh" <<'P'
set -e
export DEBIAN_FRONTEND=noninteractive LC_ALL=C.UTF-8
apt-get update -q
apt-get install -y -q --no-install-recommends linux-image-generic restic rclone curl dpkg-repack python3-pyqt6 \
  exfatprogs openssh-server fuse3 libnotify-bin pkexec network-manager acpid smartmontools fonts-dejavu-core
apt-get install -y -q --no-install-recommends /root/vc.deb
apt-get purge -y -q unattended-upgrades cloud-init snapd >/dev/null || true
useradd -m -s /bin/bash -G sudo test
echo test:test | chpasswd
useradd -m -s /bin/bash wolke
systemctl disable apt-daily.timer apt-daily-upgrade.timer motd-news.timer man-db.timer systemd-networkd-wait-online.service 2>/dev/null || true
systemctl enable ssh.service serial-getty@ttyS0.service systemd-networkd
apt-get clean
P
chroot "$R" bash /root/packen.sh > packen.log 2>&1 || { tail -30 packen.log; exit 1; }
rm -f "$R/usr/sbin/policy-rc.d" "$R/root/vc.deb"
for u in root test; do
  h="$R/root"; if [ "$u" = test ]; then h="$R$(chroot "$R" sh -c "echo ~test")"; fi
  install -d -m 700 "$h/.ssh"; install -m 600 schluessel.pub "$h/.ssh/authorized_keys"
done
chroot "$R" sh -c "chown -R test:test ~test"
chroot "$R" ssh-keygen -A
echo 'LABEL=cloudimg-rootfs / ext4 defaults 0 1' > "$R/etc/fstab"
echo testrechner > "$R/etc/hostname"; echo '127.0.1.1 testrechner' >> "$R/etc/hosts"
printf '[Match]\nName=en* eth*\n[Network]\nDHCP=yes\n' > "$R/etc/systemd/network/10-test.network"
printf 'network:\n  version: 2\n' > "$R/etc/netplan/01-test.yaml"; chmod 600 "$R/etc/netplan/01-test.yaml"
kern="$(basename "$(find "$R/boot" -maxdepth 1 -name 'vmlinuz-*-generic' | sort -V | tail -n 1)")"
cp "$R/boot/$kern" kern   # ohne initrd: Treiber für virtio und ext4 sind eingebaut
echo "Kern: $kern"
ende; trap - EXIT
qemu-img convert -O qcow2 basis.raw abbild.qcow2; rm -f basis.raw
echo "Fertig: $O/abbild.qcow2"
