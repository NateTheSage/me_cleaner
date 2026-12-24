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

"""Show whether the ME of this computer is running (Linux only, read-only).

    sudo python3 -m mecleaner.status
"""

import pathlib
import sys
from struct import unpack

# Host Firmware Status Register 1, from coreboot's me_*.h and intelmetool
HFSTS1 = 0x40
WORKING_STATES = {0: "Reset", 1: "Initializing", 2: "Recovery", 3: "Test",
                  4: "Disabled", 5: "Normal", 6: "Platform Disable Wait",
                  7: "OP State Transition", 8: "Invalid CPU Plugged In"}
OPERATION_MODES = {0: "Normal", 2: "Debug", 3: "Soft Temporary Disable",
                   4: "Security Override via Jumper",
                   5: "Security Override via MEI Message"}
ERRORS = {0: "No Error", 1: "Uncategorized Failure", 2: "Disabled",
          3: "Image Failure", 4: "Debug Failure"}


def read_hfsts1(sys_path):
    """Return the register and its source, or None and the reason."""
    try:
        status = (sys_path / "class/mei/mei0/fw_status").read_text().split()
        return int(status[0], 16), "mei driver"
    except (OSError, ValueError, IndexError):
        pass

    device = sys_path / "bus/pci/devices/0000:00:16.0"
    try:
        config = (device / "config").read_bytes()
    except OSError:
        return None, "the ME device (00:16.0) isn't visible"
    if config[:2] != b"\x86\x80" or config[0xb:0xc] != b"\x07":
        return None, "00:16.0 isn't the ME device"
    if len(config) < HFSTS1 + 4:
        return None, "not enough permissions, run this as root"
    return unpack("<I", config[HFSTS1:HFSTS1 + 4])[0], "PCI configuration"


def describe(hfsts1):
    state = hfsts1 & 0xf
    error = hfsts1 >> 12 & 0xf
    mode = hfsts1 >> 16 & 0xf

    if hfsts1 == 0xffffffff:
        verdict = "UNKNOWN: the device doesn't answer"
    elif mode == 3:
        verdict = "DISABLED"
    elif mode == 0 and state == 5:
        verdict = "RUNNING"
    else:
        verdict = "UNCLEAR: neither running normally nor disabled by the " \
                  "HAP bit"

    return ["HFSTS1: {:#010x}".format(hfsts1),
            "Working state: {} ({})".format(state,
                                            WORKING_STATES.get(state, "?")),
            "Operation state: {}".format(hfsts1 >> 6 & 0x7),
            "Initialization complete: " + ("yes" if hfsts1 >> 9 & 1 else "no"),
            "Error: {} ({})".format(error, ERRORS.get(error, "?")),
            "Operation mode: {} ({})".format(mode,
                                             OPERATION_MODES.get(mode, "?")),
            "ME: " + verdict]


def main(sys_path="/sys"):
    print("----- ME STATUS -----")
    hfsts1, source = read_hfsts1(pathlib.Path(sys_path))
    if hfsts1 is None:
        print("ME: UNKNOWN: {}".format(source))
        print("This doesn't prove that it is disabled: the BIOS can hide it.")
    else:
        print("Source: " + source)
        print("\n".join(describe(hfsts1)))
    print("----- END -----")
    return 0 if hfsts1 is not None else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:2]))
