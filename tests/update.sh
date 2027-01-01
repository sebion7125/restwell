#!/usr/bin/env bash
# Update suchen und installieren, mit nachgestellter Adresse und Attrappe statt install.sh. Ohne root, ohne Netz.
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")/.." || exit 1
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT; rc=0
soll() { if [[ "$2" == *"$3"* ]]; then echo "ok $1"; else echo "FEHLER $1: erwartet \"$3\", bekommen: $2"; rc=1; fi; }
nicht() { if [[ "$2" != *"$3"* ]]; then echo "ok $1"; else echo "FEHLER $1: \"$3\" kommt vor"; rc=1; fi; }
mkdir -p "$T/lib/paket" "$T/web/x-main/paket"
cp paket/update.py paket/sprache.py "$T/lib/"
echo "Fassung 19 (Testversion 13), Stand 1.1.2027" > "$T/lib/paket/fassung"
P="$T/web/x-main/paket"; touch "$P/einrichten.sh"
echo "touch '$T/gelaufen'; exit 7" > "$P/install.sh"
printf '# Ä\n\n## Fassung 19\n- fertig\n\n## Fassung 19 (Testversion 14)\n- vierzehn\n\n## Fassung 19 (Testversion 13)\n- dreizehn\n' > "$P/AENDERUNGEN.md"
export UPDATE_QUELLE="file://$T/neu.tar.gz"
packen() { echo "$1, Stand 2.1.2027" > "$P/fassung"; tar czf "$T/neu.tar.gz" -C "$T/web" x-main; }
u() { python3 -I "$T/lib/update.py" "$@" 2>&1; }

soll "Fassung" "$(u fassung)" "Restwell 19 (Testversion 13)"
packen "Fassung 19 (Testversion 13)"; soll "gleich" "$(u < /dev/null)" "nichts Neueres"
packen "Fassung 19 (Testversion 9)"; soll "älter" "$(u < /dev/null)" "nichts Neueres"
packen "Fassung 19"; a="$(u suchen)"
soll "fertige Fassung ist neuer als ihre Testversion" "$a" '"vorhanden": true'
soll "alle Änderungen dazwischen" "$a" vierzehn; nicht "nicht die schon installierten" "$a" dreizehn
a="$(u <<< n)"; soll "Schritte beim Laden" "$a" "Schritt 1 von 3"; soll "Menge" "$a" "KiB"; soll "Vergleich" "$a" "Schritt 3 von 3"
soll "Schritte stören das JSON nicht" "$(python3 -I "$T/lib/update.py" suchen 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["neu"])')" "Restwell 19, Stand"
# Änderungen in der eingestellten Sprache, je Abschnitt: eigene, sonst Englisch, sonst Deutsch
mkdir -p "$P/sprachen" "$T/lib/sprachen"; cp paket/sprachen/en.po "$T/lib/sprachen/"; cp paket/sprachen/en.po "$T/lib/sprachen/fr.po"
printf '# C\n\n## Fassung 19 (Testversion 14)\n- fourteen\n' > "$P/sprachen/AENDERUNGEN.en.md"; packen "Fassung 19"
a="$(RESTWELL_SPRACHE=en u <<< n)"; soll "Englisch" "$a" "fourteen"; nicht "Englisch statt Deutsch" "$a" vierzehn
soll "nicht übersetzter Abschnitt deutsch" "$a" "fertig"; soll "Überschrift übersetzt" "$a" "## Restwell 19 (test version 14)"
soll "Neu übersetzt" "$a" "New: "; soll "Deutsch bleibt Deutsch" "$(u <<< n)" "vierzehn"
soll "ohne eigene Liste Englisch" "$(RESTWELL_SPRACHE=fr u <<< n)" "fourteen"
printf '## Fassung 19\n- fini\n' > "$P/sprachen/AENDERUNGEN.fr.md"; packen "Fassung 19"
a="$(RESTWELL_SPRACHE=fr u <<< n)"; soll "eigene Liste" "$a" "fini"; soll "Lücke englisch gefüllt" "$a" "fourteen"
printf '## Unsinn\n\xff' > "$P/sprachen/AENDERUNGEN.en.md"; rm "$P/sprachen/AENDERUNGEN.fr.md"; packen "Fassung 19"
soll "kaputte Übersetzung: Deutsch" "$(RESTWELL_SPRACHE=en u <<< n)" "vierzehn"
soll "Ablehnen" "$(u <<< n)" "Nichts geändert"
[ ! -e "$T/gelaufen" ] || { echo "FEHLER trotz Nein installiert"; rc=1; }
a="$(u <<< j)"; r=$?; soll "Hinweis nach gescheiterter Installation" "$a" "nicht fertig geworden"
if [ "$r" = 7 ] && [ -e "$T/gelaufen" ]; then echo "ok installiert, Rückgabe kommt durch"; else echo "FEHLER Installation: $r"; rc=1; fi
head -c 300 "$T/neu.tar.gz" > "$T/halb"; mv "$T/halb" "$T/neu.tar.gz"
soll "halber Download" "$(u suchen)" "beschädigt"
rm "$P/install.sh"; packen "Fassung 20"; soll "unvollständig" "$(u suchen)" "kein vollständiges Paket"
soll "nicht erreichbar" "$(UPDATE_QUELLE="file://$T/fehlt" u suchen)" "Keine Verbindung"
# Die Fassung ist installiert, die Einrichtung aber stehen geblieben: Das Fertigstellen wird angeboten, mit dem Paket, das schon da ist, auch ohne Netz
echo "touch '$T/fertiggestellt'" > "$T/lib/paket/install.sh"; export XDG_STATE_HOME="$T/eigenes"; mkdir -p "$T/eigenes/sicherung"; echo x > "$P/install.sh"; packen "Fassung 19 (Testversion 13)"
for f in "$T/lib/unfertig" "$T/lib/dienste-offen" "$T/eigenes/sicherung/einrichtung-offen"; do
  soll "ohne ${f##*/}: nichts Neueres" "$(u <<< j)" "nichts Neueres"; touch "$f"; rm -f "$T/fertiggestellt"; a="$(u <<< j)"; soll "mit ${f##*/}: fertigstellen" "$a$(ls "$T/fertiggestellt")" "nicht ganz fertig"
  [ -e "$T/fertiggestellt" ] || { echo "FEHLER nicht fertiggestellt"; rc=1; }; soll "  für die Oberfläche" "$(u suchen)" '"unfertig": true'
  rm -f "$T/fertiggestellt"; a="$(UPDATE_QUELLE="file://$T/fehlt" u <<< j)"; [ -e "$T/fertiggestellt" ] && echo "ok   ohne Netz auch" || { echo "FEHLER ohne Netz: $a"; rc=1; }
  rm "$f"
done
packen "Fassung 19"; touch "$T/lib/unfertig"; soll "gibt es etwas Neues, kommt das" "$(u <<< n)" "Jetzt installieren?"; rm "$T/lib/unfertig"; unset XDG_STATE_HOME
# Kein Platz auf diesem Rechner: Das sagt es auch so, statt den Download für kaputt zu erklären
echo echo > "$P/install.sh"; packen "Fassung 21"
ohne_platz() { python3 -I -c 'import sys; sys.path.insert(0, sys.argv[1]); import update as u
def voll(*a, **k): raise OSError(28, "voll")
if sys.argv[2] == "Ordner": u.tempfile.TemporaryDirectory = voll
else: u.tarfile.TarFile.extractall = voll
try: u.main(["suchen"])
except u.Fehler as f: print(f)' "$T/lib" "$1" 2>/dev/null; }
soll "kein Platz für den Ordner" "$(ohne_platz Ordner)" "kein Platz für den Download"; soll "Platz geht beim Entpacken aus" "$(ohne_platz entpacken)" "kein Platz für den Download"
# Geladen wird der Commit, den GitHub als neuesten nennt. main kann dort noch das vorige Paket sein
N="$(printf 'a%.0s' {1..40})"; mkdir -p "$T/gh/refs/heads"; echo alt > "$T/gh/refs/heads/main"; echo neu > "$T/gh/$N"
geladen() { env -u UPDATE_QUELLE python3 -I -c 'import sys; sys.path.insert(0, sys.argv[1]); import update as u
u.ARCHIV, u.STAENDE = "file://" + sys.argv[2] + "/", "file://" + sys.argv[2] + "/" + sys.argv[3]; print(u.laden().decode())' "$T/lib" "$T/gh" "$1" 2>/dev/null; }
printf '003d%s HEAD\0x\n003d%s refs/heads/main-alt\n003d%s refs/heads/main\n0000' "${N//a/b}" "${N//a/c}" "$N" > "$T/gh/staende"; soll "neuester Commit" "$(geladen staende)" neu
soll "keine Auskunft: wie früher" "$(geladen fehlt)" alt; echo Unsinn > "$T/gh/staende"; soll "unbrauchbare Auskunft: wie früher" "$(geladen staende)" alt
# Im Repo müssen Fassung und Änderungen zusammenpassen
f="$(cat paket/fassung)"; soll "oberster Eintrag in AENDERUNGEN.md" "$(grep -m1 '^## ' paket/AENDERUNGEN.md)" "## ${f%%,*}"
exit "$rc"
