"""The confined container an isolated runner's job runs in (place.py).

What it gets, and only that:
- the place's `hooks` read-only, its `io` and `_diag` folders, and a tool cache volume of its
  own (`/opt/hostedtoolcache`, where setup-python and setup-node keep what they download), so
  a job does not fetch its toolchains again, with npm's and pip's download caches inside it
  (`npm_config_cache`, `PIP_CACHE_DIR`), so a job installs from the node, not from GitHub's
  cache storage over a slow link (roadmap M23.11); it is written only by jobs the guard let in;
- no Docker socket, no capability (`--cap-drop ALL`), `no-new-privileges` (so the image's
  sudo does nothing), the runner image's own user;
- the node's copy of its repository, read-only, when there is one (`extra`, mirror_mount.py);
- its own network, `mulebox-isolated`, which reaches the internet; the node's dashboard is
  closed to it by the firewall mulebox's LAN mode sets (docs/install.md);
- limits on memory (three quarters of the node's) and processes, and half the CPU weight of
  the node's own processes, as a mulebox job has; on a node with slices, a slot of the round's
  own instead (`--cgroup-parent`), whose level is its boost (M16.14 step 5).

The runner's configuration comes on stdin, so neither `ps` nor `docker inspect` shows it.
`--sig-proxy=false`: the stop signal the worker's `docker` client gets when the worker stops is
not passed on, so the container outlives the worker (place_handover.py); Docker removes it when
it ends.
Containers carry the label `mulebox.place=<name>`, by which any a crash left are removed.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from mulebox.common import confined
from mulebox.common.confined import CPU_SHARES, PIDS, memory_limit_mb  # noqa: F401
from mulebox.common.errors import MuleboxError
from mulebox.runners.place_hook import HOOKS_MOUNT, IO_MOUNT
from mulebox.runners.place_image import PACKAGES, TOOL_CACHE
from mulebox.worker.docker import Docker, DockerError

ANSWER_S = 10.0  # for a question asked again anyway; a stuck Docker must not hold the worker's stop
NETWORK = "mulebox-isolated"
LABEL = "mulebox.place"
DIAG = "/home/runner/_diag"
ENTRY = 'read -r cfg; exec ./run.sh --jitconfig "$cfg"'


class PlaceError(MuleboxError):
    """An isolated runner cannot run its next job."""

    error_code = "runner.place"  # common/error_codes.py


def tool_volume(place: str) -> str:
    return f"mulebox-tools-{place}"


def run_argv(container: str, place: str, image: str, *, hooks_dir: Path, io_dir: Path,
             diag_dir: Path, memory_mb: int | None = None,
             extra: Sequence[str] = (), parent: str | None = None) -> list[str]:
    """`parent`: the round's slot's slice (M16.14 step 5), in place of the CPU weight."""
    return [
        "docker", "run", "--interactive", "--rm", "--sig-proxy=false", "--name", container,
        "--label", f"{LABEL}={place}",
        *confined.run_args(memory_mb, parent), "--network", NETWORK,
        "--volume", f"{hooks_dir}:{HOOKS_MOUNT}:ro",
        "--volume", f"{io_dir}:{IO_MOUNT}",
        "--volume", f"{diag_dir}:{DIAG}",
        "--volume", f"{tool_volume(place)}:{TOOL_CACHE}",
        "--env", f"ACTIONS_RUNNER_HOOK_JOB_STARTED={HOOKS_MOUNT}/started.sh",
        "--env", f"RUNNER_TOOL_CACHE={TOOL_CACHE}",
        "--env", f"AGENT_TOOLSDIRECTORY={TOOL_CACHE}",
        "--env", f"npm_config_cache={PACKAGES}/npm",
        "--env", f"PIP_CACHE_DIR={PACKAGES}/pip", *extra,
        "--entrypoint", "sh", image, "-c", ENTRY,
    ]


def ensure_network(docker: Docker) -> None:
    try:
        docker.run("network", "inspect", NETWORK)
    except DockerError:
        docker.run("network", "create", "--label", f"{LABEL}=network", NETWORK)


def remove(docker: Docker, container: str) -> None:
    try:
        docker.run("rm", "--force", container)
    except DockerError:
        pass  # gone already


def remove_left(docker: Docker, place: str) -> list[str]:
    """Remove every container of this place: what a crash or a stop left running."""
    found = left(docker, place)
    for container in found:
        remove(docker, container)
    return found


def left(docker: Docker, place: str) -> list[str]:
    """The ids of this place's containers, running or not."""
    return docker.run("ps", "--all", "--quiet", "--filter", f"label={LABEL}={place}").split()


def known_running(docker: Docker, container: str) -> bool | None:
    """Whether it runs; None when Docker cannot say, which is never taken for stopped. `inspect` fails for one that is gone as for a Docker
    in trouble, so the list of all containers decides."""
    try:
        return docker.run("inspect", "--format", "{{.State.Running}}", container,
                          timeout_s=ANSWER_S).strip() == "true"
    except DockerError:
        pass
    try:
        names = docker.run("ps", "--all", "--format", "{{.Names}}", "--filter", f"name={container}",
                           timeout_s=ANSWER_S).split()
    except DockerError:
        return None
    return None if container in names else False
