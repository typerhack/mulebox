"""Project orders on this node: `project reset` and `clean` for every node (M25.4), the
storage cleanup run now (`sweep`, storage_sweep.py), and a retired project's cleanup (`retire`,
retire.py, M33.4), whose answer carries `freed`.

The coordinator sends them with a claim's or heartbeat's reply (`orders`,
coordinator/project_orders.py). Each runs in a thread of its own, so the loop keeps tending
jobs, and what it printed goes back as `order_done` once it ends. While one runs the node claims
no job, so none starts in a folder being removed; a clean skips the branches this node runs a
job in now. Split from agent.py: `Agent` provides `node`, `paths`, `active`, `link` and `_call`.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

from mulebox.common.errors import MuleboxError
from mulebox.common.log import get_logger
from mulebox.common.protocol import MessageType
from mulebox.common.retire_feature import ACTION as RETIRE
from mulebox.common.upgrade_release_feature import REPLY_FIELD
from mulebox.worker import project_work, release_order, retire, upgrade_left
from mulebox.worker.link import LinkError, request

LOG = get_logger("worker.orders")


def retired(order: dict[str, Any], node: Any, paths: Any, busy: set[str],
            still: Callable[[], bool] = lambda: True) -> tuple[int, str, dict[str, Any]]:
    """(exit code, what it printed, `freed`) of a retired project's cleanup (retire.py)."""
    lines: list[str] = []
    try:
        code, freed = retire.run(node, paths, str(order["project"]), busy, lines.append, still)
    except (MuleboxError, OSError, KeyError, ValueError, TypeError) as exc:
        lines.append(f"mulebox: {exc}")
        return 2, "\n".join(lines), {}
    return code, "\n".join(lines), {"freed": freed}


def run(order: dict[str, Any], node: Any, paths: Any, skip: set[tuple[str, str]]
        ) -> tuple[int, str]:
    """(exit code, what it printed) of one order."""
    lines: list[str] = []
    try:
        if order.get("action") == "reset":
            project_work.reset(node, paths, str(order["project"]), order.get("branch"),
                               bool(order.get("caches")), bool(order.get("yes")), lines.append)
        elif order.get("action") == "clean":
            used = {project: {branch or None: float(when) for branch, when in seen.items()}
                    for project, seen in (order.get("used") or {}).items()}
            project_work.clean(node, paths, used, int(order.get("days", 14)),
                               bool(order.get("yes")), lines.append, skip)
        else:
            return 2, f"mulebox: this node does not know the order {order.get('action')!r}"
    except (MuleboxError, OSError, KeyError, ValueError, TypeError) as exc:
        lines.append(f"mulebox: {exc}")
        return 2, "\n".join(lines)
    return 0, "\n".join(lines)


class Ordering:
    def _still_current(self, order: dict[str, Any]) -> bool:
        """Whether a retire order is still the one in force; asked of the coordinator right
        before each removal. No usable answer stops the order (a failure, tried again)."""
        try:
            reply = self.link.call(request(
                MessageType.RETIRE, action="current", worker=self.node.name,
                project=order.get("project"), generation=order.get("generation"),
                order_id=order.get("order_id")))
        except LinkError as exc:
            raise MuleboxError(f"could not ask the coordinator whether to go on: {exc}") from exc
        if reply.type is not MessageType.RETIRE_OK:
            raise MuleboxError("the coordinator did not say whether to go on: "
                               f"{reply.body.get('message')}")
        return reply.body.get("current") is True

    def _order_state(self) -> dict[str, Any]:
        if not hasattr(self, "_orders"):
            self._orders = {"seen": set(), "running": {}, "done": []}
        return self._orders

    def _take_orders(self, body: dict[str, Any]) -> None:
        state = self._order_state()
        for order in body.get("orders") or ():
            order_id = order.get("order_id") if isinstance(order, dict) else None
            if not isinstance(order_id, str) or order_id in state["seen"]:
                continue
            state["seen"].add(order_id)
            skip = {(job.project, job.folder_name) for job in self.active.values()}
            LOG.info("project order %s: %s", order_id, order.get("action"))

            if order.get("action") == "sweep":  # claims stop only while it removes
                threading.Thread(target=self._swept_order, args=(order, order_id),
                                 daemon=True).start()
                continue

            kept = getattr(self, "kept", None)  # failed jobs kept for a rerun (agent_kept.py)
            busy = ({job.project for job in self.active.values()}
                    | {k.project for k in (kept.jobs.values() if kept is not None else ())})

            fetching = getattr(self, "_data_stop", lambda: None)()  # agent_data.py: it may write there

            def work(order=order, order_id=order_id, skip=skip, busy=busy) -> None:
                if fetching is not None:
                    fetching.wait(60.0)
                extra: dict[str, Any] = {}
                if order.get("action") == RETIRE:  # checked again here (retire.py)
                    code, output, extra = retired(order, self.node, self.paths, busy,
                                                  lambda: self._still_current(order))
                else:
                    code, output = run(order, self.node, self.paths, skip)
                state["done"].append((order_id, code, output, extra))
                state["running"].pop(order_id, None)
            state["running"][order_id] = threading.Thread(target=work, daemon=True)
            state["running"][order_id].start()

    def _take_release_upgrades(self, body: dict[str, Any]) -> None:
        """An upgrade to a signed release handed out: its waiter started apart (M27.20)."""
        if body.get(REPLY_FIELD):
            if not hasattr(self, "_release_started"):
                self._release_started: set[str] = set()
            release_order.take(body, self.paths.staging / "upgrades", self._release_started,
                               upgrade_left.installed_program())

    def _swept_order(self, order: dict[str, Any], order_id: str) -> None:
        code, output = self._sweep_order(order)  # storage_sweep.py
        self._order_state()["done"].append((order_id, code, output, {}))

    def _ordering(self, now: float) -> bool:
        """Report the orders that ended; True while one still runs (claim no job then)."""
        state = self._order_state()
        while state["done"]:
            order_id, code, output, extra = state["done"][0]
            try:
                self._call(request(MessageType.ORDER_DONE, order_id=order_id, exit_code=code,
                                   output=output, **extra), now)
            except LinkError:
                break  # told on a later step
            state["done"].pop(0)
        return bool(state["running"])
