"""What a cancel says: a GitHub run cancelled on GitHub, and `mulebox cancel`'s own answer.

A runner's reservation (`kind = runner`) is made by its job-started hook as the runner accepts
the job, which is when GitHub's `timeout-minutes` starts counting; its slot is granted later
(`started_at`), after the job waited in mulebox's line. So a run cancelled on GitHub, its
runner's diary saying `cancelled` (`ci_result`, runners/diary.py), says how long it ran on
GitHub's clock and how much of that it waited here: a `timeout-minutes` set without the queue in
mind ends runs that never had their time (docs/troubleshooting.md).

`mulebox cancel` says what the cancel did, from the reply's state and the state the job was in
before (`was` and `kind`, sent since M16.10): a waiting job ends at once and never started; a
running one is asked to stop, except a GitHub run in a slot, which only GitHub can stop; a
finished one is left as it was. A coordinator before that sends no `was`,
and the line is read from the state alone, as it always was.

Pure functions of job dicts off the wire, shared by the coordinator (`cancelled_by` in a status
reply) and the client.
"""

from __future__ import annotations

from typing import Any

from mulebox.common.units import duration

GITHUB = "github"
_WAITING = ("uploading", "queued")
_ACTIVE = ("starting", "running", "cleaning")


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def cancelled_on_github(job: dict[str, Any]) -> bool:
    """A runner's reservation whose GitHub job ended cancelled, as its runner said."""
    result = job.get("ci_result")
    return (job.get("kind") == "runner" and job.get("outcome") == "cancelled"
            and isinstance(result, dict) and result.get("outcome") == "cancelled")


def waited_s(job: dict[str, Any]) -> float | None:
    """Seconds from the reservation to its slot, or to its end when it never got one."""
    created = _number(job.get("created_at"))
    until = _number(job.get("started_at"))
    until = until if until is not None else _number(job.get("finished_at"))
    return max(0.0, until - created) if created is not None and until is not None else None


def github_fields(job: dict[str, Any]) -> dict[str, Any]:
    """`cancelled_by` and `waited_s` for a status reply, for a run cancelled on GitHub only."""
    if not cancelled_on_github(job):
        return {}
    return {"cancelled_by": GITHUB, "waited_s": waited_s(job)}


def github_cancel_line(job_id: str, job: dict[str, Any]) -> str:
    """`job X cancelled on GitHub after 30m 00s, 21m 00s of it waiting here ...`."""
    created, end = _number(job.get("created_at")), _number(job.get("finished_at"))
    total = max(0.0, end - created) if created is not None and end is not None else None
    line = f"job {job_id} cancelled on GitHub"
    if total is None:
        return line
    line += f" after {duration(total)}"
    waited = waited_s(job)
    if waited is None or waited < 1:
        return line
    if job.get("started_at") is None:
        line += ", all of it waiting here for a build slot"
    else:
        line += f", {duration(waited)} of it waiting here for a build slot"
    return (line + "; GitHub's timeout-minutes counts that wait too, so set it with the queue "
            "in mind (docs/troubleshooting.md)")


def cancel_reply_line(job_id: str, body: dict[str, Any]) -> str:
    """`mulebox cancel`'s line, from a cancel reply. A GitHub run in a slot (`kind = runner`) is
    GitHub's: the request is kept, but nothing stops its runner, so the line says to cancel it
    on GitHub, where its completed hook then frees the slot."""
    state, was = body.get("state", "unknown"), body.get("was")
    if was is None:  # a coordinator before M16.10: the line it always gave
        return f"cancel requested for job {job_id} (state {state})"
    if was in _WAITING and state == "finished":
        return f"cancelled job {job_id} while it waited; it never started"
    if was == "finished":
        outcome = body.get("outcome") or "finished"
        return f"job {job_id} had already ended ({outcome}); nothing to cancel"
    if body.get("kind") == "runner" and state in _ACTIVE:
        return (f"job {job_id} is a GitHub run in a slot, which mulebox cannot stop: cancel the "
                "run on GitHub (`gh run cancel`, or the three dots on its card on the "
                "dashboard), and its slot is freed when the runner ends it")
    if state in _ACTIVE:
        return f"cancel requested for job {job_id} (state {state}); it stops shortly"
    return f"cancel requested for job {job_id} (state {state})"
