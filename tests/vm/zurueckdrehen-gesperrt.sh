#!/usr/bin/env bash
# Auf diesem Rechner, nach distribution.sh mit Testversion 31 in der VM: Update auf eine Version, in der das Zurückdrehen gesperrt ist.
#   zurueckdrehen-gesperrt.sh NAME PAKET31 PAKETNEU      zurueckdrehen.sh von Testversion 31 muss daneben liegen, von dort kommt dreh.sh
set -uo pipefail
cd "$(dirname "$0")" || exit 1; N="${1:?}"; vm() { bash vm.sh "$@"; }; rc=0
soll() { if [[ "$2" == *"$3"* ]]; then echo "ok      $1"; else echo "FEHLER  $1: erwartet \"$3\", bekommen: ${2:0:900}"; rc=1; fi; }
nicht() { if [[ "$2" == *"$3"* ]]; then echo "FEHLER  $1: ${2:0:900}"; rc=1; else echo "ok      $1"; fi; }
r() { vm root "$N" "{ $1; } < /dev/null 2>&1 | cat" 2>&1; }
t() { r "bash /root/dreh.sh $*"; }
neustart() { vm aus "$N"; vm an "$N" || exit 1; for _ in {1..90}; do [[ "$(t anmeldung)" == "active offen"* ]] && return; sleep 2; done; }
du() { r "runuser -l test -c 'export RESTWELL_SPRACHE=de PATH=/usr/local/bin:\$PATH; $1'"; }
installieren() { r "rm -rf ~test/p; install -d -o test ~test/p; tar xzf /root/$1 -C ~test/p; chown -R test: ~test/p"; du 'bash ~/p/restwell-main/paket/install.sh' | tail -n 3; }
vm hin "$N" "$2" /root/alt.tar.gz; vm hin "$N" "$3" /root/neu.tar.gz
sed -n "/^vm root \"\$N\" 'cat > \/root\/dreh.sh' <<'I'\$/,/^I\$/p" zurueckdrehen.sh | sed '1d;$d' | vm root "$N" 'cat > /root/dreh.sh'

soll "Ausgang: Sicherung" "$(t vor)" success
soll "mit Testversion 31 zurückgedreht" "$(t holen)" "Bereit."; neustart; soll "gilt nach dem Neustart" "$(t stand)" "damals damals"
soll "Update" "$(installieren neu.tar.gz)" "sicherung.sh schutz"
soll "Zurückgedrehtes bleibt" "$(t stand)" "damals damals"; soll "Anzeige unverändert" "$(t lage)" "Zurückgedreht:"
a="$(t nochmal)"; soll "neues Zurückdrehen abgelehnt" "$a" "vorübergehend gesperrt"; soll "mit Fehler" "$a" "rc 1"; soll "nichts vorgemerkt" "$(t lage)" "Marke weg"
soll "im Terminal ebenso" "$(du 'sicherung.sh zurueckdrehen')" "vorübergehend gesperrt"
soll "Rückgängig geht noch" "$(t weg)" "Vorgemerkt."; neustart; soll "alles wieder wie vorher" "$(t stand)" "heute heute"; soll "Anzeige" "$(t lage)" "Rückgängig gemacht:"

soll "wieder Testversion 31" "$(installieren alt.tar.gz)" "sicherung.sh schutz"; soll "dort vorgemerkt" "$(t holen)" "Bereit."
soll "Update mit Vormerkung" "$(installieren neu.tar.gz)" "sicherung.sh schutz"; neustart
soll "nicht ausgeführt" "$(t stand)" "heute heute"; a="$(t lage)"; soll "und gesagt" "$a" "Nicht zurückgedreht, es ist alles wie vorher"; soll "Vormerkung weg" "$a" "Marke weg"
soll "Sicherung danach" "$(r 'systemctl start sicherung-taeglich; systemctl show -p Result --value sicherung-taeglich')" success

a="$(r 'export RESTWELL_SPRACHE=de; echo geheim-nur-test > /root/pw; /usr/local/sbin/sicherung-verwalten deinstallieren alles < /root/pw')"
soll "ganz entfernt, Beiseitegelegtes genannt" "$a" "bleiben deshalb aufgehoben"
a="$(r 'ls -A /etc/sicherung; find /etc/sicherung/zurueck -name heim.nmconnection; stat -c %a /etc/sicherung/zurueck; ls ~test/.local/state/sicherung/zurueck')"; echo "$a"
soll "WLAN-Einstellungen noch da" "$a" heim.nmconnection; nicht "Passwort und Einstellungen weg" "$a" $'passwort'; nicht "auch sicherung.conf" "$a" sicherung.conf
soll "danach neu installieren" "$(installieren neu.tar.gz)" "Noch ist nichts eingerichtet"
echo "ENDE rc $rc"; exit "$rc"
