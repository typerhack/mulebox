"""The node's copy of a repository, for isolated runners' checkouts (design.md, A checkout that
fetches only what changed, M23.14).

One bare copy per repository, never shallow, at `<runners>/_mirrors/<owner>/<repo>.git`:

- made by the node only (mirror_keeper.py), in a hidden folder beside it and put in place when
  whole, its branches fetched from `https://github.com/<owner>/<repo>`, with the node's `gh`
  token for a private repository (mirror_git.py: never written in its configuration);
- git's automatic gc and maintenance off in it, `transfer.fsckObjects` on, files readable by
  the container's user (`--shared=0644`), as it is mounted read-only (mirror_mount.py);
- a job's commit fetched into it before the job's own checkout (`fetch_commit`), under the
  copy's fetch lock (mirror_lock.py), with a time limit, and its whole tree checked present;
  its ref, `refs/mulebox/<ms>-<sha>`, names when it was written, and only the newest refs are
  kept, as a ref is what makes git offer a commit as a have. Removing a ref never removes an
  object;
- replaced whole, never changed in place: `retire` renames it to `.retired-<repo>.git-<gen>`,
  and `sweep` removes a retired copy only when no container started with it runs.

Every folder is reached through safepath (no symlink below the runners root).
"""

from __future__ import annotations

import os
import re
import threading
import time
from collections.abc import Callable
from pathlib import Path

from mulebox.common import safefile
from mulebox.common.errors import MuleboxError
from mulebox.common.ids import new_ulid
from mulebox.common.safepath import confirm_dir, ensure_dir, remove_tree
from mulebox.runners import mirror_git, mirror_lock
from mulebox.runners.mirror_git import MirrorError
from mulebox.runners.names import check_repo, repo_url
from mulebox.worker.paths import NodePaths

BASE = "_mirrors"
MOUNT = "/mulebox-mirror"
ALTERNATES = f"{MOUNT}/objects"
REFS = "refs/mulebox/"
GEN = "mulebox-generation"
KEEP_REFS = 50
MAKE_TIMEOUT_S = 6 * 3600.0
FETCH_LIMIT_S = 600.0
CHECK_S = 120.0  # a commit's whole tree read from the copy
RETIRE_WAIT_S = 90.0  # a container starting with the copy holds it this long at most
CONFIG = (("gc.auto", "0"), ("gc.autoDetach", "false"), ("maintenance.auto", "false"),
          ("transfer.fsckObjects", "true"), ("fetch.fsckObjects", "true"),
          ("core.logAllRefUpdates", "false"), ("fetch.writeCommitGraph", "false"))
_SHA = re.compile(r"[0-9a-f]{40}")
_GEN = re.compile(r"[0-9a-z]{10,40}")
RETIRED = ".retired-"
MAKING = ".making-"
Token = Callable[[], "str | None"] | str | None


class BrokenCopy(MirrorError):
    """The copy holds a commit but not everything under it: it must be made again."""


def base(paths: NodePaths) -> Path:
    return paths.runners / BASE


def path(paths: NodePaths, repo: str) -> Path:
    owner, name = check_repo(repo).split("/")
    return base(paths) / owner / f"{name}.git"


def generation(paths: NodePaths, copy: Path) -> str | None:
    """The copy's generation, or None when there is no whole copy there, or a symlink on the
    way to it."""
    try:
        confirm_dir(copy / "objects", paths.roots)
        data = safefile.read_bytes(copy / GEN, paths.roots, 64)
    except (MuleboxError, OSError):
        return None
    gen = (data or b"").decode(errors="replace").strip()
    return gen if _GEN.fullmatch(gen) else None


def make(paths: NodePaths, repo: str, *, token: Token = None, source: str | None = None,
         timeout_s: float = MAKE_TIMEOUT_S,
         wanted: Callable[[], bool] = lambda: True) -> str | None:
    """Make the copy with every branch (one full download); its generation, or None when it is
    no longer `wanted` once whole (its last runner was removed meanwhile). A copy already there
    is kept; another make or fetch running is a MirrorError. `source`: another URL, for tests."""
    target = path(paths, repo)
    found = generation(paths, target)
    if found:
        return found
    folder = ensure_dir(target.parent, paths.roots)
    with mirror_lock.held(paths, target, "fetch") as lock:  # git holds it too
        for left in folder.glob(f"{MAKING}{target.name}-*"):
            remove_tree(left, paths.roots)  # a make a stop or a crash cut short
        gen = new_ulid().lower()
        tmp = folder / f"{MAKING}{target.name}-{gen}"
        try:
            mirror_git.run(["init", "--bare", "--quiet", "--shared=0644", str(tmp)])
            inside = confirm_dir(tmp, paths.roots)
            for key, value in CONFIG:
                mirror_git.run(["config", key, value], cwd=inside)
            mirror_git.run(["fetch", "--quiet", "--no-tags", "--no-write-fetch-head",
                            source or repo_url(repo), "+refs/heads/*:refs/heads/*"], cwd=inside,
                           token=token() if callable(token) else token, timeout_s=timeout_s,
                           keep=(lock,))
            safefile.write_text(tmp / GEN, gen + "\n", paths.roots, 0o644)
            with mirror_lock.held(paths, target, "use", wait_s=RETIRE_WAIT_S):
                if not wanted():
                    return None
                found = generation(paths, target)
                if found:
                    return found  # made meanwhile
                confirm_dir(folder, paths.roots)
                os.rename(tmp, target)
        finally:
            if os.path.lexists(tmp):
                remove_tree(tmp, paths.roots)
    return gen


def fetch_commit(paths: NodePaths, repo: str, sha: str, *, token: Token = None,
                 source: str | None = None, limit_s: float = FETCH_LIMIT_S,
                 cancel: threading.Event | None = None, gen: str | None = None,
                 clock: Callable[[], float] = time.monotonic) -> bool:
    """Bring the job's commit, and everything under it, into the copy within `limit_s` (the
    wait for the lock and for the token included), given up and git killed once `cancel` is
    set; True when fetched now, False when the copy had it. BrokenCopy when the copy holds the
    commit without all a checkout of it needs. `gen`: the copy the job's container mounts; a
    copy renewed since is not fetched into."""
    if not isinstance(sha, str) or not _SHA.fullmatch(sha):
        raise MirrorError("the job's commit is not a 40-letter commit id")
    copy = path(paths, repo)
    if generation(paths, copy) is None:
        raise MirrorError("the node has no copy of the repository yet")
    end = clock() + limit_s
    with mirror_lock.held(paths, copy, "fetch", wait_s=limit_s, cancel=cancel) as lock:
        if gen is not None and generation(paths, copy) != gen:
            raise MirrorError("it was renewed after this job's container started")
        copy = confirm_dir(copy, paths.roots)
        _tidy_tmp(copy)
        if _has(copy, sha):
            _check(copy, sha, cancel)
            _keep_ref(copy, sha, lock)
            return False
        secret = token() if callable(token) else token
        mirror_git.run(["fetch", "--quiet", "--no-tags", "--no-write-fetch-head",
                        source or repo_url(repo), f"+{sha}:{_ref(sha)}"], cwd=copy,
                       token=secret, timeout_s=end - clock(), keep=(lock,), cancel=cancel)
        _check(copy, sha, cancel)
        _keep_ref(copy, sha, lock, written=True)
        return True


def _ref(sha: str) -> str:
    return f"{REFS}{time.time_ns() // 1_000_000:015d}-{sha}"


def _has(copy: Path, sha: str) -> bool:
    try:
        mirror_git.run(["cat-file", "-e", f"{sha}^{{commit}}"], cwd=copy)
    except MirrorError:
        return False
    return True


def _check(copy: Path, sha: str, cancel: threading.Event | None) -> None:
    """The commit's whole tree is in the copy, every blob included (what a depth-1 checkout
    needs from it); BrokenCopy if not."""
    try:
        mirror_git.run(["rev-list", "--objects", "--missing=error", "-n", "1", sha], cwd=copy,
                       timeout_s=CHECK_S, cancel=cancel)
    except MirrorError as exc:
        if cancel is not None and cancel.is_set():
            raise
        raise BrokenCopy(f"it holds {sha[:12]} without all a checkout needs: {exc}") from None


def _keep_ref(copy: Path, sha: str, lock: int, written: bool = False) -> None:
    """One ref for the commit, named by when it was written; beyond KEEP_REFS the oldest go,
    never the one just written."""
    refs = mirror_git.run(["for-each-ref", "--format=%(refname)", REFS], cwd=copy).split()
    mine = [r for r in refs if r.endswith(f"-{sha}")]
    if written and mine:
        newest = max(mine)
    else:
        newest = _ref(sha)
        mirror_git.run(["update-ref", newest, sha], cwd=copy, keep=(lock,))
    others = sorted((r for r in refs if r != newest), reverse=True)
    stale = [r for r in others if r.endswith(f"-{sha}")]
    stale += [r for r in others if not r.endswith(f"-{sha}")][KEEP_REFS - 1:]
    for ref in stale:
        mirror_git.run(["update-ref", "-d", ref], cwd=copy, keep=(lock,))


def _tidy_tmp(copy: Path) -> None:
    """What a killed fetch left (a half-written pack): only git under the fetch lock writes
    here, and it is held now."""
    pack = copy / "objects" / "pack"
    for entry in pack.glob("tmp_*") if pack.is_dir() and not pack.is_symlink() else ():
        if entry.is_file() and not entry.is_symlink():
            entry.unlink()


def retire(paths: NodePaths, repo: str) -> str | None:
    """Take the copy out of use: renamed, it is mounted by no new container and removed by
    `sweep` once none started with it runs. Its generation, or None when there was none."""
    copy = path(paths, repo)
    if generation(paths, copy) is None:
        return None
    with mirror_lock.held(paths, copy, "use", wait_s=RETIRE_WAIT_S):
        gen = generation(paths, copy)
        if gen is None:
            return None
        confirm_dir(copy, paths.roots)
        os.rename(copy, copy.parent / f"{RETIRED}{copy.name}-{gen}")
        return gen


def retired(paths: NodePaths, repo: str) -> dict[str, Path]:
    """{generation: folder} of the repository's retired copies."""
    copy = path(paths, repo)
    prefix = f"{RETIRED}{copy.name}-"
    try:
        confirm_dir(copy.parent, paths.roots)
    except (MuleboxError, OSError):
        return {}
    return {entry.name[len(prefix):]: entry for entry in copy.parent.iterdir()
            if entry.name.startswith(prefix) and _GEN.fullmatch(entry.name[len(prefix):])
            and entry.is_dir() and not entry.is_symlink()}


def repos(paths: NodePaths) -> list[str]:
    """`owner/repo` of every copy, retired or not, on the node."""
    try:
        confirm_dir(base(paths), paths.roots)
    except (MuleboxError, OSError):
        return []
    found = set()
    for owner in sorted(base(paths).iterdir()):
        if owner.is_symlink() or not owner.is_dir():
            continue
        for entry in sorted(owner.iterdir()):
            name = entry.name
            if name.startswith(RETIRED):
                name = name[len(RETIRED):].rsplit("-", 1)[0]
            if name.endswith(".git") and not name.startswith("."):
                found.add(f"{owner.name}/{name[:-4]}")
    return sorted(found)


def sweep(paths: NodePaths, repo: str, in_use: set[str],
          seen: dict[str, Path] | None = None) -> list[Path]:
    """Remove the repository's retired copies no running container started with: only those
    of `seen`, listed before `in_use` was read, so one retired since is never taken."""
    gone = []
    for gen, folder in (retired(paths, repo) if seen is None else seen).items():
        if gen not in in_use and os.path.isdir(folder):
            remove_tree(folder, paths.roots)
            gone.append(folder)
    return gone


def tidy(paths: NodePaths, repo: str) -> None:
    """With no copy of the repository left, its lock files and an empty owner folder go too."""
    copy = path(paths, repo)
    if generation(paths, copy) is not None or retired(paths, repo):
        return
    try:
        confirm_dir(copy.parent, paths.roots)
    except (MuleboxError, OSError):
        return
    for kind in mirror_lock.KINDS:
        remove_tree(copy.parent / mirror_lock.name(copy, kind), paths.roots)
    if not any(copy.parent.iterdir()):
        remove_tree(copy.parent, paths.roots)
