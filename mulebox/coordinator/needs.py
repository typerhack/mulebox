"""Can any worker run this job? The reason a queued job does not move, in words.

A job whose `needs` no worker offers would wait in the queue forever and say nothing. So:

- At submit, when workers are known and none of them offers what the job needs, the job is
  refused at once, with what to change. Offline workers count: one may come back.
- A queued job that cannot start now says why, in `waiting_for`, on every status reply. That
  covers a capable worker that went offline, and a machine with no worker connected yet.
  It stays queued: both can resolve themselves.

Being busy is not a reason: a capable online worker is simply the queue working.

A worker reports its system (`linux` or `macos`, common/systems.py), `compose-v1` and the
package caches by itself (common/compose.py), so nobody
can add them to a config: a machine without them is running an older mulebox.
"""

from __future__ import annotations

from typing import Any

from mulebox.common import compose, fresh_paths, isolation, node_health, package_cache, systems
from mulebox.coordinator import health
from mulebox.coordinator.errors import BadRequest
from mulebox.coordinator.workers import is_dev, is_online

Worker = dict[str, Any]
HOW_TO_ADD = ("add it to `capabilities` in ~/.config/mulebox/node.toml on a node and "
              "restart its worker, or remove it from the project")
HOW_TO_UPGRADE = ("the node runs a mulebox too old for this project's `compose:`, `fresh:` "
                  "or package caches; upgrade it (docs/install.md, Upgrade)")


def asked_os(body: dict[str, Any]) -> str | None:
    """`os` of a submit: `os:` from .mulebox.yml, or None (older clients, or not set)."""
    value = body.get("os")
    if value is None:
        return None
    if not isinstance(value, str) or (problem := systems.problem(value)) is not None:
        raise BadRequest(f"os {problem or 'must be a string'}")
    return value


def required(needs: list[str], env: dict[str, str], asked_os: str | None = None) -> list[str]:
    """What a job really needs. Compose: the client adds it for a clear message, but an older
    client does not, and an older worker would claim its job and ignore the compose files. The
    system it runs on (common/systems.py), from `os:` as sent: added here, not by the client, so
    a newer client never asks an older coordinator for one, and an older client's job gets it."""
    if compose.COMPOSE_FILES_KEY in env:
        needs = [*needs, compose.DOCKER_CAPABILITY, compose.COMPOSE_CAPABILITY]
    if fresh_paths.KEY in env:  # an older worker refuses the key (common/fresh_paths.py)
        needs = [*needs, fresh_paths.CAPABILITY]
    return systems.with_system(needs, asked_os)


def _missing(worker: Worker, needs: list[str]) -> list[str]:
    return sorted(set(needs) - set(systems.inferred(worker["capabilities"])))


def capable(workers: list[Worker], needs: list[str]) -> list[Worker]:
    """The workers whose capabilities cover `needs`, online or not, in the given order.

    This is the same test `queue.claim` makes, so a queued job can only ever start on one
    of these; the dashboard shows them as where the job may go (never as an assignment).
    """
    return [w for w in workers if not _missing(w, needs)]


def _offers(worker: Worker) -> str:
    return ", ".join(worker["capabilities"]) or "nothing"


def _nobody_offers(needs: list[str], workers: list[Worker]) -> str:
    known = "; ".join(f"{w['worker']} offers {_offers(w)}" for w in workers)
    return f"no node offers {', '.join(sorted(set(needs)))} ({known})"


HOW_TO_ISOLATE = ("every node runs its jobs isolated (`isolation = \"container\"` in its "
                  "node.toml), and a project cannot go below that: remove `isolation: none` "
                  "from .mulebox.yml; a node older than mulebox 1.20 is upgraded "
                  "(docs/install.md, Upgrade)")


HOW_TO_WALL = ("a job sent from away runs in a container walled off from the home network "
               "(docs/design.md, Remote jobs), which takes a Linux node with Docker on mulebox "
               "1.78.0 or later: upgrade a node (docs/install.md, Upgrade), or run the job at "
               "home")


def _what_to_do(workers: list[Worker], needs: list[str]) -> str:
    if isolation.WALLED in needs and all(
            isolation.WALLED in _missing(w, needs) for w in workers):
        return HOW_TO_WALL
    system = next((name for name in systems.SYSTEMS if name in needs), None)
    if system and all(system in _missing(w, needs) for w in workers):
        return (f"this project's jobs run on {'Linux' if system == systems.LINUX else 'macOS'} "
                "(`os:` in .mulebox.yml; Linux unless it pins Xcode or a simulator) and no node "
                "has it: add such a node, or set `os: any` if the jobs run on either")
    if isolation.UNISOLATED in needs and all(
            isolation.UNISOLATED in _missing(w, needs) for w in workers):
        return HOW_TO_ISOLATE
    return HOW_TO_UPGRADE if any(_too_old(w, needs) for w in workers) else HOW_TO_ADD


def _too_old(worker: Worker, needs: list[str]) -> bool:
    """It lacks something every current worker reports by itself."""
    missing = _missing(worker, needs)
    return bool(set(missing) & {*package_cache.CAPABILITIES, fresh_paths.CAPABILITY}) or (
        compose.COMPOSE_CAPABILITY in missing
        and compose.DOCKER_CAPABILITY in worker["capabilities"])


def refusal(workers: list[Worker], needs: list[str]) -> str | None:
    """Why a job with `needs` must not be queued at all, or None."""
    if not workers or any(not _missing(w, needs) for w in workers):
        return None
    return f"{_nobody_offers(needs, workers)}: {_what_to_do(workers, needs)}"


def _open(online: list[Worker], pinned: bool) -> list[Worker]:
    """The online nodes that would take a job but for their health: not draining, not in dev
    mode unless the job was sent to it by name."""
    return [w for w in online if not w.get("draining") and (pinned or not is_dev(w))]


def held_by(workers: list[Worker], needs: list[str], now: float, pinned: bool = False) -> list[str]:
    """The nodes whose own checks keep a job with `needs` waiting (design.md, A node that rests):
    each node that would take it holds it back, and there is one at least. Else empty."""
    open_ = _open([w for w in capable(workers, needs) if is_online(w, now)], pinned)
    if not open_ or not all(node_health.blocks(health.of(w), needs) for w in open_):
        return []
    return [w["worker"] for w in open_]


def waiting_for(workers: list[Worker], needs: list[str], now: float,
                pinned: bool = False) -> str | None:
    """Why a queued job cannot start right now, or None when a worker for it is online. A node
    in dev mode takes only a job sent to it by name (`pinned`)."""
    if not workers:
        return "no node has connected to this coordinator yet"
    fitting = capable(workers, needs)
    if not fitting:
        return f"{_nobody_offers(needs, workers)}: {_what_to_do(workers, needs)}"
    online = [w for w in fitting if is_online(w, now)]
    open_ = _open(online, pinned)
    if any(not node_health.blocks(health.of(w), needs) for w in open_):
        return None
    resting = health.reason(open_, needs)  # it says what is wrong and its fix
    if resting:
        return resting
    draining = ", ".join(w["worker"] for w in online if w.get("draining"))
    dev = ", ".join(w["worker"] for w in online if not w.get("draining") and is_dev(w))
    if dev and not draining:
        return (f"every node for this job is in dev mode ({dev}), which takes only jobs sent "
                f"with `--on`; for the owner: `mulebox machine config <name> --dev off` ends it")
    if online:
        return paused_reason(online)
    names = ", ".join(w["worker"] for w in fitting)
    return f"no node for this job is online (offline: {names})"


def paused_reason(paused: list[Worker]) -> str:
    """Every node a job could go to is paused: which, by whom and how it ends."""
    from mulebox.coordinator import pause_notes  # pause_notes needs nothing of this module
    names = "; ".join(f"{w['worker']}, paused {pause_notes.describe(w['drain_note'])}"
                      if "drain_note" in w else w["worker"] for w in paused)
    return (f"every node for this job is draining ({names}); "
            f"for the owner: `mulebox machine resume <name>` lets one take it")


def fleet_for(workers: list[Worker], job: dict[str, Any]) -> list[Worker]:
    """The workers a job may go to: with `--on` (`pinned_worker`), that one only."""
    pinned = job.get("pinned_worker") if job.get("kind", "job") == "job" else None
    return [w for w in workers if w["worker"] == pinned] if pinned else workers


def on_refusal(workers: list[Worker], name: str, needs: list[str]) -> str | None:
    """Why a job sent `--on <name>` must not be queued, or None: a node nobody knows, or one
    that does not offer what the job needs."""
    named = [w for w in workers if w["worker"] == name]
    if not named:
        known = ", ".join(sorted(w["worker"] for w in workers)) or "none yet"
        return (f"no node is named {name} (nodes: {known}); `mulebox machine list` shows "
                "their names")
    return refusal(named, needs)
