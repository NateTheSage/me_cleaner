# Changelog

## 1.3b1 (2026-12-24)

**This is a beta. On ME 12 and later nobody has tested this version on real
hardware yet: a wrong flash can leave the computer unable to boot.** Use it only
if you have an external programmer and a backup of the original firmware, and
read the [testing guide](
https://github.com/NateTheSage/me_cleaner/blob/v1.3b1/docs/testing.md) first,
also for the disks unlocked by the TPM. Failures have been [reported with other
tools](
https://github.com/NateTheSage/me_cleaner/blob/v1.3b1/docs/platforms.md#reports-from-other-tools)
on the ThinkPad T14 Gen 3, an MSI Z790 and recent Gigabyte boards.

Please [report the result](
https://github.com/NateTheSage/me_cleaner/issues/new/choose), good or bad.

### New

 * HAP bit (`-s`) on ME 12, 14, 15 and 16, for the platforms in
   `docs/platforms.md`. **Not confirmed yet by a hardware test.**
 * `-c` prints a report without personal data, to be shared
 * `mecleaner.status` shows if the ME of the running system is disabled (Linux)
 * The signatures of ME 12 and later are checked
 * `me_cleaner.pyz`, a single file with everything

### Changed

 * Python 3.10 or later is required
 * `me_cleaner.py` needs the `mecleaner` directory next to it. Use
   `me_cleaner.pyz` if you want a single file
 * Nothing is written until all the changes have been checked. Images with an
   invalid signature or an unsupported version are refused

### Fixed

 * Crash on the images with ME 1-5
 * With `-w` and `-b`, a partition to keep was partially erased if it overlapped
   a removed one

With the images that both can process, the output for ME 6-11 is identical to
the one of v1.2, except for the last fix.

## 1.2 and earlier

See the [releases of the original project](
https://github.com/corna/me_cleaner/releases).
