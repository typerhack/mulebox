"""A waiting job's start estimate in words (client/start_lines.py, M16.13)."""

from mulebox.client.start_lines import estimate_lines


def waiting(**estimate):
    return {"state": "queued", "estimate": estimate}


def test_a_start_and_an_end():
    assert estimate_lines(waiting(start_s=1080, end_s=1500)) == [
        "estimate: starts in about 18m, done in about 25m"]
    assert estimate_lines(waiting(start_s=5, end_s=40)) == [
        "estimate: starts now, done in under a minute"]
    assert estimate_lines(waiting(start_s=600)) == [
        "estimate: starts in about 10m, its own length not known yet"]


def test_a_start_not_known_names_who_ahead_has_no_history():
    lines = estimate_lines(waiting(unknown_ahead=["job-01M9AAAAAAAAAAAAAAAAAAAAAA"]))
    assert lines == ["estimate: start not known: AAAAAA ahead has no usual length yet"]


def test_the_choices_and_github_s_limit():
    lines = estimate_lines(waiting(start_s=1800, end_s=2400, likely_cancelled=True, choices=[
        {"kind": "boost", "start_s": 360}, {"kind": "elsewhere", "node": "build-2", "start_s": 0},
        {"kind": "github"}]))
    assert lines == [
        "estimate: starts in about 30m, done in about 40m",
        "faster: boosted, it would start in about 6m (ask your user first)",
        "faster: build-2 is free now (send it there with --on build-2)",
        "faster: GitHub's own runners, by the workflow's runs-on (the project's choice)",
        "github: likely cancelled by GitHub: its estimated end passes its timeout-minutes"]


def test_nothing_from_an_older_coordinator_a_paused_job_or_a_running_one():
    assert estimate_lines({"state": "queued"}) == []
    assert estimate_lines(waiting(none="paused")) == []
    assert estimate_lines({"state": "running", "estimate": {"start_s": 0}}) == []


def test_a_job_that_waits_for_its_branch_never_says_it_starts_now():
    job = "job-01M9AAAAAAAAAAAAAAAAAAAAAA"
    assert estimate_lines(waiting(start_s=0, end_s=300, after=job)) == [
        "estimate: starts as soon as AAAAAA on its branch ends, done about 5m later"]
    assert estimate_lines(waiting(start_s=300, end_s=600, after=job)) == [
        "estimate: starts in about 5m, when AAAAAA on its branch ends, done in about 10m"]
    assert estimate_lines(waiting(start_s=0, end_s=300, late=job)) == [
        "estimate: starts as soon as AAAAAA ends, past its usual length, done about 5m later"]
    lines = estimate_lines(waiting(start_s=1800, choices=[{"kind": "boost"}]))
    assert lines[1] == "faster: boosted, it would go first (ask your user first)"
