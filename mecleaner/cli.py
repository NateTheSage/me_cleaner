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

"""Command line interface."""

import argparse
import sys

from . import __version__
from .firmware import identify, is_ignition, require_valid_signature
from .image import (DESCRIPTOR_MAGIC, FPT_MAGIC, Descriptor, Error, Region,
                    start_end_to_flreg)
from .output import check_output_paths, write_files
from .platforms import find_disable_bit, find_platform, is_strippable
from .report import make_report
from .strip import strip
from .verify import verify_changes, verify_fpt


def parse_args(argv):
    parser = argparse.ArgumentParser(prog="me_cleaner.py",
                                     description="Tool to remove as much code "
                                     "as possible from Intel ME/TXE firmware "
                                     "images")
    softdis = parser.add_mutually_exclusive_group()
    bw_list = parser.add_mutually_exclusive_group()

    parser.add_argument("-v", "--version", action="version",
                        version="%(prog)s " + __version__)

    parser.add_argument("file", help="ME/TXE image or full dump")
    parser.add_argument("-O", "--output", metavar='output_file', help="save "
                        "the modified image in a separate file, instead of "
                        "modifying the original file")
    softdis.add_argument("-S", "--soft-disable", help="in addition to the "
                         "usual operations on the ME/TXE firmware, set the "
                         "MeAltDisable bit or the HAP bit to ask Intel ME/TXE "
                         "to disable itself after the hardware initialization "
                         "(requires a full dump)", action="store_true")
    softdis.add_argument("-s", "--soft-disable-only", help="instead of the "
                         "usual operations on the ME/TXE firmware, just set "
                         "the MeAltDisable bit or the HAP bit to ask Intel "
                         "ME/TXE to disable itself after the hardware "
                         "initialization (requires a full dump)",
                         action="store_true")
    parser.add_argument("-r", "--relocate", help="relocate the FTPR partition "
                        "to the top of the ME region to save even more space",
                        action="store_true")
    parser.add_argument("-t", "--truncate", help="truncate the empty part of "
                        "the firmware (requires a separated ME/TXE image or "
                        "--extract-me)", action="store_true")
    parser.add_argument("-k", "--keep-modules", help="don't remove the FTPR "
                        "modules, even when possible", action="store_true")
    bw_list.add_argument("-w", "--whitelist", metavar="whitelist",
                         help="Comma separated list of additional partitions "
                         "to keep in the final image. This can be used to "
                         "specify the MFS partition for example, which stores "
                         "PCIe and clock settings.")
    bw_list.add_argument("-b", "--blacklist", metavar="blacklist",
                         help="Comma separated list of partitions to remove "
                         "from the image. This option overrides the default "
                         "removal list.")
    parser.add_argument("-d", "--descriptor", help="remove the ME/TXE "
                        "Read/Write permissions to the other regions on the "
                        "flash from the Intel Flash Descriptor (requires a "
                        "full dump)", action="store_true")
    parser.add_argument("-D", "--extract-descriptor",
                        metavar='output_descriptor', help="extract the flash "
                        "descriptor from a full dump; when used with "
                        "--truncate save a descriptor with adjusted regions "
                        "start and end")
    parser.add_argument("-M", "--extract-me", metavar='output_me_image',
                        help="extract the ME firmware from a full dump; when "
                        "used with --truncate save a truncated ME/TXE image")
    parser.add_argument("-c", "--check", help="verify the integrity of the "
                        "fundamental parts of the firmware and exit",
                        action="store_true")

    args = parser.parse_args(argv)

    if args.check and (args.soft_disable_only or args.soft_disable or
       args.relocate or args.descriptor or args.truncate or args.output):
        raise Error("-c can't be used with -S, -s, -r, -d, -t or -O")

    if args.soft_disable_only and (args.relocate or args.truncate):
        raise Error("-s can't be used with -r or -t")

    if (args.whitelist or args.blacklist) and args.relocate:
        raise Error("Relocation is not yet supported with custom whitelist or "
                    "blacklist")

    return args


def open_image(image, args):
    """Return the descriptor (None for an ME image) and the ME region."""
    magics = (image[0x0:0x4], image[0x10:0x14])

    if FPT_MAGIC in magics:
        print("ME/TXE image detected")
        if args.descriptor or args.extract_descriptor or args.extract_me or \
           args.soft_disable or args.soft_disable_only:
            raise Error("-d, -D, -M, -S and -s require a full dump")
        return None, Region(image, 0, len(image))

    if DESCRIPTOR_MAGIC not in magics:
        raise Error("Unknown image")

    print("Full image detected")
    descriptor = Descriptor(image)

    if not descriptor.has_me:
        print("The ME region in this image has already been disabled")
        if not descriptor.is_ich:
            raise Error("Without an ME firmware its version can't be "
                        "determined, nothing to do")
        return descriptor, None

    if descriptor.me_end > len(image):
        raise Error("The ME region ends at {:#x}, but the image is only {:#x} "
                    "bytes long: this dump is incomplete"
                    .format(descriptor.me_end, len(image)))
    return descriptor, Region(image, descriptor.me_start, descriptor.me_end)


def require_modifiable(fw, strap_count, soft_disable_only, remove_access):
    if fw.gen == 4:
        if not find_platform(fw, strap_count):
            raise Error("Firmware version {} with {} straps in the descriptor "
                        "is not supported, nothing has been modified"
                        .format(fw.version_string, strap_count))
        if not soft_disable_only or remove_access:
            raise Error("With ME 12 and later only -s is supported: the "
                        "firmware can't be stripped, nothing has been "
                        "modified")
    elif not is_strippable(fw):
        raise Error("Firmware version {} is not supported, nothing has been "
                    "modified".format(fw.version_string))
    if fw.gen != 1 and not soft_disable_only and fw.fpt_offset != 0x10:
        raise Error("Unsupported FPT position ({:#x}), nothing has been "
                    "modified".format(fw.fpt_offset))


def disable_gen1(descriptor, me, args, masks):
    """Set the meDisable bits and wipe the ME region."""
    region = descriptor.region
    for offset, name in ((descriptor.fpsba, "ICHSTRP0"),
                         (descriptor.fmsba, "MCHSTRP0")):
        strap = region.read_u32(offset)
        print("The meDisable bit in " + name + " is ", end="")
        if strap & 1:
            print("SET")
        elif args.check:
            print("NOT SET")
        else:
            print("NOT SET, setting it now...")
            region.write_u32(offset, strap | 1)
            masks[region.start + offset] = 1

    if me and not args.check and not args.soft_disable_only:
        print("Disabling the ME region...")
        Region(me.image, 0, len(me.image)).write_u32(descriptor.frba + 0x8,
                                                     0x1fff)
        masks[descriptor.frba + 0x8] = 0xffffffff

        print("Wiping the ME region...")
        me.erase(0, me.size)


def show_disable_bit(descriptor, fw):
    bit = find_disable_bit(fw, descriptor.strap_count)
    if not bit:
        print("The position of the HAP bit is not known for this version")
        return
    platform = find_platform(fw, descriptor.strap_count)
    if platform:
        print("Platform: {}, HAP bit in PCHSTRP{}"
              .format(platform.name, bit.strap))
        if not platform.tested:
            print("WARNING The position of the HAP bit on this platform "
                  "hasn't been confirmed\n"
                  "        by a hardware test yet, see docs/testing.md")
    strap = descriptor.region.read_u32(descriptor.fpsba + bit.offset)
    print("The {} bit is {}"
          .format(bit.name, "SET" if strap & bit.mask else "NOT SET"))


def set_disable_bit(descriptor, fw, masks):
    bit = find_disable_bit(fw, descriptor.strap_count)
    print("Setting the {} bit in PCHSTRP{} to disable Intel ME..."
          .format(bit.name, bit.strap))
    offset = descriptor.fpsba + bit.offset
    region = descriptor.region
    region.write_u32(offset, region.read_u32(offset) | bit.mask)
    masks[region.start + offset] = bit.mask


def remove_me_access(descriptor, gen, masks):
    print("Removing ME/TXE R/W access to the other flash regions...")
    offset = descriptor.fmba + 0x4
    region = descriptor.region
    if gen == 3:
        flmstr2 = 0x00400500
    else:
        flmstr2 = (region.read_u32(offset) | 0x04040000) & 0x0404ffff
    region.write_u32(offset, flmstr2)
    masks[region.start + offset] = 0xffffffff


def extract_descriptor(descriptor, gen, me_size, args):
    """Return a copy of the descriptor, with adjusted regions if truncating"""
    region = descriptor.region
    data = bytearray(region.read(0, region.size))
    print("Extracting the descriptor to \"{}\"..."
          .format(args.extract_descriptor))
    if not args.truncate:
        return data

    me_start, me_end = descriptor.me_start, descriptor.me_end
    bios_start, bios_end = descriptor.bios_start, descriptor.bios_end
    new_end = me_start + me_size

    if bios_start != me_end:
        print("\nWARNING:\n"
              "The start address of the BIOS region (0x{:08x}) isn't equal to "
              "the end address\nof the ME region (0x{:08x}): if you want to "
              "recover the space from the ME \nregion you have to manually "
              "modify the descriptor.\n".format(bios_start, me_end))
        return data

    print("Modifying the regions of the extracted descriptor...")
    print(" {:08x}:{:08x} me   --> {:08x}:{:08x} me"
          .format(me_start, me_end - 1, me_start, new_end - 1))
    print(" {:08x}:{:08x} bios --> {:08x}:{:08x} bios"
          .format(bios_start, bios_end - 1, new_end, bios_end - 1))

    copy = Region(data, 0, len(data))
    copy.write_u32(descriptor.frba + 0x4,
                   start_end_to_flreg(new_end, bios_end))
    if gen != 1:
        copy.write_u32(descriptor.frba + 0x8,
                       start_end_to_flreg(me_start, new_end))
    return data


def extract_me(me, size, args):
    print("{} the ME image to \"{}\"..."
          .format("Extracting and truncating" if args.truncate else
                  "Extracting", args.extract_me))
    return bytearray(me.read(0, size if args.truncate else me.size))


def run(args):
    check_output_paths(args.file, args.output,
                       [path for path in (args.extract_descriptor,
                                          args.extract_me) if path])

    # All the changes are made in memory: the files are written at the end,
    # only if everything went well.
    try:
        with open(args.file, "rb") as f:
            original = f.read()
    except OSError as e:
        raise Error("Can't read the input: {}".format(e)) from None
    image = bytearray(original)
    outputs = []
    masks = {}      # Changes expected in the descriptor, for verify_changes()

    descriptor, me = open_image(image, args)
    try:
        fw = identify(me, bool(descriptor and descriptor.is_ich)) if me \
            else None
    except Error as e:
        if args.check and descriptor:
            print(make_report(descriptor, None, len(image), e))
        raise
    gen = fw.gen if fw else 1
    stripping = not args.check and not args.soft_disable_only

    if fw and not args.check:
        require_modifiable(fw, descriptor and descriptor.strap_count,
                           args.soft_disable_only, args.descriptor)

    ignition = gen != 1 and stripping and is_ignition(me, fw)
    signed = gen != 1 and not ignition
    if signed and not args.check:
        print("Checking the FTPR RSA signature of the input... ", end="")
        require_valid_signature(me, fw.ftpr_offset + fw.manifest_offset)

    if descriptor:
        if gen == 1:
            disable_gen1(descriptor, me, args, masks)
        else:
            show_disable_bit(descriptor, fw)

    # Size of the ME region that is still needed
    me_size = me.size if gen != 1 else 0
    kept = []
    if ignition:
        print("ME 6 Ignition firmware detected, removing everything...")
        me.erase(0, me.size)
    elif gen != 1 and stripping:
        whitelist = args.whitelist.split(",") if args.whitelist else []
        blacklist = args.blacklist.split(",") if args.blacklist else []
        kept, min_size = strip(me, fw, whitelist, blacklist,
                               args.relocate, args.keep_modules)
        if min_size:
            me_size = min_size
            if descriptor:
                print("The ME region can be reduced up to:\n"
                      " {:08x}:{:08x} me"
                      .format(me.start, me.start + me_size - 1))
            elif args.truncate:
                print("Truncating file at {:#x}...".format(me_size))

    if gen != 1 and (args.soft_disable or args.soft_disable_only):
        set_disable_bit(descriptor, fw, masks)

    if args.descriptor:
        remove_me_access(descriptor, gen, masks)

    if args.extract_descriptor:
        outputs.append((args.extract_descriptor,
                        extract_descriptor(descriptor, gen, me_size, args),
                        None))

    if gen != 1 and args.extract_me:
        data = extract_me(me, me_size, args)
        if signed:
            print("Checking the FTPR RSA signature of the extracted ME "
                  "image... ", end="")
            require_valid_signature(Region(data, 0, len(data)),
                                    fw.ftpr_offset + fw.manifest_offset)
        outputs.append((args.extract_me, data, None))

    if signed:
        print("Checking the FTPR RSA signature... ", end="")
        require_valid_signature(me, fw.ftpr_offset + fw.manifest_offset)

    if not args.check:
        print("Checking the changes...")
        me_start, me_end = (me.start, me.end) if me else (0, 0)
        table_end = me_start
        if signed and stripping:
            table_end += 0x30 + len(fw.partitions) * 0x20
            verify_fpt(me, fw, kept, original)

        # The relocation moves the FTPR partition over other data
        verify_changes(original, image, me_start, me_end, masks, stripping,
                       None if args.relocate else table_end)

        if args.truncate and descriptor is None and signed:
            del image[me_size:]
        outputs.insert(0, (args.output or args.file, image, args.file))

    write_files(outputs)

    if not args.check:
        print("Done! Good luck!")
    elif fw:
        print(make_report(descriptor, fw, len(image)))


def main(argv=None):
    try:
        run(parse_args(argv))
    except Error as e:
        sys.exit(str(e))
