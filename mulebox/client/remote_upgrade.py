"""`mulebox remote upgrade`: the node upgrades itself to a signed release, asked from away with one
2FA code (design.md, Upgrading the node from away; M27.20).

    mulebox remote upgrade <version> --code - [--node NAME] [--detach] [--json]
    mulebox remote upgrade --follow <job> [--json]

Only through the relay: at home the owner upgrades over ssh (`mulebox setup`). The request carries
the version, the node and the code; the gateway checks with the node first, so no code is spent on
one that cannot, then takes the code off. The node fetches the release from GitHub itself,
checks it against the owner's signature and installs it when idle, with the 60 s trial. This side
follows the row (setup_follow.py) through the gateway's restart, and says an unknown outcome as
unknown, never as failed.
"""

from __future__ import annotations

import getpass
import sys
from collections.abc import Callable
from typing import Any

from mulebox.client import setup, setup_follow
from mulebox.client.remote import CoordinatorError, Remote, refusal, request
from mulebox.common.errors import MuleboxError
from mulebox.common.protocol import MessageType

Say = Callable[[str], None]
OLDER_GATEWAY = "remote.not_allowed"  # an older gateway has `upgrade` off its allow list


class UpgradeAway(MuleboxError):
    error_code = "upgrade.at_home"


def _ask(remote: Remote, **body: Any) -> dict[str, Any]:
    reply = remote.call(request(MessageType.UPGRADE, **body))
    if reply.type == MessageType.ERROR:
        raise refusal(reply.body)
    return reply.body


def node_named(remote: Remote, node: str | None) -> str:
    """`node`, or the node when the cluster has one worker; else which to name."""
    if node:
        return node
    reply = remote.call(request(MessageType.MACHINES))
    if reply.type == MessageType.ERROR:
        raise refusal(reply.body)
    names = sorted(row["worker"] for row in reply.body.get("workers") or [])
    if len(names) == 1:
        return names[0]
    raise UpgradeAway(f"the cluster has {len(names)} nodes ({', '.join(names) or 'none'}): "
                      "name one with `--node`", error_code="request.invalid")


def ask(remote: Remote, version: str, node: str, code: str | None,
        read_code: Callable[[], str] | None, say: Say) -> dict[str, Any]:
    """The release row the node made, or found waiting for the same version."""
    if not remote.route.relay:
        raise UpgradeAway("at home the node is upgraded over ssh, not from away")
    body = {"action": "release", "version": version, "node": node}
    try:
        return _ask(remote, **body, code=code or "")
    except CoordinatorError as exc:
        if exc.error_code == OLDER_GATEWAY:
            raise UpgradeAway("the node's gateway is older than upgrades from away",
                              error_code="upgrade.unsupported") from exc
        if exc.error_code != "remote.code_needed" or code or read_code is None:
            raise
        say("upgrading the node from away needs a code from your authenticator app")
    return _ask(remote, **body, code=read_code().strip())


def follow(remote: Remote, job_id: str, say: Say, **timing: Any) -> dict[str, Any]:
    """Follow the row to its end; its last state, as the device reads it."""
    later = f"`mulebox remote upgrade --follow {job_id}` once the node answers"
    try:
        return setup_follow.follow(remote, job_id, say, ask=lambda: _ask(
            remote, action="follow", job_id=job_id), later=later, **timing)
    except setup.SetupError as exc:
        raise UpgradeAway(f"how upgrade {job_id} ended is not known yet: {exc}",
                          error_code="upgrade.no_answer") from exc


def ended(body: dict[str, Any], say: Say) -> int:
    """Says how the row ended; the exit code."""
    job, node, version = body["job_id"], body.get("worker"), body.get("version")
    outcome = body.get("outcome")
    if outcome == "passed":
        say(f"upgraded {node} to {version}: its services passed their trial")
        return 0
    if outcome == "cancelled":
        say(f"upgrade {job} was cancelled before it installed; {node} runs as before")
        return 1
    if body.get("why"):  # its fetch or check, before anything was installed
        say(f"upgrade {job} stopped before installing: {body['why']}")
        return 4 if "check_failed" in body["why"] or "not_signed" in body["why"] else 1
    say(f"upgrade {job} ended {outcome}; a failed trial puts the version before back, so {node} "
        "runs as it did")
    return 1


def read_code() -> str:
    if not sys.stdin.isatty():
        raise UpgradeAway("the node asks a code: give it with `--code -` on stdin",
                          error_code="remote.code_needed")
    return getpass.getpass("mulebox: the code your authenticator app shows: ")
