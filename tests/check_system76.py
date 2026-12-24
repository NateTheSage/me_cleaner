#!/usr/bin/env python3
"""Run me_cleaner on the real firmwares published by System76.

    git clone --depth 1 https://github.com/system76/firmware-open.git
    python3 tests/check_system76.py firmware-open

The files are stored with Git LFS, which is needed to clone them. Nothing here
is flashed: this checks the parsing, not that the ME gets disabled.
"""

import pathlib
import subprocess
import sys
import tempfile

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "me_cleaner.py"


def check(descriptor, me, tmp):
    region = int.from_bytes(descriptor[0x48:0x4c], "little")
    start = (region & 0x7fff) << 12
    dump = bytearray(b"\xff" * start + me)
    dump[:len(descriptor)] = descriptor
    (tmp / "in").write_bytes(dump)

    result = subprocess.run([sys.executable, SCRIPT, "-s", "-O", tmp / "out",
                             tmp / "in"], capture_output=True, text=True)
    if result.returncode != 0:
        return "refused: " + result.stderr.strip()

    lines = result.stdout.split("\n")
    out = (tmp / "out").read_bytes()
    diff = ["{:#x}: {:#04x} -> {:#04x}".format(i, dump[i], out[i])
            for i in range(len(descriptor)) if dump[i] != out[i]]
    assert out[len(descriptor):] == dump[len(descriptor):]
    return " | ".join([line for line in lines if line.startswith(
        ("ME/TXE firmware", "Platform", "WARNING Unknown"))] + diff)


for model in sorted(pathlib.Path(sys.argv[1]).glob("models/*/fd.rom")):
    with tempfile.TemporaryDirectory() as tmp:
        print("{:<15}".format(model.parent.name),
              check(model.read_bytes(),
                    model.with_name("me.rom").read_bytes(), pathlib.Path(tmp)))
