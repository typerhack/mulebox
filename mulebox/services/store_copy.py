"""The coordinator's store kept for an upgrade's trial, when the version before could not read it
once the new one has migrated it (design.md, Upgrading the node from away, Always a way back).

    mulebox service store-copy save [--config FILE]      before the services restart on a new venv
    mulebox service store-copy restore [--config FILE]   when the trial failed, before going back
    mulebox service store-copy drop [--config FILE]      once the trial passed

install.sh runs all three, always with the new version's mulebox, so the version before needs to
know nothing of them. `save` copies only when the new version's floor (migrate.READABLE_FROM) is
above the store's schema now, as the version before then refuses the migrated store; otherwise
the version before opens it as it is (M23.13) and nothing is copied, as before. The copy is made
with the coordinator stopped, by SQLite's backup, beside the store, after checking the disk has
room for it. `restore` puts it back with the coordinator and dashboard stopped, noting in it when
it was copied and put back, so a job sent in between is said to be lost to the way back
(went_back.py) rather than never sent.
"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import time
from collections.abc import Callable
from pathlib import Path

from mulebox.common.errors import MuleboxError
from mulebox.coordinator import migrate

COPY_NAME = "store-before-upgrade.db"
COPIED_KEY = "copied_for_trial"  # in the copy's meta: when it was made, in seconds
WENT_BACK_KEY = "went_back"  # in the restored store's meta: {"copied_at", "restored_at"}
ROOM_FACTOR = 2  # free disk asked for, as a multiple of the store's size (copy, then its WAL)
STOPPED = ("coordinator", "dashboard")

Say = Callable[[str], None]


class StoreCopyError(MuleboxError):
    error_code = "upgrade.store_copy"


def copy_path(db: Path) -> Path:
    return db.with_name(COPY_NAME)


def schema_of(db: Path) -> int | None:
    """The store's schema version, read only; None when there is no store yet."""
    if not db.is_file():
        return None
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        return migrate.current_version(conn)
    finally:
        conn.close()


def needed(db: Path, floor: int = migrate.READABLE_FROM) -> bool:
    """Whether the version running now could not read the store once this one migrates it."""
    found = schema_of(db)
    return found is not None and floor > found


def _sync_folder(folder: Path) -> None:
    fd = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write_meta(path: Path, key: str, value: str) -> None:
    conn = sqlite3.connect(path)
    try:
        with conn:
            conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (key, value))
        conn.execute("PRAGMA journal_mode = DELETE")  # one file, no WAL beside it
    finally:
        conn.close()


def save(db: Path, stop: Callable[[str], None], say: Say, *,
         floor: int = migrate.READABLE_FROM, clock: Callable[[], float] = time.time) -> bool:
    """Copy the store when `needed`; True when it did. Stops the coordinator first (halt: it still starts at boot)."""
    if not needed(db, floor):
        copy_path(db).unlink(missing_ok=True)  # one left by an earlier upgrade is no way back now
        return False
    size = sum(p.stat().st_size for p in (db, db.with_name(db.name + "-wal")) if p.exists())
    free = shutil.disk_usage(db.parent).free
    if free < size * ROOM_FACTOR:
        raise StoreCopyError(
            f"the store ({size // 2**20} MB) must be kept for the trial, as the version before "
            f"cannot read it once migrated, and its disk has {free // 2**20} MB free; free some "
            "space (mulebox project clean) and upgrade again")
    stop("coordinator")
    tmp = db.with_name(COPY_NAME + ".tmp")
    tmp.unlink(missing_ok=True)
    source = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    target = sqlite3.connect(tmp)
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()
    _write_meta(tmp, COPIED_KEY, str(clock()))
    with open(tmp, "rb") as f:
        os.fsync(f.fileno())
    os.replace(tmp, copy_path(db))
    _sync_folder(db.parent)
    say(f"Kept the store for the trial ({size // 2**20} MB, schema {schema_of(db)}), as the "
        f"version before cannot read schema {floor} and later.")
    return True


def restore(db: Path, stop: Callable[[str], None], say: Say, *,
            clock: Callable[[], float] = time.time) -> bool:
    """Put the kept store back; True when there was one. Stops the coordinator and dashboard."""
    copy = copy_path(db)
    if not copy.is_file():
        return False
    for name in STOPPED:
        stop(name)
    conn = sqlite3.connect(copy)
    try:
        row = conn.execute("SELECT value FROM meta WHERE key = ?", (COPIED_KEY,)).fetchone()
    finally:
        conn.close()
    copied_at = float(row[0]) if row else None
    _write_meta(copy, WENT_BACK_KEY,
                json.dumps({"copied_at": copied_at, "restored_at": clock()}))
    with open(copy, "rb") as f:
        os.fsync(f.fileno())
    for extra in ("-wal", "-shm"):  # the migrated store's, never to be read with the copy
        db.with_name(db.name + extra).unlink(missing_ok=True)
    os.replace(copy, db)
    _sync_folder(db.parent)
    say("Put back the store kept for the trial; jobs sent during the trial are not in it.")
    return True


def drop(db: Path) -> bool:
    """Remove the kept store once the trial passed; True when there was one."""
    copy = copy_path(db)
    if not copy.is_file():
        return False
    copy.unlink()
    _sync_folder(db.parent)
    return True
