"""Whether this node reaches the internet, checked by the worker itself (design.md, Whether the
node reaches the internet; M33.16; the report's shape: common/internet.py).

Every 30 s, beside the loop (background.py), a TLS handshake with each host jobs depend on, all
at once, 5 s each at most in all (internet_probe.py): a few kilobytes a round, and no job waits
for it. After a round in which a host failed, the next comes 10 s later, so a loss shows within
about 25 s and never past a minute. A handshake, not a
bare connection, as a captive portal or a broken proxy accepts connections it cannot finish. A
host turns out only after two failed rounds in a row and back after one answer, so the state
does not flap. Check now on the dashboard (`internet_check` in a reply) and `mulebox machine
check` (`health_check`) start a round at once; `answers` counts the asks answered by a round that
started after them, and `boot` tells this run of the worker from the one before, whose count
started again.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from mulebox.common import internet
from mulebox.worker import background
from mulebox.worker.internet_probe import Answer, probe_all, reach

EVERY_S = 30.0
AGAIN_S = 10.0  # after a round with a failure: two failed rounds land well within a minute
CONFIRM = 2  # failed rounds in a row before a host counts as out

__all__ = ["Answer", "Watch", "reach"]


@dataclass
class Host:
    host: str
    use: str
    ok: bool | None = None  # confirmed: out after CONFIRM failed rounds
    fails: int = 0
    failed_at: float | None = None  # the first failure of the streak
    since: float | None = None
    ms: float | None = None
    error: str | None = None

    def answered(self, answer: Answer, now: float) -> None:
        good, self.ms, self.error = answer
        if good:
            if self.ok is not True:
                self.ok, self.since = True, now
            self.fails, self.failed_at = 0, None
            return
        self.fails += 1
        self.failed_at = self.failed_at or now
        if self.fails >= CONFIRM and self.ok is not False:
            self.ok, self.since = False, self.failed_at

    def view(self) -> dict[str, Any]:
        return {"host": self.host, "use": self.use, "ok": self.ok, "ms": self.ms,
                "error": self.error, "since": self.since}


def mirror_host(entry: Any) -> str | None:
    """The host of a mirror's address (`mirror.example.com:5000/hub`), or None."""
    return entry.partition("/")[0] or None if isinstance(entry, str) and entry else None


class Watch:
    """The rounds and what they found. `tick` each loop step; `report` for a claim or heartbeat."""

    def __init__(self, probe: Callable[[str], Answer] | None = None,
                 start: Callable[[Callable[[], None]], background.Task] = background.start_thread,
                 every_s: float = EVERY_S, boot: float | None = None) -> None:
        self._probe, self._start, self.every_s = probe, start, every_s
        self.boot = time.time() if boot is None else boot
        self.hosts = [Host(host, use) for host, use in internet.HOSTS]
        self.mirror: str | None = None
        self.task: background.Task | None = None
        self.found: list[tuple[str, Answer]] = []
        self.next_at, self.round = 0.0, 0
        self.asked = False  # an ask waits for the next round to start
        self.answering = False  # the round under way started after an ask
        self.answers = 0
        self.checked_at: float | None = None
        self.state, self.since = internet.UNKNOWN, None

    def follow(self, body: dict[str, Any] | None) -> None:
        """A coordinator's reply to a claim or heartbeat: the node's first mirror
        (`probe_mirror`, absent with none) and an ask to check now (`internet_check`, or
        `health_check` from `mulebox machine check`)."""
        body = body or {}
        mirror = mirror_host(body.get("probe_mirror"))
        if mirror != self.mirror:
            self.mirror = mirror
            kept = [h for h in self.hosts if h.use != internet.MIRROR]
            self.hosts = kept + ([Host(mirror, internet.MIRROR)] if mirror else [])
        if body.get("internet_check") or body.get("health_check"):
            self.asked = True

    def tick(self, now: float) -> None:
        task = self.task
        if task is not None and task.done:
            self.task = None
            self._take(now, task.error is None)
        if self.task is None and (self.asked or now >= self.next_at):
            self.answering, self.asked = self.answering or self.asked, False
            names = [h.host for h in self.hosts]
            self.task = self._start(lambda: self._round(names))

    def _round(self, names: list[str]) -> None:
        self.found = []
        self.found = probe_all(names, self._probe or reach)

    def _take(self, now: float, ran: bool) -> None:
        """A round's answers. A round that broke counts for nothing: the last report keeps its
        own time, so it turns stale rather than reading as fresh, and the next comes soon."""
        answers = dict(self.found) if ran else {}
        if not answers:
            self.next_at = now + AGAIN_S
            return
        for host in self.hosts:
            if host.host in answers:
                host.answered(answers[host.host], now)
        failed = any(not answer[0] for answer in answers.values())
        self.round += 1
        self.answers += int(self.answering)
        self.answering = False
        self.checked_at, self.next_at = now, now + (AGAIN_S if failed else self.every_s)
        state, since = internet.summary([h.view() for h in self.hosts])
        if state != self.state or self.since is None:
            self.state, self.since = state, since  # a partial outage keeps its start

    def report(self) -> dict[str, Any] | None:
        """The `internet` of a claim or heartbeat; None before the first round."""
        if self.checked_at is None:
            return None
        return {"state": self.state, "since": self.since, "checked_at": self.checked_at,
                "round": self.round, "answers": self.answers, "boot": self.boot,
                "every_s": self.every_s, "hosts": [h.view() for h in self.hosts]}

    def fields(self) -> dict[str, Any]:
        found = self.report()
        return {"internet": found} if found is not None else {}
