"""Stand-ins for GitHub runners in slots (M16.14 step 5): the service, its state, systemctl."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

from mulebox.runners.runner_slices import RunnerSlots
from mulebox.worker.slices_client import SlicesError

GRANT = "job-01JFZ8D4X2K3M4N5P6Q7R8S9TV"
SLOT = "01JFZ8D4X2K3M4N5P6Q7R8S9TV"


class Client:
    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.env = b""
        self.missing: set[str] = set()  # slots the service no longer has

    def _call(self, *args):
        self.calls.append(args)
        if args[0] in ("level", "freeze") and args[1] in self.missing:
            raise SlicesError("no such slot", "slices.no_slot", "slices.no_slot")
        return {}

    def open(self, slot, level="normal"):
        return self._call("open", slot)

    def start(self, slot, kind, argv, cwd, runtime_s, files):
        self.env = os.read(files[0], 1 << 20)
        self.calls.append(("start", slot, kind, list(argv), cwd))
        name = f"mulebox-run-{slot}" if kind == "run" else f"mulebox-listen-{slot}"
        return {"unit": f"{name}.service"}

    def level(self, slot, boosted):
        return self._call("level", slot, boosted)

    def freeze(self, slot, on):
        return self._call("freeze", slot, on)

    def close(self, slot):
        return self._call("close", slot)


class State:
    def __init__(self) -> None:
        self.client, self.ok, self.lost_with = Client(), True, []

    def usable(self, node):
        return self.ok and node.slices

    def lost(self, exc):
        self.lost_with.append(exc)


class Systemctl:
    """`systemctl show` of system units: those in `active` run."""

    def __init__(self) -> None:
        self.active: set[str] = set()
        self.status: dict[str, str] = {}

    def __call__(self, argv):
        unit = argv[2]
        if unit in self.active:
            out = "LoadState=loaded\nActiveState=active\nExecMainStatus=0\n"
        elif unit in self.status:
            out = f"LoadState=loaded\nActiveState=failed\nExecMainStatus={self.status[unit]}\n"
        else:
            out = "LoadState=not-found\nActiveState=inactive\nExecMainStatus=0\n"
        return subprocess.CompletedProcess(argv, 0, out, "")


def _memfd(data: bytes) -> int:
    read, write = os.pipe()
    os.write(write, data)
    os.close(write)
    return read


def runner_slots(slices: bool = True) -> tuple[RunnerSlots, State, Systemctl]:
    state, show = State(), Systemctl()
    node = SimpleNamespace(slices=slices)
    slots = RunnerSlots(state, lambda: node, run=show, memfd=_memfd,  # type: ignore[arg-type]
                        environ=lambda env: {"PATH": "/usr/bin", **env})
    return slots, state, show


def runner_folder(paths, name: str, meta: dict | None = None) -> Path:
    folder = paths.runners / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / ".mulebox-runner.json").write_text(json.dumps(meta or {"repo": "alice/example-app"}))
    return folder
