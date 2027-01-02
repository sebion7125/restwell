# Test status of version 19

[Deutsch](abnahme.md) (the original, this is its translation)

As of 2 Jan 2027, test version 38. **Real** means: on a laptop with Kubuntu 26.04. **Simulated** means: in virtual machines
with Ubuntu 26.04, real systemd and real VeraCrypt ([docs/testumgebung.md](testumgebung.md), German). Since test version 17 also
on a desktop with several drives, details below.

## Real
- Installation and setup with the assistant in the app
- Backup of the user's own files to an internal NTFS drive, and restoring from it
- Upload to Google Drive via rclone, with very little data
- Phone hotspot detected, the upload waits
- Update from test version 13 to 14 with the button in the app, directly from GitHub
- Update of a desktop from version 18 to test version 17 during a large upload: settings and lists were kept, the upload carried on
  in the same service run (Hetzner Storage Box, about 200 of 265 GiB). Its completion and the first daily backup after it are still
  pending
- Desktop with test version 17: comparison before the backup, then an encrypted external drive (VeraCrypt) with four sources while
  the upload was running: password prompt, backup, archive check without errors, powered off. Caches no longer counted towards the
  alarm. A large folder deleted on purpose triggered it, and giving the all-clear worked
- With version 18 on the same desktop: after the Storage Box dropped the connection twice, the upload resumed by itself after about
  four minutes
- Restart with test version 13: carries on afterwards without intervention
- Samples restored from all configured backups and all archives checked completely (reported by the user, the test version was not
  recorded)

## Simulated
Desktop: drives D and H with VeraCrypt, F with ext4, cloud over SFTP.

All distributions with interim builds of test versions 21 and 22, each in a fresh virtual machine, `tests/vm/distribution.sh` and
`distribution-zurueck.sh`:
- Installation including missing programs, setup from a prepared plan, daily backup to the system drive, timers,
  `sicherung.sh schutz` without ❌, system part, archive check without errors, files restored and compared, app starts
  (without a screen), second installation on top. Then a program was removed and brought back with `wiederherstellen.sh`, all the way
  to "Fertig" (done)
- Passed: Ubuntu 26.04, Ubuntu 24.04 (restic 0.16.4), Debian 13, Fedora 44 with SELinux (restic 0.19.1), Arch and openSUSE Tumbleweed with SELinux
- Found and fixed along the way: SELinux kept the service from starting, `wiederherstellen.sh` did not open an archive on the system
  drive. Only on openSUSE when restoring the system: `tar` ran endlessly, false alarm about the sudo rules, SELinux labels were missing
- Not covered: external drives, VeraCrypt, cloud, using the app by hand, Snap and Flatpak programs, a new system on an empty drive (for Ubuntu 26.04 see below)

Reinstalling Linux with test version 22, Ubuntu 26.04, `tests/vm/neuaufsetzen.sh`: a computer that is already set up backs up to an
external ext4 drive. The drive is attached to a freshly installed system, which is then restored by following the manual, with password
prompts in the terminal and a restart:
- Restored and able to start: GIMP and VLC, VS Code from a third-party package source, Snap (btop, hello-world, nvim as "classic"),
  Flatpak (one for the system, one for the user only). A `.deb` installed by hand is back as well
- Settings: custom service is running, sudo and udev rules, sysctl, cron, `/opt`, group
- Home: all 2838 files with the same content, permissions, times and links
- Restwell reinstalled: settings still there, continues backing up to the old archive, archive check without errors
- Not covered: graphical desktop (programs were only started with a short command), the installer from a USB stick (the cloud image was
  used instead), VeraCrypt, Docker, cloud as the source, real hardware. VS Code extensions were already missing on the old computer
  because the test failed to install them. The test now notices this, but has not been run again since

Packages installed by hand with test version 23, `tests/vm/eigene-pakete.sh`: installed on an old system, backed up, restored on a
fresh system:
- Ubuntu 26.04, Ubuntu 24.04 and Debian 13: four large programs straight from their vendors, one of them with its own service. All of
  them are back in the same version, every file with the same content, permissions and owners. The service is running, the programs
  start (without a screen, two of them only with the version query)
- Fedora 44, openSUSE Tumbleweed and Arch: Restwell does not back up such packages there. If no package source has them, all of them
  are in the list of open items after restoring
- The home folder came back identical on all six systems
- Found and fixed along the way: With restic 0.16.4 (Ubuntu 24.04), the home folder was not restored at all. The earlier tests there
  only restored single files and one program and did not notice

Old program versions with test version 24 on Ubuntu 24.04 (restic 0.16.4, Qt 6.4, rclone 1.60):
- Connection test to an SFTP storage: no archive, wrong password and no connection are told apart correctly. Before, it always said
  "No connection". Then the first upload, all the way to the end
- `tests/oberflaeche.py`, `anzeige.py`, `alarm.sh` and `staende.sh` pass there
- Paused upload: restic older than 0.17 leaves a lock in the archive, newer versions only after a hard abort. The next run removes it
  and reports it, the lock of a running upload stays (`tests/staende.sh`)

Test version 38, what happens when space runs out, the power fails or something else runs at the same time. In VMs with Ubuntu 24.04 and 26.04, Debian 13, Fedora 44,
openSUSE Tumbleweed and Arch, with `a6b1518` in the public repository:
- Without errors on all six: installation, further users, restoring, `vollstaendig.sh`, `docker.sh` including a real restart
- Power cut at seven points of an update (`update-abbruch.sh`): afterwards either the old or the new version was there completely, and earlier backups were kept
- Update during an upload (`rclone.sh`): the upload continues and finishes. The same if it was started by test version 36, checked on five of the six systems
- Full drives (`platzmangel.sh`): the previous collection of system settings and earlier backups are kept, an update takes effect completely or not at all.
  On openSUSE the drive did not fill up during the update, so that case is not tested there
- Found and fixed, then repeated **only on Ubuntu 26.04**: a different drive at the location of the internal archive went unnoticed. An old program folder was left behind after an update
- Only on Ubuntu 26.04: storage limit for a user (quota) reached. Restwell stops after a quarter of an hour, restic keeps trying for that long
- Not caused by Restwell: with rclone 1.60.1 from Ubuntu 26.04, restoring from an SFTP destination hangs, even with restic alone. Uploading works, and with rclone 1.71.2 from rclone.org both work.
  Restwell does not warn about this yet
- Left out: restoring the whole computer on Fedora, Arch and openSUSE, where it hung with restic 0.19 and later. The fix for that has not been tested in VMs yet
- Only simulated (`tests/staende.sh`, `tests/wolke.sh`): the overview no longer lists its own archive and deliberately deselected folders as missing

Test version 36, whether Restwell notices when another program did not do what it was supposed to do. Targeted runs in fresh VMs with Ubuntu 24.04 and 26.04, Debian 13,
Fedora 44, openSUSE Tumbleweed and Arch, with `7d775e8` in the public repo, 88 to 90 checks each without errors:
- Installation, further users, restoring, `vollstaendig.sh` and `docker.sh`
- New in `docker.sh`, with real Docker: a paused program cannot be resumed. The report names it, the next run resumes it. After a real restart of the VM no pause by Restwell is
  left, and what the user pauses afterwards stays paused
- Only simulated (`tests/staende.sh`, `tests/benutzer.sh`): Docker does not respond to pausing or refuses it, the list of paused programs cannot be saved, queries for packages,
  users and groups fail, lists cannot be read while restoring
- Not run again because nothing was changed there: cloud, turning back settings and power failure

Test version 35, whether a backup is really complete and whether restoring notices it. In fresh VMs with Ubuntu 24.04 and 26.04, Debian 13, Fedora 44,
openSUSE Tumbleweed and Arch:
- All runs, 250 to 263 checks per system without errors: Debian, openSUSE and Arch with `5f946d4` in the public repository, Ubuntu and Fedora with `490bf5d`. A first attempt with
  six VMs at once could not be used because the drive of the test machine filled up
- New: `tests/vm/vollstaendig.sh` with a missing container, data that keeps changing during the backup, and an outdated or missing system part. Then everything was really restored
  and the contents compared, also for a second user including extended permissions
- What was fixed after that ran in a targeted way with `4880745` on all six systems, 79 to 81 checks each without errors: installation, other users, restore,
  `vollstaendig.sh` and `tests/vm/docker.sh`
- `docker.sh` uses real Docker: a program keeps writing, Docker does not respond, its data is deselected. Deleted data came back from the archive with the same checksum, and as
  long as a program is still running, the script does not touch it
- Only simulated: Docker cannot be stopped or does not start afterwards, single queries fail, Docker was removed or replaced by Podman (`tests/staende.sh`)
- Not tested: a real interruption of the cloud backup with the new identifier for snapshots that belong together, Docker with a relocated data folder

Test version 34, compared to test version 33 only the display of whether the cloud can be reached:
- Installation and cloud backup in fresh VMs with Ubuntu 24.04 and 26.04, Debian 13, Fedora 44, openSUSE Tumbleweed and Arch, without errors. Included with
  `tests/vm/cloud-takt.sh`: the storage refuses and then comes back, DNS fails, the connection test updates the overview. A second user of the same VM acted as the
  cloud storage
- In the first attempt three checks failed there, all because of mistakes in the test itself. The cloud part was then repeated on all six systems
- Only simulated: the timing in the window, hanging queries, several queries at once, unreadable snapshots (`tests/oberflaeche.py`, `wolke.sh`, `platz.sh`, `netz.py`)
- Not tested: a real storage box, Google Drive, a real interruption of the internet connection, VPN

Restoring the whole computer, step 1 (only into new, empty folders), included since test version 38. Two reviews found eleven points. Nobody from outside has looked at
the corrections from the second one and the merged version yet:
- With real restic 0.16.4, 0.17.3 and 0.18.1, `tests/rechner.py`: choice of snapshots, contents, permissions, owners by name, hard links, cancelling, full disk,
  incomplete backups through to the result, a list of owners with gaps, access rights for unknown users, the lock against cleaning up. Measured separately: the lock renews itself after 5 minutes
- With real systemd 255, but only in a container with Ubuntu 24.04 instead of a VM, `tests/vm/rechner.sh`: service, isolation, cancelling, `rechner.py` as on a fresh
  computer. Found and fixed: quotation marks in the destination path, a restic lock left behind after cancelling,
  and that the service could write to the whole archive despite the hardening. The test now checks the actual rights of the running service and attempts to write elsewhere
- Cancelling at any moment, `tests/rechner.py abbruchstellen`: once at every program line of restoring and of the query, even in the middle of starting restic. restic and systemd are only
  simulated here. Found and fixed: if the cancellation came exactly during a start, Restwell could hang, the lock could stay in the archive or the query could keep running in the background
- Space runs out on the way, `tests/rechner.py platzmangel`: on real small ext4 drives with real restic, space and inodes, each at four points, including the second of three folders. Also every single writing step of the process,
  once and permanently, looking at the disk as after a power failure, with restic only simulated. Quotas only simulated, the kernel here lacks them. Found and fixed: an empty leftover without
  a note, a wrong folder name in the message, a lost result, inodes were ignored by the check at the beginning
- In the same container: `wiederherstellen.sh` on its own, without `restwell-sprache`, restores a program, a system setting and the home (`tests/vm/distribution-zurueck.sh cowsay allein`),
  and the same with the folder. Found and fixed: if the input ended during the selection, the script hung. Actually restoring the other folders is only checked there by `tests/vm/rechner.sh`
- Only simulated: the window and its use in the terminal
- Not tested: a real VM, rejecting FAT32, exFAT and NTFS (only with a mock), the password window, external and encrypted drives, cloud, SELinux, large amounts of data

Test version 33, interim state. After two reviews, turning back settings was rebuilt from scratch once more (`docs/zurueckdrehen.md`):
- In fresh VMs with Ubuntu 24.04 and 26.04, Debian 13, Fedora 44, openSUSE Tumbleweed and Arch: installation, other users, opening snapshots,
  restore, hard abort and power cut without errors
- Turning back settings with `tests/vm/zurueckdrehen.sh` and real restarts, 113 checks: power cut in the middle of the swap, hanging swap, both ways of
  repairing, several times in a row, hard links, symlinks, mounted folder. No errors on Ubuntu 26.04 (ext4), Fedora
  44 (Btrfs, SELinux) and openSUSE (XFS)
- Found and fixed: XFS changes the time of folders when swapping them, so Restwell reversed every swap there. Ubuntu 24.04, Debian and Arch ran with
  the state right before this fix, without errors when turning back settings. They were not repeated with the fix itself
- The state after that (`a6be9cf` in the public repository) ran completely on all six systems, 201 to 203 checks each without errors, including
  waiting for a package manager that was really locked on Ubuntu and Debian. The next one (`42b5496`) did so on Fedora 44 and Ubuntu 26.04
- Afterwards a review without prior knowledge found eight more errors, two of them in ordinary backups (missing containers, system part mixed after an
  interruption). A targeted run on Fedora 44 passed 136 checks with one error: the file group was lost when turning settings back from the archive
- A second independent review found more errors: cleanup deleted snapshots of other computers, drives inside the home folder were missing without notice, the
  backup made before undoing was replaced. Three more reviews of these fixes found 14 more
  gaps, among them “Backed up” without comparing with the archive
- The state with all these fixes (`56a8434` in the public repository) ran completely on all six systems, 207 to 209 checks each without errors. Included for the first time: the file
  group as it was back then, a real drive inside the home folder, and “Back up first” through the real helper and service, including the comparison with the archive
- Of these fixes, only simulated, with real restic 0.18.1 and partly 0.16.4: snapshots of several computers in one archive, changes through mapped memory (mmap), hard abort during
  the comparison, several runs at once, too little space on the system drive, “Back up first” to the cloud or an external drive
- Before that, four more reviews and three versions of a new test found 24 more errors in exceptional cases: several and failed repairs, power cut while
  finishing, programs keeping files open for a long time, aborted swaps from test version 31, damaged copies. All runs passed with the state after the
  first of these reviews on Fedora 44 and Ubuntu 26.04
- A run in the VM also showed: while Ubuntu was updating itself, `wiederherstellen.sh` could not install programs. Now it waits. These updates have been turned
  off in the test VMs since then, instead `distribution-zurueck.sh` holds the lock there itself
- Simulated: `tests/zurueckdrehen.py garantien` checks five fixed guarantees after each of about 9500 actions in 480 random sequences
- Only simulated: `tests/austausch.py` (interruption and errors at every writing step, programs writing in between, full drive), `tests/schritte.py` (all
  sequences up to a fixed length), `tests/zurueckdrehen.py` (72 power cuts during the whole process, taking over entries from test version 31), the
  windows with a dummy (`tests/oberflaeche.py`)
- Not tested: real hardware, real programs with large profiles, turning back from the cloud or from an external drive, the windows with a real
  password prompt

Test version 32, interim state. Turning back settings was rebuilt afterwards:
- All other runs (installation, other users, opening snapshots, restore, hard abort, power cut) in fresh VMs with Ubuntu 24.04 and 26.04, Debian
  13, Fedora 44, openSUSE Tumbleweed and Arch: no errors
- Turning back settings after the first rebuild, `tests/vm/zurueckdrehen.sh`, complete on Ubuntu 24.04 and 26.04, Fedora 44 and openSUSE. A review
  then found two ways to lose data and further gaps (symlinks, cleaning up at the same time, hard links, detecting changes). **The corrections
  have not been checked in VMs yet**
- Only simulated: `tests/zurueckdrehen.py` interrupts at 3692 points. It used to be more because every mere read counted as well. Plus
  interference in the middle of a run, changing symlinks, hard links, simultaneous tasks, several times in a row, warnings. The windows with a
  dummy (`tests/oberflaeche.py`)
- The installation waits for a locked package manager: checked in a VM with Ubuntu 24.04 with an artificial lock
- Found and fixed: On Ubuntu 24.04 the backup right after formatting an external drive failed because the drive was taken for encrypted.
  Measured there: before in 25 of 25 attempts, afterwards in none of 25
- Not tested: the same as with test version 31

Test version 31 in fresh VMs with Ubuntu 24.04 and 26.04, Debian 13, Fedora 44, openSUSE Tumbleweed and Arch:
- All runs as with test version 30, 118 or 119 checks per system. `tests/vm/benutzer.sh` now also checks that another user can be removed in one
  step and that their old snapshots stay
- Turning back settings with `tests/vm/zurueckdrehen.sh`: swap before login, documents unchanged, undo, discard, terminal with password prompt.
  Power cut in the middle of the swap: the next start completes it. If the swap hangs, the login screen still appears, after about 60 to 90
  seconds, Restwell gives up after three attempts, and “Undo” restores everything
- `tests/zurueckdrehen.py` interrupts the swap at every single point, 766 times. Afterwards either everything is swapped or everything is as before
- Only Ubuntu 26.04, with KDE Plasma and the Kubuntu boot splash: text below the splash, notification after login, from a dark back to the light
  colour scheme
- Only Ubuntu 26.04, `tests/vm/benutzer-cloud.sh`: what ends up in the cloud archive from another user, checked in the archive. Cloud over SFTP
- Changed after this run and only checked in KDE or with `tests/oberflaeche.py`: the notification stays until you close it, and a hint on the
  “Other users” page
- Not tested: turning back through the interface with the password window (only with a dummy), from the cloud or an external drive, with GNOME, with
  large program folders such as a real Firefox profile, all of this on real computers

Test version 30 in fresh VMs with Ubuntu 24.04 and 26.04, Debian 13, Fedora 44, openSUSE Tumbleweed and Arch:
- All runs as with test version 27, plus `tests/vm/benutzer.sh`: detect other users, name them in the report, include or decline them, return
  files to them (same content, same permissions, owned by them). If a user redirects the target folder to `/etc`, nothing is written there
  and an error is shown
- Found and fixed: If the receiving side stopped, for example because the disk was full, returning files hung
- On Fedora, three checks failed in the first run: SELinux does not allow queries of the archive that are started over SSH without a
  terminal. In a terminal and the way the interface does it, they work. Fedora then passed in a fresh VM
- Move with `tests/vm/umzug.sh`: Ubuntu 26.04 backed up, restored on Fedora, Debian, openSUSE and Arch, without system settings. Four
  programs installed, two of them graphical, files identical, no kernel, boot loader or similar suggested. On Fedora and Debian also
  another user: account created, password set, home identical, no administrator rights
- Not tested: other users with cloud or external drive, returning files through the interface with the password window (only with a dummy),
  a move with a graphical desktop and with system settings, all of this on real computers

Test version 28, only in one VM with Ubuntu 26.04 (restic 0.18.1), not repeated on the other distributions:
- `distribution.sh`, then `cloud-takt.sh`: cloud backup over SFTP to a second user with an artificially slow connection. The regular check no
  longer interrupts the preparation, a change of the speed limit restarts the upload and is logged with its reason, old locks are
  removed, cloud and internal drive run through at the same time. Log, short and detailed
- `harter-abbruch.sh` with an archive damaged on purpose
- Only with restic, without the service, with real restic 0.16.4, 0.18.1 and 0.20.0 (`tests/staende.sh`): two backups write their state files
  with a forced overlap, new backup into an archive with one damaged entry, list of snapshots only partly read
- Not tested: real cloud storage on the internet and the new display on a real computer

Test version 27 in fresh VMs with Ubuntu 24.04 and 26.04, Debian 13, Fedora 44, openSUSE Tumbleweed and Arch (restic 0.16.4 to 0.20.0):
- `distribution.sh`, `oeffnen.sh`, `distribution-zurueck.sh`, `harter-abbruch.sh` and `stromausfall.sh`, Arch updated with `pacman -Syu` first
- Open snapshots as a folder, also on openSUSE and Arch. A second user without rights cannot read other people's files in there
- On Fedora, `harter-abbruch.sh` damaged a file in the first run that belonged to no snapshot, and therefore found no damage. Since then the
  test only picks files from the index. Fedora passed twice with this, the other systems still ran with the old selection
- Only with restic, without the service, with real restic 0.16.4, 0.18.1 and 0.20.0 (`tests/staende.sh`): clock set back, repeatedly failed
  comparisons, failure before the alarm, unreadable lists, a single damaged entry, state files that cannot be written
- Not tested: these failures with real cloud storage, with a system disk that is really full, and on real computers

Warning about a damaged archive with test version 26, `tests/vm/harter-abbruch.sh` in VMs with Ubuntu 24.04 (restic 0.16.4) and 26.04 (restic 0.18.1):
- Archive file on the internal drive damaged on purpose: the manual check and the report warn immediately, only once for the same damage.
  The Telegram server was simulated
- Only with restic, without the service (`tests/staende.sh`): external drive and cloud (local archive) are named correctly in the warning
- Not tested: this warning via the real Telegram, with real cloud storage and as a message on the screen

Test version 25 in fresh VMs with Ubuntu 24.04 (restic 0.16.4) and 26.04 (restic 0.18.1), not repeated on the other distributions:
- `distribution.sh` and `distribution-zurueck.sh`: complete run. A .deb package in the working folder of an earlier run is not installed
- `oeffnen.sh`: open snapshots as a folder, read them as the user, close them. Up to test version 24 this did not work on Ubuntu 26.04,
  and no test covered it
- `stromausfall.sh`: VM switched off hard in the middle of an intermediate snapshot. The next run succeeds, the lock and the intermediate
  snapshots are gone afterwards, the whole archive is readable, the files come back identical. The write cache of the computer below the
  VM stayed intact
- `harter-abbruch.sh`: as below for test version 24
- Only with restic, without the service (`tests/staende.sh`): failure exactly between snapshot and confirmation, failed comparison,
  intermediate snapshots with known damage, missing cloud folder (local archive), cleaning up external drives only after a passed check
- Not tested: these changes with real cloud storage, two full restores from different snapshots one after the other

Hard abort and damaged archive with test version 24, `tests/vm/harter-abbruch.sh`, on Ubuntu 24.04 (restic 0.16.4) and 26.04
(restic 0.18.1), archive on the system disk of the VM:
- Backup ended midway with SIGKILL: the next backup, the manual check and the report remove the old lock. This is shown in the log, in
  the message at the end and in the report. Afterwards the whole archive is readable and the files come back identical
- Archive file damaged on purpose: the full check finds it, the report warns, and no old snapshots are deleted. After the repair and a
  full check without errors, old snapshots are deleted again
- External drive (virtual) formatted, backed up and checked. That the check comes before deleting old snapshots is only in the code
- Only simulated (`tests/staende.sh`): check not possible because of a wrong password, missing archive, missing connection, lock
- Not tested: connection lost in the middle of a check, damaged archive in the cloud

Removal with interim builds of test version 22, `tests/vm/deinstallieren.sh`:
- During an upload, or with a wrong password, everything stays as it is and the timers keep running
- Removed while keeping the settings: archive and settings unchanged. After reinstalling, the schedule, autostart and backup on
  plugging in are back, and so are the old snapshots
- Removed completely: archive unchanged and without errors; user, services and programs gone; an unrelated service with a similar name
  stays. Then set up again, continuing to back up to the old archive
- Completed on: Ubuntu 26.04 and 24.04, Debian 13, Fedora 44 and openSUSE Tumbleweed with SELinux, Arch. Desktop with VeraCrypt (Ubuntu 26.04): only while keeping the settings, using the window
- Found and fixed along the way: `cmp` and `diff` were missing on openSUSE, so the decoy file was left behind on removal. Restwell now
  checks for all basic programs and installs what is missing. On Fedora, `perl` was missing.
  Since then, the trial restore (`sicherung.sh probe`) is part of the test as well
- Also on openSUSE: if the package query fails, the previous system part is kept

Update of a configured desktop with Ubuntu 26.04 from test version 19 to 21: settings unchanged, the daily backup to a VeraCrypt drive
and the cloud backup continue the old snapshots, archive check without errors, `schutz` without ❌.

With test version 18 (interim builds of it), in the running service, with an imitation Storage Box and a separate SFTP server:
- Cloud access through a prepared plan of the assistant and in the terminal with `sicherung.sh sftp-neu`: key stored, connection
  checked. The provider's password does not appear in processes, logs, settings or output
- Wrong fingerprint, wrong or missing password, server without commands, closed port: clear message, the existing access is kept
- Switching to another cloud destination: new archive created, first cloud backup and a second run completed
- Language changed in the middle of a backup: the alarm and log of that run stay in one language
- External drive backed up and powered off while a second one was connected: with test version 18, `sicherung.sh platten` lacked the
  note that it is probably still plugged in. With test version 19 it is there. In the app only checked with mock-ups
- External backup with an unmounted source drive (test version 19): the message names the drive, and after mounting it the backup
  continues by itself and completes. The message shown while waiting for another running backup is untested
- Outdated state "internal drive not reachable" (test version 19): corrected at the first check. The change in the window was only
  checked with mock-ups, or not at all, and the same goes for "not ready yet" after logging in
- Restart with an interrupted upload (test version 19): the upload starts by itself just under two minutes after the computer starts.
  The interruption was simulated by setting the marker
- The same on a real computer: display and resuming after a restart were fine according to the user, without a log

With test version 17 (interim builds of it), in the running service:
- Fresh system with English language settings: installation, assistant in the terminal from a prepared plan, daily backup to the
  system drive, report and `sicherung.sh schutz` appear in English. Switching to German also affects services and messages
- New setup on this system: the cloud selection and decoy file are in `Documents`, not in `Dokumente`
- Change from version 18 with English language settings: Restwell stays German, then daily backup and external drive without an
  alarm, archive check without errors
- Change from version 18 in the middle of the first large upload (160 MB, SFTP) with the package from GitHub: the upload carries on in
  the same service run and completes. Second upload and daily backup without an alarm, cloud archive without errors, `schutz` without ❌
- English app and assistant only reviewed using pictures with example data

With test version 16, in the running service (internal drive and cloud, restic exit code 3 simulated):
- Overview and report name the last complete snapshot and, separately, the newer incomplete one. After the next complete run
  everything is back to normal
- Change from version 18 in the middle of the first large upload (160 MB, SFTP destination): the upload carries on in the same service
  run and completes. In a second machine it was then aborted and resumed by hand, and the interim snapshots are still used.
  Settings and lists unchanged, then daily backup without an alarm, archive check without errors

With test version 13:
- Installation from the unpacked repo folder and update with `sicherung.sh update` including the password prompt. Settings and lists
  stay identical byte for byte. The repo was a local file in this test. A connection with a wrong certificate is refused

With test version 12, in the running service:
- An incomplete snapshot (restic exit code 3 simulated) is marked and does not displace a complete one
- If backing up a source to the internal drive fails, the external backup compares this source itself: alarm at 6000 deleted files
  (limit 5000). Up to test version 11 there was no alarm
- Abort in the middle of a large run (limit reduced to 60 MB for the test), to the internal drive and to the cloud: the interim
  snapshot contains the files up to that point, the next run is complete, and after that the interim snapshots are gone

Only checked individually with restic (`tests/staende.sh`): interim snapshots after an incomplete end (test version 16), several
computers in one archive, replacing the system part during a backup, choosing the matching snapshots in `wiederherstellen.sh`

With test version 11, in the running service (guarantees from `docs/schnittstellen.md`):
- `sicherung-helfer` without a password: `anmelden` (0 if correct, 3 for a wrong password), `abmelden` (refused during a job),
  `stoppen taeglich`, `cloud-pause`
- An aborted daily backup (`stoppen` and `systemctl stop`) does not start again right away. Up to test version 10 it could do so after
  a few minutes if it had already been running for more than a quarter of an hour
- After an abort and a restart: without the drives no start and no message, after mounting them the backup is caught up on

With test version 10, in the running service:
- Update from test version 9: the exclusion list stays unchanged
- Ransomware alarm: 6000 deleted files in the cache of a Snap app do not trigger an alarm, 5191 deleted documents do (limit 5000)
- Overview: the free space of the internal drive (its own mount point, VeraCrypt) is correct immediately after filling and deleting

With test version 9:
- Update from version 18 while an upload is running: the upload completes in the same run, lists and schedule are kept
- then daily, cloud and external (ext4 and VeraCrypt): no false alarm, the snapshots continue from the old ones
- `sicherung.sh schutz` without ❌
- Going back to version 18 (see below): settings identical byte for byte, daily and cloud keep backing up to the same archive
- then to version 19 again: the settings are taken over again
- Restart, then the daily backup, and a second update: settings and lists stay identical byte for byte
- Cleaning up in the cloud with `CLOUD_BEHALTEN=(--keep-daily 1)`: one snapshot per source remains, the space is freed, and the archive
  is free of errors afterwards. Only checked over SFTP, not with Google Drive
- The emergency sheet in the terminal contains the configured password, which does not appear in the system log

With earlier test versions, not repeated since:
- fresh system with only an internal drive, assistant in the terminal
- internal drive as NTFS, newly formatted and on the system drive, external drive with FAT32
- decoy and volume alarm, all-clear, trial restore, report
- catching up after an abort, waiting without drives, on battery and on a metered network
- standby in the middle of an upload
- restoring the home folder on a second system

## Not tested
- Setting up a real Storage Box with test version 18, in the app only checked with mock-ups
- Ransomware alarm during a real update of a program with a large cache
- New exclusions for caches in a freshly created list, only checked individually with restic (`tests/alarm.sh`)
- Up-to-date free space for an archive on the system drive, only checked with mock-ups (`tests/platz.sh`). For a drive that the helper
  mounts by PARTUUID, the value can be up to an hour old: the user has no access there
- Desktop with version 19: completion of the large upload, daily backup. Waking from standby on real hardware
- Google Drive with large amounts of data, with full storage and after the login has expired
- External drive on the laptop with test version 11 or newer
- Settings `EXTERN_FRAGEN` and `EXTERN_ABSCHALTEN` with a real drive
- Printing on paper. Only checked as a PDF with an example password
- Complete restore including the system part on real hardware
- Reports and commands via Telegram
- Other cloud providers (S3, Backblaze), using the English app on a real computer

## Going back to version 18
Archives stay readable and unchanged. Anything configured since the update is lost.
1. `sudo cp /etc/sicherung/sicherung.conf.fassung-18.bak /etc/sicherung/sicherung.conf`
2. in the unpacked package of version 18: `bash install.sh`
3. `sicherung.sh schutz`
