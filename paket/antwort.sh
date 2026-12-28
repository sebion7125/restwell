#!/bin/sh
# Gibt ssh das Passwort des Anbieters, während verwalten.sh den Schlüssel hinterlegt. Es steht so lange in einer Datei im
# Arbeitsspeicher, die nur der Dienst lesen darf, und nie in einer Befehlszeile.
exec cat -- "$SICHERUNG_ANTWORT"
