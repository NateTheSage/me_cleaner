# me\_cleaner

_me\_cleaner_ is a Python script able to modify an Intel ME firmware image with
the final purpose of reducing its ability to interact with the system.

## Intel ME

Intel ME is a co-processor integrated in all post-2006 Intel boards, which is
the base hardware for many Intel features like Intel AMT, Intel Boot Guard,
Intel PAVP and many others. To provide such features, it requires full access to
the system, including memory (through DMA) and network access (invisible to
the user).

Unlike many other firmware components, the Intel ME firmware can be neither
disabled nor reimplemented, as it is tightly integrated in the boot process and
it is signed.

This poses an issue both to the free firmware implementations like [coreboot](
https://www.coreboot.org/), which are forced to rely on a proprietary, obscure
and always-on blob, and to the privacy-aware users, who are reasonably worried
about such firmware, running on the lowest privilege ring on x86.

## What can be done

Before Nehalem (ME version 6, 2008/2009) the ME firmware could be removed
completely from the flash chip by setting a couple of bits inside the flash
descriptor, effectively disabling it.

Starting from Nehalem the Intel ME firmware can't be removed anymore: without a
valid firmware the PC shuts off forcefully after 30 minutes, probably as an
attempt to enforce the Intel Anti-Theft policies.

However, while Intel ME can't be turned off completely, it is still possible to
modify its firmware up to a point where Intel ME is active only during the boot
process, effectively disabling it during the normal operation, which is what
_me\_cleaner_ tries to accomplish.

## Platform support

_me\_cleaner_ currently works on [most of the Intel platforms](
https://github.com/corna/me_cleaner/wiki/me_cleaner-status); while this doesn't
mean it works on all the boards (due to the different firmware implementations),
it has been proven quite reliable on a great number of them.

## Usage

_me\_cleaner_ should handle all the steps necessary to the modification of an
Intel ME firmware with the command:

      $ python3 me_cleaner.py -S -O modified_image.bin original_dump.bin

Python 3.10 or later is required, without any additional package. `me_cleaner.py`
needs the `mecleaner` directory next to it, unless it has been installed with
`pip install .`. `python3 tools/build_single.py` creates `me_cleaner.pyz`, a
single file that works alone; it's also in the [releases](
https://github.com/NateTheSage/me_cleaner/releases). To check that a download was
built by this repository's CI, with the GitHub CLI:

      $ gh attestation verify me_cleaner.pyz --repo NateTheSage/me_cleaner

However, obtaining the original firmware and flashing back the modified one is
usually not trivial, as the Intel ME firmware region is often non-writable from
the OS (and it's not a safe option anyways), requiring the use of an external
SPI programmer.

The changes are checked before anything is written: if the image isn't
supported, its signature isn't valid or anything unexpected happens, the input
is left untouched and no output is created. This says nothing about whether
your board will boot with the modified firmware, so always keep a backup of the
original dump.

## ME 12 and later

From ME 12 (Coffee Lake) onwards the firmware can't be stripped, but it can be
asked to disable itself with the HAP bit:

      $ python3 me_cleaner.py -s -O modified_image.bin original_dump.bin

The position of the bit depends on the chipset. ME 12, 14, 15 and 16 are
supported on the platforms listed in [docs/platforms.md](docs/platforms.md),
everything else is refused. **None of these positions has been confirmed by a
hardware test of this version yet.** If you can recover from a failed flash,
[docs/testing.md](docs/testing.md) explains how to test one and report the
result; the confirmed machines are in
[docs/compatibility.md](docs/compatibility.md).

Intel PTT, the firmware TPM, is part of the ME: before disabling it make sure
that your disk encryption doesn't depend on it (see the guide).

On the laptops that only support Modern Standby (S0ix) expect a higher power
usage during the suspension: System76 has measured around 3 W instead of 1 W.

## Results

For generation 1 (before Nehalem, ME version <= 5) this tool removes the whole
ME firmware and disables it completely.

For generation 2 (Nehalem-Broadwell, ME version between 6 and 10) this tool
removes almost everything, leaving only the two fundamental modules needed for
the correct boot, `ROMP` and `BUP`. The firmware size is reduced from 1.5 MB
(non-AMT firmware) or 5 MB (AMT firmware) to ~90 kB.

For generation 3 (Skylake and Kaby Lake, ME version 11) the ME subsystem and
the firmware structure have changed, requiring substantial changes
in _me\_cleaner_. The fundamental modules required for the correct boot are now
four (`rbe`,  `kernel`, `syslib` and `bup`) and the minimum firmware size is
~300 kB (from the 2 MB of the non-AMT firmware and the 7 MB of the AMT one).

On some boards the OEM firmware fails to boot without a valid Intel ME firmware;
in the other cases the system should work with minor inconveniences (like longer
boot times or warning messages) or without issues at all.

Obviously, the features provided by Intel ME won't be functional anymore after
the modifications.

## Documentation

The detailed documentation about the working of _me\_cleaner_ can be found on
the page ["How does it work?" page](
https://github.com/corna/me_cleaner/wiki/How-does-it-work%3F).

Various guides and tutorials are available on the Internet, however a good
starting point is the ["How to apply me_cleaner" guide](
https://github.com/corna/me_cleaner/wiki/How-to-apply-me_cleaner).

## Development

| Module         | Content                                                    |
|----------------|------------------------------------------------------------|
| `image.py`     | Flash image, regions and flash descriptor                  |
| `firmware.py`  | Parsing, identification and signature of the firmware      |
| `platforms.py` | Supported platforms and position of the disable bits       |
| `strip.py`     | Removal and relocation of the partitions and modules       |
| `verify.py`    | Checks on the result, independent from the code above      |
| `output.py`    | Writing of the files                                       |
| `report.py`    | Summary printed by `-c`, for the hardware reports          |
| `status.py`    | Status of the ME on the running system                     |
| `cli.py`       | Command line and sequence of the operations                |

See [CONTRIBUTING.md](CONTRIBUTING.md) to add a chipset, report a result or
make a release, and [CHANGELOG.md](CHANGELOG.md) for the changes since v1.2.
