"""The worker's report of queued GitHub jobs for its runners in `jit` or `once` mode (M16.12).

`sync` runs with the worker's loop. Every POLL_S it reads, once per repository, the queued jobs
any of those runners could take (gh_poll.py) and sends the whole list (`gh_queue`); the
coordinator keeps them as rows waiting in GitHub's queue (coordinator/gh_waiting.py). A job a
`jit` or `once` runner fits names that runner (and its size), and gets a row in the line
(coordinator/gh_rows.py); the reply names the slots granted to this worker, and each new one
gets a just-in-time runner (jit_host.py) or a `--once` round of the runner (once_host.py).

A coordinator that does not announce `github-queue` is asked again only after OLD_COORDINATOR_S;
one without `github-grants` gets no runner names, so it makes no rows. A runner whose
just-in-time runner could not be made names nothing for FAILED_S. A failed poll or send is
logged and tried again at the next round.
"""

from __future__ import annotations

import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from mulebox.common.errors import MuleboxError
from mulebox.common.log import get_logger
from mulebox.common.protocol import MessageType, Outcome
from mulebox.runners import jit, jit_host, layout, once_host, runner_mode, runner_size
from mulebox.runners.gh_poll import Poller, PollPaused
from mulebox.services.base import Manager
from mulebox.worker.link import CoordinatorLink, request
from mulebox.worker.paths import NodePaths

LOG = get_logger("runners.gh_watch")
POLL_S = 10.0
OLD_COORDINATOR_S = 3600.0
FEATURE = "github-queue"  # coordinator/gh_queue.py FEATURE
GRANTS = "github-grants"  # coordinator/gh_queue.py GRANTS
FAILED_S = 300.0
TEND_S = 5.0


def os_label() -> str:
    return "macOS" if sys.platform == "darwin" else "Linux"


@dataclass(frozen=True)
class Watched:
    name: str
    mode: str
    labels: list[str]  # all of them: GitHub's own and the runner's
    own: list[str]  # the runner's own, for a just-in-time runner made for it
    size: dict[str, Any] | None


def watched(paths: NodePaths) -> dict[str, list[Watched]]:
    """{repository: its watched runners} for host runners in `jit` or `once`."""
    found: dict[str, list[Watched]] = {}
    for folder in layout.runner_folders(paths):
        meta = layout.read_meta(folder)
        if meta.get("isolated") or meta.get("removing") or not isinstance(meta.get("repo"), str):
            continue
        mode = runner_mode.of(meta)
        if mode == runner_mode.LISTEN:
            continue
        own = [label for label in meta.get("labels") or [] if isinstance(label, str)]
        found.setdefault(meta["repo"], []).append(Watched(
            folder.name, mode, ["self-hosted", os_label(), jit.arch_label(), *own], own,
            runner_size.of(folder)))
    return found


class GhWatch:
    def __init__(self, worker: str, link: CoordinatorLink, paths: NodePaths,
                 services: Manager | None = None, *, poller: Poller | None = None,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.worker, self.link, self.paths, self.services = worker, link, paths, services
        self.poller = poller or Poller()
        self.clock = clock
        self.next_at = self.next_tend = 0.0
        self.reported = False  # sent a non-empty list the coordinator still holds
        self.grants_known = False  # the coordinator announced `github-grants`
        self.failed: dict[str, float] = {}  # runner: until when it names nothing
        self.runners: dict[str, Watched] = {}
        self.pending: set[str] = set()  # granted to a `once` runner whose last round is ending

    def sync(self) -> None:
        now = self.clock()
        self._tend(now)
        if now < self.next_at:
            return
        self.next_at = now + POLL_S
        repos = watched(self.paths)
        self.runners = {r.name: r for runners in repos.values() for r in runners}
        if not repos and not self.reported:
            return
        jobs: list[dict[str, Any]] = []
        for repo, runners in repos.items():
            try:
                found = self.poller.queued_jobs(repo, {lbl for r in runners for lbl in r.labels})
            except PollPaused as exc:
                LOG.warning("GitHub's queue of %s not read: %s", repo, exc)
                found = self.poller.last.get(repo, [])
            except MuleboxError as exc:
                LOG.warning("GitHub's queue of %s not read: %s", repo, exc)
                found = self.poller.last.get(repo, [])
            named: dict[str, int] = {}
            for job in found:
                fits = [r for r in runners if _fits(job, r.labels)]
                if not fits:
                    continue
                ready = [r for r in fits if self.failed.get(r.name, 0.0) <= now] or fits
                fit = min(ready, key=lambda r: named.get(r.name, 0))  # spread over the runners
                named[fit.name] = named.get(fit.name, 0) + 1
                jobs.append(self._named(job, fit, now))
        self._send(jobs)

    def _named(self, job: dict[str, Any], runner: Watched, now: float) -> dict[str, Any]:
        """The job with the `jit` runner that takes it, when the coordinator grants slots."""
        if runner.mode not in (runner_mode.JIT, runner_mode.ONCE) or not self.grants_known \
                or self.services is None \
                or self.failed.get(runner.name, 0.0) > now:
            return job
        return {**job, "runner": runner.name, **({"size": runner.size} if runner.size else {})}

    def _send(self, jobs: list[dict[str, Any]]) -> None:
        try:
            held = sorted(jit_host.grants(self.paths) | once_host.grants(self.paths)
                          | self.pending) if self.services is not None else []
            reply = self.link.call(request(MessageType.GH_QUEUE, worker=self.worker, jobs=jobs,
                                           held=held))
        except (MuleboxError, OSError) as exc:
            LOG.warning("could not report GitHub's queue: %s", exc)
            return
        features = reply.body.get("features") or []
        if FEATURE not in features:
            LOG.info("the coordinator keeps no rows of GitHub's queue; asked again in an hour")
            self.next_at = self.clock() + OLD_COORDINATOR_S
            return
        self.reported = bool(jobs)
        self.grants_known = GRANTS in features
        self._start(reply.body.get("grants") or [])

    def _start(self, granted: list[Any]) -> None:
        if self.services is None:
            return
        have = jit_host.grants(self.paths) | once_host.grants(self.paths)
        self.pending &= {str(g.get("job_id")) for g in granted if isinstance(g, dict)}
        for grant in granted:
            if not isinstance(grant, dict) or grant.get("job_id") in have:
                continue
            runner = self.runners.get(str(grant.get("runner")))
            if runner is None or runner.mode == runner_mode.LISTEN:
                self._give_back(str(grant.get("job_id")))  # removed, or listening again
                continue
            size = grant.get("size") if isinstance(grant.get("size"), dict) else None
            try:
                if runner.mode == runner_mode.ONCE:
                    once_host.start(self.paths, self.services, runner.name, str(grant["job_id"]))
                    self.pending.discard(str(grant["job_id"]))
                else:
                    jit_host.make(self.paths, self.services, runner.name, str(grant["job_id"]),
                                  str(grant.get("repo")), runner.own, os_label(), size=size)
            except once_host.RoundBusy:
                self.pending.add(str(grant["job_id"]))  # kept, and tried again next report
            except (MuleboxError, OSError, ValueError) as exc:
                self.pending.discard(str(grant["job_id"]))
                LOG.warning("no runner for slot %s of %s: %s; it names no job for %.0f s",
                            grant["job_id"], runner.name, exc, FAILED_S)
                self.failed[runner.name] = self.clock() + FAILED_S
                self._give_back(str(grant["job_id"]))
                if runner.mode == runner_mode.ONCE:  # `once` is the owner's try: listen again
                    once_host.fall_back(self.paths, self.services, runner.name, str(exc))

    def _give_back(self, job_id: str) -> None:
        try:
            self.link.call(request(MessageType.RELEASE, job_id=job_id,
                                   outcome=Outcome.CANCELLED.value))
        except (MuleboxError, OSError) as exc:
            LOG.warning("could not give back slot %s: %s; its lease ends it", job_id, exc)

    def _tend(self, now: float) -> None:
        if self.services is None or now < self.next_tend:
            return
        self.next_tend = now + TEND_S
        for tend in (jit_host.tend, once_host.tend):
            try:
                tend(self.paths, self.services, self.link)
            except (MuleboxError, OSError) as exc:
                LOG.warning("could not tend runners (%s): %s", tend.__module__, exc)


def _fits(job: dict[str, Any], labels: list[str]) -> bool:
    have = {label.lower() for label in labels}
    return all(str(w).lower() in have for w in job.get("labels") or [])
