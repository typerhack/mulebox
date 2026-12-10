"""The node's quick place: one quick job beside its slots (docs/design.md, Order modes and the
quick lane; coordinator/quick_place.py).

The coordinator announces the place in a claim's reply (`quick_place: true`) while its order mode
has it on. Only then, and while the place is free, does this worker claim with no free slot,
saying `quick_place: true`; a job it gets there comes with `place: "quick"` and counts apart
from the slots until its result is out. Never while resting or on trial (agent_health.py). An
older coordinator never announces it, so the worker claims as before.

Split from agent.py: `Agent` provides `active`, `finishing` and `_health_state`.
"""

from __future__ import annotations

from typing import Any

PLACE = "quick"


class Placing:
    def _place_state(self) -> dict[str, Any]:
        return self.__dict__.setdefault("_place", {"offered": False, "job": None})

    def _in_place(self) -> int:
        """1 while the job in the quick place has not given its result yet, else 0."""
        state = self._place_state()
        held = state["job"]
        if held is not None and held not in self.active and all(
                job.job_id != held for job in self.finishing):
            state["job"] = held = None
        return 0 if held is None else 1

    def _place_free(self) -> bool:
        return self._place_state()["offered"] and not self._in_place()

    def _with_place(self, body: dict[str, Any]) -> dict[str, Any]:
        """The claim, asking for the quick place too when it is offered, free, and the node
        neither rests nor is on trial."""
        if (self._place_free() and not (body.get("health") or {}).get("resting")
                and not self._health_state()["streak"].trial):
            return {**body, "quick_place": True}
        return body

    def _placed(self, reply: dict[str, Any]) -> None:
        """What a claim's reply says of the place: offered or not, and a job given into it."""
        state = self._place_state()
        state["offered"] = reply.get("quick_place") is True
        if reply.get("place") == PLACE and isinstance(reply.get("job_id"), str):
            state["job"] = reply["job_id"]
