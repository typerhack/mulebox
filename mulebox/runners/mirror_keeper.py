"""The worker makes the node's copy of each isolated runner's repository (mirror.py), in the
background and on the node's time: within seconds of `mulebox runner add --isolated`, for a
runner made before copies existed once the worker runs this version, and again after a reset
(`mulebox runner mirror reset`). Until a copy is whole, jobs check out as before.

One full download per repository, one at a time per repository, in a thread of its own so the
worker's loop never waits for it. A failed one is tried again later, after 10 minutes, then an
hour, then every 6 hours. Retired copies no container uses any more are removed here too.
A private repository is fetched with the node's `gh` token (mirror_use.token); every isolated
runner's repository has the node's `gh` as its admin, as only an admin makes one-job runners.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from mulebox.common.errors import MuleboxError
from mulebox.common.log import get_logger
from mulebox.runners import guard, layout, mirror, mirror_mount, mirror_use
from mulebox.runners.github import GhRun, run_gh
from mulebox.worker.docker import Docker
from mulebox.worker.paths import NodePaths

LOG = get_logger("runners.mirror")
RETRY_S = (600.0, 3600.0, 6 * 3600.0)
SWEEP_S = 300.0


class MirrorKeeper:
    def __init__(self, paths: NodePaths, *, gh: GhRun = run_gh, docker: Docker | None = None,
                 make: Callable[..., str] = mirror.make,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.paths, self.gh, self.make, self.clock = paths, gh, make, clock
        self.docker = docker or Docker()
        self.making: dict[str, threading.Thread] = {}
        self.failures: dict[str, tuple[int, float]] = {}  # repo: (count, next try)
        self.swept_at: float | None = None

    def sync(self, folders: Iterable[Path]) -> None:
        """Start a make for each repository of these place folders that has no copy."""
        wanted: dict[str, dict[str, Any]] = {}
        for folder in folders:
            meta = guard.runner_meta(folder) or {}
            if meta.get("isolated") is True and isinstance(meta.get("repo"), str):
                wanted.setdefault(meta["repo"], meta)
        now = self.clock()
        for repo, meta in wanted.items():
            thread = self.making.get(repo)
            if thread is not None and thread.is_alive():
                continue
            if now < self.failures.get(repo, (0, 0.0))[1]:
                continue
            try:
                if mirror.generation(self.paths, mirror.path(self.paths, repo)) is not None:
                    continue
            except MuleboxError:
                continue  # not a repository name a copy can have
            self.making[repo] = threading.Thread(target=self._make, args=(repo, meta),
                                                 name=f"mirror-{repo}", daemon=True)
            self.making[repo].start()
        if self.swept_at is None or now - self.swept_at >= SWEEP_S:
            self.swept_at = now
            try:
                mirror_mount.sweep(self.docker, self.paths)
            except (MuleboxError, OSError) as exc:
                LOG.warning("could not remove old checkout copies: %s", exc)

    def _make(self, repo: str, meta: dict[str, Any]) -> None:
        began = self.clock()
        LOG.info("making the node's copy of %s for its checkouts (one full download)", repo)
        try:
            made = self.make(self.paths, repo, token=lambda: mirror_use.token(meta, self.gh),
                             wanted=lambda: wanted(self.paths, repo))
        except Exception as exc:  # noqa: BLE001 - tried again later; jobs check out as before
            count = self.failures.get(repo, (0, 0.0))[0]
            wait = RETRY_S[min(count, len(RETRY_S) - 1)]
            self.failures[repo] = (count + 1, self.clock() + wait)
            LOG.warning("copy of %s not made (%s); trying again in %d min", repo, exc,
                        wait // 60)
            return
        self.failures.pop(repo, None)
        if made is None:
            LOG.info("copy of %s made but not kept: its last runner was removed", repo)
            return
        LOG.info("copy of %s made in %.0f s", repo, self.clock() - began)

    def busy(self) -> list[str]:
        return [repo for repo, thread in self.making.items() if thread.is_alive()]


def wanted(paths: NodePaths, repo: str) -> bool:
    """Whether an isolated runner of the repository, not being removed, is still on the node:
    asked again just before a new copy is put in place (mirror.make)."""
    for folder in layout.runner_folders(paths):
        meta = layout.read_meta(folder)
        if meta.get("isolated") is True and meta.get("repo") == repo and not meta.get("removing"):
            return True
    return False
