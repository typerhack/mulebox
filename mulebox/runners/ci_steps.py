"""A GitHub job's steps as rows, from the runner's diary, for its slot's progress
(docs/design.md, Progress, CI runs).

live_log.py reads the diary and tells this each step's start and end with the diary's own
times (diary.line_time); `rows()` gives them in the shape the coordinator keeps
(coordinator/ci_steps.py): one row per step in the order they ran, a repeated name a row of its
own. `total` is how many steps the job's message listed up front (the `steps` array of the JSON
the runner writes first), None while unknown. That list holds the workflow's own steps, not the
runner's set-up and post steps, so a count against it is rough, and said as such.

A row may also hold the step's `step_id` (its `id:`), `asks` when the job's message gives that
step a script that runs `mulebox passed` (ci_plan.py), and the `condition` it was skipped on
(live_log.py), with `skipped_on`, the `id:` of the step whose yes alone made it false by the
values the runner used, "" when not shown (ci_evaluated.py), for the coordinator's proof of what the node's answer skipped (M34.8). A condition
longer than MAX_CONDITION keeps its start and its end, where a workflow's last term usually is.

`progress` reads the open step's output lines (common/progress_lines.py), so a test runner's
own counter refines the step it is in. Pages reach the node in blocks of about 4 KB, so it
trails.
"""

from __future__ import annotations

from typing import Any

from mulebox.common.progress_lines import ProgressLines
from mulebox.runners.ci_plan import PlanCount

MAX_ROWS = 200  # coordinator/ci_steps.py takes no more in one report
MAX_CONDITION = 2000  # as coordinator/ci_steps.py takes
_GAP = " ... "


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

    def note(self, *, step_id: str | None = None, condition: str | None = None,
             skipped_on: str | None = None) -> None:
        """The open step's `id:`, or the condition it was skipped on and whose yes alone did it."""
        if not self._rows or self._rows[-1]["finished_at"] is not None:
            return
        if step_id:
            self._rows[-1]["step_id"] = step_id
            if step_id in self.plan.asking:
                self._rows[-1]["asks"] = True
        if condition:
            self._rows[-1]["condition"] = cut_condition(condition)
        if skipped_on is not None:
            self._rows[-1]["skipped_on"] = skipped_on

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


def cut_condition(text: str) -> str:
    """`text` on one line, its start and end kept when longer than MAX_CONDITION."""
    flat = " ".join(text.split())
    if len(flat) <= MAX_CONDITION:
        return flat
    half = (MAX_CONDITION - len(_GAP)) // 2
    return f"{flat[:half]}{_GAP}{flat[-half:]}"
