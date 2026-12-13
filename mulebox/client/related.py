"""The files a change touches, and whether a related run may stand in for the full job (M34.2,
design.md, Testing only what changed; the job form: common/related_jobs.py).

The dev machine works the change out, as the node's git history holds only mulebox's own job
commits: the files that differ from the merge base with the default branch (or the job's
`base:`, for a project whose pull requests target another branch), uncommitted and untracked
files included, through the same excludes as a snapshot. A package manifest or npm lockfile that
changed only in its version is left out (client/version_bump.py), as a release bump reaches no
test. The full job runs instead,
with the reason said, when:
- a path matches the job's `full_when` or mulebox's own list (lockfiles, package manifests,
  `.mulebox.yml`, compose files, tsconfig), as such a change can reach any test;
- a file was deleted (a rename counts as one), as the runner cannot be given a path that is gone;
- more than MAX_FILES files changed;
- there is no merge base (no default branch known, or no history in common with it).
An empty selection runs nothing, and says so.
"""

from __future__ import annotations

import shlex
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath

from mulebox.client import gitinfo, version_bump
from mulebox.client.excludes import Excludes, Patterns
from mulebox.common.related_jobs import FILES

MAX_FILES = 300
LOCKFILES = ("package-lock.json", "npm-shrinkwrap.json", "pnpm-lock.yaml", "yarn.lock",
             "bun.lock", "bun.lockb", "poetry.lock", "uv.lock", "pdm.lock", "Pipfile.lock",
             "Cargo.lock", "go.sum", "composer.lock", "Gemfile.lock", "Package.resolved",
             "Podfile.lock", "mix.lock", "pubspec.lock")
MANIFESTS = ("package.json", "pnpm-workspace.yaml", "pyproject.toml", "setup.py", "setup.cfg",
             "Pipfile", "requirements*.txt", "Cargo.toml", "go.mod", "go.work", "composer.json",
             "Gemfile", "Package.swift", "Podfile", "mix.exs", "pubspec.yaml", ".mulebox.yml",
             "docker-compose*.yml", "docker-compose*.yaml", "compose*.yml", "compose*.yaml",
             "Dockerfile*", "tsconfig*.json", ".nvmrc", ".node-version", ".python-version",
             ".tool-versions", "rust-toolchain*")
_ALWAYS = LOCKFILES + MANIFESTS


@dataclass(frozen=True)
class Change:
    files: tuple[str, ...]  # the changed paths, relative to the project root, sorted
    full_why: str | None = None  # why the full job runs instead; None: a related run


def _default_ref(root: Path) -> str:
    name = gitinfo.default_branch(root)
    return f"origin/{name}" if name else ""


def _base_ref(root: Path, base: str | None) -> str:
    """The ref the change is counted from: the job's `base` (its remote branch, else a local one
    of that name), else the default branch."""
    if not base:
        return _default_ref(root)
    remote = f"origin/{base}"
    if gitinfo.merge_base(root, remote) or not gitinfo.merge_base(root, base):
        return remote
    return base


def _always(path: str, compose: tuple[str, ...]) -> bool:
    name = PurePosixPath(path).name
    return path in compose or any(fnmatchcase(name, pattern) for pattern in _ALWAYS)


def changes(root: Path, exclude: tuple[str, ...] = (), full_when: tuple[str, ...] = (),
            compose: tuple[str, ...] = (), base_branch: str | None = None) -> Change:
    """What changed since the merge base with the default branch (or `base_branch`), and
    whether that rules a related run out."""
    ref = _base_ref(root, base_branch)
    base = gitinfo.merge_base(root, ref) if ref else ""
    if not base:
        why = (f"no merge base with {ref}" if ref else
               "the repository names no default branch (origin/HEAD)")
        return Change((), why)
    listed = gitinfo.changed_since(root, base)
    if listed is None:
        return Change((), f"git could not list the changes since {base[:12]}")
    excludes = Excludes(exclude)
    deleted = sorted(path for status, path in listed if status == "D"
                     and not excludes.excluded(path, True))
    if deleted:
        return Change((), f"a file was deleted or renamed: {deleted[0]}")
    tracked = {path for _, path in listed if not version_bump.only_version(root, base, path)}
    paths = sorted({p for p in tracked if not excludes.excluded(p, True)}
                   | {p for p in gitinfo.untracked_files(root) if not excludes.excluded(p, False)})
    return decide(paths, full_when, compose)


def decide(paths: list[str], full_when: tuple[str, ...] = (),
           compose: tuple[str, ...] = ()) -> Change:
    """The rules on a list of changed paths (pure; `changes` gives it the list)."""
    own = Patterns(full_when)
    for path in paths:
        if own.matches(path):
            return Change(tuple(paths), f"{path} changed, which `full_when` names")
        if _always(path, compose):
            return Change(tuple(paths), f"{path} changed, which can reach every test")
    if len(paths) > MAX_FILES:
        return Change(tuple(paths), f"{len(paths)} files changed, more than {MAX_FILES}")
    return Change(tuple(paths))


def command(run: str, files: tuple[str, ...]) -> str:
    """The job's command with `{files}` filled, each path quoted for the shell."""
    return run.replace(FILES, " ".join(shlex.quote(path) for path in files))
