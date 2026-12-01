"""Sharded jobs on the coordinator (docs/design.md, One job across slots).

A shard is an ordinary job with the group's id (`group_id`) and, for every shard but the first,
a folder of its own on a node (`folder`). The coordinator only keeps those two facts, lets the
shards of one branch run at once (one job per folder, not per branch), keeps a folder shard off
a worker too old to make its folder, and lists a group's shards for the dev machine, which
follows them and makes their one result (client/shards.py).
"""

from __future__ import annotations

import sqlite3
from typing import Any

from mulebox.common import shards, versions
from mulebox.common.protocol import Message, MessageType
from mulebox.coordinator import store as st
from mulebox.coordinator.context import Request
from mulebox.coordinator.errors import BadRequest, NotFound

FOLDERS_SINCE = "1.53.0"  # the first worker that runs a shard in a folder of its own


def asked(body: dict[str, Any]) -> dict[str, Any]:
    """`group` and `folder` of a submit, checked; nothing for a job that is not a shard."""
    group, folder = body.get("group"), body.get("folder")
    if group is None:
        if folder is not None:
            raise BadRequest("`folder` is only for a shard of a group")
        return {}
    if not shards.is_group_id(group):
        raise BadRequest(f"not a valid group id: {group!r}", error_code="job.not_found")
    if folder is not None and shards.name_problem(folder):
        raise BadRequest(f"`folder` {shards.name_problem(folder)}")
    return {"group_id": group, "folder": folder}


def echo(job: dict[str, Any]) -> dict[str, Any]:
    """What a submit reply says back, so a client knows the coordinator kept the group."""
    return {"group": job["group_id"]} if job.get("group_id") else {}


def folder_key(job: dict[str, Any]) -> tuple[Any, Any, Any]:
    """The folder a job runs in on any node: one job at a time in each."""
    return job["project"], job["branch"], job.get("folder")


def may_take(job: dict[str, Any], version: str | None) -> bool:
    """A worker older than FOLDERS_SINCE would run a folder shard in the branch's folder, beside
    the first shard: it gets the first shard only."""
    return not job.get("folder") or versions.compare(version, FOLDERS_SINCE) in (0, 1)


def claim_fields(job: dict[str, Any]) -> dict[str, Any]:
    return {"folder": job["folder"]} if job.get("folder") else {}


def members(conn: sqlite3.Connection, group: str) -> list[dict[str, Any]]:
    """The group's shards, in the order they were sent (the file's order)."""
    if not shards.is_group_id(group):
        raise BadRequest(f"not a valid group id: {group!r}", error_code="job.not_found")
    rows = st.select_jobs(conn, "group_id = ?", (group,))
    if not rows:
        raise NotFound(f"no group {group}", error_code="job.not_found",
                       fix="`mulebox queue` lists jobs and groups; `mulebox history` finished ones")
    return rows


def request(req: Request) -> Message:
    """`group`: the shards, each as `queue` lists a job, in the order they were sent."""
    from mulebox.coordinator.views import job_dict  # views -> groups

    with req.store.read() as conn:
        rows = members(conn, req.body.get("group"))
    return req.reply(MessageType.GROUP_OK, {"group": rows[0]["group_id"],
                                            "jobs": [job_dict(job) for job in rows],
                                            "dashboard": req.dashboard})
