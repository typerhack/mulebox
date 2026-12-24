"""What a light job's row says (docs/design.md, The light place; M16.18): why a named job runs
beside the slots, waits for the light place, or takes a slot after all. One wording for the
dashboard, `mulebox status` and the queue."""

from __future__ import annotations

import sqlite3
from typing import Any

from mulebox.common.protocol import JobState
from mulebox.coordinator import light_runs, light_state
from mulebox.coordinator.store import ACTIVE_STATES

_ACTIVE = frozenset(s.value for s in ACTIVE_STATES)


def verdict_text(verdict: dict[str, Any]) -> str:
    """Why a job is or is not light, from its past runs, as the end of a sentence."""
    code, need = verdict["code"], verdict["need"]
    if code == "light":
        return f"its last {need} runs averaged {verdict['cores']:.1f} cores at most"
    if code == "busy":
        return f"one of its last {need} runs averaged {verdict['cores']:.1f} cores"
    if code == "unseen":
        return (f"Docker worked for it out of mulebox's sight ({', '.join(verdict['unseen'])}), "
                "so what it uses is not known")
    if code == "no_workflow":
        return "its runner names no workflow, so its runs cannot be told apart"
    return f"{verdict['runs']} of the {need} measured runs it needs so far"


def left_text(entry: dict[str, Any]) -> str:
    if entry.get("code") == "unseen":
        return ("it left the light place and counts as a slot: Docker works for it out of "
                f"mulebox's sight ({', '.join(entry.get('unseen') or [])})")
    return ("it left the light place and counts as a slot: it has used more than one core would "
            "over its usual length")


def _waiting(conn: sqlite3.Connection, row: dict[str, Any], nodes: list[str],
             held: dict[str, dict[str, Any]]) -> dict[str, Any]:
    verdict = light_runs.judge(conn, row)
    said = {"light": verdict["light"], "code": verdict["code"]}
    why = verdict_text(verdict)
    pinned = row.get("pinned_worker")
    mine = [name for name in nodes if pinned in (None, name)]
    if not verdict["light"]:
        return {**said, "text": f"named light, waits for a slot: {why}"}
    if not mine:
        return {**said, "light": False, "code": "off",
                "text": "named light, waits for a slot: no node it may run on has its light place on"}
    busy = [held[name]["job_id"] for name in mine if name in held]
    if len(busy) == len(mine):
        return {**said, "after": busy, "text": f"light: waits for the light place, which "
                f"{', '.join(busy)} {'has' if len(busy) == 1 else 'have'}; it takes no slot"}
    return {**said, "text": "light: it starts beside the slots and takes none"}


def for_rows(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Job id -> `light` for the rows the owner named and those that ran in a light place."""
    chosen = light_state.choices(conn)
    names, held, left = set(chosen["jobs"]), light_state.places(conn), light_state.left(conn)
    shut = {name: {"job_id": job_id} for name, job_id in light_state.leavers(conn).items()} | held
    beside = {entry["job_id"] for entry in held.values()}
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        if row["job_id"] in left:
            out[row["job_id"]] = {"light": False, "code": "left", "text": left_text(left[row["job_id"]])}
        elif row["job_id"] in beside:
            out[row["job_id"]] = {"light": True, "code": "light",
                                  "text": "light: it runs beside the slots and takes none"}
        elif not chosen["nodes"] or row["kind"] not in ("job", "runner"):
            continue
        elif light_state.name_of(row) in names:
            if row["state"] == JobState.QUEUED:
                out[row["job_id"]] = _waiting(conn, row, chosen["nodes"], shut)
            elif row["state"] in _ACTIVE and (verdict := light_runs.judge(conn, row))["code"] != "light":
                out[row["job_id"]] = {"light": False, "code": verdict["code"], "text":
                                      f"named light, runs in a slot: {verdict_text(verdict)}"}
    return out


def field_of(conn: sqlite3.Connection, row: dict[str, Any]) -> dict[str, Any]:
    """`{"light": ...}` for one row, or nothing (a `status` reply's field)."""
    found = for_rows(conn, [row]).get(row["job_id"])
    return {"light": found} if found else {}
