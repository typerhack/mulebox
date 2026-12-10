"""Giving root-owned files in a job folder back to the worker's user, without sudo.

Containers often run as root and write into the bind-mounted checkout. The worker's user
cannot delete such files, and mulebox never escalates. Docker can do one narrow thing
instead: a throwaway container changes the owner of the job folder, and then safepath
deletes it as always, so every delete still goes through safepath. Nothing here deletes.

The mount is the safety boundary. It is one job folder, proven by `safepath.confirm_dir`
to be a real directory inside the jobs root: no symlink on the way, not the root itself,
no mount in or above it. By then every job process and container is gone, so nothing is
left to swap it. The container gets no network, a read-only root file system, no new
privileges, and only the capabilities `chown` and `chmod` use on files of another user. A
symlink inside the folder is changed as a link (`-h`), and could only lead into this
disposable container anyway, since nothing else of the machine is mounted.

A hard link is the one way out of the mount: a file in the folder can be another name of a file
elsewhere on the same file system, and changing its owner would change that file. So only
folders and entries with one link are given back (`find -links 1`); a file with more names keeps
its owner, and the folder it is in, given back, still lets it be removed. `chmod` touches only
folders and such files, never what a symlink points to.

The helper has a name of its own. If the call times out, the docker client is killed but the
container may still be running, so it is removed by that name and waited for until it is gone:
nothing of it may still be changing files when the caller goes on. If it cannot be proven gone
(the daemon does not answer), HelperStayed says so: the caller must not go on as if it were
done. A runner's helper also carries the runner's name as a label, so a later hook finds one an
earlier hook could not prove gone (`leftover`), and its caller can keep the name before the
helper is started (`named`). With a Deadline every docker call, and the wait
for the helper to go, keeps within it.

A project's package caches get the same treatment after a compose job (caches.py), with the
cache root as the root passed: the mount is that project's folder under `packages/`, proven
the same way. A job can have left anything in it, which is no worse here than in a job
folder, for the same reasons.

The image is pinned by digest because it runs as root over job files.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from pathlib import Path

from mulebox.common import compose
from mulebox.common.deadline import UNBOUNDED, Deadline
from mulebox.common.ids import new_id
from mulebox.common.safepath import Roots, UnsafePath, confirm_dir
from mulebox.worker.docker import Docker, DockerError, call_timeout
from mulebox.worker.paths import NodePaths

HELPER_IMAGE = ("alpine:3.22@sha256:"
                "2e0b81d60597f449baa56dc25d355367869d2dca4cd57e866f1e2b52af3eb55f")
MOUNT_AT = "/reclaim"
TIMEOUT_S = 300.0
GONE_CHECKS = 10
LABEL_RUNNER = "mulebox.runner"  # a runner's helper, for `leftover`
_SCRIPT = (f'find {MOUNT_AT} \\( -type d -o -links 1 \\) -exec chown -h "$1" {{}} + && '
           f'find {MOUNT_AT} \\( -type d -o \\( -type f -links 1 \\) \\) '
           '-exec chmod u+rwX {} +')


class HelperStayed(DockerError):
    """The helper may still be changing files: it could not be proven gone."""

    def __init__(self, name: str | None, message: str | None = None) -> None:
        super().__init__(message or f"the helper container {name} is still there after a timeout")
        self.name = name


def helper_args(source: str, job_id: str, worker: str, uid: int, gid: int,
                name: str | None = None, runner: str | None = None) -> tuple[str, ...]:
    """The exact `docker run`; `source` must come from `confirm_dir`."""
    if "," in source:  # would end the path inside the --mount value
        raise UnsafePath(f"{source} contains a comma; refusing to mount it")
    return (
        "run", "--rm", *(("--name", name) if name else ()),
        "--label", f"{compose.LABEL_JOB}={job_id}",
        "--label", f"{compose.LABEL_WORKER}={worker}",
        *(("--label", f"{LABEL_RUNNER}={runner}") if runner else ()),
        "--mount", f"type=bind,source={source},target={MOUNT_AT}",
        "--network=none",
        "--read-only",
        "--security-opt=no-new-privileges",
        "--cap-drop=ALL",
        "--cap-add=CHOWN",
        "--cap-add=DAC_READ_SEARCH",
        "--cap-add=FOWNER",
        "--pids-limit=16",
        HELPER_IMAGE,
        "sh", "-c", _SCRIPT, "mulebox-reclaim", f"{uid}:{gid}",
    )


def _run(docker: Docker, source: Path, job_id: str, worker: str,
         timeout_s: float = TIMEOUT_S, runner: str | None = None,
         deadline: Deadline = UNBOUNDED, named: Callable[[str], None] | None = None) -> None:
    name = f"mulebox-reclaim-{new_id('job')}"
    if named is not None:
        named(name)  # kept by the caller before the helper exists; a failure starts nothing
    try:
        docker.run(*helper_args(str(source), job_id, worker, os.getuid(), os.getgid(), name,
                                runner), timeout_s=timeout_s)
    except DockerError:
        gone(docker, name, deadline)  # a killed client can leave the container changing files
        raise


def gone(docker: Docker, name: str, deadline: Deadline = UNBOUNDED) -> None:
    """Remove the helper by its name and wait until Docker no longer lists it; HelperStayed if
    it stays (GONE_CHECKS tries, or until the deadline), so the caller never goes on while it
    may still be changing files."""
    tries = 0
    while True:
        try:
            docker.run("rm", "--force", name, timeout_s=call_timeout(deadline))
        except DockerError:
            pass  # not there (any more), or the daemon is slow: the listing decides
        try:
            if not docker.lines("ps", "--all", "--quiet", "--filter", f"name=^{name}$",
                                timeout_s=call_timeout(deadline)):
                return
        except DockerError:
            pass
        tries += 1
        if (deadline.passed() if deadline.bounded else tries >= GONE_CHECKS):
            raise HelperStayed(name)
        time.sleep(1.0)


def leftover(docker: Docker, runner: str, deadline: Deadline = UNBOUNDED) -> None:
    """Remove every helper of this runner an earlier hook left, and wait for each to go;
    HelperStayed for one that stays, DockerError when Docker does not answer."""
    names = docker.lines("ps", "--all", "--format", "{{.Names}}", "--filter",
                         f"label={LABEL_RUNNER}={runner}", timeout_s=call_timeout(deadline))
    for name in names:
        gone(docker, name, deadline)


def reclaim(docker: Docker, paths: NodePaths, project: str, job_id: str, worker: str) -> None:
    """Make the worker's user own everything in this job's folder."""
    _run(docker, confirm_dir(paths.job_dir(project, job_id), Roots((paths.jobs,))), job_id, worker)


def reclaim_tree(docker: Docker, paths: NodePaths, tree: Path, job_id: str, worker: str) -> None:
    """Make the worker's user own everything in a project's worktree."""
    _run(docker, confirm_dir(tree, Roots((paths.projects,))), job_id, worker)


def reclaim_cache(docker: Docker, paths: NodePaths, project: str, job_id: str,
                  worker: str) -> None:
    """Make the worker's user own everything in this project's package caches."""
    source = confirm_dir(paths.packages_dir(project), Roots((paths.cache,)))
    _run(docker, source, job_id, worker)


def reclaim_runner_dir(docker: Docker, paths: NodePaths, folder: Path, worker: str,
                       timeout_s: float = TIMEOUT_S, *, runner: str | None = None,
                       deadline: Deadline = UNBOUNDED,
                       named: Callable[[str], None] | None = None) -> None:
    """Make the worker's user own everything an isolated runner's container wrote in one of
    its folders (`io-*`, `_diag`), as the container's user is not the node's, or a plain
    runner's `_work` (runners/workspace_repair.py)."""
    _run(docker, confirm_dir(folder, Roots((paths.runners,))), new_id("job"), worker, timeout_s,
         runner, deadline, named)
