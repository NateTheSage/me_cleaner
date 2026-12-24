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

"""Summary of the platform, to be pasted in the hardware reports."""

from . import __version__
from .platforms import find_disable_bit, find_platform


def dump_straps(descriptor):
    count = min(descriptor.strap_count,
                (descriptor.region.size - descriptor.fpsba) // 4)
    straps = [descriptor.region.read_u32(descriptor.fpsba + i * 4)
              for i in range(count)]
    for i in range(0, count, 8):
        yield "  {:3}: {}".format(i, " ".join("{:08x}".format(strap)
                                              for strap in straps[i:i + 8]))


def make_report(descriptor, fw, image_size, error=None):
    """Return the report. It doesn't contain data that identify the machine.

    The straps are included only if the position of the HAP bit isn't known,
    since they are what is needed to find it.
    """
    lines = ["me_cleaner: " + __version__]

    if fw:
        lines += ["Firmware: {} {} (generation {}, {} key)"
                  .format(fw.variant, fw.version_string, fw.gen,
                          "known" if fw.known_key else "UNKNOWN")]
    else:
        lines += ["Firmware: not recognized ({})".format(error)]

    lines += ["Image: {:#x} bytes".format(image_size)]
    if descriptor:
        lines += ["PCH straps: {} at {:#x}".format(descriptor.strap_count,
                                                   descriptor.fpsba)]
        # Generation 1 has two bits, already printed
        if not fw or fw.gen != 1:
            lines += describe_bit(descriptor, fw)

    return "\n".join(["----- REPORT -----"] + lines + ["----- END -----"])


def describe_bit(descriptor, fw):
    bit = fw and find_disable_bit(fw, descriptor.strap_count)
    if not bit:
        return ["Disable bit: position unknown", "Straps:"] + \
            list(dump_straps(descriptor))

    platform = find_platform(fw, descriptor.strap_count)
    strap = descriptor.region.read_u32(descriptor.fpsba + bit.offset)
    lines = ["Platform: " + platform.name] if platform else []
    return lines + ["Disable bit: {} in PCHSTRP{}, {} ({:#010x})"
                    .format(bit.name, bit.strap,
                            "SET" if strap & bit.mask else "NOT SET", strap)]
