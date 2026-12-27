"""What a waiting job downloads while it waits (docs/design.md, Downloads while a job waits in line;
agent_ahead.py runs it): its images, then the project's `download:` step, as one bash script.

Images: those its compose services pull and those its builds start from, read from the project's
own files as a job reads them, and only the ones the node lacks. Nothing is built or started. A
base image that cannot be pulled is left to the build, which knows more of it than this does.
"""

from __future__ import annotations

import json
import shlex
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mulebox.common import compose, config_jobs, fresh_paths, isolation
from mulebox.common.errors import MuleboxError
from mulebox.common.log import get_logger
from mulebox.worker import (caches, compose_job, dockerfile_from, image_pull, image_use, jobspec,
                            pull_sources, runspec)
from mulebox.worker.docker import DockerError
from mulebox.worker.executor import RunSpec, unit_name

LOG = get_logger("worker.ahead")
IMAGES_FILE = "images.mulebox.yml"  # in the job's own folder
SUFFIX = "-ahead"  # of the unit: `mulebox-job-<id>-ahead`, so a restart finds and stops it
CORES = 1.0


@dataclass(frozen=True)
class Images:
    services: tuple[tuple[str, str | None], ...] = ()  # (image, platform) the services pull
    bases: tuple[str, ...] = ()  # what its builds start from


def wanted(model: dict[str, Any], checkout: Path) -> Images:
    """What `docker compose up` would pull for this model; an image one of its builds makes is none."""
    services = [s for s in (model.get("services") or {}).values() if isinstance(s, dict)]
    built = {s.get("image") for s in services if "build" in s}
    pulled = {(s["image"], s.get("platform")) for s in services
              if "build" not in s and isinstance(s.get("image"), str) and s["image"]
              and s["image"] not in built and s.get("pull_policy") not in ("never", "build")}
    bases = [b for b in dockerfile_from.build_images(model, checkout)
             if b not in built and b not in {image for image, _ in pulled}]
    return Images(tuple(sorted(pulled, key=lambda one: (one[0], one[1] or ""))),
                  tuple(dict.fromkeys(bases)))


def image_lines(images: Images, folder: Path, sources: Sequence[str] | None) -> list[str]:
    """Bash lines that pull them; Compose's own pull, so the log shows how far each layer is."""
    if not images.services and not images.bases:
        return []
    named = [image for image, _ in images.services]
    lines = image_pull.lines([*named, *images.bases], sources)
    lines = [line + " || true" if line.startswith(f"{image_pull.FUNCTION} ") else line
             for line in lines]  # a mirror list that lacks it: Compose tries, and says why it cannot
    folder.mkdir(exist_ok=True)
    for index, (image, platform) in enumerate([*images.services, *((b, None) for b in images.bases)]):
        file = folder / f"{index}-{IMAGES_FILE}"
        file.write_text(json.dumps({"services": {"image": {
            "image": image.replace("$", "$$"), **({"platform": platform} if platform else {})}}}), encoding="utf-8")
        pull = f"docker compose --project-name mulebox-ahead --file {shlex.quote(str(file))} pull"
        lines.append(f"docker image inspect {shlex.quote(image)} >/dev/null 2>&1 || {pull}"
                     + (" || true" if index >= len(images.services) else ""))
    return lines


def missing(machine: runspec.Machine, images: Images) -> Images:
    """Those the node lacks; one it cannot tell of counts as missing, and is asked for again in the script."""
    def lacks(image: str) -> bool:
        try:
            machine.docker.run("image", "inspect", "--format", "{{.Id}}", image)
            return False
        except (MuleboxError, OSError):
            return True

    return Images(tuple(one for one in images.services if lacks(one[0])),
                  tuple(one for one in images.bases if lacks(one)))


def _images(machine: runspec.Machine, files: str, src: Path, env: dict[str, str]) -> Images:
    fixed = {"COMPOSE_PROJECT_NAME": "mulebox-ahead",
             "COMPOSE_FILE": compose.join_files(compose.split_files(files))}
    try:
        return wanted(compose_job.config(machine.docker, {**env, **fixed}, src), src)
    except (MuleboxError, DockerError, OSError) as exc:  # the job itself will say what is wrong
        LOG.info("no images read ahead: %s", exc)
        return Images()


def build(machine: runspec.Machine, job_id: str, claim: dict[str, Any], src: Path, scratch: Path,
          bins: Sequence[Path]) -> tuple[RunSpec, Images] | None:
    """The unit that downloads for the job, or None when it has nothing to download."""
    values = jobspec.in_file_order(claim.get("env") or {}, claim.get("env_order") or ())
    files = values.pop(compose.COMPOSE_FILES_KEY, None)
    names = config_jobs.split_ports(values.pop(config_jobs.HOST_PORTS_KEY, None) or "")
    for key in (isolation.IMAGE_KEY, fresh_paths.KEY):
        values.pop(key, None)
    runspec.check_names(values, files is not None)
    cached = caches.for_job(machine.paths, claim["project"], claim.get("needs") or ())
    # No port is this job's yet: it starts nothing that listens.
    ports = dict.fromkeys([*jobspec.port_references(values),
                           *(config_jobs.port_variable(n) for n in names)], "0")
    env = jobspec.build_env(job_id, bins, runspec.base_path(machine), project_env=values,
                            extra={**runspec.tool_env(machine, claim, cached, scratch), **ports},
                            machine_env=machine.job_env)
    images = (missing(machine, _images(machine, files, src, env))
              if files is not None and machine.docker is not None else Images())
    sources, _ = pull_sources.for_job(claim, False)
    lines = image_lines(images, scratch / "images", sources)
    step = claim.get("download")
    if step:
        lines += ["export COMPOSE_PROJECT_NAME=mulebox-ahead", f"bash -e -c {shlex.quote(step)}"]
    if not lines:
        return None
    script = "\n".join(["set -e", *lines]) + "\n"
    return RunSpec(name=unit_name(job_id) + SUFFIX, argv=("bash", "-c", script), cwd=src, env=env,
                   log_path=scratch / "out.log", cores=CORES), images


def came_from(log: Path) -> list[str]:
    """The download's own lines on where each image came from (image_pull.py)."""
    try:
        lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    return [line for line in lines if line.startswith("mulebox: image ") and " from " in line]


def note_images(machine: runspec.Machine, images: Images) -> None:
    """For the storage cleanup: a pulled image is a job's, not the owner's. Never fails."""
    try:
        image_use.noted(machine.paths, [*(image for image, _ in images.services), *images.bases],
                        time.time())
    except Exception as exc:  # noqa: BLE001
        LOG.warning("could not note the images downloaded ahead: %s", exc)
