"""What each source of images gave, from the script's marks to the stored rows (M33.20)."""

import pytest

from mulebox.common import image_tries
from mulebox.worker import isolated
from mulebox.worker.logtail import LogTailer
from mulebox.worker.pull_tally import PullTally

from .test_image_pull import run

HUB_ERROR = "pull access denied for x, repository does not exist or may require 'docker login'"


@pytest.mark.parametrize("says, outcome", [
    ("manifest unknown", "absent"), (HUB_ERROR, "absent"), ("dial tcp: lookup m: no such host", "lost"),
    ("toomanyrequests: rate limit", "lost"), ("403 Forbidden", "refused"), ("no space left on device", "failed")])
def test_the_scripts_own_output_gives_each_try(tmp_path, says, outcome):
    done, _ = run(tmp_path, ["postgres:16"], ["m.example.com/hub", "docker.io"], serves=["postgres:16"], says=says)
    log = tmp_path / "out.log"
    log.write_text(done.stderr + done.stdout)
    sent = []
    tailer = LogTailer(log, "job-1", "att-1", lambda kind, **body: body)
    tailer.finish()
    tailer._send_log(lambda body: sent.append(body["data"]) or type("R", (), {"type": None})())
    assert "mulebox-pull-try" not in "".join(sent) and "mulebox: image postgres:16 from Docker Hub" in "".join(sent)
    first, second = tailer.pulls.tries
    assert (first["source"], first["outcome"], first["bytes"]) == ("m.example.com/hub", outcome, None)
    assert (second["source"], second["outcome"], second["bytes"]) == ("docker.io", "served", 2097000)
    told = tailer.pulls.report(now=0.0)
    assert image_tries.clean(told) == told


def test_an_isolated_jobs_downloads_count_too(tmp_path):
    env = isolated.carried({"MULEBOX_JOB_ID": "job-1"})
    done, _ = run(tmp_path, ["redis:7"], ["docker.io", "m.example.com"], serves=["redis:7"], named=next(iter(env)))
    tally = PullTally("job-1")
    lines(tally, *done.stderr.splitlines())
    assert [t["outcome"] for t in tally.tries] == ["served"]


def lines(tally, *texts):
    return [tally.line(f"{text}\n") for text in texts]


def test_times_are_read_in_any_language_and_a_broken_mark_counts_nothing():
    tally, mark = PullTally("job-1"), "mulebox-pull-try: job-1"
    assert all(lines(tally, f"{mark} end served 1", f"{mark} begin a:1 a:1 100,5", f"{mark} end served 102.75",
                     f"{mark} ", f"{mark} begin b:1 b:1 ", f"{mark} end not "))
    assert [(t["image"], t["seconds"], t["outcome"], t["ago"]) for t in tally.report(110.0)] == [
        ("a:1", 2.25, "served", 7.2), ("b:1", None, "failed", 0.0)]


def test_another_jobs_marks_stay_in_the_log_and_an_amount_is_no_reason():
    tally, mark = PullTally("job-1"), "mulebox-pull-try: job-1"
    assert not any(lines(tally, "mulebox-pull-try: diagnostic", "mulebox-pull-try: job-2 begin a:1 a:1 1",
                         "mulebox-pull-try: job-2 end served 2", "anything else"))
    lines(tally, f"{mark} begin a:1 m.example.com/library/a:1 1", " 9986a736f7d3 Downloading 404MB",
          "error: 403 Forbidden", f"{mark} end not 2")
    assert [(t["source"], t["outcome"]) for t in tally.tries] == [("m.example.com", "refused")]


def test_figures_no_image_has_are_not_kept():
    odd = {"image": "a:1", "source": "docker.io", "outcome": "served", "seconds": 1e99, "bytes": 10**19, "ago": -5}
    assert image_tries.clean([odd]) == [{**odd, "seconds": None, "bytes": None, "ago": 0.0}]


@pytest.mark.parametrize("told", [None, "x", [3], [{"image": "a", "source": "b"}],
                                  [{"image": "a", "source": "", "outcome": "served"}]])
def test_a_report_that_does_not_read_is_left_out(told):
    assert image_tries.clean(told) == []
