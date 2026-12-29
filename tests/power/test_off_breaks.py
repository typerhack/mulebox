"""`mulebox off` and `on` when something goes wrong half-way: a reply lost, output no one reads, a mark
that cannot be read, an upgrade or a GitHub run that begins at the wrong moment."""

import json
import sys

import pytest

from mulebox.common import off_mark
from mulebox.power import machine
from mulebox.power.processes import installs
from mulebox.runners import jit_files
from mulebox.worker import agent_off

from .test_node_off import ALL, Far

INSTALL = "bash {0}/.mulebox/tmp/install.sh {0}/.mulebox/tmp/mulebox-9.9.9-py3-none-any.whl"


def far_node(home, monkeypatch, answers):
    home.node('["worker"]', 'coordinator = "pc"')
    far = Far(answers)
    monkeypatch.setattr("mulebox.worker.commands.open_link", lambda node, paths: far)
    return far


def worker_says(home, *jobs):
    folder = machine.here().services.paths.staging / agent_off.FOLDER
    folder.mkdir(exist_ok=True)
    (folder / agent_off.FILE).write_text(json.dumps(
        {"pid": 1, "at": home.mark["since"] + 1, "jobs": {j: "example-app" for j in jobs}}))


def ctrl_c():
    raise KeyboardInterrupt


# --- output no one reads ------------------------------------------------------------------------------

class Gone:
    """The stdout of an ssh that dropped, from its third line on."""

    def __init__(self) -> None:
        self.lines = 0

    def write(self, text):
        self.lines += text.count("\n")
        if self.lines > 2:
            raise BrokenPipeError
        return len(text)

    def flush(self):
        pass


@pytest.mark.parametrize("words", [("off",), ("on",)])
def test_output_that_cannot_be_written_never_ends_the_sequence(words, home, monkeypatch, typed):
    from mulebox.cli import main

    home.node()
    home.runner("app-1")
    if words == ("on",):
        assert typed("off")[0] == 0
    monkeypatch.setattr(sys, "stdout", Gone())
    assert main(list(words)) == 0
    assert home.on() == (set() if words == ("off",) else ALL | {"app-1"})
    assert (home.mark or {}).get("state") == ("off" if words == ("off",) else None)


# --- the pause ----------------------------------------------------------------------------------------

class Lost(Far):
    """The coordinator does what it is asked, and its answer to the pause is lost."""

    def call(self, msg):
        reply = super().call(msg)
        if msg.body.get("action") == "drain":
            raise OSError("the connection dropped")
        return reply


def test_a_pause_whose_answer_was_lost_is_lifted_by_on(home, typed, monkeypatch):
    home.node('["worker"]', 'coordinator = "pc"')
    far = Lost({"machine": {"already": False}, "queue": {"jobs": []}})
    monkeypatch.setattr("mulebox.worker.commands.open_link", lambda node, paths: far)
    home.naps = [lambda: worker_says(home)]
    assert typed("off")[0] == 0 and home.mark["paused"]
    assert typed("on")[0] == 0 and far.asked[-1][1]["action"] == "resume"


def test_the_intent_to_pause_is_written_before_it_is_asked(home, typed, monkeypatch):
    far = far_node(home, monkeypatch, {"queue": {"jobs": []}})
    seen = []
    monkeypatch.setattr(far, "call", lambda msg: seen.append(home.mark) or ctrl_c())
    assert typed("off")[0] == 130
    assert seen[0]["paused"] is True


def test_an_undo_that_cannot_lift_the_pause_says_so_and_on_finishes_it(home, typed, monkeypatch):
    far = far_node(home, monkeypatch, {"machine": {"already": False}, "queue": {"jobs": [
        {"job_id": "job-1", "project": "example-app", "job": "check", "state": "running",
         "worker": "build-1"}]}})

    def dropped():
        far.answers = {}
        ctrl_c()
    home.naps = [dropped]
    code, out, _ = typed("off")
    assert code == 130 and "takes jobs again" not in out and "still takes no job" in out
    assert home.mark["state"] == "turning-on" and home.on() == {"worker"}
    far.answers = {"machine": {"already": False}}
    assert typed("on")[0] == 0 and home.mark is None


def test_a_second_off_asks_for_the_pause_again(home, typed):
    home.node()
    home.systemctl.fails = {"disable mulebox-dashboard.service"}
    assert typed("off")[0] == 1
    home.ask("machine", worker="build-1", action="resume")  # an `on` that died after its resume
    home.systemctl.fails = set()
    assert typed("off")[0] == 0
    assert home.ask("machines").body["workers"][0]["draining"]


# --- a mark that cannot be read -----------------------------------------------------------------------

def test_a_second_off_never_replaces_a_lost_list_with_an_empty_one(home, typed):
    home.node()
    assert typed("off")[0] == 0
    off_mark.path().write_text("{")
    code, out, _ = typed("off")
    assert code == 0 and "the list of what was on cannot be read" in out and "was" not in home.mark
    assert typed("on")[0] == 0 and home.on() == ALL
    assert not home.ask("machines").body["workers"][0]["draining"]


def test_on_lifts_offs_pause_though_the_mark_that_said_so_is_lost(home, typed):
    home.node()
    assert typed("off")[0] == 0
    off_mark.path().write_text("{")
    assert typed("on")[0] == 0 and home.on() == ALL
    assert not home.ask("machines").body["workers"][0]["draining"]


# --- upgrades -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("now", [(), ("--now",)])
def test_an_installer_at_work_here_is_seen_whatever_the_queue_says(now, home, typed):
    home.node()
    home.ps = [INSTALL.format(home.path)]
    code, _, err = typed("off", *now)
    assert code == 1 and "an upgrade installs on this node now" in err
    assert home.mark is None and home.on() == ALL


def test_an_installer_that_began_before_the_mark_undoes_it(home, typed, monkeypatch):
    home.node()
    write = off_mark.write
    monkeypatch.setattr(off_mark, "write", lambda mark, *a: (
        write(mark, *a), setattr(home, "ps", [INSTALL.format(home.path)])))
    assert typed("off", "--now")[0] == 1
    assert home.mark is None and home.on() == ALL


def test_only_an_installer_of_this_homes_mulebox_counts(tmp_path):
    staging = tmp_path / "staging"
    assert installs([INSTALL.format(tmp_path)], staging, tmp_path)
    assert installs([f"bash {staging}/upgrades/u-1/install.sh {staging}/upgrades/u-1/mulebox-1.0.0.whl"],
                    staging, tmp_path)
    for other in ("vim install.sh mulebox-1.0.0.whl", INSTALL.format("/home/bob"),
                  f"bash {tmp_path}/.mulebox/tmp/install.sh other.whl"):
        assert not installs([other], staging, tmp_path), other


def test_processes_that_cannot_be_listed_are_not_taken_for_none(home, typed):
    home.node()
    home.ps = None
    code, _, err = typed("off", "--now")
    assert code == 1 and "cannot be listed" in err and home.mark is None


# --- GitHub runs --------------------------------------------------------------------------------------

def jit(home, name="app-1-abcdefgh"):
    folder = home.path / ".mulebox" / "runners" / name
    folder.mkdir()
    (folder / jit_files.INFO).write_text("{}")
    home.manager.runner_start(name, folder)
    return folder


def test_a_just_in_time_runners_run_is_waited_for_though_the_coordinator_cannot_be_told(
        home, typed, monkeypatch):
    far_node(home, monkeypatch, {})
    folder = jit(home)
    home.naps = [lambda: worker_says(home), lambda: None, lambda: (folder / jit_files.DONE).write_text("")]
    code, out, _ = typed("off")
    assert code == 0 and "waiting for 1 to end: the GitHub run on runner app-1-abcdefgh" in out
    assert out.index("waiting for 1") < out.index("stopped runner app-1-abcdefgh")


def test_runners_that_cannot_be_looked_at_stop_all_but_now(home, typed, monkeypatch):
    home.node()
    monkeypatch.setattr("mulebox.power.wait.busy_runners", lambda m: None)
    monkeypatch.setattr("mulebox.power.wait.WORKER_SAYS_S", -1.0)
    code, _, err = typed("off")
    assert code == 1 and "`mulebox off --now` does not wait" in err and home.on() == ALL
    assert typed("off", "--now")[0] == 0


def test_an_idle_runner_takes_no_run_during_the_wait_and_a_busy_one_ends_its_own(home, typed):
    home.node()
    home.runner("app-1")
    home.runner("app-2")
    home.running()
    busy = f"{home.path}/.mulebox/runners/app-2/bin/Runner.Worker spawnclient 1 2"
    home.ps = [busy]

    def first():
        assert home.on() == ALL | {"app-2"}  # the idle one stopped at once
        home.ends()

    def second():
        assert "app-2" in home.on()
        home.ps = []
    home.naps = [first, second]
    code, out, _ = typed("off")
    assert code == 0 and "the GitHub run on runner app-2" in out and home.on() == set()
    assert typed("on")[0] == 0 and home.on() == ALL | {"app-1", "app-2"}


def test_ctrl_c_starts_the_idle_runners_again(home, typed):
    home.node()
    home.runner("app-1")
    home.running()
    home.naps = [ctrl_c]
    code, out, _ = typed("off")
    assert code == 130 and "started runner app-1" in out and "takes jobs again" in out
    assert home.on() == ALL | {"app-1"} and home.mark is None


def test_a_runner_that_was_enabled_and_did_not_start_is_started_by_the_retry(home, typed):
    home.node()
    home.runner("app-1")
    unit = "mulebox-runner@app-1.service"
    assert typed("off")[0] == 0
    real = type(home.systemctl).__call__

    def crashes(self, argv):  # enabled, and down at once
        done = real(self, argv)
        self.active.discard(unit)
        return done
    home.monkeypatch.setattr(type(home.systemctl), "__call__", crashes)
    code, out, _ = typed("on")
    assert code == 1 and "runner app-1: failed: it does not stay up" in out
    assert unit in home.systemctl.enabled and home.mark["state"] == "turning-on"
    home.monkeypatch.setattr(type(home.systemctl), "__call__", real)
    code, out, _ = typed("on")
    assert code == 0 and "started runner app-1" in out and unit in home.systemctl.active
