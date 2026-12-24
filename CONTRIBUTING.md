# Contributing

A mistake here can leave somebody with a computer that doesn't boot. When in
doubt me_cleaner refuses the image, and what isn't proven is said to be so.

You can help without writing code: see [docs/testing.md](docs/testing.md) to
test a machine, or open an *Unsupported platform* issue with the output of
`me_cleaner.py -c`, which doesn't need any flashing.

**Never publish firmware dumps**, neither in the issues nor in the repository:
they contain serial numbers, MAC addresses and license keys.

## Changes

    python3 -m pip install pytest
    python3 -m pytest tests

 * Only the Python standard library, from Python 3.10 onwards
 * Every fix has a test that fails without it
 * `tests/golden.json` guarantees that the output for ME 6-11 doesn't change.
   Record it again only if the change is intended, and explain why in the commit
 * If you change what is written, say on which hardware you have tried it, or
   that you haven't
 * Add a line to `CHANGELOG.md` if the users can notice the change

## Adding a chipset (ME 12 and later)

The HAP bit is in a strap whose position depends on the chipset. You need the
report of `me_cleaner.py -c`, which gives the ME version and the number of
straps, and the position from **two independent sources**: a guess is worse than
a refusal. Then:

 1. add an entry to `PLATFORMS` in `mecleaner/platforms.py`
 2. add the row to the table in `docs/platforms.md`, with the sources
 3. add each version to `HAP` in `tests/test_me_cleaner.py`. Write the offset
    by hand from the source, since the test exists to catch a wrong entry

The tests fail if one of the three is missing. The platform stays marked as not
tested until there is a hardware report.

A new public key only needs a line in `PUBKEYS_MD5` (`mecleaner/firmware.py`),
if the signature is valid and the image comes from the vendor.

## Accepting a hardware report

See [docs/compatibility.md](docs/compatibility.md). Check that the two reports
are of the same machine and made after the cold boot, then add the row. For the
first *works* of a platform also set `tested=True`.

If a report says that a supported platform doesn't boot, first stop the damage:
remove the entry and release, then investigate.

## Maintaining

 * **Releases**: set `__version__`, put the date in `CHANGELOG.md` instead of
   *unreleased*, merge, then push the tag `v<version>`. GitHub Actions checks
   it and prepares a draft: read it, compare `me_cleaner.pyz` with the one built
   by `tools/build_single.py` on your computer, then publish. Set `__version__`
   to the next `.dev0`.
 * A release that adds platforms not tested on hardware says so at the top.
 * **More than one person** should be able to merge and release. Give access to
   who has a history of good public contributions, not to who insists for it.
   Changes to `platforms.py`, `strip.py`, the workflows and `tools` should be
   read by somebody other than their author.
 * **Once a year**: update the Python versions in the workflow, drop the ones no
   longer supported, update the actions.
 * The relation with the original project is in
   [docs/upstream.md](docs/upstream.md).
