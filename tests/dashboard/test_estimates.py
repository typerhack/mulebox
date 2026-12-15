from mulebox.common.status import estimate_mark, fingerprint
from mulebox.coordinator import start_estimate

from .conftest import NOW
from .test_data import queued


def test_a_waiting_row_carries_its_start_as_times(monkeypatch, data, store, staging):
    job_id = queued(store, staging)
    body = {"start_s": 600, "end_s": 900, "unknown_ahead": ["job-x"],
            "choices": [{"kind": "boost", "start_s": 60}, {"kind": "github"}],
            "likely_cancelled": True}
    monkeypatch.setattr(start_estimate, "for_line", lambda conn, order, now, slots: {job_id: body})
    row = next(r for r in data.queue_jobs(NOW) if r["job_id"] == job_id)
    assert row["estimate"] == {"start_at": NOW + 600, "end_at": NOW + 900, "unknown_ahead": ["job-x"],
                               "choices": [{"kind": "boost", "start_at": NOW + 60}, {"kind": "github"}],
                               "likely_cancelled": True, "limit_min": None, "sent_at": row["created_at"]}


def test_a_row_without_an_estimate_has_none(monkeypatch, data, store, staging):
    job_id = queued(store, staging)
    monkeypatch.setattr(start_estimate, "for_line", lambda conn, order, now, slots: {})
    assert "estimate" not in next(r for r in data.queue_jobs(NOW) if r["job_id"] == job_id)


def test_an_estimate_redraws_by_the_minute_only():
    row = {"job_id": "a", "estimate": {"start_at": 600.0, "end_at": 900.0}}
    assert estimate_mark(row) == estimate_mark({**row, "estimate": {"start_at": 610.0, "end_at": 905.0}})
    assert fingerprint([row]) != fingerprint([{**row, "estimate": {"start_at": 700.0, "end_at": 900.0}}])
    assert estimate_mark({"job_id": "b"}) is None


def test_a_row_likely_cancelled_says_when_it_was_sent_and_its_limit(monkeypatch, data, store, staging):
    from mulebox.coordinator import run_limits

    job_id = queued(store, staging)
    monkeypatch.setattr(start_estimate, "for_line",
                        lambda conn, order, now, slots: {job_id: {"start_s": 60, "likely_cancelled": True}})
    monkeypatch.setattr(run_limits, "attach", lambda conn, row: {**row, run_limits.KEY: 30})
    row = next(r for r in data.queue_jobs(NOW) if r["job_id"] == job_id)
    assert row["estimate"]["limit_min"] == 30
    assert row["estimate"]["sent_at"] == row["created_at"]
