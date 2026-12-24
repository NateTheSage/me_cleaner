#!/usr/bin/env python3

import re
from pathlib import Path

from setuptools import setup

version = re.search(r'__version__ = "(.*)"',
                    Path(__file__).with_name("mecleaner")
                    .joinpath("__init__.py").read_text()).group(1)

setup(
    name="me_cleaner",
    version=version,
    description="Tool for partial deblobbing of Intel ME/TXE firmware images",
    url="https://github.com/NateTheSage/me_cleaner",
    author="Nicola Corna",
    author_email="nicola@corna.info",
    license="GPLv3+",
    packages=["mecleaner"],
    scripts=["me_cleaner.py"],
    python_requires=">=3.10",
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "Operating System :: OS Independent",
        "Programming Language :: Python :: 3",
    ]
)
