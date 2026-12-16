"""A job's commit fetched into the node's copy of its repository before its checkout
(mirror.py, mirror_mount.py; design.md, A checkout that fetches only what changed).

Once the guard has let a job in, the node fetches the job's commit into the copy its container
mounts, beside the slot wait (`start`). After the slot is granted the answer waits for that
fetch at most AFTER_SLOT_S more; then the fetch is stopped (git and its helpers killed, a
token not yet asked for never asked), so the job's own checkout and the node's never share the
line and a short job's time limit is not spent waiting. Whatever happens, the hook prints one
line saying how it went. A copy whose fetch failed or was stopped stays on: it is as it was,
and git takes from it only objects it really has. A copy known broken (it holds a commit without
all under it, or was renewed after the container started) is turned off for the job
(`GIT_ALTERNATE_OBJECT_DIRECTORIES` pointed at an empty folder, place_hook), retired, and made
again: a copy never makes a checkout fail.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Mapping
from typing import Any

from mulebox.common.log import get_logger
from mulebox.runners import mirror
from mulebox.runners.github import GhRun, GitHubError
from mulebox.runners.mirror import BrokenCopy
from mulebox.runners.mirror_git import MirrorError
from mulebox.worker.paths import NodePaths

LOG = get_logger("runners.mirror")
AFTER_SLOT_S = 45.0  # how long a job with its slot waits for the node's fetch, at most
GRACE_S = 5.0  # for a stopped git to end
Waiter = Callable[[threading.Event], "tuple[str, bool]"]  # (the hook's line, copy usable)


def token(meta: Mapping[str, Any], gh: GhRun) -> str | None:
    """The node's `gh` token for a private repository; None for a public one."""
    if meta.get("public") is True:
        return None
    try:
        proc = gh(["gh", "auth", "token"])
    except GitHubError as exc:
        raise MirrorError(f"the node's gh gave no token: {exc}") from None
    found = (proc.stdout or "").strip()
    if proc.returncode != 0 or not found or any(c.isspace() for c in found):
        raise MirrorError("the node's gh gave no token (`gh auth login` on the node)")
    return found


def start(paths: NodePaths, meta: Mapping[str, Any], gen: str | None,
          request: Mapping[str, str], gh: GhRun, *, limit_s: float = mirror.FETCH_LIMIT_S,
          after_slot_s: float = AFTER_SLOT_S,
          fetch: Callable[..., bool] = mirror.fetch_commit) -> Waiter:
    """Begin fetching the job's commit into the copy its container mounts (`gen`); the waiter,
    called once the slot is granted, gives the hook's line and whether the copy may be used.
    The repository is the runner's own (`meta`, read on the node), never the request's."""
    repo = str(meta.get("repo") or "")
    if gen is None:
        return _said(f"mulebox: the node has no copy of {repo} yet; checkout downloads it all, "
                     "as before", True)
    if mirror.generation(paths, mirror.path(paths, repo)) != gen:
        return _said(note_failed(repo, "it was renewed after this job's container started"),
                     False)
    done: dict[str, str] = {}
    cancel = threading.Event()
    began = time.monotonic()

    def work() -> None:
        try:
            got = fetch(paths, repo, request.get("GITHUB_SHA", ""),
                        token=lambda: token(meta, gh), limit_s=limit_s, cancel=cancel, gen=gen)
            done["ok"] = (f"mulebox: the node fetched this commit into its copy of {repo} in "
                          f"{time.monotonic() - began:.0f} s" if got else
                          f"mulebox: the node's copy of {repo} holds this commit")
            done["ok"] += "; checkout downloads nothing more"
        except BrokenCopy as exc:
            done["note"] = done["broken"] = note_failed(repo, f"{exc}; it is made again")
            threading.Thread(target=_renew, args=(paths, repo), daemon=True).start()
        except (MirrorError, OSError) as exc:
            done["note"] = note_failed(repo, str(exc))
        except Exception as exc:  # noqa: BLE001 - a fetch must never fail a job
            LOG.warning("copy of %s: %s", repo, exc)
            done["note"] = note_failed(repo, "an error on the node")

    thread = threading.Thread(target=work, name=f"mirror-{repo}", daemon=True)
    thread.start()

    def wait(gone: threading.Event) -> tuple[str, bool]:
        end = min(began + limit_s + GRACE_S, time.monotonic() + after_slot_s)
        while thread.is_alive() and time.monotonic() < end and not gone.is_set():
            thread.join(timeout=0.25)
        if thread.is_alive():
            cancel.set()  # git killed, so checkout has the line to itself
            thread.join(timeout=GRACE_S)
            return note_failed(repo, f"its fetch did not end within {after_slot_s:.0f} s of "
                                     "the slot, and was stopped"), True
        if "ok" in done:
            return done["ok"], True
        # only a copy known broken is turned off: one whose fetch failed is as it was, and git
        # takes from it only objects it really has
        return (done.get("note") or note_failed(repo, "its fetch ended without a word"),
                "broken" not in done)

    return wait


def _renew(paths: NodePaths, repo: str) -> None:
    try:
        mirror.retire(paths, repo)
    except Exception as exc:  # noqa: BLE001 - logged; the next broken check tries again
        LOG.warning("could not retire the broken copy of %s: %s", repo, exc)


def note_failed(repo: str, why: str) -> str:
    return (f"mulebox: the node's copy of {repo} is not used for this job ({why}); "
            "checkout downloads as before")


def _said(text: str, usable: bool) -> Waiter:
    return lambda gone: (text, usable)
