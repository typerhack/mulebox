"""The machine's side of a queued upgrade (worker/upgrade_wait.py)."""

import argparse
import json
import subprocess

from mulebox.common.protocol import Message, MessageType
from mulebox.worker import upgrade_wait


class FakeLink:
    def __init__(self, turns):
        self.turns = list(turns)
        self.sent = []

    def call(self, msg):
        self.sent.append(msg.body)
        return Message(MessageType.STATUS_OK, "r", {"job_id": "j", "state": "queued", **self.turns.pop(0)})


def bundle_in(tmp_path):
    folder = tmp_path / "staging" / "upgrades" / "upgrade-1"
    folder.mkdir(parents=True)
    (folder / "install.sh").write_text("echo installed\n")
    (folder / "mulebox-9.9.9-py3-none-any.whl").write_bytes(b"")
    return folder


def run_wait(monkeypatch, tmp_path, turns, install_code=0, report_code=0, added=()):
    folder = bundle_in(tmp_path)
    link = FakeLink(turns)
    removed, ran = [], []

    class Paths:
        roots = object()

    monkeypatch.setattr(upgrade_wait, "open_node", lambda: (None, link, Paths))
    monkeypatch.setattr(upgrade_wait.time, "sleep", lambda s: None)
    monkeypatch.setattr(upgrade_wait.safepath, "remove_tree", lambda p, r: removed.append(p))

    def fake_run(argv, **kw):
        ran.append(argv)
        if argv[0] == "bash":
            return subprocess.CompletedProcess(argv, install_code)
        if "upgrade-report" in argv:
            return subprocess.CompletedProcess(argv, report_code)
        return subprocess.CompletedProcess(argv, 0, stdout=json.dumps({"added": list(added)}))

    monkeypatch.setattr(upgrade_wait.subprocess, "run", fake_run)
    args = argparse.Namespace(job_id="job-01M70000000000000000000000", bundle=str(folder))
    return upgrade_wait._wait(args), link, ran, removed, folder


def test_it_waits_for_its_turn_installs_and_reports(monkeypatch, tmp_path):
    code, link, ran, removed, folder = run_wait(
        monkeypatch, tmp_path, [{"go": False}, {"go": False}, {"go": True}])
    assert code == 0 and len(link.sent) == 3
    assert ran[0][:2] == ["bash", str(folder / "install.sh")]
    assert ran[1][1:] == ["node-offers", "--write"]  # while the upgrade still holds the machine
    assert ran[2][1:3] == ["upgrade-report", "job-01M70000000000000000000000"]
    assert "--passed" in ran[2] and removed == [folder]


def test_a_new_offer_restarts_the_worker_before_the_report(monkeypatch, tmp_path):
    _, _, ran, _, _ = run_wait(monkeypatch, tmp_path, [{"go": True}], added=["docker"])
    assert [argv[1:] for argv in ran[1:3]] == [["node-offers", "--write"],
                                               ["service", "restart", "worker"]]
    assert "upgrade-report" in ran[3]


def test_a_failed_install_is_reported_failed_and_finds_no_offers(monkeypatch, tmp_path):
    code, _, ran, _, _ = run_wait(monkeypatch, tmp_path, [{"go": True}], install_code=3)
    assert code == 1 and "--failed" in ran[1] and len(ran) == 2


def test_an_unreported_upgrade_keeps_its_log_on_the_machine(monkeypatch, tmp_path):
    _, _, _, removed, _ = run_wait(monkeypatch, tmp_path, [{"go": True}], report_code=1)
    assert removed == []


class Restarting:
    """A coordinator that does not answer at first, as while this very upgrade restarts it."""

    def __init__(self, silent, reply=MessageType.STATUS_OK, code="conflict"):
        self.silent, self.reply, self.sent, self.code = silent, reply, 0, code

    def call(self, msg):
        self.sent += 1
        if self.sent <= self.silent:
            raise OSError("connection refused")
        body = ({"code": self.code, "message": "no"} if self.reply == MessageType.ERROR
                else {"job_id": "j", "state": "finished"})
        return Message(self.reply, "r", body)


def run_report(monkeypatch, tmp_path, link):
    class Node:
        job_env = {}

    monkeypatch.setattr(upgrade_wait, "open_node", lambda: (Node, link, None))
    monkeypatch.setattr(upgrade_wait.time, "sleep", lambda s: None)
    args = argparse.Namespace(job_id="job-01M70000000000000000000000",
                              log=str(tmp_path / "none.log"), passed=True, failed=False)
    return upgrade_wait._report(args)


def test_the_report_is_said_again_until_the_coordinator_has_it(monkeypatch, tmp_path):
    link = Restarting(silent=3)
    assert run_report(monkeypatch, tmp_path, link) == 0 and link.sent == 4


def test_a_refused_report_is_not_said_again(monkeypatch, tmp_path):
    link = Restarting(silent=0, reply=MessageType.ERROR)
    assert run_report(monkeypatch, tmp_path, link) == 1 and link.sent == 1


def test_a_cancelled_upgrade_leaves_nothing(monkeypatch, tmp_path):
    code, _, ran, removed, folder = run_wait(
        monkeypatch, tmp_path, [{"go": False}, {"go": False, "outcome": "cancelled"}])
    assert code == 0 and ran == [] and removed == [folder]


def test_a_passing_fault_of_the_coordinator_is_not_taken_for_a_no(monkeypatch, tmp_path):
    clock = iter(range(0, 10_000, 100))
    monkeypatch.setattr(upgrade_wait.time, "monotonic", lambda: float(next(clock)))
    link = Restarting(silent=0, reply=MessageType.ERROR, code="internal")
    assert run_report(monkeypatch, tmp_path, link) == 1 and link.sent > 1  # asked until the end
