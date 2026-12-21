"""The node's waiter for an upgrade to a signed release (design.md, Upgrading the node from away,
M27.20; the row: coordinator/upgrade_release.py).

    mulebox upgrade-fetch <job-id> --version V

Started apart by the worker when a claim's or heartbeat's reply hands it the row
(release_order.py), as `upgrade-queue` starts `upgrade-wait`. It makes the row's bundle folder
under `<staging>/upgrades/` and holds its lock (upgrade_left.py) for as long as it runs, so the
worker never starts a second. While it fetches and checks the release (release_fetch.py, at most
FETCH_FOR_S) it keeps the row with `renew`, holding no slot; then it goes on as `upgrade-wait`
does (upgrade_wait.proceed): its turn, the install, the gateway, the report. Just before the
install it checks again that the version is newer than the one running (forward only). A fetch or
check that fails ends the row failed with why, before it ever takes the node.
"""

from __future__ import annotations

import argparse
import os
import sys
import threading
from pathlib import Path
from typing import Any

from mulebox.client.gateway_upgrade import SLICES_LINK
from mulebox.common import rust_release, safepath
from mulebox.common.errors import MuleboxError
from mulebox.common.status import PREPARE
from mulebox.common.upgrade_release_feature import newer
from mulebox.coordinator.validate import check_job_id
from mulebox.version import get_version
from mulebox.worker import release_fetch, upgrade_left, upgrade_steps
from mulebox.worker.upgrade_wait import Refused, call, open_node, proceed

RENEW_EVERY_S = 30.0
FETCH_FOR_S = 600.0
GATEWAY_UNIT = Path("/etc/systemd/system/mulebox-gateway.service")


def register(sub: argparse._SubParsersAction) -> None:
    fetch = sub.add_parser("upgrade-fetch", help="fetch a signed release and upgrade to it")
    fetch.add_argument("job_id")
    fetch.add_argument("--version", required=True)
    fetch.set_defaults(func=_fetch)


def folder_name(job_id: str) -> str:
    return f"release-{job_id.lower()}"


def kept_programs() -> list[str]:
    """What the node's root upgrader keeps here: the gateway, mulebox-slices, or both."""
    return [name for name, there in (("mulebox-gateway", GATEWAY_UNIT.exists()),
                                     ("mulebox-slices", os.access(SLICES_LINK, os.X_OK)))
            if there]


def _target() -> str | None:
    uname = os.uname()
    return rust_release.target_of(uname.sysname, uname.machine)


def _renewing(link: Any, job_id: str, stop: threading.Event) -> None:
    while not stop.wait(RENEW_EVERY_S):
        try:
            call(link, action="renew", job_id=job_id)
        except Refused:
            return  # cancelled or let go: the fetch ends with the row
        except (MuleboxError, OSError):
            pass  # a passing fault; the lease is longer than one miss


def _fail(link: Any, job_id: str, why: str) -> None:
    try:
        call(link, action="done", job_id=job_id, passed=False, log=f"mulebox: {why}\n")
    except (MuleboxError, OSError) as exc:
        print(f"mulebox: could not report the failed fetch: {exc}", file=sys.stderr)


def fetched(link: Any, job_id: str, version: str, bundle: Path,
            get: release_fetch.Get = release_fetch.download) -> str | None:
    """The release written into `bundle`, the row kept meanwhile; None, or why it failed."""
    book = upgrade_steps.StepLog(bundle)
    book.mark(PREPARE, "start")
    stop = threading.Event()
    keeper = threading.Thread(target=_renewing, args=(link, job_id, stop), daemon=True)
    keeper.start()
    why = None
    try:
        link_bin = Path.home() / ".mulebox" / "bin" / "mulebox-link"
        files = release_fetch.fetch(version, _target(), kept_programs(), link_bin, get)
        release_fetch.write(bundle, files)
    except (MuleboxError, OSError, ValueError, KeyError) as exc:
        code = getattr(exc, "error_code", "upgrade.fetch_failed")
        why = f"[{code}] {exc}"
    finally:
        stop.set()
    book.mark(PREPARE, "end", passed=why is None)
    return why


def _forward(version: str) -> str | None:
    running = get_version()
    if newer(version, running):
        return None
    return (f"[upgrade.not_newer] this node runs mulebox {running}, not older than {version}; "
            "an upgrade goes forward only")


def _fetch(args: argparse.Namespace) -> int:
    job_id = check_job_id(args.job_id)
    version = args.version
    _, link, paths = open_node()
    home = safepath.ensure_dir(paths.staging / "upgrades", paths.roots)
    bundle = safepath.ensure_dir(home / folder_name(job_id), paths.roots)
    try:
        lock = upgrade_left.hold(bundle, job_id)
    except OSError:
        return 0  # another waiter has this row already
    why = _forward(version) or fetched(link, job_id, version, bundle)
    if why:
        print(f"mulebox: {why}", file=sys.stderr)
        _fail(link, job_id, why)
        safepath.remove_tree(bundle, paths.roots)
        lock.close()
        return 1
    return proceed(link, job_id, bundle, paths, lock, lambda: _forward(version))
