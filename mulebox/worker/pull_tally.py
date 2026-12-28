"""What each source of Docker images gave a job, read from the job's output (M33.20).

image_pull.py's script prints a mark before and after each try. They are taken out of the log here,
and what Docker said between them gives the layers' bytes (pullnoise.py) and why a try failed. The
bytes are a lower bound, as Compose 5 does not print the last piece of a layer; where Docker names no
size (no Compose on the node) they are not known. A mark names its job, so another job's log printed by this
one counts nothing.
"""

from __future__ import annotations

from typing import Any

from mulebox.common import image_tries
from mulebox.worker.pullnoise import PullNoise

MARK = "mulebox-pull-try:"
_KEPT = 4000  # characters of what a try said


class PullTally:
    def __init__(self, job_id: str) -> None:
        self._mark = f"{MARK} {job_id} "
        self.tries: list[dict[str, Any]] = []
        self._open: tuple[str, str, float | None] | None = None  # image, source, began
        self._noise = PullNoise()
        self._said = ""

    def line(self, text: str) -> bool:
        """True when `text` is a mark, which no log shows."""
        if not text.startswith(self._mark):
            if self._open is not None and text in self._noise.line(text):  # not a layer's progress
                self._said = (self._said + text)[-_KEPT:]
            return False
        words = text[len(self._mark):].split()
        if len(words) in (3, 4) and words[0] == "begin":
            image, asked = words[1:3]
            self._open = image, image_tries.source_of(image, asked), _seconds(words[3:])
            self._noise, self._said = PullNoise(), ""
        elif words[:1] == ["end"] and len(words) in (2, 3) and self._open is not None:
            self._end(words[1] == "served", _seconds(words[2:]))
        return True

    def _end(self, served: bool, ended: float | None) -> None:
        (image, source, began), self._open = self._open, None
        took = round(max(0.0, ended - began), 2) if began is not None and ended is not None else None
        if len(self.tries) < image_tries.MOST:
            self.tries.append({"image": image, "source": source, "seconds": took, "ended": ended,
                               "outcome": image_tries.SERVED if served else image_tries.why(self._said),
                               "bytes": self._noise.total or None})


    def report(self, now: float) -> list[dict[str, Any]]:
        """The tries for a job's result sent at `now`, by the node's clock."""
        return [{**{k: v for k, v in one.items() if k != "ended"},
                 "ago": round(max(0.0, now - one["ended"]), 1) if one["ended"] else 0.0} for one in self.tries]


def _seconds(words: list[str]) -> float | None:
    """Bash's EPOCHREALTIME, which has a comma in some languages; None from a bash without it."""
    try:
        return float(words[0].replace(",", ".")) if words else None
    except ValueError:
        return None
