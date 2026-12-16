"""`mulebox stats`: local days, the request body and the printed table."""

import argparse
import time

from mulebox.client import stats_commands as sc


def test_days_start_at_local_midnight_today_last():
    now = time.mktime((2026, 3, 30, 15, 0, 0, 0, 0, -1))
    days = sc.day_starts(3, now)
    assert [time.localtime(day)[:6] for day in days] == [
        (2026, 3, 28, 0, 0, 0), (2026, 3, 29, 0, 0, 0), (2026, 3, 30, 0, 0, 0)]


def test_body_maps_names_to_the_coordinators():
    args = argparse.Namespace(project=None, source="github", machine="build-1", kind="ci",
                              by="machine", days=2)
    found = sc.body(args, time.time())
    assert {k: found[k] for k in ("client", "worker", "kind", "by")} == {
        "client": "github", "worker": "build-1", "kind": "runner", "by": ["worker"]}
    assert len(found["day_starts"]) == 2


def test_render():
    row = {"seconds": 3720, "runs": 3, "running": 1, "unknown": 0}
    found = {"first_started_at": 0, "total": row, "days": [{"from": 0, **row}],
             "by": {"client": [{"key": "github", **row}, {"key": "alice@dev machine", **row}]}}
    lines = sc.render(found, "source")
    assert "1h 02m  3 runs  1 running" in lines[1]
    assert any(line.strip().startswith("GitHub") for line in lines)
    assert sc.render({"first_started_at": None, "filters": {"project": "x"}}, "project") == [
        "No job has run yet that fits these filters."]


def test_a_kind_filter_reaches_the_body():
    from mulebox.client.remote import request
    assert request(sc.MessageType.STATS, kind="runner").body == {"kind": "runner"}


def test_time_saved_is_said_apart_and_the_estimate_named():
    from mulebox.client.stats_commands import saved_lines
    saved = {"ci": {"asked": 4, "yes": 3, "seconds": 720.0, "no_length": 1, "by": []},
             "related": {"runs": 2, "seconds": 80.0, "estimate_s": 480.0, "no_estimate": 0, "by": []},
             "since": 1.0}
    text = "\n".join(saved_lines(saved))
    assert "apart from job minutes" in text and "3 of 4 asked" in text
    assert "an estimate" in text and "never a pass" in text
    none = {"ci": {"asked": 0}, "related": {"runs": 0}, "since": None}
    assert saved_lines(none) == [] and saved_lines(None) == []
