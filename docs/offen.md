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
- Echter Stromausfall mitten in einer Sicherung (VM hart ausschalten): Geprüft ist bisher nur das harte Beenden des Dienstes, bei dem
  das Dateisystem heil bleibt. Ebenso offen: hart beendet, während eine sehr große Sicherung Zwischenstände anlegt
- Monatliche automatische Probe-Wiederherstellung
- Berichte auf Wunsch an einen Helfer
