"""Whether GitHub cancelled a runner job while its started hook waits for a build slot (M16.15).

GitHub's runner never tells a job-started hook that the job was cancelled: it writes
`Cancellation/Shutdown message received.` in its diary (`<runner>/_diag/Worker_*.log`, diary.py)
and kills its job process five minutes later. Until then the hook would keep the run's place in
line, and a run first in line holds back every job behind it (coordinator/queue.py). So the hook
watches the diary of its own job: each job's runner process writes a diary of its own before it
starts the hook, so the newest when the hook starts is this job's, read whole (a cancel that came
before the hook began counts), then only what was added, a bounded piece per look. An older
job's diary is never read. A shutdown of the runner's service is written the same way and ends
the wait too. Only a whole line of the runner's own, its time and `INFO Worker` before the words,
counts: the diary also holds the job's own text (its message, step names and scripts), which
must never pass for a cancel, as a cancel lets the job end with no slot (layout.CANCELLED_EXIT).

The diary is only read, never changed, through diag_files.py (no link is followed).
"""

from __future__ import annotations

import re
from pathlib import Path

from mulebox.runners import diary
from mulebox.runners.diag_files import open_diag

CANCELLED = re.compile(rb"(?m)^\[\d{4}-\d\d-\d\d \d\d:\d\d:\d\dZ INFO Worker\] "
                       rb"Cancellation/Shutdown message received\.?\r?$")
CHUNK = 1024 * 1024
MAX_READ = 64 * 1024 * 1024  # per look, as diary.py reads at most; the rest at the next one
LINE_MAX = 4096  # a line cut between two looks is kept up to this; a longer one is no cancel


class CancelWatch:
    """Looks for GitHub's cancel in the diary of the job a started hook waits for."""

    def __init__(self, runner_dir: Path) -> None:
        self.runner_dir = Path(runner_dir)
        self.name: str | None = None
        self.offset = 0
        self.partial = b""  # the line not yet ended, read again with what follows
        self.inside = False  # within a line too long to be the cancel: skip to its end
        found = diary.newest(self.runner_dir)
        if found is not None:
            self.name = found.name

    def cancelled(self) -> bool:
        """True once the job's own diary says GitHub cancelled it."""
        if self.name is None:  # no diary yet: the first one written is this job's
            found = diary.newest(self.runner_dir)
            if found is None:
                return False
            self.name = found.name
        fh = open_diag(self.runner_dir, self.name)
        if fh is None:
            return False
        found = False
        try:
            with fh:
                fh.seek(self.offset)
                for _ in range(MAX_READ // CHUNK):  # to the end, so a grant never skips a cancel
                    piece = fh.read(CHUNK)
                    if not piece:
                        break
                    self.offset += len(piece)
                    found = self._scan(piece) or found
        except OSError:
            return found
        return found

    def _scan(self, piece: bytes) -> bool:
        """Whether the whole lines this piece ends hold the cancel; keep the line it leaves open."""
        seen = self.partial + piece
        end = seen.rfind(b"\n") + 1
        lines, self.partial = seen[:end], seen[end:]
        if self.inside and end:  # the rest of an overlong line is no line of the runner's own
            lines = lines[lines.find(b"\n") + 1:]
            self.inside = False
        elif self.inside:
            lines = b""
        if len(self.partial) > LINE_MAX:
            self.partial, self.inside = b"", True
        return CANCELLED.search(lines) is not None
