"""`mulebox cancel <job> --bar`: a job cancelled from the menu of a desktop's bar (the owner,
2026-12-25). A click has no terminal to answer in, so what came of it is kept (keep.py) and the feed
says it on top of the menu and in a notification: what was cancelled, or why not.

It asks as `mulebox cancel` does, over the same route and with the same key: the node decides who may
(coordinator/steer_rules.py). On a node's own desktop it goes the icon's way (node_here.py)."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any, TextIO

from mulebox.client import node_here, report
from mulebox.client.bar import words
from mulebox.client.bar.keep import Keep
from mulebox.client.bar.text import NOTE, ROW, clean
from mulebox.client.remote import Remote, request
from mulebox.common.errors import MuleboxError
from mulebox.common.protocol import MessageType

_WHY = {"job.not_yours": "it was not sent from this machine"}


def _name(keep: Keep, job_id: str, now: float) -> str:
    """As the menu that was clicked named it."""
    facts, _, _ = keep.last()
    jobs = facts.running if facts else []
    named = zip((job["job_id"] for job in jobs), words.running_names(jobs, now))
    return dict(named).get(job_id, f"job {job_id}")


def _said(name: str, body: dict[str, Any]) -> tuple[bool, str]:
    """Whether it is done with, and what the reply proves, no more: a running job is asked to stop and
    ends a moment later. A coordinator before M16.10 sends no `was`, so there an end may be of before."""
    state, was = body.get("state"), body.get("was")
    if was == "finished":
        return True, f"{name} had already ended"
    if state == "finished":
        return True, f"Cancelled {name}" if was else f"{name} has ended"
    if body.get("kind") == "runner":
        return False, f"Could not stop {name}: a GitHub run is cancelled on GitHub"
    if body.get("cancel_requested") is False:
        return False, f"Could not stop {name}: the node did not take it"
    return True, f"Asked to stop {name}"


def run(job_id: str, out: TextIO, *, connect: Callable[..., Remote] = Remote,
        clock: Callable[[], float] = time.time) -> int:
    config = node_here.steering_config()
    keep = Keep(config.coordinator)
    name = _name(keep, job_id, clock())
    try:
        done, text = _said(name, connect(config).call(
            request(MessageType.CANCEL, job_id=job_id)).body)
    except (MuleboxError, OSError) as exc:
        why = _WHY.get(getattr(exc, "error_code", None) or "") or clean(exc, NOTE)
        done, text = False, f"Did not cancel {name}: {why}"
    text = clean(text, ROW)
    told = keep.write_answer(job_id, text, clock())
    report.status(out, text)
    # Kept, the feed says it, and the tray need not say again that a click failed. Else only the exit
    # code can tell the tray.
    return 0 if done or told else 1
