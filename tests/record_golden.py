#!/usr/bin/env python3
"""Record golden.json from a reference me_cleaner.py (normally v1.2):

    git show v1.2:me_cleaner.py > /tmp/v1.2.py
    ME_CLEANER=/tmp/v1.2.py python3 tests/record_golden.py

Only do this when an output change for ME 6-11 is intended.
"""

import json
import pathlib
import tempfile

from runner import CASES, case_id, digests

golden = {}
for case in CASES:
    with tempfile.TemporaryDirectory() as tmp:
        golden[case_id(case)] = digests(pathlib.Path(tmp), case)

path = pathlib.Path(__file__).with_name("golden.json")
path.write_text(json.dumps(golden, indent=1, sort_keys=True) + "\n")
print("Recorded {} cases".format(len(golden)))
