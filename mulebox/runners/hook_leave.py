"""A started hook leaving the line: its own reservation, or one an earlier job left (M16.15).

`let_go` ends the hook's own reservation and removes the runner's reservation file, when the
started hook fails the job (no completed hook runs then). `give_up_earlier` ends a reservation the
runner's file still names from an earlier job, as a new job's hook reserves: a runner runs one
job at a time, so that job's hook is gone (GitHub cancelled it while it waited, and its runner
went straight on to the next job, which supervise.py would take for the old one still running),
and its row must not hold the line. A reservation that already ended is refused and left as is;
a lost link is raised, so the hook retries before its file forgets the earlier job.
"""

from __future__ import annotations

from collections.abc import Callable

from mulebox.common.errors import MuleboxError
from mulebox.common.log import get_logger
from mulebox.common.protocol import MessageType, Outcome
from mulebox.runners import reservation_file
from mulebox.worker.link import CoordinatorLink, LinkError, request
from mulebox.worker.paths import NodePaths

LOG = get_logger("runners.hook_leave")


def let_go(link: CoordinatorLink, paths: NodePaths, runner: str, job_id: str,
           outcome: Outcome) -> None:
    """End the reservation and remove its file, from a started hook that fails the job; a file
    that still names an earlier job is kept, so the next hook ends that one."""
    try:
        link.call(request(MessageType.RELEASE, job_id=job_id, outcome=outcome.value))
        if reservation_file.read(paths, runner) == job_id:
            reservation_file.remove(paths, runner)
    except (MuleboxError, OSError) as exc:
        LOG.warning("could not end reservation %s: %s", job_id, exc)


def give_up_earlier(link: CoordinatorLink, paths: NodePaths, runner: str, job_id: str,
                    say: Callable[[str], None]) -> None:
    """End the reservation an earlier job left in the runner's file, if it is not `job_id`."""
    earlier = reservation_file.read(paths, runner)
    if earlier is None or earlier == job_id:
        return
    try:
        reply = link.call(request(MessageType.RELEASE, job_id=earlier,
                                  outcome=Outcome.INTERRUPTED.value))
    except LinkError:
        raise  # the hook retries, and keeps the file naming the earlier job until then
    except (MuleboxError, OSError) as exc:  # supervision ends it once the runner is idle
        LOG.warning("could not end the earlier reservation %s: %s", earlier, exc)
        return
    if reply.type is not MessageType.ERROR:
        say(f"an earlier run's reservation on this runner ({earlier}) left the line")
