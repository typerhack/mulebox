"""Asks the gateway which relays this dev machine uses, and keeps them (common/relay_files.py; design.md,
Several relays): over the owner's own ssh at home, through the relay away. It is asked after pairing, by
`mulebox remote status` and once a day beside a request that went well, as the owner picks a relay on
the node's page, where nothing reaches this machine. Beside a request it never fails it, and says a line only
when something changed."""

from __future__ import annotations

import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from mulebox.client import remote_state
from mulebox.common import relay_files
from mulebox.common.errors import MuleboxError
from mulebox.common.protocol import MessageType

if TYPE_CHECKING:
    from mulebox.client.remote import Remote

Ask = Callable[[list[str]], dict[str, Any]]


def names(folder: Path) -> str:
    rows = relay_files.held(folder)
    if not rows:
        return "no relay"
    own = rows[0].get("name") or rows[0]["url"]
    return f"{own}, with {rows[1].get('name')} as its backup" if len(rows) > 1 else own


def sync(ask: Ask, folder: Path, now: float | None = None) -> bool:
    """Whether what is kept here changed. Asked again in an hour when it failed, which is raised."""
    now = time.time() if now is None else now
    with relay_files.alone(folder):
        relay_files.asked(folder, now, relay_files.RETRY_S)
        said = ask(relay_files.hashes(folder))
        changed = relay_files.keep(folder, said.get("relays"))
        relay_files.asked(folder, now)
    return changed


def at_home(config: Any, folder: Path | None = None) -> bool:
    """Over the owner's own ssh. False from a gateway that knows one relay."""
    from mulebox.client import remote_pair

    folder = folder or remote_state.folder()
    fingerprint = (remote_state.read() or {}).get("fingerprint")
    if not fingerprint:
        return False

    def ask(have: list[str]) -> dict[str, Any]:
        return remote_pair.ask(config, {"command": "relays", "fingerprint": fingerprint, "have": have})

    try:
        return sync(ask, folder)
    except MuleboxError as exc:
        if exc.error_code == "remote.request_invalid":
            relay_files.asked(folder, time.time())
            return False
        raise


def beside(remote: Remote, config: Any) -> None:
    """After a request of `remote` that went well: asked when it is time."""
    from mulebox.client.route import paired_node, remote_dir

    folder = remote_dir()
    if paired_node() != remote.target or not relay_files.due(folder, time.time()):
        return
    try:
        if remote.route.relay:
            changed = sync(lambda have: _through(remote, have), folder)
        else:
            changed = at_home(config, folder)
    except (MuleboxError, OSError, ValueError, KeyError, subprocess.SubprocessError):
        return  # an older gateway, or a line that broke: asked again in an hour
    if changed:
        print(f"mulebox: away from home this dev machine now uses {names(folder)}", file=sys.stderr)


def _through(remote: Remote, have: list[str]) -> dict[str, Any]:
    from mulebox.client.remote import request

    return remote.ask_gateway(request(MessageType.RELAYS, have=have)).body


def line(relays: list[dict[str, Any]], in_use: dict[str, Any] | None, away_now: bool) -> str:
    """Which relay this machine takes away from home, for `mulebox remote status`."""
    own, backup = relays[0]["name"], relays[1]["name"]
    said = f"relay: {own}, with {backup} as its backup"
    if in_use is None:
        return f"{said}; none was used yet"
    name, at = in_use.get("name"), in_use.get("at")
    since = time.strftime("%Y-%m-%d %H:%M", time.localtime(at)) if isinstance(at, (int, float)) else "-"
    if in_use["backup"]:
        why = f"as {own} did not answer; {own} is tried first again within 10 minutes"
        return f"{said}; {'in use now' if away_now else 'last used'}: the backup, {name}, since {since}, {why}"
    return f"{said}; {'in use now' if away_now else 'last used'}: {name}"
