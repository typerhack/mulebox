"""A node that takes no job, for a bar: paused, turning off (`mulebox off`, which first waits for what
runs), off, or turning on. Read here from what the node said, and said here in words; `look` is what the
icon makes of it. `state` keeps the four words every reader knows, so an older tray shows what it always
did, and `look` says more to those that know it.

The node with the queue says so itself (`off` in its reply, coordinator/off.py), also with its services
stopped, as a request over ssh is answered by a process of its own. From away its remote entry is one of
those services: then what was heard before it went tells `off` from a connection that is lost."""

from __future__ import annotations

from typing import Any

from mulebox.client.bar.text import NOTE, ago, argument, clean, clock
from mulebox.common import pause_text
from mulebox.common.off_mark import OFF, TURNING_OFF, TURNING_ON
from mulebox.common.status import number

PAUSED = "paused"
STATES = (TURNING_OFF, OFF, TURNING_ON)
ENTRY_GONE = "remote.entry_down"  # the gateway answers, and mulebox behind it does not
_BY_OFF = "mulebox off"  # how a pause of `mulebox off` begins its reason (power/queue_link.py)
Said = dict[str, Any]


def _time(value: Any) -> int | None:
    found = number(value)
    return None if found is None else int(found)


def noted(note: Any) -> Said:
    """Who, why and since when, of a pause's note or of the mark of `mulebox off`; `more` is what of
    the who is said last, as a row may be cut."""
    note = note if isinstance(note, dict) else {}
    by = clean(pause_text.short(note), NOTE) if note.get("by") else None
    why = clean(note.get("why"), NOTE)
    if note.get("off") is True:
        why = why.removeprefix(_BY_OFF).removeprefix(": ")
    return {"by": by, "more": clean(pause_text.rest(note), NOTE) or None, "why": why or None,
            "at": _time(note.get("at") or note.get("since"))}


def of_node(row: Said) -> str | None:
    """How far a node other than the one with the queue is with `mulebox off`: its pause says that it
    was made by it, and the worker is the last to stop."""
    note = row.get("drain_note")
    if row.get("draining") is not True or not (
            row.get("off") is True or (isinstance(note, dict) and note.get("off") is True)):
        return None
    return TURNING_OFF if row.get("online") is True else OFF


def mark(body: Said, host: str) -> Said | None:
    """The mark of the node with the queue; `host`: where it is reached, for `mulebox on`."""
    said = body.get("off")
    if not isinstance(said, dict):
        return None
    state = said.get("state") if said.get("state") in STATES else OFF
    return {"state": state, "node": clean(said.get("node")) or None, "host": clean(host, NOTE),
            **noted(said)}


def merged(needs: list[Said], nodes: list[Said], found: Said | None) -> tuple[list[Said], list[Said]]:
    """The needs and the nodes with `found`, the mark, in place of that node's pause. A mark with no name (an
    older node's, or one that cannot be read) is of the one node that `mulebox off` paused; else the node is
    called as it is reached, which may be another name than its own."""
    if found is None:
        return needs, nodes
    if not (name := found["node"]):
        held = [need["node"] for need in needs if need.get("off")]
        name = held[0] if len(held) == 1 else clean(found["host"].rpartition("@")[2])
    found["node"] = name
    own = {"kind": "paused", "what": "node", "node": name, "id": argument(name), "off": found["state"],
           **{key: found[key] for key in ("by", "more", "why", "at", "host")}}
    return ([own, *(n for n in needs if n["kind"] != "paused" or n.get("node") != name)],
            [{**node, "off": found["state"]} if node["name"] == name else node for node in nodes])


def stopped(nodes: list[Said], found: Said | None) -> bool:
    """Whether no job can start on any node: the one with the queue is off or on its way, or a pause took
    the last that could. Then nobody knows when a waiting job starts either."""
    return bool(found) or (any(node["paused"] for node in nodes)
                           and not any(node["online"] and not node["paused"] for node in nodes))


def look(said: Said) -> str | None:
    """`off` or `paused` for the icon, None for what `state` says alone. Off while the queue's node is
    off, or all that could take a job are. Paused while nothing can start on any node: one node among
    several, or a project, keeps the dot. An ask, or a failure where those are said, keeps it too: it
    waits for the owner and holds an agent up, while a pause was meant."""
    found = said.get("off")
    if said["state"] == "unreachable":
        gone = said.get("error") == ENTRY_GONE and found and found["state"] != TURNING_ON
        return OFF if gone else None
    if found and found["state"] == OFF:
        return OFF
    if not said["needs_you"] or any(need["kind"] != "paused" for need in said["needs_you"]):
        return None
    if not stopped(said["nodes"], found):
        return None
    held = [node for node in said["nodes"] if node["paused"]]
    return OFF if not found and all(node.get("off") == OFF for node in held) else PAUSED


def closed(said: Said) -> bool:
    """Whether the node with the queue is off, its dashboard with it."""
    return bool(said.get("off")) and (said["off"]["state"] == OFF or said["look"] == OFF)


# --- in words -------------------------------------------------------------------------------------

def _running_on(said: Said, node: str | None) -> int:
    """How many jobs `mulebox off` waits for there; from away only this machine's projects are known,
    so then none is said."""
    if said["route"]["via"] == "relay":
        return 0
    return sum(job.get("node") == node for job in said["running"])


def state_of(need: Said, said: Said) -> str | None:
    """How far a node is with `mulebox off`; one last heard turning off, whose entry then went, is off."""
    ended = need.get("off") and said["state"] == "unreachable" and said["look"] == OFF
    return OFF if ended else need.get("off")


def _how(need: Said, said: Said, now: float) -> str:
    state = state_of(need, said)
    if state == OFF:
        return f"off since {clock(need['at'], now)}" if need["at"] else "off"
    if state == TURNING_ON:
        return "turning on"
    if state == TURNING_OFF:
        count = _running_on(said, need.get("node"))
        return "turning off" + (f", waits for {count} job{'' if count == 1 else 's'}" if count else "")
    return f"paused {ago(need['at'], now)}" if need["at"] else "paused"


def whose(need: Said) -> str | None:
    """`by alice on alice-mac: moving house (session 1a2b3c4d)`; None where nothing is known."""
    by = f"by {need['by']}" if need.get("by") else ""
    text = f"{by}: {need['why']}" if by and need.get("why") else by or need.get("why") or ""
    return (text + (f" ({need['more']})" if need.get("more") else "")) or None


def name_of(need: Said) -> str:
    return need.get("node") or f"project {need.get('project')}"


def back(need: Said, said: Said) -> str | None:
    """The way back from off, for a terminal: over the owner's ssh, so at home only."""
    if state_of(need, said) != OFF:
        return None
    if said["route"].get("here"):
        return "Turn it on, on that machine: mulebox on"
    where = " at home" if said["state"] == "unreachable" or said["route"]["via"] == "relay" else ""
    return f"Turn it on{where}: mulebox on {need.get('host') or need.get('id') or need.get('node')}"


def lines(need: Said, said: Said, now: float) -> tuple[str, str, list[str]]:
    """A pause, or a node that is off: its name, how it stands, and the lines under those."""
    return name_of(need), _how(need, said, now), [line for line in (whose(need), back(need, said)) if line]


def title(said: Said, now: float) -> str:
    """The icon's tooltip while it has a look of its own."""
    held = [need for need in said["needs_you"] if need["kind"] == "paused"]
    nodes = [need for need in held if need.get("node")]
    if said.get("off"):  # the node with the queue is the first (merged)
        nodes = nodes[:1]
    if len(nodes) > 1:
        return f"{len(nodes)} nodes are {said['look']}, so nothing starts"
    if not nodes:
        return f"All nodes are {said['look']}"
    how = _how(nodes[0], said, now) if nodes[0].get("off") else PAUSED
    return f"{nodes[0]['node']} is {how}"
