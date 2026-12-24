"""Run me_cleaner.py the way a user does and collect everything it writes."""

import hashlib
import os
import subprocess
import sys

from images import IMAGES

SCRIPT = os.environ.get("ME_CLEANER") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "me_cleaner.py")


def run(workdir, *args):
    return subprocess.run([sys.executable, SCRIPT] + list(args),
                          cwd=str(workdir), stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, universal_newlines=True)


# Every option combination whose output must not change for ME 6-11.
ME_ONLY = (["-O", "out"], ["-r", "-O", "out"], ["-t", "-O", "out"],
           ["-r", "-t", "-O", "out"], ["-k", "-O", "out"],
           ["-w", "MFS", "-O", "out"], ["-b", "NFTP", "-O", "out"])
FULL = (["-O", "out"], ["-S", "-O", "out"], ["-s", "-O", "out"],
        ["-S", "-r", "-d", "-O", "out"],
        ["-S", "-r", "-t", "-D", "ifd", "-M", "me", "-O", "out"])
CASES = [(name, args)
         for name in IMAGES
         if name != "me5_full" and not name.startswith(("me12", "me16"))
         for args in (FULL if name.endswith("_full") else ME_ONLY)]


def case_id(case):
    return " ".join([case[0]] + case[1])


def digests(workdir, case):
    name, args = case
    (workdir / "in").write_bytes(IMAGES[name]())
    result = run(workdir, *(args + ["in"]))
    assert result.returncode == 0, result.stdout + result.stderr
    return {f.name: hashlib.sha256(f.read_bytes()).hexdigest()
            for f in sorted(workdir.iterdir())}
