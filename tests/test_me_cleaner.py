import json
import pathlib
from struct import unpack_from

import pytest

import images
from images import (FPSBA, FMSBA, FRBA, FTPR, FTPR_SIZE, IMAGES, ME_END,
                    ME_START, NFTP, NFTP_SIZE)
from runner import CASES, case_id, digests, run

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


# Known unsafe behaviour. strict makes these fail as soon as it is fixed, so
# the marker has to be removed together with the fix.

def corrupted():
    image = IMAGES["me8"]()
    image[FTPR + 0x700] ^= 1    # covered by the manifest signature
    return image


@pytest.mark.xfail(strict=True, reason="signature is checked after writing")
def test_invalid_signature_leaves_input_untouched(tmp_path):
    image = corrupted()
    (tmp_path / "in").write_bytes(image)
    assert run(tmp_path, "in").returncode != 0
    assert_same((tmp_path / "in").read_bytes(), image)


@pytest.mark.xfail(strict=True, reason="signature is checked after writing")
def test_invalid_signature_leaves_no_output(tmp_path):
    (tmp_path / "in").write_bytes(corrupted())
    assert run(tmp_path, "-O", "out", "in").returncode != 0
    assert not (tmp_path / "out").exists()


@pytest.mark.xfail(strict=True, reason="ME 12+ is handled as if it was ME 11")
@pytest.mark.parametrize("flag", ["-s", "-S"])
def test_me12_is_refused(tmp_path, flag):
    (tmp_path / "in").write_bytes(IMAGES["me12_full"]())
    assert run(tmp_path, flag, "-O", "out", "in").returncode != 0
