"""The machine's side of a queued upgrade (worker/upgrade_wait.py)."""

import argparse
import json
import subprocess

from mulebox.common import off_mark
from mulebox.common.protocol import Message, MessageType
from mulebox.worker import upgrade_wait


class FakeLink:
    def __init__(self, turns):
        self.turns = list(turns)
        self.sent = []

    def call(self, msg):
        self.sent.append(msg.body)
        said = self.turns.pop(0) if self.turns else {}  # past the script: a step taken
        return Message(MessageType.STATUS_OK, "r", {"job_id": "j", "state": "queued", **said})


def bundle_in(tmp_path):
    folder = tmp_path / "staging" / "upgrades" / "upgrade-1"
    folder.mkdir(parents=True)
    (folder / "install.sh").write_text("echo installed\n")
    (folder / "mulebox-9.9.9-py3-none-any.whl").write_bytes(b"")
    return folder


MARKS = ["mulebox step: install start\n", "installing\n", "mulebox step: install end\n",
         "mulebox step: restart start\n", "mulebox step: restart end\n"]


def run_wait(monkeypatch, tmp_path, turns, install_code=0, report_code=0, added=(),
             installer_lines=MARKS):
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
        if "upgrade-report" in argv:
            return subprocess.CompletedProcess(argv, report_code)
        return subprocess.CompletedProcess(argv, 0, stdout=json.dumps({"added": list(added)}))

    class Installer:  # install.sh, its marks as a real one prints them
        stdout = [line.encode() for line in installer_lines]

        def wait(self):
            return install_code

        def kill(self):
            pass

    def spawn(folder, held=()):
        ran.append(["bash", str(folder / "install.sh")])
        return Installer()

    monkeypatch.setattr(upgrade_wait.subprocess, "run", fake_run)
    monkeypatch.setattr(upgrade_wait, "_spawn", spawn)
    args = argparse.Namespace(job_id="job-01M70000000000000000000000", bundle=str(folder))
    return upgrade_wait._wait(args), link, ran, removed, folder


def test_it_waits_for_its_turn_installs_and_reports(monkeypatch, tmp_path):
    code, link, ran, removed, folder = run_wait(
        monkeypatch, tmp_path, [{"go": False}, {"go": False}, {"go": True}])
    assert code == 0 and [body["action"] for body in link.sent].count("turn") == 3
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


def run_report(monkeypatch, tmp_path, link, log="none.log"):
    class Node:
        job_env = {}

    monkeypatch.setattr(upgrade_wait, "open_node", lambda: (Node, link, None))
    monkeypatch.setattr(upgrade_wait.time, "sleep", lambda s: None)
    args = argparse.Namespace(job_id="job-01M70000000000000000000000",
                              log=str(tmp_path / log), passed=True, failed=False)
    return upgrade_wait._report(args)


def test_the_report_is_said_again_until_the_coordinator_has_it(monkeypatch, tmp_path):
    link = Restarting(silent=3)
    assert run_report(monkeypatch, tmp_path, link) == 0 and link.sent == 4


def test_a_refused_report_is_not_said_again(monkeypatch, tmp_path):
    link = Restarting(silent=0, reply=MessageType.ERROR)
    assert run_report(monkeypatch, tmp_path, link) == upgrade_wait.upgrade_left.REFUSED_EXIT and link.sent == 1


def test_a_cancelled_upgrade_leaves_nothing(monkeypatch, tmp_path):
    code, _, ran, removed, folder = run_wait(
        monkeypatch, tmp_path, [{"go": False}, {"go": False, "outcome": "cancelled"}])
    assert code == 0 and ran == [] and removed == [folder]


def test_a_passing_fault_of_the_coordinator_is_not_taken_for_a_no(monkeypatch, tmp_path):
    clock = iter(range(0, 10_000, 100))
    monkeypatch.setattr(upgrade_wait.time, "monotonic", lambda: float(next(clock)))
    link = Restarting(silent=0, reply=MessageType.ERROR, code="internal")
    assert run_report(monkeypatch, tmp_path, link) == 1 and link.sent > 1  # asked until the end


def steps_sent(link):
    return [[(row["stage"], row["finished_at"] is not None, row["exit_code"]) for row in body["steps"]]
            for body in link.sent if body.get("action") == "step"]


def test_each_step_is_kept_on_the_node_and_sent_as_it_happens(monkeypatch, tmp_path):
    _, link, _, _, folder = run_wait(monkeypatch, tmp_path, [{"go": True}])
    sent = steps_sent(link)
    assert sent[0] == [("install", False, None)]  # started: the card shows it under way
    assert sent[-1] == [("install", True, 0), ("restart", True, 0), ("programs", True, 0)]
    kept = upgrade_wait.upgrade_steps.StepLog(folder).rows()
    assert [row["stage"] for row in kept] == ["install", "restart", "programs"]
    assert (folder / "install.log").read_text().count("installing") == 1


def test_a_failed_install_ends_its_open_step_failed(monkeypatch, tmp_path):
    lines = MARKS[:4]  # it stops in the restart
    _, link, _, _, folder = run_wait(monkeypatch, tmp_path, [{"go": True}],
                                     install_code=1, installer_lines=lines)
    kept = upgrade_wait.upgrade_steps.StepLog(folder).rows()
    assert [(row["stage"], row["exit_code"]) for row in kept] == [("install", 0), ("restart", 1)]


def test_the_report_says_every_step_again_before_done(monkeypatch, tmp_path):
    book = upgrade_wait.upgrade_steps.StepLog(tmp_path)
    book.mark("install", "start")
    book.mark("install", "end")
    link = Restarting(silent=1)
    sent = []
    real = link.call

    def call(msg):
        sent.append(msg.body.get("action"))
        return real(msg)
    link.call = call
    (tmp_path / "install.log").write_text("ok\n")
    assert run_report(monkeypatch, tmp_path, link, log="install.log") == 0
    assert sent == ["step", "step", "done"]  # the first lost in the restart, then said again


def test_the_gateway_is_a_step_after_the_trial_and_the_result_is_kept(monkeypatch, tmp_path):
    monkeypatch.setattr(upgrade_wait.upgrade_gateway, "wanted", lambda bundle: True)
    monkeypatch.setattr(upgrade_wait.upgrade_gateway, "run", lambda bundle, out: False)
    _, link, _, _, folder = run_wait(monkeypatch, tmp_path, [{"go": True}],
                                     report_code=1)  # not reported: the bundle stays
    assert steps_sent(link)[-1] == [("install", True, 0), ("restart", True, 0),
                                    ("gateway", True, 1), ("programs", True, 0)]
    assert (folder / "result.json").exists() and (folder / "turn").exists()  # for the worker


def test_steps_go_again_without_the_gateway_to_a_coordinator_before_it(monkeypatch):
    sent = []

    def call(link, **body):
        sent.append([row["stage"] for row in body["steps"]])
        if "gateway" in sent[-1]:
            raise upgrade_wait.Refused("an upgrade's steps are prepare, send, install, ...")
    monkeypatch.setattr(upgrade_wait, "call", call)
    rows = [{"stage": "trial"}, {"stage": "gateway"}, {"stage": "programs"}]
    upgrade_wait.say_steps(None, "job-1", rows)
    assert sent == [["trial", "gateway", "programs"], ["trial", "programs"]]


def test_its_waiter_says_that_the_node_is_off(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    link = FakeLink([{"go": False}, {"go": True}])
    off_mark.write({"state": off_mark.OFF, "since": 1.0})
    monkeypatch.setattr(upgrade_wait.time, "sleep", lambda s: off_mark.remove())
    assert upgrade_wait.wait_turn(link, "job-1")
    assert [m.get("off") for m in link.sent] == [True, None]
