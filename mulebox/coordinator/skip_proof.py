"""Which steps of a GitHub job the node's answer skipped, and which step asked (M34.8; docs/design.md,
Why a CI step was skipped). Shown only when it is proven, never guessed: anything unsure leaves
the step a plain "Skipped" and the answer with no step and nothing skipped.

From the job's steps as its runner's diary gives them (ci_steps.py: each step's `id:` and, for
one skipped on its `if:`, that condition as written), and the node's answers to the row
(smart_answers.py):

- The step whose yes skipped a step is named by the node (`skipped_on`), which read from the
  diary the values the condition was false with: the answer's term alone was false, every other
  term held (common/ci_condition.py). "" says the node looked and the values do not show that:
  then it is not claimed, whatever the text. Only from an older node, which says nothing, the text
  may prove it alone (`skips_on`: every other term is `success()` or the like), and no step
  anywhere before the skipped one may have failed or been cancelled.
- Either way exactly one earlier step has that `id:` (from its top-level telemetry,
  runners/ci_telemetry.py), and that step ran, not skipped, while the node got the question
  (`asked_at` within its times, to the diary's second); and the last answer in that step's window
  (its output is its last) was yes. That step is then the answer's `asked_in`.
- An answer with nothing proven is placed only on the one step in its window, not the runner's
  own Set up, Post or Complete steps, whose script runs `mulebox passed` as a command (`asks`,
  from the job's message with shell comments left out, runners/ci_plan.py); else on no step,
  and the page shows it above the list. Names and times alone never place one.

Steps are named by `name` and `started_at` (the diary's second), as the page finds them in a
log cut to its end, where a name and its place among namesakes would shift; two steps of one
name in one second name neither.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from mulebox.common.ci_condition import skips_on

SLACK_S = 1.0  # the diary's times are cut to the second
_HOUSEKEEPING = re.compile(r"^(Set up (job|runner)|Post .*|Complete (job|runner))$")


def _ran_at(row: dict[str, Any], asked_at: float) -> bool:
    """Whether `row` ran, and was in progress or just ending, when the node got the question."""
    return (row["result"] != "skipped" and row["started_at"] - SLACK_S <= asked_at
            and (row["finished_at"] is None or asked_at <= row["finished_at"] + SLACK_S))


def _ref(row: dict[str, Any]) -> dict[str, Any]:
    """A step as the page finds it in the log: its name and the diary's second it started."""
    return {"name": row["name"], "started_at": row["started_at"]}


def _proven(rows: list[dict[str, Any]], answers: list[dict[str, Any]]) -> dict[int, tuple[int, list[int]]]:
    """{answer index: (asking row, [skipped rows])} for each answer whose skips are proven."""
    found: dict[int, tuple[int, list[int]]] = {}
    for index, row in enumerate(rows):
        if row["result"] != "skipped":
            continue
        named = row.get("skipped_on")  # the node saw every other term hold, `success()` too
        if named is None and not any(r["result"] in ("failed", "cancelled") for r in rows[:index]):
            named = skips_on(row["condition"])
        askers = [i for i, r in enumerate(rows[:index]) if named and r.get("step_id") == named]
        if len(askers) != 1 or rows[askers[0]]["result"] == "skipped":
            continue
        held = [n for n, answer in enumerate(answers) if _ran_at(rows[askers[0]], answer["asked_at"])]
        if held and answers[held[-1]]["passed"]:  # the step's output is its last answer
            found.setdefault(held[-1], (askers[0], []))[1].append(index)
    return found


def _placed(rows: list[dict[str, Any]], asked_at: float) -> int | None:
    """The one step in the window that runs `mulebox passed` as a command (`asks`), else None."""
    marked = [index for index, row in enumerate(rows) if row.get("asks") and _ran_at(row, asked_at)
              and not _HOUSEKEEPING.match(row["name"])]
    return marked[0] if len(marked) == 1 else None


def prove(rows: list[dict[str, Any]], answers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """`answers` (oldest first), each with `asked_in`, the step that asked (`name` and
    `started_at`, as the log has them) or None, and `skipped`, the steps it skipped, in order."""
    proven = _proven(rows, answers)
    seen = Counter((row["name"], row["started_at"]) for row in rows)
    named = [_ref(row) if seen[row["name"], row["started_at"]] == 1 else None for row in rows]
    out = []
    for n, answer in enumerate(answers):
        asker, skipped = proven.get(n, (_placed(rows, answer["asked_at"]), []))
        out.append({**answer, "asked_in": named[asker] if asker is not None else None,
                    "skipped": [named[index] for index in skipped if named[index]]})
    return out
