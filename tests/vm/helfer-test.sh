#!/usr/bin/env bash
# In der VM, als root: was jeder nachgestellte Rechner braucht. Nur für die Test-VM.
#   - sudo nimmt jede Anmeldung an (über PAM, ohne NOPASSWD-Regel, damit "schutz" aussagekräftig bleibt)
#   - pkexec und kdialog sind Attrappen, die ihren Aufruf mitschreiben
#   - zweiter Benutzer "wolke" als SFTP-Speicher auf Port 23
set -euo pipefail
[ "$(hostname)" = testrechner ] || { echo "nur in der Test-VM"; exit 1; }
grep -q pam_permit /etc/pam.d/sudo || sed -i '1a auth sufficient pam_permit.so' /etc/pam.d/sudo
cat > /usr/local/bin/kdialog <<'K'
#!/bin/bash
printf '%s\n' "$*" | head -c 300 >> "$HOME/kdialog.log"; echo >> "$HOME/kdialog.log"
case "$*" in *--password*) echo geheim ;; *) exit "$(cat "$HOME/kdialog-antwort" 2>/dev/null || echo 0)" ;; esac
K
cat > /usr/local/bin/pkexec <<'K'
#!/bin/bash
printf '%s\n' "$*" >> "$HOME/pkexec.log"
exec sudo "$@"
K
chmod 755 /usr/local/bin/kdialog /usr/local/bin/pkexec
mkdir -p /etc/systemd/system/ssh.socket.d
printf '[Socket]\nListenStream=0.0.0.0:23\n' > /etc/systemd/system/ssh.socket.d/test.conf
systemctl daemon-reload; systemctl stop ssh.service; systemctl restart ssh.socket
loginctl enable-linger test
usermod -aG adm test       # wie beim ersten Benutzer von Ubuntu, darf damit das Protokoll lesen
install -d -m 700 -o wolke -g wolke ~wolke/.ssh
