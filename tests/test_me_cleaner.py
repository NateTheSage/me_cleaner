import itertools
import json
import pathlib
import shutil
import subprocess
import sys
from struct import unpack_from

import pytest

import images
import runner
from images import (FPSBA, FMSBA, FRBA, FTPR, FTPR_SIZE, IMAGES, ME_END,
                    ME_START, NFTP, NFTP_SIZE)
from runner import CASES, case_id, digests, run

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mecleaner import status  # noqa: E402
from mecleaner.platforms import PLATFORMS  # noqa: E402
from tools import build_single  # noqa: E402
from tools.release_notes import release_notes  # noqa: E402

GOLDEN = json.loads(
    pathlib.Path(__file__).with_name("golden.json").read_text())


def clean(tmp_path, image, *args):
    (tmp_path / "in").write_bytes(image)
    result = run(tmp_path, *(args + ("-O", "out", "in")))
    assert result.returncode == 0, result.stdout + result.stderr
    assert_same((tmp_path / "in").read_bytes(), image)
    return (tmp_path / "out").read_bytes()


def erased(data):
    return data.count(b"\xff") == len(data)


def changed(before, after):
    assert len(before) == len(after)
    # Capped to keep the failure messages short
    return [i for i in range(len(before)) if before[i] != after[i]][:8]


def assert_same(actual, expected):
    """Compare images without pytest's diff, which takes minutes on them."""
    if actual != expected:
        where = [hex(i) for i in changed(expected, actual)]
        pytest.fail("images differ, first at " + ", ".join(where))


@pytest.mark.parametrize("case", CASES, ids=case_id)
def test_output_matches_v1_2(tmp_path, case):
    assert digests(tmp_path, case) == GOLDEN[case_id(case)]


def test_golden_has_no_stale_cases():
    assert set(GOLDEN) == {case_id(c) for c in CASES}


@pytest.mark.parametrize("name", sorted(IMAGES))
def test_check_does_not_modify(tmp_path, name):
    image = IMAGES[name]()
    (tmp_path / "in").write_bytes(image)
    result = run(tmp_path, "-c", "in")
    assert result.returncode == 0, result.stdout + result.stderr
    assert_same((tmp_path / "in").read_bytes(), image)


def test_gen1_is_wiped_and_disabled(tmp_path):
    image = IMAGES["me5_full"]()
    out = clean(tmp_path, image)
    assert erased(out[ME_START:ME_END])
    assert_same(out[ME_END:], image[ME_END:])
    assert unpack_from("<I", out, FRBA + 8)[0] == 0x1fff
    assert out[FPSBA] & 1 and out[FMSBA] & 1


def test_gen1_soft_disable_only_sets_two_bits(tmp_path):
    image = IMAGES["me5_full"]()
    out = clean(tmp_path, image, "-s")
    assert changed(image, out) == [FPSBA, FMSBA]


def test_ignition_is_wiped(tmp_path):
    assert erased(clean(tmp_path, IMAGES["me6_ignition"]()))


def test_gen2_keeps_only_essential_modules(tmp_path):
    image = IMAGES["me8"]()
    out = clean(tmp_path, image)

    def span(offset, size):
        return slice(FTPR + offset, FTPR + offset + size)

    for kept in (span(*images.GEN2_LZMA["ROMP"]), span(0x3000, 0x800)):
        assert_same(out[kept], image[kept])
    for gone in (span(*images.GEN2_LZMA["POLICY"]), span(0x3800, 0x800),
                 slice(NFTP, NFTP + NFTP_SIZE)):
        assert erased(out[gone])


def test_gen3_keeps_only_essential_modules(tmp_path):
    image = IMAGES["me11"]()
    out = clean(tmp_path, image)
    ends = [m[1] for m in images.GEN3_MODULES[1:]] + [FTPR_SIZE]
    for (name, start, _), end in zip(images.GEN3_MODULES, ends):
        part = slice(FTPR + start, FTPR + end)
        if name in ("policy", "evtdisp"):
            assert erased(out[part]), name
        else:
            assert_same(out[part], image[part])


@pytest.mark.parametrize("name, byte, bit", [
    ("me8_full", FPSBA + 0x28, 7),
    ("me10_full", FPSBA + 0x28, 7),
    ("me11_full", FPSBA + 2, 0),
])
def test_soft_disable_only_changes_one_bit(tmp_path, name, byte, bit):
    image = IMAGES[name]()
    out = clean(tmp_path, image, "-s")
    assert changed(image, out) == [byte]
    assert image[byte] ^ out[byte] == 1 << bit


@pytest.mark.parametrize("name", ["me8", "me11"])
def test_fpt_checksum(tmp_path, name):
    out = clean(tmp_path, IMAGES[name]())
    assert sum(out[0x10:0x30]) & 0xff == 0


@pytest.mark.parametrize("args", [
    ["-c", "-S"], ["-s", "-r"], ["-s", "-t"], ["-w", "MFS", "-r"],
    ["-S"], ["-s"], ["-d"], ["-D", "ifd"], ["-M", "me"],
])
def test_invalid_options_change_nothing(tmp_path, args):
    image = IMAGES["me8"]()
    (tmp_path / "in").write_bytes(image)
    assert run(tmp_path, *(args + ["in"])).returncode != 0
    assert_same((tmp_path / "in").read_bytes(), image)


def test_unknown_image_is_refused(tmp_path):
    (tmp_path / "in").write_bytes(bytes(0x1000))
    result = run(tmp_path, "in")
    assert result.returncode != 0
    assert "Unknown image" in result.stderr


def corrupted():
    image = IMAGES["me8"]()
    image[FTPR + 0x700] ^= 1    # covered by the manifest signature
    return image


def test_invalid_signature_leaves_input_untouched(tmp_path):
    image = corrupted()
    (tmp_path / "in").write_bytes(image)
    assert run(tmp_path, "in").returncode != 0
    assert_same((tmp_path / "in").read_bytes(), image)


def test_invalid_signature_leaves_no_output(tmp_path):
    (tmp_path / "in").write_bytes(corrupted())
    assert run(tmp_path, "-O", "out", "in").returncode != 0
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("flag", ["-s", "-S"])
def test_me12_is_refused(tmp_path, flag):
    (tmp_path / "in").write_bytes(IMAGES["me12_full"]())
    assert run(tmp_path, flag, "-O", "out", "in").returncode != 0


@pytest.mark.parametrize("flag", ["-s", "-S"])
def test_me12_message(tmp_path, flag):
    (tmp_path / "in").write_bytes(IMAGES["me12_full"]())
    result = run(tmp_path, flag, "-O", "out", "in")
    assert "12.0.0.1 is not supported" in result.stderr
    assert [f.name for f in tmp_path.iterdir()] == ["in"]


def test_me12_check_does_not_guess_the_hap_bit(tmp_path):
    (tmp_path / "in").write_bytes(IMAGES["me12_full"]())
    assert "HAP bit is not known" in run(tmp_path, "-c", "in").stdout


def refused(tmp_path, image, *args):
    """Run in place and check that no file is modified or created."""
    (tmp_path / "in").write_bytes(image)
    result = run(tmp_path, *(args + ("in",)))
    assert result.returncode != 0
    assert "Traceback" not in result.stderr, result.stderr
    assert_same((tmp_path / "in").read_bytes(), image)
    assert [f.name for f in tmp_path.iterdir()] == ["in"]
    return result.stderr


def test_incomplete_dump_is_refused(tmp_path):
    image = IMAGES["me11_full"]()[:ME_END - 0x1000]
    assert "incomplete" in refused(tmp_path, image, "-S")


def test_disabled_me_region_is_refused(tmp_path):
    image = IMAGES["me11_full"]()
    image[FRBA + 8:FRBA + 12] = b"\xff\x7f\x00\x00"
    assert "nothing to do" in refused(tmp_path, image, "-s")


def test_fpt_without_rom_bypass_is_refused(tmp_path):
    image = IMAGES["me8"]()
    image[0:0xb0 - 0x10] = image[0x10:0xb0]
    assert "FPT position" in refused(tmp_path, image)


def test_kept_partition_overlapping_a_removed_one_survives(tmp_path):
    # In ME 11 FTUP contains NFTP, and DLMP ends after the beginning of MFS
    image = IMAGES["me11"]()
    images.fpt(image, images.PARTITIONS + [(b"FTUP", NFTP, 0x3800, 0),
                                           (b"DLMP", 0xf800, 0x1000, 0)])
    out = clean(tmp_path, image, "-w", "NFTP,MFS")
    assert_same(out[NFTP:NFTP + NFTP_SIZE], image[NFTP:NFTP + NFTP_SIZE])
    assert_same(out[0x10000:0x12000], image[0x10000:0x12000])
    assert erased(out[NFTP + NFTP_SIZE:0x10000])


@pytest.mark.parametrize("args", [
    ["-O", "in"], ["-O", "x", "-M", "x"], ["-D", "in"], ["-M", "./in"],
    ["-O", "missing/out"],
])
def test_bad_output_paths_are_refused(tmp_path, args):
    refused(tmp_path, IMAGES["me11_full"](), "-S", *args)


def test_output_is_all_or_nothing(tmp_path):
    refused(tmp_path, IMAGES["me11_full"](), "-S", "-O", "out", "-D", "ifd",
            "-M", "missing/me")


def test_in_place_equals_separate_output(tmp_path):
    image = IMAGES["me11_full"]()
    out = clean(tmp_path, image, "-S")
    (tmp_path / "in").chmod(0o640)
    result = run(tmp_path, "-S", "in")
    assert result.returncode == 0, result.stderr
    assert_same((tmp_path / "in").read_bytes(), out)
    assert (tmp_path / "in").stat().st_mode & 0o777 == 0o640
    assert sorted(f.name for f in tmp_path.iterdir()) == ["in", "out"]


def test_in_place_through_a_symlink(tmp_path):
    (tmp_path / "in").write_bytes(IMAGES["me11_full"]())
    (tmp_path / "link").symlink_to("in")
    assert run(tmp_path, "-s", "link").returncode == 0
    assert (tmp_path / "link").is_symlink()
    assert (tmp_path / "in").read_bytes()[FPSBA + 2] & 1


def test_ignition_full_dump_can_be_extracted(tmp_path):
    image = images.full(IMAGES["me6_ignition"]())
    clean(tmp_path, image, "-S", "-t", "-D", "ifd", "-M", "me")
    assert erased((tmp_path / "me").read_bytes())
    # Nothing can be shrunk, so the regions stay as they are
    assert_same((tmp_path / "ifd").read_bytes()[FRBA:FRBA + 12],
                image[FRBA:FRBA + 12])


def test_unknown_modules_are_kept_and_not_truncated(tmp_path):
    me = IMAGES["me8"]()
    me[FTPR + 0x290:FTPR + 0x294] = b"$XXX"
    images.sign(me, FTPR, 0x800)
    out = clean(tmp_path, images.full(me), "-S", "-t", "-D", "ifd", "-M", "me")
    assert_same(out[ME_START + FTPR:ME_START + FTPR + FTPR_SIZE],
                me[FTPR:FTPR + FTPR_SIZE])
    assert_same((tmp_path / "me").read_bytes(), out[ME_START:ME_END])


# (version, straps, offset of the HAP bit in the flash)
HAP = [
    ((12, 0), 69, 0x172), ((12, 0), 90, 0x182),
    ((14, 0), 69, 0x172), ((14, 1), 69, 0x172),
    ((14, 0), 90, 0x182), ((14, 1), 90, 0x182),
    ((15, 0), 70, 0x17e), ((15, 0), 101, 0x196),
    ((16, 0), 70, 0x17e), ((16, 1), 70, 0x17e),
    ((16, 0), 115, 0x1de), ((16, 1), 115, 0x1de),
]


@pytest.mark.parametrize("version, straps, byte", HAP)
def test_hap_bit(tmp_path, version, straps, byte):
    image = images.full(images.me_ifwi(version + (0, 1)), straps=straps)
    out = clean(tmp_path, image, "-s")
    assert changed(image, out) == [byte]
    assert out[byte] == 1

    result = run(tmp_path, "-c", "in")
    assert "HAP bit is NOT SET" in result.stdout
    tested = any(p.tested for p in PLATFORMS
                 if version in p.versions and p.strap_count == straps)
    assert ("hasn't been confirmed" in result.stdout) != tested
    assert "HAP bit is SET" in run(tmp_path, "-c", "out").stdout


@pytest.mark.parametrize("version, straps", [
    ((12, 0), 70), ((13, 0), 69), ((14, 5), 66), ((15, 0), 69),
    ((15, 40), 70), ((16, 1), 101), ((16, 1), 114), ((16, 50), 70),
    ((17, 0), 70), ((14, 1), 0),
])
def test_unknown_platform_is_refused(tmp_path, version, straps):
    image = images.full(images.me_ifwi(version + (0, 1)), straps=straps)
    assert "is not supported" in refused(tmp_path, image, "-s")
    result = run(tmp_path, "-c", "in")
    assert result.returncode == 0
    assert "HAP bit is not known" in result.stdout


@pytest.mark.parametrize("name", ["me12_ifwi_full", "me16_ifwi_full"])
@pytest.mark.parametrize("args", [
    [], ["-S"], ["-k"], ["-S", "-r"], ["-s", "-d"], ["-w", "MFS"],
])
def test_ifwi_stripping_is_refused(tmp_path, name, args):
    assert "only -s" in refused(tmp_path, IMAGES[name](), *args)


@pytest.mark.parametrize("name", ["me12_ifwi_full", "me16_ifwi_full"])
def test_ifwi_signature_is_checked(tmp_path, name):
    image = IMAGES[name]()
    image[ME_START + FTPR + 0x400 + 0x700] ^= 1
    assert "signature is not valid" in refused(tmp_path, image, "-s")


def test_ifwi_without_ftpr_is_refused(tmp_path):
    me = images.me_ifwi((18, 0, 0, 1), bpdt_type=1)
    assert "ME 18" in refused(tmp_path, images.full(me, straps=130), "-s")


def test_platforms_are_unambiguous():
    keys = [(v, p.strap_count) for p in PLATFORMS for v in p.versions]
    assert len(keys) == len(set(keys))
    assert all(p.hap_strap < p.strap_count and len(p.sources) > 1
               for p in PLATFORMS)


def test_every_platform_has_a_test():
    assert {(v, p.strap_count) for p in PLATFORMS for v in p.versions} == \
        {(version, straps) for version, straps, _ in HAP}


def test_single_file(tmp_path):
    for name in ("a.pyz", "b.pyz"):
        build_single.build(tmp_path / name)
    assert (tmp_path / "a.pyz").read_bytes() == \
        (tmp_path / "b.pyz").read_bytes()
    image = IMAGES["me16_ifwi_full"]()
    (tmp_path / "in").write_bytes(image)
    # -I: it must not find the package of the repository
    result = subprocess.run([sys.executable, "-I", "a.pyz", "-s", "-O", "out",
                             "in"], cwd=tmp_path, capture_output=True,
                            text=True)
    assert result.returncode == 0, result.stderr
    assert changed(image, (tmp_path / "out").read_bytes()) == [0x1de]


def test_release_notes():
    log = "# C\n\n## 1.4\n\nx\n\n## 1.3 - 2027-01-02\n\ny\n" \
        "\n## 1.2\n\nz\n"
    assert release_notes("v1.3", "1.3", log) == "y"
    for tag, version in (("v1.4", "1.4"), ("v1.3", "1.3.dev0"),
                         ("v1.2", "1.2"), ("v1.3.dev0", "1.3.dev0"),
                         ("v", ""), ("1.3", "1.3")):
        with pytest.raises(ValueError):
            release_notes(tag, version, log)


def table_rows(name, title):
    """Rows of the Markdown table that has the given first column title."""
    lines = (ROOT / "docs" / name).read_text().split("\n")
    start = next(i for i, line in enumerate(lines)
                 if line.startswith("| " + title))
    rows = itertools.takewhile(lambda line: line.startswith("|"),
                               lines[start + 2:])
    return [[cell.strip(" `") for cell in row.strip("|").split("|")]
            for row in rows]


def test_platforms_are_documented():
    expected = [[p.name, ", ".join("%d.%d" % v for v in p.versions),
                 str(p.strap_count), "PCHSTRP%d" % p.hap_strap,
                 "%#x" % (0x102 + p.hap_strap * 4),
                 "yes" if p.tested else "no"] for p in PLATFORMS]
    rows = table_rows("platforms.md", "PCH ")
    assert [row[:5] + row[6:] for row in rows] == expected


def test_tested_platforms_have_a_hardware_report():
    rows = table_rows("compatibility.md", "Machine")
    assert all(row[-1].startswith("[") for row in rows), "missing report link"
    works = {row[1] for row in rows if row[5] == "works"}
    assert {p.name for p in PLATFORMS if p.tested} == \
        works & {p.name for p in PLATFORMS}


def report(tmp_path, image):
    (tmp_path / "in").write_bytes(image)
    out = run(tmp_path, "-c", "in").stdout
    return out[out.index("----- REPORT"):out.index("----- END")]


def test_report(tmp_path):
    text = report(tmp_path, IMAGES["me16_ifwi_full"]())
    assert "ME 16.1.0.1 (generation 4, UNKNOWN key)" in text
    assert "Platform: Alder Point-S" in text
    assert "HAP in PCHSTRP55, NOT SET (0x00000000)" in text
    assert "Straps:" not in text


@pytest.mark.parametrize("name, bit", [
    ("me8_full", "AltMeDisable in PCHSTRP10, NOT SET"),
    ("me11_full", "HAP in PCHSTRP0, NOT SET"),
    ("me5_full", "generation 1"),
])
def test_report_of_older_versions(tmp_path, name, bit):
    text = report(tmp_path, IMAGES[name]())
    assert bit in text
    assert "Platform:" not in text


@pytest.mark.parametrize("version, bpdt_type, straps", [
    ((13, 0), 2, 69), ((18, 0), 1, 130),
])
def test_report_of_unknown_platforms_has_the_straps(tmp_path, version,
                                                    bpdt_type, straps):
    image = images.full(images.me_ifwi(version + (0, 1), bpdt_type),
                        straps=straps)
    image[FPSBA + 60 * 4:FPSBA + 60 * 4 + 4] = b"\x78\x56\x34\x12"
    text = report(tmp_path, image)
    assert "position unknown" in text
    straps_text = text[text.index("Straps:"):].split("\n")[1:-1]
    values = [v for line in straps_text for v in line.split(":")[1].split()]
    assert len(values) == straps
    assert values[60] == "12345678"


def fake_sys(tmp_path, hfsts1, driver):
    if driver:
        path = tmp_path / "class/mei/mei0/fw_status"
        data = "{:08X}\n00000000\n".format(hfsts1).encode()
    else:
        path = tmp_path / "bus/pci/devices/0000:00:16.0/config"
        data = b"\x86\x80".ljust(0xb, b"\0") + b"\x07" + bytes(0x34) + \
            hfsts1.to_bytes(4, "little") + bytes(0xbc)
    path.parent.mkdir(parents=True)
    path.write_bytes(data)
    return path


@pytest.mark.parametrize("driver", [True, False])
@pytest.mark.parametrize("hfsts1, verdict", [
    # Working state, operation state, mode and error documented by System76
    (5 | 1 << 6 | 1 << 9, "RUNNING"),
    (4 | 1 << 6 | 2 << 12 | 3 << 16, "DISABLED"),
    (2 | 3 << 12, "UNCLEAR"),
    (0xffffffff, "UNKNOWN"),
])
def test_status(tmp_path, capsys, driver, hfsts1, verdict):
    fake_sys(tmp_path, hfsts1, driver)
    assert status.main(tmp_path) == 0
    assert "ME: " + verdict in capsys.readouterr().out


def test_status_is_unknown_without_device_or_permissions(tmp_path, capsys):
    assert status.main(tmp_path) == 1
    assert "UNKNOWN: the ME device" in capsys.readouterr().out
    config = fake_sys(tmp_path, 5, False)
    config.write_bytes(config.read_bytes()[:64])
    assert status.main(tmp_path) == 1
    assert "root" in capsys.readouterr().out


def test_import_has_no_side_effects(tmp_path):
    code = "import mecleaner.cli, mecleaner; print(mecleaner.__version__)"
    result = subprocess.run([sys.executable, "-c", code], cwd=str(ROOT),
                            capture_output=True, text=True)
    assert run(tmp_path, "-v").stdout.split() == ["me_cleaner.py",
                                                  result.stdout.strip()]


# Break the code on purpose: the final checks have to notice it

CHECKING = 'print("Checking the changes...")'


@pytest.mark.parametrize("name, args, module, old, new", [
    ("me11_full", ["-s"], "cli", ") | bit.mask)", ") | bit.mask * 3)"),
    ("me8_full", ["-s"], "cli", "region.write_u32(offset, region.read_u32(",
     "region.write_u32(offset + 4, region.read_u32("),
    ("me11_full", ["-s"], "cli", CHECKING, "image[me.end] ^= 1"),
    ("me11_full", ["-s"], "cli", CHECKING, "image[me.end - 1] = 0xff"),
    ("me8", [], "image", 'b"\\xff" * (end - start)',
     'b"\\x00" * (end - start)'),
    ("me8", [], "strip", "bytes((checksum,))", "bytes((checksum ^ 1,))"),
    ("me8", ["-w", "MFS"], "strip", 'print("NOT removed")',
     "me.erase(start, end if name == 'MFS' else start)"),
])
def test_final_checks_catch_wrong_changes(tmp_path, monkeypatch, name, args,
                                          module, old, new):
    broken = tmp_path.parent / (tmp_path.name + "-broken")
    shutil.copytree(ROOT / "mecleaner", broken / "mecleaner")
    shutil.copy(ROOT / "me_cleaner.py", broken)
    path = broken / "mecleaner" / (module + ".py")
    source = path.read_text()
    assert source.count(old) == 1
    path.write_text(source.replace(old, new))
    monkeypatch.setattr(runner, "SCRIPT", str(broken / "me_cleaner.py"))
    assert "Internal error" in refused(tmp_path, IMAGES[name](), *args)
