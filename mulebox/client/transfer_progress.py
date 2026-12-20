"""How far a transfer through the relay has got, said as it moves (M27.21; design.md, Remote
access through a relay, Transfer progress).

A snapshot or delta sent to the node (client/upload_resume.py) and files fetched back
(client/download_resume.py) each get one `Progress`: bytes of the whole, speed and time left.

- Nothing is said for the first QUIET_S: most transfers end sooner, and a line for them is noise.
- At a terminal, one line rewritten in place at most every TTY_EVERY_S, ended when done.
- Elsewhere (an agent reading stderr), one line every LINE_EVERY_S, the same words.
- With `--json` (client/json_end.py), the lines are JSON objects on stderr instead,
  `{"event": "transfer", ...}`, and the end object gets `transfers`: each one's bytes, seconds and
  resumes.
- The speed is that of the last WINDOW_S; a resume starts it again, as the bytes before the drop
  say nothing of the connection after it. Time left is said only once a speed is known.

Bytes counted on an upload are those the link took, which runs ahead of what the node has by
the system's socket buffers, up to about 4 MB on macOS: on a slow line a small upload is
"handed to the link" before it has arrived, and says so. The node's resume point, not this count,
decides where a resume starts; the node's own count is part 2 (M27.21).
"""

from __future__ import annotations

import json
import sys
import threading
import time
from collections import deque
from collections.abc import Callable
from typing import Any, TextIO

from mulebox.client import json_end
from mulebox.client.report import PREFIX
from mulebox.common import units

QUIET_S = 2.0
TTY_EVERY_S = 0.5
LINE_EVERY_S = 10.0
WINDOW_S = 20.0
LEAST_SPEED = 16.0  # bytes a second; less is a stall, not a speed
MOST_LEFT_S = 86400.0  # a time left past a day is no estimate
WORDS = {"upload": "sending the snapshot", "delta": "sending the changed files",
         "download": "fetching the files"}


class Progress:
    def __init__(self, kind: str, total: int | None, out: TextIO | None = None,
                 clock: Callable[[], float] = time.monotonic, tty: bool | None = None,
                 as_json: bool | None = None) -> None:
        self.kind, self.total, self.done = kind, total, 0
        self.resumes = 0
        self._out = out or sys.stderr
        self._clock = clock
        self._tty = self._out.isatty() if tty is None else tty
        self._json = json_end.active() if as_json is None else as_json
        self._began = clock()
        self._said: float | None = None
        self._open_line = False
        self._window: deque[tuple[float, int]] = deque([(self._began, 0)])
        self._piped = 0  # an upload: bytes the link took, ahead of the node by its buffers
        self.node_counts = False  # an upload: `done` is what the node says it holds
        self._lock = threading.Lock()  # the node's count comes from a thread of its own

    def sized(self, total: int) -> None:
        """The whole size, once the other side named it (a download's head)."""
        self.total = total

    def at(self, done: int, resumed: bool = False) -> None:
        """Bytes of the whole that are there now; `resumed`: after a drop, from here."""
        with self._lock:
            if not self.node_counts:
                self._piped = done
            self._at(done, resumed)

    def confirmed(self, held: int) -> None:
        """What the node says it holds of an upload (transfers.py, through `status`): from
        then on `done` is the node's, and the speed is measured on its counts."""
        with self._lock:
            if not self.node_counts:
                self.node_counts = True
                self._window = deque()
            self._at(held, False)

    def _at(self, done: int, resumed: bool) -> None:
        now = self._clock()
        if resumed:
            self.resumes += 1
            self._window = deque()
            self._end_line()
            self._emit(now, "resumed")
        self.done = done
        self._window.append((now, done))
        # Keep the last reading from before the window as its start: through the relay bytes come
        # in bursts (256 KB frames) read as several chunks at once, and two readings of one burst
        # span no time, so no speed (seen 2026-12-20).
        while len(self._window) > 2 and now - self._window[1][0] >= WINDOW_S:
            self._window.popleft()
        every = TTY_EVERY_S if self._tty and not self._json else LINE_EVERY_S
        if now - self._began < QUIET_S or (self._said is not None and now - self._said < every):
            return
        self._emit(now, "moving")

    def advance(self, n: int) -> None:
        """`n` more bytes taken by the link (an upload) or arrived (a download)."""
        with self._lock:
            self._piped += n
            if not self.node_counts:
                self._at(self._piped, False)

    def handed(self) -> None:
        """An upload's last byte has been with the link for QUIET_S and the node has not
        answered: said once, so a slow line neither looks finished at 100% nor goes silent."""
        self._emit(self._clock(), "handed")

    def finish(self) -> None:
        """The transfer is whole: a last line if anything was said, and its record."""
        now = self._clock()
        if self._said is not None:
            self._emit(now, "done")
        self._end_line()
        json_end.appended("transfers", {"kind": self.kind, "bytes": self.done,
                                        "total": self.total, "resumes": self.resumes,
                                        "seconds": round(now - self._began, 1)})

    def speed(self) -> float | None:
        """Bytes a second over the window; None until it spans a second."""
        if len(self._window) < 2:
            return None
        (t0, d0), (t1, d1) = self._window[0], self._window[-1]
        return (d1 - d0) / (t1 - t0) if t1 - t0 >= 1.0 else None

    def left_s(self) -> float | None:
        speed = self.shown_speed()
        if not self.total or speed is None:
            return None
        left = max(0.0, (self.total - self.done) / speed)
        return left if left <= MOST_LEFT_S else None

    def shown_speed(self) -> float | None:
        """The speed worth saying: none while next to nothing moves (a stall or a cut, where
        "2 B/s, about 149h left" was seen, 2026-12-20)."""
        speed = self.speed()
        return speed if speed is not None and speed >= LEAST_SPEED else None

    def words(self, state: str = "moving") -> str:
        whole = f" of {units.size(self.total)}" if self.total else ""
        share = f" ({self.done * 100 // self.total}%)" if self.total else ""
        text = f"{WORDS.get(self.kind, self.kind)}: {units.size(self.done)}{whole}{share}"
        if state == "resumed":
            return f"{WORDS.get(self.kind, self.kind)}: resumed at {units.size(self.done)}{whole}"
        if state == "handed":
            held = f"the node has {units.size(self.done)}" if self.node_counts else \
                "the node is still taking it in"
            return (f"{WORDS.get(self.kind, self.kind)}: all {units.size(self._piped)} handed "
                    f"to the link; {held}")
        if state == "done":
            return f"{text}, done in {units.duration(self._clock() - self._began)}"
        speed, left = self.shown_speed(), self.left_s()
        if speed is not None:
            text += f", {units.rate(speed)}"
        if left is not None:
            text += f", about {units.duration(left)} left"
        return text

    def _emit(self, now: float, state: str) -> None:
        self._said = now
        if self._json:
            speed, left = self.speed(), self.left_s()
            self._out.write(json.dumps({
                "event": "transfer", "kind": self.kind, "state": state, "bytes": self.done,
                "total": self.total, "bytes_s": None if speed is None else round(speed),
                "left_s": None if left is None else round(left), "resumes": self.resumes},
                sort_keys=True) + "\n")
        elif state == "resumed":
            return  # the caller already said where it goes on, in its own words
        elif self._tty:
            self._out.write(f"\r\033[K{PREFIX}{self.words(state)}")
            self._open_line = True
        else:
            self._out.write(f"{PREFIX}{self.words(state)}\n")
        self._out.flush()

    def pause(self) -> None:
        """Before another line of the caller's: a line rewritten in place is ended first."""
        self._end_line()

    def _end_line(self) -> None:
        if self._open_line:
            self._out.write("\n")
            self._out.flush()
            self._open_line = False


def node_line(transfer: Any) -> str | None:
    """A job's transfer as the node counts it (`transfer` in `status` and the queue,
    coordinator/transfers.py), in words; None when there is none or it is not well formed."""
    if not isinstance(transfer, dict) or not isinstance(transfer.get("bytes"), int):
        return None
    done, total = transfer["bytes"], transfer.get("total")
    words = WORDS.get(str(transfer.get("kind")), "moving files")
    whole = (f" of {units.size(total)} ({done * 100 // total}%)"
             if isinstance(total, int) and total > 0 else "")
    toward = "to" if transfer.get("kind") == "download" else "from"
    device = f" {toward} {transfer['device']}" if transfer.get("device") else ""
    ended = {"done": ", done", "dropped": ", dropped: goes on when the device is back"}.get(
        str(transfer.get("state")), "")
    speed = transfer.get("bytes_s")
    if not ended and isinstance(speed, (int, float)) and speed > 0:
        ended = f", {units.rate(speed)}"
    resumed = f", resumed {transfer['resumes']}x" if transfer.get("resumes") else ""
    return f"{words}{device} through the relay: {units.size(done)}{whole}{resumed}{ended}"
