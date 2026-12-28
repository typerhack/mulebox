"""One try to download a Docker image from one of its sources (M33.20; design.md, Docker mirrors).

The script that pulls an image marks each try's begin and end in its output (worker/image_pull.py);
the node's log reader takes the marks out and counts what came between them (worker/pull_tally.py);
a job's result carries the tries to the coordinator, which keeps them (coordinator/image_tries.py).
A try: `image`, as the job names it, `source`, as the list of sources names it, `outcome`, `seconds`
and `bytes`, each of these two None when not known, and `ago`, how long before the report it ended.
"""

from __future__ import annotations

import math
import re
from typing import Any

from mulebox.common.image_sources import HUB, MAX_LENGTH, hub_path
from mulebox.common.network_errors import REGISTRY

SERVED, ABSENT, LOST, REFUSED, FAILED = "served", "absent", "lost", "refused", "failed"
OUTCOMES = (SERVED, ABSENT, LOST, REFUSED, FAILED)
MOST = 200  # of one job
MAX_IMAGE = 300
MAX_BYTES, MAX_SECONDS = 1e15, 1e7  # more is no image: a line that only looks like Docker's
_NO_SUCH = re.compile(r"manifest unknown|not found|does not exist|no such manifest|\b404\b", re.IGNORECASE)
_REFUSED = re.compile(r"denied|unauthorized|authentication required|forbidden|\b40[13]\b", re.IGNORECASE)


def source_of(image: str, asked: str) -> str:
    """The source that `asked` names, for a job that wants `image` (image_sources.candidates)."""
    path = hub_path(image)
    return asked.removesuffix(f"/{path}") if path and asked != image and asked.endswith(f"/{path}") else HUB


def why(said: str) -> str:
    """The outcome of a try that failed, from what Docker said. Docker Hub says `access denied` of an
    image it has not: that there is none counts before being refused."""
    for outcome, words in ((LOST, REGISTRY), (ABSENT, _NO_SUCH), (REFUSED, _REFUSED)):
        if words.search(said):
            return outcome
    return FAILED


def _number(value: Any, most: float) -> float | None:
    good = isinstance(value, (int, float)) and not isinstance(value, bool)
    return value if good and math.isfinite(value) and 0 <= value <= most else None


def clean(tries: Any) -> list[dict[str, Any]]:
    """The tries of a node's report that read as such, the first MOST of them."""
    found = []
    for one in (tries if isinstance(tries, list) else [])[:MOST]:
        if not isinstance(one, dict) or one.get("outcome") not in OUTCOMES:
            continue
        image, source = one.get("image"), one.get("source")
        if not (isinstance(image, str) and 0 < len(image) <= MAX_IMAGE
                and isinstance(source, str) and 0 < len(source) <= MAX_LENGTH):
            continue
        size = _number(one.get("bytes"), MAX_BYTES)
        found.append({"image": image, "source": source, "outcome": one["outcome"],
                      "seconds": _number(one.get("seconds"), MAX_SECONDS),
                      "ago": _number(one.get("ago"), MAX_SECONDS) or 0.0, "bytes": int(size) if size else None})
    return found
