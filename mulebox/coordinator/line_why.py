"""Why each waiting row is where it is in the line (line.py): `order` and `place_reason`, for
`mulebox queue`, `status` and the dashboard (docs/design.md, Order of the line).

A reason changes only when the order behind it does: aging is said in whole steps ("waited 30m
or more +1"), not in minutes, so a view that redraws on a changed reason (common/status.py
`fingerprint`) does not redraw every minute for every waiting job.
"""

from __future__ import annotations

from dataclasses import dataclass
from statistics import median_low
from typing import Any

from mulebox.coordinator import usual
from mulebox.coordinator.line_rules import Rules
from mulebox.coordinator.quick_lane import Lane

UPGRADE_KIND = "upgrade"
LEGACY_TEXT = "in the order last set by hand"
PASSED_TEXT = "a quick job took a slot ahead of it once; the next free slot is its"


def minutes(seconds: float) -> str:
    whole = max(0, int(round(seconds / 60)))
    if whole < 1:
        return f"{max(0, int(seconds))}s"
    return f"{whole // 60}h {whole % 60}m" if whole >= 60 else f"{whole}m"


def part_text(part: dict[str, Any]) -> str:
    sign = f"{part['level']:+d}"
    if part["rule"] in ("project", "branch", "workflow"):
        return f"{part['rule']} {part['name']} {sign}"
    if part["rule"] == "github":
        return f"GitHub run {sign}"
    return f"waited {minutes(part['over'] * 60)} or more {sign}"


def who_text(move: dict[str, Any] | None) -> str:
    """Who moved or boosted a row, from its last steering (steer_log.last_moves): an agent by
    name, the dashboard, else a person by hand (a terminal, or a move from before 1.110.3)."""
    move = move or {}
    if agent := (move.get("by") or {}).get("agent"):
        return f"by {agent}"
    return "on the dashboard" if move.get("origin") == "dashboard" else "by hand"


def pin_text(row: dict[str, Any], side: str, anchor: str | None, in_line: bool,
             move: dict[str, Any] | None = None) -> str:
    if side == "front" and row["kind"] == UPGRADE_KIND:
        return ("a restart" if row.get("job") == "restart" else "an upgrade") + ", sent to go first"
    who = who_text(move)
    if row.get("boost"):
        return f"boosted {who}, goes first" if side == "front" else f"boosted {who}"
    if side == "front":
        return f"moved to the front {who}"
    where = "ahead of" if side == "before" else "behind"
    if in_line:
        return f"moved {who}, just {where} {anchor}"
    return f"moved {who} {where} {anchor}, which has left the line, so in its place"


def moved_by(row: dict[str, Any], move: dict[str, Any] | None) -> dict[str, Any]:
    """`order.moved`'s who, for the dashboard's icon: `system` for an upgrade sent to go first,
    else `agent` (its name), `dashboard` or `hand`; and `boost` when the row is boosted."""
    if row["kind"] == UPGRADE_KIND:
        return {"by": "system"}
    agent = ((move or {}).get("by") or {}).get("agent")
    who = ("agent" if agent else "dashboard" if (move or {}).get("origin") == "dashboard"
           else "hand")
    return {"by": who, **({"agent": agent} if agent else {}),
            **({"boost": True} if row.get("boost") else {})}


def seconds(value: float) -> str:
    """A short length to the second (`minutes` rounds 50 s to 1m)."""
    return f"{int(round(value))}s" if value < 100 else minutes(value)


def lane_text(facts: dict[str, Any], length: float | None) -> str:
    """Where the quick lane puts a row, in words (design.md, Order modes and the quick lane)."""
    if facts["passed"]:
        return PASSED_TEXT
    if facts["quick"]:
        return f"quick lane: usually {seconds(length)}" if length is not None else "quick lane"
    runs = facts["runs"]
    if facts.get("workflow_unknown"):
        return "not quick: its runner names no workflow (a hook older than 1.17.1)"
    if not runs:
        return "no usual length yet"
    if runs < usual.MIN_RUNS:
        return (f"not quick yet: {runs} past run{'s' if runs > 1 else ''}, "
                f"the lane needs {usual.MIN_RUNS}")
    return f"not quick: took {seconds(facts['longest_s'])} once in its last {runs} runs"


@dataclass
class Context:
    """What one reading of the line knows, to explain any of its rows."""

    rules: Rules
    now: float
    length: dict[str, float | None]
    fill: float | None  # what a row with no usual length counts as (shortest first)
    turn: dict[str, int]
    pins: dict[str, tuple[str, str | None, float]]
    in_line: dict[str, dict[str, Any]]
    lane: Lane | None = None  # the quick lane, when in force
    moves: dict[str, dict[str, Any]] | None = None  # each pinned row's last steering (steer_log)

    def why(self, row: dict[str, Any]) -> dict[str, Any]:
        """`order` and `place_reason`; nothing for a row in arrival order with no rule on."""
        from mulebox.coordinator.line import levels  # line imports this module

        pin = self.pins.get(row["job_id"])
        if not self.rules.ordering() and pin is None and not row["priority"]:
            return {}
        parts = levels(self.rules, row, self.now)
        order: dict[str, Any] = {"by_hand": bool(pin or row["priority"]),
                                 "level": sum(p["level"] for p in parts), "levels": parts}
        if self.rules.fair_turns:
            found = None if pin else self.turn.get(row["job_id"])
            order["turn"] = None if found is None else found + 1
        length = self.length.get(row["job_id"])
        if self.rules.shortest_first:
            order["usual_s"] = length
            if length is None and self.fill is not None:
                order["counted_as_s"] = self.fill
        if self.lane is not None and row["kind"] in ("job", "runner"):
            order.update(self.lane.facts(row))
            order["usual_s"] = self._median(row) if length is None else length
        if pin is not None:
            side, anchor, _ = pin
            in_line = anchor in self.in_line
            move = (self.moves or {}).get(row["job_id"])
            order["moved"] = {"side": side, "job_id": anchor, "in_line": in_line or side == "front",
                              **moved_by(row, move)}
            return {"order": order, "place_reason": pin_text(row, side, anchor, in_line, move)}
        if row["priority"]:
            return {"order": order, "place_reason": LEGACY_TEXT}
        return {"order": order, "place_reason": self._rules_text(row, parts, length)}

    def _rules_text(self, row: dict[str, Any], parts: list[dict[str, Any]],
                    length: float | None) -> str:
        said = [part_text(part) for part in parts]
        if self.lane is not None and row["kind"] in ("job", "runner"):
            said.append(lane_text(self.lane.facts(row), self._median(row)))
        if self.rules.fair_turns and (turn := self.turn.get(row["job_id"])) is not None:
            said.append(f"turn {turn + 1} of {row['project']}")
        if self.rules.shortest_first:
            if length is not None:
                said.append(f"usually {minutes(length)}")
            elif self.fill is not None:
                said.append(f"no usual length yet, counted as the line's median {minutes(self.fill)}")
            else:
                said.append("no usual length in line yet")
        said.append("then by arrival")
        return "; ".join(said)

    def _median(self, row: dict[str, Any]) -> float | None:
        """The usual length of a row, from the runs the lane read (usual.py's median)."""
        known = self.lane.runs.get(row["job_id"]) if self.lane is not None else None
        return median_low(known) if known else None
