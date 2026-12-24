"""`mulebox dashboard password --ask WHY` and `--asked`, on a dev machine (M35.1): an agent asks the
owner to set the dashboard's password. The owner types it on the page; neither command ever
carries it.
"""

from __future__ import annotations

import argparse
import time
from typing import Any

from mulebox.client import actor
from mulebox.client.commands import connect
from mulebox.client.guard import guarded
from mulebox.client.remote import request
from mulebox.client.report import format_duration
from mulebox.common import dashboard_address
from mulebox.common.protocol import MessageType

ROUTE = "/#/settings/password"
CAME = {"waiting": "no answer yet", "set": "the owner set a password",
        "changed": "the owner changed the password", "removed": "the owner removed the password",
        "not_now": "the owner said not now"}


def _call(**body: Any) -> dict[str, Any]:
    return connect(owner=False).call(request(MessageType.ASKS, history=1, **body)).body


def _go(args: argparse.Namespace) -> int:
    if args.asked:
        ask = _call(action="password_read").get("password_ask")
        if not ask:
            print("nobody asked for a dashboard password")
            return 0
        ago = format_duration(time.time() - float(ask["asked_at"]))
        print(f"{CAME.get(ask['state'], ask['state'])} (asked {ago} ago: {ask['reason']})")
        return 0
    body = _call(action="password_ask", reason=args.ask, client=actor.who_text())
    found = dashboard_address.place(body.get("dashboard"))
    link = f"{found}{ROUTE}" if found and found.startswith("http") else found
    print("asked: the owner sees it under Notices on the dashboard, and types the password there")
    if link:
        print(f"or give them this: {link}")
    print("`mulebox dashboard password --asked` says what came of it, never the password")
    return 0


run = guarded(_go)
