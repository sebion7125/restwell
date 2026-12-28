# Restwell

[Deutsch](README.md)

"Set up and forget" backups for Ubuntu and its relatives, based on [restic](https://restic.net/). With an app and terminal
commands, its own service user, an alarm for ransomware-like changes, and a restore of the whole system.

**Status: beta.** Version 19 is still a test version. What has been tested and what has not is listed in
[docs/abnahme.md](docs/abnahme.md) (German). Please do not use it as your only backup, and try restoring files yourself.

## Install

In a terminal on the computer you want to back up:

```bash
cd "$(mktemp -d)" && wget -qO- https://codeload.github.com/sebion7125/restwell/tar.gz/refs/heads/main | tar xz && bash restwell-main/paket/install.sh
```

The assistant does the rest. On a computer that is already set up, the same command updates it and keeps settings and archives.
From then on, updates also work inside the program: "Settings", "Update" or `sicherung.sh update`.

## Language

The app, terminal, reports and Telegram messages are available in German and English. A new installation uses the language of the
system, or English if there is no translation. Change it under "Settings", "Sprache / Language", or with `sicherung.sh sprache en`.
The names of commands and files stay German. The [list of changes](paket/sprachen/AENDERUNGEN.en.md) is
available in English, the [manual](paket/LIESMICH.md) only in German so far.

To add a language, copy `paket/sprachen/en.po`, change `X-Name` at the top, translate the texts and run `python3 tests/texte.py`.
Optionally translate the list of changes as `paket/sprachen/AENDERUNGEN.xx.md`, otherwise the English one is shown.

## Licence

[GNU General Public License 3](LICENSE) (GPL 3). Copyright 2026 sebion7125. You may use, change and pass it on. If you pass on
Restwell, changed or not, you have to provide the source code under the same licence. Use at your own risk, without any warranty.
