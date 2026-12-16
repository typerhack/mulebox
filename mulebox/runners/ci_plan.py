"""The `steps` array of a GitHub job's message, which the runner writes first in its diary as
JSON over many lines (runners/live_log.py feeds it line by line, ci_steps.py keeps it).

`total` is how many steps it holds, for a rough count of a job's progress (docs/design.md,
Progress, CI runs). For M34.8 (coordinator/skip_proof.py): `ids` maps each top-level step's own
`id` (a GUID, which the runner's telemetry names as `stepId`) to its `contextName` (the
workflow's `id:`), so live_log.py takes an `id:` only from a top-level step's telemetry, never
from a composite action's inner one; `asking` holds the `id:` of every step whose script runs
`mulebox passed` as a command (shell comments left out). Each item is a step: a script step's
text is `inputs.map[].value.lit` under the key `script`. Any other shape is unknown, never an
error: an empty set or map.
"""

from __future__ import annotations

import json
import re
from typing import Any

MAX_PLAN_LINES = 50_000  # a job message longer than this is not counted
MAX_PLAN_CHARS = 4_000_000  # nor read for its scripts
_STEPS = re.compile(r'"steps":\s*\[')
_ASKS = re.compile(r"(?:^|[\s;&|(`$])mulebox\s+passed(?:\s|$|[;&|)])")
_COMMENT = re.compile(r"(?:^|\s)#.*$")  # a shell comment: `#` at a word's start


def _script(step: Any) -> str:
    inputs = step.get("inputs") if isinstance(step, dict) else None
    entries = inputs.get("map") if isinstance(inputs, dict) else None
    for entry in entries if isinstance(entries, list) else []:
        if isinstance(entry, dict) and entry.get("key") == "script":
            value = entry.get("value")
            lit = value.get("lit") if isinstance(value, dict) else None
            return lit if isinstance(lit, str) else ""
    return ""


def runs_passed(script: str) -> bool:
    """Whether a script runs `mulebox passed` as a command, comments left out."""
    return any(_ASKS.search(_COMMENT.sub("", line)) for line in script.splitlines())


def _name(step: Any) -> str | None:
    name = step.get("contextName") if isinstance(step, dict) else None
    return name if isinstance(name, str) and name else None


def asking_ids(steps: Any) -> frozenset[str]:
    """The `contextName` of each step of `steps` whose script runs `mulebox passed`."""
    if not isinstance(steps, list):
        return frozenset()
    return frozenset(name for step in steps if (name := _name(step)) and runs_passed(_script(step)))


def step_ids(steps: Any) -> dict[str, str]:
    """Each step's own `id` (GUID) -> its `contextName`."""
    if not isinstance(steps, list):
        return {}
    return {step["id"]: name for step in steps
            if (name := _name(step)) and isinstance(step.get("id"), str)}


class PlanCount:
    """How many items the job message's `steps` array holds, and which of them ask the node,
    from its lines as they come."""

    def __init__(self) -> None:
        self.total: int | None = None
        self.asking: frozenset[str] = frozenset()
        self.ids: dict[str, str] = {}
        self._depth: int | None = None  # inside the array: 1, deeper in an item: more
        self._items = 0
        self._quoted = self._escaped = False
        self._lines = 0
        self._text: list[str] = []
        self._chars = 0

    def feed(self, line: str) -> None:
        if self.total is not None or self._lines > MAX_PLAN_LINES:
            return
        if self._depth is None:
            found = _STEPS.search(line)
            if found is None:
                return
            self._depth, line = 1, line[found.end():]
        self._lines += 1
        for index, char in enumerate(line):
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
                    self._keep(line[:index])
                    self.total = self._items or None
                    self._read()
                    self._lines = MAX_PLAN_LINES + 1  # done: an empty list stays unknown
                    return
        self._keep(line + "\n")

    def _keep(self, text: str) -> None:
        self._chars += len(text)
        if self._chars <= MAX_PLAN_CHARS:
            self._text.append(text)

    def _read(self) -> None:
        text, self._text = "".join(self._text), []
        if self._chars > MAX_PLAN_CHARS:
            return
        try:
            steps = json.loads(f"[{text}]")
        except (ValueError, RecursionError):  # not JSON, or nested past what json reads
            return
        self.asking, self.ids = asking_ids(steps), step_ids(steps)
