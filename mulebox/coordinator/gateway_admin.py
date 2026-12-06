"""The node's side of `mulebox remote` (design.md, Remote access through a relay, Pairing, at home
only): `mulebox remote-gateway`, which the dev machine runs over the user's own ssh login. A device
key cannot (its gate runs only mulebox's job requests), and the relay takes no part.

It reads one request on stdin, adds what only the coordinator knows (who asked, and at pairing
the projects the device has run here before: design.md, Decided, 3), and hands it to the gateway's
own binary, `mulebox-gateway --store <dir> request`, whose reply it passes back as it is.

Where the gateway's store is:
- `/var/lib/mulebox-gateway`, when it exists: the store under the gateway's system user, which a
  job running as the node's user cannot read. It is run as that user through
  `sudo -n -u <user> /usr/local/bin/mulebox-gateway`, a binary root owns, so the node's user
  cannot swap it (the one-time sudo step, docs/install.md, Pairing a dev machine).
- else `~/.mulebox/gateway`, under the node's own user, with the binary found by rust_bins.py:
  for trying it out; every reply then says `protected: false`, and the dev machine warns. Only
  there is the gateway run with `--unprotected`, which lets the first pairing set 2FA up; in the
  gateway's own store only `mulebox-gateway init`, in the sudo step, makes the secret, and the
  sudoers rule allows the exact `request` line alone, so a job cannot add the flag.
`MULEBOX_GATEWAY_STORE` names another folder (the tests).
"""

from __future__ import annotations

import argparse
import json
import os
import pwd
import stat
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from mulebox.common import rust_bins
from mulebox.common.config import load_node_config
from mulebox.common.errors import MuleboxError
from mulebox.coordinator.node import open_local

SYSTEM_STORE = Path("/var/lib/mulebox-gateway")
SYSTEM_BIN = Path("/usr/local/bin/mulebox-gateway")
COMMANDS = frozenset({"pair_begin", "pair_finish", "list", "revoke"})
MAX_REQUEST = 64 * 1024
TIMEOUT_S = 60


class GatewayError(MuleboxError):
    error_code = "remote.not_installed"


@dataclass(frozen=True)
class Gateway:
    argv: list[str]
    protected: bool


def register(sub: argparse._SubParsersAction) -> None:
    p = sub.add_parser("remote-gateway",
                       help="answer one pairing request on stdin (used by `mulebox remote` over "
                            "the owner's ssh)")
    p.add_argument("--node-config", type=Path, default=None, help=argparse.SUPPRESS)
    p.set_defaults(func=_serve)


def locate(env: Mapping[str, str] | None = None, home: Path | None = None) -> Gateway:
    """How to run the gateway here, and whether its store is out of the node user's reach."""
    env = os.environ if env is None else env
    store = Path(env.get("MULEBOX_GATEWAY_STORE") or
                 (SYSTEM_STORE if SYSTEM_STORE.exists() else
                  (home or Path.home()) / ".mulebox" / "gateway"))
    try:
        owner = store.stat().st_uid
    except FileNotFoundError:
        owner = os.getuid()
    if owner == os.getuid():
        program = rust_bins.find("mulebox-gateway", env, home)
        return Gateway([program, "--store", str(store), "request", "--unprotected"],
                       protected=False)
    _check_system_bin()
    user = pwd.getpwuid(owner).pw_name
    return Gateway(["sudo", "-n", "-u", user, str(SYSTEM_BIN), "--store", str(store), "request"],
                   protected=True)


def _check_system_bin() -> None:
    """The binary sudo runs as the gateway's user must be one only root can change."""
    try:
        found = SYSTEM_BIN.stat()
    except FileNotFoundError:
        raise GatewayError(f"{SYSTEM_BIN} is not installed") from None
    if found.st_uid != 0 or found.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
        raise GatewayError(f"{SYSTEM_BIN} must belong to root and be writable by root alone",
                           error_code="remote.store")


def projects_of(device: str, node_config: Path | None) -> list[str]:
    """The projects `device` has sent jobs of here, from the job history."""
    try:
        store, _ = open_local(load_node_config(node_config), readonly=True)
    except (MuleboxError, OSError):
        return []
    try:
        with store.read() as conn:
            rows = conn.execute("SELECT DISTINCT project FROM jobs WHERE client = ? "
                                "ORDER BY project", (device,)).fetchall()
    finally:
        store.close()
    return [row["project"] for row in rows]


def who_asked(env: Mapping[str, str]) -> str:
    """For the audit log: the owner's ssh login, and the address it came from."""
    origin = (env.get("SSH_CONNECTION") or "").split(" ")[0]
    return f"the owner's ssh login from {origin}" if origin else "the owner on the node"


def prepare(line: str, node_config: Path | None, env: Mapping[str, str]) -> dict:
    """The request as the gateway gets it, or GatewayError for one it may not get from here."""
    try:
        ask = json.loads(line)
    except ValueError:
        ask = None
    if not isinstance(ask, dict) or ask.get("command") not in COMMANDS:
        raise GatewayError("not a request `mulebox remote` sends",
                           error_code="remote.request_invalid")
    ask["by"] = who_asked(env)
    if ask["command"] == "pair_begin":
        ask["projects"] = projects_of(str(ask.get("name", "")), node_config)
    return ask


def run(gateway: Gateway, ask: dict) -> tuple[int, dict]:
    try:
        done = subprocess.run(gateway.argv, input=json.dumps(ask).encode(), capture_output=True,
                              timeout=TIMEOUT_S, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        raise GatewayError(f"the gateway did not run: {exc}") from exc
    try:
        reply = json.loads(done.stdout.decode("utf-8", errors="replace").strip().splitlines()[-1])
    except (ValueError, IndexError):
        said = done.stderr.decode("utf-8", errors="replace").strip()
        if gateway.protected and "password" in said:
            raise GatewayError("sudo asked for a password: the rule letting this user run the "
                               "gateway is missing (docs/install.md, Pairing a dev machine)",
                               error_code="remote.store") from None
        raise GatewayError(f"the gateway gave no answer: {said or done.returncode}") from None
    if not isinstance(reply, dict):
        raise GatewayError("the gateway's answer is not an object", error_code="remote.internal")
    reply["protected"] = gateway.protected
    return done.returncode, reply


def answer(line: str, node_config: Path | None, env: Mapping[str, str]) -> tuple[int, dict]:
    """The gateway's exit code and reply to one request line, refusals included."""
    try:
        return run(locate(env), prepare(line, node_config, env))
    except MuleboxError as exc:
        return 1, {"ok": False, "error": exc.error_code, "message": str(exc)}


def _serve(args: argparse.Namespace) -> int:
    code, reply = answer(sys.stdin.read(MAX_REQUEST + 1), args.node_config, os.environ)
    print(json.dumps(reply))
    return 0 if code == 0 else 1
