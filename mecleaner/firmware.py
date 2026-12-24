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

"""Parsing and identification of the ME/TXE/SPS firmware."""

import hashlib
from dataclasses import dataclass
from struct import unpack

from .image import FPT_MAGIC, Error

PUBKEYS_MD5 = {
    "8431285d43b0f2a2f520d7cab3d34178": ("ME",  ("2.0.x.x", "2.1.x.x",
                                                 "2.2.x.x")),
    "4c00dd06c28119b5c1e5bb8eb6f30596": ("ME",  ("2.5.x.x", "2.6.x.x")),
    "9c24077a7f7490967855e9c4c16c6b9e": ("ME",  ("3.x.x.x",)),
    "bf41464be736f5520d80c67f6789020e": ("ME",  ("4.x.x.x",)),
    "5c7169b7e7065323fb7b3b5657b4d57a": ("ME",  ("5.x.x.x",)),
    "763e59ebe235e45a197a5b1a378dfa04": ("ME",  ("6.x.x.x",)),
    "3a98c847d609c253e145bd36512629cb": ("ME",  ("6.0.50.x",)),
    "0903fc25b0f6bed8c4ed724aca02124c": ("ME",  ("7.x.x.x", "8.x.x.x")),
    "2011ae6df87c40fba09e3f20459b1ce0": ("ME",  ("9.0.x.x", "9.1.x.x")),
    "e8427c5691cf8b56bc5cdd82746957ed": ("ME",  ("9.5.x.x", "10.x.x.x")),
    "986a78e481f185f7d54e4af06eb413f6": ("ME",  ("11.x.x.x",)),
    "3efc26920b4bee901b624771c742887b": ("ME",  ("12.x.x.x",)),
    "8e4f834644da2bef03039d69d41ecf02": ("ME",  ("14.x.x.x",)),
    "b29411f89bf20ed177d411c46e8ec185": ("ME",  ("15.x.x.x",)),
    "5887caf9b677601ffb257cc98a13d2a9": ("ME",  ("16.x.x.x",)),
    "e7155f4342af9d1b7e4cac467190d382": ("ME",  ("16.1.x.x",)),
    "bda0b6bb8ca0bf0cac55ac4c4d55e0f2": ("TXE", ("1.x.x.x",)),
    "b726a2ab9cd59d4e62fe2bead7cf6997": ("TXE", ("1.x.x.x",)),
    "0633d7f951a3e7968ae7460861be9cfb": ("TXE", ("2.x.x.x",)),
    "1d0a36e9f5881540d8e4b382c6612ed8": ("TXE", ("3.x.x.x",)),
    "be900fef868f770d266b1fc67e887e69": ("SPS", ("2.x.x.x",)),
    "4622e3f2cb212a89c90a4de3336d88d2": ("SPS", ("3.x.x.x",)),
    "31ef3d950eac99d18e187375c0764ca4": ("SPS", ("4.x.x.x",))
}


@dataclass(frozen=True)
class Partition:
    entry: bytes

    @property
    def tag(self):
        return self.entry[0x0:0x4]

    @property
    def name(self):
        try:
            return self.tag.rstrip(b"\x00").decode("ascii")
        except UnicodeDecodeError:
            return "????"

    @property
    def offset(self):
        return unpack("<I", self.entry[0x8:0xc])[0]

    @property
    def length(self):
        return unpack("<I", self.entry[0xc:0x10])[0]

    @property
    def is_nvram(self):
        return self.entry[0x1c] & 0x7f == 2


@dataclass
class Firmware:
    gen: int
    version: tuple
    variant: str
    known_key: bool
    fpt_offset: int
    partitions: list
    ftpr_offset: int
    ftpr_length: int
    manifest_offset: int    # Relative to the FTPR partition

    @property
    def version_string(self):
        return ".".join(map(str, self.version))


def find_fpt(me):
    """Return the offset of the FPT and the offset of the boot partitions list.

    Up to ME 11 the FPT is at the beginning of the region and there are no
    boot partitions (None). From ME 12 onwards (IFWI) the region begins with a
    table that points to the data partition, which contains the FPT, and to
    the boot partitions, which contain the code.
    """
    for offset in (0, 0x10):
        if me.read(offset, 4) == FPT_MAGIC:
            return offset, None
    for pointer in (0x10, 0x18):    # IFWI 1.6 (ME 12-14), 1.7 (ME 15+)
        offset = me.read_u32(pointer)
        if 0 < offset <= me.size - 0x20 and me.read(offset, 4) == FPT_MAGIC:
            return offset, pointer + 0x8
    raise Error("The ME/TXE region is valid but the firmware is corrupted or "
                "missing")


def find_ifwi_ftpr(me, boot_partitions):
    """Find the FTPR partition, return its offset and its length."""
    for i in range(5):
        start, size = unpack("<II", me.read(boot_partitions + i * 8, 8))
        if start == 0 or size == 0 or start == 0xffffffff:
            continue
        # Boot Partition Descriptor Table
        if me.read(start, 4) not in (b"\xaa\x55\x00\x00",
                                     b"\xaa\x55\xaa\x00"):
            continue
        for j in range(unpack("<H", me.read(start + 0x4, 2))[0]):
            kind, offset, length = \
                unpack("<III", me.read(start + 0x18 + j * 0xc, 0xc))
            if kind & 0xffff == 2 and length != 0:
                offset += start
                if me.read(offset, 4) == b"$CPD" and \
                   me.read(offset + 0xc, 4) == b"FTPR":
                    return offset, length
    raise Error("Boot partitions without FTPR: this looks like ME 18 or "
                "later, which is not supported")


def find_manifest(me, ftpr_offset):
    """Find the manifest of a generation 3 FTPR partition."""
    num_entries = me.read_u32(ftpr_offset + 0x4)
    header_size = 0x14 if me.read(ftpr_offset + 0x8, 1) == b"\x02" else 0x10
    for i in range(num_entries):
        entry = me.read(ftpr_offset + header_size + i * 0x18, 0x18)
        if entry[0x0:0xc].rstrip(b"\x00") == b"FTPR.man":
            return unpack("<I", entry[0xc:0xf] + b"\x00")[0]
    raise Error("Can't find the manifest of the FTPR partition")


def check_manifest_tag(me, offset, gen):
    tag = me.read(offset + 0x1c, 4)
    if tag != (b"$MAN" if gen == 1 else b"$MN2"):
        raise Error("Wrong FTPR manifest tag ({}), this image may be corrupted"
                    .format(tag))


def identify(me, is_ich):
    """Parse the FPT and the FTPR manifest of the ME region."""
    fpt_offset, boot_partitions = find_fpt(me)
    print("Found FPT header at {:#x}".format(me.start + fpt_offset))

    entries = me.read_u32(fpt_offset + 0x4)
    print("Found {} partition(s)".format(entries))
    table = me.read(fpt_offset + 0x20, entries * 0x20)
    partitions = [Partition(table[i:i + 0x20])
                  for i in range(0, len(table), 0x20)]

    ftpr = next((p for p in partitions if p.tag in (b"CODE", b"FTPR")), None)
    if boot_partitions is not None:
        offset, length = find_ifwi_ftpr(me, boot_partitions)
    elif ftpr is None:
        raise Error("FTPR header not found, this image doesn't seem to be "
                    "valid")
    else:
        offset, length = ftpr.offset, ftpr.length
    print("Found FTPR header: FTPR partition spans from {:#x} to {:#x}"
          .format(offset, offset + length))

    if me.read(offset, 4) == b"$CPD":
        gen = 3 if boot_partitions is None else 4
        manifest_offset = find_manifest(me, offset)
        check_manifest_tag(me, offset + manifest_offset, gen)
        print("Found FTPR manifest at {:#x}".format(offset + manifest_offset))
    else:
        gen = 1 if is_ich or ftpr.tag == b"CODE" else 2
        manifest_offset = 0
        check_manifest_tag(me, offset, gen)

    manifest = offset + manifest_offset
    version = unpack("<HHHH", me.read(manifest + 0x24, 0x8))
    print("ME/TXE firmware version {} (generation {})"
          .format(".".join(map(str, version)), gen))

    pubkey_md5 = hashlib.md5(me.read(manifest + 0x80, 0x104)).hexdigest()
    known_key = pubkey_md5 in PUBKEYS_MD5
    if known_key:
        variant, pubkey_versions = PUBKEYS_MD5[pubkey_md5]
        print("Public key match: Intel {}, firmware versions {}"
              .format(variant, ", ".join(pubkey_versions)))
    else:
        variant = "ME" if version[0] >= 6 else "TXE"
        print("WARNING Unknown public key {}\n"
              "        Assuming Intel {}\n"
              "        Please report this warning to the project's maintainer!"
              .format(pubkey_md5, variant))

    return Firmware(gen, version, variant, known_key, fpt_offset, partitions,
                    offset, length, manifest_offset)


def is_ignition(me, fw):
    """Whether this is an ME 6 Ignition firmware, which can be fully removed"""
    if fw.gen != 2 or fw.variant != "ME" or fw.version[0] != 6:
        return False
    num_modules = me.read_u32(fw.ftpr_offset + 0x20)
    data = me.read(fw.ftpr_offset + 0x290 + (num_modules + 1) * 0x60, 0xc)
    return data[0x0:0x4] == b"$SKU" and data[0x8:0xc] == bytes(4)


def is_valid_pss(encoded, digest):
    """EMSA-PSS-VERIFY (RFC 8017, 9.1.2) with SHA-384 and any salt length."""
    size = len(digest)
    masked, expected = encoded[:-size - 1], encoded[-size - 1:-1]
    mask = b"".join(hashlib.sha384(expected + i.to_bytes(4, "big")).digest()
                    for i in range(len(masked) // size + 1))
    data = bytearray(a ^ b for a, b in zip(masked, mask))
    data[0] &= 0x7f
    padding, separator, salt = bytes(data).partition(b"\x01")

    return encoded[-1] == 0xbc and encoded[0] < 0x80 and \
        not any(padding) and separator == b"\x01" and \
        hashlib.sha384(bytes(8) + digest + salt).digest() == expected


def has_valid_signature(me, offset):
    """Check the RSA signature of the manifest at the given offset."""
    header = me.read(offset, 0x80)
    # RSA-2048 up to ME 14, RSA-3072 from ME 15
    is_3072 = unpack("<I", header[0x78:0x7c])[0] == 0x60
    size = 0x180 if is_3072 else 0x100
    modulus = int.from_bytes(me.read(offset + 0x80, size), "little")
    public_exponent = me.read_u32(offset + 0x80 + size)
    signature = int.from_bytes(me.read(offset + 0x84 + size, size), "little")

    header_len = unpack("<I", header[0x4:0x8])[0] * 4
    manifest_len = unpack("<I", header[0x18:0x1c])[0] * 4
    if modulus == 0 or manifest_len < header_len:
        return False

    signed = header + me.read(offset + header_len, manifest_len - header_len)
    decrypted_sig = pow(signature, public_exponent, modulus)

    if is_3072:
        return is_valid_pss(decrypted_sig.to_bytes(size, "big"),
                            hashlib.sha384(signed).digest())

    sha256 = hashlib.sha256(signed)
    return "{:#x}".format(decrypted_sig).endswith(sha256.hexdigest())   # FIXME


def require_valid_signature(me, offset):
    if not has_valid_signature(me, offset):
        print("INVALID!!")
        raise Error("The FTPR partition signature is not valid. Is the input "
                    "ME/TXE image valid?")
    print("VALID")
