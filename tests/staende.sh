#!/usr/bin/env bash
# Mit echtem restic und den echten Funktionen aus dem Paket: unvollständige Stände, Vergleich vor der externen Platte,
# mehrere Rechner in einem Archiv, Systemteil in einem Zug, passende Stände bei der Wiederherstellung.
# shellcheck disable=SC1090,SC2034,SC2317,SC2030,SC2031,SC2119,SC2120
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/../paket"
command -v restic >/dev/null || { echo "staende: übersprungen, restic fehlt"; exit 0; }
if [ $# -eq 0 ]; then   # restic braucht je Aufruf fast eine Sekunde, deshalb laufen die Abschnitte nebeneinander
  A="$(mktemp -d)"; trap 'rm -rf "${A:?}"' EXIT; rc=0; pids=()
  for t in wechsel aufbewahrung austausch zwischen abbruch halb vorab rechner wiederherstellen systemteil sperre schaden lokal luecken zustand nachholen vermerk stumm merkdatei zurueckliste vorher gesichert getrennt gross platte platzmangel sammelplatz zwischenspeicher; do bash ../tests/staende.sh "$t" > "$A/$t" 2>&1 & pids+=("$!"); done
  for p in "${pids[@]}"; do wait "$p" || rc=1; done
  cat "$A"/*; [ "$rc" = 0 ] && echo "staende: alles in Ordnung"; exit "$rc"
fi
PAKET="$PWD"; T="$(mktemp -d)"; trap 'rm -rf "${T:?}"' EXIT
export RESTIC_PASSWORD=test RESTIC_CACHE_DIR="$T/cache"
soll() { [ "$2" = "$3" ] || { echo "FEHLER: $1: \"$2\" statt \"$3\""; exit 1; }; echo "ok: $1"; }
funktion() { local f; for f in "${@:2}"; do sed -n "/^$f() /{/}\$/{p;b};:a;p;n;/^}/{p;b};ba}" "$1"; done; }
# shellcheck source=/dev/null
source texte.sh
# shellcheck source=/dev/null
source <(funktion dienst.sh archiv_kurz archiv_ort gemerkt archiv_erkennen archiv_einrichten archiv_umziehen archiv_mitnehmen ziele_namen loeschliste weitere_vergleiche alter_auftrag alte_vermerke fremde_vermerke merk_allein merk_dazu merk_weg merk_erledigt merken_kaputt vergleich_merken_jetzt stichprobe_weiter hinweis orte_nennen loeschen_erlaubt unverglichen cloud_luecken liste_luecken fehlende_suchen zuletzt_dabei eigenes_archiv ausgelassen_nennen ausgelassen_orte ausgelassen_dateien ausgelassen_bericht vorsicherung_uebernehmen probe_weg probe_anfangen probe_ende nur_einmal ausgelassen_text zu_gross_nennen gesichert_vermerken sonderfaelle systemteil system_festhalten cloud_aufbewahren bericht_text schaden_marke schaden_melden pruefung_offen pruefung_ende archiv_pruefen archiv_pruefen_jetzt zuletzt teilweise platz_fehlt pruefen sperren_weg sperren_bericht sichern listen_vermerken unvollstaendig zurueck_offen bestaetigen ablegen merken ziel_voll staende_lesen tag_aendern vergleichspaar vergleich_merken vergleiche_nachholen in_der_cloud letzter_stand vergleichen aufraeumen aufraeumen_jetzt zwischenstaende_weg_jetzt cloud_aufbewahren_jetzt mit_pruefsperre schaden_gemeldet stichprobe_waehlen staende_zeiten alter archiv_bericht lauf_vorab lauf_extern normal zwischenstaende zwischenstaende_weg cloud_gewechselt)
# shellcheck source=/dev/null
source <(funktion gemeinsam.sh cloud_kennung)
PROBE=""; PROBE_ORT="$T/probe"; mkdir "$PROBE_ORT"
log() { :; }; schritt() { :; }; phase() { :; }; melden() { :; }; abbruch() { echo "ABBRUCH $*"; exit 1; }
LAUF=probe; VORSICHERUNG=""; I_QUELLEN=""; I_ART=""; I_ORT=""; ARCHIV_NAME=restic-archiv; I_NAME=""; EXTERNE=(); UNMARKIERT=""; MERKEN_KAPUTT=""; QUELLEN=(); KONF_DIR="$T"; SYSTEMTEIL="$T/keiner"; LIB="$PAKET"; alarm_ausloesen() { echo x >> "$T/alarme"; }
uname() { echo "$RECHNER"; }      # nur "uname -n" kommt vor
# Rückgabe 3 (Dateien nicht lesbar) bzw. 1 (Fehler) nachstellen, alles andere ist echtes restic
restic() {
  local rc=0
  if [ "$1" = backup ]; then
    if [ "$FALL" = kaputt ]; then return 1; fi
    command restic backup -q --host "$RECHNER" "${@:2}" || rc=$?
    if [ "$FALL" = teilweise ]; then rc=3; fi; return "$rc"
  fi
  command restic "$@"
}
TMP="$T"; NEU_STAND=""
neu() { export RESTIC_REPOSITORY="$T/$1"; command restic init -q; FEHLER=(); HINWEISE=(); VERGLICHEN=(); UNMARKIERT=""; UNVERGLICHEN=""; ZWISCHEN_FERTIG=(); LUECKE=""; UNVOLL=""; FALL=gut; }
zahl() { command restic snapshots --json "$@" | python3 -c 'import json,sys; print(len(json.load(sys.stdin)))'; }
quelle_lesen() { Q_GRENZE=50; }; SCHON_GEPRUEFT=""
RECHNER=eins; FERN=""; FORT=""; FORTSCHRITT=""; ALARM="$T/alarm"; ZURUECK_ABLAGE="$T/ablage"; ZURUECK_FRUEHER="$T/fehlt"; STATUS_DIR="$T"; ALTE_AUFTRAEGE="$T/alte-auftraege"; AUFRAEUMEN_TAGE=30; CLOUD_ARCHIV=""; CLOUD_BEHALTEN=()
AUFFAELLIG="$PAKET/auffaellig.py"; Q="$T/q"; mkdir "$Q"; echo a > "$Q/a"; echo b > "$Q/b"

# Außer in „wechsel“ gehören alle Merkdateien zu einem Archiv und liegen direkt im Testordner
if [ "$1" != wechsel ]; then archiv_ort() { echo "$STATUS_DIR"; }; gemerkt() { if [ "$1" = "$(archiv_kurz)" ]; then echo "$STATUS_DIR/$2"; else echo "$STATUS_DIR/fehlt"; fi; }; fi
set +e   # wie der Dienst selbst, soll() bricht bei Abweichungen ab
if [ "$1" = aufbewahrung ]; then
neu tage; heute="$(date +%F)"; gestern="$(date -d '1 day ago' +%F)"
sichern home --time "$gestern 00:01:00" "$Q"; sichern home --time "$heute 00:01:00" "$Q"; voll="$(letzter_stand home)"
rm "$Q/a"; FALL=teilweise; sichern home --time "$heute 00:02:00" "$Q"; echo a > "$Q/a"; FALL=gut
aufraeumen tage --keep-daily 60
soll "vollständiger Stand vom selben Tag bleibt" "$(command restic snapshots --json | grep -c "\"id\":\"$voll\"")" 1
soll "unvollständiger ist gekennzeichnet" "$(zahl --tag home,unvollstaendig)" 1
sichern home --time "$heute 00:03:00" "$Q"; aufraeumen tage --keep-daily 60
soll "der nächste vollständige löst ihn ab, sonst nichts" "$(zahl --tag home) $(zahl --tag home,unvollstaendig)" "3 1"
CLOUD_ARCHIV="$T/tage"; FALL=teilweise; sichern home --time "$heute 00:04:00" "$Q"
soll "Cloud ohne Aufbewahrung bleibt unberührt" "$(zahl --tag home,unvollstaendig)" 1; CLOUD_ARCHIV=""
# Ein halb ausgetauschter Stand ist gekennzeichnet, und solange die Reparatur aussteht, wird nichts gelöscht
neu repa; sichern home --time "$gestern 00:01:00" "$Q"; sichern home --time "$gestern 00:02:00" "$Q"; mkdir "$ZURUECK_ABLAGE"; touch "$ZURUECK_ABLAGE/unfertig"
for q in home cloud system D; do sichern "$q" --time "$heute 00:03:00" "$Q"; done; aufraeumen repa --keep-daily 1
soll "Reparatur offen: gekennzeichnet, andere Quellen nicht" "$(zahl --tag unvollstaendig,zurueckdrehen-unfertig) $(zahl --tag D,unvollstaendig)" "3 0"
soll "nichts gelöscht, steht im Bericht" "$(zahl --tag home) $(grep -c 'Bis das behoben ist, werden keine alten Stände gelöscht' <<< "${HINWEISE[*]}")" "3 1"
soll "das Kennzeichen ist keine Quelle" "$(command restic snapshots --json | staende_zeiten | python3 -c 'import json,sys; d=json.load(sys.stdin); print(sorted(d["quellen"]), sorted(d["unvollstaendig"]))')" "['D', 'home'] ['cloud', 'home', 'system']"
CLOUD_ARCHIV="$T/repa"; sichern cloud --time "$heute 00:04:00" "$Q"; CLOUD_ARCHIV=""
soll "Cloud ohne Aufbewahrung: Grund steht trotzdem im Stand" "$(zahl --tag cloud,unbestaetigt,zurueckdrehen-unfertig)" 1
mv "$ZURUECK_ABLAGE/unfertig" "$ZURUECK_ABLAGE/reparatur"; sichern system --time "$heute 00:05:00" "$Q"; soll "ebenso, wenn eine Reparatur nötig ist" "$(zahl --tag system,unvollstaendig,zurueckdrehen-unfertig)" 2
rm "$ZURUECK_ABLAGE/reparatur"; aufraeumen repa --keep-daily 1; soll "danach wird wieder aufgeräumt" "$(zahl --tag home)" 2

elif [ "$1" = austausch ]; then
# Dieselben Regeln an echten Zuständen der Ablage, die das Zurückdrehen selbst hinterließ
python3 ../tests/zurueckdrehen.py zustand "$T/ablagen" > /dev/null || { echo "FEHLER: Zustände nachstellen"; exit 1; }
heute="$(date +%F)"; gestern="$(date -d '1 day ago' +%F)"
for zustand in vorgemerkt unterbrochen reparatur reparatur-gescheitert unklar repariert; do
  neu "$zustand"; ZURUECK_ABLAGE="$T/fehlt"; for i in 1 2; do sichern home --time "$gestern 00:0$i:00" "$Q"; done; voll="$(letzter_stand home)"
  ZURUECK_ABLAGE="$T/ablagen/$zustand"; sichern home --time "$heute 00:03:00" "$Q"; aufraeumen "$zustand" --keep-daily 1
  liste="$(command restic snapshots --json)"; waehlbar="$(STAND="" LISTE="$liste" QUELLE=home bash -c 'txt() { :; }; sag() { :; }; source <(sed -n "/^AUSWAHL=/,/^done      # Stände gewählt/p" wiederherstellen.sh) > /dev/null; echo "$STAND"')"
  case "$zustand" in
    vorgemerkt|repariert) soll "$zustand: gewöhnliche Sicherung, Überzähliges wird gelöscht" "$(zahl) $(zahl --tag unvollstaendig) $([ "$waehlbar" != "$voll" ] && echo der neue)" "1 0 der neue" ;;
    *) soll "$zustand: nichts gelöscht, der neue Stand ist unvollständig, vorgeschlagen wird der alte" "$(zahl) $(zahl --tag home,unvollstaendig,zurueckdrehen-unfertig) $waehlbar" "3 1 $voll" ;;
  esac
done

elif [ "$1" = schaden ]; then
# Drei Ergebnisse der Archivprüfung: in Ordnung, beschädigt, nicht möglich. Nach einem Schaden wird nichts gelöscht.
TMP="$T"; EXTERN_NAME=platte; ZIELNAME=platte; marke="$T/beschaedigt"
neu heil; head -c 3000000 /dev/urandom > "$Q/daten"; for i in 1 2 3; do command restic backup -q --host "$RECHNER" --tag home --time "2025-01-0$i 10:00:00" "$Q"; done
# Vor 0.17 wartet restic mit --retry-lock, das dauert hier zu lange
restic() { local kurz=() x; for x in "$@"; do [ "$x" = 10m ] && x=1s; kurz+=("$x"); done; command restic "${kurz[@]}"; }
archiv_pruefen --read-data >/dev/null; soll "in Ordnung" "$? $(ls "$marke" 2>/dev/null)" "0 "
RESTIC_PASSWORD=falsch archiv_pruefen >/dev/null; soll "falsches Passwort: nicht möglich" "$? $(ls "$marke" 2>/dev/null)" "2 "
RESTIC_REPOSITORY="$T/weg" archiv_pruefen >/dev/null; soll "kein Archiv da: nicht möglich" "$?" 2
RESTIC_REPOSITORY="sftp:127.0.0.1:/x" archiv_pruefen -o sftp.args="-p 9 -oBatchMode=yes" >/dev/null; soll "keine Verbindung: nicht möglich" "$?" 2
cp -r "$T/heil" "$T/kaputt"      # vor dem Abbruch, der lässt Pakete zurück, die zu keinem Stand gehören
head -c 60000000 /dev/urandom > "$T/viel"; command restic backup -q --host "$RECHNER" --limit-upload 500 "$T/viel" >/dev/null 2>&1 & p=$!
for _ in {1..100}; do [ -z "$(ls "$T/heil/locks")" ] || break; sleep 0.2; done
archiv_pruefen >/dev/null; soll "aktive Sperre: nicht möglich" "$? $(grep -c 'already locked' <<< "$PRUEF_GRUND")" "2 1"; kill -KILL "$p"; wait "$p" 2>/dev/null; command restic unlock >/dev/null
export RESTIC_REPOSITORY="$T/kaputt"; f="$(find "$T/kaputt/data" -type f -size +500k | head -n 1)"
cp "$f" "$T/gut"; chmod u+w "$f"; printf XXXX | dd of="$f" bs=1 seek=5000 conv=notrunc 2>/dev/null
melden() { [ -z "$FERN" ] || echo "$2" >> "$T/gemeldet"; }; gemeldet() { grep -c "ARCHIV BESCHÄDIGT: ${1:-}" "$T/gemeldet" 2>/dev/null; }
soll "beschädigt" "$(pruefen platte alles | tail -n 1) $(ls "$marke")" "FEHLER im Archiv, bitte nichts Altes löschen! $marke"
soll "Schaden sofort gemeldet" "$(gemeldet 'Externe Platte (platte)')" 1
pruefen platte alles >/dev/null; soll "derselbe Schaden nur einmal" "$(gemeldet)" 1
rm "$marke"; FERN=1; archiv_pruefen --read-data >/dev/null; FERN=""; soll "Sicherungslauf meldet es selbst, hier nicht doppelt" "$(gemeldet) $(ls "$marke")" "1 $marke"
rm "$marke"; INNEN="$T/kaputt"; I_NAME=innen; archiv_pruefen --read-data >/dev/null; soll "interne Platte benannt" "$(gemeldet 'Interne Platte (innen)')" 1; rm "$T/beschaedigt"; INNEN=""
CLOUD_ARCHIV="$T/kaputt"; archiv_pruefen --read-data >/dev/null; soll "Cloud benannt" "$(gemeldet 'Cloud')" 1; rm "$T/beschaedigt"; CLOUD_ARCHIV=""; echo gestern > "$marke"
HINWEISE=(); aufraeumen "extern-platte" --keep-last 1; soll "nach einem Schaden wird nichts gelöscht" "$(zahl) $(grep -c 'nicht gelöscht' <<< "${HINWEISE[0]}")" "3 1"
archiv_pruefen >/dev/null; soll "Prüfung ohne Daten hebt den Schaden nicht auf" "$? $(ls "$marke")" "0 $marke"
# Die Sperre gegen das Löschen steht schon vor der Prüfung da. Jedes ( ) ist ein eigener Dienstlauf, der nur kennt, was in Dateien steht
offene() { find "$T" -maxdepth 1 -name 'pruefung-offen.*' | wc -l; }; darf() { ( HINWEISE=(); FEHLER=(); MERKEN_KAPUTT=""; if loeschen_erlaubt > /dev/null; then echo ja; else echo nein; fi ); }
cp "$T/gemeldet" "$T/gemeldet-vorher"; rm "$marke"; soll "vorher darf gelöscht werden" "$(darf) $(offene)" "ja 0"
( mv() { [[ "$*" != *beschaedigt* ]] || return 1; command mv "$@"; }; archiv_pruefen --read-data ) > /dev/null; soll "Schaden nicht zu vermerken: die Sperre bleibt über den Lauf hinaus" "$? $(ls "$marke" 2>/dev/null) $(darf) $(offene)" "1  nein 1"
n="$(zahl)"; ( aufraeumen x --keep-last 1 ) > /dev/null; soll "  der nächste Lauf löscht nichts" "$(zahl)" "$n"
cat "$T/gut" > "$f"; archiv_pruefen --read-data-subset=1M > /dev/null; soll "  eine gelungene Stichprobe hebt sie nicht auf" "$? $(darf)" "0 nein"
archiv_pruefen --read-data > /dev/null; soll "  die Prüfung des ganzen Archivs schon" "$? $(darf) $(offene)" "0 ja 0"
( mktemp() { return 1; }; restic() { if [ "$1" = check ]; then echo gestartet > "$T/gestartet"; else command restic "$@"; fi; }; archiv_pruefen; echo "$? $PRUEF_GRUND" > "$T/grund" ); soll "Sperre nicht zu speichern: gar nicht erst geprüft" "$([ -e "$T/gestartet" ] || echo nicht) $(grep -c '^2 .*nicht merken' "$T/grund") $(offene)" "nicht 1 0"
pruefen_und() {   # pruefen_und SIGNAL TEXT [Optionen]: eine Prüfung, die mittendrin endet, mit allem, was dazugehört. Wie systemd beim Herunterfahren
  rm -f "$T/laeuft"; export TEXT="$2" T; python3 -c 'import subprocess,sys,os,signal,time
p = subprocess.Popen(["bash", "-c", sys.argv[2], "probe", *sys.argv[3:]], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(100):
    if os.path.exists(os.environ["T"] + "/laeuft"): break
    time.sleep(.05)
time.sleep(.2); os.killpg(p.pid, getattr(signal, "SIG" + sys.argv[1])); p.wait()' "$1" "TMP='$T'; $(declare -f archiv_ort archiv_erkennen archiv_einrichten archiv_umziehen archiv_mitnehmen ziele_namen loeschliste weitere_vergleiche alter_auftrag alte_vermerke fremde_vermerke merk_allein merk_dazu merk_weg merk_erledigt merken_kaputt vergleich_merken_jetzt merken mit_pruefsperre stichprobe_waehlen stichprobe_weiter archiv_pruefen archiv_pruefen_jetzt pruefung_ende ablegen schaden_marke archiv_kurz in_der_cloud txt hinweis log 2>/dev/null)
STATUS_DIR='$T'; ALTE_AUFTRAEGE='$T/alte-auftraege'; RESTIC_REPOSITORY='$T/heil'; EXTERN_NAME=platte; INNEN=''; LAUF=\$\$; FERN=; HINWEISE=(); restic() { if [ \"\$1\" = cat ]; then command restic \"\$@\"; return; fi; echo \"\$TEXT\"; touch '$T/laeuft'; sleep 20; }; trap pruefung_ende EXIT; trap 'exit 130' TERM; archiv_pruefen \"\$@\"" "${@:3}"
}
pruefen_und KILL "load indexes"; soll "Stromausfall beim Prüfen: gesperrt" "$(darf) $(offene)" "nein 1"; archiv_pruefen > /dev/null; soll "  bis dieselbe Prüfung gelingt" "$(darf) $(offene)" "ja 0"
pruefen_und KILL "read some data" --read-data-subset=1M; archiv_pruefen > /dev/null; soll "  eine unterbrochene Stichprobe hebt nur die ganze Prüfung auf" "$(darf) $(offene)" "nein 1"; archiv_pruefen --read-data > /dev/null; soll "  hier" "$(darf)" ja
pruefen_und TERM "create exclusive lock for repository" --read-data; soll "heruntergefahren, bevor restic etwas las: keine Sperre" "$(darf) $(offene)" "ja 0"
pruefen_und TERM "load indexes" --read-data; soll "heruntergefahren, während es las: gesperrt" "$(darf) $(offene)" "nein 1"; archiv_pruefen --read-data > /dev/null
# Nur was restic bekanntermaßen vor dem Lesen sagt, hebt die Sperre auf. Keine Ausgabe oder eine unbekannte beweist nichts
for z in "" "checking something new" $'create exclusive lock for repository\nsomething new'; do pruefen_und TERM "$z" --read-data; soll "  Ausgabe ${z//$'\n'/, }: gesperrt" "$(darf) $(offene)" "nein 1"; archiv_pruefen --read-data > /dev/null; done
( restic() { if [ "$1" = check ]; then printf 'create exclusive lock for repository\nunable to create lock in backend: repository is already locked by PID 7 on x by y (UID 0, GID 0)\nlock was created at 2026-01-01 (1s ago)\nstorage ID 01234567\nthe `unlock` command can be used to remove stale locks\n'; return 11; fi; command restic "$@"; }; archiv_pruefen ) > /dev/null; soll "  nur gesperrt von einem anderen Lauf: erledigt" "$? $(darf) $(offene)" "2 ja 0"
# Ein Schaden ist schon gemeldet, dann reißt die Verbindung ab
( restic() { case "$*" in "cat config --no-lock") if [ -e "$T/einmal-da" ]; then return 1; fi; touch "$T/einmal-da"; command restic "$@"; return ;; esac; if [ "$1" = check ]; then printf 'load indexes\nciphertext verification failed\nFatal: repository contains errors\n'; fi; return 1; }; archiv_pruefen ) > /dev/null; rc=$?
n="$(zahl)"; ( aufraeumen x --keep-last 1 ) > /dev/null; soll "Schaden gemeldet, danach keine Verbindung: gesperrt, auch im nächsten Lauf" "$rc $(darf) $([ "$(zahl)" = "$n" ] && echo alle da)" "2 nein alle da"; archiv_pruefen > /dev/null
# Eine unterbrochene Stichprobe wird genau wiederholt. Der Teil mit dem beschädigten Paket ergibt sich aus dessen Namen
b="$(basename "$f")"; teil=$((16#${b:0:2} % 3 + 1)); pruefen_und KILL "load indexes" --read-data-subset=$teil/3
archiv_pruefen --read-data-subset=$((teil % 3 + 1))/3 > /dev/null; soll "ein anderer Teil gelingt: weiter gesperrt" "$? $(darf)" "0 nein"
STICHPROBE=""; stichprobe_waehlen 1; soll "  als Nächstes kommt der unterbrochene dran" "$STICHPROBE" "$teil/3"
echo mehr > "$Q/mehr"; command restic backup -q --host "$RECHNER" --tag home "$Q/mehr"; printf XXXX | dd of="$f" bs=1 seek=5000 conv=notrunc 2>/dev/null
archiv_pruefen --read-data-subset=$teil/3 > /dev/null; soll "  ist dort etwas beschädigt, findet er es, auch nach einer neuen Sicherung" "$? $([ -e "$marke" ] && echo vermerkt)" "1 vermerkt"
cat "$T/gut" > "$f"; rm "$marke"; pruefen_und KILL "load indexes" --read-data-subset=$teil/3; archiv_pruefen --read-data-subset=$teil/3 > /dev/null; soll "  ist alles gut, ist er erledigt" "$? $(darf) $(offene)" "0 ja 0"
# Jeder Teil kommt in einer Runde genau einmal dran, auch wenn das Archiv dabei wächst. Erst danach wird neu eingeteilt
pakete_() { restic() { case "$1" in list) seq "$PAKETE" ;; cat) command restic "$@" ;; check) [ -z "${GEHT_NICHT:-}" ] || { echo "load indexes"; return 1; } ;; esac; }; }
rm -f "$T/stichprobe"; a="$(pakete_; for PAKETE in 4 4 5 7 7 9; do STICHPROBE=""; archiv_pruefen stichprobe=17 > /dev/null; printf '%s ' "$STICHPROBE"; done)"; soll "reihum, die Zahl der Teile bleibt eine Runde lang" "$a" "1/4 2/4 3/4 4/4 1/7 2/7 "
a="$(pakete_; PAKETE=7; GEHT_NICHT=1 archiv_pruefen stichprobe=17 > /dev/null; cat "$T/stichprobe"; archiv_pruefen stichprobe=17 > /dev/null; cat "$T/stichprobe"; offene)"; soll "  eine gescheiterte zählt nicht weiter, die Wiederholung schon" "$a" $'3 7\n4 7\n0'
a="$(pakete_; PAKETE=15; archiv_pruefen stichprobe=17 > /dev/null; echo "$STICHPROBE")"; soll "  Archiv mehr als doppelt so groß: neu eingeteilt" "$a" 1/15
echo 7 > "$T/stichprobe"; a="$(pakete_; PAKETE=5; archiv_pruefen stichprobe=17 > /dev/null; echo "$STICHPROBE")"; soll "  Angabe einer früheren Testversion: neue Runde" "$a" 1/5; rm -f "$T/stichprobe"
( restic() { return 1; }; stichprobe_waehlen 500; echo "${STICHPROBE#*/}" ) > "$T/aus"; soll "  Größe unbekannt: der kleinste Teil" "$(cat "$T/aus")" 256
# Prüfen und Löschen gleichzeitig: Das Löschen wartet und kennt dann das Ergebnis
n="$(zahl)"; rm -f "$T/prueft"; ( restic() { case "$1" in cat) command restic "$@" ;; check) touch "$T/prueft"; sleep 1.5; echo "load indexes"; echo "ciphertext verification failed"; echo "Fatal: repository contains errors"; return 1 ;; esac; }; archiv_pruefen ) > /dev/null 2>&1 & p=$!
for _ in {1..200}; do [ ! -e "$T/prueft" ] || break; sleep .05; done; ( aufraeumen x --keep-last 1 ) > /dev/null; soll "Prüfung findet einen Schaden, während gelöscht werden soll: nichts gelöscht" "$([ "$(zahl)" = "$n" ] && echo alle da) $([ -e "$marke" ] && echo vermerkt)" "alle da vermerkt"; wait "$p"; rm "$marke"
( exec 4>> "$T/pruefung-sperre"; flock 4; HINWEISE=(); PRUEFEN_WARTEN=1; aufraeumen x --keep-last 1; echo "${HINWEISE[*]}" ) > "$T/aus"; soll "  dauert die Prüfung zu lange: nichts gelöscht, gesagt" "$([ "$(zahl)" = "$n" ] && echo alle da) $(grep -c 'erst beim nächsten Mal' "$T/aus")" "alle da 1"
( sleep 2; aufraeumen_jetzt() { flock -n "$T/pruefung-sperre" true || echo gesperrt; }; aufraeumen x ) > "$T/aus"; soll "  während gelöscht wird, kann keine Prüfung beginnen" "$(cat "$T/aus")" gesperrt
pruefen_und TERM "load indexes, Pack ID does not match" --read-data; soll "heruntergefahren, aber etwas gefunden: gesperrt" "$(darf) $(offene)" "nein 1"; archiv_pruefen --read-data > /dev/null
printf XXXX | dd of="$f" bs=1 seek=5000 conv=notrunc 2>/dev/null; pruefen platte alles > /dev/null; mv "$T/gemeldet-vorher" "$T/gemeldet"; cat "$T/gut" > "$f"; soll "ganz geprüft und heil" "$(pruefen platte alles | tail -n 1) $(ls "$marke" 2>/dev/null)" "BESTANDEN: Das ganze Archiv ist lesbar und unbeschädigt. "
aufraeumen "extern-platte" --keep-last 1; soll "danach wird wieder aufgeräumt" "$(zahl)" 1
f="$(find "$T/kaputt/data" -type f -size +500k | head -n 1)"; chmod u+w "$f"; printf XXXX | dd of="$f" bs=1 seek=5000 conv=notrunc 2>/dev/null
pruefen platte alles >/dev/null; soll "neuer Schaden nach der Entwarnung wird wieder gemeldet" "$(gemeldet 'Externe Platte (platte)')" 2

elif [ "$1" = lokal ]; then
# Archiv wählen: Zum Lesen genügt ein schreibgeschütztes. Ein Cloud-Zugang, der sich nicht übernehmen ließ, wird nicht benutzt
ziel_() { ( source <(funktion dienst.sh ziel); ist_intern() { [ "$1" = intern ]; }; innen_pruefen() { [ "${1:-}" = lesen ] || abbruch gesperrt; }; cloud_vorbereiten() { return "${CLOUD_GEHT:-0}"; }
  abbruch() { echo "ABBRUCH ${1%% *}"; exit 1; }; INNEN="$T/innen"; mkdir -p "$INNEN"; touch "$INNEN/config"; ziel "$@"; echo weiter ); }
soll "Archiv wählen: nur lesen, schreiben, Cloud, Cloud mit altem Zugang" "$(ziel_ intern lesen) $(ziel_ intern) $(ziel_ cloud lesen) $(CLOUD_GEHT=1 ziel_ cloud lesen)" "weiter ABBRUCH gesperrt weiter ABBRUCH Der"
# Harter Ausfall auf einer Platte, genau zwischen Stand und Vermerk: Der Stand gilt nicht als vollständig
TMP="$T"; EXTERN_NAME=platte; ZIELNAME=platte
neu ausfall; sichern home "$Q"; gut="$(letzter_stand home)"; soll "vollständig: kein Kennzeichen übrig" "$(zahl --tag home,unbestaetigt) $(zahl)" "0 1"
echt="$(declare -f restic)"; eval "echt_$echt"; sleep 1.1
{ ( ich="$BASHPID"; restic() { [ "$1" != tag ] || kill -9 "$ich" "$BASHPID"; echt_restic "$@"; }; sichern home "$Q"; echo ueberlebt > "$T/ueberlebt" ); } 2>/dev/null
soll "mittendrin ausgefallen, der Stand liegt schon da" "$([ -e "$T/ueberlebt" ] && echo nein || echo ja) $(zahl --tag home)" "ja 2"
soll "zählt im Bericht nicht als vollständig" "$(command restic snapshots --json | staende_zeiten | python3 -c 'import json,sys; print(list(json.load(sys.stdin)["unvollstaendig"]))')" "['home']"
rm -f "$T"/unbestaetigt; auswahl() { STAND=""; QUELLE=home; LISTE="$(restic snapshots --json)"; source <(sed -n '/^AUSWAHL=/,/^done      # Stände gewählt/p' "$PAKET/wiederherstellen.sh") >/dev/null; echo "$STAND"; }
soll "Wiederherstellung nimmt den vollständigen" "$(auswahl)" "$gut"
aufraeumen x --keep-last 1; soll "er verdrängt ihn auch nicht" "$(auswahl)" "$gut"
restic() { [ "$1" != tag ] || return 1; echt_restic "$@"; }; sleep 1.1; sichern home "$Q"; eval "$echt"
soll "Vermerk ging nicht: bleibt vorgemerkt" "$(wc -l < "$T/unbestaetigt")" 1
bestaetigen; soll "wird nachgeholt" "$([ "$(auswahl)" != "$gut" ] && echo ja) $([ -e "$T/unbestaetigt" ] || echo leer)" "ja leer"
# Bekannter Schaden oder Alarm: Auch Zwischenstände bleiben
neu teile; sichern home "$Q"; TAG=home-teil sichern home "$Q"; ZWISCHEN_FERTIG=(home)
echo gestern > "$T/beschaedigt"; aufraeumen x --keep-last 1; zwischenstaende_weg home; soll "Schaden: Zwischenstand bleibt" "$(zahl --tag home-teil) ${#HINWEISE[@]}" "1 1"
soll "Bericht: Platte nicht grün" "$(EXTERNE=("platte|x|home"); I_NAME=""; date '+%F %T' > "$T/zuletzt-extern-platte"; SYSTEMTEIL="$T/x"; bericht_text | grep -c '^❌ platte: .*ARCHIV BESCHÄDIGT')" 1
rm "$T/beschaedigt"; touch "$ALARM"; aufraeumen x --keep-last 1; soll "Alarm: bleibt auch" "$(zahl --tag home-teil)" 1
rm "$ALARM"; aufraeumen x --keep-last 1; soll "sonst weg" "$(zahl --tag home-teil)" 0
# Vergleich für den Trojaner-Alarm geht nicht: nichts löschen und beim nächsten Mal nachholen
neu vergleich; : > "$T/container"; : > "$T/fuse"; : > "$T/ausschluss.txt"; KONF_DIR="$T"; LIB="$PAKET"
mkdir "$Q/viele"; for i in {1..80}; do echo "$i" > "$Q/viele/$i"; done; normal home "$Q"; sleep 1.1; rm -r "$Q/viele"
restic() { [ "$1" != diff ] || return 1; echt_restic "$@"; }; normal home "$Q"; aufraeumen x --keep-last 1; eval "$echt"
soll "Vergleich gescheitert: alles bleibt, mit Hinweis" "$(zahl --tag home) $(grep -c 'Trojaner-Alarm' <<< "${HINWEISE[*]}") $([ -e "$T/alarme" ] && echo Alarm)" "2 1 "
UNVERGLICHEN=""; sleep 1.1; SCHON_GEPRUEFT=home; normal home "$Q"; soll "nächster Lauf vergleicht mit dem alten Stand" "$(wc -l < "$T/alarme") $(find "$T" -maxdepth 1 -name "vergleich-offen*" | wc -l)" "1 0"
UNVERGLICHEN=""; aufraeumen x --keep-last 1; soll "danach wird wieder aufgeräumt" "$(zahl --tag home)" 1

elif [ "$1" = luecken ]; then
# Ein Ordner aus cloud.txt ist verschwunden: War er im letzten vollständigen Stand, gilt der neue als unvollständig
KONF_DIR="$T"; TMP="$T"; ZIELNAME=cloud; neu wolke; CLOUD_ARCHIV="$RESTIC_REPOSITORY"; mkdir "$T/c1" "$T/c2"; echo 1 > "$T/c1/a"; echo 2 > "$T/c2/a"
lauf() { HINWEISE=(); LUECKE=""; UNVOLL=""; printf "%s\n" "$@" > "$T/cloud"; sleep 1.1; cloud_luecken; sichern cloud "$@"; }
voll() { command restic snapshots --json | staende_zeiten | python3 -c 'import json,sys; d=json.load(sys.stdin); print(len(d["quellen"]), len(d["unvollstaendig"]))'; }
printf '# x\n%s\n%s\n%s\n' "$T/c1" "$T/c2" "$T/nie" > "$T/cloud.txt"
lauf "$T/c1" "$T/c2"; soll "nie dagewesen: nur ein Hinweis" "${#HINWEISE[@]} $(voll)" "1 1 0"
mv "$T/c2" "$T/weg"; lauf "$T/c1"; soll "verschwunden: unvollständig, mit Warnung" "$(grep -c 'zuletzt noch dabei' <<< "${HINWEISE[0]}") $UNVOLL $(voll)" "1  cloud  1 1"
lauf "$T/c1"; soll "bleibt so" "$(voll)" "1 1"
sed -i '/c2$/d' "$T/cloud.txt"; lauf "$T/c1"; soll "aus der Auswahl genommen: wieder vollständig" "$(voll)" "1 0"

gleich="$(voll)"; cloud_unterbrochen() { echo "$1" > "$T/unterbrochen"; exit 1; }; echo "$T/c2" >> "$T/cloud.txt"
( restic() { echo "could not load snapshots: weg" >&2; echo "[]"; }; HINWEISE=(); LUECKE=""; cloud_luecken; echo weiter > "$T/weiter" )
soll "Liste nicht lesbar: unterbrechen statt bestätigen" "$([ -e "$T/unterbrochen" ] && echo ja) $([ -e "$T/weiter" ] && echo weiter) $(voll)" "ja  $gleich"
( restic() { echo 'Ignoring "x": kaputt' >&2; command restic "$@"; }; HINWEISE=(); LUECKE=""; cloud_luecken; echo "$LUECKE $(grep -c 'nicht feststellbar' <<< "${HINWEISE[*]}")" > "$T/einzeln" )
soll "einzelne Stände nicht lesbar: sichern, aber unvollständig" "$(cat "$T/einzeln")" "cloud 1"
mkdir "$T/c2"; echo "$T/c1" > "$T/cloud"; HINWEISE=(); LUECKE=""; cloud_luecken
soll "Ordner erst nach dem Lesen der Auswahl wieder da: zählt als fehlend" "$(grep -c "$T/c2" <<< "${HINWEISE[*]}")" 1

# Container und Ausnahmen: Fehlt etwas, das früher dabei war, verdrängt der neue Stand den alten auch beim Aufräumen nicht
neu cont; TMP="$T"; ZIELNAME=platte; I_NAME=platte; SYSTEMTEIL="$T/keiner"; systemteil_="$(declare -f systemteil)"; systemteil() { :; }; : > "$T/trotzdem-sichern.txt"; : > "$T/ausnahmen"; head -c 3000 /dev/urandom > "$T/v1"; head -c 3000 /dev/urandom > "$T/v2"; cp "$T/v2" "$T/v2.original"
alles_da() { grep -v '^#' "$T/container.txt" | while read -r z; do if [ -e "$z" ]; then echo "$z"; fi; done > "$T/container"; }
sichere() { HINWEISE=(); LUECKE=""; UNVOLL=""; FEHLER=(); sleep 1.1; alles_da; sonderfaelle; }
printf '# x\n%s\n%s\n%s\n' "$T/v1" "$T/v2" "$T/nie" > "$T/container.txt"
sichere; soll "Container: ausgewählt, aber noch nie dagewesen: unvollständig" "$(grep -c 'zum Sichern ausgewählt, es ist aber nicht da' <<< "${HINWEISE[*]}") $UNVOLL" "1  container "
sed -i '/nie$/d' "$T/container.txt"
echo /etc/selbst-eingetragen > "$T/trotzdem-sichern.txt"; sichere; soll "selbst eingetragen und nicht da, auch unter /etc: unvollständig" "$(grep -c 'zum Sichern ausgewählt' <<< "${HINWEISE[*]}") $UNVOLL" "1  ausnahmen "
LIB="$T/vorlage"; mkdir "$LIB"; echo /etc/gibt-es-nicht > "$LIB/trotzdem-sichern.txt"; echo /etc/gibt-es-nicht > "$T/trotzdem-sichern.txt"; sichere; LIB="$PAKET"; soll "Ordner aus der Vorlage, den es hier nicht gibt: nur ein Hinweis" "$(grep -c 'Nicht gesichert' <<< "${HINWEISE[*]}") $UNVOLL" "1 "
: > "$T/trotzdem-sichern.txt"
ALTER_STAND="$(command restic snapshots --json | python3 -c 'import json,sys; print(json.load(sys.stdin)[-1]["id"])')"
mv "$T/v2" "$T/v2.weg"; for i in 1 2 3; do sichere; soll "Container fehlt, Lauf $i" "$(grep -c 'war früher aber dabei' <<< "${HINWEISE[*]}") $UNVOLL" "1  container "; done
command restic forget --group-by host,tags --keep-last 1 --prune >/dev/null 2>&1
command restic restore "$ALTER_STAND" --target "$T/geholt" >/dev/null 2>&1; soll "nach dem Aufräumen ist der fehlende Container noch da" "$(cmp "$T/geholt$T/v2" "$T/v2.original" && echo gleich)" gleich
mv "$T/v1" "$T/v1.weg"; sichere; soll "alle fehlen: kein neuer Stand, aber gemeldet" "$(grep -c 'war früher aber dabei' <<< "${HINWEISE[*]}") $UNVOLL" "1  container "
mv "$T/v1.weg" "$T/v1"; sed -i '/v2$/d;/nie$/d' "$T/container.txt"; sichere; soll "absichtlich gelöscht und aus der Liste genommen: wieder vollständig" "${#HINWEISE[@]} $UNVOLL" "0 "
# Dasselbe in der Cloud, mit dem echten Abschnitt aus lauf_cloud
mv "$T/v2.weg" "$T/v2"; neu contc; TMP="$T"; ZIELNAME=cloud; CLOUD_ARCHIV="$RESTIC_REPOSITORY"; CLOUD_CONTAINER=ja; cloud_sichern() { sichern "$@"; }; cloud_unterbrochen() { echo "unterbrochen: $1"; }
printf '%s\n' "$T/v1" "$T/v2" > "$T/container.txt"
wolke_() { HINWEISE=(); LUECKE=""; UNVOLL=""; FEHLER=(); sleep 1.1; alles_da; source <(sed -n '/^lauf_cloud()/,/^}/p' dienst.sh | sed -n '/then systemteil cloud_sichern; fi$/,/cloud_unterbrochen "${FEHLER/p'); }
stand_voll() { command restic snapshots --json | staende_zeiten | python3 -c 'import json,sys; d=json.load(sys.stdin); print(*d["quellen"], "/", *d["unvollstaendig"])'; }
wolke_; soll "Cloud, beide Container da" "${#HINWEISE[@]} $UNVOLL $(stand_voll)" "0  container /"
mv "$T/v2" "$T/v2.weg"; wolke_; soll "Cloud, ein Container fehlt: gemeldet und unvollständig" "$(grep -c 'war früher aber dabei' <<< "${HINWEISE[*]}") $UNVOLL $(stand_voll)" "1  container  container / container"
CLOUD_CONTAINER=nein; wolke_; soll "Container gar nicht für die Cloud gewählt: kein Hinweis" "${#HINWEISE[@]} $UNVOLL" "0 "
# Gar kein Systemteil: Das ist keine vollständige Sicherung
eval "$systemteil_"; HINWEISE=(); UNVOLL=""; systemteil sichern; soll "Systemteil fehlt ganz: gemeldet und unvollständig" "$(grep -c 'fehlen die Systemeinstellungen' <<< "${HINWEISE[*]}") $UNVOLL" "1  system "

elif [ "$1" = stumm ] || [ "$1" = merkdatei ]; then
# restic endet auch dann mit 0, wenn es Stände nicht lesen oder Tags nicht ändern konnte, und sagt es nur als Text
TMP="$T"; EXTERN_NAME=platte; ZIELNAME=platte; KONF_DIR="$T"; LIB="$PAKET"; : > "$T/container"; : > "$T/fuse"; : > "$T/ausschluss.txt"
merker() { find "$T" -maxdepth 1 -name 'vergleich-offen*' | wc -l; }; alarme() { if [ -e "$T/alarme" ]; then wc -l < "$T/alarme"; else echo 0; fi; }
lauf() { HINWEISE=(); FEHLER=(); UNVERGLICHEN=""; UNMARKIERT=""; MERKEN_KAPUTT=""; UNVOLL=""; ZWISCHEN_FERTIG=(); }
viele() { mkdir -p "$Q/viele"; local i; for i in {1..80}; do echo "$i" > "$Q/viele/$i"; done; }
echt="$(declare -f restic)"; eval "echt_$echt"; V="$T/vergleich-offen-home"
if [ "$1" = stumm ]; then
neu stumm; normal home "$Q"; lauf; restic() { [ "$1" != tag ] || { echo "unable to modify the tags for snapshot ID, ignoring" >&2; return 0; }; echt_restic "$@"; }
normal home "$Q"; aufraeumen x --keep-last 1; eval "$echt"
soll "Tag nicht geändert, trotzdem Rückgabe 0: bleibt vorgemerkt, nichts gelöscht" "$(wc -l < "$T/unbestaetigt") $(zahl --tag home)" "1 2"
bestaetigen; soll "nachgeholt" "$([ -e "$T/unbestaetigt" ] || echo leer) $(zahl --tag home,unbestaetigt)" "leer 0"
# Tag gesetzt, dann Ausfall: Die Merkdatei nennt noch die alte Kennung. restic 0.20 meldet dafür einen Fehler, ältere nicht
lauf; sichern home "$Q"; echo "$NEU_STAND" > "$T/unbestaetigt"
restic() { echt_restic "$@" || return; [ "$1" != tag ] || return 1; }; bestaetigen; eval "$echt"
soll "schon bestätigt, restic meldet Fehler: erledigt" "$([ -e "$T/unbestaetigt" ] || echo leer) ${#HINWEISE[@]}" "leer 0"
# Ein einzelner beschädigter Eintrag (echtes restic): ab 0.20 kommt gar keine Liste mehr, bis 0.19 fehlt er nur
a="$(letzter_stand home)"; cp -r "$RESTIC_REPOSITORY" "$T/defekt"; f="$T/defekt/snapshots/$a"; chmod u+w "$f"; echo kaputt > "$f"
( export RESTIC_REPOSITORY="$T/defekt" RESTIC_CACHE_DIR="$T/cache2"; staende_lesen > "$T/liste"; echo "$? $(head -c 1 "$T/liste")"
  exit() { echo "abgebrochen"; }; source <(sed -n '/^QUELLE=home; fehl=/,/^rm -f "$fehl"/p' "$PAKET/wiederherstellen.sh") > "$T/aus" 2>&1
  python3 -c 'import json,sys; print(len(json.loads(sys.argv[1])))' "$LISTE"; echo "$QUELLE $(grep -c 'Womöglich gibt es einen neueren' "$T/aus")" ) > "$T/defekt.aus" 2>/dev/null
soll "ein beschädigter Eintrag: erkannt, die übrigen lassen sich zurückholen" "$(paste -sd ' ' "$T/defekt.aus")" "2 [ $(($(zahl) - 1)) home 1"
# In diesem Archiv weiter sichern: ab 0.20 scheitert schon die Suche nach dem vorigen Stand
( export RESTIC_REPOSITORY="$T/defekt" RESTIC_CACHE_DIR="$T/cache3"; lauf; sichern home "$Q" >/dev/null 2>&1; echo "${#NEU_STAND} ${#FEHLER[@]}" ) > "$T/defekt.aus"
soll "ein beschädigter Eintrag: es wird weiter gesichert" "$(cat "$T/defekt.aus")" "64 0"
# Verbindung reißt ab, nachdem ein Teil der Namen da ist: nicht mit einem einzelnen Schaden verwechseln
( restic() { case "$1" in list) echo "$a"; return 1 ;; snapshots) [[ "$*" == *"$a"* ]] || return 1; echt_restic "$@" ;; esac; }
  staende_lesen >/dev/null; echo "$?"; exit() { echo "abgebrochen"; }
  source <(sed -n '/^QUELLE=home; fehl=/,/^rm -f "$fehl"/p' "${WDH:-$PAKET/wiederherstellen.sh}") > "$T/aus" 2>&1; grep -c 'Womöglich gibt es einen neueren' "$T/aus" ) > "$T/teil.aus" 2>/dev/null || true
soll "Liste nur zum Teil da: gilt als nicht lesbar, Wiederherstellung warnt" "$(paste -sd ' ' "$T/teil.aus")" "1 1"
if [ "$(id -u)" != 0 ]; then chmod 000 "$RESTIC_REPOSITORY/snapshots"; letzter_stand home >/dev/null; soll "echtes restic, Liste nicht lesbar: wird erkannt" "$?" 1; chmod 755 "$RESTIC_REPOSITORY/snapshots"; fi
lauf; viele; normal home "$Q"; rm -r "$Q/viele"; rm -f "$T/alarme"; lauf; a="$(letzter_stand home)"; vergleich_merken home "$a"; sichern home "$Q"; n="$(zahl)"
restic() { [ "$1" != snapshots ] || { echo "could not load snapshots: weg" >&2; echo "[]"; return 0; }; echt_restic "$@"; }; vergleichen home "$a"; aufraeumen x --keep-last 1
soll "leere Liste mit Rückgabe 0: Vergleich bleibt offen, nichts gelöscht" "$(merker) $(alarme) $(eval "$echt"; zahl)" "1 0 $n"
restic() { if [ "$1" = snapshots ]; then echo "Ignoring \"$a\": kaputt" >&2; echt_restic "$@" | python3 -c 'import json,sys; print(json.dumps([s for s in json.load(sys.stdin) if s["id"]!=sys.argv[1]]))' "$a"; return 0; fi; echt_restic "$@"; }
lauf; aufraeumen x --keep-last 1; eval "$echt"; soll "Vergleichsstand gerade nicht lesbar: gilt nicht als gelöscht" "$(merker) $(alarme) $(zahl)" "1 0 $n"
lauf; aufraeumen x --keep-last 1; soll "wieder lesbar: Alarm" "$(merker) $(alarme)" "0 1"
else
# Cloud und Platte sichern gleichzeitig: Mitten im Schreiben der einen Merkdatei schreibt die andere Sicherung ihre
( sync() { if [ -z "${mitten:-}" ]; then mitten=1; merken "$T/merk-cloud" cloud; echo "$?" > "$T/rc-cloud"; fi; }; merken "$T/merk-platte" platte; echo "$?" > "$T/rc-platte" ) || true
soll "zwei Sicherungen gleichzeitig: jede behält ihre Merkdatei" "$(cat "$T/merk-platte" "$T/merk-cloud" "$T/rc-platte" "$T/rc-cloud" 2>/dev/null | paste -sd ' ') $(find "$T" -name '.merken*' | wc -l)" "platte cloud 0 0 0"
# Dasselbe mit den Prüfsummen der Köderdateien: Während die eine rechnet, erfasst die andere alle
( source <(funktion "$PAKET/dienst.sh" koeder_erfassen); mkdir "$T/k"; KOEDER=("$T/k/a" "$T/k/b"); echo a > "$T/k/a"; echo b > "$T/k/b"; KOEDER_SUMMEN="$T/k/summen"
  sha256sum() { if [ ! -e "$T/k/mitten" ]; then : > "$T/k/mitten"; koeder_erfassen; fi; command sha256sum "$@"; }; koeder_erfassen ) || true
soll "Köder gleichzeitig erfasst: jede Prüfsumme genau einmal" "$(wc -l < "$T/k/summen") $(find "$T/k" -name 'summen?*' | wc -l)" "2 0"
# Harter Ausfall, bevor der Alarm gespeichert ist
neu ausfall; viele; normal home "$Q"; rm -r "$Q/viele"; lauf
{ ( ich="$BASHPID"; alarm_ausloesen() { kill -9 "$ich"; }; normal home "$Q" ); } 2>/dev/null; soll "Ausfall vor dem Alarm: Vergleich bleibt offen" "$(merker) $(alarme)" "1 0"
lauf; alarm_ausloesen() { return 1; }; aufraeumen x --keep-last 1; soll "Alarm nicht speicherbar: bleibt offen, nichts gelöscht" "$(merker) $(zahl --tag home)" "1 2"; alarm_ausloesen() { echo x >> "$T/alarme"; }
# Leere Merkdatei einer Quelle, die nicht mehr gesichert wird: löst sich durch einen Vergleich auf, nicht von selbst
: > "$V"; lauf; aufraeumen x --keep-last 9; soll "leere Merkdatei: wird verglichen, sperrt nicht dauerhaft" "$(merker) $(alarme)" "0 1"
# Voriger Stand unbekannt, Zeitstempel in derselben Sekunde
neu sekunde; rm -f "$T"/alarme; lauf; viele; sichern home --time "2025-01-01 10:00:00" "$Q"; rm -r "$Q/viele"; echo unbekannt > "$V"; sichern home --time "2025-01-01 10:00:00" "$Q"; vergleichen home ""
soll "gleiche Sekunde: trotzdem verglichen" "$(alarme) $(merker)" "1 0"
neu allein; rm -f "$T"/alarme; echo unbekannt > "$V"; sichern home "$Q"; vergleichen home ""; soll "wirklich kein früherer Stand: erledigt" "$(alarme) $(merker) ${UNVERGLICHEN:-nein}" "0 0 nein"
# Merkdateien nicht schreibbar, etwa weil die Platte voll ist: sichern ja, löschen nein, keine Endlosschleife
neu voll; lauf; normal home "$Q"; n="$(zahl)"; mktemp() { [[ "$*" != *.merken* ]] || return 1; command mktemp "$@"; }; lauf; OFFEN=""
( melden() { echo "$2" > "$T/gesagt"; }; normal home "$Q"; echo weiter ) > "$T/aus"; soll "Vergleich nicht vorzumerken: kein neuer Stand, das wird gesagt" "$(zahl) $(grep -c weiter "$T/aus") $(grep -c 'nicht merken' "$T/gesagt")" "$n 0 1"
soll "  danach wieder Platz: gesichert und verglichen" "$(unset -f mktemp; lauf; VERGLICHEN=(); normal home "$Q" > /dev/null; echo "${VERGLICHEN[*]} $(merker) $(zahl)")" "home 0 $((n + 1))"
z="$(letzter_stand home)"; a="$(command restic snapshots --json --tag home | python3 -c 'import json,sys; print(next(s["id"] for s in json.load(sys.stdin) if s["id"] != sys.argv[1]))' "$z")"
printf '%s\n%s\n' "$z" "$a" > "$T/unbestaetigt"; export T PAKET; ( bestaetigen; echo fertig > "$T/fertig" ) & p=$!; for _ in {1..150}; do [ ! -e "$T/fertig" ] || break; sleep 0.2; done; kill "$p" 2>/dev/null
soll "Bestätigen endet, Liste bleibt" "$([ -e "$T/fertig" ] && echo ja) $(wc -l < "$T/unbestaetigt")" "ja 2"
unset -f mktemp; echo "abc" >> "$T/unbestaetigt"; lauf; bestaetigen; soll "danach geht es weiter, auch mit einem beschädigten Rest" "$([ -e "$T/unbestaetigt" ] || echo leer) $(zahl --tag home,unbestaetigt)" "leer 0"
fi

elif [ "$1" = zustand ] || [ "$1" = nachholen ] || [ "$1" = vermerk ]; then
# Eine ausstehende oder gescheiterte Prüfung gilt nie durch einen weiteren Fehler als erledigt
TMP="$T"; EXTERN_NAME=platte; ZIELNAME=platte; KONF_DIR="$T"; LIB="$PAKET"; : > "$T/container"; : > "$T/fuse"; : > "$T/ausschluss.txt"
merker() { find "$T" -maxdepth 1 -name 'vergleich-offen*' | wc -l; }; alarme() { if [ -e "$T/alarme" ]; then wc -l < "$T/alarme"; else echo 0; fi; }
lauf() { HINWEISE=(); FEHLER=(); UNVERGLICHEN=""; UNMARKIERT=""; UNVOLL=""; ZWISCHEN_FERTIG=(); sleep 1.1; }
echt="$(declare -f restic)"; eval "echt_$echt"
if [ "$1" = zustand ]; then
# Uhr zurückgestellt: Bestätigt wird der neue Stand, nicht der zeitlich neueste
neu uhr; command restic backup -q --host "$RECHNER" --tag home --tag unbestaetigt --time "2025-01-01 12:00:00" "$Q"; sichern home --time "2025-01-01 11:00:00" "$Q"
soll "Uhr zurück: der richtige Stand ist bestätigt" "$(command restic snapshots --json | staende_zeiten | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["quellen"].get("home","")[11:16], d["unvollstaendig"].get("home","")[11:16])')" "11:00 12:00"
FORT="$T/fort"; phase() { :; }; FORTSCHRITT="$PAKET/fortschritt.py"; sichern home "$Q" >/dev/null; soll "Kennung auch mit Anzeige" "${#NEU_STAND}" 64
echo 'raise SystemExit(1)' > "$T/kaputt.py"; FORTSCHRITT="$T/kaputt.py"; sichern home "$Q" >/dev/null; soll "und wenn die Anzeige ausfällt" "${#NEU_STAND} ${#FEHLER[@]}" "64 0"; FORT=""; FORTSCHRITT=""
# Vergleich scheitert, danach lässt sich auch die Liste nicht lesen: Der erste Vergleichsstand bleibt vorgemerkt
neu kette; rm -f "$T"/alarme; mkdir "$Q/viele"; for i in {1..80}; do echo "$i" > "$Q/viele/$i"; done; normal home "$Q"; rm -r "$Q/viele"
lauf; restic() { [ "$1" != diff ] || return 1; echt_restic "$@"; }; normal home "$Q"; eval "$echt"
lauf; b="$(letzter_stand home)"; sichern home "$Q"; restic() { [ "$1" != snapshots ] || return 1; echt_restic "$@"; }; vergleichen home "$b"; eval "$echt"
soll "zweiter Fehler: Vergleich bleibt offen, kein Alarm verschluckt" "$(merker) $(alarme)" "1 0"
lauf; aufraeumen x --keep-last 1; soll "Quelle nicht an der Reihe: wird vor dem Löschen nachgeholt" "$(merker) $(alarme)" "0 1"
elif [ "$1" = nachholen ]; then
neu liegt; rm -f "$T"/alarme; mkdir "$Q/viele"; for i in {1..80}; do echo "$i" > "$Q/viele/$i"; done; normal home "$Q"; rm -r "$Q/viele"
restic() { [ "$1" != diff ] || return 1; echt_restic "$@"; }; lauf; normal home "$Q"; lauf; aufraeumen x --keep-last 1
soll "Nachholen scheitert: nichts gelöscht" "$(zahl --tag home) $(merker) $(grep -c Trojaner <<< "${HINWEISE[*]}")" "2 1 1"; eval "$echt"
rm -f "$T"/vergleich-offen*; lauf; mkdir "$Q/viele"; for i in {1..80}; do echo "$i" > "$Q/viele/$i"; done; normal home "$Q"; rm -r "$Q/viele"; rm -f "$T/alarme"; lauf
: > "$T/einmal"; restic() { if [ "$1" = snapshots ] && [ -e "$T/einmal" ]; then rm "$T/einmal"; return 1; fi; echt_restic "$@"; }; normal home "$Q"; eval "$echt"
soll "voriger Stand anfangs nicht feststellbar: trotzdem verglichen" "$(alarme) $(merker)" "1 0"
else
# Der vorgemerkte Stand bekommt durch das Bestätigen eine neue Kennung
neu kennung; rm -f "$T"/alarme; mkdir "$Q/viele"; for i in {1..80}; do echo "$i" > "$Q/viele/$i"; done
restic() { [ "$1" != tag ] || return 1; echt_restic "$@"; }; lauf; normal home "$Q"; rm -r "$Q/viele"
restic() { case "$1" in tag|diff) return 1 ;; esac; echt_restic "$@"; }; lauf; normal home "$Q"; eval "$echt"; bestaetigen; lauf; normal home "$Q"
soll "neue Kennung wird gefunden" "$(alarme) $(merker)" "1 0"
# Bestätigen scheitert: nichts löschen, auch keine Zwischenstände, und die Platte ist nicht grün
neu vermerk; rm -f "$T"/alarme; normal home "$Q"; lauf; normal home "$Q"; TAG=home-teil sichern home "$Q"; lauf
restic() { [ "$1" != tag ] || return 1; echt_restic "$@"; }; normal home "$Q"; aufraeumen x --keep-last 1; eval "$echt"
soll "Vermerk fehlt: alles bleibt, mit Hinweis" "$(zahl --tag home) $(zahl --tag home-teil) $(grep -c 'noch nicht als vollständig bestätigt' <<< "${HINWEISE[*]}")" "3 1 1"
soll "Bericht: Platte gelb" "$(EXTERNE=("platte|x|home"); I_NAME=""; date '+%F %T' > "$T/zuletzt-extern-platte"; SYSTEMTEIL="$T/x"; bericht_text | grep -c '^⚠️ platte: .*noch nicht als vollständig')" 1
bestaetigen; lauf; ZWISCHEN_FERTIG=(home); aufraeumen x --keep-last 1; soll "danach wird wieder aufgeräumt" "$(zahl --tag home) $(zahl --tag home-teil)" "1 0"
fi

elif [ "$1" = sperre ]; then
# Eine Sperre von einem hart beendeten Lauf verschwindet und wird gemeldet, die eines laufenden bleibt
neu sperre; ZIELNAME=platte; command restic backup -q "$Q"; head -c 60000000 /dev/urandom > "$T/viel"
langsam() { local vorher; vorher="$(find "$RESTIC_REPOSITORY/locks" -type f | wc -l)"; command restic backup -q --limit-upload 1000 "$T/viel" >/dev/null 2>&1 & p=$!
  for _ in {1..100}; do [ "$(find "$RESTIC_REPOSITORY/locks" -type f | wc -l)" -le "$vorher" ] || break; sleep 0.2; done; }
sperren() { find "$RESTIC_REPOSITORY/locks" -type f | wc -l; }
sperren_weg; soll "ohne Sperre kein Hinweis" "${#HINWEISE[@]}" 0
langsam; kill -KILL "$p"; wait "$p" 2>/dev/null; soll "harter Abbruch lässt eine Sperre liegen" "$(sperren)" 1
langsam; sperren_weg; soll "nur die alte ist weg" "$(sperren)" 1
soll "gemeldet" "${#HINWEISE[@]} $(grep -c 'entfernt: 1\.' <<< "${HINWEISE[0]}")" "1 1"
kill -KILL "$p"; wait "$p" 2>/dev/null; sperren_weg; soll "zweite auch weg" "$(sperren)" 0
command restic forget -q --keep-last 5 >/dev/null 2>&1; soll "Aufräumen geht wieder" "$?" 0
command restic check -q >/dev/null 2>&1; soll "Archivprüfung geht wieder" "$?" 0
printf '2020-01-01 10:00\t9\talt\n' >> "$T/sperren-entfernt"; soll "im Bericht, nur die letzten 7 Tage" "$(sperren_bericht | grep -c 'platte: 1 alte Sperren') $(sperren_bericht | wc -l)" "2 2"
HINWEISE=(); RESTIC_REPOSITORY="$T/gibtsnicht" sperren_weg; soll "Fehlschlag warnt" "$(grep -c 'nicht entfernen' <<< "${HINWEISE[0]}")" 1

elif [ "$1" = zwischen ] || [ "$1" = abbruch ]; then
# Zwischenstände: ab 1,5 MB Neuem alle 1 MB einer. Sonderzeichen in Namen dürfen nichts durcheinanderbringen.
KONF_DIR="$T"; LIB="$PAKET"; TMP="$T"; ZIELNAME=platte; ETAPPE_PLATTE=1000000; echo '*.tmp' > "$T/ausschluss.txt"; : > "$T/container"; : > "$T/fuse"
gross() { mkdir -p "$(dirname "$Q/$1")"; head -c "${2:-700000}" /dev/urandom > "$Q/$1"; }
hat() { command restic ls "$1" | grep -c "$2"; }
neu zwischen
if [ "$1" = zwischen ]; then
  normal home "$Q"; soll "wenig Neues: kein Zwischenstand" "$(find "$T/zwischen-home" -type f ! -name anders | wc -l)" 0
  sleep 1.1; for n in 'a [1]' 'b*$x' 'c?ä' d e; do gross "neu/$n/f"; done; gross weg.tmp
  # Bei jedem Lauf mitzählen, was der jeweilige Stand enthält
  eval "echtes_$(declare -f sichern)"; sichern() { echtes_sichern "$@"; echo "${TAG:-$1} $(hat latest '/f$') $(hat latest '/b$') $(hat latest 'weg.tmp') ${FORTSCHRITT_TEIL:-}" >> "$T/verlauf"; }
  normal home "$Q"; soll "Zwischenstände wachsen, alles Alte ist immer dabei" "$(paste -sd ';' "$T/verlauf")" \
    "home-teil 2 1 0 Teil 1 von 3;home-teil 4 1 0 Teil 2 von 3;home 5 1 0 Teil 3 von 3"
  soll "bis zum Aufräumen bleiben sie" "$(zahl --tag home-teil)" 2; aufraeumen x --keep-last 9
  soll "danach sind sie weg" "$(zahl --tag home-teil) $(zahl --tag home) $(find "$T" -maxdepth 1 -name 'zwischen-platte*' | wc -l)" "0 2 0"
else
  normal home "$Q"; sleep 1.1; for n in {1..8}; do gross "neu/$n/f"; done
  eval "echtes_$(declare -f sichern)"; lauf=0
  sichern() { lauf=$((lauf + 1)); [ "$lauf" != "$AB" ] || FALL=kaputt; echtes_sichern "$@"; FALL=gut; }
  voll="$(letzter_stand home)"; AB=3; normal home "$Q"
  soll "Abbruch: Fehler gemeldet, Zwischenstand bleibt" "${#FEHLER[@]} $(zahl --tag home-teil)" "1 2"
  soll "darin alles bis dahin" "$(hat "$(letzter_stand home-teil)" '/f$')" 4
  soll "neuester vollständiger ist weiter der alte" "$(letzter_stand home)" "$voll"
  FEHLER=(); lauf=0; AB=0; normal home "$Q"
  soll "Fortsetzen: nur noch das Fehlende in Teilen" "$lauf" 2
  aufraeumen x --keep-last 9; soll "fertig: alles da, Zwischenstände weg" "$(hat "$(letzter_stand home)" '/f$') $(zahl --tag home-teil)" "8 0"
fi
elif [ "$1" = halb ]; then
# Endet ein großer Lauf unvollständig, bleiben die Zwischenstände, und Bericht und Zustand sagen es
KONF_DIR="$T"; LIB="$PAKET"; TMP="$T"; ZIELNAME=platte; ETAPPE_PLATTE=1000000; : > "$T/ausschluss.txt"; : > "$T/container"; : > "$T/fuse"
neu halb; normal home "$Q"; voll="$(command restic snapshots --json | python3 -c 'import json,sys; print(json.load(sys.stdin)[0]["time"])')"
zeiten() { command restic snapshots --json | staende_zeiten | python3 -c 'import json,sys
d=json.load(sys.stdin); print(d["quellen"].get("home")==sys.argv[1], sorted(d["quellen"]), sorted(d["unvollstaendig"]))' "$voll"; }
bericht() { ( flock() { return 1; }; archiv_bericht x 2 "" 1 home ) | grep home; }
soll "vollständig" "$(zeiten) $(bericht | cut -d: -f1)" "True ['home'] [] ✅ home"
sleep 1.1; mkdir "$Q/neu"; for n in 1 2 3 4; do head -c 700000 /dev/urandom > "$Q/neu/$n"; done
FALL=teilweise; normal home "$Q"; soll "unvollständiges Ende: Zwischenstand bleibt" "${#FEHLER[@]} $(zahl --tag home-teil)" "0 1"
soll "Zustand: vollständig ist weiter der alte" "$(zeiten)" "True ['home'] ['home']"
soll "Bericht warnt" "$(bericht | grep -c '^⚠️ home: vollständig .*danach nur unvollständig')" 1
aufraeumen x --keep-last 9; soll "auch beim Aufräumen bleibt er" "$(zahl --tag home-teil)" 1
FALL=gut; UNVOLL=""; normal home "$Q"; aufraeumen x --keep-last 9; soll "nach vollständigem Lauf weg" "$(zahl --tag home-teil) $(bericht | cut -d: -f1)" "0 ✅ home"
neu wolke; CLOUD_ARCHIV="$RESTIC_REPOSITORY"; sichern home "$Q"; voll_id="$(letzter_stand home)"; voll="$(command restic snapshots --json | python3 -c 'import json,sys; print(json.load(sys.stdin)[0]["time"])')"
soll "Cloud: vollständiger Stand ist bestätigt" "$(zahl --tag home,unbestaetigt) $(zahl --tag "vollstaendig-$voll_id") $(zeiten)" "1 1 True ['home'] []"
sleep 1.1; FALL=teilweise; sichern home "$Q"; soll "unvollständiger bleibt unbestätigt" "$(zahl) $(zeiten)" "3 True ['home'] ['home']"
bestaetigen; soll "auch später" "$(zeiten)" "True ['home'] ['home']"
# Ausfall zwischen Stand und Vermerk: für einen neuen Rechner ohne Merkliste ist er nicht vollständig
echt="$(declare -f restic)"; eval "echt_$echt"; restic() { [[ "$*" != *"--tag vollstaendig-"* ]] || return 1; echt_restic "$@"; }
sleep 1.1; FALL=gut; sichern home "$Q"; cp "$T/unbestaetigt" "$T/merk"; rm "$T/unbestaetigt"
offen() { command restic snapshots --json | staende_zeiten | python3 -c 'import json,sys; print(json.load(sys.stdin)["ausstehend"])'; }
cp "$T/merk" "$T/unbestaetigt"; soll "Vermerk steht aus: wird gesondert gezeigt" "$(offen) $(bericht | grep -c '^⚠️ home: .*noch nicht als vollständig bestätigt')" "['home'] 1"; rm "$T/unbestaetigt"
soll "Ausfall vor dem Vermerk: gilt nicht" "$(zahl --tag home) $(zeiten)" "3 True ['home'] ['home']"
eval "$echt"; mv "$T/merk" "$T/unbestaetigt"; bestaetigen; rm -f "$T/unbestaetigt"
soll "beim nächsten Mal nachgeholt" "$(zahl --tag home) $(zeiten) $(offen)" "3 False ['home'] [] []"
CLOUD_BEHALTEN=(--keep-daily 7); sichern home "$Q"; soll "mit Aufbewahrung: Tag entfernt statt Vermerk" "$(zahl --tag home,unbestaetigt) $(zahl --tag home) $(zahl)" "3 4 6"; CLOUD_BEHALTEN=()
# Dasselbe mit hartem Ausfall (kill -9) genau zwischen Stand und Vermerk, danach das echte Wiederherstellungsskript auf einem neuen Rechner
neu ausfall; CLOUD_ARCHIV="$RESTIC_REPOSITORY"; sichern home "$Q"; gut="$(letzter_stand home)"; sleep 1.1
( ich="$BASHPID"; restic() { [[ "$*" != *"--tag vollstaendig-"* ]] || kill -9 "$ich" "$BASHPID"; echt_restic "$@"; }; sichern home "$Q"; echo ueberlebt > "$T/ueberlebt" ) 2>/dev/null
soll "Rechner ist mittendrin ausgefallen, der Stand liegt schon da" "$([ -e "$T/ueberlebt" ] && echo nein || echo ja) $(zahl --tag home)" "ja 2"
rm -f "$T/unbestaetigt" "$T/unvollstaendig-cloud"; neuer="$(letzter_stand home)"
auswahl() { STAND="$1"; QUELLE=home; LISTE="$(restic snapshots --json)"; source <(sed -n '/^AUSWAHL=/,/^done      # Stände gewählt/p' "$PAKET/wiederherstellen.sh"); }
soll "neuer Rechner nimmt den bestätigten" "$(auswahl "" >/dev/null; echo "$STAND")" "$gut"
soll "und nennt den neueren" "$(auswahl "" | grep -c "neueren, aber unvollständigen Stand: ${neuer:0:8}")" 1
soll "ausdrücklich geht er, mit Hinweis" "$(auswahl "$neuer" | grep -c 'Dieser Stand ist unvollständig')" 1
CLOUD_ARCHIV=""
# Wechsel des Ziels: Der Merker gilt nur für das Archiv, zu dem er gehört. Leer (ältere Fassung) heißt: nichts ändern
KONF_DIR="$T/konf"; mkdir -p "$KONF_DIR/ssh"; STATUS_DIR="$T/wechsel"; mkdir "$STATUS_DIR"
server() { printf 'Host storagebox\n  HostName %s\n  User u1\n  Port 23\n' "$1" > "$KONF_DIR/ssh/config"; }
merker() { cloud_gewechselt; if [ -e "$STATUS_DIR/cloud-angelegt" ]; then echo bleibt; else echo weg; fi; }
CLOUD_ARCHIV=sftp:storagebox:a; server eins; : > "$STATUS_DIR/cloud-angelegt"
soll "leerer Merker bleibt" "$(merker)" bleibt
cloud_kennung > "$STATUS_DIR/cloud-angelegt"; touch "$STATUS_DIR/unbestaetigt"; soll "gleiches Ziel" "$(merker)" bleibt
server zwei; soll "anderer Server, gleicher Ordner: neu verbinden, aber jede Sperre bleibt" "$(merker) $(ls "$STATUS_DIR")" "weg unbestaetigt"; rm "$STATUS_DIR/unbestaetigt"
cloud_kennung > "$STATUS_DIR/cloud-angelegt"; CLOUD_ARCHIV=sftp:storagebox:b; soll "anderer Ordner" "$(merker)" weg
cloud_kennung > "$STATUS_DIR/cloud-angelegt"; CLOUD_ARCHIV=rclone:google:b; soll "anderer Anbieter" "$(merker)" weg
STATUS_DIR="$T"; CLOUD_ARCHIV=""
elif [ "$1" = wechsel ]; then
# Sperren gehören zum Archiv, nicht zu Adresse, Platte oder Name. Zwei echte Archive, eines davon über zwei Wege
TMP="$T"; CLOUD_ARCHIV=""; EXTERN_NAME=x; neu eins; command restic backup -q --host "$RECHNER" --tag home "$Q"; neu zwei; ln -s "$T/eins" "$T/eins-anders"
KONF_DIR="$T/konf"; mkdir "$KONF_DIR"; STATUS_DIR="$T/wechsel"; mkdir "$STATUS_DIR"; ids=(); for w in eins zwei; do ids+=("$(command restic -r "$T/$w" cat config | sed -n 's/.*"id": "\(.*\)".*/\1/p')"); done
wege() { if [ -n "${2:-}" ]; then CLOUD_ARCHIV=""; EXTERN_NAME="$2"; else CLOUD_ARCHIV="$T/$1"; fi; RESTIC_REPOSITORY="$T/$1"; }
sperren() { ( HINWEISE=(); MERKEN_KAPUTT=""; cloud_gewechselt; archiv_erkennen ${1:+"$1"}; echo "$? $(loeschen_erlaubt > /dev/null && echo frei || echo gesperrt)" ); }; merk() { find "$STATUS_DIR" -type f \( -name '*beschaedigt*' -o -name '*unbestaetigt*' -o -name 'pruefung-offen*' -o -name 'vergleich-offen*' \) | wc -l; }
alte() { echo gestern > "$STATUS_DIR/beschaedigt-cloud"; for f in pruefung-offen-cloud.daten.x cloud-unbestaetigt vergleich-offen-cloud-cloud; do echo "$f" > "$STATUS_DIR/$f"; done; }
A="$STATUS_DIR/archive/${ids[0]}"; B="$STATUS_DIR/archive/${ids[1]}"
wege eins; soll "nicht erkannt: kein Löschen" "$(loeschen_erlaubt > /dev/null && echo frei || echo gesperrt)" gesperrt
alte; soll "angezeigt wird ein alter Schaden schon vorher" "$(cat "$(gemerkt cloud beschaedigt)")" gestern
soll "aus einer früheren Fassung, ohne Kennung: alles zieht um" "$(sperren) $(cd "$A" && echo *)" "0 gesperrt beschaedigt pruefung-offen.daten.x unbestaetigt vergleich-offen-cloud"; cloud_kennung > "$STATUS_DIR/cloud-angelegt"
soll "  angezeigt wird er weiter" "$(cat "$(gemerkt cloud beschaedigt)")" gestern
echo spaet > "$STATUS_DIR/cloud-unbestaetigt"; soll "  ein Lauf der alten Fassung schreibt noch etwas: kommt dazu" "$(sperren) $(xargs < "$A/unbestaetigt") $(merk)" "0 gesperrt cloud-unbestaetigt spaet 4"
wege eins-anders; soll "dasselbe Archiv unter anderer Adresse: gesperrt" "$(sperren) $([ -e "$STATUS_DIR/cloud-angelegt" ] || echo neu verbunden)" "0 gesperrt neu verbunden"
wege eins platte; soll "als Platte mit anderem Namen: gesperrt" "$(sperren) $(cat "$(gemerkt extern-platte beschaedigt)")" "0 gesperrt gestern"; wege eins neuername; soll "  auch nach dem Umbenennen der Platte" "$(sperren)" "0 gesperrt"
( wege eins platte; archiv_erkennen; exec 4>> "$(archiv_ort)/pruefung-sperre"; flock 4; PRUEFEN_WARTEN=1; wege eins neuername; archiv_pruefen --read-data; echo "$? $PRUEF_GRUND" > "$T/aus" ) > /dev/null; soll "  zwei Namen, ein Archiv: nie zwei Prüfungen zugleich" "$(grep -c '^2 .*gerade schon geprüft' "$T/aus")" 1
wege zwei; soll "wirklich ein anderes Archiv: frei" "$(sperren)" "0 frei"; echo heute > "$B/beschaedigt"; soll "  dessen eigener Schaden zählt" "$(sperren)" "0 gesperrt"
archiv_pruefen --read-data > /dev/null; soll "  dessen Prüfung hebt nur dessen Sperre auf" "$? $(sperren) $(merk)" "0 0 frei 4"
wege eins; soll "zurück beim ersten: wieder gesperrt" "$(sperren)" "0 gesperrt"
( mv "$T/eins" "$T/eins-weg"; archiv_pruefen --read-data; echo "$?" > "$T/aus" ) > /dev/null 2>&1; mv "$T/eins-weg" "$T/eins"; soll "nicht zu öffnen: keine Entwarnung" "$(cat "$T/aus") $(merk)" "2 4"
# Ein Upload der vorigen Fassung läuft beim Update noch und kennt nur die alten Namen. Er ist erst bei der Vorbereitung und hat seine Sperre noch gar nicht
rm -rf "${STATUS_DIR:?}"/*; alte; wege eins; command sleep 600 & altlauf=$!; seit() { sed 's/.*) //' "/proc/$1/stat" | command cut -d' ' -f20; }; : > "$STATUS_DIR/sperre-cloud"
echo "$altlauf $(seit "$altlauf") sicherung-cloud.service" > "$ALTE_AUFTRAEGE"
vorher="$(cd "$STATUS_DIR" && sha256sum beschaedigt-cloud pruefung-offen-cloud.daten.x cloud-unbestaetigt vergleich-offen-cloud-cloud)"
soll "alter Upload bereitet noch vor: nicht zugeordnet, kein Löschen" "$(sperren)" "3 gesperrt"; archiv_pruefen --read-data > /dev/null; soll "  nicht geprüft, und der Grund steht da" "$? $(grep -c 'vor dem letzten Update' <<< "$PRUEF_GRUND")" "2 1"
soll "  seine Merkdateien bleiben unverändert, wo er sie sucht" "$(cd "$STATUS_DIR" && sha256sum beschaedigt-cloud pruefung-offen-cloud.daten.x cloud-unbestaetigt vergleich-offen-cloud-cloud)" "$vorher"
# Dasselbe Archiv ist auch als Platte eingetragen. Dort weiß niemand etwas von den Vermerken der Cloud
platte() { CLOUD_ARCHIV="$T/eins"; RESTIC_REPOSITORY="$T/eins-anders"; EXTERN_NAME=platte; EXTERNE=("platte|aa-1|home"); }
platte; soll "  dasselbe Archiv als Platte: erkannt, aber kein Löschen" "$(sperren)" "0 gesperrt"; soll "  und die Vermerke der Cloud bleiben liegen" "$(merk)" 4
echo spaet >> "$STATUS_DIR/cloud-unbestaetigt"; kill "$altlauf"; wait "$altlauf" 2>/dev/null
soll "  Upload fertig, Cloud aber noch nicht wieder dran: weiter kein Löschen, mit Grund" "$(sperren) $( HINWEISE=(); archiv_erkennen; loeschen_erlaubt > /dev/null; grep -c 'Cloud.*noch etwas offen' <<< "${HINWEISE[*]}" )" "0 gesperrt 1"
CLOUD_ARCHIV=""; soll "  ist die Cloud nicht mehr eingetragen, hält sie nichts auf" "$(sperren)" "0 frei"
EXTERNE=(); wege eins; soll "  die Cloud ist dran: alles zieht um, auch was er noch schrieb" "$(sperren) $(xargs < "$A/unbestaetigt") $(merk)" "0 gesperrt cloud-unbestaetigt spaet 4"
platte; soll "  das gilt jetzt auch für die Platte" "$(sperren)" "0 gesperrt"
rm -f "${A:?}/beschaedigt" "${A:?}/unbestaetigt" "${A:?}"/pruefung-offen* "${A:?}"/vergleich-offen*; soll "  ist alles erledigt, darf sie wieder löschen" "$(sperren)" "0 frei"; EXTERNE=(); wege eins
echo "$$ 1 sicherung-cloud.service" > "$ALTE_AUFTRAEGE"; soll "  dieselbe Prozessnummer, aber ein anderer Prozess: zählt nicht" "$(sperren)" "0 frei"
echo "$$ $(seit $$) sicherung-taeglich.service" > "$ALTE_AUFTRAEGE"; soll "ein anderer alter Auftrag läuft: die Cloud wird erkannt, aber nichts gelöscht" "$(sperren)" "0 gesperrt"
echo "1 1 x" > "$ALTE_AUFTRAEGE"; soll "  nicht zu lesen: gilt als läuft noch" "$( cat() { if [ "$1" = "$ALTE_AUFTRAEGE" ]; then echo "1 1 x"; return 1; fi; command cat "$@"; }; sperren )" "3 gesperrt"
rm -f "${ALTE_AUFTRAEGE:?}"; alte; echo spaet >> "$STATUS_DIR/cloud-unbestaetigt"; sperren > /dev/null
# Eine der beiden Dateien ist beim Zusammenführen nicht oder nur halb zu lesen
for welche in "$A/unbestaetigt" "$STATUS_DIR/cloud-unbestaetigt"; do for wieviel in nichts halb; do
  printf 'a1\na2\n' > "$A/unbestaetigt"; printf 'b1\nb2\n' > "$STATUS_DIR/cloud-unbestaetigt"
  e="$( cat() { if [ "$*" = "$welche" ]; then [ "$wieviel" = nichts ] || command head -n 1 "$1"; return 1; fi; command cat "$@"; }; sperren )"
  soll "Lesefehler beim Zusammenführen ($wieviel, ${welche##*/}): nichts verloren" "$e $(xargs < "$A/unbestaetigt") $(xargs < "$STATUS_DIR/cloud-unbestaetigt")" "2 gesperrt a1 a2 b1 b2"
done; done; soll "  danach lesbar: beides da" "$(sperren) $(xargs < "$A/unbestaetigt")" "0 gesperrt a1 a2 b1 b2"
# Dasselbe beim täglichen Gebrauch: Was sich nicht lesen lässt, bleibt, und es wird nichts gelöscht
archiv_erkennen; ( cat() { if [ "$1" = "$A/unbestaetigt" ]; then command head -n 1 "$1"; return 1; fi; command cat "$@"; }; HINWEISE=(); MERKEN_KAPUTT=""; merk_allein merk_dazu "$A/unbestaetigt" neu; a=$?; merk_allein merk_weg "$A/unbestaetigt" a1; b=$?; bestaetigen > /dev/null; echo "$a $b ${MERKEN_KAPUTT:-nein}" > "$T/aus" )
soll "Merkdatei nicht lesbar: weder gekürzt noch ersetzt" "$(cat "$T/aus") $(xargs < "$A/unbestaetigt")" "1 1 1 a1 a2 b1 b2"
# Zwei Wege zum selben Archiv ändern zugleich: Keine Zeile darf fehlen
rm -f "$A/unbestaetigt"; for w in a b c d; do ( for n in {1..25}; do merk_allein merk_dazu "$A/unbestaetigt" "$w$n"; done ) & done; wait
soll "vier Läufe merken sich zugleich je 25 Stände: alle da" "$(sort -u "$A/unbestaetigt" | wc -l)" 100
for w in a b c; do ( for n in {1..25}; do merk_allein merk_weg "$A/unbestaetigt" "$w$n"; done ) & done; ( for n in {1..25}; do merk_allein merk_dazu "$A/unbestaetigt" "e$n"; done ) & wait
soll "  drei erledigen, einer merkt dazu: genau das Übrige bleibt" "$(cut -c1 "$A/unbestaetigt" | sort | uniq -c | xargs)" "25 d 25 e"
echo basis > "$A/vergleich-offen-home"; merk_allein merk_dazu "$A/vergleich-offen-home" neu vorhanden; merk_allein merk_erledigt "$A/vergleich-offen-home" basis; soll "Vergleich fertig, aber inzwischen kam etwas dazu: bleibt offen" "$(xargs < "$A/vergleich-offen-home")" "basis neu"
merk_allein merk_erledigt "$A/vergleich-offen-home" $'basis\nneu'; soll "  sonst erledigt" "$([ -e "$A/vergleich-offen-home" ] || echo weg)" weg
( exec 15< "$STATUS_DIR"; flock 15; HINWEISE=(); MERKEN_KAPUTT=""; MERK_WARTEN=1; merk_allein merk_dazu "$A/unbestaetigt" x; echo "$? $MERKEN_KAPUTT $(grep -cx x "$A/unbestaetigt")" > "$T/aus" ); soll "Sperre nicht zu bekommen: nichts geändert, kein Löschen" "$(cat "$T/aus")" "1 1 0"
# Ein neues Archiv an der Stelle des alten, dessen Merkdateien noch keine Kennung haben
rm -rf "${STATUS_DIR:?}"/*; alte; wege zwei; soll "leeres Archiv: fremde alte Merkdateien gelten nicht" "$(sperren)" "0 frei"; archiv_pruefen --read-data > /dev/null; soll "  und seine Prüfung löscht sie nicht" "$? $(merk)" "0 4"; wege eins; soll "  das frühere kommt zurück: gesperrt" "$(sperren) $(ls "$A" | wc -l)" "0 gesperrt 4"
# Zwei offene Vergleiche zu demselben Archiv, unter zwei Namen vorgemerkt: A mit B und C mit D. Beide müssen stattfinden. Ausgewählt wird mit dem echten Programm, echte Stände
wege eins; z=(); for n in 1 2 3 4; do command restic backup -q --host "$RECHNER" --tag home --time "2026-05-0$n 10:00:00" "$Q"; z+=("$(command restic snapshots --json --latest 1 | python3 -c 'import json,sys; print(max(json.load(sys.stdin), key=lambda s: s["time"])["id"])')"); done
# der neueste nach der Uhr ist der vom Anfang dieses Tests, deshalb die vier nach ihrer Zeit heraussuchen
mapfile -t z < <(command restic snapshots --json --tag home | python3 -c 'import json,sys; print(*[s["id"] for s in sorted(json.load(sys.stdin), key=lambda s: s["time"]) if s["time"].startswith("2026-05-0")], sep="\n")')
paare() { ( HINWEISE=(); UNVERGLICHEN=""; MERKEN_KAPUTT=""; restic() { if [ "$1" = diff ]; then echo "${*: -2:1} ${*: -1}" >> "$T/paare"; fi; command restic "$@"; }; vergleiche_nachholen > /dev/null ); sort "$T/paare" 2>/dev/null; rm -f "$T/paare"; }
soll_paare="$(printf '%s\n' "${z[0]} ${z[1]}" "${z[2]} ${z[3]}" | sort)"
for reihe in "links rechts" "rechts links"; do
  rm -rf "${STATUS_DIR:?}"/*; printf '%s\n' "${z[@]:0:2}" > "$STATUS_DIR/vergleich-offen-extern-links-home"; printf '%s\n' "${z[@]:2:2}" > "$STATUS_DIR/vergleich-offen-extern-rechts-home"
  for n in $reihe; do wege eins "$n"; ( mv() { return 1; }; archiv_erkennen ); a="$?$(find "$STATUS_DIR" -name 'vergleich-offen*' | wc -l)"; archiv_erkennen; done
  soll "zwei offene Vergleiche ($reihe): Umzug gestört, nichts verloren" "$a $(find "$A" -name 'vergleich-offen*' | wc -l)" "22 2"; soll "  beide finden statt, jeder mit seinem Stand" "$(paare)" "$soll_paare"; soll "  danach ist nichts mehr offen" "$(find "$A" -name 'vergleich-offen*' | wc -l)" 0
done
# Beides zugleich: Das Archiv ist auch als Platte eingetragen, und unter der Cloud liegt inzwischen ein ganz neues. Die alten Vermerke der Cloud können nicht vom neuen sein
rm -rf "${STATUS_DIR:?}"/*; alte; RESTIC_REPOSITORY="$T/drei" command restic init -q; neue() { CLOUD_ARCHIV="$T/drei"; RESTIC_REPOSITORY="$T/drei"; EXTERN_NAME=""; EXTERNE=("platte|aa-1|home" "andere|aa-2|home"); }
anders() { neue; RESTIC_REPOSITORY="$T/$1"; EXTERN_NAME="$2"; }
platte; for n in 1 2; do command restic backup -q --host "$RECHNER" --tag nur --time "2026-06-0$n 10:00:00" "$Q"; done; soll "zwei Wege und die Cloud ersetzt: vorher gesperrt" "$(sperren)" "0 gesperrt"
neue; soll "  das neue, leere Archiv ist frei" "$(sperren neu)" "0 frei"
anders eins-anders platte; soll "  Übernahme gestört: nicht erkannt" "$( cp() { return 1; }; sperren )" "2 gesperrt"; soll "  das alte bleibt gesperrt, auch beim zweiten Mal" "$(sperren) $(sperren)" "0 gesperrt 0 gesperrt"
raeume() { ( HINWEISE=(); MERKEN_KAPUTT=""; UNVERGLICHEN=""; FEHLER=(); ZWISCHEN_FERTIG=(); archiv_erkennen; if [ -n "${1:-}" ]; then archiv_pruefen --read-data; bestaetigen; fi; aufraeumen x --keep-last 1 ) > /dev/null 2>&1; zahl --tag nur; }
soll "  kein Stand wird gelöscht" "$(raeume)" 2; RESTIC_REPOSITORY="$T/vier" command restic init -q; RESTIC_REPOSITORY="$T/vier" command restic backup -q --host "$RECHNER" --tag nur "$Q"; anders vier andere; soll "  ein drittes, schon älteres Archiv ebenso" "$(sperren)" "0 gesperrt"; soll "  die Vorlagen liegen noch da" "$(find "$STATUS_DIR" -maxdepth 1 -name '*cloud*' ! -name 'archiv-*' -size +0 | wc -l)" 4
neue; soll "  das neue bleibt frei" "$(sperren)" "0 frei"
anders eins-anders platte; soll "  ganze Prüfung in Ordnung und Vergleich nachgeholt: löst sich von selbst" "$(raeume ja) $(sperren)" "1 0 frei"
CLOUD_ARCHIV="$T/eins"; RESTIC_REPOSITORY="$T/eins"; EXTERN_NAME=""; soll "  liegt das alte wieder unter der Cloud, gelten die Vermerke dort" "$(sperren)" "0 gesperrt"; EXTERNE=(); rm -f "${A:?}/beschaedigt" "${A:?}/unbestaetigt" "${A:?}"/pruefung-offen* "${A:?}"/vergleich-offen*
# Umgekehrt: Unter der Platte liegt ein neues Archiv, und die Cloud übernimmt deren Vermerke, auch die Vergleiche mehrerer Quellen. Auch dort muss sich alles erledigen lassen
rm -rf "${STATUS_DIR:?}"/* "${T:?}/drei"; RESTIC_REPOSITORY="$T/drei" command restic init -q; QUELLEN=("home|$Q||50|auto"); cloud_() { CLOUD_ARCHIV="$T/eins"; RESTIC_REPOSITORY="$T/eins"; EXTERN_NAME=""; EXTERNE=("platte|aa-1|home bilder"); }
for n in home bilder; do command restic -r "$T/eins" snapshots --json --tag nur | python3 -c 'import json,sys; print(json.load(sys.stdin)[0]["id"])' > "$STATUS_DIR/vergleich-offen-extern-platte-$n"; done; echo gestern > "$STATUS_DIR/beschaedigt-extern-platte"
cloud_; RESTIC_REPOSITORY="$T/drei"; EXTERN_NAME=platte; soll "Platte ersetzt: das neue Archiv ist frei" "$(sperren neu)" "0 frei"; cloud_; soll "  die Cloud übernimmt beide Vergleiche und den Schaden" "$(sperren) $(find "$A" -name 'vergleich-offen*' | wc -l)" "0 gesperrt 2"
pruefe_cloud() { ( HINWEISE=(); MERKEN_KAPUTT=""; UNVERGLICHEN=""; FEHLER=(); archiv_erkennen; archiv_pruefen --read-data; if [ "${1:-}" = ja ]; then weitere_vergleiche 50; fi ) > /dev/null 2>&1; sperren; }
soll "  nur geprüft: die Vergleiche halten noch auf" "$(pruefe_cloud)" "0 gesperrt"; soll "  ein gestörter Vergleich bleibt offen" "$( restic() { [ "$1" != snapshots ] || return 1; command restic "$@"; }; pruefe_cloud ja )" "0 gesperrt"
soll "  verglichen: frei, nichts übrig" "$(pruefe_cloud ja) $(find "$A" -name 'vergleich-offen*' | wc -l)" "0 frei 0"; QUELLEN=(); EXTERNE=()
# Lässt sich nichts zuordnen, hebt auch eine gelungene Prüfung nichts auf
rm -rf "${STATUS_DIR:?}"/*; alte; ( mv() { return 1; }; archiv_pruefen --read-data; echo "$?" > "$T/aus" ) > /dev/null; soll "Zuordnung scheitert: nicht geprüft, nichts aufgehoben" "$(cat "$T/aus") $(merk) $(grep -c gestern "$STATUS_DIR/beschaedigt-cloud")" "2 4 1"
# Bricht es an irgendeiner Stelle ab oder ist die Platte voll, geht trotzdem keine Sperre verloren, auch nicht durch eine gelungene Prüfung danach. Hier zählen nur die Dateien
for w in eins zwei; do command restic -r "$T/$w" cat config --no-lock > "$T/kennung-$w" 2> /dev/null; done
restic() { case "$1" in cat) cat "$T/kennung-${RESTIC_REPOSITORY##*/}" ;; list) if [ "${RESTIC_REPOSITORY##*/}" = eins ]; then echo x; fi ;; esac; }
rm -rf "${STATUS_DIR:?}"/*; alte; rm -rf "$T/vor"; cp -a "$STATUS_DIR" "$T/vor"; schlecht=""; stellen=0
for art in aus voll; do for zuerst in eins zwei; do for n in {1..14}; do
  rm -rf "$STATUS_DIR"; cp -a "$T/vor" "$STATUS_DIR"; echo 0 > "$T/zaehler"
  ( stelle() { local z; z=$(($(< "$T/zaehler") + 1)); echo "$z" > "$T/zaehler"; if [ "$z" -lt "$n" ]; then return 0; elif [ "$art" = aus ]; then kill -KILL "$BASHPID"; else return 1; fi; }
    for f in mv mkdir mktemp sync; do eval "$f() { stelle && command $f \"\$@\"; }"; done; wege "$zuerst"; HINWEISE=(); MERKEN_KAPUTT=""; archiv_erkennen > /dev/null
    if [ "$zuerst" = eins ] && loeschen_erlaubt > /dev/null; then echo "$art $n: zu früh frei" > "$T/zufrueh"; fi ) 2> /dev/null &
  wait "$!" 2> /dev/null
  stellen=$((stellen + 1)); [ ! -e "$T/zufrueh" ] || { schlecht+=" $(cat "$T/zufrueh")"; rm "$T/zufrueh"; }
  ( wege zwei; archiv_pruefen --read-data ) > /dev/null 2>&1; wege eins; [ "$(sperren) $(find "$A" -type f -not -name ".*" | wc -l)" = "0 gesperrt 4" ] || schlecht+=" $art $zuerst $n: $(sperren) $(merk)"
done; done; done; soll "Umzug bricht an $stellen Stellen ab: keine Sperre verloren" "$schlecht" ""
elif [ "$1" = vorab ]; then
# Vor der externen Platte: Was intern nicht verglichen wurde, muss extern verglichen werden
I_NAME=intern; I_QUELLEN="home D"; INNEN="$T/innen"; TMP="$T"; ANZEIGE="$T"; LAUFZEIT="$T"; ARCHIV_NAME=archiv; EXTERN_ORT="$T/extern"
brauche() { :; }; innen_pruefen() { :; }; nur_einmal() { :; }; vorbereiten() { :; }; koeder_pruefen() { :; }; sonderfaelle() { :; }
archiv_bereit() { :; }; abschluss() { :; }; quelle_lesen() { Q_GRENZE=50; }; df() { echo 1 1; }
extern_waehlen() { EXTERN_NAME=klein; EXTERN_QUELLEN="home D"; BEHALTEN_EXTERN=(--keep-daily unlimited); }
quelle_sichern() { local vorher f="$FALL"; if [ "$1" = D ]; then FALL=gut; fi; vorher="$(letzter_stand "$1")"; sichern "$1" "$Q"; FALL="$f"
  [[ " $SCHON_GEPRUEFT " == *" $1 "* ]] || vergleichen "$1" "$vorher"; }
nach_innen() { local q; for q in $I_QUELLEN; do quelle_sichern "$q"; done; }
alarme() { if [ -e "$T/alarme" ]; then wc -l < "$T/alarme"; else echo 0; fi; }
viele() { mkdir -p "$Q/viele"; local i; for i in {1..80}; do echo "$i" > "$Q/viele/$i"; done; }
mkdir "$EXTERN_ORT"; viele; neu extern/archiv; for q in home D; do sichern "$q" "$Q"; done; neu innen; for q in home D; do sichern "$q" "$Q"; done
echo "home D" > "$T/vorab"; rm -r "$Q/viele"; FALL=kaputt; SCHON_GEPRUEFT=""
( lauf_vorab ) || true; soll "intern scheitert home: nur D gilt als verglichen" "$(cat "$T/vorab") $(alarme)" "D 1"
FALL=gut; FEHLER=(); ( lauf_extern klein >/dev/null ); soll "dann vergleicht die externe Platte home selbst" "$(alarme)" 2
rm "$T/alarme"; viele; ( FEHLER=(); lauf_vorab; lauf_extern klein >/dev/null ); rm -r "$Q/viele"; rm -f "$T/alarme"
( FEHLER=(); lauf_vorab; FEHLER=(); lauf_extern klein >/dev/null ); soll "nach gutem Vergleich kein doppelter Alarm" "$(alarme)" 2
# Prüfung der externen Platte: Nur wenn sie besteht, wird aufgeräumt
for i in 0 1 2; do ( aufraeumen() { echo ja > "$T/auf"; }; archiv_pruefen() { return "$i"; }; rm -f "$T/auf"; FEHLER=(); lauf_extern klein >/dev/null; [ -e "$T/auf" ] || echo nein > "$T/auf" ); a+="$(cat "$T/auf") "; done
soll "aufgeräumt nur nach bestandener Prüfung" "$a" "ja nein nein "
innen_pruefen() { abbruch weg; }; ( lauf_vorab >/dev/null ) || true
soll "Abbruch gleich am Anfang: alter Vermerk gilt nicht mehr" "$([ -e "$T/vorab" ] && echo da || echo weg)" weg

elif [ "$1" = rechner ]; then
neu geteilt; sichern cloud "$Q"; a="$(letzter_stand cloud)"; RECHNER=zwei; sichern cloud "$Q"; RECHNER=eins
soll "eigener Stand geht vor" "$(letzter_stand cloud)" "$a"
RECHNER=neu; soll "Platte: umbenannter Rechner findet seine Stände" "$([ -n "$(letzter_stand cloud)" ] && echo ja)" ja
CLOUD_ARCHIV="$RESTIC_REPOSITORY"; soll "Cloud: fremde Stände zählen nicht" "$(letzter_stand cloud)" ""
RECHNER=eins

elif [ "$1" = wiederherstellen ]; then
# Wiederherstellung: Auswahl der passenden Stände, der echte Abschnitt aus wiederherstellen.sh
# Kennungen: Rechner, Tag, Quelle. Am 1. fehlen die Ausnahmen, am 3. wurde home zweimal gesichert.
stand() { printf '{"id":"%s","time":"%s","hostname":"%s","tags":["%s"]},' "$1" "2026-01-0$2.123456789+01:00" "$3" "$4"; }
liste="[$(stand e1h 1T10:00:00 eins home; stand e1s 1T10:05:00 eins system
  stand e2h 2T10:00:00 eins home; stand e2s 2T10:05:00 eins system; stand e2a 2T10:06:00 eins ausnahmen
  stand z2h 2T10:02:00 zwei home; stand z2s 2T10:07:00 zwei system; stand z2a 2T10:08:00 zwei ausnahmen
  stand e3h 3T10:00:00 eins 'home","unvollstaendig'; stand e4h 3T12:00:00 eins home; stand e4s 3T12:05:00 eins system; stand e4a 3T12:06:00 eins ausnahmen
  stand t5h 4T10:00:00 eins home-teil)"
restic() { echo "${liste%,}]"; }
frage() { echo "$1" >> "$T/fragen"; [ "${ANTWORT:-ja}" = ja ]; }      # in wiederherstellen.sh vom Benutzer
QUELLE=home; waehle() { STAND="$1"; LISTE="$(restic snapshots --json)"; source <(sed -n '/^AUSWAHL=/,/^done      # Stände gewählt/p' "$PAKET/wiederherstellen.sh") >/dev/null; echo "$STAND $SYSTEM_ID $AUSNAHMEN_ID"; }
soll "alter Stand: Systemteil und Ausnahmen von damals" "$(waehle e2)" "e2h e2s e2a"
soll "leer = neuester" "$(waehle "")" "e4h e4s e4a"
alles="$liste"; liste+="$(stand e6h 5T10:00:00 eins 'home","unvollstaendig')"
soll "leer = neuester vollständiger, auch wenn ein unvollständiger neuer ist" "$(waehle "")" "e4h e4s e4a"; liste="$alles"
liste+="$(stand e6h 5T10:00:00 eins 'home","unbestaetigt')"
soll "Cloud: unbestätigter wird nicht gewählt" "$(waehle "")" "e4h e4s e4a"
liste+="$(stand v1 5T10:01:00 eins vollstaendig-e6h)"; soll "bestätigter schon" "$(waehle "" | cut -d' ' -f1)" e6h
liste="[$(stand e6h 5T10:00:00 eins 'home","unbestaetigt'; stand e6s 5T10:02:00 eins system)"
soll "kein vollständiger: nichts von selbst wählen" "$( (waehle "") 2>/dev/null || echo nein)" nein
soll "aber ausdrücklich" "$(waehle e6h)" "e6h e6s "; liste="$alles"
# Auch Systemteil und Ausnahmen: der letzte vollständige, ein unvollständiger nur mit Warnung
text() { STAND="$1"; LISTE="$(restic snapshots --json)"; source <(sed -n '/^AUSWAHL=/,/^done      # Stände gewählt/p' "$PAKET/wiederherstellen.sh"); }
liste+="$(stand e7s 3T12:03:00 eins 'system","unbestaetigt'; stand e7a 3T12:04:00 eins 'ausnahmen","unvollstaendig')"
soll "Systemteil: vollständiger vor neuerem unvollständigen" "$(waehle "")" "e4h e4s e4a"
liste+="$(stand v7 3T12:09:00 eins vollstaendig-e7s)"; soll "bestätigter Systemteil zählt" "$(waehle "")" "e4h e7s e4a"
liste="[$(stand e6h 5T10:00:00 eins home; stand e6s 5T10:02:00 eins 'system","unbestaetigt')"
soll "nur ein unvollständiger Systemteil: mit Warnung" "$(waehle "") $(text "" | grep -c 'Dieser Stand ist unvollständig')" "e6h e6s  1"; liste="$alles"
liste="[$(stand e9h 5T10:00:00 eins home; stand e8h 5T10:00:00 eins home | sed 's/123456789/12/')"
soll "gleiche Sekunde: der spätere" "$(waehle "" | cut -d' ' -f1)" e9h; liste="$alles"
# Nur das Skript, ohne etwas daneben, von Anfang bis Ende mit echtem restic. Programme und Einstellungen prüft tests/vm/distribution-zurueck.sh PROGRAMM allein
( mkdir -p "$T/allein/bin" "$T/heim allein/Dokumente"; cp "$PAKET/wiederherstellen.sh" "$T/allein/"; export HOME="$T/heim allein" RESTIC_REPOSITORY="$T/allein/archiv" RESTIC_PASSWORD=test
  printf '#!/bin/sh\nif [ "$*" = -u ]; then echo 1000; else exec /usr/bin/id "$@"; fi\n' > "$T/allein/bin/id"; chmod +x "$T/allein/bin/id"      # auch als root
  command restic init -q; echo alt > "$HOME/Dokumente/brief"; command restic backup -q --tag home "$HOME"; rm -r "$HOME/Dokumente"
  printf '\nj\n' | PATH="$T/allein/bin:$PATH" DISPLAY="" WAYLAND_DISPLAY="" bash "$T/allein/wiederherstellen.sh" "$RESTIC_REPOSITORY" > "$T/allein/aus" 2>&1; echo "$?" > "$T/allein/rc" )
soll "allein, ohne restwell-sprache: das Home kommt zurück" "$(cat "$T/allein/rc" "$T/heim allein/Dokumente/brief" 2>&1 | paste -sd ' ')" "0 alt"
soll "  gleich am Anfang und unter Offen steht, was wegfällt" "$(grep -c '^Hinweis: .*Ordner von anderen Laufwerken' "$T/allein/aus") $(grep -c 'anderen Laufwerken.*restwell-sprache.*Ganzen Rechner' "$T/heim allein/wiederherstellung-offen.txt")" "1 1"
soll "  und nichts Kaputtes erscheint" "$(grep -c 'No such file\|unbound\|command not found\|Traceback' "$T/allein/aus")" 0
# Kein Systemteil zu bekommen: Die eigenen Dateien kommen trotzdem zurück
nur_home() { ( A="$T/nur"; mkdir -p "$A"; HOME=/heim/ich; MIT_SUDO=""; OFFEN="$T/nur-offen"; STAND=e1h; AUSNAHMEN_ID=""; ZIEL_HOME="$T/hin"; LISTE="[{\"id\":\"e1h\",\"paths\":[\"$2\"]}]"; SYSTEM_ID="$1"; W=""; NEBEN=/neben; RESTIC_REPOSITORY=/archiv; QUELLE=home
  systemd-run() { :; }; python3() { if [[ "$*" == *rechner.py* ]]; then echo "$*" >> "$T/nur-restic"; return "${ERGEBNIS:-0}"; else command python3 "$@"; fi; }
  frage() { return 0; }; titel() { echo "= $*"; }; offen() { echo "$*" >> "$OFFEN"; }; restorecon() { :; }
  restic() { echo "restic $*" >> "$T/nur-restic"; if [[ "$*" == *auszug* ]] && [ -n "$KAPUTT" ]; then return 1; fi; }
  : > "$T/nur-restic"; NOTIERT=1; source <(funktion wiederherstellen.sh fertig); source <(funktion wiederherstellen.sh kennzeichnen); source <(sed -n '/^home_zurueck()/,/^if \[ -e "\$S\/deb.tar"/{/^if \[ -e/d;p}' "$PAKET/wiederherstellen.sh"); echo "lief weiter" ) 2>&1; }
for KAPUTT in "" ja; do
  soll "ohne Systemteil ($KAPUTT): das Home kommt trotzdem" "$(nur_home "${KAPUTT:+e1s}" /heim/ich | grep -c 'deine Dateien schon\|^= Fertig\|lief weiter') $(grep -c -- "restore e1h --target $T/hin --include /heim/ich" "$T/nur-restic")" "2 1"
  soll "  und danach werden die übrigen Ordner angeboten" "$(grep -c -- "/neben/rechner.py frisch /archiv e1h home" "$T/nur-restic")" 1
done
KAPUTT=""
for ERGEBNIS in 0 1 3; do rm -f "$T/nur-offen"; nur_home "" /heim/ich > /dev/null; echo "$ERGEBNIS $(grep -c 'nicht vollständig zurückgeholt' "$T/nur-offen") $(grep -c 'etwas zu beachten' "$T/nur-offen")"; done > "$T/drei" 2>/dev/null; ERGEBNIS=0
soll "übrige Ordner: gelungen, gescheitert und mit Vorbehalt sind dreierlei" "$(paste -sd '|' "$T/drei")" "0 0 0|1 1 0|3 0 1"
soll "Stand von jemand anderem: nichts holen, sondern sagen" "$(nur_home "" /heim/du | grep -c 'demselben Benutzernamen') $(grep -c -- "$T/hin" "$T/nur-restic")" "1 0"
# Weitere Benutzer: Zugriffsrechte und Zusatzangaben kommen mit
unset -f restic; neu leute; mkdir -p "$T/leute/gast" "$T/da"; echo a > "$T/leute/gast/x"; python3 -c 'import os,sys; os.setxattr(sys.argv[1], "user.farbe", b"rot")' "$T/leute/gast/x"; setfacl -m u:1:r "$T/leute/gast/x"
command restic backup -q --tag gast "$T/leute/gast"; LISTE="$(command restic snapshots --json)"; STAND=x
( sudo() { if [ "$1" = -u ]; then shift 3; fi; "$@"; }; frage() { return 0; }; restorecon() { :; }; offen() { echo "OFFEN $*"; }; id() { if [ $# = 2 ] && [ "$2" = gast ]; then echo 1000; else command id "$@"; fi; }
  getent() { echo "gast:x:1000:1000::$T/da:/bin/bash"; }; QUELLE=cloud; STAND="$(python3 -c 'import json,sys; print(json.load(sys.stdin)[0]["id"])' <<< "$LISTE")"
  source <(sed -n '/^benutzer_zurueck()/,/^}/p' "$PAKET/wiederherstellen.sh"); benutzer_zurueck gast gast "$T/leute/gast" 1000 /bin/bash "" ) > "$T/leute-aus" 2>&1
soll "weiterer Benutzer: samt Zugriffsrechten und Zusatzangaben" "$(grep -c OFFEN "$T/leute-aus") $(getfacl -cn "$T/da/x" 2>/dev/null | grep -c '^user:1:r') $(python3 -c 'import os,sys; print(os.getxattr(sys.argv[1], "user.farbe").decode())' "$T/da/x")" "0 1 rot"
restic() { echo "${liste%,}]"; }
# Jeder Durchlauf hat seinen eigenen Arbeitsordner
ordner() { ARBEIT="$T/arbeit"; source <(sed -n '/^A="\${ARBEIT/,/^A="\$(mktemp/p' "$PAKET/wiederherstellen.sh") >/dev/null; echo "$A"; }
eins="$(ordner)"; mkdir "$eins/deb"; touch "$eins/deb/alt.deb"; zwei="$(ordner)"
soll "zweiter Durchlauf sieht nichts vom ersten" "$(ls "$zwei") $(ls "$eins/deb")" " alt.deb"
# Auch das alte /etc: Ein Dienst aus dem ersten Versuch darf beim zweiten nicht wieder auftauchen
sudo() { "$@"; }; offen() { echo "offen: $1"; }; W="$T/w"; S="$T/s"; mkdir -p "$W/root" "$S" "$T/e1/etc/systemd/system" "$T/e2/etc/systemd/system"; : > "$T/e1/etc/systemd/system/alt.service"; : > "$T/e2/etc/systemd/system/neu.service"
altes_etc() { tar cf "$S/dateien.tar" -C "$1" etc; source <(sed -n '/^  T="\$(sudo mktemp/,/^  sudo tar xpf .*--strip-components=1 etc/p' "$PAKET/wiederherstellen.sh"); ls "$T/systemd/system"; }
soll "altes /etc: jeder Versuch für sich" "$( (altes_etc "$T/e1") | tail -n 1) $( (altes_etc "$T/e2") | tail -n +2 | paste -sd ' ')" "alt.service neu.service"
# Was gehört zusammen? lauf_ setzt die Kennung des Laufs, die restic bei den Ausschlüssen mitspeichert
einzeln="$liste"; stand_() { stand "$1" "$2" eins "$3"; }; lauf_() { stand_ "$2" "$3" "$4" | sed "s#\"tags\"#\"excludes\":[\"*.tmp\",\"/restwell-lauf-$1\"],\"tags\"#"; }
wahl() { rm -f "$T/fragen"; waehle "$1"; }; gefragt() { cat "$T/fragen" 2>/dev/null | wc -l; }
liste="[$(lauf_ A h1 1T10:00:00 home; lauf_ A s1 1T10:05:00 system; lauf_ A a1 1T10:06:00 ausnahmen; lauf_ B s8 8T10:05:00 system; lauf_ B a8 8T10:06:00 ausnahmen; lauf_ C h9 9T10:00:00 home)"
soll "derselbe Lauf, ohne Frage" "$(wahl h1) $(gefragt) $(text h1 | grep -c "ACHTUNG: Er stammt")" "h1 s1 a1 0 0"
liste="[$(lauf_ A s1 1T10:05:00 system; lauf_ B h2 2T10:00:00 home; lauf_ C s2 2T16:00:00 system; lauf_ C a2 2T16:01:00 ausnahmen)"
soll "anderer Lauf 6 Stunden später: nie von selbst, der davor mit Warnung" "$(ANTWORT=nein; wahl h2) $(gefragt) $(text h2 | grep -c 'ACHTUNG: Er stammt von vor')" "h2 s1  1 1"
soll "  die Frage nennt den neueren" "$(text h2 | grep -c 'Ausnahmen: Hier gibt es nur einen neueren')" 1; soll "  nur auf ausdrücklichen Wunsch" "$(wahl h2)" "h2 s1 a2"
liste="[$(lauf_ A h1 1T10:00:00 home; lauf_ A s1 1T10:05:00 'system","unvollstaendig'; stand_ s0 1T09:00:00 system)"
soll "unvollständig im selben Lauf: gefragt" "$(wahl h1) $(gefragt) / $(ANTWORT=nein; wahl h1)" "h1 s0  1 / h1 s1 "
# Ältere Stände ohne Kennung: Beim Systemteil zählt, wann er eingesammelt wurde, sonst wird gefragt
liste="[$(stand_ s1 1T10:00:00 system; stand_ h2 2T10:00:00 home; stand_ s2 2T16:00:00 system)"; ALLES="$(declare -f restic)"
restic() { if [ "$1" = ls ]; then printf '{"type":"dir","path":"/x"}\n{"type":"file","path":"/x/stand","mtime":"%s"}\n' "$GESAMMELT"; else echo "${liste%,}]"; fi; }
GESAMMELT=2026-01-02T09:45:00.123456+01:00; soll "ohne Kennung, eingesammelt vor dem Home: ohne Frage" "$(ANTWORT=nein; wahl h2) $(gefragt)" "h2 s2  0"
GESAMMELT=2026-01-02T15:45:00+01:00; soll "eingesammelt nach dem Home: gefragt, bei Nein der davor" "$(ANTWORT=nein; wahl h2) $(gefragt) / $(wahl h2)" "h2 s1  1 / h2 s2 "
GESAMMELT=2025-12-28T09:45:00+01:00; soll "Stand ist frisch, der Inhalt Tage alt: Warnung mit Datum" "$(text h2 | grep -c 'darin am 28.12.2025\|deutlich älter als das gewählte Home')" 2
alt_="$liste"; liste="[$(lauf_ A h2 2T10:00:00 home; lauf_ A s2 2T10:05:00 system)"
soll "derselbe Lauf, aber der Inhalt ist Tage alt: auch Warnung" "$(wahl h2) $(gefragt) $(text h2 | grep -c 'darin am 28.12.2025\|deutlich älter als das gewählte Home')" "h2 s2  0 2"
GESAMMELT=2026-01-02T03:45:00+01:00; soll "von derselben Nacht: nur das Datum" "$(text h2 | grep -c 'darin am 02.01.2026') $(text h2 | grep -c ACHTUNG)" "1 0"
GESAMMELT=kaputt; soll "Zeitpunkt unbekannt: Das wird gesagt" "$(text h2 | grep -c 'ließ sich nicht feststellen')" 1
# Cloud unterbrochen und fortgesetzt: Der angefangene Stand gehört nicht zum Systemteil aus der Fortsetzung
liste="[$(lauf_ A w1 1T10:00:00 home; lauf_ B w2 2T10:00:00 home; lauf_ B s2 2T10:05:00 system)"
soll "unterbrochen und fortgesetzt: jeder Stand nur mit seinem Lauf" "$(ANTWORT=nein; wahl w1) $(gefragt) / $(ANTWORT=nein; wahl w2) $(gefragt)" "w1   1 / w2 s2  0"; liste="$alt_"
GESAMMELT=kaputt; soll "Zeitpunkt nicht lesbar: fragen" "$(wahl h2) $(gefragt)" "h2 s2  1"; eval "$ALLES"
liste="$einzeln"
soll "Stand des anderen Rechners" "$(waehle z2)" "z2h z2s z2a"
soll "Lauf ohne eigenen Systemteil: der letzte davor" "$(waehle e3)" "e3h e2s e2a"
soll "Ausnahmen gab es damals noch nicht: die ersten danach" "$(waehle e1)" "e1h e1s e2a"
soll "Zwischenstand nur auf ausdrücklichen Wunsch" "$(waehle t5)" "t5h e4s e4a"
soll "mehrdeutige Kennung wird abgelehnt" "$( (waehle e) 2>/dev/null || echo nein)" nein
soll "unbekannte Kennung wird abgelehnt" "$( (waehle zzzz) 2>/dev/null || echo nein)" nein

elif [ "$1" = zwischenspeicher ]; then
# Der jüngste Stand ist beschädigt. restic hat ihn aber noch im Zwischenspeicher und nennt ihn ohne Fehler. Aufgeräumt werden darf dann nichts, sonst ginge der lesbare und der kaputte bliebe
neu heil; for n in "01 10" "02 10" "02 12"; do echo "$n" > "$Q/a"; command restic backup -q --host "$RECHNER" --tag home --time "2026-06-$n:00:00" "$Q"; done; rm "$Q/b"
namen() { find "$RESTIC_REPOSITORY/snapshots" -type f -printf '%f\n' | sort | paste -sd ' '; }; loeschen_erlaubt() { return 0; }; vergleiche_nachholen() { :; }
mapfile -t z < <(command restic snapshots --json | python3 -c 'import json,sys; print(*[s["id"] for s in sorted(json.load(sys.stdin), key=lambda s: s["time"])], sep="\n")')
gesund="$RESTIC_REPOSITORY"; cp -r "$gesund" "$T/probe1"; RESTIC_REPOSITORY="$T/probe1"; aufraeumen x --keep-daily 7; soll "gesund: der mittlere Stand wird aufgeräumt" "$(namen | grep -c "${z[1]}") $(zahl)" "0 2"
for art in kaputt leer; do
  cp -r "$gesund" "$T/$art"; RESTIC_REPOSITORY="$T/$art"; RESTIC_CACHE_DIR="$T/cache-$art"; command restic snapshots > /dev/null; f="$T/$art/snapshots/${z[2]}"; chmod u+w "$f"; if [ "$art" = leer ]; then : > "$f"; else echo kaputt > "$f"; fi
  soll "jüngster $art: restic merkt es mit Zwischenspeicher nicht" "$(command restic snapshots --json 2>&1 | grep -c Ignoring) $(zahl)" "0 3"; vorher="$(namen)"; HINWEISE=(); rm -f "$T/aufgeraeumt-x"
  aufraeumen x --keep-daily 7; soll "  nichts aufgeräumt, und es wird gesagt" "$([ "$(namen)" = "$vorher" ] && echo alle) $(grep -c 'nicht vollständig lesbar' <<< "${HINWEISE[*]}")" "alle 1"
  soll "  der mittlere lässt sich noch zurückholen" "$(RESTIC_CACHE_DIR="$T/frisch-$art" command restic dump "${z[1]}" "$Q/a")" "02 10"
  UNVOLL=""; command restic backup -q --host "$RECHNER" --tag home-teil "$Q" > /dev/null; vorher="$(namen)"; zwischenstaende_weg home; soll "  auch Zwischenstände bleiben" "$([ "$(namen)" = "$vorher" ] && echo alle)" alle
done
# Genau eine der Abfragen nacheinander ist lückenhaft oder scheitert, danach geht alles wieder. Ab da darf nichts mehr gelöscht werden, auf der Platte wie in der Cloud
RESTIC_CACHE_DIR="$T/cache"; cloud_ablauf() { zwischenstaende_weg cloud; cloud_aufbewahren; }; platte_ablauf() { aufraeumen x --keep-daily 7; }; source <(funktion dienst.sh loeschen_erlaubt); alter_auftrag() { return 1; }; fremde_vermerke() { return 1; }; pruefung_offen() { return 1; }
ablauf() {   # ablauf ZIEL NUMMER ART: die wievielte Abfrage gestört ist, 0 = keine. Nennt die Löschbefehle davor und danach und die Hinweise
  ( n=0; HINWEISE=(); FEHLER=(); UNVOLL=""; LISTE_LUECKE=""; ZWISCHEN_FERTIG=(home); CLOUD_BEHALTEN=(--keep-daily 7); ARCHIV_ORT="$T/ort"; mkdir -p "$ARCHIV_ORT"; rm -f "$T/folge"; touch -d '90 days ago' "$T/aufgeraeumt-x" "$T/aufgeraeumt-cloud"
  rm -rf "$T/lauf"; cp -r "$gesund" "$T/lauf"; RESTIC_REPOSITORY="$T/lauf"; ARCHIV_FUER="$T/lauf"; for z in home cloud; do command restic backup -q --host "$RECHNER" --tag "$z-teil" "$Q" > /dev/null; done
  if [ "$1" = cloud ]; then CLOUD_ARCHIV="$T/lauf"; fi
  restic() { case "$1" in snapshots) echo s >> "$T/folge"; if [ "$(grep -c s "$T/folge")" = "$stoer" ]; then echo X >> "$T/folge"; if [ "$art" = luecke ]; then echo 'Ignoring "abc": kaputt' >&2; command restic "$@"; return 0; fi; return 1; fi ;;
    forget) if [[ "$*" == *--prune* ]]; then echo p >> "$T/folge"; else echo f >> "$T/folge"; fi ;; esac; command restic "$@"; }
  stoer="$2"; art="${3:-}"; "$1_ablauf" > /dev/null 2>&1; folge="$(tr -d '\n' < "$T/folge")"; nach=""; if [[ "$folge" == *X* ]]; then nach="${folge#*X}"; fi; echo "$folge $(tr -cd 'fp' <<< "$nach" | wc -c) $(grep -c 'nicht vollständig lesbar' <<< "${HINWEISE[*]}")" ); }
for ziel in platte cloud; do
  ohne="$(ablauf "$ziel" 0)"; soll "$ziel ohne Störung: es wird gelöscht, auch endgültig" "$([[ "${ohne%% *}" == *f*p* ]] && echo ja) ${ohne#* }" "ja 0 0"; wie_oft="$(tr -cd s <<< "${ohne%% *}" | wc -c)"
  for ((k = 1; k <= wie_oft; k++)); do for art in luecke weg; do aus="$(ablauf "$ziel" "$k" "$art")"; soll "  Abfrage $k von $wie_oft gestört ($art): danach kein Löschen, mit Hinweis" "$([[ "$aus" == *X* ]] && echo gestört) ${aus#* }" "gestört 0 1"; done; done
  soll "  der nächste Lauf räumt wieder auf" "$(ablauf "$ziel" 0)" "$ohne"
done
elif [ "$1" = systemteil ]; then
# Systemteil: Solange eine Sicherung liest, wird nichts ausgetauscht
source <(sed -n '/^austausch_offen()/,/^}/p;/^docker_stand()/p' "$PAKET/sammeln.sh"); W="$T/wurzel"
HIER="$PAKET"; A="$T/sys"; ZIEL="$A/fertig"; mkdir -p "$ZIEL" "$A/lauf/listen" "$A/lauf/deb"
tausch() { ( L="$T/sys/lauf/listen"; P="$T/sys/lauf/deb"; T="$A/lauf"; echo "$1" > "$L/x"; echo "$1" > "$T/dateien.tar"
  SPERRE_WARTEN=1; source <(sed -n '/^# Erst alles fertigstellen/,/^exec 7>&-/p' "$PAKET/sammeln.sh") ) >/dev/null; }
tausch eins; soll "erster Systemteil liegt bereit" "$(cat "$ZIEL/dateien.tar") $(tar xOf "$ZIEL/listen.tar" ./x)" "eins eins"
exec 6< "$A/sperre"; flock -s 6; tausch zwei; soll "während des Lesens bleibt alles beim alten, und das ist kein Erfolg" "$? $(cat "$ZIEL/dateien.tar") $(tar xOf "$ZIEL/listen.tar" ./x)" "1 eins eins"
exec 6<&-; rm -f "$ZIEL/docker-stand"; echo alt > "$ZIEL/docker-volumes.tar"; echo 2026-12-01 > "$ZIEL/stand"; tausch zwei; tausch zwei
soll "übernommene Docker-Daten behalten ihren Zeitpunkt, auch beim zweiten Mal" "$(cat "$ZIEL/docker-volumes.tar" "$ZIEL/docker-stand" | paste -sd ' ')" "alt 2026-12-01?"
DOCKER_AUS=1; tausch zwei; soll "Docker abgewählt: nicht mehr in der neuen Sammlung" "$(find "$ZIEL" -name "docker*" | wc -l)" 0; unset DOCKER_AUS
soll "danach wird alles getauscht" "$(cat "$ZIEL/dateien.tar") $(tar xOf "$ZIEL/listen.tar" ./x)" "zwei zwei"
# Der Rechner geht nach jedem einzelnen Befehl aus, mit und ohne Tausch in einem Schritt: Es gilt immer ganz das Alte oder ganz das Neue, mit eigenem Vermerk
mkdir -p "$W/etc/sicherung-ablage"
teil() { sed -n '/^# Erst alles fertigstellen/,/^rm -rf "${NEU:?}" "/p' "$PAKET/sammeln.sh"; }
gemischt=0; laeufe=0
for ohne in "" ja; do for k in {1..200}; do
  A="$T/s$ohne$k"; ZIEL="$A/fertig"; mkdir -p "$ZIEL" "$A/lauf/listen" "$A/lauf/deb"; rm -f "$W/etc/sicherung-ablage/reparatur"
  if [ "$k" = 1 ]; then teil > "$T/teil.sh"; fi
  lauf() { ( L="$A/lauf/listen"; P="$A/lauf/deb"; T="$A/lauf"; echo "$1" > "$L/x"; echo "$1" > "$T/dateien.tar"; echo "$1" > "$T/docker-volumes.tar"; echo "$1" > "$T/docker-stand"; HALB=""
    if [ -n "$ohne" ]; then python3() { return 3; }; fi
    # Auch ein einzelnes mv oder cp mit mehreren Dateien kann mittendrin enden
    einzeln() { local was="$1" opt=() z; shift; while [[ "$1" == -* ]]; do opt+=("$1"); shift; done; for z in "${@:1:$#-1}"; do command "$was" "${opt[@]}" "$z" "${*: -1}" || return; done; }
    mv() { einzeln mv "$@"; }; cp() { einzeln cp "$@"; }
    n=0; stopp="$2"; if [ -n "$2" ]; then set -T; trap 'n=$((n + 1)); if [ "$n" -gt "$stopp" ]; then trap - DEBUG; exit 9; fi' DEBUG; fi
    source "$OLDTEIL" ) >/dev/null 2>&1; }
  OLDTEIL="$T/teil.sh"; lauf eins ""; echo 1 > "$W/etc/sicherung-ablage/reparatur"; lauf zwei "$k"; rc=$?
  if [ ! -e "$ZIEL" ] && [ -d "$A/alt" ]; then mv -T "$A/alt" "$ZIEL"; fi      # wie am Anfang von sammeln.sh
  ist="$(cat "$ZIEL/dateien.tar" "$ZIEL/docker-volumes.tar" "$ZIEL/docker-stand" 2>&1 | tr '\n' ' ')$(tar xOf "$ZIEL/listen.tar" ./x) $([ -e "$ZIEL/unvollstaendig" ] && echo halb) $([ -s "$ZIEL/stand" ] && echo stand)"
  case "$ist" in "eins eins eins eins  stand"|"zwei zwei zwei zwei halb stand") ;; *) gemischt=$((gemischt + 1)); echo "Stelle $k: $ist" ;; esac
  laeufe=$((laeufe + 1)); if [ "$rc" = 0 ]; then break; fi
done; [ "$rc" = 0 ] || { echo "FEHLER: kam nie bis zum Ende"; exit 1; }; soll "am Ende gilt das Neue, unvollständig, weil eine Reparatur offen ist" "$ist" "zwei zwei zwei zwei halb stand"; done
soll "nach jedem Befehl abgebrochen ($([ "$laeufe" -gt 40 ] && echo über 40) Stellen): nie gemischt" "$gemischt" 0
# Wird gerade eingesammelt, bleibt der Systemteil aus, auch in der Cloud, und das steht dabei
SYSTEMTEIL="$T/wird"; SYSTEMSPERRE="$T/wird-sperre"; mkdir "$SYSTEMTEIL"; date > "$SYSTEMTEIL/stand"; : > "$SYSTEMSPERRE"; cloud_sichern() { echo "$*" >> "$T/gerufen"; }
exec 6< "$SYSTEMSPERRE"; flock -x 6; HINWEISE=(); UNVOLL=""; SPERRE_WARTEN=1; systemteil cloud_sichern; soll "Cloud: gesperrter Systemteil bleibt aus und wird genannt" "$(cat "$T/gerufen" 2>/dev/null) ${#HINWEISE[@]}$UNVOLL" " 1 system "
exec 6<&-; systemteil cloud_sichern; soll "danach wieder dabei" "$(cat "$T/gerufen")" "system --ignore-ctime $SYSTEMTEIL"
soll "auch der Cloudlauf geht diesen Weg" "$(sed -n '/^lauf_cloud()/,/^}/p' dienst.sh | grep -c 'systemteil cloud_sichern') $(sed -n '/^lauf_cloud()/,/^}/p' dienst.sh | grep -c 'cloud_sichern system')" "1 0"
# Beim Einsammeln war eine Reparatur offen, beim Sichern nicht mehr: trotzdem unvollständig. Danach neu eingesammelt: vollständig
rm -f "$W/etc/sicherung-ablage/reparatur"; neu st; KONF_DIR="$T"; TMP="$T"; ZIELNAME=platte; SYSTEMTEIL="$ZIEL"; SYSTEMSPERRE="$A/sperre"; ZURUECK_ABLAGE="$W/etc/sicherung-ablage"; ZURUECK_FRUEHER="$W/nichts"
: > "$T/container.txt"; : > "$T/trotzdem-sichern.txt"; : > "$T/container"; : > "$T/ausnahmen"; UNVOLL=""; HINWEISE=(); LUECKE=""
marken() { command restic snapshots --json --latest 1 --tag system | python3 -c 'import json,sys; print(*sorted(json.load(sys.stdin)[-1]["tags"]))'; }
sonderfaelle; soll "eingesammelt während der Reparatur, gesichert danach" "$(marken) $UNVOLL" "system unvollstaendig zurueckdrehen-unfertig  system "
OLDTEIL="$T/teil.sh"; ohne=""; lauf drei ""; UNVOLL=""; sleep 1.1; sonderfaelle; soll "neu eingesammelt: vollständig" "$(command restic snapshots --json | python3 -c 'import json,sys; print(*sorted(max(json.load(sys.stdin), key=lambda s: s["time"])["tags"]))') $UNVOLL" "system "
zahl() { command restic snapshots --json --tag system | python3 -c 'import json,sys; print(len(json.load(sys.stdin)))'; }
# Beim Einsammeln war etwas nicht lesbar: unvollständig. Änderte sich nur etwas währenddessen: ein Hinweis
echo /srv/x > "$SYSTEMTEIL/luecken"; UNVOLL=""; HINWEISE=(); sleep 1.1; sonderfaelle
soll "Lücke beim Einsammeln: unvollständig und genannt" "$(marken) $UNVOLL $(grep -c 'nicht richtig lesen ließ: /srv/x\. ' <<< "${HINWEISE[*]}")" "system unvollstaendig  system  1"
rm "$SYSTEMTEIL/luecken"; LUECKE=""
echo /srv/db > "$SYSTEMTEIL/unstimmig"; UNVOLL=""; HINWEISE=(); LUECKE=""; sleep 1.1; sonderfaelle; soll "Daten passen vielleicht nicht zusammen: unvollständig" "$(marken) $UNVOLL $(grep -c 'nicht zusammen' <<< "${HINWEISE[*]}")" "system unvollstaendig  system  1"
warnt() { ( S="$SYSTEMTEIL"; offen() { echo "OFFEN"; }; source <(sed -n '/^for f in luecken unstimmig/,/^done/p' "$PAKET/wiederherstellen.sh") ) | paste -sd ' '; }
soll "beim Zurückholen wird gewarnt" "$(warnt | grep -c 'nach dem Zurückholen:   /srv/db OFFEN')" 1; rm "$SYSTEMTEIL/unstimmig"; LUECKE=""; UNVOLL=""; soll "sonst nicht" "$(warnt)" ""
# Pakete ohne Paketquelle: Das Wort davor steht in der Sprache von damals. Ein Pfad mit demselben Namen ist keines
pwarnt() { ( S="$T/ps"; L="$T/pl"; A="$T/pa"; rm -rf "$S" "$L" "$A"; mkdir -p "$S" "$L" "$A/deb"; printf '%s\n' neu alt > "$L/apt-ohne-quelle"; : > "$A/deb/alt_1_all.deb"; printf '%s\n' "$@" > "$S/luecken"
  offen() { echo "OFFEN $*;"; }; source <(sed -n '/^for f in luecken unstimmig/,/^done/p' "$PAKET/wiederherstellen.sh") ) | paste -sd ' '; }
e="$(pwarnt 'Package neu' 'Paket alt' '/srv/mein neu')"
soll "Paket fehlt: selbst herunterladen. Von einem gibt es eine ältere Fassung, der Pfad bleibt ein Pfad" \
  "$(grep -c 'OFFEN Diese Programme gab es in keiner Paketquelle[^;]*: neu; OFFEN Von diesen Programmen[^;]*: alt; ⚠️ Das fehlt im Systemteil[^;]*aufheben:   /srv/mein neu OFFEN' <<< "$e")" 1
soll "  nur Pakete: keine leere Aufzählung" "$(grep -c 'Das fehlt im Systemteil' <<< "$(pwarnt 'Paket neu')")" 0
soll "jeder Stand nennt seinen Lauf" "$(command restic snapshots --json --latest 1 --tag system | grep -c '"/restwell-lauf-probe"')" 1
vor="$(zahl)"; exec 6>> "$A/sperre"; flock 6; SPERRE_WARTEN=1; HINWEISE=(); sonderfaelle; exec 6>&-
soll "Sperre nicht bekommen: nichts sichern, sondern sagen" "$(($(zahl) - vor)) $UNVOLL ${#HINWEISE[@]}" "0  system  1"
# Paketabfrage schlägt fehl oder liefert nichts: Skript hört auf, jede Paketverwaltung für sich
abfragen() { ( L="$T/l"; rm -rf "$L"; mkdir -p "$L"; art="$1"; wie="$2"; set -o pipefail; sag() { :; }
  hat() { [ "$1" = "$art" ]; }
  gib() { case "$wie" in gut) echo paket ;; leer) ;; *) echo halb; return 42 ;; esac; }
  apt-mark() { gib; }; dpkg-query() { gib; }; apt() { gib; }; pacman() { [ "$1" != -Qqem ] || { [ -z "${FREMD_TEXT:-}" ] || echo "$FREMD_TEXT" >&2; return "${FREMD:-1}"; }; gib; }; dnf() { gib; }; rpm() { gib; }
  source <(sed -n '/^abfrage_kaputt()/p;/^if hat apt-mark/,/^fi$/p' "$PAKET/sammeln.sh"); echo weiter ); }
for p in apt-mark pacman dnf zypper; do
  soll "$p: gut, Fehler, leer" "$(abfragen $p gut) / $(abfragen $p kaputt) / $(abfragen $p leer)" "weiter /  / "
done
soll "pacman: keine fremden Pakete, auch mit Warnung" "$(abfragen pacman gut) $(FREMD_TEXT="warning: x" abfragen pacman gut)" "weiter weiter"
nicht_gestartet() { ( L="$T/l"; [ -n "${PROTOKOLL_WEG:-}" ] || T="$T/gibtsnicht"; rm -rf "$L"; mkdir -p "$L"; hat() { [ "$1" = pacman ]; }; sag() { :; }; pacman() { case "$1" in -Qqen) echo paket ;; *) rm -f "${T:?}/pacman.log"; return 1 ;; esac; }; source <(sed -n '/^abfrage_kaputt()/p;/^if hat apt-mark/,/^fi$/p' "$PAKET/sammeln.sh"); echo weiter ) 2>/dev/null; }
soll "  Protokoll nicht anzulegen, pacman läuft gar nicht: ebenso" "$(nicht_gestartet)" ""
soll "  Protokoll danach nicht lesbar: ebenso" "$(PROTOKOLL_WEG=1 nicht_gestartet)" ""
soll "  abgebrochen oder Fehler: kein leeres Ergebnis" "$(FREMD=137 abfragen pacman gut)$(FREMD_TEXT="error: x" abfragen pacman gut)$(FREMD_TEXT="Killed" abfragen pacman gut)" ""
fi

if [ "$1" = vorher ]; then      # Was der Benutzer ausdrücklich vor einem Zurückdrehen gesichert hat, bleibt immer, auch wenn am selben Tag noch einmal gesichert wird
neu vor; heute="$(date +%F)"; H="$T/heim"; mkdir "$H"; TAGE=(--keep-daily 60 --keep-monthly unlimited)
sichern home --time "$(date -d 'yesterday' +%F) 00:01:00" "$H"      # restic behält den ältesten Stand immer. Er darf hier nicht der geprüfte sein
TMP="$T/tmp"; mkdir "$TMP" "$T/tmp2"; auftrag() { python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import zurueckdrehen as z; z.STATUS = sys.argv[2]
sys.argv[4] and z.vorsicherung_annehmen(sys.argv[3], sys.argv[4])' "$PAKET" "$STATUS_DIR" "$@" 2>&1 | tail -n 1; }
EINS="$(python3 "$PAKET/zurueckdrehen.py" vorsicherung-auftrag)"; ZWEI="$(python3 "$PAKET/zurueckdrehen.py" vorsicherung-auftrag)"; auftrag extern-eine "$EINS"
for z in taeglich cloud extern-andere; do vorsicherung_uebernehmen $z; done; soll "ein anderes Ziel, auch eine andere Platte, ist nicht gemeint" "$VORSICHERUNG" ""
vorsicherung_uebernehmen extern-eine; soll "übernommen" "$VORSICHERUNG $(cat "$VORSICHERUNG")" "$TMP/vorsicherung $EINS"
VORSICHERUNG=""; vorsicherung_uebernehmen extern-eine; soll "nur einmal, auch wenn der Aufrufer nie aufräumt" "$VORSICHERUNG $(find "$STATUS_DIR" -maxdepth 1 -name 'vorsicherung-*' | wc -l)" " 0"
auftrag taeglich "$EINS"; n="$(for i in 1 2 3 4 5 6 7 8; do ( TMP="$T/t$i"; mkdir "$TMP"; vorsicherung_uebernehmen taeglich; echo "fertig $VORSICHERUNG" ) & done; wait)"; soll "acht Läufe gleichzeitig: genau einer bekommt ihn, keiner scheitert" "$(grep -c vorsicherung <<< "$n") $(grep -c fertig <<< "$n")" "1 8"
auftrag taeglich "$EINS"; auftrag taeglich "$ZWEI"; auftrag taeglich "weg $EINS"; soll "zurücknehmen kann man nur den eigenen" "$(cat "$STATUS_DIR/vorsicherung-taeglich")" "$ZWEI"
auftrag taeglich "weg $ZWEI"; soll "zurückgenommen" "$(ls "$STATUS_DIR/vorsicherung-taeglich" 2>/dev/null)" ""
auftrag taeglich "$ZWEI"; touch -d '2 days ago' "$STATUS_DIR/vorsicherung-taeglich"; vorsicherung_uebernehmen taeglich; soll "ein alter Auftrag gilt nicht mehr" "$VORSICHERUNG" ""
auftrag taeglich "$ZWEI"; touch -d '2 days ago' "$STATUS_DIR/vorsicherung-taeglich"
( find() { command find "$@"; if [ ! -e "$T/einmal" ]; then touch "$T/einmal"; auftrag taeglich "$EINS"; fi; }; vorsicherung_uebernehmen taeglich )
soll "ein neuer Auftrag, der beim Verwerfen eines alten eintrifft, bleibt" "$(cat "$STATUS_DIR/vorsicherung-taeglich" 2>/dev/null)" "$EINS"; rm -f "$STATUS_DIR/vorsicherung-taeglich"
soll "Unlesbares und fremde Pfade abgelehnt" "$(for p in Dokumente .ssh ../x .config/../.ssh; do auftrag cloud "{\"zahl\": \"$(printf 'a%.0s' {1..64})\", \"pfade\": [\"$p\"]}"; done | grep -c unlesbar) $(auftrag cloud Unsinn | grep -c unlesbar) $(ls "$STATUS_DIR/vorsicherung-cloud" 2>/dev/null)" "4 1 "
for i in 1 2 3 4 5 6; do n="$(auftrag cloud "$EINS")"; done; soll "höchstens zehnmal am Tag" "$(grep -c '10-mal' <<< "$n") $(wc -l < "$STATUS_DIR/vorsicherungen")" "1 10"; soll "der Auftrag ist nur für den Dienst lesbar" "$(stat -c %a "$STATUS_DIR/vorsicherung-cloud")" 600; TMP="$T"
VORSICHERUNG=x; echo neu > "$H/lesezeichen"; sichern home --time "$heute 00:01:00" "$H"; sichern eigene --time "$heute 00:01:00" "$H"
for i in 20 40; do sichern home --time "$heute 00:01:$i" "$H"; done; VORSICHERUNG=""      # auch die mittlere von dreien am selben Tag bleibt, die erste und letzte behält restic ohnehin
sichern home --time "$heute 00:02:00" "$H"      # eine gewöhnliche Sicherung danach, noch vor dem Austausch: geschützt ist trotzdem die davor
rm "$H/lesezeichen"; for i in 5 6 7; do for q in home eigene; do sichern "$q" --time "$heute 00:0$i:00" "$H"; done; aufraeumen vor "${TAGE[@]}"; done
da() { command restic find --json lesezeichen | python3 -c 'import json,sys; print(sum(len(x["matches"]) for x in json.load(sys.stdin) or []))'; }
soll "Vorsicherung bleibt, bei jeder Quelle, sonst nur der älteste und der letzte Stand des Tages" "$(da) $(zahl --tag home) $(zahl --tag eigene) $(zahl --tag vor-zurueckdrehen)" "4 5 3 4"
touch -d '40 days ago' "$T/aufgeraeumt-vor"; aufraeumen vor "${TAGE[@]}"; soll "auch wenn Platz freigegeben wird, und das Archiv bleibt heil" "$(da) $(command restic check >/dev/null 2>&1 && echo heil) $(find "$T/aufgeraeumt-vor" -mtime -1 | wc -l)" "4 heil 1"
soll "das Kennzeichen ist keine Quelle" "$(command restic snapshots --json | staende_zeiten | grep -c 'vor-zurueckdrehen')" 0

# Zwei Rechner in einem Archiv: Der Alarm des einen gilt nur dort. Der andere darf dessen heilen Stand nicht löschen
neu zwei; RECHNER=zwei; echo heil > "$Q/brief"; sichern home --time "$heute 00:01:00" "$Q"; echo kaputt > "$Q/brief"; sichern home --time "$heute 00:02:00" "$Q"
sichern home --time "$heute 00:02:30" "$Q"; touch "$ALARM"; aufraeumen zwei --keep-daily 5; soll "Alarm: nichts gelöscht" "$(zahl --host zwei)" 3
rm "$ALARM"; RECHNER=eins; for i in 3 4 5; do sichern home --time "$heute 00:0$i:00" "$Q"; done; aufraeumen zwei --keep-daily 5
soll "ein anderer Rechner räumt nur seine eigenen Stände auf" "$(zahl --host zwei) $(zahl --host eins)" "3 2"
fi

if [ "$1" = gesichert ]; then      # „Gesichert“ steht nur da, wenn es wirklich im Archiv ist, und zwar so, wie es jetzt ist
source <(funktion dienst.sh abschluss); telegram() { :; }
neu ges; ANZEIGE="$T/anzeige"; mkdir "$ANZEIGE"; H="$T/heim"; mkdir -p "$H/.config/kate/tief" "$H/.local/share/kate" "$H/Dokumente"; echo 1 > "$H/.config/kate/x"; echo 1 > "$H/.config/kate/geheim"
echo 1 > "$H/.config/kate/tief/ü \"y"; ln -s x "$H/.config/kate/link"; echo 1 > "$H/.local/share/kate/z"; echo 1 > "$H/Dokumente/brief"; : > "$T/leer"; quelle_lesen() { Q_PFAD="$H"; }
WAS=(.config/kate .config/fehlt .local/share/kate)
neuer() { python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import zurueckdrehen as z; print(z.vorsicherung_auftrag(sys.argv[2:]))' "$PAKET" "$@"; }; AUFTRAG="$(neuer "${WAS[@]}")"; ALT="$(neuer "${WAS[@]}")"
frage() { HOME="$H" python3 -c 'import json, sys; sys.path.insert(0, sys.argv[1]); import zurueckdrehen as z
z.ANZEIGE, a = sys.argv[2] + "/anzeige", json.loads(sys.argv[3])
p = sys.argv[4:]
print(z.nicht_gesichert(p, a), z.gesichert_text(p, a)[0])' "$PAKET" "$T" "${1:-$AUFTRAG}" "${@:2}"; }
fragen() { frage "${1:-}" "${WAS[@]}"; }
lauf() { rm -rf "$TMP/gesichert" "$TMP/inhalt" "${ANZEIGE:?}"/*; UNVOLL=""; HINWEISE=(); FEHLER=(); FALL="$1"; echo "$AUFTRAG" > "$TMP/vorsicherung"; VORSICHERUNG="$TMP/vorsicherung"; sichern "${@:2}"; abschluss Test test; }; SECONDS=0
soll "noch nie gesichert" "$(fragen)" "None Nicht bestätigt"
echo "*/geheim" > "$T/aus"; lauf gut home --iexclude-file "$T/aus" "$H"; soll "Ausgeschlossenes wird genannt, auch wenn der Ausschluss inzwischen aufgehoben ist" "$(fragen)" "['.config/kate/geheim'] Nicht alles gesichert"
lauf gut home "$H"; soll "alles dabei" "$(fragen)" "[] Gesichert"
soll "nichts bleibt liegen, und nur der Benutzer kann es lesen" "$(ls "$PROBE_ORT" | wc -l) $(stat -c %a "$ANZEIGE"/gesichert-*.json)" "0 640"
soll "nach etwas gefragt, das nicht zum Auftrag gehört" "$(frage "$AUFTRAG" .config/anderes)" "None Nicht bestätigt"
python3 - "$H/.config/kate/x" "$T/weiter" <<'PY' & p=$!
import mmap, os, sys, time
with open(sys.argv[1], "r+b") as f:
    m = mmap.mmap(f.fileno(), 0)
    m[0:1] = b"5"
    open(sys.argv[2] + "1", "w").close()
    while not os.path.exists(sys.argv[2]):
        time.sleep(.01)
    m[0:1] = b"6"
    open(sys.argv[2] + "2", "w").close()
    time.sleep(60)
PY
while [ ! -e "$T/weiter1" ]; do sleep .01; done; lauf gut home "$H"; vor="$(stat -c '%s %y %z' "$H/.config/kate/x")"; touch "$T/weiter"; while [ ! -e "$T/weiter2" ]; do sleep .01; done
gleich="$([ "$vor" = "$(stat -c '%s %y %z' "$H/.config/kate/x")" ] && echo ja)"      # schreibt der Kernel zwischendurch auf die Platte, ändert sich die Zeit doch
soll "über eingeblendeten Speicher geändert (Größe und Zeiten gleich: ${gleich:-nein})" "$(fragen)" "['.config/kate/x'] Nicht alles gesichert"; kill "$p"
lauf gut home "$H"; [ -z "$gleich" ] || soll "noch einmal gesichert: restic hält sie für unverändert und liest sie nicht neu, Restwell merkt es" "$(fragen)" "['.config/kate/x'] Nicht alles gesichert"
echo 7 > "$H/.config/kate/x"; lauf gut home "$H"; soll "gewöhnlich geändert und gesichert" "$(fragen)" "[] Gesichert"
chmod +t "$H/.config/kate/tief"; soll "Sticky-Bit am Ordner" "$(fragen)" "['.config/kate/tief'] Nicht alles gesichert"; lauf gut home "$H"; soll "mit Sticky-Bit gesichert" "$(fragen)" "[] Gesichert"; chmod -t "$H/.config/kate/tief"; lauf gut home "$H"
soll "zu einer anderen Sicherung" "$(fragen "$ALT")" "None Nicht bestätigt"
soll "keine Namen in der Datei" "$(grep -c 'kate\|geheim' "$ANZEIGE"/gesichert-*.json)" 0
soll "Systemeinstellungen ohne Systemteil" "$(frage "$AUFTRAG" /etc/cups)" "['/etc/cups'] Nicht alles gesichert"
echo 1 > "$H/.config/kate/spaeter"; soll "erst nach der Sicherung entstanden" "$(fragen)" "['.config/kate/spaeter'] Nicht alles gesichert"; rm "$H/.config/kate/spaeter"
cp -p "$H/.config/kate/x" "$T/x"; echo 2 > "$H/.config/kate/x"; touch -r "$T/x" "$H/.config/kate/x"; soll "danach geändert, gleiche Größe und Zeit" "$(fragen)" "['.config/kate/x'] Nicht alles gesichert"
S="$T/s"; mkdir "$S"; echo x > "$S/dateien.tar"; lauf gut home "$H"; sichern system "$S"; rm "$ANZEIGE"/gesichert-*.json; gesichert_vermerken
soll "mit Systemteil: auf dessen Alter hingewiesen" "$(frage "$AUFTRAG" .config/kate /etc/cups)" "[] Nicht alles bestätigt"
lauf teilweise home "$H"; soll "unvollständig" "$(fragen)" "None Nicht bestätigt"
( restic() { [ "$1" != tag ] || return 1; if [ "$1" = backup ]; then command restic backup -q --host "$RECHNER" "${@:2}"; else command restic "$@"; fi; }; lauf gut home "$H" ); soll "Bestätigen im Archiv misslungen" "$(fragen)" "None Nicht bestätigt"
rm -f "$STATUS_DIR"/*unbestaetigt
lauf gut home "$H"; command restic tag -q --remove vor-zurueckdrehen >/dev/null; rm "$ANZEIGE"/gesichert-*.json; rm -rf "$TMP/inhalt"; gesichert_vermerken; soll "Kennzeichen fehlt im Archiv: nicht bestätigt" "$(fragen)" "None Nicht bestätigt"
( python3() { [[ "$*" != *passt-hin* ]] && command python3 "$@"; }; lauf gut home "$H" ); soll "kein Platz zum Nachsehen" "$(fragen)" "None Nicht bestätigt"
( python3() { [[ "$*" != *vorsicherung-pfade* ]] && command python3 "$@"; }; lauf gut home "$H" ); soll "Archiv nicht lesbar" "$(fragen)" "None Nicht bestätigt"
echo "$H/Dokumente" > "$T/wolke"; lauf gut cloud --files-from-verbatim "$T/wolke"; soll "nur Dokumente in der Cloud: nicht gesichert" "$(fragen)" "['.config/kate', '.local/share/kate'] Nicht alles gesichert"
# Harter Abbruch mitten im Vergleich, wie bei einem Stromausfall. Auch ein Ordner ohne Schreibrecht darf dem Aufräumen nicht entgehen
( restic() { command restic "$@" || return; if [ "$1" = restore ]; then d="$(find "$PROBE" -type d -name tief)"; chmod 500 "$d"; kill -9 "$BASHPID"; fi; }; lauf gut home "$H" ) 2>/dev/null
soll "harter Abbruch: Arbeitskopie liegt noch da, nichts bestätigt" "$(find "$PROBE_ORT" -name tief | wc -l) $(fragen)" "1 None Nicht bestätigt"
( nur_einmal; flock -n 9 ); soll "der nächste Lauf räumt sie weg" "$? $(ls -A "$PROBE_ORT" | wc -l)" "0 0"
# Ein anderer Lauf holt gerade: warten, seine Arbeitskopie in Ruhe lassen und den Platz erst danach prüfen
( probe_anfangen; mkdir "$PROBE_ORT/fremd"; touch "$T/haelt"; sleep 4; [ -d "$PROBE_ORT/fremd" ] && touch "$T/unberuehrt"; rm -r "$PROBE_ORT/fremd"; touch "$T/frei"; probe_ende ) & p=$!
while [ ! -e "$T/haelt" ] && kill -0 $p 2>/dev/null; do sleep .05; done; ( nur_einmal ); soll "ein neuer Lauf wartet deshalb nicht" "$([ -e "$T/frei" ] || echo laeuft) $(ls "$PROBE_ORT")" "laeuft fremd"
( python3() { if [[ "$*" = *passt-hin* ]]; then ls "$T/frei" > "$T/geprueft" 2>&1; fi; command python3 "$@"; }; lauf gut home "$H" ); wait $p
soll "Platz erst nach dem Warten geprüft, danach bestätigt" "$(cat "$T/geprueft") $(ls "$T/unberuehrt") $(fragen)" "$T/frei $T/unberuehrt [] Gesichert"
( flock() { return 1; }; lauf gut home "$H" ); soll "zu lange gewartet: nicht bestätigt, die Sicherung zählt trotzdem" "$(fragen) $(find "$STATUS_DIR/zuletzt-test" -mmin -1 | wc -l)" "None Nicht bestätigt 1"
VORSICHERUNG=""; rm -f "$ANZEIGE"/gesichert-*.json; sichern home "$H"; gesichert_vermerken; soll "eine gewöhnliche Sicherung vermerkt nichts" "$(ls "$ANZEIGE")" ""
fi

if [ "$1" = getrennt ]; then      # Eigene Laufwerke und Unterlaufwerke in einer Quelle: gesagt, nicht verschwiegen. Echte Laufwerke prüft tests/vm/zurueckdrehen.sh
mkdir "$T/z"; : > "$T/leer"; echo /dev > "$T/wurzel"; python3 "$PAKET/etappen.py" --neu "$T/wurzel" "$T/leer" 0 "$T/fehlt" "$T/z" 1000000000
soll "andere Laufwerke gefunden" "$(grep -cx /dev/shm "$T/z/anders")" 1
echo "/dev/shm" > "$T/aus"; python3 "$PAKET/etappen.py" --neu "$T/wurzel" "$T/aus" 0 "$T/fehlt" "$T/z" 1000000000; soll "Ausgeschlossenes nicht" "$(grep -cx /dev/shm "$T/z/anders")" 0
W="$T/w w"; for i in platte unter netz quelle .snapshots; do mkdir -p "$W/$i"; touch "$W/$i/x"; done; mkdir "$W/leer"
mkdir -p "$T/zwischen-home"; printf '%s\n' "$W/platte" "$W/unter" "$W/netz" "$W/quelle" "$W/leer" "$W/.snapshots" > "$T/zwischen-home/anders"; ORT="${W// /\\x20}"
findmnt() { printf '%s\n' "$ORT/platte ext4" "$ORT/netz fuse.rclone" "$ORT/quelle ext4" "$ORT/leer ext4"; }
QUELLEN=("home|$W||5000|auto" "daten|$W/quelle||1|auto"); HINWEISE=(); UNVOLL=""; I_NAME=innen; I_QUELLEN="home daten"; ausgelassen_nennen home
soll "genannt werden nur Laufwerk und Unterlaufwerk, die keine Quelle sind" "$(paste -sd , "$STATUS_DIR/ausgelassen-taeglich-home") ${#HINWEISE[@]} $(grep -c 'Eigenen Ordner hinzufügen' <<< "${HINWEISE[0]}")" "$W/platte,$W/unter 1 1"
soll "der Stand gilt trotzdem als vollständig" "$UNVOLL" ""; soll "auch im Bericht" "$(ausgelassen_bericht | grep -c "Nicht mitgesichert: .*$W/platte, ")" 1
# Dasselbe Laufwerk ist eine eigene Quelle, für dieses Ziel aber nicht ausgewählt: steht im Bericht, ohne bei jeder Sicherung zu warnen
printf '%s\n' "$W/quelle" > "$T/zwischen-home/anders"; HINWEISE=(); I_QUELLEN=home; ausgelassen_nennen home
soll "abgewählt: kein Hinweis, auch nicht im Bericht" "$(cat "$STATUS_DIR/ausgelassen-taeglich-home") ${#HINWEISE[@]} $(ausgelassen_bericht | wc -l)" "$W/quelle 0 0"
EXTERN_NAME=platte; EXTERN_QUELLEN="home daten"; EXTERNE=("platte|x|home daten"); ausgelassen_nennen home; soll "auf der anderen Platte ist es dabei" "$(find "$STATUS_DIR" -name "ausgelassen-extern*" | wc -l) $(ausgelassen_bericht | grep -c '„platte“')" "0 0"
EXTERN_NAME=""; EXTERN_QUELLEN=""
: > "$T/zwischen-home/anders"; HINWEISE=(); ausgelassen_nennen home; soll "danach verschwindet der Hinweis" "$([ -e "$STATUS_DIR/ausgelassen-taeglich-home" ] && echo da) ${#HINWEISE[@]}" " 0"
# Das eigene Archiv sieht durch seine Abdeckung wie ein Laufwerk aus. Es ist keine Lücke, das Laufwerk drumherum schon, sobald dort noch etwas anderes liegt
mkdir -p "$W/platte/$ARCHIV_NAME"; touch "$W/platte/$ARCHIV_NAME/LIESMICH.txt"; printf '%s\n' "$W/platte/$ARCHIV_NAME" "$W/platte" > "$T/zwischen-home/anders"; HINWEISE=(); I_ART=ort; I_ORT="$W/platte"
findmnt() { printf '%s\n' "$ORT/platte ext4" "$ORT/platte/$ARCHIV_NAME ext4"; }
ausgelassen_nennen home; soll "eigenes Archiv nie genannt, anderes auf dem Laufwerk schon" "$(cat "$STATUS_DIR/ausgelassen-taeglich-home") ${#HINWEISE[@]}" "$W/platte 1"
echo "$W/platte/$ARCHIV_NAME" > "$STATUS_DIR/ausgelassen-taeglich-home"; soll "auch nicht aus einem älteren Vermerk" "$(ausgelassen_bericht | wc -l)" 0
mv "$W/platte/x" "$T/x-weg"; HINWEISE=(); ausgelassen_nennen home; soll "Laufwerk nur für das Archiv: kein Hinweis" "$([ -e "$STATUS_DIR/ausgelassen-taeglich-home" ] && echo da) ${#HINWEISE[@]}" " 0"; I_ART=""; I_ORT=""
fi

if [ "$1" = gross ]; then      # Was dem Systemteil zu groß ist, wird genannt
W="$T/w"; L="$T/l"; mkdir -p "$W/opt/a" "$W/etc" "$L"; head -c 1500000 /dev/zero > "$W/opt/a/gross"; head -c 1500000 /dev/zero > "$W/opt/a/paket"; echo x > "$W/opt/a/klein"
( hat() { [ "$1" = pacman ]; }; pacman() { echo /opt/a/paket; }; MAX_MB=1; : > "$T/luecken"; : > "$T/unstimmig"; : > "$T/unlesbar"; source <(funktion sammeln.sh unlesbares vermerken platz_fuer); source <(sed -n '/^grenze=/,/^PY$/p' "$PAKET/sammeln.sh") )
soll "gefunden, ohne Dateien aus Paketen" "$(cat "$T/zu-gross") $(cut -f 2 "$L/zu-gross-oder-modell")" "/opt/a/gross opt/a/gross"
SYSTEMTEIL="$T"; soll "genannt" "$(zu_gross_nennen | grep -c '/opt/a/gross')" 1; soll "auch im Bericht" "$(EXTERNE=(); I_NAME=""; bericht_text | grep -c 'weil sehr groß.*/opt/a/gross')" 1
echo /opt/a/gross > "$T/trotzdem-sichern.txt"; soll "nicht, wenn sie ausdrücklich gesichert wird" "$(zu_gross_nennen)" ""

# Lesefehler und Änderungen während des Einsammelns, mit dem echten Abschnitt. Meldungen von tar sind nachgestellt, der gesperrte Ordner ist echt
mkdir -p "$W/srv/zu" "$T/lesen"; echo x > "$W/srv/offen"; echo x > "$W/srv/zu/geheim"; chmod 000 "$W/srv/zu"
sammle() { ( export LC_ALL=C.UTF-8; L="$T/lesen"; hat() { false; }; n=0; sag() { echo "SAG $1"; }
  tar() { n=$((n + 1)); echo "$n" > "$T/versuche"; command tar "$@" || return; if [ -n "$1" ] && [ "$n" -le "$ZAHL" ]; then echo "$MELDUNG" >&2; return "$CODE"; fi; }
  : > "$T/luecken"; : > "$T/unstimmig"; : > "$T/unlesbar"; source <(funktion sammeln.sh unlesbares vermerken platz_fuer); source <(sed -n '/^grenze=/,/^rc=\$?; \[ \$rc = 0 \]/p' "$PAKET/sammeln.sh"); echo fertig ) 2>&1; echo "$(cat "$T/versuche") l:$(paste -sd , "$T/luecken") g:"; }
ZAHL=0; CODE=0; MELDUNG=""; if [ "$(id -u)" != 0 ]; then soll "gesperrter Ordner fällt auf" "$(sammle | paste -sd ' ')" "fertig 1 l:/srv/zu g:"; fi
chmod 700 "$W/srv/zu"; soll "alles lesbar: keine Lücke, fehlende Ordner zählen nicht" "$(sammle | paste -sd ' ')" "fertig 1 l: g:"
CODE=1; ZAHL=1; MELDUNG="tar: srv/offen: file changed as we read it"; soll "einmal geändert: zweiter Versuch ist gut" "$(sammle | paste -sd ' ')" "fertig 2 l: g:"
ZAHL=9; soll "ändert sich immer: unstimmig" "$(sammle | paste -sd ' ') $(cat "$T/unstimmig")" "fertig 3 l: g: /srv/offen"
MELDUNG="tar: srv/app/000003.log: file changed as we read it"; soll "auch bei .log: unstimmig, es kann zu einer Datenbank gehören" "$(sammle | paste -sd ' ') $(cat "$T/unstimmig")" "fertig 3 l: g: /srv/app/000003.log"
MELDUNG=""; soll "tar nennt keinen Grund: Lücke" "$(sammle | paste -sd ' ')" "fertig 3 l:/etc, /root, /usr/local, /opt, /srv g:"
MELDUNG="tar: srv/offen: File shrank by 5 bytes; padding with zeros"; soll "wurde kürzer: Lücke" "$(sammle | paste -sd ' ')" "fertig 3 l:/srv/offen g:"
CODE=2; MELDUNG="tar: srv/offen: Cannot open: Permission denied"; soll "nicht lesbar: der vorige Systemteil bleibt" "$(sammle | grep -c 'fertig') $(sammle | grep -c 'SAG tar-Fehler')" "0 1"
( sort() { return 1; }; sammle ) > "$T/aus"; soll "Liste nicht zu erstellen: auch" "$(grep -c fertig "$T/aus") $(grep -c 'SAG Die Liste der Systemdateien' "$T/aus")" "0 1"

# Docker: Was sich nicht anhalten ließ oder sich beim Lesen änderte, gilt als unstimmig
mkdir -p "$T/docker/volumes/db"; echo x > "$T/docker/volumes/db/a"
docker_() { : > "$T/versuche_"; [ -n "${BLEIBT:-}" ] || : > "$T/steht"; ( L="$T/lesen"; A="$T/da"; mkdir -p "$A"; DOCKER_WARTEN=0; ZIEL="$T/dziel"; W="$T/leer"; rm -f "$T/docker-volumes.tar" "$T/docker-stand"; : > "$T/unstimmig"; : > "$T/luecken"; hat() { [ -z "${WEG_:-}" ]; }; schritt() { :; }; sag() { :; }
  timeout() { [ "$1" != -k ] || shift 2; shift; "$@"; }      # kennt keine Shell-Funktionen
  docker() { [ -z "${WEG_:-}" ] || return 127; [ "$*" != "${GEHT_NICHT:-}" ] || return 1; case "$*" in --version) echo "${DOCKER:-Docker version 29}" ;; "info --format"*) echo "${WO_:-$T/docker}" ;; "ps --filter"*) [ -n "${NUR_WEB:-}" ] || echo "c1 datenbank"; echo "c2 web" ;; "ps -q --filter status=paused") [ -z "${STUMM:-}" ] && cat "$T/steht" ;;
      "pause c1") case "$PAUSE" in geht) echo c1 >> "$T/steht" ;; spaet) echo c1 >> "$T/steht"; return 124 ;; stumm) return 124 ;;
        selbst) echo c1 >> "$T/steht"; echo "Error response from daemon: Container c1 is already paused" >&2; return 1 ;; *) echo "Error response from daemon: container c1 is not running" >&2; return 1 ;; esac ;; "pause c2") echo c2 >> "$T/steht" ;;
      unpause*) echo x >> "$T/versuche_"; shift; for c; do case "$c" in c1) [ "$(wc -l < "$T/versuche_")" -ge "${ERST_BEIM:-1}" ] || continue ;; esac; sed -i "/^$c\$/d" "$T/steht"; done; return "${UNPAUSE_RC:-0}" ;; *State*) echo "$LAEUFT" ;; *.Name*) echo /datenbank ;; *) : ;; esac; }
  mv() { if [ -n "${BLOCK:-}" ]; then mv_ "$@"; else command mv "$@"; fi; }
  tar() { command tar "$@"; [ -z "$MELDUNG" ] || { echo "$MELDUNG" >&2; return 1; }; }
  source <(funktion sammeln.sh vermerken platz_fuer); source <(sed -n '/^einpacken()/,/^}/p;/^ANGEHALTEN=/p;/^merkliste()/p;/^stehende()/p;/^fortsetzen()/,/^}/p;/^if \[ -s "\$ANGEHALTEN" \]; then$/,/^fi$/p' "$PAKET/sammeln.sh"); fortsetzen || echo ja > "$T/anfang"; source <(sed -n '/^docker_luecke()/,/^# --- Ablage/p' "$PAKET/sammeln.sh"); fortsetzen; echo "rc $?" > "$T/am_ende" ) > /dev/null 2>&1; echo "$(paste -sd , "$T/unstimmig")|$(cat "$T/luecken")|$([ -s "$T/docker-stand" ] && echo neu)"; }
MELDUNG=""; PAUSE=geht; LAEUFT=true; mkdir -p "$T/dziel"; soll "Docker: angehalten" "$(docker_)" "||neu"
# Angehaltenes muss wieder laufen. Es zählt, was danach wirklich steht
zustand() { echo "steht:$(paste -sd , "$T/steht") gemerkt:$(cut -f2,3 "$T/da/docker-angehalten" 2>/dev/null | tr '\t' : | paste -sd ,) $(cat "$T/am_ende")"; }
soll "  läuft danach alles wieder" "$(zustand)" "steht: gemerkt: rc 0"
ERST_BEIM=3; docker_ > /dev/null; soll "  eines erst beim dritten Versuch" "$(zustand)" "steht: gemerkt: rc 0"
UNPAUSE_RC=1; ERST_BEIM=1; docker_ > /dev/null; soll "  Docker meldet einen Fehler, aber alles läuft" "$(zustand)" "steht: gemerkt: rc 0"; unset UNPAUSE_RC
ERST_BEIM=99; soll "  eines gar nicht: die Sicherung gilt trotzdem" "$(docker_)" "||neu"; soll "  und es bleibt gemerkt, mit Namen, das andere läuft" "$(zustand)" "steht:c1 gemerkt:datenbank:angehalten rc 1"
hinweis_() { ( SYSTEMTEIL="$T/da/fertig"; EXTERNE=(); HINWEISE=(); source <(funktion dienst.sh erinnern); erinnern; echo "${HINWEISE[*]}" ); }
soll "  der Bericht nennt es und den Befehl" "$(hinweis_ | grep -c 'stehen vielleicht still: datenbank\. .*sudo docker unpause datenbank')" 1
ERST_BEIM=1; echo c9 >> "$T/steht"; BLEIBT=1 docker_ > /dev/null; soll "  der nächste Lauf holt es nach, vom Benutzer Angehaltenes bleibt stehen" "$(zustand)" "steht:c9 gemerkt: rc 0"
soll "  dann sagt der Bericht nichts mehr" "$(hinweis_)" ""
STUMM=1; docker_ > /dev/null; soll "  Docker antwortet danach nicht: unbekannt, also gemerkt" "$(zustand)" "steht: gemerkt:datenbank:angehalten,web:angehalten rc 1"; unset STUMM
echo c1 > "$T/steht"; ( BLEIBT=1; WEG_=1; docker_ ) > /dev/null; soll "  Docker ist gerade nicht zu finden: kein Beweis, bleibt gemerkt" "$(zustand)" "steht:c1 gemerkt:datenbank:angehalten,web:angehalten rc 1"
sed -i 's/[^\t]*$/anderer-start/' "$T/da/docker-angehalten"; : > "$T/steht"; WEG_=1 docker_ > /dev/null; soll "  nach einem Neustart steht nichts mehr" "$(zustand)" "steht: gemerkt: rc 0"
PAUSE=selbst; docker_ > /dev/null; soll "  inzwischen selbst angehalten: bleibt stehen, nicht gemerkt" "$(zustand)" "steht:c1 gemerkt: rc 0"
mv_() { case "$*" in *docker-angehalten*) return 1 ;; esac; command mv "$@"; }; BLOCK=1
PAUSE=selbst; soll "  und die Merkliste lässt sich dabei nicht ändern: wird gesagt" "$(docker_ | grep -c 'Welche Programme angehalten wurden, ließ sich nicht speichern')" 1; soll "  und es bleibt trotzdem stehen" "$(paste -sd , "$T/steht")" "c1"
PAUSE=geht; docker_ > /dev/null; soll "  Merkliste nicht zu ändern, selbst angehalten: läuft wieder" "$(paste -sd , "$T/steht")" ""; unset BLOCK
printf 'c1\tdatenbank\tangefragt\t%s\n' "$(cat /proc/sys/kernel/random/boot_id)" > "$T/da/docker-angehalten"; echo c1 > "$T/steht"; BLOCK=1 BLEIBT=1 NUR_WEB=1 docker_ > /dev/null
soll "  Unklares vom vorigen Lauf, Merkliste nicht zu ändern: bleibt stehen" "$(paste -sd , "$T/steht" | grep -c c1)" 1; rm -f "$T/da/docker-angehalten"
printf 'c1\tdatenbank\tangehalten\t%s\n' "$(cat /proc/sys/kernel/random/boot_id)" > "$T/da/docker-angehalten"; echo c1 > "$T/steht"; BLOCK=1 BLEIBT=1 NUR_WEB=1 docker_ > /dev/null
soll "  Fortgesetzt, aber nicht auszutragen: läuft" "$(paste -sd , "$T/steht")" ""; echo c1 > "$T/steht"; BLEIBT=1 NUR_WEB=1 docker_ > /dev/null
soll "  danach vom Benutzer angehalten: bleibt stehen" "$(paste -sd , "$T/steht")" "c1"; rm -f "$T/da/docker-angehalten"
PAUSE=spaet; docker_ > /dev/null; soll "  Anhalten ohne Antwort, wirkte aber: läuft wieder, wird beobachtet" "$(zustand)" "steht: gemerkt:datenbank:beobachten rc 0"; soll "  das ist noch kein Hinweis" "$(hinweis_)" ""
PAUSE=geht; echo c1 > "$T/steht"; BLEIBT=1 NUR_WEB=1 docker_ > /dev/null; soll "  steht es beim nächsten Lauf: unklar, Restwell fasst es nicht an" "$(zustand)" "steht:c1 gemerkt:datenbank:unklar rc 1"
soll "  und fragt den Benutzer" "$(hinweis_ | grep -c 'weiß nicht sicher.*sudo docker unpause datenbank.*selbst angehalten, ist nichts zu tun')" 1
: > "$T/steht"; NUR_WEB=1 docker_ > /dev/null; soll "  läuft es wieder, ist es erledigt" "$(zustand)" "steht: gemerkt: rc 0"
printf 'c1\tdatenbank\tangefragt\t%s\n' "$(cat /proc/sys/kernel/random/boot_id)" > "$T/da/docker-angehalten"; echo c1 > "$T/steht"; BLEIBT=1 NUR_WEB=1 docker_ > /dev/null
soll "  voriger Lauf hart abgebrochen, bevor Docker antwortete: auch unklar" "$(zustand)" "steht:c1 gemerkt:datenbank:unklar rc 1"; rm -f "$T/da/docker-angehalten"; unset ERST_BEIM
WO_="$T/gibtsnicht"; soll "Docker antwortet, aber sein Ordner fehlt: Lücke" "$(docker_)" "|Docker: Der Ordner mit den Daten ist nicht zu finden|"; unset WO_
PAUSE=nein; soll "Docker: nicht angehalten" "$(docker_)" "Docker datenbank||neu"; LAEUFT=false; soll "Docker: war inzwischen beendet" "$(docker_)" "||neu"
PAUSE=geht; MELDUNG="tar: ./db/app.log: file changed as we read it"; soll "Docker: geändert" "$(docker_)" "$T/docker/volumes/db/app.log||neu"; MELDUNG=""
GEHT_NICHT=info; soll "Docker antwortet nicht, erste Sicherung: Lücke, seine Daten können überall liegen" "$(docker_)" "|Docker: Es antwortet nicht|"
DOCKER_AUS=1; soll "ausdrücklich abgewählt: keine Lücke" "$(docker_)" "||"; unset DOCKER_AUS
echo alt > "$T/dziel/docker-volumes.tar"; echo "2026-12-01 03:45:00" > "$T/dziel/stand"; soll "Docker antwortet nicht: alte Daten sind eine Lücke, mit Zeitpunkt" "$(docker_)" "|Docker: Es antwortet nicht, die Daten der Programme darin sind noch vom 2026-12-01 03:45:00 oder von früher|"
echo "2026-11-01 03:45:00" > "$T/dziel/docker-stand"; WEG_=1; soll "Docker deinstalliert: alte Daten werden genannt" "$(docker_ | grep -c 'nicht mehr da .*noch vom 2026-11-01 03:45:00$\|nicht mehr da .*noch vom 2026-11-01 03:45:00|')" 1; WEG_=""; soll "schon öfter: der Zeitpunkt der Docker-Daten zählt" "$(docker_ | grep -c 'noch vom 2026-11-01')" 1
for GEHT_NICHT in "ps -aq" "ps --filter status=running --format {{.ID}} {{.Names}}" "info --format {{.DockerRootDir}}" "network ls -q --filter type=custom"; do soll "Docker, es scheitert: $GEHT_NICHT" "$(docker_ | grep -c 'Die Abfrage brach ab, .*noch vom 2026-11-01')" 1; done
GEHT_NICHT=info; DOCKER="podman version 5"; soll "durch Podman ersetzt: alte Daten werden genannt" "$(docker_ | grep -c 'nicht mehr da oder hat keine Daten mehr, .*noch vom 2026-11-01')" 1
DOCKER_AUS=1; soll "  außer abgewählt" "$(docker_)" "||"; unset DOCKER_AUS; rm "$T/dziel/docker-volumes.tar"; soll "Podman ohne alte Docker-Daten: keine Lücke" "$(docker_)" "||"; unset DOCKER GEHT_NICHT

# Docker zurückholen: nur dorthin, wo Docker selbst seine Daten haben will
dzurueck() { rm -rf "$T/dneu" "$T/volumes"; : > "$T/dstart"; ( S="$T/ds"; L="$T/lesen"; HOME="$T/lesen"; mkdir -p "$S"; command tar cf "$S/docker-volumes.tar" -C "$T/docker/volumes" .; echo "2026-11-01 03:45:00?" > "$S/docker-stand"
  sudo() { "$@"; }; frage() { true; }; offen() { echo "OFFEN $*"; }; titel() { :; }; systemctl() { echo "$*" >> "$T/dstart"; case "$1" in stop) [ -z "${STOPP:-}" ] ;; is-active) [ "${STOPP:-}" = egal ] ;; start) [ -z "${START:-}" ] ;; esac; }
  docker() { case "$*" in --version) echo "$1$WER_" ;; "ps -q") echo "${LAUFEN:-}"; [ -z "${PS:-}" ] ;; *) [ "$GEHT" = ja ] || { [ "$GEHT" = spaet ] && grep -q "^start" "$T/dstart"; } || return 1; echo "$T/dneu" ;; esac; }
  source <(sed -n '/^docker_ort()/,/^# --- 5 Home/p' "$PAKET/wiederherstellen.sh") ) 2>&1; echo "da:$(cat "$T/dneu/volumes/db/a" 2>/dev/null)"; }
WER_=" Docker"; GEHT=ja; soll "Docker zurück, mit ungenauem Zeitpunkt" "$(dzurueck | grep -c '2026-11-01 03:45:00 oder von früher\|^da:x')" 2
GEHT=spaet; soll "läuft noch nicht: wird gestartet" "$(dzurueck | tail -n 1)" "da:x"; GEHT=nein; soll "antwortet gar nicht: nichts entpacken, sondern sagen" "$(dzurueck | grep -c 'OFFEN Docker antwortet nicht\|^da:$') $(grep -c stop "$T/dstart")" "2 0"
GEHT=ja; STOPP=nein; soll "lässt sich nicht anhalten: nichts entpacken, sondern sagen" "$(dzurueck | grep -c 'OFFEN Docker ließ sich nicht anhalten\|^da:$') $([ -e "$T/dneu" ] && echo angelegt) $(tail -n 1 "$T/dstart")" "2  start docker.service"; STOPP=""
LAUFEN=c1; soll "Programme laufen noch: nichts entpacken, nichts anhalten" "$(dzurueck | grep -c 'OFFEN In Docker laufen noch\|^da:$') $(wc -l < "$T/dstart")" "2 0"; LAUFEN=""
PS=kaputt; soll "  auch wenn das unbekannt ist" "$(dzurueck | grep -c 'OFFEN In Docker laufen noch\|^da:$')" 2; PS=""
START=nein; soll "startet danach nicht: Daten da, aber gesagt" "$(dzurueck | grep -c 'OFFEN Docker ließ sich nicht wieder starten\|^da:x$')" 2; START=""
WER_=" podman"; soll "Podman statt Docker: nichts entpacken, sondern sagen" "$(dzurueck | grep -c 'OFFEN Docker-Daten: Docker installieren\|^da:$')" 2

# Listen: "gibt keine" und "ließ sich nicht abfragen" sind zweierlei. Auch eine halbe Antwort mit Fehler zählt nicht
mkdir -p "$T/lz" "$T/lalt"; printf 'anna\tdabei\tanna\t/heim/anna\t1001\t/bin/bash\tAnna\n' > "$T/lalt/weitere-benutzer"; echo alt.service > "$T/lalt/dienste-aktiv"; echo altgruppe > "$T/lalt/gruppen"; echo "alt x" > "$T/lalt/flatpak-quellen"
tar cf "$T/lz/listen.tar" -C "$T/lalt" .; echo "2026-11-01" > "$T/lz/stand"
listen_() { rm -rf "$T/l"; mkdir -p "$T/l"; : > "$T/luecken"; ( L="$T/l"; ZIEL="${LZIEL:-$T/lz}"; W="$T/leer"; WER=ich; HIER="$PAKET"; was="$1"
  hat() { [ "$1" = flatpak ]; }; als() { "$@"; }; antwort() { case "$was" in "$1-leer") ;; "$1-kaputt") return 1 ;; "$1-halb") printf "$2" | head -n 1; return 1 ;; "$1-unsinn") echo "Traceback" ;; *) printf "$2" ;; esac; }
  python3() { antwort benutzer 'bernd\tdabei\tbernd\t/heim/bernd\t1002\t/bin/bash\tBernd\t\ncarl\toffen\t\t/heim/carl\t1003\t/bin/bash\t\t\n'; }
  systemctl() { antwort dienste 'neu.service enabled enabled\nzwei.service enabled enabled\n'; }; id() { antwort id '1000 29 4711\\n'; }
  getent() { case "$2" in 1000) echo ich:x:1000: ;; 29) [ "$was" != id-mittendrin ] || return 3; echo audio:x:29: ;; *) return 2 ;; esac; }
  flatpak() { [ "$1" = remotes ] && { antwort quellen 'flathub url\n'; return; }; :; }
  source <(funktion sammeln.sh vermerken); source <(sed -n '/^vorige_liste()/,/^}/p;/^gruppen_lesen()/,/^fi$/p;/^if hat flatpak/,/^systemctl /p' "$PAKET/sammeln.sh") ) > /dev/null 2>&1
  echo "$(cut -f1 "$T/l/weitere-benutzer" 2>/dev/null | paste -sd ,)|$(paste -sd , "$T/l/dienste-aktiv" 2>/dev/null)|$(paste -sd , "$T/l/gruppen" 2>/dev/null)|$(paste -sd , "$T/l/flatpak-quellen" 2>/dev/null)|$(paste -sd ';' "$T/luecken")"; }
soll "Listen: alles antwortet" "$(listen_ gut)" "bernd|neu.service,zwei.service|ich,audio|flathub url|"; for w in mittendrin halb; do soll "  Gruppen $w gescheitert: keine halbe Liste" "$(listen_ id-$w)" "bernd|neu.service,zwei.service|altgruppe|flathub url|Liste deiner Gruppen (noch vom 2026-11-01 oder von früher)"; done
soll "  keine weiteren Benutzer: leer und keine Lücke" "$(listen_ benutzer-leer)" "|neu.service,zwei.service|ich,audio|flathub url|"
for w in kaputt halb unsinn; do soll "  Benutzer $w: die vorige bleibt, Lücke" "$(listen_ benutzer-$w)" "anna|neu.service,zwei.service|ich,audio|flathub url|Liste der weiteren Benutzer (noch vom 2026-11-01 oder von früher)"; done
for w in kaputt halb; do soll "  Dienste $w: ebenso" "$(listen_ dienste-$w)" "bernd|alt.service|ich,audio|flathub url|Liste der eingeschalteten Dienste (noch vom 2026-11-01 oder von früher)"; done
soll "  Gruppen kaputt: ebenso" "$(listen_ id-kaputt)" "bernd|neu.service,zwei.service|altgruppe|flathub url|Liste deiner Gruppen (noch vom 2026-11-01 oder von früher)"
soll "  Flatpak-Quellen kaputt: ebenso" "$(listen_ quellen-kaputt)" "bernd|neu.service,zwei.service|ich,audio|alt x|Quellen der Flatpak-Programme (noch vom 2026-11-01 oder von früher)"
LZIEL="$T/leer"; soll "  keine vorige: fehlt ganz statt leer" "$(listen_ benutzer-kaputt) $([ -e "$T/l/weitere-benutzer" ] || echo weg)" "|neu.service,zwei.service|ich,audio|flathub url|Liste der weiteren Benutzer (fehlt) weg"; unset LZIEL

# Listen von Modellen und Python-Umgebungen: Was sich nicht lesen lässt, ist eine Lücke
such_() { rm -rf "$T/l" "$T/hh"; mkdir -p "$T/l" "$T/hh/p/lib/python3/site-packages/a-1.dist-info"; echo "version = 3.13" > "$T/hh/p/pyvenv.cfg"; echo x > "$T/hh/m.gguf"; : > "$T/luecken"; ( L="$T/l"; HEIM="$T/hh"; FEHL="$1"
  sed() { if [ "${FEHL_INNEN:-}" = sed ] && [[ "$*" == *pyvenv* ]]; then return 2; fi; command sed "$@"; }
  find() { if [ "${FEHL_INNEN:-}" = dist ] && [[ "$*" == *dist-info* ]]; then return 1; fi; command find "$@" 2>/dev/null; case "$*" in *pyvenv.cfg*|*gguf*) [ -z "$FEHL" ] || { echo "find: $FEHL" >&2; return 1; } ;; esac; }
  source <(funktion sammeln.sh vermerken); source <(sed -n '/^unlesbares()/,/^}/p;/^find "\$HEIM" -xdev/,/^fi$/p' "$PAKET/sammeln.sh") ) 2>/dev/null; echo "$(grep -c gguf "$T/l/modelle-neu-laden") $(grep -c 'a==1\|3.13' "$T/l/python-umgebungen") $(wc -l < "$T/luecken")"; }
soll "Modelle und Python-Umgebungen gelistet" "$(such_ "")" "1 2 0"; soll "  ein Ordner unlesbar: Lücke" "$(such_ "‘$T/hh/x’: Permission denied")" "1 2 2"
soll "  Pakete einer Umgebung nicht abzufragen: Lücke" "$(FEHL_INNEN=dist such_ "")" "1 1 1"; soll "  ihre Version auch" "$(FEHL_INNEN="sed" such_ "" | cut -d' ' -f3)" 1
soll "  inzwischen gelöscht oder fremdes Laufwerk: keine" "$(such_ "‘/x’: No such file or directory") $(such_ "‘/proc’: Permission denied")" "1 2 0 1 2 0"

# fstab und Gruppen zurückholen: "ergänzt" heißt es nur, wenn die Zeile wirklich dasteht
fstab_() { ( W="$T/fw"; T="$T/fw/alt"; L="$T"; rm -rf "$W"; mkdir -p "$W/etc" "$T/sicherung"; printf 'UUID=1 / ext4 defaults 0 1' > "$W/etc/fstab"      # ohne Zeilenende
  printf 'UUID=1 / ext4 defaults 0 1\nUUID=2 /mnt/daten ext4 defaults 0 2\n' > "$T/fstab"; echo "x|/mnt/zwei|y" > "$T/sicherung/laufwerke"; id -gn > "$L/gruppen"; A="$T"; printf 'etc/fstab\netc/sicherung/laufwerke\n' > "$A/inhalt.liste"; cat() { case "$*" in *"${UNLESBAR:-nichts}") return 1 ;; esac; command cat "$@"; }
  source <(funktion wiederherstellen.sh inhalt)
  kaputt="$1"; sudo() { [ "$1" != "$kaputt" ] || return 1; case "$1" in usermod) ;; *) "$@" ;; esac; }; offen() { echo "OFFEN $*"; }; id() { if [ "$1" = -un ]; then echo jemand; else command id "$@"; fi; }
  source <(sed -n '/^  # fstab: nur eigene/,/^  if command -v update-grub/{/update-grub/d;p}' "$PAKET/wiederherstellen.sh"); if [ -n "${2:-}" ]; then source <(sed -n '/^  # fstab: nur eigene/,/^  if command -v update-grub/{/update-grub/d;p}' "$PAKET/wiederherstellen.sh"); fi
  echo "zeilen:$(grep -c . "$W/etc/fstab")" ) 2>/dev/null | paste -sd ' '; }
soll "fstab: ergänzt, auch ohne Zeilenende davor" "$(fstab_ "")" "  fstab ergänzt: /mnt/daten zeilen:2"; soll "  noch einmal: nichts doppelt" "$(fstab_ "" zweimal)" "  fstab ergänzt: /mnt/daten zeilen:2"
soll "  Schreiben scheitert: kein Erfolg gemeldet" "$(fstab_ tee | grep -c 'OFFEN Das Laufwerk /mnt/daten ist nicht.* zeilen:1$') $(fstab_ tee | grep -c ergänzt)" "1 0"
soll "  Ordner scheitert: ebenso" "$(fstab_ mkdir | grep -c 'OFFEN Das Laufwerk /mnt/daten .*OFFEN Der Ordner /mnt/zwei .* zeilen:1$') $(fstab_ mkdir | grep -c ergänzt)" "1 0"
soll "  Gruppe scheitert: steht unter Offen" "$(fstab_ usermod | grep -c 'OFFEN Du bist nicht in der Gruppe')" 1
for w in alt/fstab sicherung/laufwerke alt/gruppen; do soll "  $w nicht lesbar: steht unter Offen" "$(UNLESBAR="$w" fstab_ "" | grep -c "OFFEN Diese Datei ließ sich nicht lesen.*${w#alt/}")" 1; done

# Zurückholen von /usr/local, /opt und /srv: Fehlende Ordner sind kein Fehler, ein volles Laufwerk schon
sudo() { "$@"; }; offen() { echo "OFFEN $1"; }; S="$T/s"; A="$T/a2"; mkdir -p "$S" "$A" "$T/neu"; tar cf "$S/dateien.tar" -C "$W" opt etc
holen_() { ( W="$T/neu"; source <(sed -n '/^  muster=()$/,/^  fi$/p' "$PAKET/wiederherstellen.sh") ); }
soll "alles zurück, nichts offen" "$(holen_) $(ls "$T/neu/opt/a" | paste -sd ' ')" " gross klein paket"
rm -rf "$T/neu/opt"; ( ulimit -f 100; trap '' XFSZ; holen_ ) > "$T/aus" 2>/dev/null; soll "Platz reicht nicht: steht unter Offen" "$(grep -c 'OFFEN Nicht alle eigenen Programme' "$T/aus")" 1
head -c 3000 "$S/dateien.tar" > "$S/k"; mv "$S/k" "$S/dateien.tar"; soll "Sammlung beschädigt: auch" "$(holen_ | grep -c OFFEN)" 2
fi

if [ "$1" = platte ]; then      # Verknüpfungen auf der externen Platte: root schreibt nie an deren Ziel
source <(funktion helfer.sh beilegen); EXT="$T/ext"; mkdir "$EXT" "$T/fremd" "$T/fremd2"; echo Original > "$T/fremd/texte.sh"
beilegen; soll "Anleitung und Sprache liegen bei" "$(ls "$EXT" | paste -sd ' ') $(ls "$EXT/restwell-sprache" | paste -sd ' ')" "LIESMICH.md restwell-sprache wiederherstellen.sh dateien.py haertung.conf rechner.py sprache.py sprachen staendewahl.py texte.sh"
rm -rf "$EXT/restwell-sprache" "$EXT/LIESMICH.md"; ln -s "$T/fremd" "$EXT/restwell-sprache"; ln -s "$T/fremd2" "$EXT/LIESMICH.md"
beilegen; soll "Verknüpfungen: an ihrem Ziel ändert sich nichts" "$(cat "$T/fremd/texte.sh") $(find "$T/fremd" "$T/fremd2" -type f | wc -l)" "Original 1"
soll "sie sind ersetzt" "$([ -L "$EXT/restwell-sprache" ] || [ -L "$EXT/LIESMICH.md" ] || cmp "$EXT/LIESMICH.md" "$PAKET/LIESMICH.md" && echo ja) $(ls -A "$EXT" | wc -l)" "ja 3"
rm -rf "$EXT/restwell-sprache/sprachen"; ln -s "$T/fremd" "$EXT/restwell-sprache/sprachen"; beilegen; soll "auch eine Ebene tiefer" "$(ls "$T/fremd") $(find "$EXT" -type l | wc -l)" "texte.sh 0"
rm -rf "$EXT"; mkdir "$EXT"; mktemp() { [ "$1" != -d ] && command mktemp "$@"; }; beilegen > "$T/aus"; unset -f mktemp
soll "Ordner lässt sich nicht kopieren: das Skript kommt trotzdem mit" "$(ls "$EXT" | paste -sd ' ') $(grep -c restwell-sprache "$T/aus")" "LIESMICH.md wiederherstellen.sh 1"
fi

if [ "$1" = zurueckliste ]; then      # Zurückdrehen: lieber keine Antwort als eine lückenhafte, sonst sähe alles Fehlende neu aus
neu zl; H="$T/heim"; mkdir -p "$H/.config/kate" "$H/Dokumente"; echo a > "$H/.config/kate/x"; echo b > "$H/Dokumente/brief"
command restic backup -q "$H"; ID="$(command restic snapshots --json | python3 -c 'import json,sys; print(json.load(sys.stdin)[-1]["id"])')"
ziel() { :; }; quelle_lesen() { Q_PFAD="$H"; }; LIB="$PAKET"
zweig="$(sed -n '/^  zurueck-liste)/,/;;$/p' dienst.sh)"
liste() { ( eval "case zurueck-liste in $zweig"$'\n'"esac" ) 2>/dev/null; }      # genau der Zweig aus dem Dienst
aus="$(liste zurueck-liste ort "$ID")"; soll "Zurückdrehen: Liste gelesen" "$? $(grep -c 'kate/x"' <<< "$aus")" "0 1"
soll "Listen von damals ohne Vermerk: unbekannt" "$(tail -n 1 <<< "$aus")" '{"listen": {}}'
printf '# Text\n/daten/x\n' > "$TMP/a"; echo /daten/c > "$TMP/container"; NEU_STAND="$ID"; TAG=""; AUSSCHLUSS="$TMP/a"; listen_vermerken system; soll "nicht für den Systemteil" "$(ls "$STATUS_DIR/listen" 2>/dev/null)" ""
listen_vermerken home; command restic tag -q --add unvollstaendig "$ID"; NEUE="$(command restic snapshots --json | python3 -c 'import json,sys; print(json.load(sys.stdin)[-1]["id"])')"
soll "Listen von damals, auch wenn der Stand inzwischen eine andere Kennung hat" "$([ "$NEUE" != "$ID" ] && liste zurueck-liste ort "$NEUE" | tail -n 1)" '{"listen": {"ausschluss.txt": ["/daten/x"], "container.txt": ["/daten/c"]}}'
soll "ein misslungener Vermerk stört die Sicherung nicht" "$(LIB=/gibt/es/nicht; log() { echo "$*" | cut -c1-24; }; listen_vermerken home; echo "$?")" "$(printf 'home: Die benutzten Auss\n0')"
ID="$NEUE"
# Zu welcher Gruppe eine Datei gehörte, überlebt das Auspacken im Dienst, wo alles dem Dienst selbst gehört
andere="$(id -Gn | tr ' ' '\n' | grep -vx "$(id -gn)" | head -n 1)"
if [ -n "$andere" ]; then
  mkdir "$H/.config/kate/o [x]"; echo c > "$H/.config/kate/o [x]/c"; chgrp "$andere" "$H/.config/kate/o [x]" "$H/.config/kate/o [x]/c"; chmod 640 "$H/.config/kate/o [x]/c"
  command restic backup -q "$H"; ID="$(command restic snapshots --json --latest 1 | python3 -c 'import json,sys; print(max(json.load(sys.stdin), key=lambda s: s["time"])["id"])')"
  zweig2="$(sed -n '/^  zurueck-holen)/,/;;$/p' dienst.sh)"; mkdir -p "$T/packen"
  hol() { ( mktemp() { command mktemp -d "$T/probe.XXXX"; }; restic() { command restic "$@" || return; if [ "$1" = restore ]; then chgrp -R "$(id -g)" "$PROBE"; fi; }
    eval "case zurueck-holen in $zweig2"$'\n'"esac" ); }
  plan='{"stand": "'"$ID"'", "zeit": "1.1.", "systemstand": "", "namen": ["Kate"], "pfade": [".config/kate"], "weg": [], "system": [], "groesse": 1, "modus": "exakt", "behalten": []}'
  hol zurueck-holen ort "$ID" .config/kate 2>&1 | ( cd "$T/packen" && HOME="$H" python3 -I "$PAKET/zurueckdrehen.py" auspacken "$plan" > "$T/meldung" 2>&1 )
  soll "Gruppen wie damals, auch bei Ordnern" "$(cd "$T/packen/neu/.config/kate" && stat -c '%G %a' "o [x]/c" x | paste -sd ' ') $(stat -c %G "$T/packen/neu/.config/kate/o [x]")" "$andere 640 $(id -gn) $(stat -c %a "$H/.config/kate/x") $andere"
  rm -rf "$T/packen/neu"; hol zurueck-holen ort "$ID" .config/kate 2>/dev/null | python3 -c 'import json,sys; z=json.loads(sys.stdin.buffer.readline()); z.pop(".config/kate/x"); sys.stdout.buffer.write(json.dumps(z).encode()+b"\n"+sys.stdin.buffer.read())' \
    | ( cd "$T/packen" && HOME="$H" python3 -I "$PAKET/zurueckdrehen.py" auspacken "$plan" > "$T/meldung" 2>&1 ); soll "eine Gruppe fehlt in der Angabe: abgelehnt" "$? $(grep -c 'zu welcher Gruppe .config/kate/x' "$T/meldung")" "1 1"
  rm -rf "$T/packen/neu"; hol zurueck-holen ort "$ID" .config/kate 2>/dev/null | python3 -c 'import json,sys; z=json.loads(sys.stdin.buffer.readline()); z[".config/kate/x"]=["gibtesnicht",int(sys.argv[1])]; sys.stdout.buffer.write(json.dumps(z).encode()+b"\n"+sys.stdin.buffer.read())' "$(getent group "$andere" | cut -d: -f3)" \
    | ( cd "$T/packen" && HOME="$H" python3 -I "$PAKET/zurueckdrehen.py" auspacken "$plan" > "$T/meldung" 2>&1 ); soll "Name der Gruppe gibt es nicht mehr, ihre Nummer gehört heute einer anderen: nachfragen" "$? $(grep -c '^    .config/kate/x' "$T/meldung")" "5 1"
  soll "zu wenig Platz: gar nicht erst holen" "$( ( python3() { [[ "$*" != *passt-hin* ]] && command python3 "$@"; }; hol zurueck-holen ort "$ID" .config/kate 2>&1 >/dev/null ) | cut -c1-41) $(ls -A "$PROBE_ORT" | wc -l)" "ABBRUCH Auf der Systemplatte ist zu wenig 0"
  for erlaubt in false true; do rm -rf "$T/packen/neu"; hol zurueck-holen ort "$ID" .config/kate 2>/dev/null | python3 -c 'import json,sys; z=json.loads(sys.stdin.buffer.readline()); z[".config/kate/x"]=["gibtesnicht",54321]; sys.stdout.buffer.write(json.dumps(z).encode()+b"\n"+sys.stdin.buffer.read())' \
    | ( cd "$T/packen" && HOME="$H" python3 -I "$PAKET/zurueckdrehen.py" auspacken "${plan%\}}, \"fremde_gruppen\": $erlaubt}" > "$T/meldung" 2>&1 ); soll "Gruppe gibt es nicht, erlaubt: $erlaubt" "$? $(grep -c '^    .config/kate/x' "$T/meldung")" "$([ $erlaubt = true ] && echo '0 0' || echo '5 1')"; done
else echo "staende: Gruppen übersprungen, dieser Benutzer hat nur eine"; fi
( python3() { return 1; }; liste zurueck-liste ort "$ID" > /dev/null ); soll "Zurückdrehen: Ordner nicht ermittelt, keine Antwort" "$?" 1
( restic() { [ "$2 $3" != "--no-lock --json" ] || [ "$4" = --recursive ] || { command restic "$@"; return 1; }; command restic "$@"; }; liste zurueck-liste ort "$ID" > /dev/null ); soll "Zurückdrehen: Archiv bricht ab, keine Antwort" "$?" 1
fi

if [ "$1" = platzmangel ]; then      # Der Platz geht mittendrin aus, nicht schon vorher. ulimit -f begrenzt jede Datei, ab da scheitert das Schreiben wie auf einer vollen Platte
source <(funktion dienst.sh koeder_erfassen koeder_ergaenzen koeder_pruefen telegram nachts liste_lesen vorbereiten arbeitsplatz_da platz_fehlt abschluss)
voll() { ( trap '' XFSZ; ulimit -f "${GRENZE:-0}"; "$@" 2>/dev/null ); }; OFFEN=""; FERN=""; alarme() { if [ -e "$T/alarme" ]; then wc -l < "$T/alarme"; else echo 0; fi; }
# Köder: nie eine halbe Liste, sonst wären die übrigen für immer unbewacht
mkdir "$T/k"; for i in 1 2 3; do echo "$i" > "$T/k/$i"; done; KOEDER=("$T/k/1" "$T/k/2" "$T/k/3"); KOEDER_SUMMEN="$T/summen"; HINWEISE=(); n=0
sha256sum() { if [ "$1" != --check ]; then n=$((n + 1)); [ "$n" != 2 ] || return 1; fi; command sha256sum "$@"; }
koeder_erfassen; soll "Köder: keine halbe Liste, mit Hinweis" "$([ -e "$T/summen" ] || echo keine) ${#HINWEISE[@]} $(find "$T" -maxdepth 1 -name 'summen*' | wc -l)" "keine 1 0"
unset -f sha256sum
for was in mktemp sync mv; do ( eval "$was() { return 1; }"; HINWEISE=(); koeder_erfassen; soll "  $was scheitert: gesagt, kein Rest" "$(grep -c 'fehlt dieser Teil des Schutzes' <<< "${HINWEISE[*]}") $(find "$T" -maxdepth 1 -name 'summen*' | wc -l)" "1 0" ) || exit 1; done
koeder_pruefen; echo anders > "$T/k/3"; koeder_pruefen; soll "  der nächste Lauf holt es nach und bemerkt den dritten" "$(alarme)" 1
# Ein Köder fehlte beim ersten Erfassen und kommt später, einer wird erst später eingetragen: Beide werden ab dann überwacht, und keine vorhandene Prüfsumme ändert sich dabei
rm "$T/summen" "$T/alarme" "$T/k/2"; koeder_pruefen > /dev/null; vorher="$(cat "$T/summen")"; soll "Köder fehlt beim Erfassen: die übrigen sind da" "$(wc -l < "$T/summen")" 2
echo 2 > "$T/k/2"; echo 4 > "$T/k/mit Leer"; KOEDER+=("$T/k/mit Leer"); koeder_pruefen; soll "  später da: dazugekommen, die anderen unverändert" "$(wc -l < "$T/summen") $([[ "$(cat "$T/summen")" == "$vorher"* ]] && echo gleich) $(alarme)" "4 gleich 0"
koeder_pruefen; soll "  nur einmal" "$(wc -l < "$T/summen")" 4; rm "$T/k/2"; koeder_pruefen > /dev/null; soll "  verschwindet er jetzt, gibt es Alarm" "$(alarme)" 1
echo anders > "$T/k/1"; echo 5 > "$T/k/5"; KOEDER+=("$T/k/5"); koeder_pruefen > /dev/null; soll "  ist einer verändert, wird nichts ergänzt und nichts gutgeheißen" "$(wc -l < "$T/summen") $(alarme)" "4 2"
# Telegram braucht keinen freien Platz
TELEGRAM_KONF="$T/tg"; printf 'TELEGRAM_TOKEN=x\nTELEGRAM_CHAT=1\n' > "$T/tg"; TELEGRAM_OFFEN="$T/tg-offen"; tg_aufruf() { if [[ " $* " == *" text@- "* ]]; then cat >&5; else echo "aus einer Datei" >&5; fi; }
soll "Telegram: die Nachricht kommt an" "$( { voll telegram "ALARM: Test" > /dev/null; } 5>&1)" "ALARM: Test"
( tg_aufruf() { cat > /dev/null; return 1; }; log() { echo "$1"; }; soll "  ohne Netz: wird aufgehoben" "$(telegram x | grep -c 'später nachgereicht') $(wc -l < "$T/tg-offen")" "1 1"
  rm "$T/tg-offen"; soll "  ohne Netz und ohne Platz: nichts versprochen" "$(voll telegram x | grep -c 'wird nicht nachgereicht')" 1 ) || exit 1; rm -f "$T/tg-offen"
# Was restic zur Liste der Stände sagt, geht nicht verloren
( restic() { if [ "$1" = check ]; then echo "Fatal: repository contains errors"; return 1; elif [ "$1" = cat ]; then printf '{"id": "%064d"}' 7; elif [ "$1" = snapshots ]; then echo 'Ignoring "abc": kaputt' >&2; echo '[]'; fi; }
  RESTIC_REPOSITORY="$T"; EXTERN_NAME=platte; INNEN=""; voll staende_lesen > /dev/null; soll "Lücke in der Liste der Stände fällt auf" "$?" 2
  printf '%064d\n' 7 > "$T/archiv-extern-platte"; schon="$(declare -f ablegen)"; ablegen() { [ ! -e "$T/einmal" ] || return 1; echo x > "$1"; echo > "$T/einmal"; }      # ab dem Beginn der Prüfung ist kein Platz mehr
  archiv_pruefen > /dev/null; soll "Schaden im Archiv fällt auf und ist gemerkt" "$? $([ -e "$T/beschaedigt" ] && echo gemerkt)" "1 gemerkt"; eval "$schon" ) || exit 1; rm -f "$T"/beschaedigt "$T/einmal"
# Nicht festzustellen, ob etwas zuletzt dabei war: Lücke, kein „gab es nie“
( TMP="$T"; staende_lesen() { echo '[]'; }; echo "$T/weg" > "$T/cloud.txt"; : > "$T/cloud"; LUECKE=""; cloud_luecken; soll "war nie dabei: nur ein Hinweis" "$LUECKE" ""
  zuletzt_dabei() { return 1; }; LUECKE=""; cloud_luecken; soll "nicht festzustellen: Lücke" "$LUECKE" cloud ) || exit 1
# Sehr viele fehlen zugleich, mehr als in eine Pipe passt. Das darf nicht wie „nur die Vorlage“ aussehen
( TMP="$T"; staende_lesen() { echo '[]'; }; fehlende_suchen() { mapfile -t WEG < <(printf '/daten/ein/eigener/ordner/%s\n' {1..5000}); }; : > "$T/container"; LUECKE=""; UNVOLL=""; HINWEISE=(); liste_luecken container container.txt
  soll "5000 ausgewählte Dateien fehlen: unvollständig" "$LUECKE$UNVOLL" "container container " ) || exit 1
# Arbeitslisten: abgeschnitten oder leer wird nicht gesichert. Gemeldet wird einmal am Tag, der Takt holt es nach
TMP="$T/w"; mkdir "$TMP"; melden() { echo "$1" >> "$T/gemeldet"; }; fremde_mounts() { :; }; : > "$T/ausschluss.txt"; : > "$T/trotzdem-sichern.txt"; for i in {1..40}; do f="$T/k/$(printf '%060d' "$i")"; : > "$f"; echo "$f"; done > "$T/container.txt"
python3() { if [[ "$*" == *benutzer.py\ ausschluss* ]]; then cat "${@: -1}"; else command python3 "$@"; fi; }
OFFEN="$T/offen"; vorbereiten; soll "genug Platz: alle Einträge" "$? $(wc -l < "$TMP/container")" "0 40"
GRENZE=2 voll vorbereiten; soll "Platz geht mitten in der Liste aus: nicht gesichert, vorgemerkt, gemeldet" "$? $([ "$(wc -l < "$TMP/container")" -lt 40 ] && echo abgeschnitten) $([ -e "$T/offen" ] && echo vorgemerkt) $(paste -sd , "$T/gemeldet")" "1 abgeschnitten vorgemerkt fehler"
GRENZE=2 voll vorbereiten; soll "  derselbe Tag: nicht noch einmal gemeldet" "$? $(wc -l < "$T/gemeldet")" "1 1"; vorbereiten; GRENZE=2 voll vorbereiten; soll "  ging es zwischendurch: neu gemeldet" "$(wc -l < "$T/gemeldet")" 2
GRENZE=2 voll liste_lesen container.txt > "$T/kurz"; soll "  abgeschnitten heißt gescheitert" "$? $([ "$(wc -l < "$T/kurz")" -lt 40 ] && echo kurz)" "1 kurz"
( liste_lesen() { [ "$1" != trotzdem-sichern.txt ]; }; vorbereiten ); soll "  nur für einen Augenblick kein Platz: auch nicht gesichert" "$?" 1
# Jede Liste einzeln: halb geschrieben und gescheitert, gleich danach ist wieder Platz
halb_() { ( eval "$1() { $2; }"; vorbereiten ) 2>/dev/null; echo "$?"; }
soll "  Container" "$(halb_ liste_lesen '[ "$1" != container.txt ] || { echo /x; return 1; }')" 1
soll "  eigene Ausschlüsse" "$(halb_ cat 'command cat "$@"; [[ "$*" != *ausschluss.txt ]]')" 1
soll "  Ausschlüsse der anderen Benutzer" "$(halb_ python3 'echo /x; return 1')" 1
soll "  fremde Laufwerke" "$(halb_ fremde_mounts 'echo /x > "$TMP/fuse"; return 1')" 1
( netz_mounts() { echo /x; return 1; }; eval "$(grep '^  netz_mounts ' "$PAKET/dienst.sh")" ) 2>/dev/null; soll "  Netzordner vor der Cloudsicherung" "$?" 1
rm -f "$T/offen" "$T/gemeldet" "$T/wartet-platz"; ( OFFEN="$T/gibtesnicht/offen"; melden() { echo "$2" > "$T/gesagt"; }; platz_fehlt ); soll "Merkzettel nicht anzulegen: kein Versprechen, von selbst nachzuholen" "$(grep -c 'von selbst' "$T/gesagt") $(grep -c 'danach noch einmal' "$T/gesagt")" "0 1"
: > "$T/container.txt"; GRENZE=20 voll vorbereiten; soll "  Listen passten noch, danach ist Schluss: auch nicht" "$?" 1; TMP=/dev/null/fehlt; (vorbereiten) 2>/dev/null; soll "  gar kein Arbeitsordner: auch nicht" "$?" 1; TMP="$T"
# Nach der Sicherung: Der vorige Zeitpunkt bleibt lesbar stehen, und eine lückenhafte sieht nicht vollständig aus
echo vorher > "$T/zuletzt-x"; gemeldet=""; melden() { gemeldet="$2"; }; gesichert_vermerken() { :; }; mktemp() { return 1; }; FEHLER=(); HINWEISE=(); UNVOLL=" home "; abschluss Probe x
soll "Zeitpunkt nicht zu merken: der vorige bleibt, mit Hinweis" "$(cat "$T/zuletzt-x") $(grep -c 'Zeitpunkt nicht merken' <<< "$gemeldet")" "vorher 1"; UNVOLL=""; abschluss Probe x; soll "  auch wenn nichts fehlt" "$(cat "$T/zuletzt-x")" vorher; UNVOLL=" home "; unset -f mktemp
abschluss Probe x; soll "  sonst beides gemerkt" "$([ "$(zuletzt x)" != vorher ] && echo neu) $(teilweise x)" "neu  home "
UNVOLL=""; abschluss Probe x; soll "  danach vollständig" "$(teilweise x)" ""; echo vorher > "$T/zuletzt-x"; echo " alt " > "$T/teilweise-x"; soll "  Angaben einer älteren Fassung gelten weiter" "$(zuletzt x)$(teilweise x)" "vorher alt "; rm -f "$T/teilweise-x"
# Zielplatte wirklich voll, mit echtem restic: Danach sind alle früheren Stände noch da, auch wenn die Aufbewahrung sie sonst entfernt hätte
neu echtvoll; for i in 1 2 3; do command restic backup -q --host "$RECHNER" --tag home --time "2025-01-0$i 10:00:00" "$Q"; done; command restic backup -q --host "$RECHNER" --tag home-teil "$Q"; head -c 6000000 /dev/urandom > "$Q/gross"
n="$(zahl)"; ( trap '' XFSZ; ulimit -f 1000; HINWEISE=(); FEHLER=(); MERKEN_KAPUTT=""; ZWISCHEN_FERTIG=(home); sichern home "$Q"; aufraeumen x --keep-last 1; printf '%s\n' "${#FEHLER[@]}" > "$T/anzahl" ) > /dev/null 2>&1; soll "Sicherung scheitert an der vollen Platte: kein Stand gelöscht, auch kein Zwischenstand" "$(cat "$T/anzahl") $(zahl)" "1 $n"
ZWISCHEN_FERTIG=(home); HINWEISE=(); FEHLER=(); MERKEN_KAPUTT=""; UNVOLL=""; rm "$Q/gross"; aufraeumen x --keep-last 1; soll "  ohne Fehler räumt es wie eingestellt auf" "$(zahl)" 1
neu zielvoll; da_=1200; df() { printf 'Avail\n %s\n' "$da_"; }; echt_="$(declare -f restic)"; restic() { if [ "$1" = backup ]; then echo "$sagt" >&2; return 1; fi; command restic "$@"; }
grund() { da_="$1"; sagt="$2"; FEHLER=(); sichern home "$Q" > /dev/null; echo "$(grep -c 'kein Platz mehr frei' <<< "${FEHLER[*]}") $(grep -c 'ging der Platz aus' <<< "${FEHLER[*]}") $(grep -c 'Vielleicht liegt es am Platz' <<< "${FEHLER[*]}")"; }
soll "Archivplatte voll: verständlich gesagt" "$(grund 1200 "Fatal: write $RESTIC_REPOSITORY/data/ab/x: no space left on device")" "1 0 0"; soll "  Platz fehlt woanders, oder eine Grenze ist erreicht" "$(grund 900000 'Fatal: write /tmp/x: no space left on device') $(grund 1200 'Fatal: write /tmp/x: no space left on device') $(grund 1200 'write x: disk quota exceeded') $(grep -c Quota <<< "${FEHLER[*]}")" "0 1 0 0 1 0 0 0 0 0"; grund 1200 "write x: disk quota exceeded" > /dev/null; soll "  eine Quota heißt auch so" "$(grep -c Quota <<< "${FEHLER[*]}")" 1
soll "  wenig Platz, aber ein anderer Fehler: nur als Möglichkeit" "$(grund 199999 'Fatal: read-only file system')" "0 0 1"; soll "  genug Platz, anderer Fehler: davon kein Wort" "$(grund 200001 'Fatal: read-only file system')" "0 0 0"; eval "$echt_"; FALL=kaputt
unset -f df; FEHLER=(); sichern home "$Q"; soll "  anderer Fehler: wie bisher" "$(grep -c 'restic-Fehler 1' <<< "${FEHLER[*]}")" 1
fi

if [ "$1" = sammelplatz ]; then      # Der Platz geht beim Einsammeln des Systems aus. sammeln.sh läuft hier ganz, in einer kleinen nachgestellten Welt
mkdir -p "$T/p" "$T/bin" "$T/w/etc" "$T/w/opt/a" "$T/w/srv" "$T/heimat"; cp -r "$PAKET/." "$T/p/"; for i in {1..30}; do echo "wert $i" > "$T/w/etc/datei$i"; done; head -c 30000 /dev/urandom > "$T/w/opt/a/programm"
# Nur diese Programme gibt es dort, vor allem kein echtes Docker
for c in bash cp awk sed grep find sort xargs cut paste tail head cat mkdir mktemp rm mv ln cmp tar date df du stat sync flock uname lsblk getent id sleep timeout python3 basename dirname readlink comm tr wc chmod; do ln -s "$(type -P "$c")" "$T/bin/$c"; done
stub() { printf '#!/bin/bash\n%s\n' "$2" > "$T/bin/$1"; chmod +x "$T/bin/$1"; }
stub apt-mark 'for i in {1..200}; do echo "paket$i"; done'; stub dpkg-query 'case "$1" in -W) for i in {1..200}; do printf "paket%s\t1\tinstall ok installed\n" "$i"; done ;; esac'; stub apt 'echo "Listing..."'; stub systemctl 'echo "neu.service enabled enabled"'
sed -e '/^\[ "\$(id -u)" -eq 0 \]/d' -e "s#^HEIM=.*#HEIM='$T/heimat'#" "$PAKET/sammeln.sh" > "$T/p/sammeln.sh"
SA="$T/w/var/lib/sicherung-system"; mkdir -p "$SA"
sammeln_() { ( trap '' XFSZ; if [ -n "$1" ]; then ulimit -f "$1"; fi; PATH="$T/bin" WURZEL="$T/w" bash "$T/p/sammeln.sh" "$(id -un)" 2>&1 ) | cat > "$T/ausgabe"; return "${PIPESTATUS[0]}"; }
inhalt_() { ( cd "$SA/fertig" && for f in listen dateien deb; do tar tf "$f.tar" | sort; done; tar xOf listen.tar ./apt-manuell ./apt-alle ./dienste-aktiv; cat luecken ) 2>&1 | sha256sum; }
mkdir "$SA/lauf.rest"; echo viel > "$SA/lauf.rest/docker-volumes.tar"; sammeln_ ""; rc=$?; soll "mit genug Platz: gesammelt, Lücken genannt, Reste eines Stromausfalls weg" "$rc $(grep -c . "$SA/fertig/luecken") $(find "$SA" -name 'lauf.*' | wc -l) $([ -e "$SA/fehler" ] || echo ohne)" "0 1 0 ohne"
ganz="$(inhalt_)"; echo "neu" > "$T/w/etc/datei31"; gut=0; alt=0; falsch=""
for g in 0 1 2 3 4 6 8 10 12 16 20 24 32 48 64 80 96 128 400; do      # Kilobyte, ab denen keine Datei mehr wächst
  vorher="$(cat "$SA/fertig/stand") $(inhalt_)"; rm -f "$SA/fehler"; if sammeln_ "$g"; then
    gut=$((gut + 1)); if [ "$(tar tf "$SA/fertig/dateien.tar" | grep -c datei31)" = 0 ] || [ "$(grep -c . "$SA/fertig/luecken")" != 1 ] || [ "$(tar xOf "$SA/fertig/listen.tar" ./apt-alle | wc -l)" != 200 ]; then falsch+=" $g:halb"; fi
    rm -rf "$SA/fertig"; rm "$T/w/etc/datei31"; sammeln_ ""; [ "$(inhalt_)" = "$ganz" ] || falsch+=" $g:danach"; echo neu > "$T/w/etc/datei31"
  else alt=$((alt + 1)); [ "$(cat "$SA/fertig/stand") $(inhalt_)" = "$vorher" ] || falsch+=" $g:verändert"; [ -e "$SA/fehler" ] || falsch+=" $g:stumm"; fi
  [ -z "$(find "$SA" -name 'lauf.*' -type d)" ] || falsch+=" $g:Rest"
done
soll "Platz geht an $((gut + alt)) Stellen aus: immer ganz das Alte oder ganz das Neue" "$falsch $([ "$alt" -gt 5 ] && [ "$gut" -gt 0 ] && echo beides)" " beides"
# Eine Liste bricht mittendrin ab, danach geht alles wieder
cp "$T/bin/dpkg-query" "$T/dpkg-ganz"; vorher="$(cat "$SA/fertig/stand") $(inhalt_)"; stub dpkg-query 'if [ "$1" = -W ]; then printf "paket1\t1\tinstall ok installed\n"; exit 1; fi'
sammeln_ ""; soll "halbe Paketliste: die vorige Sammlung bleibt" "$? $([ "$(cat "$SA/fertig/stand") $(inhalt_)" = "$vorher" ] && echo alt)" "1 alt"; cp "$T/dpkg-ganz" "$T/bin/dpkg-query"
# Nur ein einzelner Eintrag ließ sich nicht schreiben, danach war wieder Platz
sed 's#^vermerken() {.*#&\n  if [ "$1" = luecken ]; then set -- x/gibtesnicht "$2"; fi#' "$T/p/sammeln.sh" > "$T/p/einmal.sh"; vorher="$(cat "$SA/fertig/stand")"; sleep 1.1
( PATH="$T/bin" WURZEL="$T/w" bash "$T/p/einmal.sh" "$(id -un)" ) > "$T/ausgabe" 2>&1; soll "eine Lücke nicht zu vermerken: die vorige Sammlung bleibt" "$? $([ "$(cat "$SA/fertig/stand")" = "$vorher" ] && echo alt) $(grep -c 'was in der neuen Sammlung fehlt' "$T/ausgabe")" "1 alt 1"
# Schon vorher absehbar zu wenig Platz: gar nicht erst volllaufen lassen, und der Benutzer erfährt den Grund
rm "$T/bin/df"; stub df 'printf "Avail\n400000\n"'; sammeln_ ""; soll "zu wenig Platz: nicht angefangen" "$? $(grep -c 'zu wenig Platz' "$T/ausgabe") $(grep -cx platz "$SA/fehler")" "1 1 1"
soll "  der Bericht nennt den Grund" "$(SYSTEMTEIL="$SA/fertig"; EXTERNE=(); HINWEISE=(); source <(funktion dienst.sh erinnern); erinnern; grep -c 'zu wenig Platz frei' <<< "${HINWEISE[*]}")" 1
rm "$T/bin/df"; ln -s "$(type -P df)" "$T/bin/df"; sammeln_ ""; soll "  danach geht es wieder" "$? $([ -e "$SA/fehler" ] || echo ohne)" "0 ohne"
# Eine Sicherung liest die vorige Sammlung noch, zum Beispiel ein langer Upload. Inzwischen hat sich etwas geändert: Es bleibt die vorige, und das wird gesagt, bis es wieder klappt
vorher="$(cat "$SA/fertig/stand") $(inhalt_)"; echo B > "$T/w/etc/datei1"; exec 15>> "$SA/sperre"; flock -s 15; export SPERRE_WARTEN=1; sammeln_ "" 15>&-; rc=$?; unset SPERRE_WARTEN
soll "vorige Sammlung wird gerade gelesen: kein Erfolg, die vorige bleibt ganz" "$rc $([ "$(cat "$SA/fertig/stand") $(inhalt_)" = "$vorher" ] && echo alt) $(grep -cx belegt "$SA/fehler")" "1 alt 1"; exec 15>&-
bericht_() { SYSTEMTEIL="$SA/fertig"; EXTERNE=(); HINWEISE=(); source <(funktion dienst.sh erinnern); erinnern; echo "${HINWEISE[*]}"; }
touch -d "2026-12-24 04:00" "$SA/fertig/stand"; soll "  der Bericht sagt, von wann die gesicherten sind" "$(bericht_ | grep -c 'nicht erneuern.*vom 24.12.2026 04:00')" 1
# Diese Sammlung wird jetzt mit einem frischen Home gesichert (echtes restic) und zum Zurückholen ausgewählt: Es wird der alte Inhalt gesichert, und die Auswahl nennt sein Alter
auswahl_() { ( LISTE="$(command restic snapshots --json)"; STAND=""; QUELLE=home; frage() { return 0; }; source <(sed -n '/^AUSWAHL=/,/^done      # Stände gewählt/p' "$PAKET/wiederherstellen.sh") ); }
neu belegt; mkdir -p "$T/tmp"; TMP="$T/tmp"; : > "$TMP/ausnahmen"; : > "$TMP/container"; SYSTEMTEIL="$SA/fertig"; SYSTEMSPERRE="$SA/sperre"; ZIELNAME=platte; lang="$(date -d '3 days ago' '+%d.%m.%Y %H:%M')"; touch -d '3 days ago' "$SA/fertig/stand"
sichern home "$Q" > /dev/null; systemteil sichern > /dev/null; id_="$(command restic snapshots --json --tag system | python3 -c 'import json,sys; print(json.load(sys.stdin)[0]["id"])')"
soll "  gesichert ist die vorige Sammlung" "$(command restic dump "$id_" "$SA/fertig/dateien.tar" | tar xOf - etc/datei1)" "wert 1"
auswahl_ > "$T/gewaehlt"; soll "  beim Zurückholen: Datum des Einsammelns und Warnung" "$(grep -c "darin am $lang" "$T/gewaehlt") $(grep -c 'deutlich älter als das gewählte Home' "$T/gewaehlt")" "1 1"
SYSTEMTEIL="$T/keiner"; TMP="$T"
sammeln_ ""; soll "  danach geht es wieder, mit dem Neuen" "$? $([ -e "$SA/fehler" ] || echo ohne) $(tar xOf "$SA/fertig/dateien.tar" etc/datei1) $(bericht_)" "0 ohne B "; echo "wert 1" > "$T/w/etc/datei1"
# Docker mit zu vielen Daten für die Platte: nichts anhalten, als Lücke nennen
mkdir -p "$T/dv/volumes/db"; echo x > "$T/dv/volumes/db/a"; stub docker 'echo "$*" >> "'"$T"'/docker-aufrufe"; case "$*" in --version) echo Docker ;; "info --format"*) echo "'"$T"'/dv" ;; "ps --filter"*) echo "c1 datenbank" ;; esac'
rm "$T/bin/du"; stub du 'if [[ "$*" == *--apparent-size* ]]; then printf "999999999999\tx\n"; else printf "1\tx\n"; fi'; sammeln_ ""; soll "Docker-Daten passen nicht: nichts angehalten, Lücke" "$? $(grep -c '^pause' "$T/docker-aufrufe") $(grep -c 'Docker: .*zu wenig Platz' "$SA/fertig/luecken")" "0 0 1"
rm "$T/bin/du"; ln -s "$(type -P du)" "$T/bin/du"; sammeln_ ""; soll "  passen sie: eingesammelt" "$? $(grep -c '^pause' "$T/docker-aufrufe") $(grep -c Docker "$SA/fertig/luecken") $(tar xOf "$SA/fertig/docker-volumes.tar" ./db/a)" "0 1 0 x"; rm "$T/bin/docker"
# Von Hand installierte Pakete: Das halbe eines gescheiterten Versuchs bekommt nie den Namen des nächsten
stub apt 'echo "Listing..."; echo "aaa/x 1"; echo "bbb/x 1"'; stub dpkg-query 'case "$*" in *Architecture*) [ ! -e "'"$T"'/abfrage-kaputt" ] || exit 1; printf "installed 1_all" ;; -W*) printf "aaa\t1\tx\n" ;; esac'; stub dpkg-deb 'grep -q ganz "$2"'
stub dpkg-repack 'if [ "$1" = aaa ]; then for i in {1..30}; do echo halb > "$i.deb"; done; exit 1; fi; for f in *; do if [ -e "$f" ]; then exit 1; fi; done; echo "ganz $1" > "$1.deb"'; sammeln_ ""; soll "Paket: halbes verworfen und als Lücke genannt, das nächste richtig" "$? $(ls "$SA/deb") $(cat "$SA"/deb/*) $(grep '^Paket' "$SA/fertig/luecken")" "0 bbb_1_all.deb ganz bbb Paket aaa"
touch "$T/abfrage-kaputt"; sammeln_ ""; soll "  Abfrage scheitert: die Kopie bleibt, beide sind Lücken" "$? $(tar tf "$SA/fertig/deb.tar" | grep deb) $(grep -c '^Paket' "$SA/fertig/luecken")" "0 ./bbb_1_all.deb 2"; rm "$T/abfrage-kaputt"
mkdir -p "$T/w/etc/sicherung"; echo "Paket aaa" > "$T/w/etc/sicherung/system-ausnahmen.txt"; sammeln_ ""; soll "  ausdrücklich abgewählt: keine Lücke" "$? $(grep -c '^Paket' "$SA/fertig/luecken")" "0 0"; rm "$T/w/etc/sicherung/system-ausnahmen.txt"
mv "$T/bin/dpkg-repack" "$T/weg-repack"; sammeln_ ""; soll "  dpkg-repack fehlt: Lücke" "$? $(grep '^Paket' "$SA/fertig/luecken")" "0 Paket aaa"; mv "$T/weg-repack" "$T/bin/dpkg-repack"
stub dpkg-repack 'echo halb > "$1.deb"'; rm "$SA"/deb/*; sammeln_ ""; soll "  abgeschnitten, obwohl Erfolg gemeldet: auch nicht" "$? $(find "$SA/deb" -type f | wc -l) $(grep -c '^Paket' "$SA/fertig/luecken")" "0 0 2"
stub apt 'echo "Listing..."'
# Wie viel Docker braucht, muss feststehen, bevor etwas angehalten wird
stub docker 'echo "$*" >> "'"$T"'/docker-aufrufe"; case "$*" in --version) echo Docker ;; "info --format"*) echo "'"$T"'/dv" ;; "ps --filter"*) echo "c1 datenbank" ;; esac'
for was in 'echo "du: x: Permission denied" >&2; printf "5\tx\n"; exit 1' 'exit 1' 'true'; do rm -f "$T/docker-aufrufe" "$T/bin/du"; stub du "$was"; sammeln_ ""; soll "Platzbedarf von Docker unbekannt: nichts angehalten, Lücke" "$? $(grep -c '^pause' "$T/docker-aufrufe") $(grep -c 'nicht feststellen' "$SA/fertig/luecken")" "0 0 1"; done
stub du 'echo "du: x: No such file or directory" >&2; printf "5\tx\n"; exit 1'; sammeln_ ""; soll "  nur etwas gerade Gelöschtes: geht" "$? $(grep -c 'Docker' "$SA/fertig/luecken")" "0 0"; rm "$T/bin/du" "$T/bin/docker"; ln -s "$(type -P du)" "$T/bin/du"
# Zwei Läufe zugleich: Der zweite rührt nichts an
stub systemctl ': > "'"$T"'/mitten"; sleep 2; echo "neu.service enabled enabled"'; rm -f "$T/mitten"; ( sammeln_ "" ) & p=$!; for _ in {1..200}; do [ ! -e "$T/mitten" ] || break; sleep .05; done
bild() { find "$SA" -printf '%p %i %s %T@\n' | sort; }; vorher="$(bild)"; ( PATH="$T/bin" WURZEL="$T/w" SAMMELN_WARTEN=0 bash "$T/p/sammeln.sh" "$(id -un)" ) > "$T/zweiter" 2>&1; rc=$?; nachher="$(bild)"
soll "zweiter Lauf gleichzeitig: endet, ändert nichts" "$rc $([ "$vorher" = "$nachher" ] && echo gleich) $(grep -c 'gerade schon ein' "$T/zweiter")" "1 gleich 1"; wait "$p"; soll "  der erste wird fertig" "$?" 0; stub systemctl 'echo "neu.service enabled enabled"'
# Hart beendet: Das erfährt der Benutzer, und die Reste sind beim nächsten Mal als Erstes weg
gemeldet_() { ( SYSTEMTEIL="$SA/fertig"; EXTERNE=(); HINWEISE=(); source <(funktion dienst.sh erinnern); erinnern; echo "${HINWEISE[*]}" ); }
date > "$SA/fehler-vorab"; mkdir "$SA/lauf.rest" "$SA/neu"; echo halb > "$SA/neu/dateien.tar"; soll "hart beendet: gesagt" "$(gemeldet_ | grep -c 'wurde unterbrochen')" 1
( exec 6< "$SA"; flock 6; gemeldet_ ) > "$T/aus"; soll "  nicht, solange noch gesammelt wird" "$(cat "$T/aus")" ""
stub mktemp 'if [ -e "'"$SA"'/lauf.rest" ] || [ -e "'"$SA"'/neu" ]; then echo "Reste noch da" >&2; exit 1; fi; exec "'"$(type -P mktemp)"'" "$@"' 2>/dev/null; sammeln_ ""; soll "  Reste weg, bevor etwas Neues angelegt wird" "$? $(grep -c 'Reste noch da' "$T/ausgabe")" "0 0"; soll "  danach kein Hinweis mehr" "$(gemeldet_)" ""
# Austausch: Was gilt, entscheidet, welcher Ordner wo liegt, nicht allein der Rückgabewert
cp "$T/p/dateien.py" "$T/dateien-ganz.py"; stand_() { cat "$SA/fertig/stand"; }; da_() { ( cd "$SA" && echo fertig neu alt | tr ' ' '\n' | while read -r x; do if [ -s "$x/stand" ]; then echo "$x"; fi; done | paste -sd ' ' ); }
nach_tausch() { { cat "$T/dateien-ganz.py"; printf '_echt = umbenennen\ndef umbenennen(*a):\n%b\n' "$1"; } > "$T/p/dateien.py"; echo "$RANDOM" > "$T/w/etc/datei1"; sleep 1.1; vorher="$(stand_)"; sammeln_ ""; }
nach_tausch '    _echt(*a)\n    raise OSError(5, "fsync")'; soll "getauscht, aber nicht festgeschrieben: neu gilt, beide da, Fehler" "$? $([ "$(stand_)" != "$vorher" ] && echo neu) $(da_)" "1 neu fertig neu"
nach_tausch '    raise OSError(5, "vorher")'; soll "nicht getauscht: alt gilt, beide da, Fehler" "$? $([ "$(stand_)" = "$vorher" ] && echo alt) $(da_)" "1 alt fertig neu"
nach_tausch '    raise Problem("kann es nicht")'; soll "Dateisystem kann nicht tauschen: neu gilt, aufgeräumt" "$? $([ "$(stand_)" != "$vorher" ] && echo neu) $(da_)" "0 neu fertig"
nach_tausch '    _echt(*a)\n    raise Problem("doch getauscht")'; soll "  unstimmige Antwort: beide bleiben" "$? $(da_)" "1 fertig neu"
cp "$T/dateien-ganz.py" "$T/p/dateien.py"; rm -r "$SA/neu"; mv "$SA/fertig" "$SA/alt"; sammeln_ ""; soll "zwischen den Umbenennungen ausgegangen: geht weiter, auch die alten Docker-Daten sind noch da" "$? $(da_) $(tar xOf "$SA/fertig/docker-volumes.tar" ./db/a)" "0 fertig x"
# Listen zum Nachsehen: ganz oder gar nicht
mv "$T/bin/awk" "$T/awk-echt"; stub awk 'case "$*" in *NR==FNR*) printf "kate.desk"; exit 1 ;; esac; exec "'"$T"'/awk-echt" "$@"'; sammeln_ ""; soll "Zuordnung der Programme nur halb: fehlt und ist eine Lücke" "$? $(tar tf "$SA/fertig/listen.tar" | grep -c programme) $(grep -c '^Zuordnung' "$SA/fertig/luecken")" "0 0 1"
fi
