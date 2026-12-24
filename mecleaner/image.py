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

"""Access to the flash image, its regions and the Intel Flash Descriptor."""

from struct import pack, unpack

DESCRIPTOR_MAGIC = b"\x5a\xa5\xf0\x0f"
FPT_MAGIC = b"$FPT"


class Error(Exception):
    """An error to be reported to the user: nothing has been written."""


class Region:
    """A bounds-checked part of the image. The offsets are relative to it."""

    def __init__(self, image, start, end):
        self.image = image
        self.start = start
        self.end = end

    @property
    def size(self):
        return self.end - self.start

    def _check(self, start, end):
        if not 0 <= start <= end <= self.size or \
           self.start + end > len(self.image):
            raise Error("The firmware is corrupted: it refers to data outside "
                        "of its region ({:#x} - {:#x})".format(start, end))

    def read(self, offset, size):
        self._check(offset, offset + size)
        offset += self.start
        return bytes(self.image[offset:offset + size])

    def read_u32(self, offset):
        return unpack("<I", self.read(offset, 4))[0]

    def write(self, offset, data):
        self._check(offset, offset + len(data))
        offset += self.start
        self.image[offset:offset + len(data)] = data

    def write_u32(self, offset, value):
        if not 0 <= value <= 0xffffffff:
            raise Error("The firmware is corrupted: invalid value for {:#x}"
                        .format(offset))
        self.write(offset, pack("<I", value))

    def erase(self, start, end):
        if start < end:
            self.write(start, b"\xff" * (end - start))

    def move(self, offset_from, size, offset_to):
        data = self.read(offset_from, size)
        self._check(offset_to, offset_to + size)
        self.erase(offset_from, offset_from + size)
        self.write(offset_to, data)


def flreg_to_start_end(flreg):
    return (flreg & 0x7fff) << 12, (flreg >> 4 & 0x7fff000 | 0xfff) + 1


def start_end_to_flreg(start, end):
    return (start & 0x7fff000) >> 12 | ((end - 1) & 0x7fff000) << 4


class Descriptor:
    """The Intel Flash Descriptor of a full dump."""

    def __init__(self, image):
        # In the ICH (generation 1) the descriptor starts with the magic
        self.is_ich = image[:4] == DESCRIPTOR_MAGIC

        flash = Region(image, 0, len(image))
        flmap0, flmap1, flmap2 = \
            unpack("<III", flash.read(0x4 if self.is_ich else 0x14, 0xc))
        self.frba = flmap0 >> 12 & 0xff0
        # Number of PCH straps, which identifies the PCH family
        self.strap_count = flmap1 >> 24
        self.fmba = (flmap1 & 0xff) << 4
        # ICH/PCH straps (FISBA in generation 1) and MCH straps
        self.fpsba = flmap1 >> 12 & 0xff0
        self.fmsba = (flmap2 & 0xff) << 4

        flreg = unpack("<III", flash.read(self.frba, 12))
        self.region = Region(image, *flreg_to_start_end(flreg[0]))
        self.bios_start, self.bios_end = flreg_to_start_end(flreg[1])
        self.me_start, self.me_end = flreg_to_start_end(flreg[2])

    @property
    def has_me(self):
        return self.me_start < self.me_end
