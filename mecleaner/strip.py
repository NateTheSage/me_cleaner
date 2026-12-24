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

"""Removal of the non-essential parts of the firmware."""

from struct import unpack

from .image import Error

MIN_FTPR_OFFSET = 0x400
SPARED_BLOCKS = 4
UNREMOVABLE_MODULES = ("ROMP", "BUP")
UNREMOVABLE_MODULES_GEN3 = ("rbe", "kernel", "syslib", "bup")
UNREMOVABLE_PARTITIONS = ("FTPR",)

HUFFMAN = 1


def u32(data, offset):
    return unpack("<I", data[offset:offset + 4])[0]


def ascii_name(data):
    try:
        return data.rstrip(b"\x00").decode("ascii")
    except UnicodeDecodeError:
        raise Error("Invalid module name ({}), this image may be corrupted"
                    .format(data)) from None


class ModuleHeader:
    """The $MME header of a generation 2 module."""

    def __init__(self, data):
        self.name = ascii_name(data[0x04:0x14])
        self.base = u32(data, 0x34)
        self.offset = u32(data, 0x38)
        self.uncompressed_size = u32(data, 0x3c)
        self.size = u32(data, 0x40)
        self.compression = u32(data, 0x50) >> 4 & 7


def get_chunks_offsets(llut):
    """Return the [start, end) of each Huffman chunk, start = 0 if empty."""
    chunk_count = u32(llut, 0x04)
    huffman_stream_end = u32(llut, 0x10) + u32(llut, 0x14)
    starts = []

    for i in range(chunk_count):
        chunk = u32(llut, 0x40 + i * 4)
        starts.append(0 if chunk >> 24 == 0x80 else chunk & 0xffffff)

    # Each chunk ends where the next one starts, duplicates are empty
    limits = sorted([huffman_stream_end] + [s for s in starts if s != 0])
    ends = {0: 0}
    for limit, next_limit in zip(limits, limits[1:]):
        ends.setdefault(limit, next_limit)

    if any(start not in ends for start in starts):
        raise Error("Huffman chunk outside of the Huffman stream, this image "
                    "may be corrupted")
    return [(start, ends[start]) for start in starts]


def read_llut(me, offset):
    if me.read(offset, 4) != b"LLUT":
        raise Error("Huffman modules found, but LLUT is not present")
    return me.read(offset, 0x40 + me.read_u32(offset + 0x4) * 4)


def remove_modules(me, modules, ftpr_offset):
    """Erase the non-essential modules (gen 2), return the end of the data."""
    comp_str = ("uncomp.", "Huffman", "LZMA")
    chunks = []
    essential_chunks = []
    base = chunk_size = end_addr = 0

    for module in modules:
        if module.compression >= len(comp_str):
            raise Error("Module {} has an unknown compression ({})"
                        .format(module.name, module.compression))

        essential = module.name in UNREMOVABLE_MODULES
        offset = module.offset + ftpr_offset
        print(" {:<16} ({:<7}, "
              .format(module.name, comp_str[module.compression]), end="")

        if module.compression == HUFFMAN:
            if not chunks:
                llut = read_llut(me, offset)
                base = u32(llut, 0x8) + 0x10000000
                chunk_size = u32(llut, 0x30)
                chunks = get_chunks_offsets(llut)
                if chunk_size == 0:
                    raise Error("Invalid LLUT, this image may be corrupted")

            first = (module.base - base) // chunk_size
            last = first + module.uncompressed_size // chunk_size
            if first < 0:
                raise Error("Invalid module address, this image may be "
                            "corrupted")
            module_chunks = chunks[first:last + 1]
            size = sum(end - start for start, end in module_chunks)
            print("fragmented data, {:<9}): "
                  .format("~" + str(int(round(size / 1024))) + " KiB"), end="")

            if essential:
                essential_chunks += [c for c in module_chunks if c[0] != 0]
        else:
            end = offset + module.size
            print("0x{:06x} - 0x{:06x}       ): ".format(offset, end), end="")

            if essential:
                end_addr = max(end_addr, end)
            else:
                me.erase(offset, min(end, me.size))

        print("NOT removed, essential" if essential else "removed")

    if chunks:
        if not essential_chunks:
            raise Error("No essential Huffman modules found, this image may "
                        "be corrupted")

        for start, end in chunks:
            if not any(e_start <= start < e_end or e_start < end <= e_end
                       for e_start, e_end in essential_chunks):
                me.erase(start, min(end, me.size))

        end_addr = max(end_addr, max(end for _, end in essential_chunks))

    return end_addr


def relocate_partition(me, entry_offset, new_offset, modules):
    """Move the partition with the given FPT entry, return its new offset."""
    name = ascii_name(me.read(entry_offset, 4))
    old_offset, size = unpack("<II", me.read(entry_offset + 0x8, 0x8))

    llut_start = 0
    for module in modules:
        if module.compression == HUFFMAN:
            llut_start = module.offset + old_offset
            break

    if llut_start != 0:
        # Bytes 0x9:0xb of the LLUT (bytes 0x1:0x3 of the AddrBase) are added
        # to the SpiBase (bytes 0xc:0x10 of the LLUT) to compute the final
        # start of the LLUT. Since AddrBase is not modifiable, we can act only
        # on SpiBase and here we compute the minimum allowed new_offset.
        lut_start_corr = unpack("<H", me.read(llut_start + 0x9, 2))[0]
        new_offset = max(new_offset,
                         lut_start_corr - llut_start - 0x40 + old_offset)
        new_offset = ((new_offset + 0x1f) // 0x20) * 0x20

    offset_diff = new_offset - old_offset
    print("Relocating {} from {:#x} - {:#x} to {:#x} - {:#x}..."
          .format(name, old_offset, old_offset + size, new_offset,
                  new_offset + size))

    print(" Adjusting FPT entry...")
    me.write_u32(entry_offset + 0x8, new_offset)

    if llut_start != 0:
        chunks = read_llut(me, llut_start)[0x40:]
        print(" Adjusting LUT start offset...")
        me.write_u32(llut_start + 0x0c,
                     llut_start + offset_diff + 0x40 - lut_start_corr)

        print(" Adjusting Huffman start offset...")
        me.write_u32(llut_start + 0x14,
                     me.read_u32(llut_start + 0x14) + offset_diff)

        print(" Adjusting chunks offsets...")
        for i in range(0, len(chunks), 4):
            chunk = u32(chunks, i)
            if chunk >> 24 != 0x80:
                new_start = (chunk & 0xffffff) + offset_diff
                if not 0 <= new_start <= 0xffffff:
                    raise Error("Invalid Huffman chunk, this image may be "
                                "corrupted")
                me.write(llut_start + 0x40 + i,
                         new_start.to_bytes(3, "little"))
    elif modules:
        print(" No Huffman modules found")

    print(" Moving data...")
    me.move(old_offset, min(size, me.size - old_offset), new_offset)

    return new_offset


def read_module_headers(me, fw):
    """Return the generation 2 module headers, None if they aren't found."""
    num_modules = me.read_u32(fw.ftpr_offset + 0x20)
    start = fw.ftpr_offset + 0x290
    data = me.read(start, 0x84)

    if data[0x0:0x4] == b"$MME" and \
       (data[0x60:0x64] == b"$MME" or num_modules == 1):
        size = 0x60
    elif data[0x0:0x4] == b"$MME" and data[0x80:0x84] == b"$MME":
        size = 0x80
    else:
        print("Can't find the module header size; skipping modules removal")
        return None

    data = me.read(start, size * num_modules)
    headers = [data[i:i + size] for i in range(0, len(data), size)]
    if not all(header.startswith(b"$MME") for header in headers):
        print("Found less modules than expected in the FTPR partition; "
              "skipping modules removal")
        return None

    return [ModuleHeader(header) for header in headers]


def strip_ftpr_gen2(me, fw, relocate, keep_modules):
    """Return the end of the used data, None if it can't be determined."""
    modules = read_module_headers(me, fw)
    if modules is None:
        return None

    if keep_modules:
        end_addr = fw.ftpr_offset + fw.ftpr_length
    else:
        end_addr = remove_modules(me, modules, fw.ftpr_offset)

    if relocate:
        new_offset = relocate_partition(me, 0x30, MIN_FTPR_OFFSET, modules)
        end_addr += new_offset - fw.ftpr_offset
        fw.ftpr_offset = new_offset

    return end_addr


def remove_modules_gen3(me, fw):
    """Erase the non-essential modules (gen 3), return the end of the data."""
    end_data = 0
    modules = [("end", fw.ftpr_length, 0)]
    for i in range(me.read_u32(fw.ftpr_offset + 0x4)):
        entry = me.read(fw.ftpr_offset + 0x10 + i * 0x18, 0x18)
        offset = u32(entry, 0xc)
        modules.append((ascii_name(entry[0x0:0xc]), offset & 0x01ffffff,
                        offset >> 25 & 1))
    modules.sort(key=lambda x: x[1])

    for (name, start, huffman), (_, end, _) in zip(modules, modules[1:]):
        start += fw.ftpr_offset
        end += fw.ftpr_offset

        if name.endswith((".man", ".met")):
            compression = "uncompressed"
        else:
            compression = "Huffman" if huffman else "LZMA/uncomp."

        print(" {:<12} ({:<12}, 0x{:06x} - 0x{:06x}): "
              .format(name, compression, start, end), end="")

        if name.endswith(".man"):
            print("NOT removed, partition manif.")
        elif name.endswith(".met"):
            print("NOT removed, module metadata")
        elif name.startswith(UNREMOVABLE_MODULES_GEN3):
            print("NOT removed, essential")
        else:
            me.erase(start, min(end, me.size))
            print("removed")
            continue

        end_data = max(end_data, end)

    return end_data


def strip_ftpr_gen3(me, fw, relocate, keep_modules):
    """Return the end of the used data."""
    if keep_modules:
        end_data = fw.ftpr_offset + fw.ftpr_length
    else:
        end_data = remove_modules_gen3(me, fw)

    if relocate:
        new_offset = relocate_partition(me, 0x30, MIN_FTPR_OFFSET, [])
        end_data += new_offset - fw.ftpr_offset
        fw.ftpr_offset = new_offset

    return end_data


def erase_except(me, start, end, protected):
    for p_start, p_end in sorted(protected):
        if p_start < end and start < p_end:
            me.erase(start, p_start)
            start = p_end
    me.erase(start, end)


def remove_partitions(me, fw, whitelist, blacklist):
    """Erase the unneeded partitions, return the ones that are kept."""
    def is_kept(name):
        return name in UNREMOVABLE_PARTITIONS or name in whitelist or \
            (blacklist and name not in blacklist)

    # Some partitions overlap: in ME 11 DLMP ends after the beginning of MFS
    # and FTUP contains NFTP, WCOD and LOCL. The FTPR partition isn't
    # protected, as most of it is going to be removed anyway.
    protected = [(p.offset, p.offset + p.length) for p in fw.partitions
                 if is_kept(p.name) and p.name != "FTPR" and
                 not p.is_nvram and p.offset != 0 and p.length != 0 and
                 p.offset + p.length <= me.size]
    kept = []

    for i, partition in enumerate(fw.partitions):
        name, start, length = partition.name, partition.offset, \
            partition.length

        # ME 6: the last partition has 0xffffffff as size
        if fw.variant == "ME" and fw.version[0] == 6 and \
           i == len(fw.partitions) - 1 and length == 0xffffffff:
            length = me.size - start
        end = start + length

        if partition.is_nvram:
            print(" {:<4} ({:^24}, 0x{:08x} total bytes): nothing to remove"
                  .format(name, "NVRAM partition, no data", length))
        elif start == 0 or length == 0 or end > me.size:
            print(" {:<4} ({:^24}, 0x{:08x} total bytes): nothing to remove"
                  .format(name, "no data here", length))
        else:
            print(" {:<4} (0x{:08x} - 0x{:09x}, 0x{:08x} total bytes): "
                  .format(name, start, end, length), end="")
            if is_kept(name):
                kept.append(partition)
                print("NOT removed")
            else:
                erase_except(me, start, end, protected)
                print("removed")

    return kept


def rewrite_fpt(me, fw, kept, keep_effs):
    """Leave only the kept partitions in the FPT."""
    print("Removing partition entries in FPT...")
    table = b"".join(p.entry for p in kept)
    me.write(0x30, table)
    me.write_u32(0x14, len(kept))
    me.erase(0x30 + len(table), 0x30 + len(fw.partitions) * 0x20)

    if not keep_effs:
        print("Removing EFFS presence flag...")
        me.write_u32(0x24, me.read_u32(0x24) & ~0x00000001)

    # The checksum is just the two's complement of the sum of the first 0x30
    # bytes in ME < 11 or bytes 0x10:0x30 in ME >= 11 (except for 0x1b, the
    # checksum itself). In other words, the sum of those bytes must be always
    # 0x00.
    me.write(0x1b, b"\x00")
    start = 0x10 if fw.gen == 3 else 0
    checksum = -sum(me.read(start, 0x30 - start)) & 0xff
    print("Correcting checksum (0x{:02x})...".format(checksum))
    me.write(0x1b, bytes((checksum,)))


def strip(me, fw, whitelist, blacklist, relocate, keep_modules):
    """Remove everything that isn't needed from a gen 2 or 3 firmware.

    Return the kept partitions and the minimum size of the region, None if it
    can't be determined.
    """
    print("Reading partitions list...")
    kept = remove_partitions(me, fw, whitelist, blacklist)
    rewrite_fpt(me, fw, kept, "EFFS" not in blacklist if blacklist
                else "EFFS" in whitelist)

    print("Reading FTPR modules list...")
    strip_ftpr = strip_ftpr_gen3 if fw.gen == 3 else strip_ftpr_gen2
    end_addr = strip_ftpr(me, fw, relocate, keep_modules)
    if not end_addr:
        return kept, None

    end_addr = max([end_addr] + [p.offset + p.length for p in kept
                                 if p.name != "FTPR"])
    end_addr = (end_addr // 0x1000 + 1 + SPARED_BLOCKS) * 0x1000
    end_addr = min(end_addr, me.size)
    print("The ME minimum size should be {0} bytes ({0:#x} bytes)"
          .format(end_addr))
    return kept, end_addr
