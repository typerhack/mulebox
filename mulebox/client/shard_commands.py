"""`wait`, `status`, `logs`, `cancel` and `fetch` given a group id (`grp-...`) rather than a job
id: each starts from the group's shards as the coordinator lists them (coordinator/groups.py)
and does for every shard what it does for one job (docs/design.md, One job across slots)."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, TextIO

from mulebox.client import fetch, json_end, report, shard_result, shards
from mulebox.client.remote import request
from mulebox.client.submit import Streams
from mulebox.common import shards as shard_names
from mulebox.common import status as status_rows
from mulebox.common.errors import MuleboxError
from mulebox.common.protocol import MessageType

is_group = shard_names.is_group_id


def members(remote: Any, group: str) -> list[shards.Shard]:
    """The group's shards, in the file's order, named by the part after `<job>:`."""
    jobs = remote.call(request(MessageType.GROUP, group=group)).body.get("jobs") or []
    found = [(str(job["job"]).rpartition(shard_names.SEPARATOR)[2], job["job_id"]) for job in jobs]
    for name, job_id in found:  # a shard's name becomes a folder here (fetch): never a path
        if shard_names.name_problem(name):
            raise MuleboxError(f"group {group} lists a shard {name!r} ({job_id}) that is not a "
                               "shard name; nothing was done", error_code="request.invalid")
    return [shards.Shard(name, job_id) for name, job_id in found]


def wait(remote: Any, group: str, io: Streams) -> int:
    """Follow every shard without holding it, then the one result, as `check` gives it."""
    sent = members(remote, group)
    try:
        shards.follow(remote, sent, io, lease=False)
    except KeyboardInterrupt:
        report.status(io.err, f"stopped waiting; group {group} keeps running "
                      f"(`mulebox cancel {group}` stops it)")
        return report.EXIT_CANCELLED
    return shard_result.finish(group, sent, io.err)


def status(remote: Any, group: str, as_json: bool, out: TextIO) -> int:
    """A line per shard; with `as_json`, `{"group", "jobs"}` with a status row each."""
    rows = []
    for shard in members(remote, group):
        body = remote.call(request(MessageType.STATUS, job_id=shard.job_id)).body
        rows.append((shard, body))
    if as_json:
        out.write(json.dumps({"group": group, "jobs": [
            {"shard": shard.name, **status_rows.row(body, time.time())} for shard, body in rows]},
            indent=2, sort_keys=True) + "\n")
        return 0
    done = sum(1 for _, body in rows if body.get("state") == status_rows.FINISHED)
    lines = [f"group {group}: {done} of {len(rows)} shards finished"]
    for shard, body in rows:
        state = (shard_result.words(body) if body.get("state") == status_rows.FINISHED
                 else report.state_line(body) or body.get("state"))
        lines.append(f"  {shard.name}: {state} ({shard.job_id})")
    out.write("\n".join(lines) + "\n")
    return 0


def cancel(remote: Any, group: str, err: TextIO) -> int:
    states = {}
    for shard in members(remote, group):
        reply = remote.call(request(MessageType.CANCEL, job_id=shard.job_id))
        states[shard.name] = reply.body.get("state", "unknown")
        report.status(err, f"cancel requested for shard {shard.name} ({shard.job_id}, "
                      f"state {states[shard.name]})")
    json_end.record(group=group, states=states)
    return 0


def logs(remote: Any, group: str, read: Any, err: TextIO) -> int:
    """Each shard's log in turn, under a line naming it; `read(job_id)` prints one."""
    for shard in members(remote, group):
        report.status(err, f"shard {shard.name} ({shard.job_id}):")
        read(shard.job_id)
    json_end.record(group=group)
    return 0


def fetch_all(remote: Any, group: str, target: Path, err: TextIO) -> int:
    """Each shard's kept files into `target/<shard>/`; 0 when any shard had some."""
    got, folders = 0, {}
    for shard in members(remote, group):
        body = remote.call(request(MessageType.STATUS, job_id=shard.job_id)).body
        if not body.get("keep"):
            continue
        try:
            fetch.fetch(remote, shard.job_id, body, target / shard.name, err)
            got += 1
            folders[shard.name] = str(target / shard.name)
        except MuleboxError as exc:
            report.status(err, f"shard {shard.name}: {exc}")
    json_end.record(group=group, folders=folders)
    if not got:
        raise fetch.FetchError(f"no shard of group {group} kept files", error_code="job.no_files")
    return 0
