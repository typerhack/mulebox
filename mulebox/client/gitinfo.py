"""Read-only git queries the client needs: file list, base commit, branch.

git runs with an argument list in the project root (never through a shell) and with
`GIT_OPTIONAL_LOCKS=0`, so a snapshot never takes the index lock an agent may need.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from mulebox.common.errors import MuleboxError

GIT_BINARY = "git"


class GitError(MuleboxError):
    """git is missing, the folder is not a git worktree, or a git query failed."""


def _git(root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
    try:
        proc = subprocess.run(
            [GIT_BINARY, *args], cwd=root, capture_output=True, env=env, stdin=subprocess.DEVNULL
        )
    except OSError as exc:
        raise GitError(f"cannot run git ({exc}); install git to use mulebox") from exc
    if check and proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", errors="replace").strip()
        raise GitError(f"`git {' '.join(args)}` failed in {root}: {detail}")
    return proc


def ensure_worktree(root: Path) -> None:
    """Raise GitError unless `root` is inside a git worktree."""
    proc = _git(root, "rev-parse", "--is-inside-work-tree", check=False)
    if proc.returncode != 0 or proc.stdout.strip() != b"true":
        raise GitError(
            f"{root} is not inside a git worktree; mulebox sends the files git knows about, "
            "so run it from a git checkout (the folder holding .mulebox.yml)",
            error_code="project.not_git",
            fix="run it in the project's git checkout, or `git init` there and commit once")


def ensure_commit(root: Path) -> None:
    """Raise GitError in a repository without commits: a job records the commit it came from."""
    if not base_commit(root):
        raise GitError(f"{root} has no commits yet; commit once, then run this again",
                       error_code="project.no_commit",
                       fix="`git add -A && git commit -m \"first commit\"`, then run it again")


def list_files(root: Path) -> list[str]:
    """Tracked and untracked, not ignored paths under `root`, relative to it."""
    out = _git(root, "ls-files", "-co", "--exclude-standard", "-z").stdout
    names = {os.fsdecode(raw) for raw in out.split(b"\0") if raw}
    return sorted(names)


def tracked_files(root: Path) -> set[str]:
    """Paths git tracks under `root`, relative to it."""
    out = _git(root, "ls-files", "-c", "-z").stdout
    return {os.fsdecode(raw) for raw in out.split(b"\0") if raw}


def main_checkout(root: Path) -> Path | None:
    """The repository's main folder when `root` is the top of a linked worktree, else None.

    A worktree's folder is named after a task or a branch; the repository is what is shared."""
    try:
        out = _git(root, "rev-parse", "--path-format=absolute", "--show-toplevel", "--git-dir",
                   "--git-common-dir", check=False)
    except GitError:
        return None
    lines = out.stdout.decode(errors="surrogateescape").splitlines()
    if out.returncode != 0 or len(lines) != 3:
        return None
    top, own, common = (Path(line) for line in lines)
    if own == common or top != root.resolve():
        return None
    return common.parent if common.name == ".git" else common.with_suffix("")


def base_commit(root: Path) -> str:
    """`git rev-parse HEAD`, or an empty string in a repository without commits."""
    proc = _git(root, "rev-parse", "--verify", "-q", "HEAD", check=False)
    return proc.stdout.decode().strip() if proc.returncode == 0 else ""


def remote_url(root: Path) -> str:
    """The `origin` remote's URL, or "" without one."""
    proc = _git(root, "remote", "get-url", "origin", check=False)
    return proc.stdout.decode().strip() if proc.returncode == 0 else ""


def config_value(root: Path, key: str) -> str:
    """A `git config` value, or "" when it is not set."""
    proc = _git(root, "config", "--get", key, check=False)
    return proc.stdout.decode().strip() if proc.returncode == 0 else ""


MAX_BRANCHES = 5000


def branches(root: Path) -> tuple[str, ...]:
    """The repository's own branches, sorted; empty when git cannot say. Sent with each job so a
    node can remove the folders of branches no dev machine has any more (design.md, Disk use and
    cleanup on its own). Remote-tracking names are left out: they outlive a branch deleted on
    the remote until someone prunes them."""
    proc = _git(root, "for-each-ref", "--format=%(refname:short)", "refs/heads", check=False)
    if proc.returncode != 0:
        return ()
    names = {line for line in proc.stdout.decode(errors="surrogateescape").splitlines() if line}
    return () if len(names) > MAX_BRANCHES else tuple(sorted(names))  # a cut list would lie


def default_branch(root: Path) -> str:
    """The remote's default branch (`origin/HEAD`, such as `main`), or "" when it has none."""
    proc = _git(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD", check=False)
    name = proc.stdout.decode().strip() if proc.returncode == 0 else ""
    return name.partition("/")[2] if "/" in name else name


def branch(root: Path) -> str:
    """`git rev-parse --abbrev-ref HEAD` (`HEAD` when detached), or "" without commits."""
    proc = _git(root, "rev-parse", "--abbrev-ref", "HEAD", check=False)
    return proc.stdout.decode().strip() if proc.returncode == 0 else ""


def object_format(root: Path) -> str:
    """The repository's object hash, `sha1` or `sha256`; `sha1` when git is too old to say."""
    proc = _git(root, "rev-parse", "--show-object-format", check=False)
    name = proc.stdout.decode().strip() if proc.returncode == 0 else ""
    return name if name in ("sha1", "sha256") else "sha1"


def tree_entries(root: Path, commit: str) -> list[tuple[str, str, str]] | None:
    """(path relative to `root`, mode, object id) of every entry of `commit` under `root`,
    submodules included (mode 160000); None when git cannot list it."""
    proc = _git(root, "ls-tree", "-r", "-z", commit, check=False)
    if proc.returncode != 0:
        return None
    entries = []
    for raw in proc.stdout.split(b"\0"):
        if not raw:
            continue
        head, _, name = raw.partition(b"\t")
        mode, _kind, oid = head.decode().split(" ")
        entries.append((os.fsdecode(name), mode, oid))
    return entries


def merge_base(root: Path, ref: str) -> str:
    """`git merge-base HEAD <ref>`, or "" when there is none or git cannot say."""
    proc = _git(root, "merge-base", "HEAD", ref, check=False)
    return proc.stdout.decode().strip() if proc.returncode == 0 else ""


def changed_since(root: Path, base: str) -> list[tuple[str, str]] | None:
    """(status letter, path relative to `root`) of every tracked file under `root` that differs
    from `base` in the worktree, uncommitted changes included, renames as a delete and an add;
    None when git cannot say."""
    proc = _git(root, "diff", "--name-status", "--no-renames", "--relative", "-z", base,
                check=False)
    if proc.returncode != 0:
        return None
    parts = [os.fsdecode(raw) for raw in proc.stdout.split(b"\0") if raw]
    return list(zip(parts[0::2], parts[1::2]))


def untracked_files(root: Path) -> list[str]:
    """Untracked, not ignored paths under `root`, relative to it."""
    out = _git(root, "ls-files", "-o", "--exclude-standard", "-z").stdout
    return sorted(os.fsdecode(raw) for raw in out.split(b"\0") if raw)


def blob(root: Path, oid: str) -> bytes | None:
    """The content of a git object, or None when this repository does not have it. Never read in a
    partial clone: git would ask the remote for an object it lacks, and so tell it the id of a
    file that was never committed."""
    partial = r"^(extensions\.partialclone|remote\..*\.promisor)$"
    if _git(root, "config", "--get-regexp", partial, check=False).returncode != 1:  # 1: not set
        return None
    proc = _git(root, "cat-file", "blob", oid, check=False)
    return proc.stdout if proc.returncode == 0 else None


def file_at(root: Path, commit: str, path: str) -> bytes | None:
    """A file's bytes as `commit` holds it, `path` relative to `root`; None when it has none."""
    proc = _git(root, "show", f"{commit}:./{path}", check=False)
    return proc.stdout if proc.returncode == 0 else None
