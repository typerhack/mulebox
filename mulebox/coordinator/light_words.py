"""What a light job's row says (docs/design.md, The light place; M16.18): that it runs beside the
slots, what a waiting one starts in, or why it counts as a slot after all. A job that is not light
says nothing: it takes a slot like any other. One wording for the dashboard, `mulebox status` and
the queue."""

from __future__ import annotations

import sqlite3
from typing import Any

from mulebox.common.protocol import JobState
from mulebox.coordinator import light_place, light_runs, light_state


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
             held: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    mine = [name for name in nodes if row.get("pinned_worker") in (None, name)]
    if not mine or not light_runs.judge(conn, row)["light"]:
        return None
    said = {"light": True, "code": "light"}
    busy = [held[name]["job_id"] for name in mine if name in held]
    if len(busy) == len(mine):
        return {**said, "after": busy, "text": f"light: starts when {', '.join(busy)} "
                f"{'leaves' if len(busy) == 1 else 'leave'} the light place, or in a free slot"}
    return {**said, "text": "light: it starts beside the slots and takes none"}


def for_rows(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Job id -> `light` for the light rows and those that ran in a light place."""
    slots, nodes = set(light_state.choices(conn)["slots"]), light_place.nodes_on(conn)
    held, left = light_state.places(conn), light_state.left(conn)
    shut = {name: {"job_id": job_id} for name, job_id in light_state.leavers(conn).items()} | held
    beside = {entry["job_id"] for entry in held.values()}
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        if row["job_id"] in left:
            out[row["job_id"]] = {"light": False, "code": "left", "text": left_text(left[row["job_id"]])}
        elif row["job_id"] in beside:
            out[row["job_id"]] = {"light": True, "code": "light",
                                  "text": "light: it runs beside the slots and takes none"}
        elif (nodes and row["state"] == JobState.QUEUED and light_state.may_be_light(row, slots)
              and (said := _waiting(conn, row, nodes, shut))):
            out[row["job_id"]] = said
    return out


def field_of(conn: sqlite3.Connection, row: dict[str, Any]) -> dict[str, Any]:
    """`{"light": ...}` for one row, or nothing (a `status` reply's field)."""
    found = for_rows(conn, [row]).get(row["job_id"])
    return {"light": found} if found else {}
