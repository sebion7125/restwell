# Offen

- Jede Kombination nur eines Ziels durchspielen: nur extern, nur Cloud, nur intern
- Test, dass ein im Home eingehängtes Google Drive nie mitgesichert wird (`--one-file-system`, `fremde_mounts`)
- Restzeit der Cloud kennt den Zeitplan der Tempolimits nicht
- Anleitung (`LIESMICH.md`), Änderungsliste und die Kommentare in den Einstellungsdateien gibt es nur auf Deutsch. Vorschläge für
  Passwörter bestehen auch auf Englisch aus deutschen Wörtern
- Hetzner Storage Box schon im Assistenten einrichten, heute nur unter „Einstellungen“, „Cloud“
- Signierte Fassungen: Heute schützt HTTPS den Weg, nicht aber vor einem übernommenen GitHub-Konto. Denkbar: Der
  Verantwortliche signiert jede Fassung mit einem eigenen Schlüssel, `update.py` prüft mit `ssh-keygen -Y verify`
- Update als Ganzes umschalten: Heute wird jede Datei einzeln in einem Zug ersetzt. Bricht die Installation mittendrin ab, liegen
  alte und neue Dateien nebeneinander, bis man sie noch einmal startet
- Monatliche automatische Probe-Wiederherstellung
- Berichte auf Wunsch an einen Helfer
