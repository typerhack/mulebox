"""`mulebox setup <machine> --when-idle`: the upgrade as a row in line, followed from here (M32.2).

The bundle goes to the machine and into its line as `--queued` sends it (client/setup_queued.py):
first in line, so nothing new starts there, and the machine's own waiter installs it once the
running jobs end (worker/upgrade_wait.py). So the dev machine never holds the install: one that
dies mid-way stops nothing, and the row ends the same (design.md, An upgrade you can watch).
This side only follows the row, saying each change, and goes on with the rest of setup once it
passed. Ctrl-C while it waits cancels it; once it installs, the install goes on without us.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from mulebox.client import setup, setup_queued
from mulebox.client.remote import CoordinatorError, Remote, refusal, request
from mulebox.common.config import ClientConfig, client_config_path, load_client_config
from mulebox.common.errors import MuleboxError
from mulebox.common.protocol import MessageType
from mulebox.common.units import duration

ASK_EVERY_S = 5.0
STEP_WORDS = {"install": "the new version goes in", "restart": "the services restart, so the "
              "node may not answer a while", "trial": "the 60 s trial of the services",
              "gateway": "the gateway's service upgrades", "programs": "what the node offers"}
SILENT_FOR_S = 1800.0  # past the row's install lease (coordinator/upgrades.py INSTALL_LEASE_S)
_ACTIVE = ("starting", "running", "cleaning")


def coordinator_for(target: str, job_id: str) -> Remote:
    """The coordinator that holds the row: this dev machine's own when it knows the row, as
    `target` may be a worker-only node; else `target` itself, a node of another cluster."""
    path = client_config_path()
    if path.exists():
        config = load_client_config(path)
        own = Remote(ClientConfig(coordinator=config.coordinator, remote_bin=config.remote_bin,
                                  connect_timeout_s=setup.CONNECT_S), owner=True)
        try:
            _ask(own, MessageType.STATUS, job_id)
            return own
        except (MuleboxError, OSError):
            pass
    return setup.remote_for(target)


def _ask(remote: Remote, type_: MessageType, job_id: str) -> dict[str, Any]:
    reply = remote.call(request(type_, job_id=job_id))
    if reply.type == MessageType.ERROR:
        raise refusal(reply.body)
    return reply.body


def describe(body: dict[str, Any]) -> str:
    """One line for where the row stands now."""
    state = body.get("state")
    fetching = [row for row in body.get("steps") or []
                if row.get("stage") == "prepare" and row.get("finished_at") is None]
    if state == "queued" and fetching:  # a release the node fetches itself (M27.20)
        return "the node fetches the signed release and checks it"
    if state == "queued":
        place = f"#{body['position']} in line" if body.get("position") else "in line"
        why = body.get("waiting_for")
        return f"the upgrade waits, {place}" + (f": {why}" if why else "")
    if state in _ACTIVE:
        under_way = [row["stage"] for row in body.get("steps") or []
                     if row.get("stage") in STEP_WORDS and row.get("finished_at") is None]
        if under_way:
            return f"installing: {STEP_WORDS[under_way[-1]]}"
        return "installing; the node's services restart during it, so it may not answer a while"
    return f"the upgrade is {state}"


def usual_text(usual: Any) -> str:
    """What an upgrade usually takes on this node, said once as it starts installing (M32.4)."""
    if not isinstance(usual, dict) or not usual.get("job_s") or not usual.get("runs"):
        return "no usual time yet: no earlier upgrade here reported its steps"
    runs = usual["runs"]
    return (f"usually about {duration(usual['job_s'])} here, "
            f"from {runs} upgrade{'' if runs == 1 else 's'}")


def follow(remote: Remote, job_id: str, say: setup.Say,
           sleep: Any = time.sleep, clock: Any = time.monotonic,
           ask: Callable[[], dict[str, Any]] | None = None,
           later: str | None = None) -> dict[str, Any]:
    """Say each change of the row until it ends; its last status. `ask` reads the row (its
    `status` by default; from away, the device's `follow`, client/remote_upgrade.py), and `later`
    says how to come back to it when the node stays silent."""
    ask = ask or (lambda: _ask(remote, MessageType.STATUS, job_id))
    later = later or f"`mulebox status {job_id}` says how the upgrade ended once it answers"
    told: str | None = None
    usual_said = False
    silent_since: float | None = None
    while True:
        try:
            body = ask()
        except (MuleboxError, OSError) as exc:
            silent_since = silent_since if silent_since is not None else clock()
            if clock() - silent_since > SILENT_FOR_S:
                raise setup.SetupError(
                    f"the node has not answered for {int(SILENT_FOR_S // 60)} min: {exc}. "
                    f"{later}") from exc
            if told != "silent":
                say("the node does not answer now; asking again")
                told = "silent"
            sleep(ASK_EVERY_S)
            continue
        silent_since = None
        if body.get("outcome"):
            return body
        line = describe(body)
        if line != told:
            say(line)
            told = line
        if not usual_said and body.get("state") in _ACTIVE:
            say(usual_text(body.get("usual")))
            usual_said = True
        sleep(ASK_EVERY_S)


def _stopped(remote: Remote, job_id: str, say: setup.Say) -> None:
    """Ctrl-C: a waiting upgrade is taken back; one installing goes on, as stopping it half way
    would leave the node worse off. The coordinator decides which, in one request."""
    try:
        _ask(remote, MessageType.CANCEL, job_id)
    except CoordinatorError as exc:
        if exc.code == "conflict":
            say(f"the upgrade installs on the node and goes on; `mulebox status {job_id}` "
                "follows it")
            return
        say(f"could not cancel the upgrade: {exc}. `mulebox cancel {job_id}` takes it back")
        return
    except (MuleboxError, OSError) as exc:
        say(f"could not cancel the upgrade: {exc}. `mulebox cancel {job_id}` takes it back")
        return
    say(f"cancelled the upgrade {job_id}; the node takes jobs again")


def report_sent(remote: Remote, queued: setup_queued.Queued) -> None:
    """Prepare and send, done here before the row was made, onto its steps (M32.3). A
    coordinator before steps says no, and the row simply shows none."""
    try:
        remote.call(request(MessageType.UPGRADE, action="step", job_id=queued.job_id,
                            steps=queued.steps))
    except (MuleboxError, OSError):
        pass


def upgrade_in_line(target: str, say: setup.Say) -> None:
    """Put the upgrade in line on `target` and follow it to its end. Raises setup_queued.TooOld
    for a machine whose mulebox has no queued upgrades, and SetupError if it did not pass."""
    queued = setup_queued.run(target, say, follow=True)
    job_id = queued.job_id
    remote: Remote | None = None
    try:
        remote = coordinator_for(target, job_id)
        report_sent(remote, queued)
        body = follow(remote, job_id, say)
    except KeyboardInterrupt:
        _stopped(remote or setup.remote_for(target), job_id, say)
        raise
    if body["outcome"] == "cancelled":
        raise setup.SetupError(f"the upgrade {job_id} was cancelled while it waited (from the "
                               "dashboard or `mulebox cancel`); nothing was installed")
    if body["outcome"] != "passed":
        raise setup.SetupError(f"the upgrade {job_id} ended {body['outcome']}; what the "
                               f"installer printed: `mulebox logs {job_id}`")
    say("the upgrade installed and its services passed their trial")
