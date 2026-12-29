"""What a job sent from away is, whatever its project says (design.md, Remote jobs, M27.8).

A device away from home (principal.py, the `device` role) sends jobs that run isolated in a
container and walled off from the home network: the needs `isolated` and `walled`
(common/isolation.py) are added to its submit and `unisolated` taken out, so only a worker that
walls a job claims it, and an older worker, which offers no `walled`, never does. What cannot
run that way is refused at submit with its own code, before anything is uploaded:

- an Apple job (one that runs on macOS): a Mac gives no container (design.md, Decided, 6);
- a compose job of a project the owner has not allowed compose jobs of: allowed, its services
  run walled too (worker/compose_walled.py).

`--from-stage` is dropped: what a rerun takes over is a compose job a node kept, made at home
and not walled, so a job from away runs from the start (and never takes a kept job's place).
"""

from __future__ import annotations

from typing import Any

from mulebox.common import away_allow, compose, isolation, systems
from mulebox.coordinator.errors import BadRequest



def refusal(body: dict[str, Any], compose_ok: bool = False, device: str = "<device>",
            at_node: str | None = None, from_here: bool = False) -> BadRequest | None:
    """Why a device's submit cannot run from away, or None. `compose_ok`: the owner let this
    device send this project's compose jobs, which then run walled (M27.8). `device` and
    `at_node`, the dashboard's address on the node, go into what the user is told, and with `from_here`
    the way that needs no one at home."""
    needs = body.get("needs") if isinstance(body.get("needs"), list) else []
    asked = body.get("os") if isinstance(body.get("os"), str) else None
    if (asked is None or asked in systems.CHOICES) and systems.need(asked, needs) == systems.MACOS:
        return BadRequest("a job sent from away cannot run on macOS", error_code=
                          "remote.apple_refused")
    env = body.get("env")
    if isinstance(env, dict) and compose.COMPOSE_FILES_KEY in env and not compose_ok:
        project = str(body.get("project") or "<project>")
        fix, ask = away_allow.compose(project, device, at_node, from_here)
        return BadRequest(f"compose jobs of {project} from away are off for this device "
                          f"({device}); nothing was uploaded",
                          error_code="remote.compose_refused", fix=fix, ask=ask)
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
