"""A key of mulebox's own on this dev machine (design.md, A key of mulebox's own; M27.12).

`add` makes `~/.mulebox/keys/device` (ed25519, 0600; never overwritten, an existing one is used
again), sends its public half to `mulebox authorize-device <name>` on the coordinator's node over
the user's own ssh login, proves the key reaches the node through its gate, and only then writes
`device.toml` (common/device_config.py), from which mulebox's requests go over that key.
`remove` takes the line off the node and `device.toml` away; the key file stays. `listing` reads
the node's device keys. Each step that talks to the node uses the user's own login, as setup does.
"""

from __future__ import annotations

import json
import os
import subprocess
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

from mulebox.client import dev_machine
from mulebox.client.remote import Remote, remote_program
from mulebox.common import device_config, ssh
from mulebox.common.device_config import NAME
from mulebox.common.config import ClientConfig, client_config_path
from mulebox.common.errors import MuleboxError

KEY_TIMEOUT_S = 30
Say = Callable[[str], None]


class DeviceError(MuleboxError):
    error_code = "device.key_invalid"


def default_name() -> str:
    """This dev machine's host name, as its jobs already carry it, where a key line takes it."""
    name = dev_machine.name()
    if NAME.fullmatch(name):
        return name
    cleaned = "".join(ch if ch.isalnum() or ch in "._-" else "-" for ch in name).lstrip("._-")
    return cleaned[:63] or "dev-machine"


def key_path() -> Path:
    return Path(os.path.expanduser(device_config.KEY_PATH))


def ensure_key(name: str, say: Say) -> str:
    """The public key line of this dev machine's device key, made if there is none."""
    path = key_path()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not path.exists():
        _keygen(["-q", "-t", "ed25519", "-N", "", "-C", f"mulebox-device:{name}", "-f", str(path)])
        say(f"made mulebox's own key at {path}")
    os.chmod(path, 0o600)
    public = Path(f"{path}.pub")
    if public.exists():
        return public.read_text(encoding="utf-8").strip()
    return _keygen(["-y", "-f", str(path)]).strip()  # the public half from the private key


def _keygen(args: list[str]) -> str:
    try:
        done = subprocess.run(["ssh-keygen", *args], capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, check=False, timeout=KEY_TIMEOUT_S)
    except (OSError, subprocess.SubprocessError) as exc:
        raise DeviceError(f"cannot run ssh-keygen: {exc}") from exc
    if done.returncode != 0:
        raise DeviceError(f"ssh-keygen failed: {done.stderr.strip()}")
    return done.stdout


def _node(config: ClientConfig, args: list[str], stdin: bytes | None = None) -> str:
    """`mulebox <args>` on the coordinator's node, over the user's own login."""
    result = ssh.run_remote(config.coordinator, [remote_program(config.remote_bin), *args],
                            stdin=stdin, timeout_s=KEY_TIMEOUT_S,
                            connect_timeout_s=config.connect_timeout_s, check=False)
    if result.exit_code != 0:
        said = result.stderr.decode("utf-8", errors="replace").strip()
        if "invalid choice: 'authorize-device'" in said:
            raise DeviceError(f"the mulebox on {config.coordinator} is older than device keys; "
                              f"upgrade it first (`mulebox setup {config.coordinator} --queued`)")
        raise DeviceError(f"{config.coordinator} refused it: {said or result.exit_code}")
    return result.stdout.decode("utf-8", errors="replace")


def add(config: ClientConfig, say: Say, name: str | None = None) -> str:
    """Make, send and prove the device key, then use it; the device's name."""
    name = name or config.device_name or default_name()
    if not NAME.fullmatch(name):
        raise DeviceError(f"bad device name {name!r}: letters, digits, dots, dashes and "
                          "underscores, at most 63")
    public = ensure_key(name, say)
    _node(config, ["authorize-device", name], stdin=public.encode())
    try:  # through the gate, as every request will go: `mulebox version`
        Remote(replace(config, device_key=str(key_path()), device_name=name)).version()
    except MuleboxError as exc:
        _node(config, ["authorize-device", name, "--remove"])
        raise DeviceError(f"{config.coordinator} took the key, but it did not work ({exc}); "
                          "took it off again, so nothing changed") from exc
    path = device_config.write(client_config_path(), name)
    say(f"{name} reaches {config.coordinator} with its own key now, which runs only mulebox's "
        f"requests and the dashboard's tunnel ({path})")
    return name


def remove(config: ClientConfig, say: Say, name: str | None = None) -> None:
    """Take a device's key off the node; this dev machine's (and its device.toml) by default."""
    mine = config.device_name
    name = name or mine or default_name()
    _node(config, ["authorize-device", name, "--remove"])
    say(f"took the key of {name} off {config.coordinator}")
    if name == mine and device_config.remove(client_config_path()):
        say("this dev machine uses your own ssh login for mulebox again; "
            f"the key stays at {key_path()} for `mulebox device add`")


def listing(config: ClientConfig) -> list[dict[str, Any]]:
    rows = json.loads(_node(config, ["authorize-device", "--list"]) or "[]")
    return [{**row, "here": row.get("name") == config.device_name} for row in rows]
