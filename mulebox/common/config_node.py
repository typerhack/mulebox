"""The `[dashboard]` table and the remotely editable settings of node.toml, for config.py.

Split out of config.py to keep each file small; the rules of each field are in config.py's
docstring, and those of `slots` and `priority` in node_settings.py.
"""

from __future__ import annotations

import ipaddress
import os
from pathlib import Path
from typing import Any

from mulebox.common import job_size, node_settings, storage_policy
from mulebox.common.config_reader import Reader

DASHBOARD_MODES = ("off", "local", "lan")
DEFAULT_DASHBOARD_PORT = 8090


def slots(reader: Reader) -> int:
    return reader.integer("slots", 1, node_settings.MIN_SLOTS)  # no top: a big machine may want more


def job_path(reader: Reader) -> tuple[str, ...]:
    """`job_path`: folders put before the service's `PATH` for every job run on the machine itself,
    for tools installed in a home folder (`~/.cargo/bin`); `~/` is the service user's home."""
    found = []
    for index, item in enumerate(reader.strings("job_path")):
        folder = str(Path(item).expanduser()) if item.startswith("~/") else item
        if not folder.startswith("/") or os.pathsep in folder:
            reader.fail(f"job_path[{index}]", f"must be an absolute folder or start with ~/, "
                        f"without '{os.pathsep}', got {item!r}")
        found.append(folder)
    return tuple(found)


def priority(reader: Reader) -> str:
    value = reader.text("priority", node_settings.DEFAULT_PRIORITY)
    if value not in node_settings.PRIORITIES:
        reader.fail("priority", f"must be one of {', '.join(node_settings.PRIORITIES)}, "
                    f"got {value!r}")
    return value


def boosts(reader: Reader) -> int:
    """`boosts`, boosted jobs at once (common/node_settings.py); more than `slots` is read as
    `slots` by the coordinator."""
    value = reader.get("boosts", 1)
    try:
        return node_settings.check_boosts(value)
    except ValueError as exc:
        reader.fail("boosts", str(exc).removeprefix("boosts").strip())


def downloads(reader: Reader) -> int:
    """`downloads`, waiting jobs that download at once (common/node_settings.py)."""
    try:
        return node_settings.check_downloads(reader.get("downloads", 2))
    except ValueError as exc:
        reader.fail("downloads", str(exc).removeprefix("downloads").strip())


def slice_weight(reader: Reader) -> int:
    """`slice_weight`, mulebox.slice's CPU and IO weight (common/node_settings.py)."""
    value = reader.get("slice_weight", node_settings.DEFAULT_SLICE_WEIGHT)
    try:
        return node_settings.check_slice_weight(value)
    except ValueError as exc:
        reader.fail("slice_weight", str(exc).removeprefix("slice_weight").strip())


def reserve(reader: Reader) -> dict[str, Any]:
    """`keep_cores` and `keep_memory`, the room a node keeps for its owner (job_size.py)."""
    out = {}
    for name, check in (("keep_cores", job_size.check_keep_cores),
                        ("keep_memory", job_size.check_keep_memory)):
        value = reader.get(name, None)
        if value is not None:
            try:
                out[name] = check(value)
            except ValueError as exc:
                reader.fail(name, str(exc).removeprefix(name).strip())
    return out


def storage(reader: Reader) -> storage_policy.StoragePolicy:
    """The storage settings (common/storage_policy.py)."""
    found = {name: reader.get(name, None) for name in storage_policy.FIELDS}
    for name in storage_policy.GONE:  # read, so an old node.toml is no error, and left aside
        reader.get(name, None)
    try:
        return storage_policy.read({k: v for k, v in found.items() if v is not None})
    except ValueError as exc:
        name = next(n for n in storage_policy.FIELDS if str(exc).startswith(n))
        reader.fail(name, str(exc).removeprefix(name).strip())


def dashboard(reader: Reader) -> dict[str, Any]:
    sub = reader.table("dashboard")
    mode = sub.text("mode", "local")
    if mode not in DASHBOARD_MODES:
        sub.fail("mode", f"must be one of {', '.join(DASHBOARD_MODES)}, got {mode!r}")
    port = sub.integer("port", DEFAULT_DASHBOARD_PORT, 1, 65535)
    lan_range = sub.text("lan_range", None)
    lan_address = sub.text("lan_address", None)
    lan_port = sub.integer("lan_port", port, 1, 65535)
    lan_tls = sub.boolean("lan_tls", False)
    lan_password = sub.boolean("lan_password", True)
    controls = sub.boolean("controls", True)
    sub.boolean("cancel_button", False)  # before 0.87.0; the controls replaced it
    if lan_range is not None:
        if "/" not in lan_range:
            hint = f"needs a prefix length, e.g. 192.168.1.0/24, got {lan_range!r}"
            sub.fail("lan_range", hint)
        try:
            lan_range = str(ipaddress.ip_network(lan_range, strict=True))
        except ValueError as exc:
            sub.fail("lan_range", f"must be a network in CIDR form: {exc}")
        if not ipaddress.ip_network(lan_range).is_private:
            sub.fail("lan_range", f"must be a private network, got {lan_range!r}")
    elif mode == "lan":
        sub.fail("lan_range", "is required when mode is 'lan'")
    if lan_address is not None:
        lan_address = _lan_address(sub, lan_address, lan_range)
    elif mode == "lan":
        sub.fail("lan_address", "is required when mode is 'lan'")
    sub.finish()
    return {"mode": mode, "port": port, "lan_range": lan_range, "lan_address": lan_address,
            "lan_port": lan_port, "lan_tls": lan_tls, "lan_password": lan_password,
            "controls": controls}


def _lan_address(sub, text: str, lan_range: str | None) -> str:
    """This machine's address on the LAN: one IPv4 address, inside `lan_range`."""
    try:
        address = ipaddress.IPv4Address(text)
    except ValueError:
        sub.fail("lan_address", f"must be an IPv4 address, got {text!r}")
    if lan_range is None:
        sub.fail("lan_range", "is required when lan_address is set")
    network = ipaddress.ip_network(lan_range)
    if network.version != 4 or address not in network:
        sub.fail("lan_address", f"{text} is not inside lan_range {lan_range}")
    if address.is_unspecified or address.is_loopback:
        # The sign-in applies by the listener's address: on these it would not apply at all.
        sub.fail("lan_address", f"must be this machine's address on the LAN, got {text}")
    return str(address)
