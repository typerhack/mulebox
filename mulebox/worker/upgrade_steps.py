"""An upgrade's steps on the node (M32.3; design.md, An upgrade you can watch).

The installer marks where each step starts and ends (`mulebox step: <name> start|end`, only when
MULEBOX_STEPS is set, so a plain `setup` prints none). The waiter keeps each mark in
`steps.jsonl` beside the bundle, one synced line each, and sends the steps so far as it goes. The
coordinator may be restarting from this very upgrade, so a send that fails is not retried there:
the new version's `upgrade-report` sends the whole file again before `done`, and the coordinator
keeps one row a step, so nothing is counted twice.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from mulebox.common.status import UPGRADE_STEPS

MARK = "mulebox step: "
FILE = "steps.jsonl"
ENV = "MULEBOX_STEPS"


def parse(line: str) -> tuple[str, str] | None:
    """(step, "start" or "end") from an installer's line, or None."""
    if not line.startswith(MARK):
        return None
    words = line[len(MARK):].split()
    if len(words) != 2 or words[0] not in UPGRADE_STEPS or words[1] not in ("start", "end"):
        return None
    return words[0], words[1]


class StepLog:
    """The steps of one upgrade, kept in `folder`/steps.jsonl."""

    def __init__(self, folder: Path, clock: Any = time.time) -> None:
        self.path = folder / FILE
        self.clock = clock

    def mark(self, step: str, event: str, passed: bool = True) -> None:
        line = json.dumps({"step": step, "event": event, "passed": passed, "at": self.clock()})
        with self.path.open("a", encoding="utf-8") as out:
            out.write(line + "\n")
            out.flush()
            os.fsync(out.fileno())

    def _marks(self) -> list[dict[str, Any]]:
        if not self.path.is_file():
            return []
        found = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            try:
                mark = json.loads(line)
            except ValueError:
                continue  # a line cut by a power loss
            if isinstance(mark, dict) and mark.get("step") in UPGRADE_STEPS:
                found.append(mark)
        return found

    def open_step(self) -> str | None:
        """The step that started and has not ended, if any."""
        rows = self.rows()
        return next((r["stage"] for r in reversed(rows) if r["finished_at"] is None), None)

    def rows(self) -> list[dict[str, Any]]:
        """job_steps rows (coordinator/steps.py), one a step, in their order."""
        rows: dict[str, dict[str, Any]] = {}
        for mark in self._marks():
            step = mark["step"]
            row = rows.setdefault(step, {"seq": UPGRADE_STEPS.index(step), "stage": step,
                                         "started_at": mark["at"], "finished_at": None,
                                         "exit_code": None})
            if mark["event"] == "end":
                row["finished_at"] = mark["at"]
                row["exit_code"] = 0 if mark.get("passed", True) else 1
        return sorted(rows.values(), key=lambda row: row["seq"])
