"""The files sent, told the git way, and whether they are exactly a commit (M34.1, design.md,
A pass that can be trusted).

While the archive is written, each entry gets its git object id beside its sha256: a regular
file as a blob of its content, a link as a blob of its target, with git's own mode (100644,
100755 for an owner-executable file, 120000 for a link). Two things come of it:
- `tree`: the sha256 over the sorted entries, one line each, `<path> NUL <git mode> NUL <object
  id>` + `\\n`, `ignore_changes` paths left out as in the fingerprint. Unlike the fingerprint it
  does not hash full permission bits, so a checkout with another umask gives the same `tree`.
- `commit`: the commit read before the snapshot, only when every entry sent (`ignore_changes`
  paths included) equals that commit's tree under the project root, minus the paths the
  excludes leave out. A changed, added, untracked or missing file gives "". So does a filter
  such as LFS, as the worktree's content is then not the stored blob.
`left_out` counts the commit's entries that were not sent: tracked files the excludes leave
out, links pointing outside the project and submodules. A pass that left a tracked file out is
not a pass of that commit's files (M34.4 holds to it).
"""

from __future__ import annotations

import hashlib
import os
import stat
from dataclasses import dataclass, field
from pathlib import Path

from mulebox.client import gitinfo
from mulebox.client.excludes import Excludes, Patterns

LINK_MODE = "120000"
EXEC_MODE = "100755"
FILE_MODE = "100644"
SUBMODULE_MODE = "160000"


def git_mode(st_mode: int) -> str:
    if stat.S_ISLNK(st_mode):
        return LINK_MODE
    return EXEC_MODE if st_mode & stat.S_IXUSR else FILE_MODE


class BlobHash:
    """A git blob id built as the bytes go by: `blob <size> NUL` then the content."""

    def __init__(self, size: int, algorithm: str = "sha1") -> None:
        self._hash = hashlib.new(algorithm)
        self._hash.update(f"blob {size}\0".encode())

    def update(self, data: bytes) -> None:
        self._hash.update(data)

    def hexdigest(self) -> str:
        return self._hash.hexdigest()


def link_blob(target: str, algorithm: str = "sha1") -> str:
    data = os.fsencode(target)
    blob = BlobHash(len(data), algorithm)
    blob.update(data)
    return blob.hexdigest()


@dataclass(frozen=True)
class GitFiles:
    commit: str  # "" unless the files sent are exactly this commit's
    tree: str
    left_out: int


@dataclass
class GitTree:
    """Collects the entries sent, then compares them with the commit read before."""

    unchecked: Patterns | None = None
    entries: dict[str, tuple[str, str]] = field(default_factory=dict)  # path -> (mode, id)
    skipped: set[str] = field(default_factory=set)  # links pointing outside: never sent

    def add(self, path: str, st_mode: int, oid: str) -> None:
        self.entries[path] = (git_mode(st_mode), oid)

    def tree(self) -> str:
        digest = hashlib.sha256()
        for path in sorted(self.entries):
            if self.unchecked and self.unchecked.matches(path):
                continue
            mode, oid = self.entries[path]
            digest.update(f"{path}\0{mode}\0{oid}\n".encode("utf-8", errors="surrogateescape"))
        return digest.hexdigest()

    def against(self, root: Path, commit: str, excludes: Excludes) -> GitFiles:
        listed = gitinfo.tree_entries(root, commit) if commit else None
        if listed is None:
            return GitFiles("", self.tree(), 0)
        wanted, left_out = {}, 0
        for path, mode, oid in listed:
            if mode == SUBMODULE_MODE or path in self.skipped or excludes.excluded(path, True):
                left_out += 1
            else:
                wanted[path] = (mode, oid)
        same = wanted == self.entries
        return GitFiles(commit if same else "", self.tree(), left_out)


def algorithm(root: Path) -> str:
    return "sha256" if gitinfo.object_format(root) == "sha256" else "sha1"
