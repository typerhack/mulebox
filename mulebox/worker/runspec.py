"""From a claimed job to what the executor runs: command, environment, what to tell the log.

The capabilities a job asks for can change its environment. `compose:` adds its project
(compose_job.py). `needs: [playwright]` points Playwright at one browser folder in the
cache root, so browsers are downloaded once per machine, not once per job, and stay inside
mulebox's roots. What a browser needs from the system cannot be installed from here: it
takes root, so a person does it once, and then adds `playwright` to `capabilities`. A
`cache-*` need gives the job that project's package cache (caches.py).
"""

from __future__ import annotations

import dataclasses
import os
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from mulebox.common import compose, config_jobs, env_rules, fresh_paths, isolation
from mulebox.common.safepath import ensure_dir
from mulebox.common.slices_feature import slice_name
from mulebox.common.config import XCODE
from mulebox.common.log import get_logger
from mulebox.worker import (caches, compose_job, image_use, isolated, jobspec, pull_sources,
                            simulator, steps, toolchain_go, toolchain_uv, xcode)
from mulebox.worker.docker import Docker
from mulebox.worker.executor import ExecutorError, RunSpec, unit_name
from mulebox.worker.paths import NodePaths
from mulebox.worker.ports import PortPool

LOG = get_logger("worker.runspec")

PLAYWRIGHT_CAPABILITY = "playwright"
PLAYWRIGHT_SETTINGS = {
    # An install removes every browser whose project folder is gone, and a job's checkout always
    # is, so without this each job deleted what the jobs before it had downloaded.
    "PLAYWRIGHT_SKIP_BROWSER_GC": "1",
    # Its default is 30 s of silence, then a new attempt from zero; a slow link stalls longer.
    "PLAYWRIGHT_DOWNLOAD_CONNECTION_TIMEOUT": "120000",
}
PNPM_NO_CHECK = ("pnpm_config_verify_deps_before_run", "npm_config_verify_deps_before_run")
COORDINATOR_LIMITS = "coordinator"  # `limits` in claim_ok, coordinator/attendance.py


@dataclass(frozen=True)
class Machine:
    """What of this worker a job's preparation uses."""
    name: str
    paths: NodePaths
    docker: Docker | None
    ports: PortPool
    job_env: Mapping[str, str] = field(default_factory=dict)
    job_path: Sequence[str] = ()  # node.toml's, before the service's PATH (config_node.py)
    search_path: str | None = None  # the whole of it, as tool_path.py finds it; None: not read


def following(machine: Machine, job_path: Sequence[str], search_path: str | None = None) -> Machine:
    """`machine` with node.toml's `job_path` as it now is (a hand edit applies from the next job),
    and the PATH tool_path.py found with it."""
    if tuple(machine.job_path) == tuple(job_path) and machine.search_path == search_path:
        return machine
    return dataclasses.replace(machine, job_path=tuple(job_path), search_path=search_path)


def base_path(machine: Machine) -> str | None:
    """The `PATH` a job starts from before its toolchains: tool_path.py's when read, else the
    machine's `job_path`, then the service's own; None, the service's alone, for neither."""
    if machine.search_path:
        return machine.search_path
    if not machine.job_path:
        return None
    return os.pathsep.join([*machine.job_path, os.environ.get("PATH", os.defpath)])


def _capability_env(machine: Machine, needs: Sequence[str]) -> dict[str, str]:
    if PLAYWRIGHT_CAPABILITY not in needs:
        return {}
    browsers = ensure_dir(machine.paths.browsers_dir(), machine.paths.roots)
    return {"PLAYWRIGHT_BROWSERS_PATH": str(browsers), **PLAYWRIGHT_SETTINGS}


def tool_env(machine: Machine, claim: dict[str, Any], cached: caches.JobCaches,
             scratch: Path | None) -> dict[str, str]:
    """What the job's capabilities, caches and toolchains set, for it and its download ahead."""
    chain = claim.get("toolchain") or {}
    return {**_capability_env(machine, claim.get("needs") or ()), **cached.env,
            **xcode.env_for(chain), **xcode.derived_data_env(scratch),
            **toolchain_go.env_for(chain), **toolchain_uv.env_for(machine.paths, chain)}


def _pnpm_settled(claim: dict[str, Any]) -> dict[str, str]:
    """pnpm can check a project's packages before each `pnpm run` and start a long, silent install.
    Once this job's `install` or `setup` has settled them there is nothing left to check."""
    if not claim.get("deps_settled"):
        return {}
    if "pnpm" not in (claim.get("toolchain") or {}) and "cache-pnpm" not in (claim.get("needs") or ()):
        return {}
    return dict.fromkeys(PNPM_NO_CHECK, "false")


def check_names(values: Mapping[str, str], for_compose: bool) -> None:
    for name in values:
        problem = env_rules.problem(name, for_compose)
        if problem:
            raise jobspec.JobSpecError(f"env {name} {problem}")


def _host_ports(machine: Machine, job_id: str, names: str | None) -> dict[str, str]:
    """Free ports for processes of the job itself; held for it until it is cleaned up. The
    worker checks the names again: it cannot know which client sent the job."""
    wanted = config_jobs.split_ports(names or "")
    for name in wanted:
        problem = config_jobs.port_problem(name)
        if problem:
            raise jobspec.JobSpecError(f"port {name} {problem}")
    taken = machine.ports.take(job_id, {config_jobs.port_variable(n): "tcp" for n in wanted})
    return {name: str(port) for name, port in taken.items()}


def _runtime_limit(claim: dict[str, Any]) -> float | None:
    """No limit when the coordinator runs the job's time limits; an older one does not, so
    `timeout_min` stays a hard limit there and no job can run forever."""
    if claim.get("limits") == COORDINATOR_LIMITS:
        return None
    return jobspec.timeout_seconds(claim["timeout_min"])


def _simulator(job_id: str, claim: dict[str, Any]) -> tuple[str, ...]:
    """The lines that make the job's own simulator, if it asks for one (simulator.py), from
    the runtimes its Xcode can use: the pinned one (its `DEVELOPER_DIR` is the job's), else
    the newest."""
    if not simulator.wanted(claim):
        return ()
    pinned = (claim.get("toolchain") or {}).get(XCODE)
    return simulator.for_job(claim, xcode.runtimes(pinned), job_id,
                             None if pinned else xcode.newest_developer_dir())


def build(machine: Machine, job_id: str, claim: dict[str, Any], src: Path, log_path: Path,
          bins: Sequence[Path], marker: str = "", scratch: Path | None = None,
          kept_env: Mapping[str, str] | None = None,
          slot: str | None = None) -> tuple[RunSpec, tuple[str, ...]]:
    """(the run spec, notes for the job's log). `marker`: of the job's StepTracker; `scratch`:
    the job's own folder, for what must not land in the project's; `kept_env`: a rerun's, whose
    containers are up already (rerun.py), so its script starts none; `slot`: the job's slot
    under mulebox.slice (slice_exec.py), where its containers go too."""
    values = jobspec.in_file_order(claim.get("env") or {}, claim.get("env_order") or ())
    files = values.pop(compose.COMPOSE_FILES_KEY, None)
    names = values.pop(config_jobs.HOST_PORTS_KEY, None)
    image = values.pop(isolation.IMAGE_KEY, None)
    values.pop(fresh_paths.KEY, None)  # used before the job's files went in (agent_skip.py)
    check_names(values, files is not None)
    needs = claim.get("needs") or ()
    cached = caches.for_job(machine.paths, claim["project"], needs)
    own = _host_ports(machine, job_id, names)
    settled = _pnpm_settled(claim)
    base = {**tool_env(machine, claim, cached, scratch), **own, **settled}

    def environment(extra: dict[str, str]) -> dict[str, str]:
        return jobspec.build_env(job_id, bins, base_path(machine), project_env=values,
                                 extra={**base, **extra}, machine_env=machine.job_env)

    walled = isolation.WALLED in needs  # sent from away: isolated whatever else it says
    isolate = walled or isolation.CAPABILITY in needs
    sources, dropped = pull_sources.for_job(claim, walled)
    first: tuple[str, ...] = ()
    extra: dict[str, str] = {}
    notes: tuple[str, ...] = ()
    ready = None
    if files is not None and kept_env is not None:
        extra = dict(kept_env)
    elif files is not None:
        if machine.docker is None:
            raise ExecutorError("this worker has no Docker to run a compose: project")
        ready = compose_job.prepare(machine.docker, machine.ports, job_id, machine.name, files,
                                    src, values, environment, cached.folders,
                                    (*machine.job_env, *settled), scratch, isolate,
                                    isolated.name(job_id) if walled else None,
                                    slice_name(slot) if slot else None, sources)
        first, extra, notes = ready.script, ready.extra_env, ready.notes
        try:
            image_use.noted(machine.paths, ready.images, time.time())  # for the storage cleanup
        except Exception as exc:  # noqa: BLE001 - a note must never fail the job
            LOG.warning("could not note the job's images: %s", exc)
    marker = marker or steps.new_marker()
    access = (_access(machine, job_id, ready, extra) if isolate and ready is not None
              else None)
    # an isolated job's compose lines run on the node, before its container (isolated.py)
    inner = isolated.inner_lines(access) if isolate else (*_simulator(job_id, claim), *first)
    spec = RunSpec(name=unit_name(job_id),
                   argv=jobspec.build_argv(claim.get("setup"), claim["argv"], inner,
                                           marker, claim.get("install"),
                                           None if claim.get("downloaded") else claim.get("download")),
                   cwd=src, env=environment(extra), log_path=log_path,
                   timeout_s=_runtime_limit(claim), slot=slot)
    if isolate:
        spec, notes = _isolate(machine, job_id, claim, spec, image, bins, cached.folders, notes,
                               first, marker, access, walled, sources)
    ports = (f"port {port} is ${name}" for name, port in own.items())
    return spec, (*cached.notes, *ports, *dropped, *notes)


def _access(machine: Machine, job_id: str, ready: compose_job.ComposeJob,
            extra: dict[str, str]) -> isolated.ComposeAccess:
    return isolated.ComposeAccess(ready.project, Path(extra["COMPOSE_FILE"]),
                                  isolated.door_socket(machine.paths, job_id), ready.forwards,
                                  ready.services)


def _isolate(machine: Machine, job_id: str, claim: dict[str, Any], spec: RunSpec,
             image: str | None, bins: Sequence[Path], cache_folders: Sequence[Path],
             notes: tuple[str, ...], host_lines: Sequence[str], marker: str,
             access: isolated.ComposeAccess | None,
             walled: bool = False,
             sources: Sequence[str] | None = None) -> tuple[RunSpec, tuple[str, ...]]:
    """The job in its own container (isolated.py); its toolchains and browsers read-only."""
    if machine.docker is None:
        raise ExecutorError("this worker has no Docker to run an isolated job")
    if image is not None and (problem := isolation.image_problem(image)):
        raise jobspec.JobSpecError(f"image {problem}")
    repo = machine.paths.project_home(claim["project"]) / "repo.git"
    read_only = [machine.paths.toolchains_dir()]
    if PLAYWRIGHT_CAPABILITY in (claim.get("needs") or ()):
        read_only.append(machine.paths.browsers_dir())
    wrapped = isolated.wrap(spec, job_id, machine.name, image=image, bins=bins,
                            read_write=cache_folders, read_only=[repo, *read_only],
                            host_lines=host_lines, marker=marker, access=access, walled=walled,
                            sources=sources)
    return wrapped, (isolated.note(image, bool(cache_folders), access is not None, walled),
                     *notes)
