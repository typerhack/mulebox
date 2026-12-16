"""A GitHub step's telemetry block in its runner's diary (M34.8): as a step that ran ends, the
runner writes `Publish step telemetry for current step {`, a JSON object over many lines with
its `stage`, `stepId` (the step's own GUID, the `id` of the job message's step) and
`stepContextName` (the workflow's `id:`), then `}.`. A composite action's inner steps have ids
of their own, which the job's message does not list, so live_log.py takes an `id:` only when the
block's `stepId` is a top-level step whose `contextName` is that name (ci_plan.py `ids`), at
stage `Main`. Anything else, or a block cut short, gives nothing.
"""

from __future__ import annotations

import re

_START = "Publish step telemetry for current step {"
_FIELD = re.compile(r'^\s*"(stage|stepId|stepContextName)":\s*"([^"]{1,200})"')
MAX_LINES = 80  # a block is about 15 lines


class Telemetry:
    def __init__(self) -> None:
        self._fields: dict[str, str] | None = None
        self._lines = 0

    def feed(self, line: str) -> dict[str, str] | None:
        """The block's fields once `line` ends one, else None."""
        if _START in line:
            self._fields, self._lines = {}, 0
            return None
        if self._fields is None:
            return None
        self._lines += 1
        if line.startswith("}") or self._lines > MAX_LINES or line.startswith("["):
            done, self._fields = self._fields, None
            return done if line.startswith("}") else None
        if found := _FIELD.match(line):
            self._fields[found[1]] = found[2]
        return None


def top_level_id(fields: dict[str, str], ids: dict[str, str]) -> str | None:
    """The `id:` a block names, when it is a top-level step's own at stage Main."""
    name = fields.get("stepContextName")
    if fields.get("stage") == "Main" and name and ids.get(fields.get("stepId", "")) == name:
        return name
    return None
