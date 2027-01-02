# Restwell

[Deutsch](README.md)

"Set up and forget" backups for Linux, based on [restic](https://restic.net/). With an app and terminal
commands, its own service user, an alarm for ransomware-like changes, and a restore of the whole system.

<img src="docs/bilder/uebersicht.en.png" width="860" alt="Restwell overview: internal drive, external drive and cloud, all three OK, each with the time of the last backup and the free space">

*The overview with example data.*

**Status: open beta.** Version 19 is still a test version. **On real computers it has only been tried with Kubuntu 26.04 so far.**
Please do not use it as your only backup, and try restoring files yourself. Test details:
[docs/abnahme.en.md](docs/abnahme.en.md).

## Encryption

All archives are standard restic repositories and therefore always encrypted, on internal and external drives and in the cloud. The data
is encrypted on your computer before anything is uploaded. The cloud provider sees neither contents nor file names.

The password is stored on the computer so that backups can run by themselves. Only root and the dedicated service user can read it.
**Without the password nobody can get to the data, and that includes you.** That is why there is an emergency sheet to print. The
archives can also be opened without Restwell: restic and the password are enough.

## How Restwell is made

Restwell grew out of my own needs, not out of a single prompt. Most of the code, tests and texts are written by Claude, an AI made by
Anthropic. I decide what the program has to do, where its limits are and which design gets built. Before I installed the first version, we
talked it through: encryption and keys, retention, protection against ransomware, restoring. Since then it has been running on my computers
with my data, and what I notice there changes the design.

Some examples:

- **No root for the backup.** To hide the password from other programs, Claude suggested a service running as root. I did not want that.
  Now a dedicated user does the backup with exactly one special permission: reading everything. Only the parts that really need root have
  it, and ordinary programs cannot modify them.
- **The password stays with the service.** A service that hands it out on request protects nothing. Without the Linux password, only
  fixed, harmless jobs can be started.
- **Updates leave settings alone.** At first the installer asked whether to replace them, and the wrong answer would have made it forget
  configured drives. I questioned that, and since then they are always kept.
- **An honest progress display.** My requirement: keep measured and estimated values apart, and never fake progress. If nothing is being
  uploaded, the bar stands still. If there are not enough measurements yet, it says so instead of inventing a remaining time.
- **Wake up at night without getting in the way.** If you want, the computer wakes up for the backup and goes back to sleep afterwards, unless someone
  has used it in the meantime.
- **Left out on purpose.** No Windows, and the assistant does not set up internal encrypted drives. Telegram can trigger reports and
  backups, but cannot delete, restore or change settings.

The fixed rules are in [CLAUDE.md](CLAUDE.md), the guarantees for custom scripts in [docs/schnittstellen.md](docs/schnittstellen.md)
(both in German).

**Who reviews the code:** Claude does not only check its own work. ChatGPT Astra by OpenAI regularly looks at the code. Less often, as an
extra pair of eyes, so does Qwen Flash Next 3.8 by Alibaba. Both look for errors but do not write any of the program. ChatGPT usually
combines Qwen's findings with its own. Claude verifies what is found
and fixes it, where possible with a test that fails without the fix. That makes these reviews at least partly independent: the reviewers
did not write the code. They are not fully independent, because the reviewers are AIs too and may overlook the same things, and some of
the instructions and summaries they work from come from Claude and me.

**What this does not mean:** I have not read every line of code myself, and there has been no review by human experts so far. That is why a
lot is tried out, including when things go wrong: interrupted uploads, wrong passwords, a fresh system restored from the backup. What has
been tested and what has not is listed in [docs/abnahme.en.md](docs/abnahme.en.md), and the tests are in [tests/](tests). I welcome
feedback from people who read the code, especially on permissions, deletion and restoring.

## Where it runs

You need systemd and one of the package managers `apt`, `dnf`, `pacman` or `zypper`. Restwell installs missing programs itself.

| System | Tested |
|---|---|
| Kubuntu 26.04 | on real computers, a laptop and a desktop |
| Ubuntu 26.04 | in virtual machines: as below, plus a fresh system restored from an external drive, with programs from package sources, Snap and Flatpak |
| Ubuntu 24.04, Debian 13, Fedora 44, Arch, openSUSE Tumbleweed | in virtual machines: install, back up, check the archive, restore the home folder and programs on a fresh system, remove Restwell |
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
