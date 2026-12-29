"""The plan's steps for the relay in Docker (docker.py), in place of the system user, the state
folder and the program: the image pulled by its digest, its local name for the sudo rule, and
the homes' volume. Root alone may ask Docker on most VPSes, so plan without root cannot see what
is there: these steps are marked `maybe`, done only when root finds them needed, and left out of
the plan's digest like the files only root reads. Uninstall's own: the container, if one was
left, and the image; the volume only with `--purge`, as it holds the homes."""

from __future__ import annotations

from mulebox.relay import docker
from mulebox.relay.plan import Plan, Step
from mulebox.relay.system import System

UNSEEN = "Docker answers root only: install does this only if it is needed"


def refusals(plan: Plan, system: System, found: dict, wanted: bool) -> str | None:
    """Docker's path, refusing what cannot be: no Docker, Docker not running (as root), or a
    switch between the program and Docker over an install (uninstall first)."""
    record = found.get("installed") or {}
    if record and bool(record.get("docker")) != wanted:
        now, asked = ("Docker", "a program") if record.get("docker") else ("a program", "Docker")
        plan.refuse("relay.conflict", f"the relay is installed here as {now}, not {asked}",
                    "`sudo mulebox relay uninstall` first (its homes go with it: add them again "
                    "with `mulebox relay home add`), then install")
    if not wanted:
        return None
    found_path = docker.path(system)
    if found_path is None:
        plan.refuse("relay.docker", "Docker is not installed on this VPS", docker.FIX)
        return None
    if not docker.answers(system, found_path):
        if system.is_root():
            plan.refuse("relay.docker", "Docker is installed but does not answer: not running",
                        docker.FIX)
        else:
            plan.warnings.append(UNSEEN.replace(": install", "; install pulls the image and "
                                                "makes the volume, each"))
    return found_path


def install_steps(plan: Plan, system: System, path: str, image: str) -> None:
    here = docker.image_id(system, path, image)
    if here is None and not docker.PINNED.fullmatch(image):
        plan.refuse("relay.docker", f"the image {image} is not on this VPS",
                    "build it here first, or leave out `--image` for the release's own")
        return
    missing = here in (None, docker.UNKNOWN)
    if missing:
        plan.steps.append(Step("command", argv=(path, "pull", image),
                               undo=(path, "image", "rm", image), maybe=True,
                               why="the relay's image, exactly the one its digest names"
                               if here is None else UNSEEN))
    local = docker.image_id(system, path, docker.LOCAL)
    if missing or local != here:
        undo = (path, "tag", local, docker.LOCAL) if local not in (None, docker.UNKNOWN) \
            else (path, "image", "rm", docker.LOCAL)
        plan.steps.append(Step("command", argv=(path, "tag", image, docker.LOCAL), undo=undo,
                               maybe=True, why="its local name, for the sudo rule of "
                               "`mulebox away`"))
    volume = docker.has_volume(system, path)
    if volume is not True:
        plan.steps.append(Step("command", argv=(path, "volume", "create", docker.VOLUME),
                               undo=(path, "volume", "rm", docker.VOLUME), maybe=True,
                               why="the homes, kept across upgrades" if volume is False
                               else UNSEEN))


def replaced(plan: Plan, found: dict, path: str, image: str) -> None:
    """The image of an earlier install, removed once the new one is in place."""
    before = (found.get("installed") or {}).get("image")
    if before and before != image:
        plan.steps.append(Step("later", argv=(path, "image", "rm", before),
                               why="the image of the relay before"))


def uninstall_steps(plan: Plan, system: System, record: dict, purge: bool) -> None:
    path = record.get("docker_path") or docker.path(system) or docker.DOCKERS[0]
    left = system.run([path, "container", "inspect", docker.CONTAINER], changes=False)
    if left.code == 0:
        plan.steps.append(Step("command", argv=(path, "rm", "--force", docker.CONTAINER),
                               why="a container of it Docker kept"))
    images = tuple(x for x in (docker.LOCAL, record.get("image")) if x)
    plan.steps.append(Step("later", argv=(path, "image", "rm", *images)))
    if purge:
        plan.steps.append(Step("later", argv=(path, "volume", "rm", docker.VOLUME),
                               why="the homes, and the decoy beside them"))
