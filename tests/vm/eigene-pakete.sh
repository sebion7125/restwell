#!/usr/bin/env bash
# Von Hand installierte Pakete: Auf einem alten Rechner installieren, sichern, auf einem frischen zurückholen und vergleichen.
#   eigene-pakete.sh [ubuntu26|ubuntu|debian|fedora|arch|suse]...    außerhalb, VM_ORDNER wie bei distributionen.sh (Abbilder müssen da sein)
#   eigene-pakete.sh alt|neu      in der VM, als root
# Die Pakete liegen in VM_ORDNER/pakete/DISTRIBUTION (.deb oder .rpm). Auf Arch baut das Skript selbst eines.
# VM_ORDNER/pakete/starten: je Zeile PAKET, Tabulator, Befehl, Tabulator, erwartete Ausgabe
# Auf Ubuntu und Debian müssen sie wieder da sein. Sonst sichert Restwell sie nicht, dann müssen sie als offener Punkt gemeldet werden.
set -uo pipefail
if [ "${1:-}" != alt ] && [ "${1:-}" != neu ]; then
  cd "$(dirname "$(readlink -f "$0")")/../.."
  B="${VM_ORDNER:?VM_ORDNER ist nicht gesetzt}"; export VM_MB="${VM_MB:-2500}"
  if [ -z "${VM_KERNE:-}" ] && [ "$(systemd-detect-virt 2>/dev/null)" = oracle ]; then export VM_KERNE=1; fi
  [ $# -gt 0 ] || set -- ubuntu26 ubuntu debian fedora arch suse
  git ls-files -z | tar czf "$B/paket-eigene.tar.gz" --null -T - --transform 's,^,restwell-main/,S'
  durchlauf() (   # durchlauf DISTRIBUTION PORT
    set -e; export VM_ORDNER="$B/$1"; v=(bash tests/vm/vm.sh); mkdir -p "$B/pakete/$1"
    frisch() {
      "${v[@]}" weg "$1"; "${v[@]}" neu "$1" "$2"; "${v[@]}" an "$1"
      "${v[@]}" root "$1" 'cloud-init status --wait >/dev/null 2>&1; [ ! -e /etc/arch-release ] || { sed -i "1i Server = https://fastly.mirror.pkgbuild.com/\$repo/os/\$arch" /etc/pacman.d/mirrorlist; pacman -Syu --noconfirm 2>&1 | tail -n 1; }'
      if [ -e "$VM_ORDNER/abbild.qcow2" ] && [[ "$VM_ORDNER" == */arch ]]; then "${v[@]}" aus "$1"; "${v[@]}" an "$1"; fi      # neuer Kernel
      "${v[@]}" root "$1" 'mkdir -p /root/pakete'
      "${v[@]}" hin "$1" "$B/paket-eigene.tar.gz" tests/vm/eigene-pakete.sh tests/vm/distribution.sh /root/
    }
    frisch ep-alt "$2" & a=$!; frisch ep-neu "$(($2 + 1))" & n=$!; wait "$a"; wait "$n"
    "${v[@]}" hin ep-alt "$B/pakete/$1" "$B/pakete/starten" /root/pakete/; "${v[@]}" root ep-alt 'bash /root/eigene-pakete.sh alt' || true
    t="$(mktemp -d "$VM_ORDNER/ep.XXXX")"; "${v[@]}" her ep-alt /root/mit.tar "$t/"; "${v[@]}" aus ep-alt
    "${v[@]}" hin ep-neu "$t/mit.tar" /root/; "${v[@]}" root ep-neu 'bash /root/eigene-pakete.sh neu' || true
    "${v[@]}" aus ep-neu; rm -rf "${t:?}"; echo "DURCHLAUF FERTIG"
  )
  port=2371
  for d in "$@"; do
    while [ "$(jobs -rp | wc -l)" -ge "${NEBENEINANDER:-2}" ]; do sleep 2; done
    echo "$d startet, Protokoll: $B/eigene-$d.log"; durchlauf "$d" "$port" > "$B/eigene-$d.log" 2>&1 < /dev/null & port=$((port + 2))
  done
  wait; rc=0
  for d in "$@"; do
    if [ "$(grep -c '^ENDE rc 0' "$B/eigene-$d.log")" = 3 ] && grep -q '^DURCHLAUF FERTIG' "$B/eigene-$d.log" && ! grep -q '^FEHLER' "$B/eigene-$d.log"; then echo "ok      $d"
    else echo "FEHLER  $d"; grep -A2 '^FEHLER' "$B/eigene-$d.log" || tail -n 5 "$B/eigene-$d.log"; rc=1; fi
  done
  exit "$rc"
fi

[ "$(uname -n)" = testrechner ] || { echo "nur in der Test-VM"; exit 1; }
rc=0; export LC_ALL=C.UTF-8 DEBIAN_FRONTEND=noninteractive; S=/root/mit; H="$(echo ~test)"; . /etc/os-release
soll() { if [[ "$2" == *"$3"* ]]; then echo "ok      $1"; else echo "FEHLER  $1: erwartet \"$3\", bekommen: ${2:0:500}"; rc=1; fi; }
du() { runuser -l test -c "export RESTWELL_SPRACHE=de XDG_RUNTIME_DIR=/run/user/$(id -u test) QT_QPA_PLATFORM=offscreen; $1" </dev/null 2>&1; }
hat() { command -v "$1" >/dev/null 2>&1; }
stand() {   # Name und Version, wenn das Paket ganz installiert ist
  if hat dpkg-query; then dpkg-query -W -f='${Package} ${Version} ${db:Status-Status}\n' "$1"; elif hat pacman; then pacman -Q "$1"; elif rpm -q "$1" >/dev/null 2>&1; then rpm -q "$1"; fi 2>/dev/null; }
dateien() { if hat dpkg; then dpkg -L "$1"; elif hat pacman; then pacman -Qlq "$1"; else rpm -ql "$1"; fi; }
aufnahme() {   # aufnahme PAKET: Inhalt, Rechte und Eigentümer aller Dateien, dazu Bibliotheken, die einem Programm fehlen
  dateien "$1" | sort -u | while IFS= read -r f; do
    if [ -L "$f" ]; then echo "$f -> $(readlink "$f")"
    elif [ -f "$f" ]; then echo "$f $(stat -c '%a %U:%G' "$f") $(sha256sum < "$f")"
      if [ "$(head -c 4 "$f" | tail -c 3)" = ELF ]; then ldd "$f" 2>/dev/null | sed -n "s,^\s*\(.*\) => not found.*,$f fehlt \1,p" | sort -u; fi
    elif [ ! -e "$f" ]; then echo "$f nicht da"; fi
  done 2>/dev/null
}
starten() {   # starten PAKET
  while IFS=$'\t' read -r p befehl erwartet; do [ "$p" = "$1" ] && soll "$p startet" "$(du "timeout 20 $befehl")" "$erwartet"; done < "$S/starten"; }
heim() { (cd "$H/Dokumente" && find . -type f -print0 | sort -z | xargs -0 sha256sum); }
dienste() { dateien "$1" | sed -n 's,.*/\([^/]*\.service\)$,\1,p' | sort -u | while read -r s; do echo "$s $(systemctl is-enabled "$s" 2>&1) $(systemctl is-active "$s" 2>&1)"; done; }

if [ "$1" = alt ]; then
  echo "##### alter Rechner: $PRETTY_NAME"; mkdir -p "$S"; cp /root/pakete/starten "$S/"; shopt -s nullglob; f=(/root/pakete/*/*.deb /root/pakete/*/*.rpm)
  for p in "${f[@]}"; do case "$p" in *.deb) dpkg-deb -f "$p" Package ;; *) rpm -qp --queryformat '%{NAME}\n' "$p" 2>/dev/null ;; esac; done > "$S/namen"
  if hat apt-get; then apt-get update -q >/dev/null; apt-get install -y "${f[@]}"
  # Das Abbild ist schlank. Auf einem Desktop ist desktop-file-utils da, manche Pakete setzen es voraus, ohne es zu nennen
  elif hat dnf; then dnf install -y desktop-file-utils && dnf install -y --nogpgcheck "${f[@]}"
  elif hat zypper; then zypper --non-interactive install desktop-file-utils libfuse2 libgthread-2_0-0 && zypper --non-interactive --no-gpg-checks install --allow-unsigned-rpm "${f[@]}"
  else
    pacman -S --noconfirm --needed base-devel; install -d -o test /tmp/bau; echo eigenes-paket > "$S/namen"
    printf 'pkgname=eigenes-paket\npkgver=1.2\npkgrel=1\narch=(any)\npkgdesc="von Hand gebaut"\npackage() { install -d "$pkgdir/opt/eigenes"; echo eigenes > "$pkgdir/opt/eigenes/datei"; }\n' > /tmp/bau/PKGBUILD
    (cd /tmp/bau && runuser -u test -- makepkg -f && pacman -U --noconfirm ./*.pkg.tar.*)
  fi > /root/pakete.log 2>&1 || { echo "FEHLER  Installation der Pakete"; tail -n 15 /root/pakete.log; rc=1; }
  [ -s "$S/namen" ] || { echo "FEHLER  keine Pakete da"; rc=1; }
  while read -r p; do
    s="$(stand "$p")"; [ -n "$s" ] && echo "ok      installiert: $s" || { echo "FEHLER  $p nicht installiert"; rc=1; }
  done < "$S/namen"
  bash /root/distribution.sh /root/paket-eigene.tar.gz      # bringt PyQt6 mit, deshalb erst danach vergleichen
  while read -r p; do
    stand "$p" > "$S/$p.stand"; aufnahme "$p" > "$S/$p.dateien"; dienste "$p" > "$S/$p.dienste"
    echo "        $(grep -vc ' fehlt ' "$S/$p.dateien") Dateien, Dienste: $(tr '\n' ' ' < "$S/$p.dienste")"; grep -h ' fehlt ' "$S/$p.dateien" | sed 's/^/        /' | head -n 5
    starten "$p"
  done < "$S/namen"
  if hat dpkg; then
    a="$(tar tf /var/lib/sicherung-system/fertig/deb.tar)"; echo "$a"
    while read -r p; do soll "als .deb gesichert: $p" "$a" "./${p}_"; done < "$S/namen"
  fi
  systemctl start sicherung-taeglich; soll "Sicherung mit Systemteil" "$(systemctl show -p Result --value sicherung-taeglich)" success
  soll "Systemteil im Archiv" "$(RESTIC_PASSWORD=geheim-nur-test restic -r /var/lib/sicherung/archiv/restic-archiv ls latest --tag system 2>&1)" listen.tar
  heim > "$S/heim"; echo "        Home: $(wc -l < "$S/heim") Dateien"; cp -r /var/lib/sicherung/archiv/restic-archiv "$S/"; tar cf /root/mit.tar -C /root mit; echo "ENDE rc $rc"
else
  echo "##### frisches System: $PRETTY_NAME"; tar xf /root/mit.tar -C /root; install -d -o test "$H/paket" "$H/archiv"
  tar xzf /root/paket-eigene.tar.gz -C "$H/paket"; cp -r "$S/restic-archiv" "$H/archiv/"; chown -R test: "$H/paket" "$H/archiv"
  while read -r p; do [ -z "$(stand "$p")" ] || { echo "FEHLER  $p war schon da"; rc=1; }; done < "$S/namen"
  # Rückfragen beantwortet hier niemand, siehe distribution-zurueck.sh
  [ -e /etc/pam.d/sudo ] || cp /usr/lib/pam.d/sudo /etc/pam.d/sudo; sed -i '1a auth sufficient pam_permit.so' /etc/pam.d/sudo
  if hat pacman; then printf '#!/bin/sh\nexec /usr/bin/pacman --noconfirm "$@"\n' > /usr/local/bin/pacman; chmod 755 /usr/local/bin/pacman; fi
  if hat zypper; then printf 'Defaults secure_path="/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"\n' > /etc/sudoers.d/test-pfad; chmod 440 /etc/sudoers.d/test-pfad; printf '#!/bin/sh\nexec /usr/bin/zypper --non-interactive "$@"\n' > /usr/local/bin/zypper; chmod 755 /usr/local/bin/zypper; fi
  if [ -e /etc/dnf/dnf.conf ]; then echo 'assumeyes=True' >> /etc/dnf/dnf.conf; fi
  runuser -l test -c "export RESTWELL_SPRACHE=de RESTIC_PASSWORD=geheim-nur-test ARBEIT=\$HOME/zurueck; { echo; yes ja | head -n 40; } | bash paket/restwell-main/paket/wiederherstellen.sh \$HOME/archiv/restic-archiv" > /root/zurueck.log 2>&1
  soll "bis zum Ende" "$(cat /root/zurueck.log)" "=== Fertig ==="; o="$(cat "$H/wiederherstellung-offen.txt" 2>&1)"; echo "--- offen:"; echo "$o"; echo "---"
  a="$(diff "$S/heim" <(heim))"; [ -s "$S/heim" ] && [ -z "$a" ] && echo "ok      Home gleich ($(wc -l < "$S/heim") Dateien)" || { echo "FEHLER  Home anders: $(grep -c '^[<>]' <<< "$a")"; head -n 5 <<< "$a"; rc=1; }
  [[ "$o" != *"Zurückspielen des Home"* ]] || { echo "FEHLER  Home meldet Fehler"; rc=1; }
  systemctl daemon-reload
  while read -r p; do
    if ! hat dpkg; then
      [ -z "$(stand "$p")" ] && echo "ok      $p nicht zurück, wie erwartet" || echo "Hinweis: $p ist da, es gibt es wohl auch in einer Paketquelle"
      [ -n "$(stand "$p")" ] || soll "$p als offen gemeldet" "$o" "$p"; continue; fi
    soll "$p, gleiche Version" "$(stand "$p")" "$(cat "$S/$p.stand")"
    a="$(diff "$S/$p.dateien" <(aufnahme "$p"))"
    [ -z "$a" ] && echo "ok      $p, alle Dateien gleich ($(wc -l < "$S/$p.dateien"))" || { echo "FEHLER  $p, Dateien anders: $(grep -c '^[<>]' <<< "$a")"; head -n 12 <<< "$a"; rc=1; }
    a="$(diff "$S/$p.dienste" <(dienste "$p"))"; [ -z "$a" ] && echo "ok      $p, Dienste gleich" || { echo "FEHLER  $p, Dienste anders: $a"; rc=1; }
    starten "$p"
  done < "$S/namen"
  if hat dpkg; then a="$(dpkg --audit; apt-get check 2>&1 | grep '^E:')"; [ -z "$a" ] && echo "ok      Paketverwaltung in Ordnung" || { echo "FEHLER  Paketverwaltung: $a"; rc=1; }; fi
  [ "$rc" = 0 ] || grep -nE '^E:|rror|dpkg: ' /root/zurueck.log | head -n 20; echo "ENDE rc $rc"
fi
