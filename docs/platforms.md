# Position of the HAP bit in ME 12 and later

The HAP bit is bit 16 of a PCH strap, in the flash descriptor. The platform is
recognized from the ME version and from the number of PCH straps declared by
the descriptor (`FLMAP1[31:24]`).

| PCH             | ME         | Straps | HAP      | Byte    | Sources       | Hardware test |
|-----------------|------------|:------:|----------|---------|---------------|:-------------:|
| Cannon Point-LP | 12.0       | 69     | PCHSTRP28 | `0x172` | P, T, F      | no |
| Cannon Point-H  | 12.0       | 90     | PCHSTRP32 | `0x182` | T, F         | no |
| Comet Point-LP  | 14.0, 14.1 | 69     | PCHSTRP28 | `0x172` | D, T, F      | no |
| Comet Point-H   | 14.0, 14.1 | 90     | PCHSTRP32 | `0x182` | D, P, F      | no |
| Tiger Point-LP  | 15.0       | 70     | PCHSTRP31 | `0x17e` | D, P, F      | no |
| Tiger Point-H   | 15.0       | 101    | PCHSTRP37 | `0x196` | D, T, F      | no |
| Alder Point-P   | 16.0, 16.1 | 70     | PCHSTRP31 | `0x17e` | D, I, F      | no |
| Alder Point-S   | 16.0, 16.1 | 115    | PCHSTRP55 | `0x1de` | D, I, P, F   | no |

To change *Hardware test* to *yes* see [compatibility.md](compatibility.md).

*Byte* is the offset in the flash when the straps start at `0x100`, as in all
the descriptors seen so far. *Hardware test* means that somebody has flashed an
image modified by this version and checked that the ME is disabled.

## Sources

 * **D**: `HAP_OFFSET` in `src/soc/intel/common/block/include/intelblocks/me_*.h`
   of [Dasharo coreboot](https://github.com/Dasharo/coreboot)
 * **I**: `csme_strap_words` in coreboot's `util/ifdtool/ifdtool.c`, which also
   uses the number of straps
 * **P**: [corna/me_cleaner#384](https://github.com/corna/me_cleaner/pull/384),
   only where it agrees: it has a single position for each ME version
 * **T**: [me_cleaner_thinkpad](https://github.com/MangoKiwiPlumGrape/me_cleaner_thinkpad)
 * **F**: the descriptors published in
   [system76/firmware-open](https://github.com/system76/firmware-open). They
   give the number of straps of each platform. They also support the position:
   on all the boards of a platform the strap has the same peculiar form
   (`0x800x01b8`, `0x800x0xb0`, `0xc20x00b0`, `0x400x0x30` or `0x830`), which
   follows it from one position to the other. This is a hint, not a proof.

The sources disagree on the Comet Lake H laptops, which have a Comet Point-H.
D chooses from the CPU instead of the PCH: it has `0x182` for Comet Lake S and
would use `0x172` for them, but it doesn't mention this combination. Here
`0x182` is used for both, since the strap belongs to the PCH: in F the laptops
with Comet Lake S and H have the same number of straps, the peculiar strap is
in the same position and PCHSTRP28 is 0. This is the first platform to test.

D, P and T might have common origins, so their agreement is not a proof either.

`tests/check_system76.py` repeats the checks on these firmwares.

## Reports from other tools

These are results of people who have set the bit with something else. They
support the table, but they don't replace a test of this version.

| Report | What it says |
|--------|--------------|
| [#444](https://github.com/corna/me_cleaner/issues/444) | ThinkPad X13 Gen 1 (Comet Lake LP): PCHSTRP28, and the ME isn't visible anymore. The same for X1 Carbon 6th-9th gen (ME 12), without its own data. From the author of **T**, so not independent |
| [#340](https://github.com/corna/me_cleaner/issues/340) | Comet Lake, ME 14: the bit found by comparing two images is in PCHSTRP28 |
| [#384](https://github.com/corna/me_cleaner/pull/384#issuecomment-1201508125) | NovaCustom NV4x (Tiger Lake U, ME 15.0): the ME isn't visible anymore, S0ix is broken. Made with **P**, which uses PCHSTRP31 |
| [#403](https://github.com/corna/me_cleaner/issues/403) | Alder Lake, ME 16: `0x17e`. Audio device not working, slow boot |

And the failures, whose cause isn't known. They aren't proof that the position
is wrong, but **expect trouble on similar machines**:

| Report | What it says |
|--------|--------------|
| [#436](https://github.com/corna/me_cleaner/issues/436) | ThinkPad T14 Gen 3 (ME 16.1, vPro): no effect at `0x17e`, then the bit was found clear again |
| [#397](https://github.com/corna/me_cleaner/issues/397) | MSI PRO Z790-P (13900K): no boot after flashing with the BIOS tool, recovered with the original image |
| [#384](https://github.com/corna/me_cleaner/pull/384#issuecomment-1203320604) | Gigabyte boards with a "capsule BIOS" (B560-HD3): boot loop |

## Refused platforms

| Platform                  | Reason                                          |
|---------------------------|-------------------------------------------------|
| Ice Lake, Jasper Lake (ME 13) | Number of straps unknown                    |
| Comet Lake V (ME 14.5)    | Number of straps unknown (D: byte `0x102`)      |
| Elkhart Lake (ME 15.40)   | Number of straps unknown (D: byte `0x186`)      |
| Alder Point-S A0 (114 straps) | Only one source (I: PCHSTRP52)              |
| Alder Lake N (ME 16.50)   | No descriptor seen                              |
| Meteor Lake (ME 18) and later | Different firmware layout (D: byte `0x21e`) |

To support one of them the straps in its descriptor are needed. `me_cleaner.py
-c` prints them, together with everything else that is useful: please paste its
report in an issue.
