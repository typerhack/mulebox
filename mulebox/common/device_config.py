"""This dev machine's device key, if it uses one: `device.toml` beside the client config.

    key = "~/.mulebox/keys/device"
    name = "alice-laptop"

`mulebox device add` writes it once the node took the key; `mulebox device remove` takes it away.
With it, mulebox's daily requests go over that key (design.md, A key of mulebox's own); without
it, over the user's own ssh login, as before. It is a file of its own, not a key in client.toml,
so an older mulebox on the same dev machine still reads client.toml, which refuses unknown keys.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from mulebox.common.config_reader import ConfigError, Reader, load_toml

FILE = "device.toml"
# A name on a key line of mulebox's own, a worker's or a device's (coordinator/authorized_keys.py).
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,62}")
KEY_PATH = "~/.mulebox/keys/device"  # the key itself, made by `mulebox device add`


@dataclass(frozen=True)
class DeviceConfig:
    key: str  # the private key's path, with ~ expanded
    name: str


def path_beside(client_config: Path) -> Path:
    return client_config.parent / FILE


def load(client_config: Path) -> DeviceConfig | None:
    """The device key beside `client_config`; None when this dev machine uses none."""
    path = path_beside(client_config)
    if not path.exists():
        return None
    reader = Reader(path, load_toml(path))
    key, name = reader.text("key"), reader.text("name")
    reader.finish()
    key = os.path.expanduser(key)
    if not Path(key).is_file():
        raise ConfigError(path, "key", f"no key at {key}; `mulebox device add` makes it again, "
                          f"or remove {path} to use your own ssh login")
    return DeviceConfig(key, name)


def write(client_config: Path, name: str, key: str = KEY_PATH) -> Path:
    path = path_beside(client_config)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = (f"# mulebox's own key for this dev machine (mulebox device add|remove)\n"
            f'key = "{key}"\nname = "{name}"\n')
    temp = path.with_name(f".{FILE}.tmp")
    temp.write_text(text, encoding="utf-8")
    os.replace(temp, path)
    return path


def remove(client_config: Path) -> bool:
    try:
        path_beside(client_config).unlink()
    except FileNotFoundError:
        return False
    return True
