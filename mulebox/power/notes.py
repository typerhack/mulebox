"""What `mulebox off` tells besides its steps: what waits on GitHub, what stays running and why, and
what the line does meanwhile."""

from __future__ import annotations

import os
import time
from typing import TYPE_CHECKING, Any

from mulebox.common import units
from mulebox.power import processes, queue_link
from mulebox.power.services_off import NodeServices

if TYPE_CHECKING:
    from mulebox.power.machine import Machine


def before(services: NodeServices) -> list[str]:
    names = [f.name for f in services.runners()]
    if not names:
        return []
    return [f"GitHub runners here: {', '.join(names)}. While mulebox is off, GitHub runs that wait for "
            "them stay queued on GitHub, which cancels one that has waited 24 hours"]


def away() -> dict[str, Any] | None:
    """`{"until": <time>}` while this node's gateway lets paired machines in from away; None when it
    does not, or there is no gateway here."""
    from mulebox.coordinator import gateway_admin, gateway_locks

    try:
        if not gateway_admin.installed(os.environ):
            return None
        _, reply = gateway_admin.answer('{"command": "away_status"}', None, os.environ, by="mulebox off")
    except Exception:  # noqa: BLE001 - a line of information, never in the way of `off`
        return None
    opened, ends = gateway_locks.open_until(reply) if reply.get("ok") else (False, None)
    return {"until": ends} if opened else None


def until(at: Any) -> str:
    return time.strftime("until %H:%M", time.localtime(at)) if isinstance(at, (int, float)) else \
        "until it is turned off"


def after(m: Machine) -> list[str]:
    out = _line(m) if m.node is not None else []
    listed = processes.listing(m.services.paths.runners if m.services else None)
    root = [p for p in listed if p.system]
    if root:
        out.append(f"left running: {' and '.join(sorted({p.what for p in root}))} "
                   f"({units.size(sum(p.memory for p in root))} together); they belong to root, and hold "
                   "nothing for a job")
    if m.coordinates and (found := away()) is not None:
        out.append(f"away mode stays on {until(found['until'])}, though nothing answers from away while "
                   "mulebox is off. To close it: `mulebox away off` on a dev machine, or `mulebox "
                   "remote-gateway away off` here")
    for process in listed:
        if process.what == processes.FEED:
            out.append(f"still open: {process.what} (pid {process.pid}), which a bar of your own runs "
                       "(docs/desktop-bar.md); it is that bar's to stop")
        elif process.what in processes.WAITERS.values():
            out.append(f"still open: {process.what} (pid {process.pid}), which keeps its place in line and "
                       "goes on after `mulebox on`; `mulebox cancel` takes it back")
        elif not process.system:
            out.append(f"still open: `{process.what}` (pid {process.pid}), which ends by itself or with "
                       "Ctrl-C where it runs")
    return [*out, "mulebox is off on this machine, also after a restart, until `mulebox on`"]


def _line(m: Machine) -> list[str]:
    rows = m.queue.rows() if m.queue else None
    if rows is None:
        return []
    if not m.coordinates:
        kept = queue_link.waiting(rows, m.node.name)
        return ["new jobs go to the other nodes"
                + (f"; {kept} sent to this one by name wait in line for it" if kept else "")]
    count = queue_link.waiting(rows)
    kept = (f"{count} job{'s' if count != 1 else ''} in line stay{'' if count != 1 else 's'} there and "
            f"start{'' if count != 1 else 's'} after `mulebox on`" if count else "no job waits in line")
    out = [f"{kept}. New ones are refused; the queue, logs and results can still be read"]
    if others := queue_link.elsewhere(rows, m.node.name):
        out.append(f"{others} on other nodes go on to their end, and their results are kept; those nodes "
                   "get no new job until `mulebox on`, as the queue is here")
    return out
