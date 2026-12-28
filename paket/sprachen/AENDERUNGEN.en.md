# Changes

The headings stay German, the updater reads them. They are translated when shown.

## Fassung 19 (Testversion 21)
- Restwell can now also be installed on Fedora, Arch, openSUSE and Debian. It gets missing programs through the package manager of
  the system. This was tested in virtual machines, on real computers only Kubuntu 26.04 so far
- "Reinstalling Linux" also backs up and restores programs on these systems. On a different distribution than before, they are
  only listed, not installed
- If Snap or Flatpak is missing on the new system, their programs are put in your home as a list instead of silently missing
- Fixed: With the archive on the system disk, "Reinstalling Linux" stopped because the archive could not be opened
- `sicherung.sh schutz` now reports if the backup service does not start at all. Until now there was no line about it

## Fassung 19 (Testversion 20)
- The list of changes appears in the selected language during an update. If a translation is missing, the English entry is shown,
  otherwise the German one

## Fassung 19 (Testversion 19)
- After a restart, an interrupted backup continues without the usual quarter of an hour of waiting, as soon as the drives are there.
  For an interrupted upload, the overview says how long it takes at most
- After logging in, the internal drive was still shown as "Not reachable" for up to a minute although it was already mounted. The
  display now changes at once, and in the first minutes it says "Not ready yet" instead of a red warning
- If a backup is waiting for a drive that is not mounted or for another backup, the log now says so. For external drives there is
  also a notification about the missing drive. Until now it looked as if the start was stuck
- The note "probably still inserted and can be removed" also appears if a second external drive is connected at the same time

## Fassung 19 (Testversion 18)
- Hetzner Storage Box and your own server (SFTP) can be set up in the assistant, in the app and in the terminal. There is no longer
  a command to type: Restwell stores its key there itself and tries out the access. The provider's password is needed once and not
  saved
- A real Storage Box is recognised by the fingerprint published by Hetzner
- Existing access is only replaced once the new one works
- After changing the provider or folder, the cloud backup creates a new repository there. Until now it got stuck
- The alarm during a backup to an external drive now says that the new snapshot is already there
- A new alarm is visible in the app at once, not only after up to a minute. The message says where to clear it
- If the language is changed in the middle of a backup, its messages are no longer mixed
- The overview and `sicherung.sh platten` show which external drive was switched off last and is probably still inserted. All others
  now say "not connected" instead of "switched off, can be removed"
- New in the terminal: `sicherung.sh sftp-neu`
- The update really checks whether a running upload continued. Until now it always said so
- `sicherung.sh schutz` no longer lists a drive twice

## Fassung 19 (Testversion 17)
- During an update, every part shows which step it is at: connecting, downloading (with amount), comparing, collecting the system part
- A new snapshot in the cloud only counts as complete once that is confirmed there. This way a new computer never picks an incomplete
  one by itself either. Older snapshots count as before
- If there is no complete snapshot at all, restoring no longer picks an incomplete one by itself
- Restwell is also available in English: app, terminal, reports and Telegram. Change it under "Settings", "Sprache / Language" or with
  `sicherung.sh sprache en`. Computers that are already set up keep German. Every further language is one file in `paket/sprachen`
- New computers with a different system language: the cloud selection and the decoy file use the folders that exist there, such as
  `Documents`
- The version is now called "Restwell 19"

## Fassung 19 (Testversion 16)
- Intermediate snapshots are kept until there really is a complete one
- The overview and report no longer count incomplete snapshots as a complete backup, but show them in yellow
- Without further details, restoring takes the newest complete snapshot and mentions a newer incomplete one

## Fassung 19 (Testversion 15)
- During an update it now says what it is waiting for: download, system part, state of the backups

## Fassung 19 (Testversion 14)
- For trying out the update. Nothing changed in the program, the test status was brought up to date

## Fassung 19 (Testversion 13)
- The program is now called Restwell. Commands, settings and repositories keep their names
- Update from within the program: "Settings", "Update" or `sicherung.sh update`. Never by itself
- The installed version is shown under "Settings", "Update" and in `sicherung.sh fassung`

## Fassung 19 (Testversion 12)
- Interrupted large backups: intermediate snapshots from which files already backed up can be restored
- Incomplete snapshots are marked and do not push out a complete one when tidying up
- Trojan alarm on the external drive even if the internal backup of a source failed
- Several computers in one repository are kept apart
- For an older snapshot, restoring takes the system part from the same time
