"""The worker's report of queued GitHub jobs for its runners in `jit` or `once` mode (M16.12).

`sync` runs with the worker's loop. Every POLL_S it reads, once per repository, the queued jobs
any of those runners could take (gh_poll.py) and sends the whole list (`gh_queue`); the
coordinator keeps them as rows waiting in GitHub's queue (coordinator/gh_waiting.py). Watch only
for now: the runners still listen as before, and nothing is granted. A coordinator that does not
announce `github-queue` in its reply is asked again only after OLD_COORDINATOR_S. A failed poll
or send is logged and tried again at the next round; it never touches a runner.
"""

from __future__ import annotations

import sys
import time
from collections.abc import Callable
from typing import Any

from mulebox.common.errors import MuleboxError
from mulebox.common.log import get_logger
from mulebox.common.protocol import MessageType
from mulebox.runners import jit, layout, runner_mode
from mulebox.runners.gh_poll import Poller, PollPaused
from mulebox.worker.link import CoordinatorLink, request
from mulebox.worker.paths import NodePaths

LOG = get_logger("runners.gh_watch")
POLL_S = 10.0
OLD_COORDINATOR_S = 3600.0
FEATURE = "github-queue"  # coordinator/gh_queue.py FEATURE


def os_label() -> str:
    return "macOS" if sys.platform == "darwin" else "Linux"


def watched(paths: NodePaths) -> dict[str, list[list[str]]]:
    """{repository: [labels of each watched runner]} for host runners in `jit` or `once`."""
    found: dict[str, list[list[str]]] = {}
    for folder in layout.runner_folders(paths):
        meta = layout.read_meta(folder)
        if meta.get("isolated") or meta.get("removing") or not isinstance(meta.get("repo"), str):
            continue
        if runner_mode.of(meta) == runner_mode.LISTEN:
            continue
        own = [label for label in meta.get("labels") or [] if isinstance(label, str)]
        found.setdefault(meta["repo"], []).append(
            ["self-hosted", os_label(), jit.arch_label(), *own])
    return found


class GhWatch:
    def __init__(self, worker: str, link: CoordinatorLink, paths: NodePaths, *,
                 poller: Poller | None = None,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.worker, self.link, self.paths = worker, link, paths
        self.poller = poller or Poller()
        self.clock = clock
        self.next_at = 0.0
        self.reported = False  # sent a non-empty list the coordinator still holds

    def sync(self) -> None:
        now = self.clock()
        if now < self.next_at:
            return
        self.next_at = now + POLL_S
        repos = watched(self.paths)
        if not repos and not self.reported:
            return
        jobs: list[dict[str, Any]] = []
        for repo, label_sets in repos.items():
            try:
                found = self.poller.queued_jobs(repo, {lbl for s in label_sets for lbl in s})
            except PollPaused as exc:
                LOG.warning("GitHub's queue of %s not read: %s", repo, exc)
                found = self.poller.last.get(repo, [])
            except MuleboxError as exc:
                LOG.warning("GitHub's queue of %s not read: %s", repo, exc)
                found = self.poller.last.get(repo, [])
            jobs += [job for job in found
                     if any(_fits(job, labels) for labels in label_sets)]
        self._send(jobs)

    def _send(self, jobs: list[dict[str, Any]]) -> None:
        try:
            reply = self.link.call(request(MessageType.GH_QUEUE, worker=self.worker, jobs=jobs))
        except (MuleboxError, OSError) as exc:
            LOG.warning("could not report GitHub's queue: %s", exc)
            return
        if FEATURE not in (reply.body.get("features") or []):
            LOG.info("the coordinator keeps no rows of GitHub's queue; asked again in an hour")
            self.next_at = self.clock() + OLD_COORDINATOR_S
            return
        self.reported = bool(jobs)


def _fits(job: dict[str, Any], labels: list[str]) -> bool:
    have = {label.lower() for label in labels}
    return all(str(w).lower() in have for w in job.get("labels") or [])
