"""Starting the waiter of an upgrade to a signed release when the coordinator hands its row out
with a claim's or heartbeat's reply (`release_upgrades`, coordinator/upgrade_release.py, M27.20).

The waiter (`mulebox upgrade-fetch`, upgrade_fetch.py) runs apart, as `upgrade-queue` starts
`upgrade-wait`, so it outlives the worker's restart in the install. One per row: a row already
started by this worker is skipped, and after a worker restart a row whose bundle lock is held
has its waiter still running. A waiter that finds the lock taken ends at once.
"""

from __future__ import annotations

import fcntl
from pathlib import Path
from typing import Any

from mulebox.common.errors import MuleboxError
from mulebox.common.ids import is_valid_id
from mulebox.common.log import get_logger
from mulebox.common.upgrade_release_feature import REPLY_FIELD, version_tuple
from mulebox.services.manager import for_platform
from mulebox.worker import upgrade_left
from mulebox.worker.upgrade_fetch import folder_name

LOG = get_logger("worker.upgrades")


def waiter_runs(bundle: Path) -> bool:
    """Whether a waiter holds this bundle's lock now."""
    lock = bundle / upgrade_left.LOCK
    if not lock.is_file():
        return False
    with lock.open("a") as held:
        try:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return True
        fcntl.flock(held, fcntl.LOCK_UN)
    return False


def take(reply: dict[str, Any], upgrades: Path, started: set[str], program: str,
         detach: Any = None) -> list[str]:
    """Start a waiter for each row handed out and not yet started; the job ids started."""
    begun = []
    for item in reply.get(REPLY_FIELD) or ():
        job_id = item.get("job_id") if isinstance(item, dict) else None
        version = item.get("version") if isinstance(item, dict) else None
        if not (isinstance(job_id, str) and is_valid_id(job_id, "job")
                and version_tuple(version) is not None) or job_id in started:
            continue
        started.add(job_id)
        if waiter_runs(upgrades / folder_name(job_id)):
            continue
        try:
            (detach or for_platform().detach)(f"mulebox-upgrade-{job_id.lower()}",
                                              [program, "upgrade-fetch", job_id,
                                               "--version", version])
        except MuleboxError as exc:
            LOG.warning("could not start the upgrade to %s (%s): %s", version, job_id, exc)
            started.discard(job_id)  # the next hand-out tries again
            continue
        LOG.info("upgrade to %s (%s): its waiter started", version, job_id)
        begun.append(job_id)
    return begun
