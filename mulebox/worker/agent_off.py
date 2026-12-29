"""The worker while its machine is turned off, or on again (`mulebox off`, common/off_mark.py): it takes no
new job for as long as there is a mark, whatever its coordinator was told, and writes what it still runs
(`<staging>/worker-state/running`) for an `off` that could not tell the coordinator."""

from __future__ import annotations

import json
import os
import time
from typing import Any

from mulebox.common import off_mark, safefile
from mulebox.common.safepath import ensure_dir
from mulebox.worker.paths import NodePaths

FOLDER, FILE = "worker-state", "running"


def read(paths: NodePaths) -> dict[str, Any] | None:
    """`{"pid", "at", "jobs"}` as the worker last wrote it."""
    text = safefile.read_text(paths.staging / FOLDER / FILE, paths.roots)
    try:
        said = json.loads(text) if text else None
    except ValueError:
        return None
    return said if isinstance(said, dict) and isinstance(said.get("jobs"), dict) else None


class TurningOff:
    """A part of Agent (agent.py)."""

    _written: tuple[Any, ...] | None = None

    def _takes_none(self) -> bool:
        mark = off_mark.read()
        if mark is None:
            self._written = None
            return False
        jobs = {job.job_id: job.project for job in [*self.active.values(), *self.finishing]}
        now = (mark.get("since"), tuple(sorted(jobs)))
        if now != self._written:
            ensure_dir(self.paths.staging / FOLDER, self.paths.roots)
            safefile.write_text(self.paths.staging / FOLDER / FILE, json.dumps(
                {"pid": os.getpid(), "at": time.time(), "jobs": jobs}) + "\n", self.paths.roots, 0o600)
            self._written = now
        return True
