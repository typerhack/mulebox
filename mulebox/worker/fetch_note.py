"""A line in a job's log after a long apt download that nothing keeps (docs/design.md, Downloads).

apt in a job's container or in a build step downloads the same packages in every run, as the
container and the refreshed layer are thrown away. Nobody notices on a fast line; on a slow one it
held a slot for 50 minutes (2026-12-26). mulebox cannot keep them by itself, as they are fetched
inside the project's own container or Dockerfile, so it says what they cost, once a job, and where
the ways to keep them are, for the agent that reads the log.
"""

from __future__ import annotations

from mulebox.common import units
from mulebox.common.download_lines import APT
from mulebox.common.download_watch import DownloadWatch

LONG_S = 120.0


class FetchNote:
    def __init__(self) -> None:
        self._seconds: dict[bool, float] = {}
        self._bytes: dict[bool, int] = {}
        self._said = False  # apt's apart from every other

    def after(self, watch: DownloadWatch) -> str:
        """The line to add after the one the watch just read, or nothing. What it ended is taken."""
        ended, watch.ended = watch.ended, None
        if ended is None or self._said:
            return ""
        apt = ended[0] == APT
        seconds = self._seconds[apt] = self._seconds.get(apt, 0.0) + ended[2]
        size = self._bytes[apt] = self._bytes.get(apt, 0) + (ended[1] or 0)
        if seconds < LONG_S:
            return ""
        self._said = True
        if not apt:
            return (f"mulebox: this job held its slot {round(seconds / 60)} min to download "
                    f"{units.size(size)}; a `download:` line in .mulebox.yml fetches it while a job "
                    "waits in line (`mulebox guide downloads`)\n")
        return (f"mulebox: apt took {round(seconds / 60)} min to download "
                f"{units.size(size)}, and a run after this one may download it again; "
                "`mulebox guide downloads` says how to keep it\n")
