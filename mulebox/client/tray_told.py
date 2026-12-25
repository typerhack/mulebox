"""After `mulebox tray` changed this dev machine's icon, one light question to the node, so that the
"Bar icon" category of its dashboard shows the change at once (every request says where the icon
stands, dev_machine.py). A node out of reach hears it with the next command: nothing fails for it."""

from __future__ import annotations

from mulebox.client import node_here
from mulebox.client.remote import Remote, request
from mulebox.common.config import load_client_config
from mulebox.common.errors import MuleboxError
from mulebox.common.protocol import MessageType

CONNECT_S, ANSWER_S = 2, 2.0


def tell() -> None:
    try:
        if node_here.is_node():
            return  # its worker says it (worker/desktop_icon.py)
        remote = Remote(load_client_config())
        remote.connect_timeout_s, remote.call_timeout_s = CONNECT_S, ANSWER_S
        remote.call(request(MessageType.ASKS, action="read", history=1))
    except (MuleboxError, OSError, ValueError):
        pass
