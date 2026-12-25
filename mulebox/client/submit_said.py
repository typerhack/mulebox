"""What `mulebox check` and `run` say around a job (submit.py): what it goes without, that it was
left running, why an earlier result failed, that files changed since."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from mulebox.client import json_end, log_read, report, summary
from mulebox.client.snapshot import current_fingerprint
from mulebox.common.config import ProjectConfig
from mulebox.common.errors import MuleboxError

if TYPE_CHECKING:
    from mulebox.client.submit import Streams


def left_out(names: Sequence[str]) -> str:
    """The notice for `env:` entries a job goes without. Only a job with containers or ports of
    its own gets it: one with neither has nothing such an entry could point to (issue #9)."""
    what = f"env: {names[0]} is" if len(names) == 1 else f"env: {', '.join(names)} are"
    return (f"note: {what} not set for this job, as it does not run the service or `ports:` "
            "entry that gives that port; only a command that needs that address would notice")


def left_running(job_id: str, io: Streams) -> None:
    io.out.write(f"{job_id}\n")
    io.out.flush()
    report.status(io.err, f"job {job_id} runs on without this client, and finishes even if "
                  f"you go away. Its output and result, once it ends: mulebox wait {job_id}, in "
                  "the background; the next mulebox command here tells its result too")


def why_it_failed(remote: Any, job_id: str, already: dict[str, Any], io: Streams) -> None:
    """The failure summary of an earlier result given back, so nobody has to ask for it."""
    if not summary.wanted(already):
        return
    try:
        tail = log_read.tail_of(remote, job_id, already)
    except (MuleboxError, OSError):
        tail = summary.LogTail()  # the result stands; the summary still names the whole log
    lines = summary.render(job_id, already, summary.relevant_lines(tail))
    json_end.record(summary=lines)
    for line in lines:
        report.status(io.err, line)


def stale_check(root: Path, project: ProjectConfig, fingerprint: str, io: Streams) -> None:
    """Warn when the project's files are no longer the ones the job ran on."""
    try:
        changed = current_fingerprint(root, project.exclude, project.ignore_changes) != fingerprint
    except Exception:  # the result stands; only the staleness is unknown
        changed = False
    if changed:
        json_end.record(stale=True)
        report.status(
            io.err,
            "warning: files changed since the snapshot was taken; this result is stale "
            "(it is for the files as they were at submission). Run the job again.",
        )
