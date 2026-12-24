# Compatibility list

The machines on which the result of this version has been flashed. There are no
reports yet: for ME 11 and earlier see also the [list of the original project](
https://github.com/corna/me_cleaner/wiki/me_cleaner-status).

| Machine | PCH | ME version | Options | me_cleaner | Result | Report |
|---------|-----|------------|---------|------------|--------|--------|

*Result* is one of:

 * **works**: the machine boots, and after a cold boot the ME is disabled
 * **no effect**: the machine boots, but the ME is still running
 * **reverted**: the firmware has restored the original descriptor
 * **no boot**: the original firmware had to be flashed back

## Adding a report

A *works* row needs a public report with both:

 1. the report of `me_cleaner.py -c` on a **new** dump, made after the cold
    boot, with the disable bit *SET*
 2. the output of `mecleaner.status` after the same boot with `ME: DISABLED`
    (or `intelmetool -m` with `Soft Temporary Disable`)

The first alone only proves that the bit was written, the second alone could be
the work of the BIOS, which can disable the ME by itself. An ME that isn't
visible isn't enough, since the BIOS can hide it.

*PCH* must be the name printed by me_cleaner. With the first *works* row of a
platform also set `tested=True` in `mecleaner/platforms.py` and *yes* in
[platforms.md](platforms.md); the tests check that the three agree. The bad
results are as important as the good ones: after a *no effect* or a *no boot*
that can't be explained otherwise, remove the platform until it's clear why.
