"""A compose job sent from away, walled (design.md, Remote jobs; M27.8): its services get no
home network, as an isolated job's own container does not (walled.py).

Pure, on the resolved model compose_file.py rewrites, before its networks are named:

- every network of the job is `internal` (no route out) with no address of the node on its
  bridge, and a service that names none gets the default one, declared, so it is walled too;
- what would reach past that is refused: host or another container's network or pid
  namespace, an external network, another network driver, `extra_hosts` to the node
  (`host-gateway`); a network keeps nothing of the project's own `enable_ipv6`, `ipam` or
  `driver_opts`, as an IPv6 network would put an address of the node on its bridge;
- a `build:` is made in a walled builder of the job's own (walled_build.py) on a worker whose
  probe proved it can (`walled-build`, builder_probe.py), and refused on another;
- every service is pointed at mulebox's egress proxy, which the job's script joins to each of
  those networks as `mulebox-egress` before the services start, with `NO_PROXY` naming every
  service, so they reach each other directly; values a project set for those names are
  replaced.

Images are pulled by the node's engine, on the node's network, so each image's registry must
resolve to public addresses only (`registry_problem`), checked when the job is prepared.
"""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable, Iterable
from typing import Any

from mulebox.common.compose import ComposeError
from mulebox.worker import walled

Model = dict[str, Any]
DEFAULT = "default"
HUB = "registry-1.docker.io"
Resolve = Callable[[str], list[str]]


def _refuse(why: str, code: str = "compose.refused") -> ComposeError:
    return ComposeError(f"sent from away, walled: {why}", error_code=code)


def _check_service(name: str, spec: Model, builds: bool) -> None:
    if spec.get("build") and not builds:
        raise _refuse(f"service {name} builds an image (`build:`), and this node cannot build "
                      "walled: its builder rule is missing or its probe failed (`mulebox "
                      "doctor` says which; `mulebox setup <node>` prints the line that installs "
                      "the rule)", "remote.compose_build")
    for key in ("network_mode", "pid", "ipc"):
        value = str(spec.get(key) or "")
        leaves = (value not in ("", "none") if key == "network_mode"  # bridge: the node's own
                  else value == "host" or value.startswith(("service:", "container:")))
        if leaves:
            raise _refuse(f"service {name} has `{key}: {value}`, which leaves the job's walls")
    hosts = spec.get("extra_hosts") or []
    values = hosts.values() if isinstance(hosts, dict) else hosts
    if any("host-gateway" in str(value) for value in values):
        raise _refuse(f"service {name} maps a name to the node (`host-gateway`)")


def _check_network(key: str, spec: Model) -> None:
    if spec.get("external"):
        raise _refuse(f"network {key} is external: a job from away uses only its own")
    if spec.get("driver") not in (None, "bridge"):
        raise _refuse(f"network {key} uses the driver {spec['driver']}; walled jobs use bridge")


_DROPPED = ("enable_ipv6", "ipam", "driver_opts")  # the project's own: only mulebox's hold


def _wall_network(spec: Model | None) -> Model:
    kept = {k: v for k, v in (spec or {}).items() if k not in _DROPPED}
    return {**kept, "internal": True, "enable_ipv6": False,
            "driver_opts": {"com.docker.network.bridge.inhibit_ipv4": "true"}}


def apply(model: Model, builds: bool = False) -> list[str]:
    """Walls `model` in place; ComposeError for what would leave the walls. Notes for the log.
    `builds`: this worker can build walled (walled_build.py), so a `build:` is kept for it."""
    services: dict[str, Model] = model.get("services") or {}
    for name, spec in services.items():
        _check_service(name, spec, builds)
    networks: dict[str, Model] = dict(model.get("networks") or {})
    for key, spec in networks.items():
        _check_network(key, spec or {})
    for spec in services.values():
        if spec.get("network_mode") == "none":
            continue
        if not spec.get("networks"):
            spec["networks"] = {DEFAULT: None}
            networks.setdefault(DEFAULT, {})
    model["networks"] = {key: _wall_network(spec) for key, spec in networks.items()}
    names = ",".join([walled.NO_PROXY, *services])
    env = walled.proxy_env(names)
    for spec in services.values():
        given = spec.get("environment") or {}
        kept = {k: v for k, v in given.items() if k not in walled.PROXY_NAMES}
        spec["environment"] = {**kept, **env}
    return [f"sent from away: services on internal networks, their way out mulebox's proxy "
            f"({len(model['networks'])} networks walled)"]


def registry_of(image: str) -> str:
    """The host an image is pulled from: Docker Hub's unless its first part names one."""
    first, sep, _ = image.partition("/")
    if sep and ("." in first or ":" in first or first == "localhost"):
        return first.rsplit(":", 1)[0] if first.count(":") == 1 else first
    return HUB


def registries(model: Model) -> list[str]:
    images = (spec.get("image") for spec in (model.get("services") or {}).values())
    return sorted({registry_of(image) for image in images if image})


def _resolve(host: str) -> list[str]:
    return [info[4][0] for info in socket.getaddrinfo(host, 443, socket.AF_INET)]


def registry_problem(hosts: Iterable[str], resolve: Resolve = _resolve) -> str | None:
    """Why a registry may not be pulled from, or None: every address of each must be public."""
    for host in hosts:
        try:
            found = resolve(host)
        except OSError as exc:
            return f"the registry {host} does not resolve ({exc})"
        private = [a for a in found if not ipaddress.ip_address(a).is_global]
        if not found or private:
            return f"the registry {host} is at {', '.join(private) or 'no address'}, not public"
    return None


def check_registries(model: Model, resolve: Resolve = _resolve) -> None:
    if problem := registry_problem(registries(model), resolve):
        raise _refuse(problem, "remote.registry_private")
