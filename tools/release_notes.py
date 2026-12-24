#!/usr/bin/env python3
"""Print the section of CHANGELOG.md for a tag, fail if it isn't ready."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def release_notes(tag, version, changelog):
    if not re.fullmatch(r"\d+\.\d+(\.\d+)?((a|b|rc)\d+)?", tag[1:]):
        raise ValueError(tag + " is not a version that can be released")
    if tag != "v" + version:
        raise ValueError("the tag is {}, but the version is {}"
                         .format(tag, version))
    section = re.search(r"^## " + re.escape(version) + r" - \d{4}-\d\d-\d\d"
                        r"\n(.*?)(?=^## |\Z)", changelog, re.M | re.S)
    if not section or not section.group(1).strip():
        raise ValueError("CHANGELOG.md has no dated section for " + version)
    return section.group(1).strip()


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    from mecleaner import __version__
    try:
        print(release_notes(sys.argv[1], __version__,
                            (ROOT / "CHANGELOG.md").read_text()))
    except ValueError as e:
        sys.exit("Not ready for the release: {}".format(e))
