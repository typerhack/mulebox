"""A node turned off and on again, typed as its owner types it (design.md, Turning mulebox off)."""

import json
from types import SimpleNamespace

import pytest

from mulebox.common import off_mark
from mulebox.common.errors import MuleboxError
from mulebox.power import machine, notes, services_off
from mulebox.power.processes import Process
from mulebox.services.base import ServiceError
from mulebox.worker import agent_off, slices_client
from tests.coordinator.helpers import submit_body

ALL = {"coordinator", "dashboard", "worker"}


@pytest.mark.parametrize("mac", [False, True])
def test_off_stops_everything_and_on_brings_back_what_was_on_and_nothing_else(mac, home, typed):
    home.node(mac=mac)
    home.runner("app-1")
    home.runner("app-2", on=False)
    home.manager.stop("dashboard")  # its owner's choice, before
    home.icon.installed = home.icon.running = home.icon.autostart_on = True
    before = home.on()
    assert before == {"coordinator", "worker", "app-1"}
    code, out, err = typed("off", "--reason", "moving house")
    assert (code, err) == (0, "")
    assert home.on() == set() and not home.icon.running and not home.icon.autostart_on
    if mac:  # booted out alone, launchd would load them again at the next login
        assert {"gui/501/mulebox-worker", "gui/501/mulebox-runner-app-1"} <= home.launchctl.disabled
    mark = home.mark
    assert mark["state"] == "off" and mark["why"] == "moving house"
    assert mark["by"]["person"] == "alice" and mark["by"]["machine"] == "alice-mac"
    assert "GitHub runs that wait for them stay queued on GitHub" in out
    assert out.index("stopped worker") < out.index("stopped coordinator")
    code, out, _ = typed("on")
    assert code == 0 and home.on() == before and home.mark is None
    assert home.icon.running and home.icon.autostart_on
    assert "started runner app-1" in out and "app-2" not in out and "dashboard" not in out


def test_an_icon_that_does_not_come_back_keeps_no_node_from_its_jobs(home, typed, monkeypatch):
    home.node()
    home.icon.installed = home.icon.running = home.icon.autostart_on = True
    assert typed("off")[0] == 0

    def fails():
        raise ServiceError("no program")
    monkeypatch.setattr(home.icon, "show", fails)
    code, out, _ = typed("on")
    assert code == 0 and home.mark is None and "no program" in out
    assert "without its icon; `mulebox tray on` brings it back" in out


@pytest.mark.parametrize("said, fails", [("systemd: org.freedesktop.systemd1.NoSuchUnit: gone", False),
                                         ("systemd: no reply", True)])
def test_a_slot_that_ended_by_itself_is_closed_and_the_others_too(said, fails, monkeypatch):
    closed = []

    class Client:
        def __init__(self, path):
            pass

        def list(self):
            return [{"slot": "a"}, {"slot": "b"}]

        def close(self, slot):
            closed.append(slot)
            if slot == "a":
                raise slices_client.SlicesError(said)

        def close_connection(self):
            pass
    monkeypatch.setattr(slices_client, "SlicesClient", Client)
    if fails:
        with pytest.raises(MuleboxError):
            services_off.close_slots(None)
    else:
        services_off.close_slots(None)
        assert closed == ["a", "b"]


def test_twice_is_harmless_and_keeps_the_list_of_what_was_on(home, typed):
    home.node()
    assert typed("off")[0] == 0
    was, since = home.mark["was"], home.mark["since"]
    home.manager.start("dashboard")  # started by hand meanwhile
    code, out, _ = typed("off")
    assert code == 0 and "looking for anything that still runs" in out and "stopped dashboard" in out
    assert (home.mark["was"], home.mark["since"]) == (was, since) and home.on() == set()
    assert typed("on")[0] == 0 and home.on() == ALL
    code, out, _ = typed("on")
    assert code == 0 and "was not turned off with `mulebox off`" in out and home.on() == ALL


def test_it_waits_for_what_runs_and_says_how_each_ended(home, typed):
    home.node()
    job = home.running()
    home.waits()
    home.naps = [lambda: None, home.ends]
    code, out, _ = typed("off")
    assert code == 0 and f"waiting for 1 to end: {job} (example-app check)" in out
    assert f"{job} (example-app check): passed" in out
    assert "1 job in line stays there and starts after `mulebox on`" in out


def test_ctrl_c_while_it_waits_leaves_mulebox_on(home, typed):
    home.node()
    home.running()

    def ctrl_c():
        assert home.ask("queue").body["off"]["state"] == "turning-off"
        raise KeyboardInterrupt
    home.naps = [ctrl_c]
    code, out, err = typed("off")
    assert code == 130 and "mulebox stays on, and the node takes jobs again" in out
    assert home.mark is None and home.on() == ALL
    assert not home.ask("machines").body["workers"][0]["draining"]


def test_a_node_its_owner_paused_stays_paused_through_it_all(home, typed):
    home.node()
    home.running()
    home.ask("machine", worker="build-1", action="drain", by={"person": "bob"}, why="a new disk")
    home.naps = [lambda: (_ for _ in ()).throw(KeyboardInterrupt)]
    assert typed("off")[0] == 130
    node = home.ask("machines").body["workers"][0]
    assert node["draining"] and node["drain_note"]["why"] == "a new disk"
    assert typed("off", "--now")[0] == 0
    code, out, _ = typed("on")
    node = home.ask("machines").body["workers"][0]
    assert code == 0 and node["draining"] and node["drain_note"]["why"] == "a new disk"
    assert "was paused by its owner, and still is" in out


def test_now_names_the_jobs_it_interrupts(home, typed):
    home.node()
    job = home.running()
    code, out, _ = typed("off", "--now")
    assert code == 0 and f"not waited for, ends interrupted: {job} (example-app check)" in out
    assert home.on() == set()


def test_no_upgrade_is_cut_in_half(home, typed):
    home.node()
    row = home.ask("upgrade", action="queue", worker="build-1", version="9.9.9").body
    assert home.ask("upgrade", action="turn", job_id=row["job_id"]).body["go"]
    code, _, err = typed("off", "--now")
    assert code == 1 and "error [power.failed]: an upgrade installs on this node now" in err
    assert home.mark is None and home.on() == ALL


def test_a_step_that_fails_is_named_and_a_second_run_finishes_it(home, typed):
    home.node()
    home.systemctl.fails = {"disable mulebox-dashboard.service"}
    code, out, err = typed("off")
    assert code == 1 and "dashboard: failed" in out and "error [power.failed]: dashboard failed" in err
    assert home.mark["state"] == "turning-off" and home.on() == {"dashboard"}
    assert home.ask("submit", **submit_body()).body["error_code"] == "node.off"  # a half counts as off
    home.systemctl.fails = set()
    code, out, _ = typed("off")
    assert code == 0 and "going on" in out and home.mark["state"] == "off"
    home.systemctl.fails = {"enable mulebox-worker.service"}
    assert typed("on")[0] == 1 and home.mark["state"] == "turning-on"
    home.systemctl.fails = set()
    assert typed("on")[0] == 0 and home.on() == ALL and home.mark is None


def test_an_agent_must_say_why_and_is_named(home, typed, monkeypatch):
    home.node()
    monkeypatch.setenv("MULEBOX_AGENT", "Codex")
    code, _, err = typed("off")
    assert code == 2 and "must say why" in err and home.mark is None
    assert typed("off", "--reason", "asked by alice")[0] == 0
    assert home.mark["by"]["agent"] == "Codex" and "person" not in home.mark["by"]


def test_root_s_services_away_mode_and_a_command_left_open_are_named_not_touched(home, typed, monkeypatch):
    home.node()
    home.listed = [Process(7, 0, 2_000_000, "mulebox-slices"), Process(8, 990, 4_000_000, "mulebox-gateway"),
                   Process(9, 1, 30_000_000, "mulebox check", ("check",))]
    monkeypatch.setattr(notes, "away", lambda: {"until": None})
    _, out, _ = typed("off")
    assert "left running: mulebox-gateway and mulebox-slices (6.0 MB together); they belong to root" in out
    assert "away mode stays on" in out and "`mulebox away off` on a dev machine" in out
    assert "still open: `mulebox check` (pid 9)" in out


def test_one_at_a_time(home, typed):
    home.node()
    with off_mark.alone():
        code, _, err = typed("off")
    assert code == 1 and "is at work on this machine" in err and home.mark is None


@pytest.mark.parametrize("text", ["", "[]", "{", '{"state": "off"}'])
def test_a_mark_that_cannot_be_read_still_says_off_and_on_starts_the_services(text, home, typed):
    home.node()
    for name in ALL:
        home.manager.stop(name)
    off_mark.path().write_text(text)
    assert home.ask("submit", **submit_body()).body["error_code"] == "node.off"
    code, out, _ = typed("on")
    assert code == 0 and "cannot be read" in out and home.on() == ALL and home.mark is None


# --- a node whose queue is elsewhere ----------------------------------------------------------------

class Far:
    """The worker's link to a coordinator that says what it is told to, or nothing."""

    def __init__(self, answers) -> None:
        self.answers, self.asked = answers, []

    def call(self, msg):
        from mulebox.common.errors import MuleboxError

        self.asked.append((msg.type.value, msg.body))
        if msg.type.value not in self.answers:
            raise MuleboxError("no answer")
        return SimpleNamespace(type=None, body=self.answers[msg.type.value])


def test_only_this_node_is_off_where_the_queue_is_elsewhere(home, typed, monkeypatch):
    home.node('["worker"]', 'coordinator = "pc"')
    far = Far({"machine": {"already": False}, "queue": {"jobs": [
        {"job_id": "job-1", "state": "queued", "on": "build-1"}, {"job_id": "job-2", "state": "queued"}]}})
    monkeypatch.setattr("mulebox.worker.commands.open_link", lambda node, paths: far)
    code, out, _ = typed("off", "--reason", "a holiday")
    assert code == 0 and "new jobs go to the other nodes; 1 sent to this one by name wait" in out
    assert far.asked[0] == ("machine", {"worker": "build-1", "action": "drain", "off": True,
                                        "by": home.mark["by"], "why": "mulebox off: a holiday"})
    assert typed("on")[0] == 0
    assert far.asked[-1][1] == {"worker": "build-1", "action": "resume", "off": True}


def test_a_coordinator_that_cannot_be_told_leaves_it_to_the_worker(home, typed, monkeypatch):
    home.node('["worker"]', 'coordinator = "pc"')
    far = Far({})
    monkeypatch.setattr("mulebox.worker.commands.open_link", lambda node, paths: far)
    paths = machine.here().services.paths

    def says(*jobs):
        def write():
            assert home.mark["untold"]
            folder = paths.staging / agent_off.FOLDER
            folder.mkdir(exist_ok=True)
            (folder / agent_off.FILE).write_text(json.dumps(
                {"pid": 1, "at": home.mark["since"] + 1, "jobs": {j: "example-app" for j in jobs}}))
        return write
    home.naps = [says("job-1"), says()]
    code, out, _ = typed("off")
    assert code == 0 and "waiting for 1 to end: job-1 (example-app)" in out
    assert "could not be told" in out and home.on() == set()
    # The pause was asked for and never answered: it may be there, so the mark stays until it is lifted.
    code, out, _ = typed("on")
    assert code == 1 and home.on() == {"worker"} and "the pause of build-1: failed" in out
    assert home.mark["state"] == "turning-on"
    far.answers = {"machine": {"already": False}}
    assert typed("on")[0] == 0 and far.asked[-1][1]["action"] == "resume" and home.mark is None
