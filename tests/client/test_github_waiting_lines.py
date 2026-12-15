"""client/github_waiting_lines.py: GitHub's queue in `mulebox queue` (M16.12)."""

from datetime import datetime

from mulebox.client import github_waiting_lines as lines

T0 = datetime.fromisoformat("2026-12-15T08:00:00+00:00").timestamp()
JOB = {"repo": "alice/app", "workflow": "ci", "name": "test", "branch": "main",
       "created_at": "2026-12-15T08:00:00Z"}


def test_nothing_waiting_prints_nothing():
    assert lines.render([], T0) == [] and lines.render(None, T0) == []


def test_a_waiting_job_says_its_clock_does_not_run():
    out = lines.render([JOB], T0 + 125)
    assert out[0] == "Waiting in GitHub's queue (1): its time limit does not count this wait"
    assert out[1] == "  alice/app  ci / test  main, waiting 2m 05s"


def test_from_20_hours_it_says_when_github_cancels_it():
    out = lines.render([JOB], T0 + 21 * 3600)
    assert out[-1] == "    GitHub cancels it in about 3h 00m, at 24 hours queued"


def test_text_from_github_cannot_carry_escapes():
    out = lines.render([{**JOB, "name": "x\x1b[2Jy"}], T0)
    assert "\x1b" not in out[1]
