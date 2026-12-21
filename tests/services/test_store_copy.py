"""The store kept for an upgrade's trial (services/store_copy.py) and a job lost to the way back
(coordinator/went_back.py), on real SQLite stores."""

import sqlite3
from collections import namedtuple

import pytest

from mulebox.common.ids import new_ulid
from mulebox.coordinator import store as st
from mulebox.coordinator import went_back
from mulebox.coordinator.errors import NotFound
from mulebox.coordinator.store import SCHEMA_VERSION, Store
from mulebox.services import store_copy


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "state" / "mulebox.db"
    path.parent.mkdir()
    Store(path).open().close()
    return path


def _mark(path, value):
    conn = sqlite3.connect(path)
    with conn:
        conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('mark', ?)", (value,))
    conn.close()


def _read_mark(path):
    conn = sqlite3.connect(path)
    try:
        return conn.execute("SELECT value FROM meta WHERE key = 'mark'").fetchone()[0]
    finally:
        conn.close()


def test_no_copy_when_the_version_before_reads_the_migrated_store(db):
    stopped = []
    assert not store_copy.save(db, stopped.append, print, floor=SCHEMA_VERSION)
    assert stopped == [] and not store_copy.copy_path(db).exists()


def test_no_store_no_copy(tmp_path):
    assert not store_copy.needed(tmp_path / "none.db")


def test_a_jump_past_the_floor_keeps_the_store_and_a_failed_trial_puts_it_back(db):
    said, stopped = [], []
    _mark(db, "before")
    assert store_copy.save(db, stopped.append, said.append, floor=SCHEMA_VERSION + 1,
                           clock=lambda: 100.0)
    assert stopped == ["coordinator"] and "Kept the store" in said[0]
    _mark(db, "migrated by the new version")  # what the trial wrote
    db.with_name(db.name + "-wal").write_bytes(b"the new version's")
    assert store_copy.restore(db, stopped.append, said.append, clock=lambda: 200.0)
    assert stopped == ["coordinator", "coordinator", "dashboard"]
    assert _read_mark(db) == "before"
    assert not db.with_name(db.name + "-wal").exists()
    assert not store_copy.copy_path(db).exists()


def test_a_trial_that_passed_drops_the_copy(db):
    store_copy.save(db, lambda name: None, print, floor=SCHEMA_VERSION + 1)
    assert store_copy.drop(db) and not store_copy.copy_path(db).exists()
    assert not store_copy.drop(db) and not store_copy.restore(db, lambda n: None, print)


def test_a_copy_left_by_an_earlier_upgrade_is_never_put_back_after_a_small_one(db):
    store_copy.copy_path(db).write_bytes(b"old")
    assert not store_copy.save(db, lambda name: None, print, floor=SCHEMA_VERSION)
    assert not store_copy.copy_path(db).exists()


def test_no_room_for_the_copy_refuses_before_stopping_anything(db, monkeypatch):
    usage = namedtuple("usage", "total used free")
    monkeypatch.setattr(store_copy.shutil, "disk_usage", lambda p: usage(1, 1, 10))
    stopped = []
    with pytest.raises(store_copy.StoreCopyError, match="free some space"):
        store_copy.save(db, stopped.append, print, floor=SCHEMA_VERSION + 1)
    assert stopped == []


def test_a_job_sent_during_the_trial_is_said_lost_to_the_way_back(db):
    store_copy.save(db, lambda n: None, print, floor=SCHEMA_VERSION + 1, clock=lambda: 1000.0)
    store_copy.restore(db, lambda n: None, print, clock=lambda: 2000.0)
    during, after = f"job-{new_ulid(1_500_000)}", f"job-{new_ulid(3_000_000)}"
    opened = Store(db).open()
    try:
        with opened.read() as conn:
            assert went_back.lost_in_trial(conn, during)
            assert not went_back.lost_in_trial(conn, after)
            with pytest.raises(NotFound, match="went back to the version before"):
                st.require_job(conn, during)
            with pytest.raises(NotFound) as plain:
                st.require_job(conn, after)
            assert str(plain.value) == f"no job {after}"
    finally:
        opened.close()
