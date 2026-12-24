"""Synthetic Intel ME images for the test suite.

These contain no Intel code. They only reproduce the structures me_cleaner
parses, with a deterministic filler (never 0xff) as payload, so that a test can
tell erased data from untouched data.

The manifests use an RSA public exponent of 1: the "signature" is then simply
the padded hash, which satisfies the signature check without a private key.
"""

import hashlib
from struct import pack, pack_into

FRBA, FMBA, FPSBA, FMSBA = 0x40, 0x60, 0x100, 0x200
ME_START, ME_SIZE = 0x1000, 0x20000
ME_END = ME_START + ME_SIZE
FULL_SIZE = 0x40000
FTPR, FTPR_SIZE = 0x2000, 0x8000
NFTP, NFTP_SIZE = 0xc000, 0x3000

MODULUS = (1 << 2047) | 1
MANIFEST_SIZE = 0x284
DIGEST_INFO = bytes.fromhex("3031300d060960864801650304020105000420")


def filler(size, seed):
    return bytearray((i * 7 + (i >> 8) * 13 + seed) % 251 for i in range(size))


def sign(img, offset, length):
    """Fill in the key and the signature of the manifest at offset."""
    img[offset + 0x80:offset + 0x180] = MODULUS.to_bytes(0x100, "little")
    pack_into("<I", img, offset + 0x180, 1)
    digest = hashlib.sha256(img[offset:offset + 0x80] +
                            img[offset + MANIFEST_SIZE:offset + length])
    tail = b"\x00" + DIGEST_INFO + digest.digest()
    padded = b"\x00\x01" + b"\xff" * (0x100 - 2 - len(tail)) + tail
    img[offset + 0x184:offset + 0x284] = padded[::-1]


def manifest(img, offset, length, version, modules=0, tag=b"$MN2"):
    img[offset:offset + 0x80] = bytes(0x80)
    pack_into("<I", img, offset + 0x04, MANIFEST_SIZE // 4)
    pack_into("<I", img, offset + 0x18, length // 4)
    img[offset + 0x1c:offset + 0x20] = tag
    pack_into("<I", img, offset + 0x20, modules)
    pack_into("<HHHH", img, offset + 0x24, *version)


def fpt(img, partitions):
    img[0x00:0x30] = bytes(0x30)
    img[0x10:0x14] = b"$FPT"
    pack_into("<I", img, 0x14, len(partitions))
    img[0x18] = 0x20
    pack_into("<I", img, 0x24, 1)
    for i, (name, offset, size, flags) in enumerate(partitions):
        img[0x30 + i * 0x20:0x50 + i * 0x20] = \
            pack("<4s4xII12xI", name, offset, size, flags)


PARTITIONS = [(b"FTPR", FTPR, FTPR_SIZE, 0),
              (b"NFTP", NFTP, NFTP_SIZE, 0),
              (b"NVCL", 0, 0x1000, 2),
              (b"MFS", 0x10000, 0x2000, 0)]

# name: (offset in FTPR, size, compression), 1 = Huffman, 2 = LZMA
GEN2_LZMA = {"ROMP": (0x1000, 0x400), "POLICY": (0x1400, 0x800)}
GEN2_LLUT = 0x2000
GEN2_CHUNKS = {"BUP": (0x3000, 0x3400), "KERNEL": (0x3800, 0x3c00)}
GEN2_HUFF_END = 0x4000


def me_gen2(version=(8, 0, 0, 1), ignition=False):
    img = filler(ME_SIZE, 1)
    fpt(img, PARTITIONS)

    addr_base, chunk_size = 0x10050000, 0x400
    headers = []
    for name, (offset, size) in GEN2_LZMA.items():
        headers.append((name, 0, offset, size, size, 2 << 4))
    for i, name in enumerate(GEN2_CHUNKS):
        base = addr_base + 0x10000000 + i * 2 * chunk_size
        headers.append((name, base, GEN2_LLUT, 2 * chunk_size - 1, 0x800,
                        1 << 4))

    for i, (name, base, offset, uncomp, comp, flags) in enumerate(headers):
        hdr = bytearray(0x60)
        hdr[0x00:0x04] = b"$MME"
        hdr[0x04:0x04 + len(name)] = name.encode()
        pack_into("<IIII", hdr, 0x34, base, offset, uncomp, comp)
        pack_into("<I", hdr, 0x50, flags)
        start = FTPR + 0x290 + i * 0x60
        img[start:start + 0x60] = hdr

    if ignition:
        start = FTPR + 0x290 + (len(headers) + 1) * 0x60
        img[start:start + 0xc] = b"$SKU" + bytes(8)

    chunks = [FTPR + c for pair in GEN2_CHUNKS.values() for c in pair]
    llut = bytearray(0x40)
    llut[0:4] = b"LLUT"
    pack_into("<III", llut, 0x04, len(chunks), addr_base, 0)
    pack_into("<II", llut, 0x10, GEN2_HUFF_END - 0x3000, FTPR + 0x3000)
    pack_into("<I", llut, 0x30, chunk_size)
    for chunk in chunks:
        llut += pack("<I", chunk)
    img[FTPR + GEN2_LLUT:FTPR + GEN2_LLUT + len(llut)] = llut

    manifest(img, FTPR, 0x800, version, len(headers))
    sign(img, FTPR, 0x800)
    return img


# (name, offset in FTPR, Huffman?)
GEN3_MODULES = [("FTPR.man", 0x400, 0), ("rbe", 0x1000, 0),
                ("rbe.met", 0x1800, 0), ("kernel", 0x2000, 1),
                ("syslib", 0x3000, 1), ("bup", 0x4000, 1),
                ("policy", 0x5000, 1), ("policy.met", 0x6000, 0),
                ("evtdisp", 0x6800, 0)]


def me_gen3(version=(11, 0, 0, 1)):
    img = filler(ME_SIZE, 2)
    fpt(img, PARTITIONS)
    img[FTPR:FTPR + 0x10] = pack("<4sI8x", b"$CPD", len(GEN3_MODULES))
    for i, (name, offset, huffman) in enumerate(GEN3_MODULES):
        start = FTPR + 0x10 + i * 0x18
        img[start:start + 0x18] = pack("<12sIII", name.encode(),
                                       offset | huffman << 25, 0x400, 0)
    manifest(img, FTPR + 0x400, 0x800, version)
    sign(img, FTPR + 0x400, 0x800)
    return img


def me_gen1(version=(5, 0, 0, 1)):
    img = filler(ME_SIZE, 3)
    fpt(img, [(b"CODE", FTPR, FTPR_SIZE, 0)])
    manifest(img, FTPR, 0x800, version, tag=b"$MAN")
    sign(img, FTPR, 0x800)
    return img


def full(me, ich=False):
    """Wrap an ME region in a full dump: descriptor, ME, BIOS."""
    img = filler(FULL_SIZE, 4)
    img[0:ME_START] = b"\xff" * ME_START
    magic = 0 if ich else 0x10
    img[magic:magic + 4] = b"\x5a\xa5\xf0\x0f"
    pack_into("<III", img, magic + 4, (FRBA >> 4) << 16,
              (FPSBA >> 4) << 16 | FMBA >> 4, FMSBA >> 4)

    def flreg(start, end):
        return start >> 12 | ((end - 1) >> 12) << 16

    pack_into("<III", img, FRBA, flreg(0, ME_START),
              flreg(ME_END, FULL_SIZE), flreg(ME_START, ME_END))
    pack_into("<III", img, FMBA, 0xffff0000, 0xffff0000, 0xffff0000)
    img[FPSBA:FPSBA + 0x100] = bytes(0x100)
    img[FMSBA:FMSBA + 0x10] = bytes(0x10)
    img[ME_START:ME_END] = me
    return img


IMAGES = {
    "me5_full": lambda: full(me_gen1(), ich=True),
    "me6_ignition": lambda: me_gen2((6, 0, 50, 1), ignition=True),
    "me6": lambda: me_gen2((6, 1, 0, 1)),
    "me8": me_gen2,
    "me8_full": lambda: full(me_gen2()),
    "me10_full": lambda: full(me_gen2((10, 0, 0, 1))),
    "me11": me_gen3,
    "me11_full": lambda: full(me_gen3()),
    "me12_full": lambda: full(me_gen3((12, 0, 0, 1))),
}
