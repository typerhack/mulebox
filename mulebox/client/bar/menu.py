"""The object as a menu's rows, for `--menu` (design.md, mulebox in the desktop's bar; option B of
design-system/m31/tray-2.html): short, how far each running job is in words and as a small picture (pictures.py), and
recent results under History. One place decides the rows, so every tray shows the same. A row's `run`
is the words of a mulebox command that exists; a name that cannot be such a word runs nothing.
A desktop that draws columns (the panel, option of 2026-12-25) finds the same words apart in `name`, `detail`
and `said`, and the three rows it draws as buttons by their `role`.
"""

from __future__ import annotations

from typing import Any

from mulebox.client import relays, remote_state
from mulebox.client.bar import pictures, standing, words
from mulebox.client.bar.status import UNREACHABLE, Tries
from mulebox.client.bar.text import ROW, ago, argument, clean, clock
from mulebox.common.errors import MuleboxError

NEEDS, JOBS, LINE, HISTORY = 3, 4, 8, 5
OPEN = ["dashboard", "open", "--direct"]
RELAY = ["dashboard", "open", "--relay"]
ASK = ["status", "--bar"]  # asks the node, and a feed that runs beside it shows the answer
WHY = ["--reason", "paused from the desktop's bar"]
SEPARATOR = {"kind": "separator", "icon": None, "text": "", "enabled": False, "run": None, "rows": []}
Row = dict[str, Any]


def row(icon: str | None, text: str, run: list[str] | None = None, *, enabled: bool = True,
        rows: list[Row] | None = None, **more: Any) -> Row:
    return {"kind": "row", "icon": icon, "text": clean(text, ROW), "enabled": enabled, "run": run,
            "rows": rows or [], **more}


def fact(icon: str | None, text: str, **more: Any) -> Row:
    return row(icon, text, enabled=False, **more)


def _page(job_id: Any) -> list[str] | None:
    word = argument(job_id)
    return ["dashboard", "open", "--job", word] if word else None


def _capped(rows: list[Row], total: int, most: int, opens: bool = True) -> list[Row]:
    left = total - most
    more = [row(pictures.MORE, f"and {left} more", OPEN if opens else None, enabled=opens)] if left > 0 else []
    return rows[:most] + more


def _named(said: dict[str, Any], now: float) -> list[tuple[dict[str, Any], str]]:
    """The running jobs and their names, this machine's first."""
    jobs = sorted(said["running"], key=lambda job: not job["mine"])
    return list(zip(jobs, words.running_names(jobs, now)))


def _line(said: dict[str, Any], moment: float) -> list[Row]:
    """The waiting jobs in the line's order, each with when it starts; a click opens its page. `gone` is
    said of one that left the list while the menu is open: it started, ended or was moved back."""
    jobs = said.get("waiting") or []
    if not jobs:  # facts kept by an earlier version name none
        return []
    out = []
    for job, name in zip(jobs, words.names(jobs)):
        when = words.queued_text(job, said, moment)
        page = _page(job["job_id"])
        out.append(row(pictures.WAITING, ", ".join(filter(None, (name, when))), page, enabled=page is not None,
                       **words.parts(job, name), said=when.removeprefix("starts "),
                       gone=clean(f"{name}: no longer in this list", ROW)))
    return _capped(out, max(said["counts"]["waiting"], len(out)), LINE)


def _facts(said: dict[str, Any], now: float) -> list[Row]:
    """The rows above the actions."""
    home, counts = said["route"]["via"] != "relay", said["counts"]  # an ask is answered at home
    moment = said["at"] if said["old"] else now  # an old fact does not go on counting
    out: list[Row] = []
    if said["old"]:
        out.append(fact(None, f"As it was at {clock(said['at'], now)}, {ago(said['at'], now)}; "
                              "trying again"))
    # Never a failure: those are under History (the owner, 2026-12-28; status.for_icon).
    if needs := [need for need in said["needs_you"] if need["kind"] != "failed"]:
        for need in needs[:NEEDS]:
            out += _held(need, said, now, home) if need["kind"] == "paused" else [
                row(pictures.NEEDS[need["kind"]], need["text"], OPEN if home else None)]
        out += [*_capped([], len(needs) - NEEDS, 0), SEPARATOR]
    if counts["running"]:
        rows = [row(pictures.running(job, moment), f"{name}, {words.running(job, moment)}",
                    _page(job["job_id"]), **words.parts(job, name), said=words.running(job, moment)) for job, name in _named(said, now)]
        out += _capped(rows, counts["running"], JOBS)
    if counts["waiting"]:
        line = _line(said, moment)
        out.append(row(pictures.WAITING, words.waiting_text(said, moment), rows=line, enabled=bool(line),
                       **words.waiting_parts(said, moment)))
        out += [fact(None, f"{node['name']} is offline") for node in said["nodes"]
                if not node["online"] and not node["paused"]][:NEEDS]  # so it may be why they wait
    if not counts["running"] and not counts["waiting"]:
        if said["look"] == standing.OFF:
            return out  # it is not idle, and the line above is there
        out.append(fact(None, "Idle"))
    return [*out, SEPARATOR]


def _held(need: dict[str, Any], said: dict[str, Any], now: float, home: bool) -> list[Row]:
    """A pause, or a node that is off or on its way there: how it stands, then who, why and the way back
    each on a line of its own, so none cuts the other off."""
    name, how, below = standing.lines(need, said, now)
    text = f"{name} {'is ' if need.get('off') else ''}{how}"
    back = standing.back(need, said)
    picture = pictures.OFF if standing.state_of(need, said) == standing.OFF else pictures.HOLD
    return [row(picture, text, OPEN if home else None, name=name, detail="", said=how),
            *(fact(pictures.TYPED if line == back else None, line) for line in below)]


def _history(said: dict[str, Any], now: float) -> Row:
    # Older GNOME panels draw roles as buttons and have only one other list (waiting).
    # Older Macs distinguish ordinary submenus by picture, so keep clock for waiting.
    jobs = [job for job in said.get("mine", [])
            if job["outcome"] in ("passed", "failed")][:HISTORY]
    results = []
    for job, name in zip(jobs, words.names(jobs)):
        page = _page(job["job_id"])
        ended = words.result_text(job, now)
        name = clean(name, ROW - len(ended) - 1)
        results.append(row(pictures.result(job), f"{name} {ended}", page, enabled=page is not None,
                           **words.parts(job, name), said=ended))
    # Older Linux icons disable unfamiliar pictures. Send a generic submenu
    # picture and let readers that know this role draw its history clock.
    return row(pictures.MORE, "History", role=pictures.HISTORY,
               rows=results or [fact(None, "No results yet")])


def _as_it_was(said: dict[str, Any], tries: Tries, now: float) -> list[Row]:
    """The rows of a node that does not answer: the last facts grey, with nothing of how far a
    job is, as that is not known."""
    if said["look"]:
        need = next(need for need in said["needs_you"] if need["kind"] == "paused")
        out = [{**one, "enabled": False, "run": None} for one in _held(need, said, now, False)]
    else:
        out = [fact(None, words.title(said, now))]
        if off := said.get("off"):
            out.append(fact(None, f"It was {off['state'].replace('-', ' ')} then"))
    if said["why"] and not said["look"] and tries.here != "coordinator":
        out.append(fact(None, said["why"]))
    if tries.here == "coordinator":
        out.append(fact(None, "See why: mulebox service status"))
    if said["at"] is None:
        return [*out, SEPARATOR]
    counts = said["counts"]
    past = ago(said["at"], now)
    out.append(fact(None, "As it was then:" if past == "just now" else f"As it was then, {past}:"))
    out += _capped([fact(None, name) for _, name in _named(said, now)], counts["running"], JOBS, False)
    if counts["waiting"] or not counts["running"]:
        out.append(fact(None, f"{counts['waiting']} waiting" if counts["waiting"]
                        else "Nothing was running or waiting"))
    return [*out, SEPARATOR]


def _cancel(said: dict[str, Any], now: float) -> list[Row]:
    """`Cancel a job`, whose second click names the job. Only what the node would let this machine
    cancel (coordinator/steer_rules.py); an older node does not say, and refuses by itself. `gone` is
    what a tray writes there, greyed, when the job ends while the menu is open."""
    route = said["route"]
    if not said["running"] or route["here"] == "worker":  # a worker's key steers nothing
        return []
    home = route["via"] != "relay"
    may = [(job, name) for job, name in _named(said, now) if argument(job["job_id"])
           and (home or job["mine"] if job.get("may_cancel") is None else job["may_cancel"])]
    if not may:
        return [fact(pictures.STOP, "Cancel a job: none of these can be cancelled from here", role="cancel")]
    rows = [row(pictures.STOP, f"Cancel {name}", ["cancel", job["job_id"], "--bar"], gone=clean(f"{name} ended", ROW))
            for job, name in may]
    return [row(pictures.STOP, "Cancel a job", role="cancel", rows=_capped(rows, len(may), JOBS))]


def _pauses(said: dict[str, Any]) -> list[Row]:
    """What can be resumed, then what can be paused."""
    if said["route"]["via"] == "relay":
        return [fact(pictures.HOLD, "Pause or resume: only at home")]
    if said["route"]["here"] == "worker":
        return [fact(pictures.HOLD, "Pause or resume: from a dev machine")]
    resume = [row(pictures.GO, f"Resume {need['project']}", ["project", "resume", word])
              for need in said["needs_you"]
              if need["kind"] == "paused" and not need.get("node") and need.get("project")
              and (word := argument(need.get("id")))]
    pause = []
    for node in said["nodes"]:
        if (word := argument(node.get("id"))) and not node.get("off"):  # `mulebox on` ends that one
            if node["paused"]:
                resume.append(row(pictures.GO, f"Resume {node['name']}", ["machine", "resume", word]))
            else:
                pause.append(row(pictures.HOLD, f"Pause {node['name']}", ["machine", "drain", word, *WHY]))
    return resume + pause


def has_relay() -> bool:
    """Whether this dev machine has a relay to switch: it is paired through one, or knows its VPS."""
    try:
        return bool((remote_state.read() or {}).get("relay") or relays.known())
    except (OSError, MuleboxError):
        return False


def _more(rows: list[Row]) -> Row:
    return row(pictures.MORE, "More", role="more", rows=[
        *rows, row(pictures.HIDE, "Turn the icon off", tray="hide"),
        row(pictures.HIDE, "Turn it off until I log in again", tray="hide-until-login"),
        fact(pictures.TYPED, "Bring it back: mulebox tray on")])


def opening_run(said: dict[str, Any], *, streamed: bool) -> list[str] | None:
    """What a tray runs when the menu of this object opens: a node that is asked now and then, not
    streamed, is asked."""
    return None if streamed or said["state"] == UNREACHABLE else ASK


def _shut(rows: list[Row]) -> list[Row]:
    """The rows with no page to open, as the dashboard is off with its node."""
    return [{**one, "rows": _shut(one["rows"]), **({"enabled": False, "run": None} if (one["run"] or [])[:2] == OPEN[:2]
                                                  and one["run"] != RELAY else {})} for one in rows]


def rows_of(said: dict[str, Any], tries: Tries, now: float, *, answer: str | None = None,
            relay: bool = False) -> list[Row]:
    """`answer`: how the last cancel asked from here went (cancel.py). `relay`: `has_relay`, for the row that
    opens its switch on this machine's own page (M36.2), which works with the node out of reach."""
    switch = [row(pictures.RELAY, "Relay", RELAY)] if relay and not tries.here else []
    first = [fact(None, answer), SEPARATOR] if answer else []
    if said["state"] == UNREACHABLE:
        return [*first, *_as_it_was(said, tries, now), row(pictures.AGAIN, "Try again", tray="refresh"),
                *switch, _more([])]
    board = row(pictures.BOARD, "Open the dashboard", OPEN, role="board")
    # Under History, as the top is for what runs. Capitals are the row's: Waybar has it in a sentence.
    way = [fact(None, "A" + words.route_text(said, now)[1:])] if said["route"]["via"] == "relay" else []
    out = [*first, *_facts(said, now), _history(said, now), *way, SEPARATOR,
           board, *switch, *_cancel(said, now), _more(_pauses(said))]
    if not standing.closed(said):
        return out
    name = said["off"]["node"]
    return [{**one, "text": f"Open the dashboard: it is off with {name}"} if one.get("role") == "board" else one
            for one in _shut(out)]
