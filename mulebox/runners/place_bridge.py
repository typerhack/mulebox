"""The node's side of an isolated runner's job-started hook (place_hook.py).

The container writes the job's GitHub values to `io/request.json` and its event to
`io/event.json`, then waits for `io/answer.json`. The node reads them once, before any step
of the job has run, never through a symlink and only up to a size, keeps only GitHub's own
names, runs the guard (guard.py) on them, and on a pass reserves the build slot as a host
runner's hook does (hooks.started), under the place's own name, so the reservation file,
supervision and the dashboard find it in the place's folder. Beside the slot wait, the node
fetches the job's commit into its copy of the repository (mirror_use.py, M23.14), and the
answer waits for that fetch, up to its limit, with one line on how it went.
"""

from __future__ import annotations

import io as _io
import json
import re
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mulebox.common import run_keys, safefile
from mulebox.common.errors import MuleboxError
from mulebox.common.gate_files import ADMITTED
from mulebox.common.log import get_logger
from mulebox.runners import guard, hooks, layout, mirror_use, place_container, place_gate
from mulebox.runners.place_hook import ANSWER, COPY_OFF, EVENT, REQUEST
from mulebox.worker.link import CoordinatorLink
from mulebox.worker.paths import NodePaths

LOG = get_logger("runners.place")
MAX_REQUEST_BYTES = 256 * 1024
_NAME = re.compile(r"(GITHUB_[A-Z0-9_]{1,60}|RUNNER_NAME)")


def read_request(io_dir: Path) -> dict[str, str] | None:
    """The request, or None while there is none (or it is not one JSON object of strings)."""
    try:  # nor a FIFO the job put there: a read that blocked would hold the worker's stop
        data = safefile.read_regular(io_dir / REQUEST, MAX_REQUEST_BYTES)
    except OSError:
        return None
    if len(data) > MAX_REQUEST_BYTES:
        return {}
    try:
        raw = json.loads(data)
    except ValueError:
        return {}
    if not isinstance(raw, dict):
        return {}
    return {k: v for k, v in raw.items()
            if isinstance(k, str) and _NAME.fullmatch(k) and isinstance(v, str)}


def answer(paths: NodePaths, io_dir: Path, ok: bool, message: str,
           cancelled: bool = False, questions: bool = False, copy_off: bool = False) -> None:
    """Write the answer the container waits for (0o644: its user is not the node's).
    `questions`: the node answers this job's `mulebox passed` (place_gate.py). `copy_off`: the
    job turns the node's copy of its repository off (mirror_use.py, place_hook.py)."""
    body = ({"ok": ok, "message": message} | ({"cancelled": True} if cancelled and not ok else {})
            | ({ADMITTED: True} if questions and ok else {})
            | ({COPY_OFF: True} if copy_off and ok else {}))
    layout.write_file(paths, io_dir / ANSWER, json.dumps(body), 0o644)


def job_env(request: dict[str, str], io_dir: Path, place: str) -> dict[str, str]:
    """The job's values as the guard and the slot see them: the event read from the node's
    copy, the place's name, not the one-job runner's, as the runner, and a reservation key of
    this one job's own, from the one-job runner's name (hooks.KEY_ENV)."""
    key = run_keys.job_key(*(request.get(k, "") for k in (
        "GITHUB_REPOSITORY", "GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT", "GITHUB_JOB", "RUNNER_NAME")))
    return {**request, "GITHUB_EVENT_PATH": str(io_dir / EVENT), "RUNNER_NAME": place,
            hooks.KEY_ENV: key}


def handle(request: dict[str, str], *, folder: Path, io_dir: Path, worker: str,
           link: CoordinatorLink, paths: NodePaths,
           reserve: Callable[..., int] = hooks.started,
           warm: Callable[[], Callable[[], str]] | None = None) -> tuple[bool, str, bool]:
    """Decide on one job: the guard, then the slot, and `warm` (the node's fetch of the job's
    commit) begun once the guard let it in and waited for once the slot is granted. Returns
    (allowed, message for the job, whether GitHub cancelled it while it waited, so its
    runner process is let end)."""
    meta: Any = guard.runner_meta(folder)
    env = job_env(request, io_dir, folder.name)
    reason = guard.refusal(env, meta) if request else "a job whose request cannot be read"
    if reason:
        return False, (f"mulebox: this runner refuses {reason}: it runs only its own "
                       "repository's jobs, started by the accounts it was registered for"), False
    waiter = warm() if warm is not None else None
    out = _io.StringIO()
    code = reserve(env, worker, link, paths, out=out)
    lines = [line for line in out.getvalue().splitlines() if line.strip()]
    message = lines[-1] if lines else ""
    if code == 0 and waiter is not None:  # the copy's line first, the slot's last
        message = "\n".join(line for line in (waiter(), message) if line)
    return code == 0, message, code == layout.CANCELLED_EXIT


def decide(place: Any, request: dict[str, str], io_dir: Path, gone: threading.Event) -> None:
    """A place's decision on its round's job, in a thread of its own (place.py): the guard and
    the slot, given up when the container ends first (`gone`), then the answer; for a job let
    in as `mulebox-gate`, its questions until the round ends (place_gate.py, M34.4)."""
    def sleep(seconds: float) -> None:
        if gone.wait(seconds):
            raise place_container.PlaceError("its container ended before it got a slot")

    def reserve(env: Any, worker: str, link: Any, paths: Any, *, out: Any) -> int:
        return hooks.started(env, worker, link, paths, sleep=sleep, out=out)

    copy = {"usable": True}  # whether the job may use the node's copy (mirror_use.py)

    def warm() -> Callable[[], str]:
        try:
            wait = mirror_use.start(place.paths, guard.runner_meta(place.folder) or {},
                                    place.mirror_gen, request, place.gh)
        except Exception as exc:  # noqa: BLE001 - the copy never fails a job
            why = str(exc)
            wait = lambda gone: (mirror_use.note_failed(place.name, why), False)  # noqa: E731

        def waited() -> str:
            line, copy["usable"] = wait(gone)
            return line
        return waited

    try:
        ok, message, cancelled = handle(request, folder=place.folder, io_dir=io_dir,
                                        worker=place.worker, link=place.link,
                                        paths=place.paths, reserve=reserve, warm=warm)
    except Exception as exc:  # noqa: BLE001 - the job must get an answer, a refusal
        ok, cancelled = False, False
        message = f"mulebox: the node could not decide on this job: {exc}"
    if place.handed_over:
        return  # the next worker decides on it again, with the same reservation key
    if gone.is_set():
        ok = False  # its container is gone: nothing may be allowed after it
    asks = ok and place.unanswered is not None and place_gate.asks(request)
    place.unanswered = None  # before the answer: the job's steps can run once it is there
    try:
        answer(place.paths, io_dir, ok, message, cancelled, asks,
               copy_off=place.mirror_gen is not None and not copy["usable"])
    except (MuleboxError, OSError) as exc:
        LOG.warning("isolated runner %s: could not answer its job: %s", place.name, exc)
        return
    if asks:
        place_gate.serve(io_dir, meta=guard.runner_meta(place.folder) or {}, place=place.name,
                         link=place.link, paths=place.paths, wait=gone.wait,
                         reservation=job_env(request, io_dir, place.name)[hooks.KEY_ENV],
                         ended=lambda: gone.is_set() or place.handed_over)
