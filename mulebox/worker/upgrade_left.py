"""An upgrade whose waiter stopped before it could report (M32.6).

The waiter holds a lock on its bundle's `waiter.lock` for as long as it runs, and passes it to the
installer and the programs it starts, so the lock is free only once all of them have ended
(the kernel lets go of it however a process ends). It names its row in `waiter.json`, marks its
turn in `turn`, and keeps the trial's verdict in `result.json` (synced) as soon as it is known.
Once a minute the worker takes the lock of each bundle and, holding it, settles what is left:
- before its turn: the bundle goes (the row's lease ends the row);
- a step still open that started less than OPEN_STEP_S ago: not yet (the gateway's upgrader runs
  under sudo, which closes the lock it was handed, for at most RUN_TIMEOUT_S);
- else the new version's `upgrade-report` says the result kept, or failed for an install with
  none, and the bundle goes once the coordinator has it. A report the coordinator refuses (the
  row has already ended) is marked and the bundle kept for a person to read.
A bundle with no `waiter.json` (a waiter before 1.100.0) is left as it is.
"""

from __future__ import annotations

import fcntl
import json
import os
import subprocess
import threading
import time
from pathlib import Path
from typing import IO, Any

from mulebox.common import safepath
from mulebox.common.config import DEFAULT_REMOTE_BIN
from mulebox.common.gateway_paths import RUN_TIMEOUT_S
from mulebox.worker import upgrade_steps
from mulebox.common.log import get_logger

LOCK, WHO, RESULT, REFUSED, TURN = ("waiter.lock", "waiter.json", "result.json",
                                    "report.refused", "turn")
REFUSED_EXIT = 3  # upgrade-report: the coordinator said no (the row has ended)
LOOK_EVERY_S = 60.0
OPEN_STEP_S = RUN_TIMEOUT_S + 60.0
LOG = get_logger("worker.upgrades")


def hold(bundle: Path, job_id: str) -> IO[str]:
    """Taken by the waiter as it starts; kept open (and so held) until it ends."""
    lock = (bundle / LOCK).open("w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    _write(bundle / WHO, {"job_id": job_id})
    return lock


def took_turn(bundle: Path) -> None:
    (bundle / TURN).touch()


def keep_result(bundle: Path, passed: bool) -> None:
    _write(bundle / RESULT, {"passed": passed})


def refused(bundle: Path) -> None:
    (bundle / REFUSED).touch()


def _write(path: Path, body: dict[str, Any]) -> None:
    temp = path.with_suffix(".new")
    with temp.open("w", encoding="utf-8") as out:
        json.dump(body, out)
        out.flush()
        os.fsync(out.fileno())
    os.replace(temp, path)


def _read(path: Path) -> dict[str, Any] | None:
    try:
        body = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return body if isinstance(body, dict) else None


def _take(bundle: Path) -> IO[str] | None:
    """The bundle's lock, if no waiter, none of its programs, and no other reporter hold it."""
    try:
        lock = (bundle / LOCK).open("a")
    except OSError:  # gone meanwhile
        return None
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        lock.close()
        return None
    return lock


def report(program: str, job_id: str, bundle: Path, passed: bool) -> int:
    """The installed program's `upgrade-report` (it says the steps again, then `done`); a report
    refused is marked, and the bundle stays for a person to read."""
    code = subprocess.run([program, "upgrade-report", job_id, "--log", str(bundle / "install.log"),
                           "--passed" if passed else "--failed"], check=False).returncode
    if code == REFUSED_EXIT:
        refused(bundle)
    return code


def _young_step(bundle: Path, now: float) -> bool:
    rows = upgrade_steps.StepLog(bundle).rows()
    return any(r["finished_at"] is None and now - r["started_at"] < OPEN_STEP_S for r in rows)


def settle(bundle: Path, program: str, roots: Any, now: float) -> str:
    """What was done with one bundle, decided and done while holding its lock (see above)."""
    lock = _take(bundle)
    if lock is None:
        return "busy"
    try:
        who = _read(bundle / WHO)
        if who is None or not isinstance(who.get("job_id"), str) or (bundle / REFUSED).exists():
            return "left alone"
        if not (bundle / TURN).exists():
            safepath.remove_tree(bundle, roots)
            return "removed before its turn"
        if _young_step(bundle, now):
            return "a step still runs"
        result = _read(bundle / RESULT)
        LOG.info("upgrade %s: its waiter stopped; reporting what it left", who["job_id"])
        code = report(program, who["job_id"], bundle, bool(result and result.get("passed")))
        if code == 0:
            safepath.remove_tree(bundle, roots)
            return "reported"
        return "refused" if code == REFUSED_EXIT else "not reported"
    finally:
        lock.close()


def installed_program() -> str:
    """The node's own mulebox, the one that reports (it may be newer than this process)."""
    return str(Path(DEFAULT_REMOTE_BIN.replace("~", str(Path.home()), 1)))


class Watcher:
    """The worker's look, once a minute and beside its loop, for upgrades left to report."""

    def __init__(self, upgrades: Path, roots: Any, program: str) -> None:
        self.upgrades, self.roots, self.program = upgrades, roots, program
        self.next_at, self.thread = 0.0, None

    def tick(self, now: float) -> None:
        busy = self.thread is not None and self.thread.is_alive()
        if now < self.next_at or busy:
            return
        self.next_at = now + LOOK_EVERY_S
        self.thread = threading.Thread(target=self.look, daemon=True, name="mulebox-upgrades")
        self.thread.start()

    def look(self) -> None:
        upgrades = sorted(self.upgrades.glob("upgrade-*")) if self.upgrades.is_dir() else []
        for bundle in upgrades:
            try:
                settle(bundle, self.program, self.roots, time.time())
            except (OSError, ValueError) as exc:  # one bundle never stops the others
                LOG.warning("upgrade bundle %s: %s", bundle.name, exc)
