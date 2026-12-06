"""A day's fresh start for the queue's finished jobs (coordinator/fresh_day.py)."""

import time

from mulebox.client.queue_view import render_table
from mulebox.common import boot
from mulebox.common.status import snapshot
from mulebox.coordinator import api, fresh_day

from .helpers import queued, request

MIDNIGHT = time.mktime((2026, 12, 6, 0, 0, 0, 0, 0, -1))
NOON = MIDNIGHT + 12 * 3600
LAST_NIGHT = MIDNIGHT - 2 * 3600


def test_a_node_booted_today_shows_only_today():
    assert fresh_day.midnight(NOON) == MIDNIGHT
    assert fresh_day.since(NOON, booted=MIDNIGHT + 8 * 3600) == MIDNIGHT  # switched on this morning
    assert fresh_day.since(NOON, booted=MIDNIGHT + 11 * 3600) == MIDNIGHT  # a second boot keeps the day


def test_a_node_up_since_yesterday_had_no_fresh_start(monkeypatch):
    assert fresh_day.since(NOON, booted=LAST_NIGHT) is None
    monkeypatch.setattr(fresh_day, "BOOT", lambda: None)
    assert fresh_day.since(NOON) is None  # no boot time known: nothing is cut


def _finished(store, staging, at):
    job_id = queued(store, staging, now=at)
    api.handle(store, staging, request("cancel", job_id=job_id), at)
    return job_id


def _queue(store, staging, **body):
    return api.handle(store, staging, request("queue", **body), NOON).body


def test_the_queue_leaves_out_earlier_days_when_asked(store, staging, monkeypatch):
    old = _finished(store, staging, LAST_NIGHT)
    new = _finished(store, staging, MIDNIGHT + 9 * 3600)
    monkeypatch.setattr(fresh_day, "BOOT", lambda: MIDNIGHT + 8 * 3600)
    fresh = _queue(store, staging, fresh_day=True)
    assert [job["job_id"] for job in fresh["jobs"]] == [new]
    assert fresh["fresh_since"] == MIDNIGHT
    every = _queue(store, staging)  # a feedback scrub wants every name
    assert [job["job_id"] for job in every["jobs"]] == [new, old] and "fresh_since" not in every
    monkeypatch.setattr(fresh_day, "BOOT", lambda: LAST_NIGHT - 3600)
    assert len(_queue(store, staging, fresh_day=True)["jobs"]) == 2


def test_views_say_today():
    assert snapshot([], NOON, MIDNIGHT)["fresh_since"] == MIDNIGHT
    assert "fresh_since" not in snapshot([], NOON)
    lines = render_table([], NOON, fresh=True)
    assert "Recent today (0)" in lines and lines[-1] == "  none yet"
    assert "Recent (0)" in render_table([], NOON)


def test_boot_time_from_proc_stat():
    assert boot.parse_btime("cpu  1 2 3\nbtime 1765000000\nprocesses 9\n") == 1765000000.0
    assert boot.parse_btime("cpu  1 2 3\n") is None
    assert boot.boot_time() is None or boot.boot_time() <= time.time()
