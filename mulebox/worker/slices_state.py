"""Whether this worker's jobs go in slices of their own now, and what it reports of them (design.md,
A boost that reaches every part of a job, The service: Absent or older).

Slices are used when node.toml says `slices = true` and mulebox-slices answers `hello` with
protocol 1 among its protocols. With no socket, a refused uid or no protocol in common, jobs
take today's layout, said once in the worker's log for each new reason. `hello` is asked again
after a request found the service gone, at most every RECHECK_S, also while slices are off, so
the machine report names an installed service's version. `share` sets `mulebox.slice`'s weight
to node.toml's `slice_weight` once slices work, and again when it changes or the service came
back.
"""

from __future__ import annotations

import sys
import threading
import time
from collections.abc import Callable
from typing import Any

from mulebox.common import slices_feature
from mulebox.common.config import NodeConfig
from mulebox.common.log import get_logger
from mulebox.worker.slices_client import PROTOCOL, SlicesClient, SlicesError, SlicesUnavailable

LOG = get_logger("worker.slices")
RECHECK_S = 60.0
NOT_LINUX = "slices are for Linux nodes"


class SliceState:
    def __init__(self, client: SlicesClient | None,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.client, self.clock = client, clock
        self.version: str | None = None
        self.why: str | None = NOT_LINUX if client is None else None  # why not usable
        self.checked_at: float | None = None
        self.shared: int | None = None  # mulebox.slice's weight as last set
        self._said: str | None = None
        self._lock = threading.Lock()

    def _hello(self) -> None:
        self.checked_at = self.clock()
        try:
            answer = self.client.hello()
        except SlicesUnavailable:
            self.version, self.why = None, f"no service at {self.client.path}"
            return
        except SlicesError as exc:
            self.version = None
            self.why = ("the service refused this user" if exc.service_code == "slices.not_owner"
                        else f"the service refused hello: {exc}")
            return
        version = answer.get("version")
        self.version = version if isinstance(version, str) else None
        protocols = answer.get("protocols")
        if not isinstance(protocols, list) or PROTOCOL not in protocols:
            self.why = f"protocol {PROTOCOL} not offered"
            return
        if self.why is not None:
            self.shared = None  # back, perhaps restarted: its weight is set again
        self.why = None

    def _check(self) -> None:
        if self.client is None:
            return
        due = self.checked_at is None or (
            self.why is not None and self.clock() - self.checked_at >= RECHECK_S)
        if due:
            self._hello()

    def lost(self, exc: Exception) -> None:
        """A request found the service gone: `hello` is asked again before slices are used."""
        if isinstance(exc, SlicesUnavailable):
            with self._lock:
                self.version, self.why = None, f"no service at {self.client.path}"
                self.checked_at = self.clock()

    def usable(self, node: NodeConfig) -> bool:
        """Whether a new job goes in a slot of its own; a reason not to is logged once."""
        with self._lock:
            self._check()
            if not node.slices:
                return False
            if self.why is not None:
                if self._said != self.why:
                    LOG.warning("slices are on in node.toml but not used: %s; jobs run as before "
                                "(`mulebox machine slices status`)", self.why)
                    self._said = self.why
                return False
            if self._said is not None:
                LOG.info("slices in use again (mulebox-slices %s)", self.version or "?")
            self._said = None
            return True

    def sync_share(self, node: NodeConfig) -> None:
        """`mulebox.slice`'s weight to node.toml's, when slices are used and it differs."""
        if not self.usable(node) or self.shared == node.slice_weight:
            return
        try:
            self.client.share(node.slice_weight)
        except SlicesError as exc:
            LOG.warning("could not set mulebox.slice's weight to %d: %s", node.slice_weight, exc)
            self.lost(exc)
            return
        self.shared = node.slice_weight
        LOG.info("mulebox.slice's weight is %d", node.slice_weight)

    def report(self, node: NodeConfig) -> dict[str, Any]:
        """The machine report's `slices` (common/slices_feature.py)."""
        with self._lock:
            self._check()
            state = (slices_feature.OFF if not node.slices else
                     slices_feature.ON if self.why is None else slices_feature.UNAVAILABLE)
            return slices_feature.report(node.slices, state, node.slice_weight, self.why,
                                         self.version)


def for_platform(platform: str = sys.platform) -> SliceState:
    return SliceState(SlicesClient() if platform.startswith("linux") else None)
