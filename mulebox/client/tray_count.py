"""`mulebox tray count [on|off]`: whether the icons in the desktops' bars show how many jobs run (M31.6).
One setting for the whole mulebox, kept on its node (coordinator/shown.py), so it reaches every machine's
icon and changes no file here. Off until somebody turns it on; the owner's key at home may, a device
from away and a worker may not."""

from __future__ import annotations

import os
import socket
from typing import Any

from mulebox.client import actor
from mulebox.client.commands import connect
from mulebox.client.remote import CoordinatorError, request
from mulebox.common.protocol import MessageType


def count(switch: str | None) -> dict[str, Any]:
    """`{"show_count": bool}` as it is now, after the change when `switch` is on or off."""
    remote = connect(on_node=True)
    said = remote.call(request(MessageType.ASKS, action="read", history=1)).body.get("show_count")
    if said is None:
        raise CoordinatorError("the node's mulebox is older and has no number for the icon",
                               error_code="node.refused", fix="upgrade the node: mulebox setup <node>")
    if switch is not None:
        agent = actor.agent(os.environ)
        by = f"{agent or '`mulebox tray count`'} on {socket.gethostname() or 'a dev machine'}"
        said = remote.call(request(MessageType.ASKS, action="show_count", on=switch == "on", by=by,
                                   agent=agent, history=1)).body["show_count"]
    return {"show_count": said}


def lines(state: dict[str, Any]) -> list[str]:
    if state["show_count"]:
        return ["the icon of every machine shows how many jobs run when more than one does",
                "turn it off: mulebox tray count off"]
    return ["no number beside the icon; turn it on for every machine with `mulebox tray count on`"]
