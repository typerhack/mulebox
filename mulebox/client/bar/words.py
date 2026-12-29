"""The bar's facts in words, one place for every desktop's menu (menu.py), for Waybar (waybar.py) and
for notifications (notices.py). A job is named without its project, "check on main" (the owner,
2026-12-25); two jobs that would read the same get their projects behind the name."""

from __future__ import annotations

from collections import Counter
from typing import Any

from mulebox.client.bar import standing
from mulebox.client.bar.text import about, ago, clean, clock, length
from mulebox.common.status import number

UNREACHABLE = "unreachable"
LONG, SHORT = 80, 44  # of a running job's name, alone and with a mark behind it, in a row


def plain_name(job: dict[str, Any]) -> str:
    if job.get("upgrade"):
        return " to ".join(filter(None, (f"upgrade of {job.get('node') or 'a node'}", job.get("branch"))))
    return " on ".join(filter(None, (job.get("job") or "a job", job.get("branch"))))


def names(jobs: list[dict[str, Any]]) -> list[str]:
    """One for each of `jobs`, with its project where two that differ would read the same."""
    plain = [plain_name(job) for job in jobs]
    whose = {(name, job.get("project")) for name, job in zip(plain, jobs)}
    shared = Counter(name for name, _ in whose)
    return [f"{name}, {job['project']}" if shared[name] > 1 and job.get("project") else name
            for name, job in zip(plain, jobs)]


def running_names(jobs: list[dict[str, Any]], now: float) -> list[str]:
    """One for each running job, no two alike, as a click cancels the one it names: jobs of one
    project, name and branch get their node, else when they started, else the end of their id."""
    found = [clean(name, LONG) for name in names(jobs)]
    count = Counter(found)
    by_id = lambda job: job["job_id"][-6:]  # noqa: E731
    ways = [lambda job: job.get("node") and f"on {job['node']}",
            lambda job: job.get("started_at") and f"started {clock(job['started_at'], now)}",
            by_id]
    for name in [name for name, times in count.items() if times > 1]:
        alike = [i for i, other in enumerate(found) if other == name]
        for way in ways if len(name) <= SHORT else [by_id]:  # what tells them apart is never cut off
            marks = [way(jobs[i]) for i in alike]
            if all(marks) and len(set(marks)) == len(marks):
                for i, mark in zip(alike, marks):
                    found[i] = f"{clean(name, SHORT)}, {mark}"
                break
    return found


def parts(job: dict[str, Any], name: str) -> dict[str, str]:
    """`name`, as names or running_names has it, for a row drawn in columns: what runs, and where."""
    if job.get("upgrade"):
        return {"name": f"Upgrade {job.get('node') or 'a node'}", "detail": job.get("branch") or ""}
    first = clean(job.get("job") or "a job", LONG)
    if not name.startswith(first):
        return {"name": name, "detail": ""}  # cut in the middle of the job's own name
    rest = name[len(first):]
    return {"name": first, "detail": rest.removeprefix(" on ").removeprefix(", ")}


def outcome_words(job: dict[str, Any]) -> str:
    """`failed`, `timed out`, `stopped as stuck`: how a job ended, in a sentence."""
    known = {"timed_out": "timed out", "stopped": "stopped as stuck"}
    return known.get(job["outcome"], job["outcome"] or "ended")


def _many(count: int, one: str) -> str:
    return f"{count} {one}{'' if count == 1 else 's'}"


def title(said: dict[str, Any], now: float) -> str:
    """The state in words: the icon's tooltip, and what a screen reader says of it. Old facts say
    when they are from."""
    text = state_text(said, now)
    way = f"{text}, through the relay" if said["route"]["via"] == "relay" else text
    if said["old"] and said["state"] != UNREACHABLE:
        return f"{way}, as it was at {clock(said['at'], now)}"
    return way


def why_lost(error: str | None, offline: bool) -> str | None:
    """Why the node cannot be reached, as far as this machine can tell; None when it cannot."""
    if offline:
        return "This machine has no network"
    return {"remote.away_off": "It does not answer on this network, and away mode is off",
            "relay.unreachable": "It does not answer on this network, nor does the relay",
            "relay.refused": "It does not answer on this network, and the relay refused",
            "remote.entry_down": "The relay reaches it, but mulebox there does not answer; it may be turned off",
            "node.unreachable": "It does not answer on this network",
            "node.connection_lost": "The connection to it broke off",
            "node.timeout": "It took too long to answer"}.get(error or "")


def state_text(said: dict[str, Any], now: float) -> str:
    counts = said["counts"]
    if said.get("look"):
        return standing.title(said, now)
    if said["state"] == UNREACHABLE:
        since = f" since {clock(said['at'], said['tried_at'])}" if said["at"] else ""
        return f"No connection to {said['coordinator']}{since}"
    if said["needs_you"]:
        kinds = [need["kind"] for need in said["needs_you"]]
        parts = [_many(kinds.count(kind), word) for kind, word in
                 (("failed", "failure"), ("ask", "ask"), ("paused", "pause")) if kind in kinds]
        return "Needs you: " + ", ".join(parts)
    if job := upgrading(said):
        waiting = f", {counts['waiting']} waiting" if counts["waiting"] else ""
        return f"Upgrading {job['node'] or 'a node'} to {job['branch'] or 'a new version'}{waiting}"
    parts = [f"{counts[key]} {key}" for key in ("running", "waiting") if counts[key]]
    return ", ".join(parts) or "Idle"


def upgrading(said: dict[str, Any]) -> dict[str, Any] | None:
    """The upgrade that the icon shows, unless something matters more: one runs alone on its node, so
    one amount can say how far it is."""
    if said["state"] != "running":
        return None
    return next((job for job in said["running"] if job.get("upgrade")), None)


def label(said: dict[str, Any]) -> str:
    """The number beside the icon: how many jobs run, where more than one does and nothing matters
    more. Empty for no label, as it is until its owner turns it on (`show_count`, from the node)."""
    running = said["counts"]["running"]
    if said.get("show_count") is not True or said["state"] != "running" or running < 2:
        return ""
    return str(running) if running < 10 else "9+"


def _so_far(ran: float) -> str:
    return f"{int(ran)}s so far" if ran < 60 else f"{length(ran)} so far"


def _percent(count: dict[str, Any]) -> str:
    """Of its tests, as the job reported them. Only a runner's own total can be all of them."""
    most = 100 if count["source"] == "counter" else 99
    return f"{max(0, min(most, count['done'] * 100 // count['total']))}%" if count["total"] > 0 else ""


def running(job: dict[str, Any], now: float) -> str:
    """How far a running job is: what is left of its usual time, and before it the percentage of its
    tests where it reports them, so that every row says a time (the owner, 2026-12-25)."""
    done = _percent(job["count"]) if job.get("count") else ""
    if job["started_at"] is None:
        return done or "starting"
    ran, usual = max(0.0, now - job["started_at"]), number(job["usual_s"])
    if usual and ran < usual:
        how = f"{about(usual - ran)} left"
    elif usual and not done:
        how = f"{_so_far(ran)}, usually {about(usual)}"
    else:
        how = _so_far(ran)
    return ", ".join(filter(None, (done, how)))


def _starts(start_s: float | None, said: dict[str, Any], now: float) -> str | None:
    """`now` or `in about 5m`, from a start counted from when the facts are from."""
    if start_s is None:
        return None
    left = max(0.0, start_s - max(0.0, now - (said["at"] or now)))
    return "now" if left < 30 else f"in {about(left)}"


def _next_start(said: dict[str, Any], now: float) -> str | None:
    return _starts(said["next_start_s"], said, now)


def queued_text(job: dict[str, Any], said: dict[str, Any], now: float) -> str:
    """How far a waiting job's download is, else when it starts; empty where the node cannot tell."""
    when, ahead = _starts(job["start_s"], said, now), job.get("ahead") or {}
    if ahead.get("state") == "downloading":
        percent = ahead.get("percent")
        return "downloading" if percent is None else f"downloading, {percent}%"
    if ahead.get("state") == "waiting":
        return "waits to download"
    starts = f"starts {when}" if when else ""
    return ", ".join(filter(None, ("ready" if ahead.get("state") == "ready" else "", starts)))


def _downloading(said: dict[str, Any]) -> str:
    count = sum((job.get("ahead") or {}).get("state") == "downloading" for job in said.get("waiting") or [])
    return f"{count} downloading" if count else ""


def waiting_text(said: dict[str, Any], now: float) -> str:
    count, when = said["counts"]["waiting"], _next_start(said, now)
    starts = f"{'' if count == 1 else 'the next '}starts {when}" if when is not None else ""
    return ", ".join(filter(None, (f"{count} waiting", _downloading(said), starts)))


def waiting_parts(said: dict[str, Any], now: float) -> dict[str, str]:
    count, when = said["counts"]["waiting"], _next_start(said, now)
    first = "starts" if count == 1 else "next"
    return {"name": f"{count} waiting", "detail": _downloading(said), "said": f"{first} {when}" if when else ""}


def failure_text(job: dict[str, Any], name: str, when: str = "") -> str:
    """`check on main failed 3m ago, exit 1`."""
    code = f", exit {job['exit_code']}" if job.get("exit_code") else ""
    return f"{name} {outcome_words(job)}{when}{code}"


def result_text(job: dict[str, Any], now: float) -> str:
    when = ago(job["finished_at"], now) if job.get("finished_at") is not None else "end time unknown"
    return f"{outcome_words(job)}, {when}"


def need_texts(needs: list[dict[str, Any]], said: dict[str, Any], now: float) -> list[str]:
    """What needs the owner, with when it was; a pause has its who and why on a line below."""
    failed = [need for need in needs if need["kind"] == "failed"]
    named = dict(zip((need["job_id"] for need in failed), names(failed)))
    out = []
    for need in needs:
        if need["kind"] == "failed":
            when = f" {ago(need['at'], now)}" if need["at"] else ""
            out.append(failure_text(need, named.get(need.get("job_id"), ""), when))
        elif need["kind"] == "paused":
            name, how, below = standing.lines(need, said, now)
            out += [f"{name} {'is ' if need.get('off') else ''}{how}", *(f"  {line}" for line in below)]
        else:
            out.append(need["text"])
    return out


def node_text(node: dict[str, Any], away: bool) -> str:
    slots, busy = node["slots"], node["busy"]
    if node["paused"] or node.get("off"):
        said = (node.get("off") or "paused").replace("-", " ")
    elif not node["online"]:
        said = "offline"
    elif away or busy is None:
        said = "answers"  # its jobs of other projects are not shown there
    elif not busy:
        said = f"free, {slots} slots" if slots and slots > 1 else "free"
    else:
        said = f"{busy} of {slots} slots busy" if slots and slots > 1 else "busy"
    return f"{node['name']}: {said}"


def route_text(said: dict[str, Any], now: float) -> str:
    route = said["route"]
    if route["via"] == "relay":
        until = f" until {clock(route['away_until'], now)}" if route["away_until"] else ""
        return f"away, through the relay{until}"
    if route["here"] == "coordinator":
        return "this machine keeps the queue"
    if route["here"]:
        return f"this machine is a node of {said['coordinator']}"
    return "at home, over SSH"
