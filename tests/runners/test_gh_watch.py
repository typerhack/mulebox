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
    def __init__(self, features=("github-queue",), grants=()):
        self.sent, self.features, self.grants = [], list(features), list(grants)

    def call(self, msg):
        self.sent.append(msg)
        return Message(MessageType.GH_QUEUE_OK, msg.request_id,
                       {"features": self.features, "grants": self.grants})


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
    [found] = gh_watch.watched(paths)["alice/app"]
    assert (found.name, found.mode, found.labels[-1]) == ("b", "once", "mulebox")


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
    runner_mode.set_mode(paths, "a", "jit", admin=lambda repo: (True, "private"))
    assert runner_mode.of(layout.read_meta(paths.runners / "a")) == "jit"
    with pytest.raises(RunnerUsageError):
        runner_mode.set_mode(paths, "i", "once")
    with pytest.raises(RunnerUsageError):
        runner_mode.set_mode(paths, "a", "sometimes")
    with pytest.raises(RunnerUsageError):
        runner_mode.set_mode(paths, "missing", "once")


class Services:
    def runner_start(self, name, folder):
        pass

    def runner_stop(self, name):
        pass


def test_a_jit_runner_is_named_once_grants_are_known_and_a_grant_makes_its_runner(paths, monkeypatch):
    runner(paths, "j", mode="jit", size={"cores": 2})
    made = []
    monkeypatch.setattr(gh_watch.jit_host, "make", lambda *a, **k: made.append(a[2:5]))
    monkeypatch.setattr(gh_watch.jit_host, "tend", lambda *a, **k: None)
    link = Link(features=("github-queue", "github-grants"),
                grants=[{"job_id": "job-1", "runner": "j", "repo": "alice/app"}])
    clock = [0.0]
    watch = GhWatch("build-1", link, paths, Services(), poller=Poller([JOB]), clock=lambda: clock[0])
    watch.sync()
    assert "runner" not in link.sent[0].body["jobs"][0]  # grants not yet known
    clock[0] = gh_watch.POLL_S
    watch.sync()
    assert link.sent[1].body["jobs"][0]["runner"] == "j"
    assert link.sent[1].body["jobs"][0]["size"] == {"cores": 2}
    assert made == [("j", "job-1", "alice/app")] * 2


def test_a_runner_that_could_not_be_made_gives_its_slot_back_and_rests(paths, monkeypatch):
    runner(paths, "j", mode="jit")
    def refuse(*a, **k):
        raise gh_watch.MuleboxError("not an admin")
    monkeypatch.setattr(gh_watch.jit_host, "make", refuse)
    monkeypatch.setattr(gh_watch.jit_host, "tend", lambda *a, **k: None)
    link = Link(features=("github-queue", "github-grants"),
                grants=[{"job_id": "job-1", "runner": "j", "repo": "alice/app"}])
    clock = [0.0]
    watch = GhWatch("build-1", link, paths, Services(), poller=Poller([JOB]), clock=lambda: clock[0])
    watch.grants_known = True
    watch.sync()
    assert [m.type for m in link.sent] == [MessageType.GH_QUEUE, MessageType.RELEASE]
    clock[0] = gh_watch.POLL_S
    link.grants = []
    watch.sync()
    assert "runner" not in link.sent[-1].body["jobs"][0]


def test_jit_mode_needs_an_admin_and_stops_the_service(paths):
    runner(paths, "a")
    calls = []
    services = type("S", (), {"runner_stop": lambda self, n: calls.append(("stop", n)),
                              "runner_start": lambda self, n, f: calls.append(("start", n))})()
    with pytest.raises(RunnerUsageError):
        runner_mode.set_mode(paths, "a", "jit", services, admin=lambda repo: (False, "public"))
    assert calls == [] and runner_mode.of(layout.read_meta(paths.runners / "a")) == "listen"
    runner_mode.set_mode(paths, "a", "jit", services, admin=lambda repo: (True, "private"))
    runner_mode.set_mode(paths, "a", "listen", services)
    assert calls == [("stop", "a"), ("start", "a")]


def test_a_grant_for_a_runner_no_longer_jit_is_given_back_and_held_ones_reported(paths, monkeypatch):
    runner(paths, "j", mode="jit")
    monkeypatch.setattr(gh_watch.jit_host, "tend", lambda *a, **k: None)
    monkeypatch.setattr(gh_watch.jit_host, "grants", lambda paths: {"job-9"})
    link = Link(features=("github-queue", "github-grants"),
                grants=[{"job_id": "job-1", "runner": "gone", "repo": "alice/app"}])
    GhWatch("build-1", link, paths, Services(), poller=Poller([JOB])).sync()
    assert link.sent[0].body["held"] == ["job-9"]
    assert link.sent[1].type is MessageType.RELEASE and link.sent[1].body["job_id"] == "job-1"


def test_a_once_grant_waits_while_the_last_round_ends_and_never_falls_back(paths, monkeypatch):
    runner(paths, "o", mode="once")
    def busy(*a, **k):
        raise gh_watch.once_host.RoundBusy("ending")
    fell = []
    monkeypatch.setattr(gh_watch.once_host, "start", busy)
    monkeypatch.setattr(gh_watch.once_host, "fall_back", lambda *a: fell.append(a))
    monkeypatch.setattr(gh_watch.once_host, "tend", lambda *a, **k: None)
    monkeypatch.setattr(gh_watch.jit_host, "tend", lambda *a, **k: None)
    link = Link(features=("github-queue", "github-grants"),
                grants=[{"job_id": "job-2", "runner": "o", "repo": "alice/app"}])
    clock = [0.0]
    watch = GhWatch("build-1", link, paths, Services(), poller=Poller([JOB]), clock=lambda: clock[0])
    watch.sync()
    clock[0] = gh_watch.POLL_S
    watch.sync()
    assert link.sent[-1].body["held"] == ["job-2"] and fell == []
    assert all(m.type is MessageType.GH_QUEUE for m in link.sent)  # nothing given back


def test_jobs_are_spread_over_two_runners_that_fit(paths, monkeypatch):
    runner(paths, "o1", mode="once")
    runner(paths, "o2", mode="once")
    monkeypatch.setattr(gh_watch.once_host, "tend", lambda *a, **k: None)
    monkeypatch.setattr(gh_watch.jit_host, "tend", lambda *a, **k: None)
    link = Link(features=("github-queue", "github-grants"))
    watch = GhWatch("build-1", link, paths, Services(),
                    poller=Poller([JOB, {**JOB, "gh_job_id": 71}]))
    watch.grants_known = True
    watch.sync()
    assert sorted(j["runner"] for j in link.sent[0].body["jobs"]) == ["o1", "o2"]
