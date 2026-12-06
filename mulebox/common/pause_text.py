"""How a pause's note reads (design.md, Pauses say who and why): one wording for the node's
waiting reasons and the dev machine's `mulebox project paused` (coordinator/pause_notes.py)."""

from __future__ import annotations

import time
from typing import Any


def who(note: dict[str, Any] | None) -> str:
    """'Claude Code (session 1a2b3c4d) on alice-mac, from example-app', or 'someone' if unknown."""
    by = (note or {}).get("by") or {}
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
