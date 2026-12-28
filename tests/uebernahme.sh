#!/usr/bin/env bash
# Übernahme der Einstellungen aus Fassung 18 (konfig.py umstellen) und die Fragen, die gemeinsam.sh
# daraus beantwortet: Welche Laufwerke braucht welcher Auftrag? Läuft ohne root in einem Testordner.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/../paket"
T="$(mktemp -d)"; trap 'rm -rf "${T:?}"' EXIT
fehler() { echo "$*"; exit 1; }
gleich() { [ "$2" = "$3" ] || fehler "$1: erwartet \"$2\", bekommen \"$3\""; }

# Eine benutzte Fassung-18-Datei: eigene Grenzen, eigene Quelle, Platten mit Kommentar
sed -e 's|~HOME~|/heim/anna|g; s|~BENUTZER~|anna|g' -e 's/^GRENZE_D=1000/GRENZE_D=1500   # mehr/' \
  -e 's|^WEITERE_QUELLEN=()|WEITERE_QUELLEN=(\n  "noten\|/mnt/D-Daten/noten"\n  "ablage\|/srv/ablage"\n)|' \
  -e 's|^  #"NAME.*|  "klein\|11-22\|home D F noten"   # Regal\n  "gross\|33-44\|home D F H"|' \
  -e 's|^CLOUD_LIMIT=700 |CLOUD_LIMIT=3000|' ../tests/fassung-18.conf > "$T/alt"
printf 'EIGENES="bleibt stehen"\n' >> "$T/alt"
python3 -I konfig.py "$T/alt" umstellen "$T/neu" >/dev/null
(
  set +u
  # shellcheck source=/dev/null
  source "$T/neu"; source gemeinsam.sh
  gleich Quellen "home D F H noten ablage" "$(for e in "${QUELLEN[@]}"; do printf '%s ' "${e%%|*}"; done | sed 's/ $//')"
  quelle_lesen D; gleich "D" "/mnt/D-Daten /mnt/D-Daten 1500 auto" "$Q_PFAD $Q_LAUFWERK $Q_GRENZE $Q_INODE"
  quelle_lesen H; gleich "H ohne Dateinummern" "nein" "$Q_INODE"
  quelle_lesen noten; gleich "noten liegt auf D" "/mnt/D-Daten 2000" "$Q_LAUFWERK $Q_GRENZE"
  quelle_lesen ablage; gleich "ablage auf der Systemplatte" "" "$Q_LAUFWERK"
  gleich "Zielname h bleibt" "h ort /mnt/H-Backups home D" "$I_NAME $I_ART $I_ORT $I_QUELLEN"
  gleich "täglich braucht D und H" "/mnt/D-Daten /mnt/H-Backups" "$(laufwerke_fuer taeglich | xargs)"
  gleich "klein braucht D, F, H" "/mnt/D-Daten /mnt/F-Volume /mnt/H-Backups" "$(laufwerke_fuer extern klein | xargs)"
  gleich "Limit bleibt" "3000" "$CLOUD_LIMIT"; gleich "Eigenes bleibt" "bleibt stehen" "$EIGENES"
  gleich "Köder ausgeschrieben" "/mnt/D-Daten/!Koeder_nicht_anfassen.txt" "${KOEDER[1]}"
  [ -z "${D_PFAD+x}${H_PFAD+x}${GRENZE_D+x}${WEITERE_QUELLEN+x}" ] || fehler "alte Namen noch da"
)
grep -q '# Regal' "$T/neu" || fehler "Kommentar bei der Platte verloren"
# Ein zweites Mal ändert nichts
python3 -I konfig.py "$T/neu" umstellen "$T/zwei" >/dev/null; [ ! -e "$T/zwei" ] || fehler "zweites Mal umgestellt"
# Nicht eindeutig: abbrechen und nichts schreiben
sed '/^H_PFAD=/d' "$T/alt" > "$T/kaputt"
if python3 -I konfig.py "$T/kaputt" umstellen "$T/k" 2>/dev/null; then fehler "unvollständige Datei wurde umgestellt"; fi
[ ! -e "$T/k" ] || fehler "trotz Abbruch geschrieben"
sed 's/home D F noten/home D X/' "$T/alt" > "$T/kaputt"
if python3 -I konfig.py "$T/kaputt" umstellen "$T/k" 2>/dev/null; then fehler "unbekannte Quelle wurde übernommen"; fi

# Neutrale Vorlage: nur Home, kein Laufwerk nötig, kein Ziel vorgegeben
sed -e 's|~HOME~|/heim/anna|g; s|~BENUTZER~|anna|g' sicherung.conf > "$T/frisch"
(
  set +u
  # shellcheck source=/dev/null
  source "$T/frisch"; source gemeinsam.sh
  gleich "nur Home" 1 "${#QUELLEN[@]}"; gleich "keine interne Platte" "" "$I_NAME$I_ART"
  gleich "kein Laufwerk nötig" "" "$(laufwerke_fuer taeglich; alle_laufwerke)"; gleich "Vorgabeziel" cloud "$(standard_ziel)"
)
konf() { python3 -I konfig.py "$T/frisch" "$@"; }
konf intern keller system home; grep -qx 'INTERN="keller|system|home"' "$T/frisch" || fehler "interne Platte nicht eingetragen"
konf platte reise 55-66 home
if konf platte keller 77-88 home 2>/dev/null; then fehler "Name doppelt vergeben"; fi
konf intern-weg; grep -qx 'INTERN=""' "$T/frisch" || fehler "interne Platte nicht ausgetragen"

# Akku: Strom aus nachgebauten Dateien
mkdir -p "$T/strom/BAT0" "$T/strom/AC" "$T/strom/maus"
echo Battery > "$T/strom/BAT0/type"; echo Mains > "$T/strom/AC/type"; echo Battery > "$T/strom/maus/type"; echo Device > "$T/strom/maus/scope"
akku() { ( set +u; export STROM="$T/strom"; source gemeinsam.sh; auf_akku && echo ja || echo nein ); }
echo 0 > "$T/strom/AC/online"; gleich "am Akku" ja "$(akku)"
echo 1 > "$T/strom/AC/online"; gleich "am Netzteil" nein "$(akku)"
rm -r "$T/strom/BAT0" "$T/strom/AC"; gleich "nur Maus mit Akku" nein "$(akku)"
echo "bestanden"
