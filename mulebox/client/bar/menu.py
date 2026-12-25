"""The object as a menu's rows, for `--menu` (design.md, mulebox in the desktop's bar; the mockup's 3 A,
design-system/m31/bar.html). One place decides the words, so every tray shows the same. A row's
`run` is the words of a mulebox command that exists; a name that cannot be such a word runs nothing.
"""

from __future__ import annotations

from typing import Any

from mulebox.client.bar.status import UNREACHABLE, Tries, failure_text, name_of, outcome_words
from mulebox.client.bar.text import NOTE, ROW, about, ago, argument, clean, clock, length

CAPS = {"needs_you": 3, "running": 3, "mine": 3, "nodes": 4}
OPEN = ["dashboard", "open", "--direct"]
WHY = ["--reason", "paused from the desktop's bar"]
SEPARATOR = {"kind": "separator", "icon": None, "text": "", "enabled": False, "run": None, "rows": []}
Row = dict[str, Any]


def row(icon: str | None, text: str, run: list[str] | None = None, *, enabled: bool = True,
        rows: list[Row] | None = None, **more: Any) -> Row:
    return {"kind": "row", "icon": icon, "text": clean(text, ROW), "enabled": enabled, "run": run,
            "rows": rows or [], **more}


def fact(icon: str | None, text: str) -> Row:
    return row(icon, text, enabled=False)


def head(text: str) -> Row:
    return {**row(None, text, enabled=False), "kind": "head"}


def _page(job_id: Any, home: bool) -> list[str] | None:
    word = argument(job_id)
    return ["dashboard", "open", "--job", word] if word and home else None


def _many(count: int, one: str) -> str:
    return f"{count} {one}{'' if count == 1 else 's'}"


def title(said: dict[str, Any]) -> str:
    """The state in words, the menu's first row."""
    counts = said["counts"]
    if said["state"] == UNREACHABLE:
        return f"{said['coordinator']} does not answer"
    if said["needs_you"]:
        kinds = [need["kind"] for need in said["needs_you"]]
        parts = [_many(kinds.count(kind), word) for kind, word in
                 (("failed", "failure"), ("ask", "ask"), ("paused", "pause")) if kind in kinds]
        return "Needs you: " + ", ".join(parts)
    parts = [f"{counts[key]} {key}" for key in ("running", "waiting") if counts[key]]
    return ", ".join(parts) or "Idle"


def running_text(job: dict[str, Any], now: float) -> str:
    parts = [name_of(job)]
    if job["started_at"] is not None:
        usual = f" of about {length(job['usual_s'])}" if job["usual_s"] else ""
        parts.append(length(now - job["started_at"]) + usual)
    else:
        parts.append("starting")
    return ", ".join([*parts, *([f"on {job['node']}"] if job["node"] else [])])


def waiting_text(said: dict[str, Any], now: float) -> str:
    count, start = said["counts"]["waiting"], said["next_start_s"]
    if not count:
        return "Nothing waiting"
    if start is None:
        return f"{count} waiting"
    left = max(0.0, start - max(0.0, now - (said["at"] or now)))
    when = "now" if left < 30 else f"in {about(left)}"
    return f"{count} waiting, {'' if count == 1 else 'the next '}starts {when}"


def result_text(job: dict[str, Any], now: float) -> str:
    return f"{name_of(job)} {outcome_words(job)}, {ago(job['finished_at'], now)}"


def need_text(need: dict[str, Any], now: float) -> str:
    """With when it was: `example-app check failed 3m ago, exit 1`."""
    when = f" {ago(need['at'], now)}" if need["at"] else ""
    if need["kind"] == "failed":
        plain = f"{name_of(need)} {outcome_words(need)}"
        return plain + when + failure_text(need).removeprefix(plain)
    if need["kind"] == "paused":
        what, colon, why = need["text"].partition(": ")
        return what + when + colon + why
    return need["text"]


def node_text(node: dict[str, Any], away: bool) -> str:
    slots, busy = node["slots"], node["busy"]
    if node["paused"]:
        said = "paused"
    elif not node["online"]:
        said = "offline"
    elif away or busy is None:
        said = "answers"  # its jobs of other projects are not shown there
    elif not busy:
        said = f"free, {slots} slots" if slots and slots > 1 else "free"
    else:
        said = f"{busy} of {slots} slots busy" if slots and slots > 1 else "busy"
    return f"{node['name']}: {said}"


def route_text(said: dict[str, Any], now: float) -> tuple[str, str]:
    route = said["route"]
    if route["via"] == "relay":
        until = f" until {clock(route['away_until'], now)}" if route["away_until"] else ""
        return "radio", f"Away, through the relay{until}"
    if route["here"] == "coordinator":
        return "server", "This machine keeps the queue"
    if route["here"]:
        return "server", f"This machine is a node of {said['coordinator']}"
    return "house", "At home, over SSH"


def _capped(name: str, rows: list[Row], total: int, home: bool) -> list[Row]:
    left = total - CAPS[name]
    more = [row(None, f"and {left} more", OPEN if home else None, enabled=home)] if left > 0 else []
    return rows[:CAPS[name]] + more


def _facts(said: dict[str, Any], now: float) -> list[Row]:
    """The rows between the state and the actions, when the facts are fresh enough to act on."""
    away = said["route"]["via"] == "relay"
    home, counts = not away, said["counts"]
    moment = said["at"] if said["old"] else now  # an old fact does not go on counting
    out: list[Row] = []
    if away and said["route"]["projects"]:
        out.append(fact(None, clean("Your projects from away: "
                                    + ", ".join(said["route"]["projects"]), ROW)))
    icons = {"failed": "circle-x", "ask": "bot", "paused": "pause"}
    needs = [row(icons[n["kind"]], need_text(n, now),
                 _page(n.get("job_id"), home) if n["kind"] == "failed" else OPEN if home else None)
             for n in said["needs_you"]]
    if needs:
        out += [*_capped("needs_you", needs, len(needs), home), SEPARATOR]
    if counts["running"] or counts["waiting"]:
        if counts["running"]:
            rows = [row("play", running_text(j, moment), _page(j["job_id"], home))
                    for j in said["running"]]
            out += [head("Running"), *_capped("running", rows, counts["running"], home)]
        out.append(fact("clock", waiting_text(said, moment)))
    else:
        out.append(fact(None, "Nothing is running or waiting"))
    out.append(SEPARATOR)
    if said["mine"]:
        out.append(head("From this dev machine"))
        out += [row("circle-check" if j["outcome"] == "passed" else "circle-x"
                    if failed_look(j) else "circle-slash", result_text(j, now),
                    _page(j["job_id"], home)) for j in said["mine"][:CAPS["mine"]]]
        out.append(SEPARATOR)
    nodes = [fact("server", node_text(n, away)) for n in said["nodes"]]
    return [*out, *_capped("nodes", nodes, len(nodes), home), fact(*route_text(said, now)),
            SEPARATOR]


def failed_look(job: dict[str, Any]) -> bool:
    return job["outcome"] != "cancelled"


def as_it_was(said: dict[str, Any], tries: Tries, now: float) -> list[Row]:
    """The rows of a node that does not answer: every fact with the time it was true."""
    tried = "Tried at home and through the relay" if tries.paired else "Tried at home, over SSH"
    if tries.here == "coordinator":
        tried = "Tried on this machine: mulebox service status"
    out = [fact("unplug", tried), SEPARATOR]
    if said["at"] is None:
        return out
    counts = said["counts"]
    out.append(head(f"As it was at {clock(said['at'], now)}, {ago(said['at'], now)}"))
    were = [f"{counts['running']} {'was' if counts['running'] == 1 else 'were'} running"
            if counts["running"] else "", f"{counts['waiting']} waiting" if counts["waiting"] else ""]
    out.append(fact("play", ", ".join(filter(None, were)) or "Nothing was running or waiting"))
    out += [fact("circle-check" if j["outcome"] == "passed" else "circle-x" if failed_look(j)
                 else "circle-slash",
                 f"{name_of(j)} {outcome_words(j)} at {clock(j['finished_at'], now)}")
            for j in said["mine"][:CAPS["mine"]]]
    return [*out, SEPARATOR]


def _pauses(said: dict[str, Any]) -> Row:
    """`Pause a node`, or `Resume mac-1, or pause a node`, with one row for each."""
    resume = [(need["project"], ["project", "resume", word]) for need in said["needs_you"]
              if need["kind"] == "paused" and not need.get("node") and need.get("project")
              and (word := argument(need.get("id")))]
    pause = []
    for node in said["nodes"]:
        if word := argument(node.get("id")):
            if node["paused"]:
                resume.append((node["name"], ["machine", "resume", word]))
            else:
                pause.append(row("pause", f"Pause {node['name']}", ["machine", "drain", word, *WHY]))
    rows = [row("play", f"Resume {name}", run) for name, run in resume] + pause
    if not rows:
        return fact("pause", "No node to pause")
    first = f"Resume {resume[0][0]}" if len(resume) == 1 else "Resume"
    text = "Pause a node" if not resume else f"{first}, or pause a node" if pause else first
    return row("pause", text, rows=rows)


def updated_text(said: dict[str, Any], tries: Tries, now: float) -> str:
    if said["state"] == UNREACHABLE:
        next_in = f", next in {round(tries.next_s)}s" if tries.next_s else ""
        return f"Last tried {clock(said['tried_at'], now)}{next_in}"
    if said["old"]:
        return f"Updated {clock(said['at'], now)}, {ago(said['at'], now)}; trying again"
    through = ", through the relay" if said["route"]["via"] == "relay" else ""
    return f"Updated {clock(said['at'], now)}{through}"


def _actions(said: dict[str, Any], tries: Tries, now: float) -> list[Row]:
    away, stale = said["route"]["via"] == "relay", said["state"] == UNREACHABLE
    bad = [n for n in said["needs_you"] if n["kind"] == "failed"]
    latest = next((j for j in said["mine"] if j["outcome"] != "passed" and failed_look(j)),
                  bad[0] if bad else None)
    if away:
        first = [fact("layout-dashboard", "Open the dashboard: only at home"),
                 fact("circle-x", "Open the latest failure: only at home"),
                 fact("pause", "Pause or resume: only at home")]
    elif stale:
        first = [row("layout-dashboard", "Open the dashboard", OPEN),
                 fact("circle-x", "Open the latest failure: no answer" if latest
                      else "No failure to open"), fact("pause", "Pause or resume: no answer")]
    else:
        first = [row("layout-dashboard", "Open the dashboard", OPEN),
                 row("circle-x", "Open the latest failure", _page(latest["job_id"], True))
                 if latest else fact("circle-x", "No failure to open"),
                 fact("pause", "Pause or resume: from a dev machine")
                 if said["route"]["here"] == "worker" else _pauses(said)]
    return [*first, row("rotate-cw", "Try again now" if stale else "Refresh", tray="refresh"),
            fact(None, updated_text(said, tries, now)), SEPARATOR,
            row("eye-off", "Hide the icon", rows=[
                row("eye-off", "Until I log in again", tray="hide-until-login"),
                row("eye-off", "For good", tray="hide"),
                fact(None, "Bring it back: mulebox tray show")])]


def seen_run(said: dict[str, Any]) -> list[str] | None:
    """What a tray runs when the menu of this object opens: the failures drawn in it are seen, and
    none that came since. None when it draws none that is new."""
    drawn = [n["job_id"] for n in said["needs_you"][:CAPS["needs_you"]]
             if n["kind"] == "failed" and said["state"] != UNREACHABLE]
    drawn += [j["job_id"] for j in said["mine"][:CAPS["mine"]] if not j["seen"]]
    ids = [i for i in dict.fromkeys(drawn) if argument(i)]
    return ["status", "--bar", "--seen", ",".join(ids)] if ids else None


def rows_of(said: dict[str, Any], tries: Tries, now: float) -> list[Row]:
    facts = (as_it_was(said, tries, now) if said["state"] == UNREACHABLE else _facts(said, now))
    return [head(clean(title(said), NOTE)), *facts, *_actions(said, tries, now)]
