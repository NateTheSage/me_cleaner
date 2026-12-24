# Testing on real hardware

**A wrong flash can leave the computer unable to boot.** Do this only on a
machine that you can afford to lose, and only if you can write its flash with an
external programmer while it's off.

## Before starting

 * **Disk encryption**: Intel PTT, the firmware TPM, is part of the ME and stops
   working with it. If the disk is unlocked by the TPM (BitLocker, but also
   systemd-cryptenroll or Clevis on Linux) get the recovery key and suspend the
   protection first, even with a separate TPM, since the measurements can
   change.
 * **Boot Guard and vendor protections**: some machines verify the descriptor or
   restore it from a second chip (reported for the ThinkPads with vPro since
   the 12th generation). There are reports of boot loops on recent Gigabyte
   boards and of a failed boot on an MSI Z790, see
   [platforms.md](platforms.md#reports-from-other-tools). The change can be reverted, or the machine can refuse
   to boot until the original is flashed back.
 * **Voltage**: check the datasheet of the flash chip. Many recent ones are at
   1.8 V and a 3.3 V programmer damages them.
 * Things that stop working: AMT, PTT, some DRM. The power usage in Modern
   Standby can increase, and the boot can be slower.

## Procedure

 1. If the system still boots, save the initial status of the ME (Linux):

        sudo python3 -m mecleaner.status

    If it's already `DISABLED` the test isn't meaningful.

 2. Remove the power and the battery, then read the whole flash **twice** with
    the programmer and compare the two dumps. If they are different, fix the
    connection before going on. Keep a copy on another computer.

 3. Check the dump. It has to recognize the platform, with a valid signature:

        python3 me_cleaner.py -c original.bin

 4. Set the bit. Always use `-O`:

        python3 me_cleaner.py -s -O modified.bin original.bin

 5. Write `modified.bin` with the programmer and verify it. With `-s` only one
    bit of the descriptor changes.

 6. Boot, then shut down and remove the power for some seconds (cold boot), and
    boot again. The first boot can take some minutes. If it doesn't boot, write
    `original.bin` back.

 7. Repeat step 1: it should be `DISABLED` now. Then dump the flash again and
    run `me_cleaner.py -c` on the new dump: the bit should still be `SET`.

 8. Check at least suspend and resume, network, audio and shutdown, and use it
    for more than 30 minutes.

 9. Open a *Hardware report* in the issues, **also if it didn't work**.

## What to share

The reports printed by `me_cleaner.py -c` and `mecleaner.status` don't contain
serial numbers or addresses. **Never publish a whole dump**: it contains the
serial number, the MAC address, the Windows key and other personal data.
