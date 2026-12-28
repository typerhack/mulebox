"""What of a queue's rows redraws a view (the dashboard's stream, `mulebox events`): `fingerprint`
and the marks it is made of, each coarse enough that a ticking figure is not an event. Moved out
of common/status.py, which keeps what a row is.
"""

from __future__ import annotations

from typing import Any

from mulebox.common import boost_use
from mulebox.common.status import number


def fingerprint(jobs: list[dict[str, Any]]) -> tuple:
    """What changes when a view must redraw: ids, states, outcomes, positions, for a
    waiting job where it may go (`can_run_on`, `waiting_for`, when the rows carry them), a
    waiting question's reason and whole minutes left, what a job in a slot is doing
    (`doing_mark`, its download too), or its card would keep what it showed when the job
    started, the owner's controls (paused, boost, priority, moved), or a frozen job would not say
    so, and why a waiting row is where it is (`place_reason`), which aging can change with nothing
    else changing; it is said in whole aging steps (coordinator/line_why.py), so this does not
    redraw every minute. A hold whose dev machine went quiet says since when (`hold.quiet_since`,
    coordinator/node_hold.py). A waiting row's start estimate to the minute (`estimate_mark`,
    dashboard/estimates.py). A running job's verdict (`looks`, common/stuck.py) counts by its kind
    only: its quiet time ticks in the viewer from `since`. An upgrade's steps (`upgrade_mark`). A
    transfer through the relay in steps (`transfer_mark`), and the relay mark (`via_relay`). The node picked for it and the owner's answer (`pick_mark`).

    A waiting job's download before its slot (`ahead_mark`).

    Elapsed times are left out on purpose: viewers tick them locally from the timestamps.
    """
    return tuple(
        (j.get("job_id"), j.get("state"), j.get("outcome"), j.get("position"),
         j.get("worker"), j.get("started_at"), j.get("finished_at"),
         j.get("waiting_for"), tuple(j.get("can_run_on") or ()), left_mark(j), doing_mark(j),
         bool(j.get("paused")), bool(j.get("boost")), j.get("priority") or 0, j.get("moved"),
         j.get("place_reason"), (j.get("light") or {}).get("text"), j.get("place"), (j.get("looks") or {}).get("verdict"),
         (j.get("hold") or {}).get("quiet_since"), upgrade_mark(j), estimate_mark(j),
         transfer_mark(j.get("transfer")), j.get("via_relay"), pick_mark(j), ahead_mark(j))
        for j in jobs
    )


def pick_mark(job: dict[str, Any]) -> tuple[Any, ...] | None:
    """The node picked for a job (coordinator/picks.py): which, whose it is now, and which pick."""
    pick = job.get("pick")
    if not isinstance(pick, dict):
        return None
    return pick.get("node"), pick.get("only"), pick.get("state"), pick.get("at")


def estimate_mark(job: dict[str, Any]) -> tuple[Any, ...] | None:
    """What of a waiting row's estimate redraws a view (dashboard/estimates.py): its start and end
    to the minute, why there is none, who ahead is not known, whose end it waits for, the choices
    and the warning."""
    found = job.get("estimate")
    if not isinstance(found, dict):
        return None

    def minute(value: Any) -> int | None:
        return int(value // 60) if number(value) is not None else None

    return (minute(found.get("start_at")), minute(found.get("end_at")), found.get("none"),
            tuple(found.get("unknown_ahead") or ()), found.get("after"), found.get("late"), bool(found.get("likely_cancelled")),
            tuple((c.get("kind"), c.get("node"), minute(c.get("start_at")))
                  for c in found.get("choices") or () if isinstance(c, dict)))


TRANSFER_PCT_STEP = 2.0  # of a transfer's whole: 40 KB of 2 MB, a few seconds on a slow line
TRANSFER_BYTES_STEP = 256 * 1024  # of one with no whole
TRANSFER_QUIET_STEP_S = 15.0
TRANSFER_STALL_S = 30.0  # as the dashboard calls one stalled (web/src/lib/transfer.ts STALL_S)


def transfer_mark(transfer: Any) -> tuple[Any, ...] | None:
    """A transfer through the relay (coordinator/transfers.py) for a view's fingerprint: its kind
    and state, how far in steps, its resumes, and once quiet (stalled or dropped) for how long in
    steps, so "No bytes for 45 s" counts on; the speed waits for the next event."""
    if not isinstance(transfer, dict):
        return None
    done, total = number(transfer.get("bytes")), number(transfer.get("total"))
    if done is not None and total:
        amount: int | None = int(done / total * 100 // TRANSFER_PCT_STEP)
    else:
        amount = None if done is None else int(done // TRANSFER_BYTES_STEP)
    quiet = number(transfer.get("quiet_s")) or 0.0
    shown_quiet = transfer.get("state") == "dropped" or (
        transfer.get("state") == "moving" and quiet >= TRANSFER_STALL_S)
    return (transfer.get("kind"), transfer.get("state"), amount, transfer.get("resumes"),
            int(quiet // TRANSFER_QUIET_STEP_S) if shown_quiet else None)


def upgrade_mark(job: dict[str, Any]) -> tuple[Any, ...]:
    """An upgrade's steps, each started, ended and its result, so its card hears each one (M32.3)."""
    return tuple((row.get("stage"), row.get("finished_at") is not None, row.get("exit_code"))
                 for row in job.get("upgrade_steps") or ())


DOING_CPU_STEP = 10.0  # percent of one core; a finer change is not worth an event
DOWNLOAD_PCT_STEP = 5.0  # of a download's total
DOWNLOAD_BYTES_STEP = 4 * 1024 * 1024  # of one with no total
SILENT_STEP_S = 30.0  # of how long a step that gives no amount has said nothing
PROGRESS_PCT_STEP = 5  # of a running job's progress
PROGRESS_COUNT_STEP = 50  # tests, of a count with no percentage (common/progress.py, 5.)
OUTPUT_STEP_S = 5.0  # of when the last line came; the card's cursor blinks for 10 s


def doing_mark(job: dict[str, Any]) -> tuple[Any, ...] | None:
    """A card's stage, step and CPU in steps of DOING_CPU_STEP, its download, its progress
    in steps of PROGRESS_PCT_STEP with its source (coordinator/progress.py), and its wait for a
    core as the boosted line words it (common/boost_use.py `shown`), for a view's fingerprint.
    With no percentage the card has its Output row, so what it says counts too (`output_mark`)."""
    doing = job.get("doing")
    if not isinstance(doing, dict):
        return None
    cpu = number(doing.get("cpu_pct"))
    moved = doing.get("progress") if isinstance(doing.get("progress"), dict) else {}
    return (doing.get("stage"), doing.get("step"),
            None if cpu is None else int(cpu // DOING_CPU_STEP),
            download_mark(doing.get("download")), moved.get("source"),
            None if number(moved.get("pct")) is None else int(moved["pct"] // PROGRESS_PCT_STEP),
            None if number(moved.get("pct")) is not None or number(moved.get("done")) is None
            else int(moved["done"] // PROGRESS_COUNT_STEP),
            boost_use.shown(doing.get("cpu_waiting_pct")), doing.get("boost_reach"),
            doing.get("boost_outside"),
            output_mark(doing) if number(moved.get("pct")) is None else None)


def output_mark(doing: dict[str, Any]) -> tuple[Any, ...]:
    """The card's Output row (M33.9): the last line, and when it came in steps of OUTPUT_STEP_S,
    so a job that prints the same line again reads as fresh. A worker reports every 3 s, so a job
    that prints all the time redraws no more often than that."""
    at = number(doing.get("output_at"))
    return doing.get("last_line"), None if at is None else int(at // OUTPUT_STEP_S)


def download_mark(download: Any) -> tuple[Any, ...] | None:
    """What is downloading, how far in steps (DOWNLOAD_PCT_STEP of its total, else
    DOWNLOAD_BYTES_STEP), and whether it waits on the network or stalled; a finer change is not
    worth an event, and the card's rate waits for the next one."""
    if not isinstance(download, dict):
        return None
    done, total = number(download.get("done_bytes")), number(download.get("total_bytes"))
    if done is not None and total:
        amount: int | None = int(done / total * 100 // DOWNLOAD_PCT_STEP)
    else:
        amount = None if done is None else int(done // DOWNLOAD_BYTES_STEP)
    return (download.get("what"), download.get("name"), amount,
            download.get("waiting_on_network"), download.get("stalled"))


def ahead_mark(job: dict[str, Any]) -> tuple[Any, ...] | None:
    """A waiting job's download (coordinator/ahead.py): its state, how far in steps, and for a step that
    gives no amount what it said last and how long ago, in steps of SILENT_STEP_S."""
    ahead = job.get("ahead")
    if not isinstance(ahead, dict):
        return None
    got = ahead.get("download") if isinstance(ahead.get("download"), dict) else {}
    silent = got.get("what") == "step"
    return (ahead.get("state"), download_mark(got or None), got.get("last_line"),
            int((number(got.get("quiet_s")) or 0.0) // SILENT_STEP_S) if silent else None)


def left_mark(job: dict[str, Any]) -> tuple[Any, int] | None:
    """A waiting question's reason and whole minutes left, for a view's fingerprint."""
    view = job.get("question")
    if not isinstance(view, dict):
        return None
    return view.get("stop_reason"), int((number(view.get("left_s")) or 0.0) // 60)
