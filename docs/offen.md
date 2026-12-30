# Offen

- Jede Kombination nur eines Ziels durchspielen: nur extern, nur Cloud, nur intern
- Test, dass ein im Home eingehängtes Google Drive nie mitgesichert wird (`--one-file-system`, `fremde_mounts`)
- Restzeit der Cloud kennt den Zeitplan der Tempolimits nicht
- Anleitung (`LIESMICH.md`) und die Kommentare in den Einstellungsdateien gibt es nur auf Deutsch. Vorschläge für
  Passwörter bestehen auch auf Englisch aus deutschen Wörtern
- S3 und Backblaze B2 gibt es nur unter „Einstellungen“, „Cloud“, nicht im Assistenten
- Signierte Fassungen: Heute schützt HTTPS den Weg, nicht aber vor einem übernommenen GitHub-Konto. Denkbar: Der
  Verantwortliche signiert jede Fassung mit einem eigenen Schlüssel, `update.py` prüft mit `ssh-keygen -Y verify`
- Update als Ganzes umschalten: Heute wird jede Datei einzeln in einem Zug ersetzt. Bricht die Installation mittendrin ab, liegen
  alte und neue Dateien nebeneinander, bis man sie noch einmal startet
- Andere Distributionen als Ubuntu auf echten Rechnern, dort besonders externe Platten, VeraCrypt und die Oberfläche von Hand
- „Linux neu aufsetzen“ mit grafischem Desktop, Docker und Cloud als Quelle, auf echter Hardware und auf anderen Distributionen
- Oberfläche auf Englisch bei deutschem System: Monatsnamen kommen vom System („25 Dez 2026“)
- Stromausfall auf echter Hardware: In einer VM geprüft, dort bleibt aber heil, was die Platte selbst noch im Zwischenspeicher hat
- Stände lesen, ohne die Fehlertexte von restic auszuwerten: Planung der Zwischenstände, Geschwindigkeitsschätzung der Cloud, Zustand der Cloud
  und die Liste der Stände in der Oberfläche. Dort kann etwas fehlen, ohne dass es dasteht. Gelöscht wird aufgrund dieser Stellen nichts
- Merkdateien nach einem echten Stromausfall: Sie werden ganz oder gar nicht geschrieben, das Verzeichnis selbst wird aber nicht eigens gesichert
- Monatliche automatische Probe-Wiederherstellung
- Andere Benutzer holen ihre eigenen Dateien selbst zurück, ohne das restic-Passwort zu kennen. Der Dienst müsste dafür sicher begrenzen, was er
  herausgibt. Bis dahin macht das der Verwalter (`benutzer-holen`)
- Berichte auf Wunsch an einen Helfer
