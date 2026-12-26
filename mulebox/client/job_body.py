"""What a job is on the wire: the argv, the environment and the `submit` body."""

from __future__ import annotations

import platform
from collections.abc import Sequence
from typing import Any

from mulebox.client import dev_machine
from mulebox.client.snapshot import Snapshot
from mulebox.common import compose, fresh_paths, isolation
from mulebox.common.config import ProjectConfig
from mulebox.common.config_jobs import HOST_PORTS_KEY, join_ports
from mulebox.common.ids import new_id

RUN_JOB_NAME = "run"
WARM_JOB_NAME = "warm"
WARM_ARGV = ["true"]  # everything a job has before its command, and no command


def job_request(project: ProjectConfig, target: str | Sequence[str]) -> tuple[str, list[str]]:
    """(job name, argv): a job from .mulebox.yml runs as `bash -e -c <script>`, so the first
    failing line of a multi-line job fails it, as in a GitHub Actions `run:` step."""
    if isinstance(target, str):
        return target, ["bash", "-e", "-c", project.jobs[target]]
    return RUN_JOB_NAME, list(target)


def job_env(project: ProjectConfig) -> dict[str, str]:
    """The project's `env:` values, plus the compose file list (common/compose.py), the
    names of the job's own ports (config_jobs.py), an isolated job's image (isolation.py) and
    the paths it starts without (fresh_paths.py)."""
    env = dict(project.env)
    if project.compose:
        env[compose.COMPOSE_FILES_KEY] = compose.join_files(project.compose)
    if project.host_ports:
        env[HOST_PORTS_KEY] = join_ports(project.host_ports)
    if project.image:
        env[isolation.IMAGE_KEY] = project.image
    if project.fresh:
        env[fresh_paths.KEY] = fresh_paths.join(project.fresh)
    return env


_OS_NAMES = {"Darwin": "macOS"}


def client_os() -> str:
    """The dev machine's system as people name it, for the dashboard: macOS, Linux, Windows."""
    system = platform.system() or "unknown"
    return _OS_NAMES.get(system, system)


def submit_body(project: ProjectConfig, job: str, argv: list[str], snap: Snapshot,
                detach: bool = False, reuse: bool = False, take: tuple[str, ...] = (),
                where: dict[str, Any] | None = None, fewer_tests: str | None = None,
                from_stage: str | None = None, group: str | None = None,
                folder: str | None = None, scope: str | None = None,
                narrows: str | None = None, changed: list[str] | None = None) -> dict:
    me = dev_machine.said()
    return {
        "project": project.project,
        "job": job,
        "argv": argv,
        "idempotency_key": new_id("sub"),
        "fingerprint": snap.fingerprint,
        "base_commit": snap.base_commit,
        **({"tree": snap.tree, "left_out": snap.left_out} if snap.tree else {}),  # git_tree.py
        **({"commit": snap.commit} if snap.commit else {}),
        "branch": snap.branch,
        **({"branches": list(snap.branches)} if snap.branches else {}),  # for the node's cleanup
        "client": me["client"],
        "client_os": client_os(),
        "client_version": me["version"],
        "skill": me["skill"],
        "client_install": me["install"],
        "client_icon": me["icon"],
        "setup": project.setup,
        "install": project.install,
        **({"download": project.download} if project.download else {}),  # while it waits in line
        "toolchain": dict(project.toolchain),
        "env": job_env(project),
        "env_order": list(project.env),  # JSON objects are sorted on the wire
        "needs": list(project.all_needs),
        **({"os": project.system} if project.system else {}),  # the coordinator adds the need
        "timeout_min": project.timeout_min,
        **({"stuck_after_min": project.stuck_after_min} if project.stuck_after_min else {}),
        **({"size": project.size} if project.size else {}),  # common/job_size.py
        "tests": {"mode": project.tests, "base": snap.default_branch or None,
                  **({"fewer": fewer_tests} if fewer_tests else {})},  # coordinator/test_proof.py
        **({"detached": True} if detach else {}),
        **({"reuse": True} if reuse else {}),
        **({"take": list(take)} if take else {}),
        **({"keep": list(project.keep)} if project.keep else {}),  # common/keep_files.py
        **(where or {}),  # the node picked for it (client/node_where.py)
        **({"from_stage": from_stage} if from_stage else {}),  # coordinator/rerun.py
        **({"group": group} if group else {}),  # a shard (client/shards.py)
        **({"folder": folder} if folder else {}),
        **({"scope": scope} if scope else {}),  # a related run (common/related_jobs.py)
        **({"narrows": narrows} if scope and narrows else {}),  # the full job it stands in for
        **({"changed": changed} if changed is not None else {}),  # coordinator/same_work.py
    }
