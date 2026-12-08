"""A GitHub job's steps as rows, from the runner's diary, for its slot's progress
(docs/design.md, Progress, CI runs).

live_log.py reads the diary and tells this each step's start and end with the diary's own
times (diary.line_time); `rows()` gives them in the shape the coordinator keeps
(coordinator/ci_steps.py): one row per step in the order they ran, a repeated name a row of its
own. `total` is how many steps the job's message listed up front (the `steps` array of the JSON
the runner writes first), None while unknown. That list holds the workflow's own steps, not the
runner's set-up and post steps, so a count against it is rough, and said as such.

`progress` reads the open step's output lines (common/progress_lines.py), so a test runner's
own counter refines the step it is in. Pages reach the node in blocks of about 4 KB, so it
trails.
"""

from __future__ import annotations

import re
from typing import Any

from mulebox.common.progress_lines import ProgressLines

MAX_ROWS = 200  # coordinator/ci_steps.py takes no more in one report
MAX_PLAN_LINES = 50_000  # a job message longer than this is not counted
_STEPS = re.compile(r'"steps":\s*\[')


class PlanCount:
    """How many items the job message's `steps` array holds, from its lines as they come."""

    def __init__(self) -> None:
        self.total: int | None = None
        self._depth: int | None = None  # inside the array: 1, deeper in an item: more
        self._items = 0
        self._quoted = self._escaped = False
        self._lines = 0

    def feed(self, line: str) -> None:
        if self.total is not None or self._lines > MAX_PLAN_LINES:
            return
        if self._depth is None:
            found = _STEPS.search(line)
            if found is None:
                return
            self._depth, line = 1, line[found.end():]
        self._lines += 1
        for char in line:
            if self._escaped:  # the character after a backslash is the string's, whatever it is
                self._escaped = False
            elif self._quoted:
                self._escaped = char == "\\"
                self._quoted = char != '"'
            elif char == '"':
                self._quoted = True
            elif char in "[{":
                self._items += 1 if char == "{" and self._depth == 1 else 0
                self._depth += 1
            elif char in "]}":
                self._depth -= 1
                if self._depth == 0:
                    self.total = self._items or None
                    self._lines = MAX_PLAN_LINES + 1  # done: an empty list stays unknown
                    return


class StepRows:
    def __init__(self) -> None:
        self.plan = PlanCount()
        self.progress = ProgressLines()
        self._rows: list[dict[str, Any]] = []
        self._sent: list[dict[str, Any]] | None = None

    @property
    def total(self) -> int | None:
        return self.plan.total

    def start(self, name: str, at: float | None) -> None:
        if self._rows and self._rows[-1]["finished_at"] is None:
            self.end(None, at)  # a step that never said its end ended where the next began
        if len(self._rows) < MAX_ROWS and at is not None:
            self._rows.append({"seq": len(self._rows), "stage": name, "started_at": at,
                               "finished_at": None, "result": None})
        self.progress.step(name)

    def end(self, result: str | None, at: float | None) -> None:
        if self._rows and self._rows[-1]["finished_at"] is None and at is not None:
            row = self._rows[-1]
            row["finished_at"], row["result"] = max(at, row["started_at"]), result
        self.progress.step(None)

    def line(self, text: str) -> None:
        """A line of the open step's output, without its time stamp."""
        self.progress.line(text)

    def due(self) -> list[dict[str, Any]] | None:
        """Every row, when any changed since the coordinator last took them (`sent`); else None.
        Rows whose send failed stay due."""
        if not self._rows or self._rows == self._sent:
            return None
        return [dict(row) for row in self._rows]

    def sent(self, rows: list[dict[str, Any]]) -> None:
        """The coordinator answered a send of `rows`: they are not due again until one changes."""
        self._sent = [dict(row) for row in rows]
