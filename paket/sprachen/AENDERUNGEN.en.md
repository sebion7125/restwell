# Changes

The headings stay German, the updater reads them. They are translated when shown.

## Fassung 19 (Testversion 38)
This test version checks what happens when free space runs out while Restwell is working. That can happen at any time, for example because a large update is being downloaded.
- Fixed: If Restwell could no longer store temporary files while preparing a backup, VeraCrypt containers and other files you had entered were missing. The reason given was that they do
  not exist and that you should remove them from the list. Now Restwell says that space is missing, and makes up for the backup by itself as soon as there is space again
- Fixed: Messages via Telegram did not arrive when no space was left, not even for a trojan alarm
- Fixed: Restwell watches decoy files to notice trojans. If space ran out while it was recording them, some of them stayed unwatched permanently
- Fixed: If entries in an archive are damaged, Restwell does not delete old snapshots there. Without free space, such damage might have gone unnoticed
- New: If the drive with the archive is full, the message says so instead of only “restic error” and a number. It also says what you can do
- Fixed: The time of the last backup is no longer lost if the new one cannot be saved
- Fixed: If an archive check finds damage, Restwell no longer deletes old snapshots there. If the system drive was full, it forgot this by the next backup.
  Now the lock is in place before the check starts and is only lifted once the check has finished without errors. If it is interrupted, Restwell checks the same part again next time
- New: If a backup has failed, Restwell does not delete any old snapshot on that destination
- Fixed: If Restwell cannot make a note before a backup of what to compare it with, it only backs up once that works again. The comparison is part of the protection against trojans
- Fixed: A newly set up access to Google Drive and similar services sometimes counted as adopted although that had failed. The backup then kept going to the old storage
- New: If Restwell cannot refresh the overview, it says what date it is from
- Fixed: Every day Restwell collects system settings and the list of your programs. If space ran out while doing so, the collection could look complete although something was missing.
  Now the previous collection is kept in that case, and Restwell names too little space as the reason
- New: Restwell checks beforehand whether the data of your Docker programs still fits on the system drive. If not, it does not pause any program and says that this data is missing
- Fixed: If the computer went off while collecting, a working folder was left behind forever. It could be as large as all Docker data. Now Restwell clears it away
- New: The weekly sample now takes a different part of the archive each time, one after the other, so everything gets its turn, even if the archive grows. Until now it was a random selection. For archives in the
  cloud from about 130 GB, this downloads more than before, for example 4 GB instead of 500 MB per week for 1 TB
- Fixed: Restwell keeps programs that are in no package source as a package. If that failed for one of them, you were not told. Now the backup counts as incomplete in that case and
  names the package. If you do not need it, enter exactly this line in /etc/sicherung/system-ausnahmen.txt, for example: Package myprogram
- New: Restwell shows you everything that can be restored from the backup and restores it if you want: your home, folders from other drives, VeraCrypt containers and the
  system settings. You find this under “Restore” with the button “Restore the whole computer ...”, or in the terminal with: sicherung.sh rechner-zurueckholen
  Afterwards Restwell compares everything with the backup and says whether anything is missing. If it is interrupted, the name of the folder contains “(unfinished)”
- Good to know: Everything goes into a new folder. You choose where it is created. Nothing existing is replaced, so you need enough free space and move the files yourself afterwards.
  Programs are not installed and settings are not applied, they are only put there for you. Folders on Windows drives (NTFS, exFAT, FAT32) cannot be chosen, because
  access rights would be lost there. So far this has only been tried with test data
- New: If Restwell could not keep a program as a package during the backup, you are told when restoring that you have to download it from its maker yourself
- New: Before installing or updating, Restwell checks whether there is enough free space: 50 MB, or 500 MB if other programs are needed as well. If not, it changes nothing and says where
  space is missing
- Fixed: If the space ran out or the power failed in the middle of an update, old and new parts of Restwell could be mixed. Now Restwell first prepares everything completely and then switches
  in one step. If it is interrupted while doing so, it finishes on its own at the next startup. Until then it backs up nothing
- Fixed: Before Restwell erases a disk, it looks whether the disk is in use or already a backup disk. If that check itself failed, it counted as "no". Now Restwell only erases when everything
  has been established for certain. The same applies before it switches off a disk, puts the computer to sleep or is uninstalled
- Fixed: If you changed settings right during an update, the change could get lost
- Fixed: If an update was left interrupted, for example after a power failure, the repair before a backup could wait for itself for a minute and then fail
- Fixed: If the same archive is entered in two ways, for example as cloud and as a drive, and one of them was replaced by a new archive, the lock against deletion after damage
  had been found could get lost. Now it stays until a check of the whole archive finishes without errors
- Fixed: If a prepared file got lost during an update, the update could still count as successful. Now every single one is checked first, including every program of Restwell, and otherwise everything stays as it was
- Fixed: If you changed settings exactly during an update, the change could get lost. Now the update stops and your change stays
- Fixed: If the list of remaining steps of an interrupted update got damaged, the update could count as finished although old parts were still there. Restwell now verifies each step.
  If something cannot be completed, the next update sets everything up again completely
- Fixed: Every night Restwell collects your system settings. If that was not possible because a backup was just reading the previous ones, Restwell did not say so. The report now states
  from when the backed up settings are
- Fixed: Restwell uses decoy files to notice trojans that encrypt files. If such a file was missing the first time, it was never watched later either. Now it is added as soon as it exists
- New: If an upload that started before the update is still running afterwards, Restwell deletes no old snapshots anywhere until it has finished. If something was still open at a destination
  before the update, the same applies until that destination has been backed up to again. Restwell tells you which one it is
- Fixed: An update and other work of Restwell could get in each other's way, and two updates could run at the same time. Now there is only ever one, and it switches only when Restwell is
  not doing anything else. Only an upload to the cloud keeps running as before. It works until the end with the programs it started with
- Fixed: If something was left undone when installing or updating, for example the schedule for the backups, the search for updates found nothing any more. Now it offers to finish the
  installation: under “Settings” next to the update, or in the terminal with: sicherung.sh update. This also works without internet
- Fixed: If a check finds damage in the cloud archive, Restwell does not delete any old snapshots there. If you then only changed the address of the server, it forgot this. Now Restwell
  recognizes the archive itself, also under a different address or on a different disk
- Fixed: If the space ran out during the first setup, a list could be left half written, for example the one with the folders for the cloud. Restwell then took it for your own and no longer
  completed it
- New: You can turn settings back to an earlier state, they are exchanged when the computer restarts. If that gets stuck because the disk is full, Restwell now says that you need to free up
  space first. Until now it only told you to restart
- Fixed: If very many files that you selected one by one for the backup were missing at once, about a thousand or more, the backup still counted as complete. Now Restwell warns in that case too
- Fixed: If a different drive was mounted where the archive on the internal drive is stored while the computer was running, Restwell kept backing up to the previous one until the next
  restart and still reported “done”. It now notices the change before every backup and uses the new drive
- Improved: Under “Not included”, the overview also listed the folder holding the backup archive itself and folders you had deliberately deselected for a destination. That sounded like a
  gap although there was nothing to do. The overview and the weekly report now only list what is unexpectedly not backed up anywhere. To see what you have deselected, open “More”,
  “What is backed up? ...” for the drive

## Fassung 19 (Testversion 37)
This test version fixes an error when cleaning up old backups. Please update soon.
- Fixed: If the newest backup in the archive was damaged, cleaning up could delete the older, still readable one from the same day and keep the damaged one. The damage went unnoticed
  because a copy of the details on your computer was still fine. Restwell now looks into the archive itself before every deletion, and deletes nothing when in doubt

## Fassung 19 (Testversion 36)
This test version fixes errors found by a systematic review. The point is whether Restwell notices when another program did not do what it was supposed to do.
- Fixed: For the backup, Restwell briefly pauses programs in Docker so that their data fits together. If one of them could not be resumed afterwards, it stayed paused unnoticed. Now
  Restwell checks that everything is really running again, tries several times and once more with the next backup. If that fails, the report says which program is affected and
  what you can do. What you paused yourself stays paused. If Restwell is not sure, it asks you instead of guessing.
  If it cannot save which programs it paused, for example because the disk is full, Restwell says so too
- Fixed: If Restwell could not find out during the backup which other users the computer has or which services are turned on, the backup said “none”. After a reinstallation
  these users or services would have been missing without notice, but their files were backed up. Now the previous list is kept, the backup of the system settings counts as
  incomplete, and Restwell says what is missing. The same applies to your groups, the lists of Snap and Flatpak programs, and the
  list of models and Python environments that Restwell does not back up
- Fixed: When restoring, Restwell reported that a drive was set up to be mounted at startup even if that had failed. Now it checks, and otherwise lists it under
  “Still open”. Groups, folders and lists where something went wrong or that could not be read are listed there as well
- Fixed: If Restwell did not find the folder with the data of Docker, it said nothing. Now this counts as a gap

## Fassung 19 (Testversion 35)
This test version fixes errors found by an independent review. The point is that a backup only counts as complete if it really is.
- Fixed: When you restore a whole computer, the system settings and the list of programs belong to your files. If a backup of them had failed in between, Restwell could use
  settings that were days newer than the chosen files. Now every backup remembers what belongs together. For older backups, Restwell checks when the settings were really
  collected and asks if in doubt. It never uses anything newer without asking
- Fixed: If encrypted container files (for example from VeraCrypt) are also selected for the cloud and one of them was missing, the cloud backup still counted as complete. Now
  Restwell reports this, and the earlier snapshot with the file is kept. On drives this was already the case. New for both: a selected file that was never there also makes the backup incomplete. If
  it no longer exists, remove it from the list in the settings
- Fixed: If a folder could not be read while collecting the system settings, this went unnoticed. Now the backup counts as incomplete and the folder is named
- Fixed: If data under /srv or /opt or the data of Docker programs changed while Restwell was reading it, this went unnoticed. A database may then no longer be readable. Now
  Restwell tries several times. If that does not help, the backup of the system settings counts as incomplete and the last flawless snapshot is kept. When restoring, Restwell also
  says which data you should check
- Fixed: If Docker did not respond while being collected, Restwell silently kept the Docker data from last time, and it looked freshly backed up. Now the backup of the system
  settings counts as incomplete in that case, and Restwell says how old the Docker data is. If you do not need it, add `/var/lib/docker` to the file
  `/etc/sicherung/system-ausnahmen.txt`. If Docker does not respond when restoring, Restwell no longer unpacks the data to a wrong place
- Fixed: If Restwell had never been able to collect the system settings, a backup without them still counted as complete. You can now restore your own files even if there are no
  system settings for them. Until now the restore script stopped before that
- Fixed: Before undoing settings that were turned back, Restwell checks the kept copy with checksums. If these were missing, the copy still counted as fine. Now Restwell does not
  put it in place in that case
- Fixed: If you take something out of the storage area and the copy there is damaged, Restwell now says that something may be missing. Until now it simply reported success
- New: Under “Restore” the newest complete backup is now preselected. Until now it was the newest one, even if files were missing from it
- Fixed: When restoring the files of other users, special access rights and additional file attributes were lost. They are now restored too

## Fassung 19 (Testversion 34)
- Fixed: If the connection to the cloud storage was lost only briefly, the overview still said “Not reachable” for up to six hours, even though the cloud had long been working
  again. Now Restwell checks again by itself: three times after 10 seconds, then every 30 seconds. This applies as long as the program is running
- New: Restwell first checks whether there is an internet connection at all. To do so, it asks a DNS server, the address book of the internet. This is only a
  hint, Restwell still asks the storage itself regularly. The overview says what the problem is and when Restwell will check again
- New: A successful connection test under “Settings”, “Cloud” also updates the overview
- New: In the terminal, `sicherung.sh cloud-nachsehen` shows whether the internet and the cloud storage can be reached right now

## Fassung 19 (Testversion 33)
In this test version you can turn back settings again, which means returning the desktop and programs to the state of an earlier day. The feature was
locked in test version 32 and has been rebuilt from scratch. **It is still experimental. Only use it if you also have a
current, verified image of your whole system (for example made with Clonezilla).** Restwell recommends this permanently, because it is never completely
certain that a program can handle older settings. Backing up and restoring files are not affected by this.
- New: When you turn back a program or the desktop, exactly the backed-up state applies afterwards. What was added later is no longer active
- New: The state from before goes completely into a protected storage area that no program can reach. It stays there until you delete it. Until
  now it disappeared the next time you turned something back. Under “Restore” the button “Storage area” shows what is in it. You can put it back
  in place, take out a copy or delete it
- New: If another program writes to your settings exactly during the swap, Restwell notices and returns everything to how it was before. It tries
  again right away. If that fails too, you can try once more or discard it under “Restore”
- New: If something goes so wrong during the swap that Restwell cannot fix it by itself, the button “Repair” appears under “Restore”. Until then,
  Restwell does not delete any old snapshots, your data stays safe in the storage area, and nothing else can be turned back
- New: Restwell never deletes anything by itself that was once active, not even after a failed attempt to turn settings back. This needs more space:
  After each swap, the previous settings are usually in the storage area twice. It now shows how much space it takes up in total. If you need the
  space, delete the entry
- New: If turning settings back failed, the earlier state that was fetched stays in the storage area too. If you take the entry out, it is in the folder
  “Not applied”
- New: Before you delete something from the storage area, Restwell names files that may exist only there
- New: If you remove Restwell including its settings, the storage area still stays, and Restwell tells you where it is
- New: If files are missing in the backup, for example because you excluded them, Restwell asks first: exactly as backed up, keep them as they
  are today, or cancel. It never mixes old and new without your consent
- New: Before undoing, Restwell warns about data loss, names all files that have changed since you turned the settings back and offers to back
  them up first. That state also goes to the storage area and can be applied again
- New: Before turning back and before undoing, Restwell warns you if files have a second name in another place (hard links) and names them. Their
  previous content stays safe in the storage area even if you change them in the other place. The change is not lost either: If you take the entry
  out of the storage area, it is kept separately in the folder "Changed later"
- New: For every backup, Restwell remembers which files were excluded from it. When you turn back settings, it therefore knows whether a file did
  not exist at that time or was just not backed up. For backups made before this update this is unknown, so it asks you
- New: You can turn settings back several times in a row and undo it step by step
- Important, fixed: If a program had deleted a settings file after you turned settings back, and the power then failed during the undo, the
  original file could be missing although Restwell reported success. Now it comes back in every case
- Important, fixed: If a settings folder is only a link to another folder, for example to your documents, turning settings back could replace
  files there. Now Restwell refuses with an explanation
- Important, fixed: If a VeraCrypt container or an additional file was on your list but not there at the moment, for example because the drive was missing,
  you did not notice. Later, the last backup of it could be deleted during cleanup. Now Restwell tells you, and the earlier backups are kept. If you
  deleted the file on purpose, take it off the list
- Important, fixed: If the computer went off at the very moment when Restwell was putting the system settings and program lists in place for the backup, old
  and new ones could end up mixed in the backup. Now it is always entirely the old or entirely the new
- New: After copying your current settings to the storage area, Restwell reads every file again. If one does not match, nothing is turned back
- New: If a program changes something during the swap and only the second attempt works, the state from before the first one stays in the storage area too.
  If you take the entry out, it is in the folder “Before an earlier attempt”
- Important, fixed: If several computers share one archive, each of them also deleted old snapshots of the others during cleanup, even while a ransomware
  alarm was open there. Now every computer only cleans up its own. If you rename a computer, its earlier snapshots stay
- Important, fixed: If another drive is mounted inside your home folder, or if it contains a separate area (Btrfs subvolume), it was not backed up to drives,
  and Restwell did not tell you. Now it names such folders in the message, in the weekly report and in the setup assistant, and explains how to
  include them. If you back up such a drive to only one of your drives, the overview shows for the others that it is not included there
- Important, fixed: If you backed up your current settings before undoing, the very next backup on the same day could already replace that backup. Now
  Restwell never deletes a backup by itself that you made with “Back up first”
- Fixed: Afterwards it always said “Backed up”, even if the destination does not receive your settings at all, for example because only documents go to the
  cloud. Now Restwell compares exactly the settings concerned with the archive and names what is missing there or has changed since then. Ordinary backups do not take
  longer because of this
- New: Restwell now also offers to back up the current state before you turn settings back
- Fixed: If a new settings file of a program was added after the day of the backup, it silently stayed in effect when you turned that program back. Now it goes to
  the storage area too. If it also contains data, it stays, and Restwell tells you beforehand. If something new appears only between scheduling and the
  restart, Restwell swaps nothing and names it
- Fixed: When turning settings back, Restwell treated some files of Kate, Okular and Konsole like separate programs, so they stayed as they are today. Now they
  belong to these programs. Because this cannot be recognized reliably for every program, a note about it is shown above the selection
- Fixed: If the daily collection of the system settings was running during a backup to the cloud, old and new ones could end up mixed there. Now Restwell leaves
  them out in such a case, tells you and catches up next time
- Fixed: If a file belonged to a group other than your own, this was lost when turning settings back. If the group cannot be restored, Restwell asks you. Files with certain special permissions (setuid,
  setgid) are now refused right away instead of only after the restart
- Fixed: Very large files and models outside your home folder, for example in `/opt`, were missing from the backup without Restwell saying so. Now they are listed in
  the message and in the weekly report, and after a restore in the list of what is still to be done
- Fixed: If your own programs from `/usr/local`, `/opt` or `/srv` were not completely restored, for example because there was not enough space, you did not
  notice. Now it is in the list of what is still to be done
- Fixed: If someone had left a link on your external drive in place of the enclosed instructions, Restwell could overwrite files elsewhere on your computer
  when you plugged the drive in. Now it replaces the link itself
- Fixed: If turning settings back had failed and was not yet discarded, removing Restwell could delete part of it. Now Restwell asks you to decide first
- New: If the Wi-Fi, VPN and printer settings from the chosen time were only backed up incompletely, Restwell uses the nearest complete ones. If there are
  none, it asks you first
- Fixed: If the chosen snapshot was incomplete, Restwell did not say so. Now it warns you
- Fixed: If the system itself was looking for updates while Restwell was being installed, as it often does shortly after booting, the
  installation on Ubuntu and Debian stopped with messages that were hard to understand. Now Restwell waits up to 10 minutes and says why
- Fixed: If Ubuntu or Debian was updating itself while you were restoring your computer with the restore script, programs were missing afterwards. Now
  the script says what it is waiting for and waits up to 10 minutes
- Fixed: If the power failed shortly after the swap, the display still said “scheduled” and undoing was no longer possible. If this has already
  happened to you, this update puts the display right
- Fixed: If the whole folder `/home` goes to the cloud or to a drive, Restwell said after removing another user that they were no longer backed
  up. That was not true. Now Restwell explains what you have to change first
- Fixed: When you removed any source, folders of users removed earlier could disappear from the cloud selection. Now they stay and the weekly
  report points them out
- Fixed: The warning “with data” when turning settings back only looked at what the program folder contained back then. Now it also counts what
  has been added since
- Fixed: If backed-up Wi-Fi, VPN or printer settings were damaged, this went unnoticed when turning them back. Now Restwell stops before
  anything changes, even if only the end of the backed-up data is missing
- Fixed: A backup that the computer catches up on at startup now waits until the settings have been swapped
- Fixed: If you set up a new external drive and backed up to it right away, Restwell could briefly take it for encrypted and ask for a password
  that did not exist. Now it waits until the system knows the new drive
- Fixed: During installation, a step such as “Step 2 of 5” was sometimes missing from the list if it finished very quickly
- Fixed: Shortly after a release, the search for updates sometimes said “There is nothing newer” because GitHub still delivered the previous
  package. Restwell now asks for the newest state first and downloads exactly that one

## Fassung 19 (Testversion 32)
- Important: “Turn back settings” is temporarily locked. It allowed you to return the desktop and programs to the state of an earlier day. Reviews
  found errors that can cause files to be lost in rare cases. The feature is being reworked and will return in a later version. Backing up and
  restoring files to a new folder are not affected
- If you had scheduled this for the next restart, it will no longer be carried out, and Restwell tells you so. What you have already turned back
  stays, and “Undo” still works. Restwell now clearly warns you beforehand that the feature is experimental
- Fixed: If you removed Restwell including all settings, the Wi-Fi, VPN and printer settings that had been set aside when turning back were deleted
  as well. They are now kept, and Restwell tells you where they are

## Fassung 19 (Testversion 31)
- Important, fixed: If you used test version 30 to back up another user of the computer, their documents, pictures and desktop also went to the
  cloud when your own do not. Now only those of their folders go to the cloud that go there from your home as well. Restwell does not change your
  existing selection by itself: Check in the settings under “Cloud” whether it lists folders you do not want. The weekly report points this out
- Important, fixed: If you removed another user again, their folders still went to the cloud. Now “Stop backing up” removes them everywhere in
  one step. What has already been backed up stays in the archives
- Fixed: Another user was shown as “backed up” although they were not selected on any drive or in the cloud. Now you can see where each user is
  backed up to, and Restwell warns if there is no destination
- New: Turn back settings. If you have messed up your desktop or a program, you can return just those settings to an earlier day under
  “Restore”, and Wi-Fi and VPN connections and printers too if you like. Documents and pictures stay as they are. Until now, Restwell could
  only put such files into a new folder, and you had to swap them by hand
- Programs where data such as bookmarks or mail would go back as well are listed separately with a warning. Restwell does not offer keys,
  password stores or settings that could lock you out of the computer
- The settings are swapped at the next restart, before you log in. If the power fails meanwhile, the next start carries on from there. If
  something goes wrong, you can still log in. The last time you turned settings back can be undone
- In the terminal: `sicherung.sh zurueckdrehen`
- If you press Esc to view the messages while the computer starts, everything Restwell does now has “Restwell” in front of it

## Fassung 19 (Testversion 30)
- New: If several people use the computer with their own accounts, you can back up their files as well. Until now, Restwell only backed up
  your own home and did not mention the others. The assistant and the settings (“Other users”) now ask about it, and the weekly report
  reminds you until you have decided. Nobody is included without asking, because anyone who knows the restic password can read everything
- New: Files of another user can be returned to them directly. They end up in a new folder in their home and belong to them
- New: After reinstalling Linux, the restore script recreates the users you backed up, after asking, and restores their homes. They get a new
  password and do not automatically receive administrator rights

## Fassung 19 (Testversion 29)
- New: If you restore your backup on a different Linux distribution, for example Fedora instead of Ubuntu, Restwell looks for your programs
  there, even if the package has a different name. It shows the list with a warning and only installs after your OK. It leaves out the
  kernel, drivers and similar parts of the old system. Before, you only got a list to install yourself
- With such a change, Restwell also warns before taking over the system settings, because they often do not fit

## Fassung 19 (Testversion 28)
- Important, fixed: If the cloud backup and a backup to a drive ran at the same time, they could overwrite each other's notes (bug in test
  version 27). In the worst case, the comparison that detects ransomware would have been skipped, and Restwell would have deleted old
  snapshots that it would otherwise have kept. Now every backup writes to its own file
- Fixed: With restic 0.20, for example on Arch, no new backup could be made in an archive with a damaged entry. Restwell now continues to
  back up, reads all files again for this and asks you to check the archive
- Fixed: If the connection dropped while the list of snapshots was being read during a restore, the warning that there might be newer
  ones could be missing
- Fixed: If a different speed limit applied at the start of the cloud backup than the last time, for example by day instead of by night,
  Restwell could stop it once while it was still preparing and start over. This cost time, no data was lost
- New: While a backup is being prepared, the overview shows what is happening and since when, for example "Connecting to the cloud
  storage" or "Looking for old locks in the archive". Before, it only said "Preparing", and the program seemed to hang
- New: Every line in the log starts with date and time. "Detailed" also shows every single step if you want. In the terminal, use
  `sicherung.sh protokoll cloud ausfuehrlich`
- When Restwell pauses or restarts the cloud backup by itself, the reason is now always in the log

## Fassung 19 (Testversion 27)
- Fixed: If the computer's clock was set back, Restwell could record the wrong snapshot as complete after a backup, in the worst case an
  incomplete one. It now records exactly the snapshot that restic has just created
- Fixed: Restwell compares every new backup with the previous one to detect ransomware. A failed comparison is done later. If another
  error occurred then, it could count as done anyway. It now stays pending until it has succeeded, even across a crash. Until then
  Restwell does not delete any old snapshots in this archive
- Fixed: If a new backup could not be recorded as complete, only the log said so, and old snapshots were deleted anyway. They are now
  kept, the message points it out, and the external drive is shown in yellow
- Fixed: If restic, the backup program behind Restwell, could not read the list of snapshots or could not write a note, it reported success
  anyway. Restwell relied on this and in the worst case would have deleted old snapshots too early. It now also evaluates the error
  messages and looks into the archive after every note. When in doubt, it deletes nothing
- Fixed: restic 0.20, for example on Arch, no longer lists any snapshots as soon as a single entry is damaged. The guided restore then
  stopped immediately, and the cloud backup might not have made any progress. Restwell now continues to back up and, when restoring,
  offers all snapshots that are still readable, with a warning
- Fixed: If the system disk is full, Restwell cannot remember pending checks. It then continues to back up, but does not delete any old
  snapshots and points this out
- Fixed: If a folder from the cloud selection was missing and the connection failed briefly at the same time, the cloud backup could still
  count as complete. In this case Restwell now stops and tries again later
- Fixed: If you restored Linux several times from different snapshots, system settings from an earlier attempt could be applied as well,
  for example an old service. The reason: the old `/etc` was unpacked into the same folder `/root/etc-alt` every time. Now every attempt
  gets its own. Whatever an earlier attempt has already applied to the system stays there
- Fixed: "Open snapshots as folder" failed on openSUSE and Arch if the program `fusermount` was missing there. Opening needs it, but the
  installation did not fetch it. Restwell now installs the matching package as well, also when updating

## Fassung 19 (Testversion 26)
- New: If the weekly report or a check you started yourself finds damage in an archive, Restwell warns you immediately with a separate
  message on the screen and, if set up, via Telegram. Until now this was only in the report or in the result of the check and easy to
  miss. The same damage is only reported once

## Fassung 19 (Testversion 25)
- Fixed: If the computer failed at a bad moment while backing up to a drive, an incomplete backup could count as complete and be picked
  for restoring without a warning. Now every new backup only counts as complete once this has been recorded in the archive. In the
  cloud this was already the case
- Fixed: When Restwell found damage in an archive, it stopped deleting old snapshots, but still deleted intermediate snapshots, which
  large backups create along the way. These are now kept as well. They also only disappear after the new backup has been compared for
  suspicious changes and, on external drives, the archive has been checked
- Fixed: Restwell compares every new backup with the previous one to detect ransomware that encrypts files. If this comparison was not
  possible, it deleted old snapshots anyway. They are now kept, and the comparison is done next time
- Fixed: If you restored Linux several times from different snapshots, programs from an earlier attempt could be installed as well. Now
  every attempt gets its own working folder
- Fixed: If a folder from the cloud selection was missing, only the log said so. The message now points it out. If the folder was still
  included in the last complete cloud backup, the new one counts as incomplete until it is back or you remove it from the selection
- Fixed: The backup report showed an external drive in green although damage in its archive was known. The report and the overview now
  warn you, the overview also for the internal drive and the cloud
- Fixed: "Open snapshots as folder" and `sicherung.sh oeffnen` failed on Ubuntu 26.04 with "Permission denied". This lets you browse old
  backups like normal folders. The reason: Ubuntu now only allows such folders in certain places, and `/run` is not one of them.
  Restwell now uses `/mnt/sicherung-staende`
- Fixed: If no VeraCrypt drive was set up, mounting in the terminal stopped with an incomprehensible error. It now says that the drive
  is not registered
- Fixed: If several snapshots were created within the same second, restoring could take the older one for the newest

## Fassung 19 (Testversion 24)
- Fixed: On systems with restic older than version 0.17, for example Ubuntu 24.04, the connection test for the cloud always reported
  "No connection", even if there was just no archive yet or the password was wrong. It now gives the actual reason
- Fixed: If a backup ended abruptly, for example because of a crash or power failure, the archive stayed locked. New backups kept
  working, but deleting old snapshots and checking the archive failed every time. With restic older than version 0.17, pausing a cloud
  upload was enough to cause this. Restwell now removes such old locks itself, in the cloud as well, and reports it in the log, at the
  end of the backup and in the backup report. Running backups and backed up data are not affected
- The archive check now distinguishes three results: in order, damaged, or not possible, for example without a connection. Until now,
  everything other than "in order" looked like damage
- If an archive is damaged, Restwell no longer deletes old snapshots in it until a check of the whole archive finds no errors. It also
  checks archives on external drives before deleting old snapshots there, not afterwards
- During installation and updates, Restwell now checks whether restic, systemd, Python and curl are recent enough. If something is too
  old, it names the version found and the version needed
- Fixed: With restic older than version 0.17, the log said "0 B compressed", although restic just does not report the size there

## Fassung 19 (Testversion 23)
- Fixed: When restoring after a fresh installation of Linux, only programs and settings came back with restic older than version 0.17,
  for example on Ubuntu 24.04, but not your own files in the home folder. The reason: Restwell called restic with the option
  `--overwrite if-changed`, which skips identical files that are already there. This option only exists since restic 0.17. Older
  versions stop at once when they see an unknown option, before restoring a single file. Restwell now checks first whether restic knows
  the option and leaves it out otherwise. Identical files are then written again too, which only takes longer. The backups themselves
  were not affected and can now be restored in full

## Fassung 19 (Testversion 22)
- New: Restwell can be removed from the computer again, under "Settings", "Remove" or with `sicherung.sh deinstallieren`. The archives
  with your backups always stay where they are, on drives and in the cloud
- When removing it, you have a choice: Either your settings and the stored restic password stay on the computer. After a new
  installation, everything then continues as before. Or Restwell deletes them as well. For that you have to type in the restic
  password once, to prove that you still have it. Without this password, nobody can get to your backups anymore
- Fixed: Restwell also backs up which programs are installed. If this could not be determined, an empty list replaced the old one. Now
  the last usable list is kept, and the daily backup points it out
- Fixed: When restoring programs and system settings, Restwell also used incomplete snapshots without a warning. It now prefers complete
  ones. If there is only an incomplete one, it warns you
- Fixed: When restoring on Arch Linux, the system is updated first. If that fails, Restwell no longer installs any programs, because new
  programs on an outdated Arch can damage the system
- Fixed: Restwell needs some small programs that not every distribution includes, for example `perl` on Fedora or `cmp` and `diff` on
  openSUSE. Installation and updates now check this and install what is missing
- The overview and the backup report now show if a cloud backup has not yet been confirmed as complete. The next upload takes care of it

## Fassung 19 (Testversion 21)
- Restwell can now also be installed on Fedora, Arch, openSUSE and Debian. It gets missing programs through the package manager of the
  system. This was tested in virtual machines, on real computers only Kubuntu 26.04 so far
- On these distributions, too, Restwell remembers the installed programs and installs them again after a fresh installation. If the new
  system is a different distribution than the old one, you get a list of the programs instead
- If Snap or Flatpak (package formats for programs) is not available on the new system, Restwell puts a list of the programs previously
  installed that way into the home folder. Until now they were missing without a notice
- Fixed: If the archive was on the system disk, restoring stopped because the archive could not be opened
- The self-test `sicherung.sh schutz` now also reports if the backup service does not start at all

## Fassung 19 (Testversion 20)
- When updating Restwell, the list of changes appears in the selected language. If a translation is missing, the entry is shown in
  English, otherwise in German

## Fassung 19 (Testversion 19)
- If a backup was interrupted by restarting the computer, it continues as soon as the drives it needs are there. Until now, Restwell
  waited another quarter of an hour
- If a cloud upload is interrupted, the overview says that it continues by itself after 20 minutes at the latest, if all drives are there
- Fixed: After logging in, the overview showed the internal drive as "Not reachable" for up to a minute although it was already mounted.
  In the first minutes it now says "Not ready yet" instead of a red warning
- If a backup is waiting for a missing drive or for another backup to finish, the log now says so. If a drive is missing for a backup to
  an external drive, there is also a notification. Until now it looked as if Restwell was stuck
- After the backup, Restwell switches external drives off. The note that a switched off drive is still inserted and can be removed now
  also appears if a second external drive is connected at the same time

## Fassung 19 (Testversion 18)
- New: The assistant sets up cloud backups to a Hetzner Storage Box or your own server (SFTP), in the app and in the terminal with
  `sicherung.sh sftp-neu`. You no longer have to type in commands. The provider's password is needed once and not saved
- When setting up a Hetzner Storage Box, Restwell compares the fingerprint of the server with the one published by Hetzner and warns you
  if it differs. This reveals another server pretending to be it
- If you change the login details for the cloud, the previous ones stay in use until the connection with the new ones has worked
- Fixed: After changing the cloud provider or the folder, the cloud backup got stuck. It now creates a new archive there
- If Restwell finds suspiciously many changed files during a backup to an external drive (ransomware alarm), the message now says that
  the new backup is already on the drive. The older ones are kept as long as the alarm is open
- A new ransomware alarm appears in the app at once instead of after up to a minute. The message also says where to clear it after you
  have checked it
- The overview and `sicherung.sh platten` show which external drive was switched off last and is probably still inserted. All others now
  say "not connected" instead of "switched off, can be removed"
- Fixed: After an update of Restwell, it always said that a running cloud upload had continued. This is now really checked
- Fixed: If the language was changed during a backup, its messages appeared in both languages mixed together
- Fixed: The self-test `sicherung.sh schutz` listed some drives twice

## Fassung 19 (Testversion 17)
- New: Restwell is also available in English: app, terminal, reports and Telegram. Change it under "Settings", "Sprache / Language" or
  with `sicherung.sh sprache en`. If Restwell is already set up, it stays in German. Every further language is one file in
  `paket/sprachen`
- A new cloud backup only counts as complete once this has been recorded in the cloud as well. This way even a new computer recognises
  incomplete backups. Cloud backups from earlier versions remain usable without this record
- If there are only incomplete snapshots, restoring does not pick one by itself. You then choose one explicitly
- On newly set up computers, the preselected folders for the cloud and the place of the decoy file, which gives away ransomware, follow
  the language of the system, for example `Documents` instead of `Dokumente`
- When updating Restwell, you see which step is running: connecting, downloading (with amount), comparing or collecting the system
  settings
- The version is now shown as "Restwell 19"

## Fassung 19 (Testversion 16)
- If a large backup is interrupted, what was already backed up stays available until a complete backup has succeeded
- The overview and the backup report no longer count incomplete backups as complete, but show them in yellow
- Restoring picks the newest complete snapshot by itself. If there is a newer incomplete one, it is mentioned and you can choose it
  instead

## Fassung 19 (Testversion 15)
- When updating Restwell, it now says what it is waiting for, for example the download

## Fassung 19 (Testversion 14)
- Only for trying out the update function. Nothing changed in the program

## Fassung 19 (Testversion 13)
- The program is now called Restwell. Commands, settings and archives keep their previous names
- New: Restwell can be updated from within the program, under "Settings", "Update" or with `sicherung.sh update`. It never updates itself
  on its own
- The installed version is shown under "Settings", "Update" and in `sicherung.sh fassung`

## Fassung 19 (Testversion 12)
- Large backups create intermediate snapshots along the way. If one is interrupted, what was backed up until then can be restored
- Incomplete backups are marked. When old snapshots are deleted, they do not push out complete ones
- The ransomware alarm checks external backups for suspicious changes even if the backup to the internal drive failed before
- If several computers back up to the same archive, Restwell treats their snapshots separately
- If you restore an older snapshot, Restwell also takes programs and system settings from the same time
