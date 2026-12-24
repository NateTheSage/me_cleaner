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

"""Independent checks on the result, before anything is written."""

from .image import Error


def changed_offsets(before, after):
    for start in range(0, len(before), 4096):
        old = before[start:start + 4096]
        new = after[start:start + 4096]
        if old != new:
            for i, (a, b) in enumerate(zip(old, new)):
                if a != b:
                    yield start + i, a, b


def verify_changes(before, after, me_start, me_end, descriptor_masks,
                   me_writable, me_table_end):
    """Check that nothing but the requested changes has been made.

    descriptor_masks maps the offset of each 32-bit word that can change
    outside of the ME region to the mask of the bits that can change.
    If me_table_end is not None, the changes in the ME region after that offset
    can only be erasures.
    """
    for offset, old, new in changed_offsets(before, after):
        if me_start <= offset < me_end:
            valid = me_writable and (me_table_end is None or new == 0xff or
                                     offset < me_table_end)
        else:
            mask = descriptor_masks.get(offset & ~3, 0)
            valid = (old ^ new) & ~(mask >> (offset & 3) * 8) & 0xff == 0

        if not valid:
            raise Error("Internal error: unexpected change at {:#x}, nothing "
                        "has been written".format(offset))


def verify_fpt(me, fw, kept, before):
    """Check the FPT and the content of the additional kept partitions."""
    header = me.read(0, 0x30)
    entries = int.from_bytes(header[0x14:0x18], "little")
    table = [me.read(0x30 + i * 0x20, 0x20) for i in range(entries)]
    ftpr = [int.from_bytes(entry[0x8:0xc], "little") for entry in table
            if entry[:4] == b"FTPR"]

    if sum(header[0x10 if fw.gen == 3 else 0:]) & 0xff != 0 or \
       ftpr[:1] != [fw.ftpr_offset]:
        raise Error("Internal error: the resulting partition table is not "
                    "valid, nothing has been written")

    for partition in kept:
        start = me.start + partition.offset
        if partition.name != "FTPR" and \
           me.read(partition.offset, partition.length) != \
           before[start:start + partition.length]:
            raise Error("The {} partition was meant to be kept, but it "
                        "overlaps a removed one: keep that too. Nothing has "
                        "been written".format(partition.name))
