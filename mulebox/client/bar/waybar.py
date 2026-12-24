"""The object as Waybar's JSON, for `--waybar` (the mockup's 6 A): marks and counts in `text`, the
state in `alt` and `class`, the facts in `tooltip`. Waybar reads Pango markup, so every name is
escaped here, and only here."""

from __future__ import annotations

from typing import Any
from xml.sax.saxutils import escape

from mulebox.client.bar import menu
from mulebox.client.bar.status import (IDLE, NEEDS_YOU, RUNNING, UNREACHABLE, Tries, name_of,
                                       outcome_words)
from mulebox.client.bar.text import ago, clock, length

_CLASS = {IDLE: "idle", RUNNING: "running", NEEDS_YOU: "needs", UNREACHABLE: "unreachable"}


def _text(said: dict[str, Any], now: float) -> str:
    counts, state = said["counts"], said["state"]
    if state == UNREACHABLE:
        return f"× {clock(said['at'], now)}" if said["at"] else "×"
    jobs = f"● {counts['running']}" + (f" +{counts['waiting']}" if counts["waiting"] else "")
    busy = jobs if counts["running"] or counts["waiting"] else ""
    said_so = [f"! {counts['needs_you']}", busy] if state == NEEDS_YOU else [busy or "○"]
    text = "  ".join(filter(None, said_so))
    return f"{text} ⇄" if said["route"]["via"] == "relay" else text


def _table(rows: list[tuple[str, ...]]) -> list[str]:
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))] if rows else []
    return ["  ".join(cell.ljust(w) for cell, w in zip(r, widths)).rstrip() for r in rows]


def _nodes(said: dict[str, Any]) -> list[str]:
    away = said["route"]["via"] == "relay"
    return _table([tuple(menu.node_text(n, away).split(": ", 1)) for n in said["nodes"][:4]])


def _results(said: dict[str, Any], now: float, when: Any) -> list[tuple[str, ...]]:
    return [(outcome_words(j), name_of(j), when(j["finished_at"], now)) for j in said["mine"][:3]]


def _tooltip(said: dict[str, Any], tries: Tries, now: float) -> str:
    if said["state"] == UNREACHABLE:
        tried = "tried at home and through the relay" if tries.paired else "tried at home, over ssh"
        updated = menu.updated_text(said, tries, now)
        parts = [[f"mulebox: {menu.title(said)}", tried, updated[0].lower() + updated[1:]]]
        if said["at"]:
            was = menu.as_it_was(said, tries, now)
            parts.append([f"as it was at {clock(said['at'], now)}, {ago(said['at'], now)}",
                          was[3]["text"], *_table(_results(said, now, clock))])
        return "\n\n".join("\n".join(part) for part in parts)
    moment = said["at"] if said["old"] else now
    title = menu.title(said)
    parts = [[f"mulebox: {title[0].lower()}{title[1:]}"],
             [menu.need_text(n, now) for n in said["needs_you"][:3]],
             _table([("running", name_of(j), "" if j["started_at"] is None
                      else length(moment - j["started_at"]), j["node"] or "")
                     for j in said["running"][:3]])]
    if said["counts"]["waiting"]:
        parts[2].append(menu.waiting_text(said, moment))
    if said["mine"] and said["state"] != NEEDS_YOU:
        parts.append(["from this dev machine", *_table(_results(said, now, ago))])
    route, updated = menu.route_text(said, now)[1], menu.updated_text(said, tries, now)
    parts.append([*_nodes(said), f"{route[0].lower()}{route[1:]}    {updated[0].lower()}{updated[1:]}"])
    if any(n["kind"] == "failed" for n in said["needs_you"]) and said["route"]["via"] == "lan":
        parts[-1].append("click: open the latest failure")
    return "\n\n".join("\n".join(part) for part in parts if part)


def of(said: dict[str, Any], tries: Tries, now: float) -> dict[str, Any]:
    classes = [_CLASS[said["state"]], *(["away"] if said["route"]["via"] == "relay" else []),
               *(["old"] if said["old"] else [])]
    return {"text": escape(_text(said, now)), "alt": classes[0], "class": classes,
            "tooltip": escape(_tooltip(said, tries, now))}
