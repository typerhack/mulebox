"""A dev machine turned off: what ends, what is refused, and what goes on answering."""

import fcntl
import os
import signal

import pytest

from mulebox.client import contract, hold, route
from mulebox.client import commands as client_commands
from mulebox.common import off_mark
from mulebox.dashboard import commands as dashboard_commands
from mulebox.power import dev, processes
from mulebox.power.steps import PowerError, Steps


@pytest.fixture
def off(home, typed):
    home.dev()
    home.icon.installed = home.icon.running = home.icon.autostart_on = True
    assert typed("off")[0] == 0
    return home


def test_the_icon_goes_with_its_login_item_and_comes_back(off, typed):
    assert not off.icon.running and not off.icon.autostart_on
    assert off.mark["was"] == {"icon": {"running": True, "autostart": True}}
    code, out, _ = typed("on")
    assert code == 0 and "the icon is back" in out and off.icon.running and off.mark is None


def test_its_feed_is_waited_for_and_another_bars_is_named(home, typed, monkeypatch):
    home.dev()
    home.icon.installed = home.icon.running = True
    feed = processes.Process(5, 1, 1, processes.FEED, ("status", "--bar"))
    home.listed, now = [feed], [0.0]
    monkeypatch.setattr(dev, "FEED_ENDS_S", -1.0)  # another bar's never ends
    assert f"still open: {processes.FEED} (pid 5), which a bar of your own runs" in typed("off")[1]
    monkeypatch.setattr(dev, "FEED_ENDS_S", 5.0)
    home.icon.running = True
    dev.icon_off(Steps(lambda _: None), lambda s: (now.__setitem__(0, now[0] + s), home.listed.clear()),
                 lambda: now[0])
    assert now[0] == 0.5


def test_an_icon_hidden_before_stays_hidden(home, typed):
    home.dev()
    home.icon.installed, home.icon.hidden = True, "for-good"
    assert typed("off")[0] == 0 and typed("on")[0] == 0
    assert not home.icon.running and home.icon.hidden == "for-good"


def test_an_icon_hidden_until_the_next_login_is_so_again(home, typed):
    home.dev()
    home.icon.installed = home.icon.autostart_on = True
    home.icon.hidden = "until-login"
    assert typed("off")[0] == 0 and home.icon.hidden == "for-good"
    assert typed("on")[0] == 0
    assert (home.icon.running, home.icon.autostart_on, home.icon.hidden) == (False, True, "until-login")


@pytest.mark.parametrize(("words", "module", "name"), [
    (("check",), client_commands, "_check"), (("run", "--", "true"), client_commands, "_run"),
    (("warm",), client_commands, "_warm"), (("hold", "build-1"), hold, "_hold"),
    (("dashboard", "open"), dashboard_commands, "_open"), (("tray", "on"), None, None),
    (("setup", "build-1"), None, None)])
def test_what_sends_work_or_starts_a_part_is_refused(words, module, name, off, typed):
    code, _, err = typed(*words)
    assert code == 5 and "error [dev.off]: on this machine mulebox is off since" in err
    assert "ask your user" in err and "run the project's own checks" in err
    assert not off.icon.running


def test_help_and_the_contract_still_answer(off, typed):
    assert typed("help")[0] == 0
    assert "SCHEMA" in dir(contract)


def test_a_machine_with_no_mulebox_set_up_says_so(home, typed):
    code, _, err = typed("off")
    assert code != 0 and "not set up on this machine" in err and off_mark.read() is None


def test_a_read_from_away_leaves_no_session_running(off, monkeypatch):
    monkeypatch.delenv("MULEBOX_LINK_HOLD", raising=False)
    monkeypatch.setattr(route.rust_bins, "find", lambda *a, **k: "/x/mulebox-link")
    monkeypatch.setattr(route, "paired_with", lambda *a, **k: True)
    monkeypatch.setattr(route, "answers_at_home", lambda *a, **k: False)
    from mulebox.common.config import load_client_config

    route.choose(load_client_config())
    assert os.environ.pop("MULEBOX_LINK_HOLD") == "0"


# --- the session through the relay, and a dashboard left open ---------------------------------------

def _session(home):
    folder = route.remote_dir()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "hold.sock").write_text("")
    lock = open(folder / "hold.lock", "w")  # noqa: SIM115 - held while it "lives"
    fcntl.flock(lock, fcntl.LOCK_EX)
    return folder, lock


def test_the_held_session_ends_by_its_socket_never_by_a_kill(home):
    folder, lock = _session(home)
    said, now = [], [0.0]

    def sleep(seconds):  # it looks for its socket, and ends
        now[0] += seconds
        if not (folder / "hold.sock").exists():
            lock.close()
    dev.session_off(Steps(said.append), sleep, lambda: now[0])
    assert said == ["ended the session through the relay"]
    dev.session_off(Steps(said.append), sleep, lambda: now[0])  # none: nothing to say
    assert len(said) == 1


def test_a_session_that_does_not_end_is_a_failed_step(home):
    _, lock = _session(home)
    said, now = [], [0.0]
    steps = Steps(said.append)
    dev.session_off(steps, lambda s: now.__setitem__(0, now[0] + s), lambda: now[0])
    lock.close()
    assert "did not end within 15 s" in said[0]
    with pytest.raises(PowerError):
        steps.end("again")


@pytest.fixture
def ours(tmp_path, monkeypatch):
    """This installation's program, and a link to it on the path."""
    (tmp_path / "venv" / "bin").mkdir(parents=True)
    (tmp_path / "venv" / "bin" / "mulebox").write_text("")
    (tmp_path / "links").mkdir()
    (tmp_path / "links" / "mulebox").symlink_to(tmp_path / "venv" / "bin" / "mulebox")
    (tmp_path / "other").mkdir()
    (tmp_path / "other" / "mulebox").write_text("")
    real = processes.is_ours
    monkeypatch.setattr(processes, "is_ours", lambda line: real(line, str(tmp_path / "venv")))
    return tmp_path


def test_a_mulebox_is_this_installations_by_its_path(ours):
    for line, mine in ((f"/usr/bin/python3 {ours}/links/mulebox dashboard open", True),
                       (f"{ours}/venv/bin/python -m mulebox dashboard open", True),
                       (f"{ours}/other/mulebox dashboard open", False),
                       ("/usr/bin/python3 -m mulebox dashboard open", False),
                       ("mulebox dashboard open", False), ("", False)):
        assert processes.is_ours(line) is mine, line


def test_only_this_users_open_dashboard_gets_ctrl_c(ours, monkeypatch):
    def one(pid, uid, *words, program="links"):
        return processes.Process(pid, uid, 1, " ".join(("mulebox", *words)), words,
                                 f"python {ours}/{program}/mulebox {' '.join(words)}")
    killed = []
    me = os.getuid()
    reused = one(9, me, "dashboard", "open")
    now = {5: one(5, me, "dashboard", "open").line, 9: "vim notes"}  # 9's number is another program's now
    monkeypatch.setattr(processes, "line_of", now.get)
    dev.open_dashboards_off(Steps(lambda _: None), [
        reused, one(8, me, "dashboard", "open", program="other")], kill=lambda *a: killed.append(a))
    assert killed == []
    dev.open_dashboards_off(Steps(lambda _: None), [
        one(5, me, "dashboard", "open"), one(6, me + 1, "dashboard", "open"), one(7, me, "wait", "job-1")],
        kill=lambda *a: killed.append(a))
    assert killed == [(5, signal.SIGINT)]


PS = """\
  101   501  30720 /Users/alice/.mulebox/venv/bin/python -I /Users/alice/.mulebox/bin/mulebox worker serve
  102   501   2048 /Users/alice/.mulebox/bin/mulebox-link hold
  103     0   1024 /usr/local/lib/mulebox/mulebox-slices serve
  104   501   4096 vim mulebox-link hold notes
  105   501   4096 grep mulebox worker serve
  106   502  30720 /home/bob/.mulebox/bin/mulebox worker serve
  107   501   9000 /Users/alice/.mulebox/runners/app-1/bin/Runner.Listener run
  bad line
"""


def test_a_process_counts_by_its_program_never_by_a_word_in_its_line(monkeypatch, tmp_path):
    from pathlib import Path
    from types import SimpleNamespace

    monkeypatch.setattr(processes.os, "getuid", lambda: 501)
    found = processes.listing(Path("/Users/alice/.mulebox/runners"), tmp_path,
                              lambda argv: SimpleNamespace(stdout=PS))
    assert [(p.pid, p.what, p.system) for p in found] == [
        (101, "worker", False), (102, "the session through the relay", False),
        (103, "mulebox-slices", True), (107, "GitHub runner app-1", False)]
    assert found[0].memory == 30720 * 1024
