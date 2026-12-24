#!/usr/bin/env python3
"""Build me_cleaner.pyz, a single file that only needs Python.

    python3 tools/build_single.py [output]

The same sources always give the same file, so anybody can check a release.
"""

import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def build(output):
    files = {"__main__.py": ROOT / "me_cleaner.py",
             "COPYING": ROOT / "COPYING"}
    files.update(("mecleaner/" + path.name, path)
                 for path in sorted((ROOT / "mecleaner").glob("*.py")))
    with open(output, "wb") as f:
        f.write(b"#!/usr/bin/env python3\n")
        # Not compressed, since the result depends on the version of zlib
        with zipfile.ZipFile(f, "w", zipfile.ZIP_STORED) as archive:
            for name, path in files.items():
                info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = 0o644 << 16
                archive.writestr(info, path.read_bytes())
    Path(output).chmod(0o755)


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else "me_cleaner.pyz")
