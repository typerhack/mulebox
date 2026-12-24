"""The node's extra places, each for one job beside its slots: the quick place (docs/design.md,
Order modes and the quick lane; coordinator/quick_place.py) and the light place (The light place;
coordinator/light_place.py).

The coordinator announces each in a claim's reply (`quick_place: true`, `light_place: true`)
while it is on, the light one with a heartbeat's reply too, so a node whose slots are all taken
hears of it. Only then, and while that place is free, does this worker claim with no free slot,
saying the same; a job it gets there comes with `place` and counts apart from the slots until its
result is out. Never while resting or on trial (agent_health.py). An older coordinator never
announces them, so the worker claims as before. A job that left the light place (it was not
light after all) is the coordinator's to count (light_place.turned); here it holds the place
until it ends, so no other is asked for.

Split from agent.py: `Agent` provides `active`, `finishing` and `_health_state`.
"""

from __future__ import annotations

from typing import Any

FIELDS = {"quick": "quick_place", "light": "light_place"}  # place -> its field in the messages


class Placing:
    def _place_state(self) -> dict[str, dict[str, Any]]:
        return self.__dict__.setdefault("_places", {
            place: {"offered": False, "job": None} for place in FIELDS})

    def _holds(self, place: str) -> bool:
        """Whether the job in `place` has not given its result yet."""
        state = self._place_state()[place]
        held = state["job"]
        if held is not None and held not in self.active and all(
                job.job_id != held for job in self.finishing):
            state["job"] = held = None
        return held is not None

    def _in_place(self) -> int:
        """How many jobs run beside the slots."""
        return sum(self._holds(place) for place in FIELDS)

    def _open_places(self) -> list[str]:
        return [place for place in FIELDS
                if self._place_state()[place]["offered"] and not self._holds(place)]

    def _place_free(self) -> bool:
        return bool(self._open_places())

    def _with_place(self, body: dict[str, Any]) -> dict[str, Any]:
        """The claim, asking for each place that is offered and free, unless the node rests or is
        on trial."""
        if (body.get("health") or {}).get("resting") or self._health_state()["streak"].trial:
            return body
        return {**body, **{FIELDS[place]: True for place in self._open_places()}}

    def _placed(self, reply: dict[str, Any]) -> None:
        """What a claim's reply says of the places: offered or not, and a job given into one."""
        for place, name in FIELDS.items():
            self._place_state()[place]["offered"] = reply.get(name) is True
        if reply.get("place") in FIELDS and isinstance(reply.get("job_id"), str):
            self._place_state()[reply["place"]]["job"] = reply["job_id"]

    def _place_heard(self, reply: dict[str, Any]) -> None:
        """A heartbeat's reply says whether the light place is on; an older coordinator's
        says nothing."""
        if isinstance(reply.get(FIELDS["light"]), bool):
            self._place_state()["light"]["offered"] = reply[FIELDS["light"]]
