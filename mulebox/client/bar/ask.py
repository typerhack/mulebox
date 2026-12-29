"""One try at the node for a bar: what it answered, as `Facts`, cleaned (text.py) and ready to keep.

A node that knows it answers a `queue` with `bar: true` in one reply (coordinator/bar.py). An older one
ignores the word and sends its plain queue; the rest is then asked for as every older client asks:
`machines`, `asks` and the paused projects every REST_S, and `status` once for each running job
shown, for its usual time. What such a node cannot say is named in `lacks`.

Any failure is raised as it came: the caller counts it as a missed try.
"""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field, replace
from functools import partial
from typing import Any

from mulebox.client import dev_machine, remote_state, route
from mulebox.client.bar import standing
from mulebox.client.bar.text import argument, clean, counted
from mulebox.client.remote import CoordinatorError, Remote, request
from mulebox.common import status
from mulebox.common.config import ClientConfig
from mulebox.common.protocol import Message, MessageType
from mulebox.common.status import number

FEATURE = "queue-watch"  # coordinator/bar.py FEATURE
CALL_TIMEOUT_S = 15.0  # a bar's try that takes longer is a miss; the next one starts afresh
FINISHED = 20
SHOWN = 3  # running jobs an older node is asked the usual time of
REST_S = 30.0
AWAY_S = 60.0
PASSWORD_ASK_S = 7 * 86400.0  # coordinator/password_ask.py SHOWN_S
MAX_ROWS = 50
HOLD, JOB, RUNNER, UPGRADE = "hold", "job", "runner", "upgrade"


@dataclass
class Facts:
    """What the node said, at `at` (this dev machine's clock)."""

    target: str
    at: float
    via: str  # lan or relay
    node_version: str | None = None
    running: list[dict[str, Any]] = field(default_factory=list)
    running_count: int | None = None  # all of them, where `running` was cut
    waiting: int = 0
    queued: list[dict[str, Any]] = field(default_factory=list)  # the waiting jobs, in the line's order
    next_start_s: float | None = None
    finished: list[dict[str, Any]] = field(default_factory=list)  # this dev machine's, newest first
    nodes: list[dict[str, Any]] = field(default_factory=list)
    needs: list[dict[str, Any]] = field(default_factory=list)  # asks and pauses
    off: dict[str, Any] | None = None  # `mulebox off` on the node with the queue (standing.mark)
    away_until: float | None = None
    projects: list[str] | None = None  # from away: the ones the node shows
    dashboard: str | None = None
    logo: str | None = None  # the one picked for this mulebox, a letter
    show_count: bool | None = None  # the number of running jobs beside the icon
    lacks: list[str] = field(default_factory=list)
    watch: bool = False  # the node can stream (`queue_watch`)

    def kept(self) -> dict[str, Any]:
        return asdict(self)


def _time(value: Any) -> int | None:
    found = number(value)
    return None if found is None else int(found)


def _dicts(value: Any) -> list[dict[str, Any]]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _list(value: Any) -> list[dict[str, Any]]:
    return _dicts(value)[:MAX_ROWS]


def _running(job: dict[str, Any]) -> dict[str, Any]:
    ours = job.get("kind", JOB) == JOB  # no key stops a GitHub run or an upgrade, whatever a node says
    return {"job_id": argument(job.get("job_id")) or "", "project": clean(job.get("project")),
            "job": clean(job.get("job")), "branch": clean(job.get("branch")) or None,
            "node": clean(job.get("worker")) or None, "started_at": _time(job.get("started_at")),
            "usual_s": number(job.get("usual_s")), "mine": job.get("mine") is True,
            "count": counted(job.get("count")), "upgrade": job.get("kind") == UPGRADE and job.get("job") == UPGRADE,
            "may_cancel": False if not ours else job["may_cancel"] if isinstance(job.get("may_cancel"), bool)
            else None}


def _ahead(job: dict[str, Any]) -> dict[str, Any] | None:
    """How a waiting job's download goes (M16.22); None from an older node, or with nothing to say."""
    found = job.get("ahead")
    if not isinstance(found, dict) or found.get("state") not in ("downloading", "waiting", "ready", "failed"):
        return None
    percent = number(found.get("percent"))
    return {"state": found["state"], "percent": int(percent) if percent is not None and 0 <= percent <= 100 else None}


def _queued(job: dict[str, Any]) -> dict[str, Any]:
    """A waiting job; `start_s`, from the facts' time, null where the node cannot tell."""
    guess = job.get("estimate")
    return {"job_id": argument(job.get("job_id")) or "", "project": clean(job.get("project")),
            "job": clean(job.get("job")), "branch": clean(job.get("branch")) or None, "mine": job.get("mine") is True,
            "node": clean(job.get("worker")) or None, "upgrade": job.get("kind") == UPGRADE and job.get("job") == UPGRADE,
            "start_s": number(guess.get("start_s")) if isinstance(guess, dict) else None, "ahead": _ahead(job)}


def _finished(job: dict[str, Any]) -> dict[str, Any]:
    """`same` tells the jobs of one project, name and branch by their whole names, which are cut
    for the eye; `finished_at` keeps its fraction, for which of two ended last (keep.py). Neither
    is printed so (status.py)."""
    names = json.dumps([job.get("project"), job.get("job"), job.get("branch")])
    code = job.get("exit_code")
    return {"job_id": argument(job.get("job_id")) or "", "project": clean(job.get("project")),
            "job": clean(job.get("job")), "branch": clean(job.get("branch")) or None, "outcome": clean(status.outcome_of(job)),
            "finished_at": number(job.get("finished_at")),
            "same": hashlib.sha256(names.encode()).hexdigest()[:32],
            "exit_code": code if isinstance(code, int) else None}


def _node(row: dict[str, Any], busy: int | None) -> dict[str, Any]:
    slots = row.get("slots")
    return {"name": clean(row.get("worker")), "id": argument(row.get("worker")), "online": row.get("online") is True,
            "slots": slots if isinstance(slots, int) else None, "busy": busy,
            "paused": row.get("draining") is True, "off": standing.of_node(row)}


def _pause(what: str, note: Any, name: Any, **more: Any) -> dict[str, Any]:
    """`name` is shown cut (`node` or `project`); `id` is all of it, for the command that resumes."""
    return {"kind": "paused", "what": what, **standing.noted(note), what: clean(name), "id": argument(name), **more}


def _needs(workers: list[dict[str, Any]], asks: list[dict[str, Any]],
           paused: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The asks, then the paused nodes and projects."""
    out = [{"kind": "ask", "what": clean(ask.get("what") or "space"),
            "node": clean(ask.get("node")) or None, "value": clean(ask.get("value")) or None,
            "project": clean(ask.get("project")) or None,
            "at": _time(ask.get("at") or ask.get("asked_at"))} for ask in asks]
    out += [_pause("node", row.get("drain_note"), row.get("worker"), off=standing.of_node(row))
            for row in workers if row.get("draining") is True]
    out += [_pause("project", row.get("note"), row.get("project"), until=number(row.get("until"))) for row in paused]
    return out


def facts_of(body: dict[str, Any], rest: dict[str, Any], *, target: str, via: str, at: float,
             lacks: list[str]) -> Facts:
    """`body` is a queue reply; `rest` its `bar`, or the same put together from an older node."""
    jobs, workers = _dicts(body.get("jobs")), _list(rest.get("workers"))
    parts = {name: rows for name, rows in status.sections(jobs)}
    running = [j for j in parts["running"] if j.get("kind") != HOLD]
    waiting = [j for j in parts["queued"] if j.get("kind") != HOLD]
    queued = [_queued(j) for j in waiting]
    starts = [j["start_s"] for j in queued if j["start_s"] is not None]
    where = body.get("dashboard")
    where = where.get("url") if isinstance(where, dict) else None
    projects, off = rest.get("projects"), standing.mark(body, target)
    nodes = [_node(row, row.get("busy") if isinstance(row.get("busy"), int) else None) for row in workers]
    needs, nodes = standing.merged(_needs(workers, _list(rest.get("asks")), _list(rest.get("projects_paused"))), nodes, off)
    if standing.stopped(nodes, off):  # whatever the node reckoned
        queued, starts = [{**job, "start_s": None} for job in queued], []
    return Facts(
        target=target, at=at, via=via, node_version=clean(rest.get("version")) or None,
        running=[_running(j) for j in running[:MAX_ROWS]], running_count=len(running),
        waiting=len(waiting), queued=queued[:MAX_ROWS], next_start_s=min(starts) if starts else None,
        finished=[_finished(j) for j in parts["recent"]
                  if j.get("mine") is True and j.get("kind") in (None, JOB)][:FINISHED],
        nodes=nodes, needs=needs, off=off,
        away_until=number(rest.get("away_until")),
        projects=[clean(p) for p in projects][:MAX_ROWS] if isinstance(projects, list) else None,
        dashboard=clean(where, 200) if isinstance(where, str) and via == "lan" else None,
        logo=argument(rest.get("logo")),
        show_count=c if isinstance(c := rest.get("show_count"), bool) else None, lacks=lacks, watch=FEATURE in (body.get("features") or ()))


class Asker:
    """The node, asked again and again; keeps what an older node need not be asked each time."""

    def __init__(self, config: ClientConfig, clock: Callable[[], float] = time.time,
                 connect: Callable[[ClientConfig], Remote] = Remote) -> None:
        self.config, self.clock, self.connect = config, clock, connect
        self.target = config.coordinator
        self._remote: Remote | None = None
        self._usual: dict[str, float | None] = {}
        self._rest: dict[str, Any] = {}
        self._rest_at = self._away_at = self._chosen_at = 0.0
        self._away: dict[str, Any] = {}

    @property
    def via(self) -> str:
        return "relay" if self._remote is not None and self._remote.route.relay else "lan"

    def afresh(self) -> None:
        """Choose the way again at the next try: the last one failed, or this machine slept and may
        be elsewhere now."""
        self._remote, self._rest_at, self._away_at = None, 0.0, 0.0
        route.answers_at_home.cache_clear()

    def remote(self) -> Remote:
        now = self.clock()
        if self._remote is not None and self.via == "relay" and now - self._chosen_at > 300:
            self.afresh()  # it may be home again
        if self._remote is None:
            self._remote, self._chosen_at = self.connect(self.config), now
            self._remote.call_timeout_s = CALL_TIMEOUT_S
        return self._remote

    def ask(self) -> Facts:
        try:
            return self._ask()
        except Exception:
            self.afresh()
            raise

    def words(self) -> dict[str, Any]:
        """What a `queue` or `queue_watch` request says of who asks."""
        return {"client": dev_machine.said()["client"]}

    def _ask(self) -> Facts:
        remote, now = self.remote(), self.clock()
        away = now - self._away_at >= AWAY_S  # it costs the node a program: once a minute
        body = remote.call(request(MessageType.QUEUE, limit=FINISHED, bar=True, **self.words(),
                                   **({"away": True} if away else {}))).body
        if isinstance(body.get("bar"), dict):
            if away:
                self._away_at = now
                self._away = {k: v for k, v in body["bar"].items() if k == "away_until"}
            return self.told(body)
        return self._from_older(remote, body, now)

    def told(self, body: dict[str, Any]) -> Facts:
        """Facts from a newer node's reply, a line of its stream included."""
        rest = {**self._away, **body["bar"]}
        lacks = [] if "away_until" in rest else ["away_until"]
        facts = facts_of(body, rest, target=self.target, via=self.via, at=self.clock(), lacks=lacks)
        if self.config.here == "worker":  # its key may ask the queue, not hold it open
            return replace(facts, watch=False)
        return facts

    def _from_older(self, remote: Remote, body: dict[str, Any], now: float) -> Facts:
        lacks = ["watch", "away_until"]
        jobs = [dict(j) for j in _dicts(body.get("jobs"))]
        me = dev_machine.said()["client"]
        names = {me, self.config.device_name} - {None}
        for job in jobs:  # it does not say itself: the names are all there is
            job["mine"] = job.get("kind") in (None, JOB) and job.get("client") in names
        running = [j for j in jobs if j.get("state") in status.ACTIVE]
        shown = [j for j in running if j.get("kind") != HOLD][:SHOWN]
        # Each question is an ssh and a program's start on the node: at home all at once, as a
        # click waits for them; through the relay one by one, as a device has few sessions.
        with ThreadPoolExecutor(1 if self.via == "relay" else 6) as pool:
            lengths = pool.map(partial(self._usual_of, remote), [str(j.get("job_id")) for j in shown])
            if now - self._rest_at >= REST_S:
                self._rest = self._read_rest(remote, pool)
                self._rest_at = now
            for job, usual_s in zip(shown, lengths):
                job["usual_s"] = usual_s
        self._usual = {j: s for j, s in self._usual.items()
                       if j in {str(r.get("job_id")) for r in running}}
        rest = dict(self._rest)
        rest["workers"] = [{**row, "busy": self._busy(row, running)}
                           for row in _list(rest.get("workers"))]
        paused = rest.pop("paused") or {}
        ends, notes = paused.get("paused") or {}, paused.get("notes") or {}
        rest["projects_paused"] = [{"project": p, "until": ends[p], "note": notes.get(p)}
                                   for p in sorted(ends)]
        lacks += [name for name, missing in (("asks", rest.get("asks") is None),
                                             ("paused_projects", not paused)) if missing]
        if self.via == "relay":
            rest["projects"] = (remote_state.read() or {}).get("projects")
        return facts_of({**body, "jobs": jobs}, rest, target=self.target, via=self.via,
                        at=self.clock(), lacks=lacks)

    def _read_rest(self, remote: Remote, pool: ThreadPoolExecutor) -> dict[str, Any]:
        """The nodes, the asks and the paused projects, which change seldom."""
        machines = pool.submit(remote.call, request(MessageType.MACHINES))
        asks = pool.submit(self._asks, remote)
        paused = pool.submit(self._optional, remote, MessageType.PROJECT_PAUSE, None,
                             action="list") if self.via == "lan" else None
        said = machines.result().body
        return {"version": said.get("version"), "workers": said.get("workers"),
                "asks": asks.result(), "paused": paused.result() if paused else None}

    def _asks(self, remote: Remote) -> list[dict[str, Any]] | None:
        """The requests for space, and an agent's that the owner sets the dashboard's password,
        which a device from away may not read and a node before 1.182 does not know."""
        body = self._optional(remote, MessageType.ASKS, None, action="password_read",
                              history=1) if self.via == "lan" else None
        if body is None:
            return self._optional(remote, MessageType.ASKS, "asks", action="read", history=1)
        asks, password = _list(body.get("asks")), body.get("password_ask")
        if isinstance(password, dict) and password.get("state") == "waiting" and (
                (number(password.get("asked_at")) or 0) > self.clock() - PASSWORD_ASK_S):
            asks.append({"what": "password", "at": password["asked_at"]})
        return asks

    def _busy(self, row: dict[str, Any], running: list[dict[str, Any]]) -> int | None:
        if self.via == "relay":
            return None  # the others' jobs are not shown there
        held = sum(1 for j in running if j.get("worker") == row.get("worker")
                   and j.get("kind") != HOLD and not (j.get("light") or {}).get("light"))
        return min(held, row["slots"]) if isinstance(row.get("slots"), int) else held

    def _optional(self, remote: Remote, kind: MessageType, key: str | None, **body: Any) -> Any:
        """A reply the bar can do without, None from a node that refuses or does not know it."""
        try:
            found = remote.call(request(kind, **body)).body
        except CoordinatorError:
            return None
        return found if key is None else found.get(key)

    def _usual_of(self, remote: Remote, job_id: str) -> float | None:
        if job_id not in self._usual:
            try:
                found = remote.call(request(MessageType.STATUS, job_id=job_id)).body.get("usual")
            except CoordinatorError:  # it ended and went meanwhile
                found = None
            self._usual[job_id] = number(found.get("job_s")) if isinstance(found, dict) else None
        return self._usual[job_id]

    def watch_request(self) -> Message:
        return request(MessageType.QUEUE_WATCH, **self.words())
