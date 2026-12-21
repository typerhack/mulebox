"""A walled build's context, as a tar made by the worker before anything of the job starts
(design.md, Compose from away, stage 3; M27.8).

The checkout came from away, so nothing in it is trusted. The walk never follows a link: a
link is stored as a link, so one pointing out of the context is a dangling link in the builder,
never the node file it names. A device, socket or pipe is refused, as is a folder that cannot be
read; a hard link is stored as a file of the context, as it can only name a file of the checkout
that mulebox itself unpacked. The size and number of entries are capped (unpack_limits.py).
`.dockerignore` is applied by the builder.
"""

from __future__ import annotations

import os
import stat
import tarfile
from pathlib import Path

from mulebox.common import unpack_limits
from mulebox.common.compose import ComposeError


def _refuse(why: str) -> ComposeError:
    return ComposeError(f"sent from away, walled: {why}", error_code="compose.refused")


def inside(path: Path, root: Path) -> bool:
    """Whether `path`, links resolved, is `root` or under it."""
    real, base = os.path.realpath(path), os.path.realpath(root)
    return real == base or real.startswith(base + os.sep)


def _info(path: Path, arcname: str, st: os.stat_result) -> tarfile.TarInfo:
    info = tarfile.TarInfo(arcname)
    info.mode, info.mtime = stat.S_IMODE(st.st_mode), int(st.st_mtime)
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    if stat.S_ISDIR(st.st_mode):
        info.type = tarfile.DIRTYPE
    elif stat.S_ISLNK(st.st_mode):
        info.type, info.linkname = tarfile.SYMTYPE, os.readlink(path)
    elif stat.S_ISREG(st.st_mode):
        info.size = st.st_size
    else:
        raise _refuse(f"{arcname} in a build context is a device, socket or pipe")
    return info


def write(context: Path, checkout: Path, dest: Path) -> int:
    """The tar of `context` at `dest`; its size in bytes. ComposeError for what is refused."""
    if not context.is_dir() or context.is_symlink() or not inside(context, checkout):
        raise _refuse(f"the build context {context} is not a folder of the checkout")
    count = total = 0
    with tarfile.open(dest, "w", format=tarfile.PAX_FORMAT) as archive:
        for folder, dirs, files in os.walk(context, followlinks=False,
                                           onerror=_walk_error):
            dirs.sort()
            for name in [*sorted(dirs), *sorted(files)]:
                path = Path(folder, name)
                arcname = path.relative_to(context).as_posix()
                st = os.lstat(path)
                info = _info(path, arcname, st)
                count, total = count + 1, total + info.size
                if count > unpack_limits.MAX_MEMBERS or total > unpack_limits.MAX_BYTES:
                    raise _refuse(f"the build context {context.name} is too large to send")
                if info.isreg():
                    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
                    with os.fdopen(fd, "rb") as stream:
                        archive.addfile(info, stream)
                else:
                    archive.addfile(info)
    return dest.stat().st_size


def _walk_error(exc: OSError) -> None:
    raise _refuse(f"a build context cannot be read: {exc}")
