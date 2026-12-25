"""The desktop's icon on a node's own desktop (M31.7; design.md, mulebox in the desktop's bar).

A node has no client.toml, as nothing is sent from it. What the icon needs is there all the same:

- on the coordinator's machine the coordinator itself, run here with no ssh: this is the owner's own
  login, which may do there what `mulebox rpc` always let it;
- on a worker's its coordinator, over the worker's own key, which may read the queue and nothing
  more (principal.py): the icon shows it, and pauses nothing.

A client.toml, where there is one, comes first. Only the commands the icon runs come here (`status
--bar`, `dashboard open`, pause and resume); the others go on saying that this is no dev machine."""

from __future__ import annotations

import os

from mulebox.common.config import (DEFAULT_REMOTE_BIN, ClientConfig, client_config_path,
                                   load_client_config, load_node_config, node_config_path)
from mulebox.common.errors import MuleboxError

COORDINATOR, WORKER = "coordinator", "worker"


class NotFromHere(MuleboxError):
    """A node's own desktop may not do this."""

    error_code = "config.client"


def program() -> str:
    """The mulebox of this machine's services."""
    return os.path.expanduser(DEFAULT_REMOTE_BIN)


def is_node() -> bool:
    return node_config_path().exists() and not client_config_path().exists()


def client_config() -> ClientConfig:
    """This dev machine's client.toml, or on a node what stands for it."""
    if not is_node():
        return load_client_config()
    node = load_node_config()
    if COORDINATOR in node.roles:
        return ClientConfig(coordinator=node.name, here=COORDINATOR)
    if node.coordinator is None or node.relay:
        raise NotFromHere("this node is in another place and may read only its own jobs, so its "
                          "desktop cannot show the queue")
    return ClientConfig(coordinator=node.coordinator, here=WORKER, node_key=node.coordinator_key)


def steering_config() -> ClientConfig:
    """`client_config` for a command that changes something. A worker may not, whatever its ssh
    could do: it may have been set up over the owner's own login, with no key of its own."""
    config = client_config()
    if config.here == WORKER:
        raise NotFromHere(f"this machine is a node of {config.coordinator}, and a node steers "
                          "nothing; run it on a dev machine or there")
    return config


def dashboard_port(default: int) -> int:
    """The port of the dashboard on this node."""
    port = load_node_config().dashboard.get("port")
    return port if isinstance(port, int) else default
