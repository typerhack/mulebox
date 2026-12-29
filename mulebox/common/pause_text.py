"""How a pause's note reads (design.md, Pauses say who and why): one wording for the node's
waiting reasons and the dev machine's `mulebox project paused` (coordinator/pause_notes.py)."""

from __future__ import annotations

import time
from typing import Any


def _by(note: dict[str, Any] | None) -> dict[str, Any]:
    by = (note or {}).get("by")
    return by if isinstance(by, dict) else {}


def short(note: dict[str, Any] | None) -> str:
    """'Claude Code on alice-mac', where there is little room; `rest` says the other half."""
    return who({"by": {k: str(v).removesuffix(".local") for k, v in _by(note).items() if k not in ("session", "from")}})


def rest(note: dict[str, Any] | None) -> str:
    """'session 1a2b3c4d, from example-app'; empty when neither is known."""
    by = _by(note)
    parts = [f"session {str(by['session'])[:8]}" if by.get("session") else "", f"from {by['from']}" if by.get("from") else ""]
    return ", ".join(filter(None, parts))


def who(note: dict[str, Any] | None) -> str:
    """'Claude Code (session 1a2b3c4d) on alice-mac, from example-app', or 'someone' if unknown."""
    by = _by(note)
    name = by.get("agent") or by.get("person")
    if name and by.get("session"):
        name = f"{name} (session {by['session'][:8]})"
    parts = [name or "someone"]
    if by.get("machine"):
        parts.append(f"on {by['machine']}")
    text = " ".join(parts)
    return f"{text}, from {by['from']}" if by.get("from") else text


def describe(note: dict[str, Any] | None) -> str:
    """'by <who> at 09:20: <why>', for a reason line; 'by someone' when no note was kept."""
    if not note:
        return "by someone (made before mulebox kept who)"
    when = time.strftime("%H:%M", time.localtime(float(note.get("at") or 0)))
    why = note.get("why")
    return f"by {who(note)} at {when}" + (f': "{why}"' if why else ", no reason given")
