"""The node's side of `mulebox remote` (design.md, Remote access through a relay, Pairing, at home
only): `mulebox remote-gateway`, which the dev machine runs over the user's own ssh login. A device
key cannot (its gate runs only mulebox's job requests), and the relay takes no part.

Its words, run on the node by the owner, switch the gateway's lock of away mode and its limits
(M27.6): `away on [--for 12h | --always]`, `away off`, `away status`, `limits [--uploads N ...]`. What raises
exposure (away on, a higher limit) needs a code from the owner's authenticator app, as the
gateway checks it (exposure.rs): `--code`, or asked at a terminal; what lowers it needs none.
`mulebox away` (M27.9) wraps them, with the relay's lock and the rules for agents and 2FA.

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
import getpass
import json
import os
import pwd
import sqlite3
import stat
import subprocess
import sys
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from mulebox.common import rust_bins, units
from mulebox.common.config import load_node_config
from mulebox.common.errors import MuleboxError
from mulebox.coordinator import permission_asks, setting_changes
from mulebox.coordinator.node import open_local

SYSTEM_STORE = Path("/var/lib/mulebox-gateway")
SYSTEM_BIN = Path("/usr/local/bin/mulebox-gateway")
COMMANDS = frozenset({"pair_begin", "pair_finish", "list", "revoke", "away_on", "away_off",
                      "away_status", "nodes_on", "nodes_off", "nodes_status",
                      "limits", "relay_forget", "projects", "audit",
                      "always_on", "relay_set", "relay_probe",
                      "relay_add", "relay_name", "device_relays", "relays",  # several of them (M36.4)
                      "relay_decoy", "decoy_seen",
                      "two_factor_begin", "two_factor_finish", "allow", "take", "news"})
SWITCHES = {"away_on": "away", "away_off": "away",  # the setting each one changes
            "always_on": "away", "relay_set": "away", "relay_add": "away",
            "nodes_on": "far_nodes", "nodes_off": "far_nodes",
            "two_factor_finish": "two_factor"}
LIMITS = ("sessions", "uploads", "upload_bytes", "watches", "queued_jobs")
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
                            "the owner's ssh); or, on the node, `away on|off|status` and "
                            "`limits` of the gateway (`mulebox away` on the dev machine switches "
                            "it and the relay together)")
    p.add_argument("words", nargs="*", help="away on|off|status, nodes on|off|status, or limits")
    p.add_argument("--for", dest="for_", default=None, metavar="TIME",
                   help="with `away on`: how long, such as 30m, 12h or 2d (12h if left out)")
    p.add_argument("--always", action="store_true",
                   help="with `away on`: until you turn it off (always connected)")
    p.add_argument("--code", default=None,
                   help="a code from your authenticator app, for `away on` or a higher limit "
                        "(asked at a terminal when left out)")
    for name in LIMITS:
        p.add_argument(f"--{name.replace('_', '-')}", dest=name, type=int, default=None,
                       help=argparse.SUPPRESS)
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


def installed(env: Mapping[str, str] | None = None) -> bool:
    """A gateway store exists here (the system's, or the owner's own for trying it out)."""
    env = os.environ if env is None else env
    named = env.get("MULEBOX_GATEWAY_STORE")
    return Path(named).exists() if named else (
        SYSTEM_STORE.exists() or (Path.home() / ".mulebox" / "gateway").exists())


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


def node_projects(node_config: Path | None) -> list[dict]:
    """Every project that ran here, newest first, with when it last ran and from where (the
    dev machine or device that sent its latest job): what the owner picks from (M27.14)."""
    try:
        store, _ = open_local(load_node_config(node_config), readonly=True)
    except (MuleboxError, OSError):
        return []
    try:
        with store.read() as conn:  # SQLite takes `client` from the row of the MAX
            rows = conn.execute("SELECT project, MAX(created_at) AS last, client FROM jobs "
                                "GROUP BY project ORDER BY last DESC").fetchall()
    finally:
        store.close()
    return [{"project": r["project"], "last_ran": int(r["last"]), "from": r["client"]}
            for r in rows]


def who_asked(env: Mapping[str, str]) -> str:
    """For the audit log: the owner's ssh login, and the address it came from."""
    origin = (env.get("SSH_CONNECTION") or "").split(" ")[0]
    return f"the owner's ssh login from {origin}" if origin else "the owner on the node"


def prepare(line: str, node_config: Path | None, env: Mapping[str, str],
            by: str | None = None) -> dict:
    """The request as the gateway gets it, or GatewayError for one it may not get from here."""
    try:
        ask = json.loads(line)
    except ValueError:
        ask = None
    if not isinstance(ask, dict) or ask.get("command") not in COMMANDS:
        raise GatewayError("not a request `mulebox remote` sends",
                           error_code="remote.request_invalid")
    ask["by"] = by or who_asked(env)
    if ask["command"] == "pair_begin" and ask.get("role") != "node":  # a node's, the owner names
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


def answer(line: str, node_config: Path | None, env: Mapping[str, str],
           by: str | None = None) -> tuple[int, dict]:
    """The gateway's exit code and reply to one request line, refusals included; `by` names who
    asked for the audit log when it is not the owner's ssh login (the dashboard)."""
    try:
        ask = prepare(line, node_config, env, by)
        code, reply = run(locate(env), ask)
    except MuleboxError as exc:
        return 1, {"ok": False, "error": exc.error_code, "message": str(exc)}
    if reply.get("ok") and ask["command"] in SWITCHES:
        remember(ask, reply, node_config)
    if reply.get("ok") and ask["command"] in ("projects", "nodes_status"):
        reply["node_projects"] = node_projects(node_config)
    if reply.get("ok") and ask["command"] == "projects" and ("set" in ask or "compose" in ask):
        _noted(node_config, lambda conn: permission_asks.wake(conn, None, time.time()))
    return code, reply


def remember(ask: dict, reply: dict, node_config: Path | None) -> None:
    """Away mode, the nodes' switch or 2FA turned on, in the settings history beside every other change (the gateway's
    own audit log has it too). Best effort: a node with no store yet has no history."""
    setting = SWITCHES[ask["command"]]
    if ask["command"].endswith("_off"):
        new = "off"
    else:
        # away is on until a time, or until it is turned off
        new = ("always" if reply.get("always") else str(reply.get("until"))) if setting == "away" else "on"
    _noted(node_config, lambda conn: setting_changes.record(
        conn, node=None, setting=setting, old=None, new=new, how="away", at=time.time(), by=ask.get("by")))


def _noted(node_config: Path | None, write: Callable[[sqlite3.Connection], object]) -> None:
    """`write` in the coordinator's store; never in the way of the gateway's answer, which counts."""
    try:
        store, _ = open_local(load_node_config(node_config))
    except (MuleboxError, OSError, sqlite3.Error):
        return
    try:
        with store.write() as conn:
            write(conn)
    except (MuleboxError, OSError, sqlite3.Error):
        pass
    finally:
        try:
            store.close()
        except (MuleboxError, OSError, sqlite3.Error):
            pass


def seconds(text: str) -> int:
    """`30m`, `12h` or `2d` in seconds."""
    found = units.length_s(text)
    if found is None:
        raise GatewayError(f"--for takes a time such as 30m, 12h or 2d, not {text!r}",
                           error_code="usage.invalid")
    return found


def asked(args: argparse.Namespace) -> dict:
    """The request the words on the command line stand for."""
    words = tuple(args.words)
    code = {"code": args.code} if getattr(args, "code", None) else {}
    if words == ("away", "on") and getattr(args, "always", False):
        if args.for_:
            raise GatewayError("--for and --always say two lengths: give one", error_code="usage.invalid")
        return {"command": "always_on", **code}
    if words == ("away", "on"):
        return {"command": "away_on",
                **({"seconds": seconds(args.for_)} if args.for_ else {}), **code}
    if words in (("away", "off"), ("away", "status")):
        return {"command": f"away_{words[1]}"}
    if len(words) == 2 and words[0] == "nodes" and words[1] in ("on", "off", "status"):
        return {"command": f"nodes_{words[1]}", **(code if words[1] == "on" else {})}
    if words == ("limits",):
        change = {name: getattr(args, name) for name in LIMITS
                  if getattr(args, name) is not None}
        return {"command": "limits", **({"set": change, **code} if change else {})}
    raise GatewayError("give `away on [--for 12h | --always]`, `away off`, `away status`, "
                       "`nodes on|off|status` or `limits "
                       "[--uploads N] [--watches N] [--queued-jobs N] [--sessions N]`",
                       error_code="usage.invalid")


def ask_code(reply: dict, at_terminal: bool) -> str | None:
    """The app's code, asked of the owner at a terminal when the gateway needs one."""
    if reply.get("error") != "remote.code_needed" or not at_terminal:
        return None
    print(reply.get("message", "this needs a code"), file=sys.stderr)
    return getpass.getpass("code from your authenticator app: ").strip() or None


def _serve(args: argparse.Namespace) -> int:
    if args.words:
        try:
            ask = asked(args)
        except GatewayError as exc:
            print(json.dumps({"ok": False, "error": exc.error_code, "message": str(exc)}))
            return 2
        line = json.dumps(ask)
    else:
        ask, line = None, sys.stdin.read(MAX_REQUEST + 1)
    code, reply = answer(line, args.node_config, os.environ)
    typed = ask_code(reply, sys.stdin.isatty()) if ask is not None else None
    if typed:
        code, reply = answer(json.dumps({**ask, "code": typed}), args.node_config, os.environ)
    print(json.dumps(reply))
    return 0 if code == 0 else 1
