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

# Major versions that can be modified, for each generation. Anything else is
# refused: in particular from ME 12 onwards the firmware has a different layout
# and the position of the HAP bit depends on the PCH.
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


def is_supported(fw):
    variants = SUPPORTED_VERSIONS.get(fw.gen, {})
    if fw.known_key:
        return fw.version[0] in variants.get(fw.variant, ())
    # The variant is only a guess
    return any(fw.version[0] in majors for majors in variants.values())
