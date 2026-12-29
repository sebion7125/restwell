# Restwell

[Deutsch](README.md)

"Set up and forget" backups for Linux, based on [restic](https://restic.net/). With an app and terminal
commands, its own service user, an alarm for ransomware-like changes, and a restore of the whole system.

<img src="docs/bilder/uebersicht.en.png" width="860" alt="Restwell overview: internal drive, external drive and cloud, all three OK, each with the time of the last backup and the free space">

*The overview with example data.*

**Status: open beta.** Version 19 is still a test version. **On real computers it has only been tried with Kubuntu 26.04 so far.**
Please do not use it as your only backup, and try restoring files yourself. Test details:
[docs/abnahme.md](docs/abnahme.md) (German).

## Where it runs

You need systemd and one of the package managers `apt`, `dnf`, `pacman` or `zypper`. Restwell installs missing programs itself.

| System | Tested |
|---|---|
| Kubuntu 26.04 | on real computers, a laptop and a desktop |
| Ubuntu 26.04 | in virtual machines: as below, plus a fresh system restored from an external drive, with programs from package sources, Snap and Flatpak |
| Ubuntu 24.04, Debian 13, Fedora 44, Arch, openSUSE Tumbleweed | in virtual machines: install, back up, check the archive, restore files and a program, remove Restwell |
| others with these package managers, such as Linux Mint | no, but should work |
| without systemd (Alpine, Void, Devuan), with a read-only system (Silverblue, SteamOS), NixOS, Windows | does not work |

External disks, VeraCrypt and cloud have only been tested with Ubuntu 26.04. The app fits best with KDE.
Please report bugs and experiences as an [issue](https://github.com/sebion7125/restwell/issues), without passwords or personal data.

## Install

In a terminal on the computer you want to back up:

```bash
cd "$(mktemp -d)" && wget -qO- https://codeload.github.com/sebion7125/restwell/tar.gz/refs/heads/main | tar xz && bash restwell-main/paket/install.sh
```

The assistant does the rest. On a computer that is already set up, the same command updates it and keeps settings and archives.
From then on, updates also work inside the program: "Settings", "Update" or `sicherung.sh update`.

To remove it: "Settings", "Remove" or `sicherung.sh deinstallieren`. The archives always stay where they are.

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
