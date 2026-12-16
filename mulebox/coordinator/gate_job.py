"""CI's question job goes past the line (M34.4, design.md, CI asks the node; the owner's
decision, 2026-12-13).

A GitHub job whose id is `mulebox-gate` runs one `mulebox passed`: seconds, no tests. Its run's
slot takes its node's quick place (quick_place.py) from its first run, whatever the order mode
and however many jobs wait, so the answer comes in seconds with every slot busy. Not on a node
that drains, holds slots or installs an upgrade; when the place is taken, it waits like any run.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from mulebox.common.gate_files import GATE_JOB
from mulebox.coordinator import queue, quick_lane, upgrades, workers

JOB_ID = GATE_JOB


def is_gate(job: dict[str, Any]) -> bool:
    return job["kind"] == queue.RUNNER_KIND and job.get("job") == JOB_ID


def may_pass(conn: sqlite3.Connection, job: dict[str, Any]) -> bool:
    """Whether the question job's slot starts now in its node's quick place."""
    worker = job["pinned_worker"]
    return (is_gate(job) and worker is not None and not workers.is_draining(conn, worker)
            and not queue.held_slots(conn, worker) and not upgrades.pending(conn, worker)
            and worker not in quick_lane.places(conn))
