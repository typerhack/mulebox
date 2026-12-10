"""The run's own `timeout-minutes`, read by the job-started hook where it can (M16.12).

The hook runs before any step, so the run's checkout is not there yet. A host runner's workspace
often holds an earlier checkout of the same repository, though: a second job of the same run, a
rerun or a matrix leg finds the commit of the run's workflow file in it. Read from there only,
and only advice comes of it: any failure gives None, never an error, as it must never stop the
reservation.

- The folder is this runner's own, never one the job names: `<runners>/<RUNNER_NAME>/_work/
  <repo>/<repo>`, the checkout's default place, with no link on the way and inside the runners
  root. An isolated runner's job is not read at all (its values come from its container).
- Its `.git` must be a folder of its own: not a file pointing elsewhere, not a link, with no
  `commondir`, no alternates and no link among its objects, refs, config or HEAD, so nothing
  comes from outside the checkout.
- The file is `GITHUB_WORKFLOW_REF`'s path (`owner/repo/.github/workflows/ci.yml@refs/...`), at
  `GITHUB_WORKFLOW_SHA`, the commit GitHub took the workflow from.
- `git cat-file` only (no filters, no hooks), with every GIT_* of the caller's environment
  dropped, no system or global config, no replace refs
  (GIT_NO_REPLACE_OBJECTS), no fetch of a missing object (GIT_NO_LAZY_FETCH); its size asked
  first (`-s`) and the blob read up to that bound, with a deadline of a few seconds after which
  git is killed.

Anything else gives None, and the hook says the limit in general words (common/gh_clock.py).
"""

from __future__ import annotations

import os
import re
import signal
import subprocess
import threading
from collections.abc import Callable, Mapping
from pathlib import Path

from mulebox.common import workflow_jobs
from mulebox.runners import layout
from mulebox.runners.names import RunnerUsageError, check_name, check_repo
from mulebox.worker.paths import NodePaths

GIT_TIMEOUT_S = 5.0
MAX_BYTES = 256 * 1024
_REF = re.compile(r"[^/@]+/[^/@]+/(\.github/workflows/[A-Za-z0-9._/-]+\.ya?ml)@.+")
_SHA = re.compile(r"[0-9a-f]{40}([0-9a-f]{24})?")
Run = Callable[[list[str], int], bytes | None]  # argv, at most this many bytes of output
_ENV = {"GIT_NO_LAZY_FETCH": "1", "GIT_NO_REPLACE_OBJECTS": "1", "GIT_TERMINAL_PROMPT": "0",
        "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}


def _clean_env() -> dict[str, str]:
    """The environment without any GIT_* of the caller's (GIT_OBJECT_DIRECTORY, GIT_DIR and the
    like would point git elsewhere), plus mulebox's own."""
    return {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, **_ENV}


def _git(argv: list[str], limit: int) -> bytes | None:
    """git's output, read up to `limit` bytes within GIT_TIMEOUT_S; None on failure, a timeout or
    more than that. The read runs in a thread, so a git that stalls with its output open is
    killed at the deadline, with its whole process group, not waited for."""
    try:
        proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                stdin=subprocess.DEVNULL, env=_clean_env(),
                                start_new_session=True)  # its own group, killed as one
    except OSError:
        return None
    got: list[bytes] = []

    def reader() -> None:
        try:
            got.append(proc.stdout.read(limit + 1) if proc.stdout else b"")
        except (OSError, ValueError):
            pass

    thread = threading.Thread(target=reader, daemon=True)
    thread.start()
    thread.join(GIT_TIMEOUT_S)
    try:
        if thread.is_alive() or not got or len(got[0]) > limit:
            return None
        code = proc.wait(timeout=max(0.1, GIT_TIMEOUT_S))
    except subprocess.SubprocessError:
        return None
    finally:
        if proc.poll() is None or thread.is_alive():
            _kill_group(proc)
        thread.join(1.0)
        if proc.stdout and not thread.is_alive():  # closing under a blocked read would wait
            proc.stdout.close()
    return got[0] if code == 0 else None


def _kill_group(proc: subprocess.Popen) -> None:
    """Kill git and anything it started, which could hold its output open."""
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except OSError:
        proc.kill()
    proc.wait()


def workflow_path(env: Mapping[str, str]) -> str | None:
    found = _REF.fullmatch(env.get("GITHUB_WORKFLOW_REF") or "")
    return found.group(1) if found and ".." not in found.group(1).split("/") else None


def checkout(env: Mapping[str, str], paths: NodePaths) -> Path | None:
    """This runner's own earlier checkout of the repository, or None when it may not be read."""
    try:
        runner = layout.runner_dir(paths, check_name(env.get("RUNNER_NAME") or ""))
        name = check_repo(env.get("GITHUB_REPOSITORY") or "").split("/")[1]
    except RunnerUsageError:
        return None
    if layout.read_meta(runner).get("isolated") is True:
        return None
    folder = runner / "_work" / name / name
    git = folder / ".git"
    try:
        root = Path(paths.runners).resolve(strict=True)
        if folder.resolve(strict=True) != root / folder.relative_to(paths.runners):
            return None  # a link on the way
    except (OSError, ValueError):
        return None
    return folder if _own_git(git) else None


def _own_git(git: Path) -> bool:
    """A `.git` folder whose objects are all its own: no link to it or to what git reads in it,
    no `commondir` (a worktree's pointer to another repository), no alternates."""
    if git.is_symlink() or not git.is_dir():
        return False
    if any((git / name).exists() or (git / name).is_symlink()
           for name in ("commondir", "objects/info/alternates", "objects/info/http-alternates")):
        return False
    objects = git / "objects"
    parts = [objects, objects / "pack", objects / "info", git / "refs", git / "packed-refs",
             git / "config", git / "HEAD"]
    if any(part.is_symlink() for part in parts) or not objects.is_dir():
        return False
    try:
        return not any(entry.is_symlink() for entry in objects.iterdir())
    except OSError:
        return False


def _read(env: Mapping[str, str], paths: NodePaths, run: Run) -> float | None:
    path, sha, job = workflow_path(env), env.get("GITHUB_WORKFLOW_SHA") or "", env.get("GITHUB_JOB")
    if path is None or not _SHA.fullmatch(sha) or not job:
        return None
    folder = checkout(env, paths)
    if folder is None:
        return None
    git = ["git", "--git-dir", str(folder / ".git"), "-c", "core.fsmonitor=false",
           "--no-optional-locks", "cat-file"]
    size = run([*git, "-s", f"{sha}:{path}"], 32)
    if size is None or not size.strip().isdigit() or int(size) > MAX_BYTES:
        return None
    text = run([*git, "blob", f"{sha}:{path}"], MAX_BYTES)
    if text is None:
        return None
    found = workflow_jobs.parse(text.decode("utf-8")).get(job)
    return workflow_jobs.limit_min(found) if found is not None else None


def read(env: Mapping[str, str], paths: NodePaths, run: Run = _git) -> float | None:
    """GitHub's limit on this job in minutes, or None when it cannot be read reliably. Never
    raises: what it finds is advice, and the reservation goes on without it."""
    try:
        return _read(env, paths, run)
    except Exception:  # noqa: BLE001 - advice only; nothing may stop the reserve
        return None
