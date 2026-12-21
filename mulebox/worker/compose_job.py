"""Getting a job's compose project ready: the file it runs, its env, its first script lines.

The worker asks `docker compose config` for the merged model of the project's files, once
to learn which ports it publishes and once more with those ports in the environment, so a
compose file or `env:` value may use `${MULEBOX_PORT_...}`. The result is rewritten
(compose_file.py) and written next to the checkout, and the job gets only that file through
`COMPOSE_FILE`, with `COMPOSE_PROJECT_NAME`. So `docker compose exec -T api ...` in a job
command needs no flags, from any folder, and cannot reach another project.

Starting the containers is the first thing the job's script does, not a step of the worker,
in two parts, so that time spent on images can be told from time spent on services: `up
--no-start` pulls, builds and creates, on any Compose v2, and `up --wait` starts them.
It therefore runs inside the job's unit: a cancel stops it, and its output goes into the job's log and through redaction like any other output. If the
job fails, the end of the containers' logs goes there too, since they are gone a moment
later. Containers do not run in the unit, so stopping it does not stop them; the worker's
teardown does that on every outcome (cleaner.py), so a job that was stopped still leaves
nothing behind.
"""

from __future__ import annotations

import json
import os
import shlex
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mulebox.common import compose
from mulebox.common.compose import ComposeError
from mulebox.common.status import CONTAINER_LOGS_NOTE, IMAGES, SERVICES
from mulebox.worker import (builder_probe, compose_file, compose_walled, dockerfile_from,
                            image_pull, image_use, walled, walled_build)
from mulebox.worker.compose_file import Port
from mulebox.worker.docker import Docker, DockerError
from mulebox.worker.jobspec import port_references
from mulebox.worker.ports import PortPool
from mulebox.worker.reclaim import HELPER_IMAGE
from mulebox.worker.steps import END, SHELL_NAME

GENERATED_FILE = "compose.mulebox.yml"  # in the job's folder, not in the project's checkout
BUILDS_FOLDER = "walled-build"  # beside it: a walled job's context tars and images (walled_build.py)
LOG_LINES = 50
CONFIG_TIMEOUT_S = 30.0  # this runs in the worker's loop: twice this stays inside a lease

EnvBuilder = Callable[[Mapping[str, str]], dict[str, str]]


@dataclass(frozen=True)
class ComposeJob:
    extra_env: dict[str, str]  # goes into the job's environment
    script: tuple[str, ...]  # runs first in the job's script
    notes: tuple[str, ...]  # told to the job's log
    project: str = ""  # its Compose project name (common/compose.py)
    forwards: tuple[tuple[int, str, int], ...] = ()  # (node port, service, its port), TCP only
    images: tuple[str, ...] = ()  # the images its services pull (image_use.py)
    services: tuple[str, ...] = ()  # its services' names


# What `compose config` keeps of the worker's own environment for an isolated job: what the
# Docker CLI needs, so `${VAR}` in a project's file cannot read the rest of it.
_CLEAN = ("PATH", "HOME", "LANG", "XDG_RUNTIME_DIR", "DOCKER_HOST", "DOCKER_CONFIG",
          "DOCKER_CONTEXT")


def _config(docker: Docker, env: Mapping[str, str], src: Path,
            strict: bool = False) -> dict[str, Any]:
    base = ({name: os.environ[name] for name in _CLEAN if name in os.environ} if strict
            else dict(os.environ))
    text = docker.run("compose", "config", "--format", "json", env={**base, **env},
                      cwd=src, timeout_s=CONFIG_TIMEOUT_S)
    try:
        model = json.loads(text)
    except ValueError as exc:
        raise ComposeError(f"docker compose config did not print JSON: {exc}") from exc
    if not isinstance(model, dict):
        raise ComposeError("docker compose config did not print a project")
    return model


def script_lines(walled_lines: tuple[str, ...] = (),
                 pulls: Sequence[str] = (), builds: Sequence[str] = ()) -> tuple[str, ...]:
    """Lines at the start of the job's script; `set -e` is already on. `walled_lines`: a
    walled job's, which join mulebox's proxy to its networks before the services start.
    `pulls`: its images pulled down its list of sources (image_pull.py), before Compose.
    `builds`: a walled job's builds in its own builder (walled_build.py), before Compose."""
    helper = shlex.quote(HELPER_IMAGE)
    return (
        f"{SHELL_NAME} {IMAGES}",
        f"docker image inspect {helper} >/dev/null 2>&1 || docker pull --quiet {helper}",
        *pulls,
        *builds,
        "mulebox_containers() {",
        '  code=$?; trap - EXIT',
        '  if [ "$code" -ne 0 ]; then',
        f"    {SHELL_NAME} {END}",
        f"    echo {shlex.quote(CONTAINER_LOGS_NOTE)}",
        "    docker compose ps --all || true",
        f"    docker compose logs --no-color --tail={LOG_LINES} || true",
        "  fi",
        '  exit "$code"',
        "}",
        "trap mulebox_containers EXIT",
        "docker compose up --no-start",
        *walled_lines,
        f"{SHELL_NAME} {SERVICES}",
        "docker compose up --detach --wait",
    )


def _port_notes(ports: Sequence[Port], assigned: Mapping[str, int]) -> list[str]:
    return [f"service {port.service} port {port.target}/{port.protocol} is on "
            f"{compose_file.LOOPBACK}:{assigned[port.variable]} (${port.variable})"
            for port in ports]


def prepare(docker: Docker, pool: PortPool, job_id: str, worker: str, files: str, src: Path,
            project_env: Mapping[str, str], build_env: EnvBuilder,
            shared: Sequence[Path] = (), machine_names: Collection[str] = (),
            scratch: Path | None = None, strict: bool = False,
            walled_net: str | None = None, parent: str | None = None,
            sources: Sequence[str] | None = None) -> ComposeJob:
    """Write the job's compose file; `build_env(extra)` makes the job's environment. `shared`:
    the job's package cache folders, which its services may mount. `machine_names`: the names
    in the machine's `job_env`, which go to services with the value this job has for them.
    `scratch`: the job's own folder, for the generated file; default: beside `src`. `strict`: an
    isolated job's, whose files read nothing of the node outside it (compose_strict.py).
    `walled_net`: a job sent from away, the network of its own whose proxy its services use
    (compose_walled.py, walled.py). `parent`: the job slot's slice, its services' place.
    `sources`: where its images are pulled from, in order (common/image_sources.py)."""
    project = compose.project_name(job_id)
    names = compose.split_files(files)
    generated = (scratch or src.parent) / GENERATED_FILE
    if ":" in str(generated):
        raise ComposeError(f"{generated} contains ':', which COMPOSE_FILE cannot hold")
    fixed = {"COMPOSE_PROJECT_NAME": project, "COMPOSE_FILE": compose.join_files(names),
             "UID": str(os.getuid()), "GID": str(os.getgid())}
    unknown = dict.fromkeys(port_references(project_env), "0")
    try:
        first = _config(docker, build_env({**fixed, **unknown}), src, strict)
        ports = compose_file.published_ports(first)
        assigned = pool.take(job_id, {port.variable: port.protocol for port in ports})
        port_env = {name: str(port) for name, port in assigned.items()}
        env = build_env({**fixed, **port_env})
        final = _config(docker, env, src, strict)
        machine_env = {name: env[name] for name in machine_names}
        labels = {compose.LABEL_JOB: job_id, compose.LABEL_WORKER: worker}
        checkout = Path(os.path.realpath(src))
        model, notes = compose_file.rewrite(final, job_id, labels, assigned, checkout, shared,
                                            machine_env, strict, walled_net is not None,
                                            parent, builder_probe.works())
        builds = walled_build.take(model, checkout) if walled_net is not None else []
        if walled_net is not None:
            compose_walled.check_registries(model)
    except DockerError as exc:
        raise ComposeError(f"the compose files cannot be used: {exc}") from exc
    folder = generated.parent / BUILDS_FOLDER
    notes = [*notes, *walled_build.prepare(builds, checkout, folder, sources)] if builds else notes
    build_lines = walled_build.lines(builds, walled_net or "", [f"{k}={v}" for k, v in
                                     labels.items()], folder, parent) if builds else []
    images = [image for image in image_use.images_of(model)
              if image not in {build.tag for build in builds}]
    pulls = image_pull.lines([*images, *dockerfile_from.build_images(model, checkout)], sources)
    generated.write_text(json.dumps(model, indent=1), encoding="utf-8")
    src.chmod(0o755)  # a container's user is rarely the worker's user
    return ComposeJob(extra_env={**fixed, **port_env, "COMPOSE_FILE": str(generated)},
                      script=script_lines(() if walled_net is None else tuple(walled.compose_lines(
                          f"label={compose.LABEL_COMPOSE_PROJECT}={project}", walled_net)),
                          pulls, build_lines),
                      notes=(*_port_notes(ports, assigned), *notes), project=project,
                      forwards=tuple((assigned[port.variable], port.service, port.target)
                                     for port in ports if port.protocol == "tcp"),
                      images=tuple(images),
                      services=tuple(model.get("services") or {}))
