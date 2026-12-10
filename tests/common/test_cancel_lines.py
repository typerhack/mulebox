"""What a cancel says (M16.10): a GitHub run cancelled on GitHub with its wait in mulebox's line,
and `mulebox cancel`'s line for a waiting, a running and a finished job."""

from mulebox.common import cancel_lines
from mulebox.common.cancel_lines import (
    cancel_reply_line,
    cancelled_on_github,
    github_cancel_line,
    github_fields,
    waited_s,
)

RUN = {"kind": "runner", "state": "finished", "outcome": "cancelled",
       "ci_result": {"outcome": "cancelled"}, "created_at": 1000.0,
       "started_at": 1000.0 + 21 * 60, "finished_at": 1000.0 + 30 * 60}


def test_a_run_cancelled_on_github_says_how_much_of_it_waited_here():
    assert cancelled_on_github(RUN)
    assert waited_s(RUN) == 21 * 60
    assert github_fields(RUN) == {"cancelled_by": "github", "waited_s": 21 * 60}
    line = github_cancel_line("job-1", RUN)
    assert line.startswith("job job-1 cancelled on GitHub after 30m 00s, 21m 00s of it waiting "
                           "here for a build slot")
    assert "timeout-minutes" in line and "docs/troubleshooting.md" in line


def test_a_run_cancelled_before_it_got_a_slot_waited_all_of_it():
    never = {**RUN, "started_at": None}
    assert waited_s(never) == 30 * 60
    assert "after 30m 00s, all of it waiting here" in github_cancel_line("job-1", never)


def test_a_run_with_no_wait_names_no_wait_and_no_times_name_nothing():
    quick = {**RUN, "started_at": RUN["created_at"]}
    assert github_cancel_line("job-1", quick) == "job job-1 cancelled on GitHub after 30m 00s"
    bare = {k: v for k, v in RUN.items() if not k.endswith("_at")}
    assert github_cancel_line("job-1", bare) == "job job-1 cancelled on GitHub"


def test_other_cancels_are_not_githubs():
    assert not cancelled_on_github({**RUN, "ci_result": {}})  # the hook gave up, or older
    assert not cancelled_on_github({**RUN, "kind": "job"})
    assert not cancelled_on_github({**RUN, "outcome": "interrupted"})
    assert github_fields({**RUN, "ci_result": {"outcome": "failed"}}) == {}


def test_the_cancel_reply_line():
    assert cancel_reply_line("job-1", {"state": "finished", "was": "queued"}) == (
        "cancelled job job-1 while it waited; it never started")
    assert cancel_reply_line("job-1", {"state": "finished", "was": "uploading"}).endswith(
        "it never started")
    assert cancel_reply_line("job-1", {"state": "running", "was": "running", "kind": "job"}) == (
        "cancel requested for job job-1 (state running); it stops shortly")
    github = cancel_reply_line("job-1", {"state": "running", "was": "running", "kind": "runner"})
    assert "GitHub run in a slot, which mulebox cannot stop" in github
    assert "gh run cancel" in github and "stops shortly" not in github
    assert cancel_reply_line("job-1", {"state": "finished", "was": "finished",
                                       "outcome": "passed"}) == (
        "job job-1 had already ended (passed); nothing to cancel")
    # a coordinator before M16.10 sends no `was`: the line it always said, promising nothing
    assert cancel_reply_line("job-1", {"state": "finished"}) == (
        "cancel requested for job job-1 (state finished)")
    assert cancel_reply_line("job-1", {"state": "running"}) == (
        "cancel requested for job job-1 (state running)")
    assert cancel_lines.GITHUB == "github"
