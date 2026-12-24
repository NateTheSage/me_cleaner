# Tests

    python3 -m pytest tests

The images are synthetic (see `images.py`): they contain no Intel code and
prove nothing about real hardware. Never commit real firmware dumps, they
contain personal data such as serial numbers and MAC addresses.

`golden.json` holds the hashes of what v1.2 writes for ME 6-11. A mismatch
means that the output for those versions has changed; see `record_golden.py`.

Tests marked `xfail` document known unsafe behaviour that is still to be fixed.
