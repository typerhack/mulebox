"""The project folders held now, for the start estimate (estimate_play.py): who runs in each and when
it is due to end, by the rule the claim uses (groups.py: one job at a time in a folder, on any
node, in a slot or beside them)."""

from __future__ import annotations

import sqlite3

from mulebox.coordinator import groups, usual, workers
from mulebox.coordinator import store as st
from mulebox.coordinator.estimate_parts import Folder, Folders
from mulebox.coordinator.store import ACTIVE_STATES

_ACTIVE = "state IN ({})".format(", ".join(f"'{s.value}'" for s in ACTIVE_STATES))


def read(conn: sqlite3.Connection, now: float) -> Folders:
    """The folder of each running agent job. Its end is not known with no usual length, or on a
    node that is offline."""
    running = {job["job_id"]: job for job in st.select_jobs(conn, _ACTIVE)}
    held = groups.folders(running.values())
    known = usual.lengths(conn, [running[job_id] for job_id in held.values()])
    online = {w["worker"] for w in workers.listing(conn) if workers.is_online(w, now)}
    out: Folders = {}
    for key, job_id in held.items():
        length = known.get(job_id) if running[job_id]["worker"] in online else None
        if length is None:
            out[key] = Folder(job_id, None, job_id)
            continue
        end = (running[job_id].get("started_at") or now) + length
        out[key] = Folder(job_id, max(now, end), late=end <= now)
    return out
