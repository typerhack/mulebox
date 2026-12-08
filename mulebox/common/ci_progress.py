"""How far a running GitHub job is, from its steps (docs/design.md, Progress, CI runs). Pure.

A GitHub job in a mulebox slot has steps, not mulebox's stages (coordinator/ci_steps.py), so
its figure is always an estimate of the whole job, source `stages`, with `whole` equal to `pct`:

1. With at least MIN_RUNS passed runs of the same repository and job: the steps done and the
   time in the current one, each at most its usual length, against the usual length of every
   step (common/progress.py reads them as stages). A test runner's own counter in the current
   step's output, when the runner's pages gave one, places it inside that step.
2. With fewer: the steps done of the steps the job's message listed (`steps_total`), source
   `steps`. That list leaves out the runner's set-up and post steps, so it is rough.
3. Else none.

Never 100 while the job runs.
"""

from __future__ import annotations

from typing import Any

from mulebox.common import progress

MIN_RUNS = progress.MIN_RUNS


def _cap(done: float, total: float) -> int:
    return max(0, min(progress.MOST, int(done * 100 // total)))


def _open(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Between two steps, the last one is done and the next not yet named: a step of no usual
    length stands for the next, so the figure holds where it is instead of vanishing."""
    if rows[-1].get("finished_at") is None:
        return rows
    return [*rows, {"stage": "", "started_at": rows[-1]["finished_at"], "finished_at": None}]


def _by_history(reading: dict[str, Any] | None, usual: dict[str, Any] | None,
                rows: list[dict[str, Any]], now: float) -> dict[str, Any] | None:
    if not usual or (usual.get("runs") or 0) < MIN_RUNS or not usual.get("stages"):
        return None
    rows = _open(rows)
    found = progress.estimate(reading, {}, usual, rows, now)
    if found is not None and found.get("whole") is None:  # a step no past run had
        found = progress.estimate(None, {}, usual, rows, now)
    if found is None or found.get("whole") is None:
        return None
    pct, keys, current = found["whole"], list(usual["stages"]), rows[-1]["stage"]
    label = rows[-1].get("name") or rows[-1]["stage"]  # the key is for history, the name for people
    at = keys.index(current) + 1 if current in keys else min(len(rows), len(keys))
    counted = (f"; {found['text'].split(' (')[0]} of this step by "
               f"{progress.NAMES.get(found['runner'], found['runner'])}'s count"
               if found["source"] != "stages" else "")
    name = f", {label}" if label else ""
    return {"pct": pct, "whole": pct, "source": "stages", "runner": found["runner"],
            "stage": label or None, "runs": usual["runs"], "step": at, "steps": len(keys),
            "text": f"about {pct}% (step {at} of {len(keys)}{name}, against the usual length "
                    f"of each step over {usual['runs']} runs{counted})"}


# The runner's own steps, never in the job message's list: counted, they put the count ahead
# (seen on a real run, 2026-12-08: "step 13 of 13" in the 12th listed step).
RUNNER_OWN = frozenset({"Set up runner", "Set up job", "Complete runner", "Complete job"})


def _listed(row: dict[str, Any]) -> bool:
    """Whether a step is one of the job's own, not the runner's set-up or an action's post step,
    which runs once every listed step is done."""
    name = row.get("name") or row.get("stage") or ""
    return name not in RUNNER_OWN and not name.startswith("Post ")


def _by_count(rows: list[dict[str, Any]], total: Any) -> dict[str, Any] | None:
    if not isinstance(total, int) or isinstance(total, bool) or total <= 0:
        return None
    done = sum(1 for row in rows if row.get("finished_at") is not None and _listed(row))
    at = min(total, done + (1 if rows[-1].get("finished_at") is None else 0) or 1)
    pct = _cap(min(done, total), total)
    return {"pct": pct, "whole": pct, "source": "steps", "runner": None,
            "stage": (rows[-1].get("name") or rows[-1]["stage"])
            if rows[-1].get("finished_at") is None else None,
            "runs": None, "step": at, "steps": total,
            "text": f"about {pct}% (step {at} of {total}, counting the steps the job lists; "
                    "fewer than 3 passed runs to time them by)"}


def estimate(reading: dict[str, Any] | None, usual: dict[str, Any] | None,
             rows: list[dict[str, Any]], total: Any, now: float) -> dict[str, Any] | None:
    """The progress of a running GitHub job, or None. `rows` are ci_steps.for_job's, `usual`
    ci_steps.usual's, `total` the steps its message listed, `reading` the current step's
    (common/progress_lines.py), only when it is of the step the rows end with."""
    if not rows:
        return None
    return _by_history(reading, usual, rows, now) or _by_count(rows, total)
