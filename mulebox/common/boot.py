"""This machine's boot: which one it is, and when it began.

Linux gives both in /proc (`boot_id`, and `btime` in /proc/stat); a Mac gives its boot time from
`sysctl kern.boottime`, which also names the boot. With neither, None: nothing is judged from it.
Used by the worker to tell a power cut from a kill (worker/power_cut.py) and by the coordinator for
a day's fresh start (coordinator/fresh_day.py).
"""

from __future__ import annotations

import re
import subprocess
from functools import lru_cache
from pathlib import Path

BOOT_ID = Path("/proc/sys/kernel/random/boot_id")
PROC_STAT = Path("/proc/stat")
_BOOTTIME = re.compile(r"sec\s*=\s*(\d+)")
_BTIME = re.compile(r"^btime\s+(\d+)\s*$", re.MULTILINE)


def _mac_boot_seconds() -> int | None:
    try:
        out = subprocess.run(["sysctl", "-n", "kern.boottime"], capture_output=True, text=True,
                             timeout=5, check=False).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    found = _BOOTTIME.search(out)
    return int(found.group(1)) if found else None


def boot_id() -> str | None:
    """This boot's identity, or None when the system gives none."""
    try:
        return BOOT_ID.read_text().strip() or None
    except OSError:
        pass
    seconds = _mac_boot_seconds()
    return f"boottime-{seconds}" if seconds is not None else None


def parse_btime(stat: str) -> float | None:
    """The boot time in /proc/stat's text, or None."""
    found = _BTIME.search(stat)
    return float(found.group(1)) if found else None


@lru_cache(maxsize=1)
def boot_time() -> float | None:
    """When this machine booted, in seconds since the epoch; read once, as it cannot change."""
    try:
        return parse_btime(PROC_STAT.read_text())
    except OSError:
        pass
    seconds = _mac_boot_seconds()
    return float(seconds) if seconds is not None else None
