"""Which slot under `mulebox.slice` a GitHub runner's run is in, from the runner's folder alone, so a
worker restart loses nothing (design.md, A boost that reaches every part of a job, M16.14 step 5).

- A `jit` runner's or a `--once` round's run: a slot of its own, the ULID of the grant it serves
  (the row the coordinator gave the slot to), named in SLOT_FILE in the jit runner's folder, or in
  the runner's own folder for a round, where it counts only while the round's file names that
  grant (a file an older round left never binds the next).
- An isolated runner's round: a slot of the round's own, made before GitHub gives it a job, named
  in SLOT_FILE in the place's folder until the round ends.
- A listening runner: its permanent slice, `mulebox-runner\\x2d<name>.slice`, while its system unit
  runs there.

Each holder is written before its slot is opened, so the sweep, which reads them after listing
the service's units, never closes a slot being opened.
"""

from __future__ import annotations

from pathlib import Path

from mulebox.common import ids
from mulebox.common.safepath import remove_tree
from mulebox.runners import jit_files, layout
from mulebox.worker import cgroups
from mulebox.worker.paths import NodePaths

SLOT_FILE = ".mulebox-slot"


def write(paths: NodePaths, folder: Path, slot: str) -> None:
    layout.write_file(paths, folder / SLOT_FILE, slot + "\n")


def read(folder: Path) -> str | None:
    text = (jit_files.read_text(folder / SLOT_FILE) or "").strip()
    return text if ids.is_ulid(text) else None


def clear(paths: NodePaths, folder: Path) -> None:
    if (folder / SLOT_FILE).exists():
        remove_tree(folder / SLOT_FILE, paths.roots)


def round_slot(folder: Path) -> str | None:
    """The slot of the run in `folder`: a jit runner's or an isolated runner's round's, or a
    runner's `--once` round's while that round's file names its grant."""
    slot = read(folder)
    if slot is None:
        return None
    if (folder / jit_files.INFO).exists() or layout.read_meta(folder).get("isolated"):
        return slot
    grant = (jit_files.read(folder / jit_files.ONCE) or {}).get("grant")
    return slot if isinstance(grant, str) and ids.ulid_of(grant) == slot else None


def grant_slot(grant: str | None) -> str | None:
    """The slot a round serving `grant` takes."""
    return ids.ulid_of(grant) if isinstance(grant, str) else None


def held(paths: NodePaths) -> set[str]:
    """Every round's slot on this node, for the sweep."""
    if not paths.runners.is_dir():
        return set()
    return {slot for folder in paths.runners.iterdir()
            if folder.is_dir() and not folder.is_symlink() and (slot := round_slot(folder))}


def registered(paths: NodePaths) -> set[str]:
    """The runners whose permanent slice the sweep must keep."""
    return {folder.name for folder in layout.runner_folders(paths)}


def group_of(paths: NodePaths, runner: str, root: Path = cgroups.ROOT) -> Path | None:
    """The control group of a host runner's run when it is in a slot: its round's slice, or its
    permanent one; None when it is not (today's layout), and for an isolated runner, whose
    container is read on its own (runner_meter.PlaceGroups)."""
    folder = paths.runners / runner
    if layout.read_meta(folder).get("isolated"):
        return None
    slot = round_slot(folder) if folder.is_dir() else None
    if slot is not None:
        group = cgroups.slot_group(slot, root)
        return group if group.is_dir() else None
    group = cgroups.runner_slot_group(runner, root)
    return group if group.is_dir() else None
