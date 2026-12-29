"""The object as Waybar's JSON, for `--waybar` (the mockup's 6 A): marks and counts in `text`, the
state in `alt` and `class`, the facts in `tooltip`. Waybar reads Pango markup, so every name is
escaped here, and only here."""

from __future__ import annotations

from typing import Any
from xml.sax.saxutils import escape

from mulebox.client.bar import standing, words
from mulebox.client.bar.status import IDLE, NEEDS_YOU, RUNNING, UNREACHABLE, Tries
from mulebox.client.bar.text import ago, clock

_CLASS = {IDLE: "idle", RUNNING: "running", NEEDS_YOU: "needs", UNREACHABLE: "unreachable"}


def _text(said: dict[str, Any], now: float) -> str:
    counts, state = said["counts"], said["state"]
    if said["look"] == standing.OFF:
        return "○ off"
    if state == UNREACHABLE:
        return f"× {clock(said['at'], now)}" if said["at"] else "×"
    jobs = f"● {counts['running']}" + (f" +{counts['waiting']}" if counts["waiting"] else "")
    busy = jobs if counts["running"] or counts["waiting"] else ""
    mark = "‖" if said["look"] == standing.PAUSED else f"! {counts['needs_you']}"
    said_so = [mark, busy] if state == NEEDS_YOU else [busy or "○"]
    text = "  ".join(filter(None, said_so))
    return f"{text} ⇄" if said["route"]["via"] == "relay" else text


def _table(rows: list[tuple[str, ...]]) -> list[str]:
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))] if rows else []
    return ["  ".join(cell.ljust(w) for cell, w in zip(r, widths)).rstrip() for r in rows]


def _nodes(said: dict[str, Any]) -> list[str]:
    away = said["route"]["via"] == "relay"
    return _table([tuple(words.node_text(n, away).split(": ", 1)) for n in said["nodes"][:4]])


def _results(said: dict[str, Any], now: float, when: Any) -> list[tuple[str, ...]]:
    jobs = said["mine"][:3]
    return [(words.outcome_words(j), name, when(j["finished_at"], now))
            for j, name in zip(jobs, words.names(jobs))]


def _updated(said: dict[str, Any], tries: Tries, now: float) -> str:
    if said["state"] == UNREACHABLE:
        next_in = f", next in {round(tries.next_s)}s" if tries.next_s else ""
        return f"last tried {clock(said['tried_at'], now)}{next_in}"
    if said["old"]:
        return f"updated {clock(said['at'], now)}, {ago(said['at'], now)}; trying again"
    return f"updated {clock(said['at'], now)}"


def _was(said: dict[str, Any], now: float) -> list[str]:
    running, waiting = said["counts"]["running"], said["counts"]["waiting"]
    were = [f"{running} {'was' if running == 1 else 'were'} running" if running else "",
            f"{waiting} waiting" if waiting else ""]
    return [f"as it was at {clock(said['at'], now)}, {ago(said['at'], now)}",
            ", ".join(filter(None, were)) or "nothing was running or waiting",
            *_table(_results(said, now, clock))]


def _standing_first(said: dict[str, Any]) -> list[dict[str, Any]]:
    """What needs you, a node that is off before the failures: its row has the command that turns it on."""
    return sorted(said["needs_you"], key=lambda need: not need.get("off"))


def _tooltip(said: dict[str, Any], tries: Tries, now: float) -> str:
    title = words.state_text(said, now)
    if said["state"] == UNREACHABLE:
        tried = "tried at home and through the relay" if tries.paired else "tried at home, over ssh"
        why = words.need_texts(_standing_first(said)[:1], said, now)[1:] if said["look"] else [said["why"]]
        parts = [[f"mulebox: {title}", *filter(None, why), tried, _updated(said, tries, now)]]
        return "\n\n".join("\n".join(part) for part in [*parts, *([_was(said, now)] if said["at"] else [])])
    moment, jobs = said["at"] if said["old"] else now, said["running"][:3]
    parts = [[f"mulebox: {title[0].lower()}{title[1:]}"], words.need_texts(_standing_first(said)[:3], said, now),
             _table([("running", name, words.running(j, moment), j["node"] or "")
                     for j, name in zip(jobs, words.running_names(jobs, now))])]
    if said["counts"]["waiting"]:
        parts[2].append(words.waiting_text(said, moment))
    if said["mine"] and said["state"] != NEEDS_YOU:
        parts.append(["from this dev machine", *_table(_results(said, now, ago))])
    parts.append([*_nodes(said), f"{words.route_text(said, now)}    {_updated(said, tries, now)}"])
    if any(n["kind"] == "failed" for n in said["needs_you"]) and said["route"]["via"] == "lan":
        parts[-1].append("click: open the latest failure")
    return "\n\n".join("\n".join(part) for part in parts if part)


def of(said: dict[str, Any], tries: Tries, now: float) -> dict[str, Any]:
    classes = [_CLASS[said["state"]], *filter(None, [said["look"]]), *(["away"] if said["route"]["via"] == "relay" else []),
               *(["old"] if said["old"] else [])]
    return {"text": escape(_text(said, now)), "alt": classes[0], "class": classes,
            "tooltip": escape(_tooltip(said, tries, now))}
