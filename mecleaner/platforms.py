# me_cleaner - Tool for partial deblobbing of Intel ME/TXE firmware images
# Copyright (C) 2016-2018 Nicola Corna <nicola@corna.info>
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#

"""What is known about each platform: supported versions and disable bits."""

from dataclasses import dataclass

# Major versions that can be stripped, for each generation
SUPPORTED_VERSIONS = {
    1: {"ME": range(1, 6)},
    2: {"ME": range(6, 11), "TXE": (1, 2), "SPS": (2, 3)},
    3: {"ME": (11,), "TXE": (3,), "SPS": (4,)}
}


@dataclass(frozen=True)
class DisableBit:
    """The bit that asks the ME to disable itself after the initialization."""
    name: str
    strap: int
    bit: int

    @property
    def offset(self):
        """Offset of the strap from the beginning of the PCH straps."""
        return self.strap * 4

    @property
    def mask(self):
        return 1 << self.bit


DISABLE_BITS = {
    2: DisableBit("AltMeDisable", 10, 7),
    3: DisableBit("HAP", 0, 16),
}


@dataclass(frozen=True)
class Platform:
    """An ME 12+ platform: the position of the HAP bit depends on the PCH.

    The PCH is recognized from the number of straps in the descriptor. The
    minor version matters, since some of them are for different chipsets (e.g.
    14.5 is for Comet Lake V, 15.40 for Elkhart Lake).
    """
    name: str
    versions: tuple         # (major, minor)
    strap_count: int
    hap_strap: int
    sources: tuple          # See SOURCES in docs/platforms.md
    # Whether somebody has reported that the ME is disabled after flashing
    tested: bool = False


# To add a platform see CONTRIBUTING.md: at least two independent sources, a
# line in docs/platforms.md and one in the tests. Leave out what isn't certain,
# a wrong strap can prevent the boot.
PLATFORMS = (
    Platform("Cannon Point-LP", ((12, 0),), 69, 28,
             ("me_cleaner#384", "me_cleaner_thinkpad", "descriptors")),
    Platform("Cannon Point-H", ((12, 0),), 90, 32,
             ("me_cleaner_thinkpad", "descriptors")),
    Platform("Comet Point-LP", ((14, 0), (14, 1)), 69, 28,
             ("dasharo", "me_cleaner_thinkpad", "descriptors")),
    Platform("Comet Point-H", ((14, 0), (14, 1)), 90, 32,
             ("dasharo", "me_cleaner#384", "descriptors")),
    Platform("Tiger Point-LP", ((15, 0),), 70, 31,
             ("dasharo", "me_cleaner#384", "descriptors")),
    Platform("Tiger Point-H", ((15, 0),), 101, 37,
             ("dasharo", "me_cleaner_thinkpad", "descriptors")),
    Platform("Alder Point-P", ((16, 0), (16, 1)), 70, 31,
             ("dasharo", "ifdtool", "descriptors")),
    Platform("Alder Point-S", ((16, 0), (16, 1)), 115, 55,
             ("dasharo", "ifdtool", "me_cleaner#384", "descriptors")),
)


def is_strippable(fw):
    variants = SUPPORTED_VERSIONS.get(fw.gen, {})
    if fw.known_key:
        return fw.version[0] in variants.get(fw.variant, ())
    # The variant is only a guess
    return any(fw.version[0] in majors for majors in variants.values())


def find_platform(fw, strap_count):
    """Return the ME 12+ platform, None if it isn't known."""
    if fw.gen != 4 or fw.variant != "ME":
        return None
    return next((p for p in PLATFORMS if fw.version[:2] in p.versions and
                 p.strap_count == strap_count), None)


def find_disable_bit(fw, strap_count):
    """Return the DisableBit of this firmware, None if it isn't known."""
    if fw.gen == 4:
        platform = find_platform(fw, strap_count)
        return DisableBit("HAP", platform.hap_strap, 16) if platform else None
    return DISABLE_BITS.get(fw.gen) if is_strippable(fw) else None
