"""Whether GitHub cancelled a runner job while its started hook waits for a build slot (M16.15).

GitHub's runner never tells a job-started hook that the job was cancelled: it writes
`Cancellation/Shutdown message received.` in its diary (`<runner>/_diag/Worker_*.log`, diary.py)
and kills its job process five minutes later. Until then the hook would keep the run's place in
line, and a run first in line holds back every job behind it (coordinator/queue.py). So the hook
watches the diary of its own job: each job's runner process writes a diary of its own before it
starts the hook, so the newest when the hook starts is this job's, read whole (a cancel that came
before the hook began counts), then only what was added, a bounded piece per look. An older
job's diary is never read. A shutdown of the runner's service is written the same way and ends
the wait too.

The diary is only read, never changed, through diag_files.py (no link is followed).
"""

from __future__ import annotations

import re
from pathlib import Path

from mulebox.runners import diary
from mulebox.runners.diag_files import open_diag

CANCELLED = re.compile(rb"Cancellation/Shutdown message received")
CHUNK = 1024 * 1024
MAX_READ = 64 * 1024 * 1024  # per look, as diary.py reads at most; the rest at the next one
_KEEP = 64  # the end of a piece, so a line cut between two looks is still found


class CancelWatch:
    """Looks for GitHub's cancel in the diary of the job a started hook waits for."""

    def __init__(self, runner_dir: Path) -> None:
        self.runner_dir = Path(runner_dir)
        self.name: str | None = None
        self.offset = 0
        self.tail = b""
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
                    seen = self.tail + piece
                    self.tail = seen[-_KEEP:]
                    found = found or CANCELLED.search(seen) is not None
        except OSError:
            return found
        return found
