"""`mulebox history`: its kinds and periods (client/history_commands.py, M33.14)."""

import argparse
import json
import time

from mulebox.client import history_commands as hc


def args(**more):
    base = {"all": True, "project": None, "job": None, "result": None, "search": None,
            "source": None, "machine": None, "kind": None, "period": None, "limit": 20,
            "before": None}
    return argparse.Namespace(**{**base, **more})


def test_a_kind_sends_the_older_filter_beside_the_new_one():
    assert hc.body(args(kind="ci")) == {"kind": "runner", "limit": 20}
    assert hc.body(args(kind="gate")) == {"kind": "job", "run_kind": "gate", "limit": 20}
    assert hc.body(args(kind="upgrade")) == {"run_kind": "upgrade", "limit": 20}


def test_a_period_is_local_midnights():
    now = time.mktime((2026, 3, 1, 15, 30, 0, 0, 0, -1))
    asked = hc.body(args(period="yesterday"), now)
    assert asked["to"] == time.mktime((2026, 3, 1, 0, 0, 0, 0, 0, -1))
    assert asked["from"] == time.mktime((2026, 2, 28, 0, 0, 0, 0, 0, -1))
    week = hc.body(args(period="7d"), now)
    assert week["to"] == time.mktime((2026, 3, 2, 0, 0, 0, 0, 0, -1))
    assert week["from"] == time.mktime((2026, 2, 23, 0, 0, 0, 0, 0, -1))


def test_the_count_and_the_kind_are_said():
    counts = {"total": 38, "passed": 31, "failed": 4, "cancelled": 0, "other": 3}
    assert hc.count_line(counts, "today") == "38 jobs today: 31 passed, 4 failed, 3 other"
    assert hc.count_line({"total": 0}, "7d") == "0 jobs in the last 7 days"
    row = {"job_id": "job-1", "finished_at": 0, "shown_state": "passed", "exit_code": 0,
           "duration_s": 12, "project": "example-app", "job": "check", "run_kind": "gate"}
    assert "full gate" in hc.line(row)


ROW = {"job_id": "job-1", "finished_at": 0, "shown_state": "passed", "exit_code": 0,
       "duration_s": 12, "project": "example-app", "job": "check"}


def run(monkeypatch, capsys, reply, **more):
    class Link:
        def call(self, message):
            return type("Reply", (), {"body": reply})()

    monkeypatch.setattr(hc, "connect", Link)
    code = hc._history(args(json=False, **more))
    return code, capsys.readouterr()


def test_an_older_node_s_rows_are_never_shown_as_filtered(monkeypatch, capsys):
    """A node before `run_kind` and periods leaves them out unread: say so, show no rows."""
    older = {"jobs": [ROW], "next_before": None}
    code, said = run(monkeypatch, capsys, older, kind="upgrade", period="today")
    assert code == 1 and said.out == ""
    assert "older mulebox" in said.err and "--kind upgrade or --period today" in said.err
    code, said = run(monkeypatch, capsys, older, kind="ci")  # the older filter: applied
    assert code == 0 and "job-1" in said.out


def test_json_names_the_filters_an_older_node_left_out(monkeypatch, capsys):
    class Link:
        def call(self, message):
            return type("Reply", (), {"body": {"jobs": [ROW]}})()

    monkeypatch.setattr(hc, "connect", Link)
    assert hc._history(args(json=True, kind="gate")) == 1
    assert json.loads(capsys.readouterr().out)["not_applied"] == ["run_kind"]


def test_a_newer_node_that_applies_them_is_shown(monkeypatch, capsys):
    newer = {"jobs": [ROW], "features": ["run_kind", "period"], "counts": {"total": 1}}
    code, said = run(monkeypatch, capsys, newer, kind="gate", period="7d")
    assert code == 0 and "job-1" in said.out and "1 job in the last 7 days" in said.out
