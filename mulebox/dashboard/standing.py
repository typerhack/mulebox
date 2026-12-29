"""What this node's dashboard knows about why it may have nothing to show (design.md, When something is
wrong): the node installs an update, or its owner turned mulebox off. Nothing here is a mode of its own:
the one is an upgrade in the queue (coordinator/upgrades.py), the other the mark of `mulebox off`
(common/off_mark.py)."""

from __future__ import annotations

import time
from collections.abc import Iterable
from typing import Any

from mulebox.common import off_mark
from mulebox.common.log import get_logger
from mulebox.dashboard.data import DashboardData

_log = get_logger(__name__)
UPDATING, OFF = "updating", "off"


def installs(pauses: Iterable[dict[str, Any]], node: str | None) -> bool:
    """Whether an upgrade of `node` installs now, by the pauses in force (coordinator/pauses.py)."""
    return node is not None and any(item.get("kind") == "upgrade" and item.get("target") == node
                                    and item.get("state") != "queued" for item in pauses)


def standing(data: DashboardData) -> str | None:
    """`off`, `updating`, or None, also when the store cannot be read. Blocking."""
    if off_mark.read() is not None:
        return OFF
    try:
        return UPDATING if installs(data.pauses(time.time()), data.local_name) else None
    except Exception:  # noqa: BLE001 - said only where something else went wrong already
        _log.warning("whether this node installs an update could not be read", exc_info=True)
        return None
