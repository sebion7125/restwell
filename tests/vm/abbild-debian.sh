#!/usr/bin/env bash
# Baut ein Abbild mit Debian aus den Paketen von deb.debian.org. Braucht root, debootstrap, qemu-utils, gdisk und Netz.
# Nur in einer Wegwerf-Umgebung ausführen, nie auf einem Rechner mit echten Archiven.
#   abbild-debian.sh ORDNER [FASSUNG]          (dort landen abbild.qcow2, kern, initrd und der SSH-Schlüssel)
# SCHLUESSELBUND nennt den Debian-Schlüsselbund (Paket debian-archive-keyring)
set -euo pipefail
O="$(readlink -m "${1:?Ordner fehlt}")"; F="${2:-trixie}"; mkdir -p "$O"; cd "$O"
[ -s schluessel ] || ssh-keygen -q -t ed25519 -N "" -C test -f schluessel
rm -f basis.raw; truncate -s 14G basis.raw; sgdisk -n 1:2048:0 basis.raw >/dev/null
laenge="$(sgdisk -i 1 basis.raw | awk '/Partition size/{print $3}')"      # sonst ragt das Dateisystem über die Partition hinaus
dev="$(losetup -f --show -o $((2048 * 512)) --sizelimit $((laenge * 512)) basis.raw)"; R="$O/wurzel"; mkdir -p "$R"
ende() { for p in dev proc sys ""; do if mountpoint -q "$R/$p"; then umount -Rl "$R/$p"; fi; done; losetup -d "$dev"; }
trap ende EXIT
mkfs.ext4 -q "$dev"; mount "$dev" "$R"
debootstrap --keyring="${SCHLUESSELBUND:-/usr/share/keyrings/debian-archive-keyring.gpg}" \
  --include=ca-certificates,sudo,openssh-server,systemd-sysv,systemd-resolved,dbus,udev,libpam-systemd,linux-image-amd64,initramfs-tools,locales,iproute2,exfatprogs,fuse3,procps,polkitd \
  "$F" "$R" https://deb.debian.org/debian > packen.log 2>&1 || { tail -20 packen.log; exit 1; }
mount -t proc proc "$R/proc"; mount -t sysfs sys "$R/sys"
echo "deb https://deb.debian.org/debian $F main" > "$R/etc/apt/sources.list"
chroot "$R" sh -c 'useradd -m -s /bin/bash -G sudo test; echo test:test | chpasswd; useradd -m -s /bin/bash wolke
  systemctl enable ssh systemd-networkd systemd-resolved serial-getty@ttyS0; ssh-keygen -A; printf "virtio_blk\nvirtio_pci\next4\n" >> /etc/initramfs-tools/modules; update-initramfs -u' >> packen.log 2>&1
for h in root "$(chroot "$R" sh -c "echo ~test")"; do install -d -m 700 "$R/$h/.ssh"; install -m 600 schluessel.pub "$R/$h/.ssh/authorized_keys"; done
chroot "$R" sh -c "chown -R test:test ~test"
echo '/dev/vda1 / ext4 defaults 0 1' > "$R/etc/fstab"; echo testrechner > "$R/etc/hostname"; echo '127.0.1.1 testrechner' >> "$R/etc/hosts"
printf '[Match]\nName=en* eth*\n[Network]\nDHCP=yes\n' > "$R/etc/systemd/network/10-test.network"
cp "$R"/boot/vmlinuz-* kern; cp "$R"/boot/initrd.img-* initrd
ende; trap - EXIT
qemu-img convert -O qcow2 basis.raw abbild.qcow2; rm -f basis.raw
echo "Fertig: $O/abbild.qcow2"
