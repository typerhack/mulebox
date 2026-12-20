"""Files a job keeps for `mulebox fetch` (docs/design.md, Files back): kept, then handed out.

The worker packs what a job's `keep:` named into one tar.gz and sends it once with
`rpc-upload-files <job> <sha256>`, before the result, while the job is still active; it lands at
`<staging>/files/<job_id>.tar.gz` through Staging.write_verified (checked, then renamed). The
result says what went in (`files`: count, bytes, what was left out), kept on the job's row.
`rpc-download-files <job>` hands the pack to a dev machine. Packs go `files_days` after their
job finished, in the same sweep as logs (retention.py). `rpc-download-resume` names the pack's
sha256, kept beside it (`<job_id>.tar.gz.sha256`, with the pack's size, time and inode) so a
request repeated, at the pack's end say, does not read the whole pack again.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import stat
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Any, BinaryIO

from mulebox.common import keep_files
from mulebox.common.protocol import JobState
from mulebox.common.safepath import ensure_dir, remove_tree
from mulebox.coordinator import store as st
from mulebox.coordinator import transfers
from mulebox.coordinator import validate as v
from mulebox.coordinator.errors import BadRequest, Conflict, NotFound
from mulebox.coordinator.staging import Staging
from mulebox.coordinator.store import ACTIVE_STATES, Store
from mulebox.coordinator.validate import check_job_id

FOLDER = "files"
SUFFIX = ".tar.gz"
MAX_BYTES = 1 << 30  # a pack, compressed; the worker's keep_files_max is on the files' own size
_DIGEST = ".sha256"
_DIGEST_MOST = 256
_ACTIVE = {state.value for state in ACTIVE_STATES}


def asked(body: dict[str, Any]) -> list[str]:
    """The submit's `keep` entries, checked as the client and worker check them."""
    try:
        return list(keep_files.checked(v.strings(body, "keep")))
    except ValueError as exc:
        raise BadRequest(str(exc)) from None


def folder(staging: Staging) -> Path:
    return ensure_dir(staging.root / FOLDER, staging.roots)


def _name(job_id: str) -> str:
    return f"{check_job_id(job_id)}{SUFFIX}"


def receive(store: Store, staging: Staging, job_id: str, sha256: str,
            stream: BinaryIO) -> dict[str, Any]:
    """Take a job's pack from its worker; only while the job runs and asked to keep files."""
    job = store.get_job(job_id)
    if job is None:
        raise NotFound(f"no job {job_id}")
    if job["state"] not in _ACTIVE:
        raise Conflict(f"job {job_id} is {job['state']}; its files come before its result")
    if not job.get("keep_files"):
        raise Conflict(f"job {job_id} keeps no files")
    size = staging.write_verified(folder(staging), _name(job_id), stream, sha256, MAX_BYTES)
    return {"job_id": job_id, "state": job["state"], "bytes": size}


def kept(body: dict[str, Any]) -> dict[str, Any] | None:
    """A result's `files`, in the shape the job's row keeps; None when there is none."""
    said = body.get("files")
    if not isinstance(said, dict):
        return None
    left = [str(name)[:400] for name in said.get("left_out") or [] if isinstance(name, str)]
    return {"count": _count(said, "count"), "bytes": _count(said, "bytes"),
            "left_out": left[:keep_files.MAX_LISTED],
            "left_out_count": max(_count(said, "left_out_count"), len(left)),
            "packed": said.get("packed") is True}


def _count(said: dict[str, Any], name: str) -> int:
    value = said.get(name)
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0


def record(conn: sqlite3.Connection, job: dict[str, Any], body: dict[str, Any]) -> None:
    """What the job kept, from its result, on its row."""
    if job.get("keep_files") and (said := kept(body)) is not None:
        st.update_job(conn, job["job_id"], files=said)


def send(store: Store, staging: Staging, job_id: str, out: BinaryIO) -> int:
    """Write a finished job's pack to `out`; the number of bytes."""
    total = 0
    with _finished_pack(store, staging, job_id) as handle:
        while chunk := handle.read(1 << 20):
            out.write(chunk)
            total += len(chunk)
    return total


def send_from(store: Store, staging: Staging, job_id: str, offset_word: str,
              out: BinaryIO, device: str | None = None) -> int:
    """A download that resumes after a drop (design.md, Transfers): one line with the pack's
    size and sha256, then its bytes from `offset_word` on, counted as they go (transfers.py);
    the number of bytes sent."""
    if not offset_word.isdigit() or len(offset_word) > 12:
        raise BadRequest("the offset must be a whole number")
    offset = int(offset_word)
    with _finished_pack(store, staging, job_id) as handle:
        size = os.fstat(handle.fileno()).st_size
        if offset > size:
            raise BadRequest(f"the offset {offset} is past the pack's {size} bytes")
        sha256 = _pack_sha256(staging, job_id, handle)
        out.write(json.dumps({"size": size, "sha256": sha256}).encode() + b"\n")
        handle.seek(offset)
        total = 0
        counter = transfers.Counter(store, job_id, "download", device, size, offset)
        try:
            while chunk := handle.read(1 << 20):
                out.write(chunk)
                total += len(chunk)
                counter.at(offset + total)
        finally:
            counter.end()
    return total


def _pack_sha256(staging: Staging, job_id: str, handle: BinaryIO) -> str:
    """The sha256 of the open pack, from the file beside it when that names this very pack,
    else hashed and written there (module docstring)."""
    found = os.fstat(handle.fileno())
    stamp = f"{found.st_size} {found.st_mtime_ns} {found.st_ino}"
    side = _name(job_id) + _DIGEST
    with staging.folder(folder(staging)) as dir_fd:
        try:
            fd = os.open(side, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=dir_fd)
            with os.fdopen(fd, "rb") as kept_file:
                said = kept_file.read(_DIGEST_MOST).decode("ascii").split(" ", 1)
            if len(said) == 2 and said[1] == stamp and len(said[0]) == 64:
                return said[0]
        except (OSError, UnicodeDecodeError):
            pass
        handle.seek(0)
        sha256 = hashlib.file_digest(handle, "sha256").hexdigest()
        temp = f".{side}.{os.getpid()}"
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | os.O_CLOEXEC,
                     0o640, dir_fd=dir_fd)
        with os.fdopen(fd, "wb") as kept_file:
            kept_file.write(f"{sha256} {stamp}".encode())
        os.replace(temp, side, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
    return sha256


@contextmanager
def _finished_pack(store: Store, staging: Staging, job_id: str) -> Iterator[BinaryIO]:
    """A finished job's pack open to read; NotFound (job.no_files) when it has none."""
    job = store.get_job(job_id)
    if job is None:
        raise NotFound(f"no job {job_id}")
    if job["state"] != JobState.FINISHED:
        raise Conflict(f"job {job_id} is still {job['state']}; fetch its files once it ended")
    missing = (f"job {job_id} has no kept files: it named none, kept none, or they went after "
               "the coordinator's files_days")
    if not job.get("keep_files"):
        raise NotFound(missing, error_code="job.no_files")
    with ExitStack() as stack:
        try:
            handle = stack.enter_context(staging.open_in(folder(staging), _name(job_id), missing))
        except NotFound:
            raise NotFound(missing, error_code="job.no_files") from None
        yield handle


@contextmanager
def pack(staging: Staging, job_id: str) -> Iterator[tuple[BinaryIO, int]]:
    """A job's pack open to read, and its size, with no symlink followed; NotFound when there
    is none, or it is not a plain file. For the dashboard's download (dashboard/files_api.py)."""
    missing = NotFound(f"job {job_id} has no kept files here", error_code="job.no_files")
    with ExitStack() as stack:
        try:
            handle = stack.enter_context(staging.open_in(folder(staging), _name(job_id), ""))
            found = os.fstat(handle.fileno())
        except (NotFound, OSError):  # gone, a symlink in its place (O_NOFOLLOW), or unreadable
            raise missing from None
        if not stat.S_ISREG(found.st_mode):
            raise missing
        yield handle, found.st_size


def pack_size(staging: Staging, job_id: str) -> int | None:
    """The size of a job's pack, None when it is gone (after files_days) or was never made."""
    try:
        with pack(staging, job_id) as (_, size):
            return size
    except NotFound:
        return None


def row_hint(job: dict[str, Any]) -> dict[str, Any]:
    """`files` for a finished job's row in a list: the counts only, as a row is sent often and
    the names of what was left out can be long. Nothing for a job that kept no file."""
    said = job.get("files") if job.get("keep_files") else None
    if not said or not (said.get("count") or said.get("left_out_count")):
        return {}
    return {"files": {name: said.get(name, 0) for name in ("count", "bytes", "left_out_count")}}


def job_ids(staging: Staging) -> list[str]:
    """The jobs that have a pack here."""
    found = []
    for name in os.listdir(folder(staging)):
        job_id = name[: -len(SUFFIX)] if name.endswith(SUFFIX) else ""
        try:
            found.append(check_job_id(job_id))
        except BadRequest:
            continue
    return sorted(found)


def remove(staging: Staging, job_id: str) -> None:
    remove_tree(folder(staging) / _name(job_id), staging.roots)
    remove_tree(folder(staging) / (_name(job_id) + _DIGEST), staging.roots)


def status_fields(job: dict[str, Any]) -> dict[str, Any]:
    """`keep` and `files` for status and results, once a job keeps files."""
    if not job.get("keep_files"):
        return {}
    return {"keep": list(job["keep_files"]), **({"files": job["files"]} if job.get("files") else {})}
