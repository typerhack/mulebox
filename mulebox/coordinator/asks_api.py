"""The `asks` request (setting_asks.py): agents asking for more space, the owner's answer, the
settings history and the Agents option, all in one request with an `action`:

- `read` (default): `history` rows of the settings history.
- `ask`: `value`, `reason`, optional `node`, `setting` (`max_size`), `project`, `job_id`,
  `client`; the reply adds `ask`, the stored request, with `state` "waiting" or "applied".
- `answer`: `approve` (bool), optional `node`, `setting`, `value` (another than asked), `note`.
- `undo`: `change`, an id from the settings history.
- `agents`: `option`, "ask" or "allow".
- `password_ask`: `reason`, `client` (who asks, in words): asks the owner to set the dashboard's
  password on the page (password_ask.py). `password_read`: the last ask and what came of it.
- `password_answer`: `what`, "set", "changed", "removed" or "not_now"; the owner's alone.
- `logo`: `logo`, the letter of the one everybody is shown (logo.py); the owner's alone.
- `show_count`: `on`, whether the bar icons show how many jobs run (shown.py); from a dev machine's key
  at home too, with the `agent` that ran it.

`by` names who answered, for the history: "the dashboard, from <address>" from the dashboard,
else the command and dev machine. Replied `asks_ok`: `asks` (waiting), `changes`, `agents`, `show_count`; the
`password_` ones add `password_ask`, `logo` adds `logo` and `at`.
"""

from __future__ import annotations

from mulebox.common.protocol import Message, MessageType
from mulebox.coordinator import logo, password_ask, setting_asks, shown
from mulebox.coordinator import validate as v
from mulebox.coordinator.context import Request
from mulebox.coordinator.errors import BadRequest

ACTIONS = ("read", "ask", "answer", "undo", "agents", "password_ask", "password_read",
           "password_answer", "logo", "show_count")


def control(req: Request) -> Message:
    action = v.text(req.body, "action", "read")
    if action not in ACTIONS:
        raise BadRequest(f"action: one of {', '.join(ACTIONS)}")
    history = v.integer(req.body, "history", 50, 1, 500)
    by = (v.text(req.body, "by", None) or "a command")[:200]
    extra = {}
    if action in ("read", "password_read"):
        with req.store.read() as conn:
            if action == "password_read":
                extra["password_ask"] = password_ask.last(conn)
            return req.reply(MessageType.ASKS_OK, {**setting_asks.body(conn, history),
                                                   shown.COUNT: shown.count(conn), **extra})
    with req.store.write() as conn:
        if action == "ask":
            extra["ask"] = setting_asks.ask(conn, req.body, req.now)
        elif action == "answer":
            extra["change_id"] = setting_asks.answer(
                conn, v.text(req.body, "node", None), v.text(req.body, "setting", "max_size"),
                v.flag(req.body, "approve"), v.text(req.body, "value", None),
                (v.text(req.body, "note", None) or None), by, req.now)
        elif action == "undo":
            extra["change_id"] = setting_asks.undo(conn, v.text(req.body, "change"), by, req.now)
        elif action == "password_ask":
            extra["password_ask"] = password_ask.ask(
                conn, v.text(req.body, "reason", ""), v.text(req.body, "client", "an agent"), req.now)
            extra["dashboard"] = req.dashboard
        elif action == "password_answer":
            password_ask.answer(conn, v.text(req.body, "what"), by, req.now)
        elif action == "logo":
            picked = logo.pick(conn, v.text(req.body, "logo"), by, req.now)
            extra["logo"] = {"logo": picked["logo"], "at": picked["at"]}
        elif action == "show_count":
            shown.set_count(conn, v.flag(req.body, "on", None), by, v.text(req.body, "agent", None),
                            req.caller, req.now)
        else:
            setting_asks.set_option(conn, v.text(req.body, "option"), by, req.now)
        return req.reply(MessageType.ASKS_OK, {**setting_asks.body(conn, history),
                                               shown.COUNT: shown.count(conn), **extra})
