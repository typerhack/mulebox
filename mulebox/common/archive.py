"""Safe tar and zip extraction into a folder inside the given roots (a node's, or a project's for `mulebox fetch`).

Used for job snapshots (tar.gz from the client), toolchain tarballs (tar.xz) and kept files. Every
member is checked before anything is written: no absolute names, no `..`, no device or
fifo entries, links must stay inside the destination. Extraction itself runs with
tarfile's `filter="data"`, which repeats those checks against the real file system (it
also refuses writing through a symlink that leaves the destination) and drops setuid
bits. The destination is created through `safepath.ensure_dir`. Entries and bytes are counted
against a budget first (common/unpack_limits.py), so a small archive cannot fill the disk.
"""

from __future__ import annotations

import os
import posixpath
import shutil
import stat
import tarfile
import zipfile
from collections.abc import Iterator
from pathlib import Path

from mulebox.common.errors import MuleboxError
from mulebox.common.safepath import Roots, ensure_dir
from mulebox.common.unpack_limits import Budget, UnpackLimit


class ArchiveError(MuleboxError):
    """An archive is unreadable or contains an entry that would escape its folder."""

    error_code = "job.workspace"  # common/error_codes.py


def _clean_name(name: str, where: Path) -> str:
    if name.startswith("/") or "\\" in name or "\0" in name:
        raise ArchiveError(f"{where}: refusing archive entry {name!r} (absolute or odd name)")
    norm = posixpath.normpath(name)
    if norm == ".." or norm.startswith("../") or ".." in name.split("/"):
        raise ArchiveError(f"{where}: refusing archive entry {name!r} (leaves the folder)")
    return norm


def _strip(name: str, prefix: str | None, where: Path) -> str | None:
    """Drop `prefix/` from name; None for the prefix folder itself."""
    if prefix is None:
        return name
    if name == prefix:
        return None
    if not name.startswith(prefix + "/"):
        raise ArchiveError(f"{where}: entry {name!r} is not under {prefix!r}")
    return name[len(prefix) + 1:]


def _check_link(member: tarfile.TarInfo, name: str, where: Path) -> None:
    target = member.linkname
    if member.issym():
        if target.startswith("/"):
            raise ArchiveError(f"{where}: symlink {name!r} points to an absolute path")
        joined = posixpath.normpath(posixpath.join(posixpath.dirname(name), target))
    else:
        joined = posixpath.normpath(target)
    if joined == ".." or joined.startswith("../") or joined.startswith("/"):
        raise ArchiveError(f"{where}: link {name!r} points outside the folder ({target!r})")


def _members(tar: tarfile.TarFile, prefix: str | None, where: Path) -> Iterator[tarfile.TarInfo]:
    budget = Budget(str(where))  # before anything is written (common/unpack_limits.py)
    for member in tar:
        budget.take(member)
        name = _strip(_clean_name(member.name, where), prefix, where)
        if name is None or name == ".":
            continue
        if not (member.isfile() or member.isdir() or member.issym() or member.islnk()):
            raise ArchiveError(f"{where}: refusing special entry {member.name!r}")
        changes: dict = {"name": name}
        if member.islnk():
            link = _strip(_clean_name(member.linkname, where), prefix, where)
            if link is None:
                raise ArchiveError(f"{where}: hard link {member.name!r} to the top folder")
            changes["linkname"] = link
        member = member.replace(**changes, deep=False)
        if member.issym() or member.islnk():
            _check_link(member, name, where)
        yield member


def extract_tar(archive: Path, dest: Path, roots: Roots, *, strip_prefix: str | None = None,
                ) -> Path:
    """Extract archive (any tarfile compression) into dest, created inside the roots.

    strip_prefix drops one leading folder every entry must be under (toolchain tarballs).
    """
    ensure_dir(dest, roots)
    try:
        with tarfile.open(archive, "r:*") as tar:
            members = list(_members(tar, strip_prefix, archive))
            tar.extractall(dest, members=members, filter="data")
    except ArchiveError:
        raise
    except UnpackLimit as exc:
        raise ArchiveError(str(exc), fix=exc.fix) from None
    except tarfile.FilterError as exc:
        raise ArchiveError(f"{archive}: refusing archive entry: {exc}") from exc
    except (tarfile.TarError, OSError, EOFError) as exc:
        raise ArchiveError(f"{archive}: cannot extract: {exc}") from exc
    return dest


def extract_zip(archive: Path, dest: Path, roots: Roots, *, strip_prefix: str | None = None,
                ) -> Path:
    """Extract a zip (a toolchain's, such as bun's) into dest, created inside the roots, with
    the checks extract_tar makes: no absolute or `..` names, every entry under `strip_prefix`,
    counted against the budget first. A zip's links are refused, not followed, and nothing is
    written but plain files and folders, so no entry can write through a link; a file keeps only
    its execute bits."""
    ensure_dir(dest, roots)
    try:
        with zipfile.ZipFile(archive) as zipped:
            entries = list(_zip_entries(zipped, strip_prefix, archive))
            for info, name in entries:
                target = dest / name
                if info.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                mode = 0o755 if (info.external_attr >> 16) & 0o111 else 0o644
                fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
                with os.fdopen(fd, "wb") as out, zipped.open(info) as src:
                    shutil.copyfileobj(src, out)
    except ArchiveError:
        raise
    except UnpackLimit as exc:
        raise ArchiveError(str(exc), fix=exc.fix) from None
    except (zipfile.BadZipFile, OSError, EOFError, ValueError) as exc:
        raise ArchiveError(f"{archive}: cannot extract: {exc}") from exc
    return dest


def _zip_entries(zipped: zipfile.ZipFile, prefix: str | None,
                 where: Path) -> Iterator[tuple[zipfile.ZipInfo, str]]:
    budget = Budget(str(where))
    for info in zipped.infolist():
        budget.take(_as_tar_member(info))
        name = _strip(_clean_name(info.filename.rstrip("/"), where), prefix, where)
        if name is None or name == ".":
            continue
        kind = stat.S_IFMT(info.external_attr >> 16)
        if kind not in (0, stat.S_IFREG, stat.S_IFDIR):
            raise ArchiveError(f"{where}: refusing entry {info.filename!r} (a link or special file)")
        yield info, name


def _as_tar_member(info: zipfile.ZipInfo) -> tarfile.TarInfo:
    """What the budget counts (unpack_limits.Budget takes tar members): a file's unpacked size."""
    member = tarfile.TarInfo(info.filename)
    member.type = tarfile.DIRTYPE if info.is_dir() else tarfile.REGTYPE
    member.size = info.file_size
    return member
