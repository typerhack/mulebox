"""runners/gh_watch.py and runner_mode.py: the worker's report of GitHub's queue (M16.12)."""

import pytest

from mulebox.common.protocol import Message, MessageType
from mulebox.runners import gh_watch, layout, runner_mode
from mulebox.runners.gh_watch import GhWatch
from mulebox.runners.names import RunnerUsageError


def runner(paths, name, **meta):
    folder = paths.runners / name
    folder.mkdir()
    layout.write_meta(paths, folder, {"name": name, "repo": "alice/app", "labels": ["mulebox"],
                                      **meta})
    return folder


class Link:
    def __init__(self, features=("github-queue",)):
        self.sent, self.features = [], list(features)

    def call(self, msg):
        self.sent.append(msg)
        return Message(MessageType.GH_QUEUE_OK, msg.request_id, {"features": self.features})


class Poller:
    def __init__(self, jobs):
        self.jobs, self.last, self.asked = jobs, {}, []

    def queued_jobs(self, repo, labels):
        self.asked.append((repo, labels))
        return self.jobs


JOB = {"repo": "alice/app", "gh_job_id": 70, "labels": ["self-hosted", "mulebox"]}


def test_only_jit_and_once_runners_are_watched(paths):
    runner(paths, "a")
    runner(paths, "b", mode="once")
    runner(paths, "c", mode="jit", isolated=True)
    assert list(gh_watch.watched(paths)) == ["alice/app"]
    assert gh_watch.watched(paths)["alice/app"][0][-1] == "mulebox"


def test_a_round_sends_the_jobs_that_fit_once_per_poll(paths):
    runner(paths, "b", mode="once")
    link, poller = Link(), Poller([JOB, {**JOB, "gh_job_id": 71, "labels": ["gpu"]}])
    clock = [0.0]
    watch = GhWatch("build-1", link, paths, poller=poller, clock=lambda: clock[0])
    watch.sync()
    watch.sync()  # within POLL_S: nothing asked
    assert len(link.sent) == 1 and len(poller.asked) == 1
    assert [j["gh_job_id"] for j in link.sent[0].body["jobs"]] == [70]
    assert link.sent[0].body["worker"] == "build-1"


def test_nothing_is_sent_with_no_watched_runner(paths):
    runner(paths, "a")
    link = Link()
    GhWatch("build-1", link, paths, poller=Poller([JOB])).sync()
    assert link.sent == []


def test_an_older_coordinator_is_asked_again_only_after_an_hour(paths):
    runner(paths, "b", mode="once")
    link, clock = Link(features=()), [0.0]
    watch = GhWatch("build-1", link, paths, poller=Poller([JOB]), clock=lambda: clock[0])
    watch.sync()
    clock[0] = gh_watch.POLL_S + 1
    watch.sync()
    assert len(link.sent) == 1


def test_mode_is_kept_and_isolated_runners_refuse_it(paths):
    runner(paths, "a")
    runner(paths, "i", isolated=True)
    runner_mode.set_mode(paths, "a", "jit")
    assert runner_mode.of(layout.read_meta(paths.runners / "a")) == "jit"
    with pytest.raises(RunnerUsageError):
        runner_mode.set_mode(paths, "i", "once")
    with pytest.raises(RunnerUsageError):
        runner_mode.set_mode(paths, "a", "sometimes")
    with pytest.raises(RunnerUsageError):
        runner_mode.set_mode(paths, "missing", "once")
