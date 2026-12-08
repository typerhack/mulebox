"""What an isolated compose job's model may not read: anything of the node outside the job.

compose_policy.py guards against a CI file written for a throwaway runner, so it lets a
service mount an existing host path read-only, and reads secrets and configs where they lie.
An isolated job (docs/design.md, Isolation per job), and every job sent from away, is kept from
the node's home, keys and other projects, so its compose files may not reach them either,
read-only included: a service could otherwise mount `~/.ssh` and its job read it. For such a
job every host path the model names must be inside the checkout or one of the job's package
caches:

- bind mounts, read-only too, except a few files of the system that tell the time;
- `secrets:` and `configs:` read from a file;
- `env_file:`, which Compose reads into the service's environment on the node;
- a build's context, Dockerfile and extra contexts (`additional_contexts`), whose files go into
  the image; a context that is not a folder (a git URL, an image, another service) reads
  nothing of the node and is left to the build.

Paths are compared after links are followed, as Docker follows them, so a link in the project
that leads out counts as out. Pure checks on a resolved model; nothing changes.
"""

from __future__ import annotations

import os
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from mulebox.common.compose import ComposeError
from mulebox.common.mounts import is_within

Model = dict[str, Any]
# Read-only files a service may take from the node: the time zone, which says nothing.
SYSTEM_FILES = ("/etc/localtime", "/etc/timezone")
_NOT_A_FOLDER = ("git@", "docker-image:", "service:", "oci-layout:", "target:")


def _not_a_folder(value: str) -> bool:
    """A context that names no folder of the node: a URL, an image, another service."""
    return "://" in value or value.startswith(_NOT_A_FOLDER)


def _real(path: str) -> Path:
    return Path(os.path.realpath(path))


def _ours(path: str, roots: Sequence[Path]) -> bool:
    real = _real(path)
    return any(is_within(real, Path(os.path.realpath(root))) for root in roots)


def _system_file(volume: Model) -> bool:
    source = volume.get("source") or ""
    if source not in SYSTEM_FILES or not volume.get("read_only"):
        return False
    real = _real(source)
    return real == Path(source) or "zoneinfo" in real.parts  # a link into the zone files


def _env_files(spec: Model) -> Iterable[str]:
    given = spec.get("env_file") or []
    for entry in [given] if isinstance(given, (str, dict)) else given:
        path = entry.get("path") if isinstance(entry, dict) else entry
        if isinstance(path, str) and path:
            yield path


def _build_paths(build: Any) -> Iterable[tuple[str, str]]:
    """(what, path) of every folder or file of the node a build reads."""
    if not isinstance(build, dict):
        return
    context = build.get("context")
    folder = isinstance(context, str) and not _not_a_folder(context)
    if folder:
        yield "build context", context
    dockerfile = build.get("dockerfile")
    if isinstance(dockerfile, str) and dockerfile and (folder or os.path.isabs(dockerfile)):
        yield "Dockerfile", os.path.join(context if folder else "/", dockerfile)
    extra = build.get("additional_contexts") or {}
    pairs = extra.items() if isinstance(extra, dict) else (
        str(item).split("=", 1) for item in extra if "=" in str(item))
    for name, value in pairs:
        if isinstance(value, str) and not _not_a_folder(value):
            yield f"build context {name}", value


def _service_problem(spec: Model, roots: Sequence[Path]) -> str | None:
    for volume in spec.get("volumes") or []:
        if volume.get("type") == "bind" and not _system_file(volume) and not _ours(
                volume.get("source") or "", roots):
            return f"mounts {volume.get('source')}, outside the project"
    for path in _env_files(spec):
        if not _ours(path, roots):
            return f"reads env_file {path}, outside the project"
    for what, path in _build_paths(spec.get("build")):
        if not _ours(path, roots):
            return f"has a {what} at {path}, outside the project"
    return None


def check(model: Model, checkout: Path, shared: Sequence[Path] = ()) -> None:
    """ComposeError naming the first path of the node outside the job that `model` reads."""
    roots = (checkout, *shared)
    for name, spec in (model.get("services") or {}).items():
        problem = _service_problem(spec or {}, roots)
        if problem:
            raise ComposeError(f"service {name} {problem}, which an isolated job may not "
                               "read; keep it inside the project")
    for section in ("secrets", "configs"):
        for key, spec in (model.get(section) or {}).items():
            path = (spec or {}).get("file")
            if path and not _ours(path, roots):
                raise ComposeError(f"{section} {key} reads {path}, outside the project, which "
                                   "an isolated job may not read; keep it inside the project")
