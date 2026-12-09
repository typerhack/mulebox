"""What a job sent from away is, whatever its project says (design.md, Remote jobs, M27.8).

A device away from home (principal.py, the `device` role) sends jobs that run isolated in a
container and walled off from the home network: the needs `isolated` and `walled`
(common/isolation.py) are added to its submit and `unisolated` taken out, so only a worker that
walls a job claims it, and an older worker, which offers no `walled`, never does. What cannot
run that way is refused at submit with its own code, before anything is uploaded:

- an Apple job (one that runs on macOS): a Mac gives no container (design.md, Decided, 6);
- a compose job: its services and image builds use the node's Docker engine, whose networks
  reach the home network; walling them is a later step.

`--from-stage` is dropped: what a rerun takes over is a compose job a node kept, made at home
and not walled, so a job from away runs from the start (and never takes a kept job's place).
"""

from __future__ import annotations

from typing import Any

from mulebox.common import compose, isolation, systems
from mulebox.coordinator.errors import BadRequest

APPLE_FIX = ("an Apple job runs on a Mac, which has no container to wall it off from the home "
             "network: run it at home, where the dev machine reaches the node over ssh")
COMPOSE_FIX = ("a compose job from away runs walled, with the owner's word for each project: at "
               "home, `mulebox remote projects --compose-on <project>` with a code from the "
               "user's authenticator app; or run it at home")


def refusal(body: dict[str, Any], compose_ok: bool = False) -> BadRequest | None:
    """Why a device's submit cannot run from away, or None. `compose_ok`: the owner let this
    device send this project's compose jobs, which then run walled (M27.8)."""
    needs = body.get("needs") if isinstance(body.get("needs"), list) else []
    asked = body.get("os") if isinstance(body.get("os"), str) else None
    if (asked is None or asked in systems.CHOICES) and systems.need(asked, needs) == systems.MACOS:
        return BadRequest("a job sent from away cannot run on macOS", error_code=
                          "remote.apple_refused", fix=APPLE_FIX)
    env = body.get("env")
    if isinstance(env, dict) and compose.COMPOSE_FILES_KEY in env and not compose_ok:
        return BadRequest("this device may not send this project's compose jobs from away",
                          error_code="remote.compose_refused", fix=COMPOSE_FIX)
    return None


def shaped(body: dict[str, Any]) -> dict[str, Any]:
    """The submit as a job from away runs: isolated and walled, never a rerun of a kept job."""
    said = body.get("needs")
    needs = isolation.from_away(list(said) if isinstance(said, list) else [])
    env = body.get("env")
    if isinstance(env, dict) and compose.COMPOSE_FILES_KEY in env:
        needs.append(isolation.WALLED_COMPOSE)  # a worker that walls the services too
    shaped = {**body, "needs": needs}
    shaped.pop("from_stage", None)
    return shaped
