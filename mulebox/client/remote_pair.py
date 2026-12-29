"""Pairing this dev machine for remote access, and the node's devices table (design.md, Remote
access through a relay, Pairing, at home only; M27.4).

`pair` runs at home, over the SSH the dev machine already trusts (the user's own login, as setup
does), never through the relay:
1. `mulebox-link key` makes a new device key in `~/.mulebox/remote/`; its private half never
   leaves that file.
2. Its public half goes to the node's gateway (`mulebox remote-gateway`, gateway_admin.py), which
   makes the trust root at the first pairing and answers with the key's fingerprint as it saw it
   and its own key's: both are shown here, and the code compares the whole fingerprint.
3. The owner's one 2FA secret is made on the node by `mulebox-gateway init`, the last line of
   the one-time sudo step, which shows its QR code there; a pairing asks a code of that app, and
   the gateway refuses it (`remote.two_factor_unset`) until init ran. Only in the store for
   trying it out, under the node's own user, does the first pairing make the secret, shown here
   as a QR code, only at a terminal, so an agent's output never holds it.
4. The code goes back; the gateway signs the device's certificate, and it is kept here
   (remote_state.py) with the gateway's key pinned.
"""

from __future__ import annotations

import contextlib
import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mulebox.client import device_key, owner_ssh, relay_sync, remote_state
from mulebox.client.remote import Remote, request
from mulebox.common import relay_files, rust_bins
from mulebox.common.config import ClientConfig
from mulebox.common.device_config import NAME
from mulebox.common.error_codes import CODES, FAILED, REFUSED, USAGE
from mulebox.common.errors import MuleboxError
from mulebox.common.protocol import MessageType

Say = Callable[[str], None]
CODE_TRIES = 3
LINK_TIMEOUT_S = 30


class RemoteError(MuleboxError):
    """A refusal from the node, or a step here that failed; exit 4 unless its code says else."""

    error_code = "node.refused"


class RemoteUsage(RemoteError):
    """Exit 2: something to set up first (error_codes.py gives each code its exit)."""


class RemoteFailed(RemoteError):
    """Exit 1."""


def error(message: str, code: str) -> RemoteError:
    """The error for `code`, of the class its exit code in the table calls for."""
    exit_code = CODES[code].exit if code in CODES else REFUSED
    kind = {USAGE: RemoteUsage, FAILED: RemoteFailed}.get(exit_code, RemoteError)
    return kind(message, error_code=code)


# For `guarded` (client/guard.py): the exit code and default code of each class.
KINDS = (((rust_bins.MissingBinary, RemoteUsage), USAGE, "remote.not_installed"),
         ((RemoteFailed,), FAILED, "remote.internal"), ((RemoteError,), REFUSED, "node.refused"))


def ask(config: ClientConfig, request: dict[str, Any]) -> dict[str, Any]:
    """One request to the node's gateway; its reply, or RemoteError with the gateway's code."""
    answer = owner_ssh.run(config, ["remote-gateway"], json.dumps(request).encode())
    if answer.too_old_for("remote-gateway"):
        raise RemoteError(f"the mulebox on {config.coordinator} has no remote access yet",
                          error_code="node.too_old")
    lines = answer.stdout.strip().splitlines()
    try:
        reply = json.loads(lines[-1])
    except (ValueError, IndexError):
        raise RemoteError(f"{config.coordinator} gave no answer: "
                          f"{answer.stderr.strip() or answer.exit_code}",
                          error_code="node.protocol") from None
    if not isinstance(reply, dict):
        raise RemoteError(f"{config.coordinator} gave an answer that is not an object",
                          error_code="node.protocol")
    if not reply.get("ok"):
        code = reply.get("error")
        raise error(str(reply.get("message") or "refused"),
                    code if code in CODES else "node.refused")
    return reply


def _link(args: list[str], stdin: str | None = None) -> str:
    program = rust_bins.find("mulebox-link")
    try:
        done = subprocess.run([program, *args], input=stdin, capture_output=True, text=True,
                              timeout=LINK_TIMEOUT_S, check=False,
                              stdin=None if stdin is not None else subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as exc:
        raise error(f"mulebox-link did not run: {exc}", "remote.not_installed") from exc
    if done.returncode != 0:
        raise error(f"mulebox-link: {done.stderr.strip()}", "remote.internal")
    return done.stdout


def make_key() -> dict[str, Any]:
    """A new device key beside the one in use; its public half."""
    path = remote_state.folder() / remote_state.NEW_KEY
    path.unlink(missing_ok=True)
    return json.loads(_link(["key", "--out", str(path)]))


def interactive() -> bool:
    """A person at a terminal, who can scan a QR code and type a code."""
    return sys.stdin.isatty() and sys.stderr.isatty()


def pair(config: ClientConfig, say: Say, name: str | None, code: str | None,
         read_code: Callable[[], str]) -> dict[str, Any]:
    """Pairs this dev machine; what is kept of the pairing."""
    name = name or config.device_name or device_key.default_name()
    if not NAME.fullmatch(name):
        raise RemoteError(f"bad device name {name!r}: letters, digits, dots, dashes and "
                          "underscores, at most 63", error_code="remote.device_invalid")
    person = interactive()
    made = make_key()
    try:
        begun = ask(config, {"command": "pair_begin", "name": name,
                             "algorithm": made["algorithm"], "public_key": made["public_key"],
                             "label": config.coordinator, "setup_ok": person})
        if begun["fingerprint"] != made["fingerprint"]:
            raise RemoteError("the node received another key than this dev machine made: "
                              "something between them changed it; nothing was paired",
                              error_code="remote.device_invalid")
        say(f"this dev machine's key:  {made['short']}   ({name})")
        say(f"the node received:       {begun['short']}")
        say(f"the node's gateway key:  {begun['gateway_short']}")
        if not begun.get("protected"):
            say(f"warning: the gateway's keys on {config.coordinator} are under the node's own "
                "user, where a job could read them; docs/install.md, Pairing a dev machine, "
                "has the one sudo step that moves them to a user of their own")
        if begun["needs"] == "setup":
            _show_setup(begun, say)
        done = _finish(config, begun, code, read_code if person else None, say)
        kept = remote_state.keep(done, config.coordinator)
        if len(done.get("relays") or []) > 1:
            _relays(config, say)
    finally:
        (remote_state.folder() / remote_state.NEW_KEY).unlink(missing_ok=True)
    return {**kept, "protected": bool(begun.get("protected"))}


def _relays(config: ClientConfig, say: Say) -> None:
    """The backup the owner gave this machine when it was paired before (relay_sync.py). It has a token for its
    own already, so one that cannot be asked now is asked beside the next requests."""
    try:
        relay_sync.at_home(config)
    except (MuleboxError, OSError, ValueError) as exc:
        say(f"the node did not say which relays this machine uses ({exc}); it is asked again by itself")
        return
    if len(relay_files.held(remote_state.folder())) > 1:
        say(f"relay: {relay_sync.names(remote_state.folder())}")


def _show_setup(begun: dict[str, Any], say: Say) -> None:
    say("2FA is not set up yet. Scan this with your authenticator app "
        "(or type the secret below into it):")
    sys.stderr.write(_link(["qr"], begun["otpauth"]))
    say(f"secret: {begun['secret']}")


def _finish(config: ClientConfig, begun: dict[str, Any], code: str | None,
            read_code: Callable[[], str] | None, say: Say) -> dict[str, Any]:
    return with_code(config, {"command": "pair_finish", "pairing": begun["pairing"]}, "pairing",
                     code, read_code, say)


def with_code(config: ClientConfig, request: dict[str, Any], what: str, code: str | None,
              read_code: Callable[[], str] | None, say: Say) -> dict[str, Any]:
    """`request` with a code of the owner's authenticator app: `code` once, else asked of the
    person (three tries); with neither, `remote.code_needed`."""
    tries = 1 if code else CODE_TRIES
    for left in range(tries, 0, -1):
        if not code:
            if read_code is None:
                raise RemoteError(f"{what} needs a code from your user's authenticator app",
                                  error_code="remote.code_needed")
            code = read_code()
        try:
            return ask(config, {**request, "code": code.strip()})
        except RemoteError as exc:
            if exc.error_code != "remote.code_wrong" or left == 1:
                raise
            say(f"{exc}; try again")
            code = None
    raise AssertionError("unreachable")


def listing(config: ClientConfig) -> dict[str, Any]:
    reply = ask(config, {"command": "list"})
    mine = remote_state.read()
    for row in reply.get("devices", []):
        row["here"] = bool(mine and row.get("fingerprint") == mine.get("fingerprint"))
    return reply


def revoke(config: ClientConfig, name: str, say: Say) -> dict[str, Any]:
    reply = ask(config, {"command": "revoke", "name": name})
    say(f"revoked {name} on {config.coordinator}: it is refused from now on")
    mine = remote_state.read()
    if mine and mine.get("fingerprint") == reply.get("fingerprint") and remote_state.forget():
        say("this dev machine's pairing was that device; its files are removed")
    return reply


def status(config: ClientConfig) -> dict[str, Any]:
    """This dev machine's pairing as kept here, and as the node's table has it. The table is the
    owner's at home; from away the node says what this device may do (`away`), nothing more."""
    mine = remote_state.read()
    if mine is None:
        return {"paired": False}
    remote = Remote(config)
    kept = remote_state.folder()
    if remote.route.relay:
        said = remote.call(request(MessageType.MACHINES)).body.get("away")
        told = said if isinstance(said, dict) else {}  # an older node does not say it
        return {"paired": True, **mine, "through_relay": True, "state": "trusted",
                "last_used": None, "projects": told.get("projects", mine.get("projects")),
                "compose": told.get("compose"), "asks": told.get("asks") is True,
                "remote_page": told.get("remote_page") is True, "at_node": told.get("at_node"),
                **_road(kept)}
    with contextlib.suppress(MuleboxError, OSError, ValueError):  # what is kept is said then
        relay_sync.at_home(config)
    rows = listing(config).get("devices", [])
    row = next((r for r in rows if r.get("fingerprint") == mine.get("fingerprint")), None)
    return {"paired": True, **mine, "state": row["state"] if row else "unknown to the node",
            "last_used": row.get("last_used") if row else None,
            "through_relay": False, "compose": row.get("compose") if row else None,
            "projects": row.get("projects", mine.get("projects")) if row else mine.get("projects"),
            "trust_ends": row.get("trust_ends") if row else mine.get("trust_ends"), **_road(kept)}


def _road(kept: Path) -> dict[str, Any]:
    """The relays of this machine, its own first, and the one last used; nothing with one."""
    rows = relay_files.held(kept)
    if len(rows) < 2:
        return {}
    return {"relays": [{"id": r["id"], "name": r["name"], "url": r["url"], "backup": n > 0} for n, r in enumerate(rows)],
            "relay_in_use": relay_files.used(kept)}
