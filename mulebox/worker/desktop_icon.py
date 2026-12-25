"""What a node says of mulebox's icon in its own desktop's bar (M31.6), with every claim and heartbeat:
`icon`, as a dev machine says it (common/icon_state.py), for the dashboard's Settings. A node with no
icon and nobody logged in to a desktop says nothing, and is not listed there; nor is a node in another
place, which cannot have the icon (client/node_here.py)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from mulebox.client import tray_desktop
from mulebox.common import icon_state
from mulebox.worker import background

READ_S = 5.0  # its files
LOOK_S = 300.0  # for a desktop, which takes a program: beside the loop


class Watch:
    def __init__(self, far: bool = False, read: Callable[[], dict[str, Any] | None] | None = None,
                 desktop: Callable[[], bool] | None = None,
                 start: Callable[[Callable[[], None]], background.Task] | None = None) -> None:
        self.far = far
        self._read, self._desktop, self._start = read, desktop, start
        self._said: dict[str, Any] | None = None
        self._read_at = self._look_at = float("-inf")
        self._has_desktop = False
        self._task: background.Task | None = None

    def _look(self) -> None:
        self._has_desktop = (self._desktop or tray_desktop.logged_in)()

    def fields(self, now: float) -> dict[str, Any]:
        if self.far:
            return {}
        if now - self._read_at >= READ_S:
            self._said, self._read_at = (self._read or icon_state.read)(), now
        if self._said is None:
            return {}
        if self._said["state"] == icon_state.NONE:
            if now - self._look_at >= LOOK_S and (self._task is None or self._task.done):
                self._look_at, self._task = now, (self._start or background.start_thread)(self._look)
            if not self._has_desktop:
                return {}
        return {"icon": self._said}
