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

"""Writing of the output files."""

import os
import shutil
import tempfile

from .image import Error


def check_output_paths(source, output, others):
    """Refuse the outputs that would destroy the input or each other."""
    paths = [os.path.realpath(source)]
    for path in ([output] if output else []) + others:
        real = os.path.realpath(path)
        if real in paths or (os.path.exists(real) and
                             os.path.samefile(real, source)):
            raise Error("\"{}\" is used more than once as input or output"
                        .format(path))
        paths.append(real)

    for path in paths[1:]:
        if os.path.exists(path) and not os.path.isfile(path):
            raise Error("\"{}\" is not a regular file".format(path))


def write_files(files):
    """Write a list of (path, data, mode_from).

    The data goes to temporary files. Only when all of them have been written
    and read back they are moved to their final position. The permissions are
    copied from mode_from, if set.
    """
    umask = os.umask(0)
    os.umask(umask)
    pending = []

    try:
        for path, data, mode_from in files:
            path = os.path.realpath(path)
            fd, tmp = tempfile.mkstemp(prefix=".me_cleaner-",
                                       dir=os.path.dirname(path))
            pending.append((tmp, path))
            with os.fdopen(fd, "wb") as tmpf:
                tmpf.write(data)
                tmpf.flush()
                os.fsync(tmpf.fileno())
            with open(tmp, "rb") as tmpf:
                if tmpf.read() != data:
                    raise Error("The data written for \"{}\" doesn't match, "
                                "nothing has been modified".format(path))

            if mode_from:
                shutil.copymode(mode_from, tmp)
            else:
                os.chmod(tmp, 0o666 & ~umask)
            if os.path.exists(path) and hasattr(os, "chown"):
                stat = os.stat(path)
                try:
                    os.chown(tmp, stat.st_uid, stat.st_gid)
                except OSError:
                    pass    # Only root can keep the owner of others' files

        while pending:
            os.replace(*pending[0])
            pending.pop(0)
    except OSError as e:
        raise Error("Can't write the output: {}".format(e)) from None
    finally:
        for tmp, _ in pending:
            os.remove(tmp)
