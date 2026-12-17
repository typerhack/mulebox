"""The image an isolated runner's containers start from (design.md, Runners for public
repositories).

GitHub's own runner image, `ghcr.io/actions/actions-runner:<version>`, with what a workflow
needs before its first step: git (actions/checkout without it fetches a tarball, with no
history), curl, shellcheck and the archivers setup actions unpack with. `/opt/hostedtoolcache`
belongs to the runner's user, so the tool cache volume a place mounts there starts writable;
npm's and pip's caches live in it too (`PACKAGES`).
Built once on the node and tagged by the runner version and this recipe, so a job starts in
seconds; a new runner release or a changed recipe builds a new tag. Older tags stay as cache
until the owner removes them.

One build per tag in the worker at a time (roadmap M23.15): every place needs the same image, and
three places once built it three times at once over a slow line, each pulling the same base.
The others wait for the one build and then find its image. The base is pulled on its own, only
when it is not on the node, with a limit of hours, not the build's minutes: a new runner's base
brings a layer of a few hundred MB, which at 37 KB/s takes well over an hour; and the build then
runs without `--pull`, so a base already on the node (pulled earlier, or loaded by the owner
with `docker load`) is used even when the registry cannot be reached. Rounds wait for the new
image rather than run the runner before it: GitHub tells an older runner to update itself, and a
fresh container would download the new runner again for every job.
"""

from __future__ import annotations

import hashlib
import os
import threading
from pathlib import Path

from mulebox.common.ids import new_ulid
from mulebox.common.log import get_logger
from mulebox.common.safepath import ensure_dir, remove_tree
from mulebox.worker.docker import Docker, DockerError
from mulebox.worker.paths import NodePaths

BASE = "ghcr.io/actions/actions-runner"
NAME = "mulebox-runner"
BUILD_TIMEOUT_S = 1800.0  # the recipe's own steps, with the base already on the node
PULL_TIMEOUT_S = 6 * 3600.0  # the base, once per runner version, over the slowest line seen
LOG = get_logger("runners.place_image")
_GUARD = threading.Lock()
_BUILDS: dict[str, threading.Lock] = {}
TOOL_CACHE = "/opt/hostedtoolcache"
# npm's and pip's download caches, in the same volume so they last from job to job on the node
# and need no image change (roadmap M23.11); setup actions look only at their own tool folders.
PACKAGES = f"{TOOL_CACHE}/_packages"
DOCKERFILE = """FROM {base}:{version}
USER root
RUN apt-get update \\
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \\
      git curl ca-certificates shellcheck xz-utils unzip zstd \\
 && rm -rf /var/lib/apt/lists/* \\
 && mkdir -p {tools} && chown runner:runner {tools}
USER runner
"""


def recipe(version: str) -> str:
    return DOCKERFILE.format(base=BASE, version=version, tools=TOOL_CACHE)


def tag(version: str) -> str:
    digest = hashlib.sha256(recipe(version).encode()).hexdigest()[:12]
    return f"{NAME}:{version}-{digest}"


def newest_built(docker: Docker) -> str | None:
    """The newest runner version whose image of today's recipe is on the node, or None."""
    try:
        tags = docker.lines("image", "ls", NAME, "--format", "{{.Tag}}")
    except DockerError:
        return None
    built = [found.partition("-")[0] for found in tags if tag(found.partition("-")[0]) == f"{NAME}:{found}"]
    return max(built, key=lambda v: tuple(int(p) for p in v.split(".")), default=None)


def present(docker: Docker, image: str) -> bool:
    try:
        docker.run("image", "inspect", "--format", "{{.Id}}", image)
        return True
    except DockerError:
        return False


def _one_build(image: str) -> threading.Lock:
    with _GUARD:
        return _BUILDS.setdefault(image, threading.Lock())


def _base(docker: Docker, version: str) -> None:
    base = f"{BASE}:{version}"
    if present(docker, base):
        return
    LOG.info("pulling %s for the isolated runners' image (once per runner version)", base)
    docker.run("pull", base, timeout_s=PULL_TIMEOUT_S)


def ensure(docker: Docker, paths: NodePaths, version: str) -> str:
    """The image for this runner version, built when missing; its tag. A place that finds
    another place building it waits for that build (this module's note)."""
    image = tag(version)
    if present(docker, image):
        return image
    with _one_build(image):
        if present(docker, image):
            return image  # built by the place this one waited for
        _base(docker, version)
        _build(docker, paths, version, image)
    return image


def _build(docker: Docker, paths: NodePaths, version: str, image: str) -> None:
    work = ensure_dir(paths.staging / "tmp", paths.roots) / f"runner-image-{new_ulid()}"
    try:
        ensure_dir(work, paths.roots)
        dockerfile = Path(work) / "Dockerfile"
        fd = os.open(dockerfile, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(recipe(version))
        docker.run("build", "--tag", image, "--label", "mulebox.runner-image=1",
                   str(work), timeout_s=BUILD_TIMEOUT_S)
    finally:
        remove_tree(work, paths.roots)
