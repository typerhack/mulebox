"""What the owner may allow a device to do from away, said so that an agent can pass it on: what
is off, who turns it on and exactly where, and what to do after (design.md, What a device may do).

One text for the coordinator's refusals (away_jobs.py, principal.py) and `mulebox doctor`, which
says it before a job is sent (client/doctor_away.py). `ask` gives a program the same facts, in the
error's JSON (error_report.py). `at_node` is the dashboard's address on the node itself, from its
node.toml (dashboard_address.py), or None where it is not known; its LAN address is never told to
a device that is away (coordinator/remote_views.py). `from_here`: whether the gateway on the node takes
the change from away too, on the Remote access page the dev machine opens there (M36); it says so
itself, as an older one takes it at home only.
"""

from __future__ import annotations

import re
from typing import Any

PAGE = "/#/remote"
OPEN = "mulebox dashboard open"  # away, the page is this dev machine's own (dashboard/away)
ASK_ROUTE = "/#/ask/"  # one question's page (M36.5), in both dashboards
ASK_ID = re.compile(r"ask-[0-9a-f]{12}")
# What a client can do with a refusal, said by itself in its submit (`"can": ["asks-v1"]`): one from before
# questions has neither `--ask` nor `remote.ask_declined`, and gets the fix it knows.
CAN, ASKS = "can", "asks-v1"
COMPOSE_CONTROL, PROJECT_CONTROL = "Compose from away", "Add a project"

Allow = tuple[str, dict[str, Any]]  # the fix, and the same as fields


def _screen(at_node: str | None) -> str:
    here = f" ({at_node}{PAGE} on the node's own screen)" if at_node else ""
    return f"`{OPEN}` there, then the page Remote access{here}, Devices,"


def _ask(what: str, project: str, device: str, command: str, control: str,
         at_node: str | None, from_away: str | None = None) -> dict[str, Any]:
    page = {"page": "Remote access", "control": control}
    return {"what": what, "project": project, "device": device, "code": True,
            "at_home": command, "from_away": from_away,
            "dashboard": {**page, "at_node": f"{at_node}{PAGE}" if at_node else None}}


def _where(from_here: bool, project: str) -> str:
    """The way from away, where there is one, and how the way at home begins."""
    if not from_here:
        return "It works only at home"
    return (f"From here: `{OPEN}` on this dev machine, the page Remote access, {project}, "
            f"\"{COMPOSE_CONTROL}\" (no such page there: upgrade this dev machine's mulebox first). "
            "Or at home")


def compose(project: str, device: str, at_node: str | None = None, from_here: bool = False) -> Allow:
    """Compose jobs of `project` from `device`: allowed at home, and `from_here` where that works."""
    command = f"mulebox remote projects --device {device} --compose-on {project}"
    fix = (f"ask your user to allow compose jobs of {project} for this dev machine, once, with a "
           f"code from their authenticator app. {_where(from_here, project)}: `{command}` at a "
           f"terminal; or {_screen(at_node)} {device}, {project}, \"{COMPOSE_CONTROL}\". Then send "
           "the job again, from anywhere; until then it runs only at home")
    return fix, _ask("compose jobs from away", project, device, command, COMPOSE_CONTROL, at_node,
                     OPEN if from_here else None)


def use(project: str, device: str, at_node: str | None = None) -> Allow:
    """Any job of `project` from `device`: one code adds it, from away too."""
    command = f"mulebox remote projects --device {device} --add {project}"
    away = "mulebox check --code <code>"
    fix = (f"ask your user for one code from their authenticator app, then `{away}` (`mulebox run` "
           f"takes it too): it adds {project} for this dev machine, from here, and is not asked "
           f"again. At home also `{command}`, or {_screen(at_node)} {device}, "
           f"\"{PROJECT_CONTROL}\"")
    return fix, _ask("jobs from away", project, device, command, PROJECT_CONTROL, at_node, away)


def question(kind: str, project: str, device: str) -> str:
    """The question itself, as the agent gives it to its user and the page asks it."""
    what = f"run compose jobs of {project}" if kind == "compose" else f"send jobs of {project}"
    return f"Let {device} {what} from away?"


def takes_questions(body: dict[str, Any]) -> bool:
    can = body.get(CAN)
    return isinstance(can, list) and ASKS in can


def open_ask(ask_id: str) -> str:
    return f"{OPEN} --ask {ask_id}"


def asked(one: dict[str, Any], at_node: str | None, before: dict[str, Any]) -> Allow:
    """A refusal whose question the node keeps (coordinator/permission_asks.py): what the agent gives
    its user, and how to go on. `before`: the refusal's fields without it."""
    said, command = question(one["kind"], one["about"], one["device"]), open_ask(one["id"])
    fields = {**before, "id": one["id"], "state": one["state"], "question": said, "command": command,
              "from_away": command}
    if one["state"] == "declined":
        return declined(one), {**fields, "from_away": None}
    screen = f" (on the node's own screen: {at_node}{ASK_ROUTE}{one['id']})" if at_node else ""
    fix = (f"give your user this question and this command, as they are: \"{said}\" `{command}`"
           f"{screen}. They answer on that page with a code from their authenticator app; never ask "
           "for the code. Send the job again once they allowed it")
    return fix, fields


def declined(one: dict[str, Any]) -> str:
    """What "Not now" means for the agent."""
    what = "compose jobs of" if one["kind"] == "compose" else "jobs of"
    return (f"your user said not now to {what} {one['about']} from away, and is not asked again for "
            "7 days. Go on without this job, or run it at home; if they change their mind, they allow "
            f"it on the page Remote access (`{OPEN}`)")


def before(kind: str, project: str, by_hand: str, can_ask: bool) -> str:
    """What is refused, said before a job is sent (doctor, `mulebox remote status`), and how to ask."""
    what = f"{'compose jobs' if kind == 'compose' else 'jobs'} of {project} are refused from away: "
    if not can_ask:
        return what + by_hand
    return (f"{what}`mulebox remote ask` gives the question and the command for your user; or send the "
            "job: it says the same, waits 10 minutes for their answer and then starts by itself")
