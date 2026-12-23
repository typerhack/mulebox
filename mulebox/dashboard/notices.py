"""What is out of step, for the strip above the dashboard's panels: each a problem and its fix.

Three kinds, from what the node already knows: a worker on another mulebox than the
coordinator, a dev machine on another mulebox than the node (coordinator/clients.py), and a
dev machine whose agent skill is out of date. Each has a `level`: `danger` for a worker, as a worker
and coordinator that disagree can make jobs fail, `warning` for a dev machine, whose jobs still run;
dangers come first. Nothing here guesses at a release nobody has made: a
notice is only ever two real installs that disagree. Empty when all is in step.
"""

from __future__ import annotations

from collections.abc import Collection
from typing import Any

from mulebox.common import upgrade
from mulebox.common.versions import compare
from mulebox.coordinator.workers import is_online

DANGER, WARNING = "danger", "warning"


def _worker(worker: dict[str, Any], version: str, far: Collection[str]) -> dict[str, str] | None:
    found = worker.get("version")
    if not found or found == version:
        return None
    return {"kind": "worker", "level": DANGER, "name": worker["worker"],
            "text": f"Worker {worker['worker']} runs mulebox {found}, the coordinator {version}.",
            "fix": ("Run `mulebox remote add-node <ssh name>` for it at home, from a dev machine on "
                    "the current mulebox." if worker["worker"] in far else
                    "Run `mulebox setup` for it from a dev machine on the current mulebox.")}


def _client(client: dict[str, Any], version: str) -> list[dict[str, str]]:
    out, name, found = [], client["client"], client["version"]
    order = compare(found, version)
    if found != version:
        newer = order == 1
        out.append({"kind": "client", "level": WARNING, "name": name,
                    "text": f"Dev machine {name} runs mulebox {found}, the node {version}.",
                    "fix": ("Run `mulebox setup <host>` from it to bring the machine up."
                            if newer else f"Upgrade mulebox on it: {upgrade.for_kind(client.get('install'))}.")})
    if client["skill"] == "out_of_date":
        out.append({"kind": "skill", "level": WARNING, "name": name,
                    "text": f"The mulebox skill on {name} is out of date.",
                    "fix": "Run `mulebox skill update` there; an agent does it when "
                           "`mulebox contract` tells it."})
    return out


def notices(version: str, workers: list[dict[str, Any]], clients: list[dict[str, Any]],
            now: float, far: Collection[str] = ()) -> list[dict[str, str]]:
    """`far` names the nodes in other places, which another command upgrades."""
    found = [n for w in workers if is_online(w, now) and (n := _worker(w, version, far))]
    return found + [n for client in clients for n in _client(client, version)]  # dangers first
