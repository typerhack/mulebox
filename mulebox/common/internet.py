"""Whether a node reaches the internet, as its worker reports it, read the same way by worker,
coordinator, dashboard and client (design.md, Whether the node reaches the internet; M33.16).

A worker checks a few hosts jobs depend on every 30 s in the background (worker/internet.py)
and sends `internet` with every claim and heartbeat:

    {"state": "partly", "since": 1766225000.0, "checked_at": 1766225400.0, "round": 41,
     "every_s": 30,
     "hosts": [{"host": "registry-1.docker.io", "use": "docker-hub", "ok": false, "ms": null,
                "error": "no answer", "since": 1766225000.0}, ...]}

`state`: connected (every host answers), out (none does), partly (some do), unknown (none known
yet). A host's `ok` is confirmed: it turns false only after two failed rounds in a row, so one
lost packet never says "no internet"; null until its first answer. `ms` and `error` are of the
last round. `round` counts the rounds; `answers` the asks to check now answered by a round that
started after them, and `boot` when this run of the worker started, so Check now can tell a
fresh answer across a restart that started the count again. `since` is when the state began: a
partial outage keeps its start while it stays partial. A worker older than 1.150 sends nothing,
which every reader takes as not known.
"""

from __future__ import annotations

import time
from typing import Any

CONNECTED, OUT, PARTLY, UNKNOWN = "connected", "out", "partly", "unknown"
STATES = (CONNECTED, OUT, PARTLY, UNKNOWN)
# The hosts every node checks, and what a job wants each for.
HOSTS = (("registry-1.docker.io", "docker-hub"), ("pypi.org", "pypi"),
         ("registry.npmjs.org", "npm"), ("github.com", "github"))
MIRROR = "mirror"  # the first Docker mirror of the node's list, when it has one (M16.17)
USES = {"docker-hub": "Docker Hub", "pypi": "PyPI", "npm": "npm", "github": "GitHub",
        MIRROR: "the Docker mirror"}
STALE_S = 90.0  # a report older than this says nothing about now
MAX_HOSTS = 8
MAX_TEXT = 120


def _number(value: Any) -> float | None:
    ok = isinstance(value, (int, float)) and not isinstance(value, bool)
    return float(value) if ok else None


def _host(item: Any) -> dict[str, Any] | None:
    if not isinstance(item, dict):
        return None
    host, use = item.get("host"), item.get("use")
    if not isinstance(host, str) or not host or len(host) > 253:
        return None
    ok, error = item.get("ok"), item.get("error")
    return {"host": host, "use": use if isinstance(use, str) and use in USES else "other",
            "ok": ok if isinstance(ok, bool) else None, "ms": _number(item.get("ms")),
            "error": error[:MAX_TEXT] if isinstance(error, str) and error else None,
            "since": _number(item.get("since"))}


def _count(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0


def checked(value: Any) -> dict[str, Any] | None:
    """A well-formed report, or None for a missing or broken one; a broken field is dropped. It
    never raises: it is read while the coordinator handles a claim or heartbeat."""
    try:
        if not isinstance(value, dict) or value.get("state") not in STATES:
            return None
        listed = value.get("hosts")
        listed = listed[:MAX_HOSTS] if isinstance(listed, list) else []
        return {"state": value["state"], "since": _number(value.get("since")),
                "checked_at": _number(value.get("checked_at")),
                "round": _count(value.get("round")), "answers": _count(value.get("answers")),
                "boot": _number(value.get("boot")), "every_s": _number(value.get("every_s")),
                "hosts": [h for h in map(_host, listed) if h is not None]}
    except Exception:  # never a claim or heartbeat lost to a report
        return None


def summary(hosts: list[dict[str, Any]]) -> tuple[str, float | None]:
    """The state of a set of hosts and since when: "no internet since" the last host went out,
    "partly since" the first did, "connected since" the last came back."""
    known = [h for h in hosts if h.get("ok") is not None]
    if not known:
        return UNKNOWN, None
    out = [h for h in known if h["ok"] is False]
    times = lambda found: [h["since"] for h in found if h.get("since") is not None]  # noqa: E731
    if not out:
        return CONNECTED, max(times(known), default=None)
    if len(out) == len(known):
        return OUT, max(times(out), default=None)
    return PARTLY, min(times(out), default=None)


def stale(report: dict[str, Any] | None, now: float) -> bool:
    at = (report or {}).get("checked_at")
    return at is None or now - at > STALE_S


def clock(at: float | None) -> str:
    return time.strftime("%H:%M", time.localtime(at)) if at is not None else "?"


def _names(hosts: list[dict[str, Any]]) -> str:
    return ", ".join(h["host"] for h in hosts)


def sentence(worker: str, report: dict[str, Any] | None) -> str | None:
    """`build-1 has no internet since 10:42; tried registry-1.docker.io, pypi.org`, for a node
    that does not reach it all; None when it does or nothing is known."""
    if not report or report.get("stale"):
        return None
    hosts, since = report.get("hosts") or [], clock(report.get("since"))
    if report.get("state") == OUT:
        return f"{worker} has no internet since {since}; tried {_names(hosts)}, none answered"
    if report.get("state") == PARTLY:
        out = [h for h in hosts if h.get("ok") is False]
        return (f"{worker} does not reach {_names(out)} since {since}; "
                f"{_names([h for h in hosts if h.get('ok')]) or 'the rest'} answer")
    return None
