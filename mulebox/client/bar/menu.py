"""The object as a menu's rows, for `--menu` (design.md, mulebox in the desktop's bar; option B of
design-system/m31/tray-2.html): short, how far each running job is in words and as a small picture (pictures.py), and
recent results under History. One place decides the rows, so every tray shows the same. A row's `run`
is the words of a mulebox command that exists; a name that cannot be such a word runs nothing.
A desktop that draws columns (the panel, option of 2026-12-25) finds the same words apart in `name`, `detail`
and `said`, and the three rows it draws as buttons by their `role`.
"""

from __future__ import annotations

from typing import Any

from mulebox.client.bar import pictures, words
from mulebox.client.bar.status import UNREACHABLE, Tries
from mulebox.client.bar.text import ROW, ago, argument, clean, clock

NEEDS, JOBS, LINE, HISTORY = 3, 4, 8, 5
OPEN = ["dashboard", "open", "--direct"]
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


def _page(job_id: Any, home: bool) -> list[str] | None:
    word = argument(job_id)
    return ["dashboard", "open", "--job", word] if word and home else None


def _capped(rows: list[Row], total: int, most: int, home: bool) -> list[Row]:
    left = total - most
    more = [row(pictures.MORE, f"and {left} more", OPEN if home else None, enabled=home)] if left > 0 else []
    return rows[:most] + more


def _named(said: dict[str, Any], now: float) -> list[tuple[dict[str, Any], str]]:
    """The running jobs and their names, this machine's first."""
    jobs = sorted(said["running"], key=lambda job: not job["mine"])
    return list(zip(jobs, words.running_names(jobs, now)))


def _need_parts(need: dict[str, Any], text: str) -> dict[str, str]:
    """A failure in columns; an ask and a pause are a sentence."""
    if need["kind"] != "failed":
        return {}
    name, _, rest = text.partition(f" {words.outcome_words(need)}")
    return {**words.parts(need, name), "said": f"{words.outcome_words(need)}{rest}"}


def on_top(said: dict[str, Any], read: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What needs the owner: the failures newest first, `read` ones among them, then the rest."""
    failed = [need for need in said["needs_you"] if need["kind"] == "failed"]
    return [*sorted([*failed, *read], key=lambda need: -(need["at"] or 0)),
            *(need for need in said["needs_you"] if need["kind"] != "failed")]


def _line(said: dict[str, Any], moment: float, home: bool) -> list[Row]:
    """The waiting jobs in the line's order, each with when it starts; a click opens its page. `gone` is
    said of one that left the list while the menu is open: it started, ended or was moved back."""
    jobs = said.get("waiting") or []
    if not jobs:  # facts kept by an earlier version name none
        return []
    out = []
    for job, name in zip(jobs, words.names(jobs)):
        when = words.queued_text(job, said, moment)
        page = _page(job["job_id"], home)
        out.append(row(pictures.WAITING, ", ".join(filter(None, (name, when))), page, enabled=page is not None,
                       **words.parts(job, name), said=when.removeprefix("starts "),
                       gone=clean(f"{name}: no longer in this list", ROW)))
    return _capped(out, max(said["counts"]["waiting"], len(out)), LINE, home)


def _facts(said: dict[str, Any], now: float, read: list[dict[str, Any]]) -> list[Row]:
    """The rows above the actions."""
    home, counts = said["route"]["via"] != "relay", said["counts"]
    moment = said["at"] if said["old"] else now  # an old fact does not go on counting
    out: list[Row] = []
    if said["old"]:
        out.append(fact(None, f"As it was at {clock(said['at'], now)}, {ago(said['at'], now)}; "
                              "trying again"))
    needs = on_top(said, read)
    if needs:
        rows = [row(pictures.NEEDS[need["kind"]], text, _page(need.get("job_id"), home)
                    if need["kind"] == "failed" else OPEN if home else None, **_need_parts(need, text))
                for need, text in zip(needs, words.need_texts(needs, now))]
        out += [*_capped(rows, len(needs), NEEDS, home), SEPARATOR]
    if counts["running"]:
        rows = [row(pictures.running(job, moment), f"{name}, {words.running(job, moment)}",
                    _page(job["job_id"], home), **words.parts(job, name), said=words.running(job, moment)) for job, name in _named(said, now)]
        out += _capped(rows, counts["running"], JOBS, home)
    if counts["waiting"]:
        line = _line(said, moment, home)
        out.append(row(pictures.WAITING, words.waiting_text(said, moment), rows=line, enabled=bool(line),
                       **words.waiting_parts(said, moment)))
        out += [fact(None, f"{node['name']} is offline") for node in said["nodes"]
                if not node["online"] and not node["paused"]][:NEEDS]  # so it may be why they wait
    if not counts["running"] and not counts["waiting"]:
        out.append(fact(None, "Idle"))
    return [*out, SEPARATOR]


def _history(said: dict[str, Any], now: float, home: bool) -> Row:
    # Older GNOME panels draw roles as buttons and have only one other list (waiting).
    # Older Macs distinguish ordinary submenus by picture, so keep clock for waiting.
    jobs = [job for job in said.get("mine", [])
            if job["outcome"] in ("passed", "failed")][:HISTORY]
    results = []
    for job, name in zip(jobs, words.names(jobs)):
        page = _page(job["job_id"], home)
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
    out = [fact(None, words.title(said, now))]
    if tries.here == "coordinator":
        out.append(fact(None, "See why: mulebox service status"))
    if said["at"] is None:
        return [*out, SEPARATOR]
    counts = said["counts"]
    out.append(fact(None, f"As it was at {clock(said['at'], now)}, {ago(said['at'], now)}:"))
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
    return [row(pictures.STOP, "Cancel a job", role="cancel", rows=_capped(rows, len(may), JOBS, home))]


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
        if word := argument(node.get("id")):
            if node["paused"]:
                resume.append(row(pictures.GO, f"Resume {node['name']}", ["machine", "resume", word]))
            else:
                pause.append(row(pictures.HOLD, f"Pause {node['name']}", ["machine", "drain", word, *WHY]))
    return resume + pause


def _more(rows: list[Row]) -> Row:
    return row(pictures.MORE, "More", role="more", rows=[
        *rows, row(pictures.HIDE, "Turn the icon off", tray="hide"),
        row(pictures.HIDE, "Turn it off until I log in again", tray="hide-until-login"),
        fact(pictures.TYPED, "Bring it back: mulebox tray on")])


def drawn(said: dict[str, Any], read: list[dict[str, Any]]) -> list[str]:
    """The failures nobody saw yet that this object's menu draws."""
    if said["state"] == UNREACHABLE:
        return []
    known = {need["job_id"] for need in read}
    ids = [need["job_id"] for need in on_top(said, read)[:NEEDS] if need["kind"] == "failed"]
    return [i for i in ids if i not in known and argument(i)]


def opening_run(said: dict[str, Any], read: list[dict[str, Any]], *, streamed: bool) -> list[str] | None:
    """What a tray runs when the menu of this object opens. The failures drawn in it are seen, and
    none that came since. With none, a node that is asked now and then, not streamed, is asked."""
    if ids := drawn(said, read):
        return [*ASK, "--seen", ",".join(ids)]
    return None if streamed or said["state"] == UNREACHABLE else ASK


def rows_of(said: dict[str, Any], tries: Tries, now: float, *,
            read: list[dict[str, Any]] | None = None, answer: str | None = None) -> list[Row]:
    """`read`: failures seen a moment ago, which stay for a while, as opening the menu is what marks
    them. `answer`: how the last cancel asked from here went (cancel.py)."""
    first = [fact(None, answer), SEPARATOR] if answer else []
    if said["state"] == UNREACHABLE:
        return [*first, *_as_it_was(said, tries, now), row(pictures.AGAIN, "Try again", tray="refresh"), _more([])]
    home = said["route"]["via"] != "relay"
    board = row(pictures.BOARD, "Open the dashboard", OPEN, role="board") if home else fact(pictures.BOARD, "Open the dashboard: only at home", role="board")
    return [*first, *_facts(said, now, read or []), _history(said, now, home), SEPARATOR,
            board, *_cancel(said, now), _more(_pauses(said))]
