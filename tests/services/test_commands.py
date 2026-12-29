import pytest

from mulebox import cli
from mulebox.common import off_mark
from mulebox.services import commands, manager
from mulebox.services.base import RUNNING, ServiceError


class Recorder:
    kind = "fake"

    def __init__(self):
        self.done = []

    def install(self, roles, say):
        self.done.append(("install", tuple(roles)))
        say("Started mulebox-worker.")

    def restart(self, name):
        self.done.append(("restart", name))

    def stop(self, name):
        self.done.append(("stop", name))

    def state(self, name):
        return RUNNING

    def logs_argv(self, names, follow):
        return ["tail", *names]

    def boot_note(self):
        return "log in once"


@pytest.fixture
def fake(monkeypatch):
    recorder = Recorder()
    monkeypatch.setattr(commands, "for_platform", lambda: recorder)
    return recorder


def node_toml(tmp_path, roles='["worker"]'):
    path = tmp_path / "node.toml"
    path.write_text(f'name = "build-1"\nroles = {roles}\ncoordinator = "build-0"\n'
                    f'[roots]\njobs = "{tmp_path}/j"\nprojects = "{tmp_path}/p"\n'
                    f'cache = "{tmp_path}/c"\nstaging = "{tmp_path}/s"\nrunners = "{tmp_path}/r"\n'
                    '[dashboard]\nmode = "off"\n')
    return path


def test_install_reads_the_roles_and_says_what_runs(tmp_path, fake, capsys):
    assert cli.main(["service", "install", "--config", str(node_toml(tmp_path))]) == 0
    assert fake.done == [("install", ("worker",))]
    out = capsys.readouterr().out
    assert "service:  worker (running)" in out
    assert "Logs: mulebox service logs worker" in out and "log in once" in out


def test_restart_and_stop_take_several_names_in_order(fake):
    assert cli.main(["service", "restart", "coordinator", "worker"]) == 0
    assert cli.main(["service", "stop", "dashboard"]) == 0
    assert fake.done == [("restart", "coordinator"), ("restart", "worker"), ("stop", "dashboard")]


def test_status_lists_every_service(fake, capsys):
    assert cli.main(["service", "status"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "coordinator\trunning", "dashboard\trunning", "worker\trunning"]
    assert cli.main(["service", "status", "sshd"]) == 1


def test_an_error_is_one_line_and_exit_1(fake, capsys, monkeypatch):
    def broken(name):
        raise ServiceError("launchctl said no")
    monkeypatch.setattr(fake, "restart", broken)
    assert cli.main(["service", "restart", "worker"]) == 1
    err = capsys.readouterr().err
    assert "mulebox: error [service.failed]: launchctl said no" in err and "mulebox: fix: " in err


def test_the_platform_picks_the_manager():
    assert manager.for_platform("linux").kind == "systemd"
    assert manager.for_platform("darwin").kind == "launchd"
    with pytest.raises(ServiceError, match="Linux or macOS"):
        manager.for_platform("win32")


class Starting:
    """A manager whose service reads stopped twice before launchd has spawned it."""

    def __init__(self, reads):
        self.reads = list(reads)

    def state(self, name):
        return self.reads.pop(0) if len(self.reads) > 1 else self.reads[0]


def test_a_service_just_started_is_read_again_until_it_runs():
    from mulebox.services.base import STOPPED, settled_state
    slept = []
    assert settled_state(Starting([STOPPED, STOPPED, RUNNING]), "worker",
                         sleep=slept.append, clock=lambda: 0.0) == RUNNING
    assert len(slept) == 2


def test_a_service_that_never_runs_is_given_as_stopped_after_the_wait():
    from mulebox.services.base import STOPPED, settled_state
    times = iter([0.0, 1.0, 6.0])
    assert settled_state(Starting([STOPPED]), "worker", wait_s=5,
                         sleep=lambda s: None, clock=lambda: next(times)) == STOPPED


@pytest.mark.parametrize("words", [("install",), ("restart", "worker"), ("restart", "--when-idle", "worker")])
def test_nothing_starts_a_machine_that_is_off_behind_its_owners_back(words, fake, monkeypatch, tmp_path,
                                                                     capsys):
    monkeypatch.setenv("HOME", str(tmp_path))
    off_mark.write({"state": off_mark.OFF, "since": 1.0, "by": {"person": "alice"}})
    assert cli.main(["service", *words]) != 0
    assert fake.done == [] and "error [node.off]" in capsys.readouterr().err
    assert cli.main(["service", "stop", "worker"]) == 0


@pytest.mark.parametrize("words", [("install",), ("restart", "worker")])
def test_no_service_starts_while_off_or_on_is_at_work(words, fake, monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("HOME", str(tmp_path))
    argv = [*words, "--config", str(node_toml(tmp_path))] if words == ("install",) else [*words]
    with off_mark.alone():
        assert cli.main(["service", *argv]) == 1
    assert fake.done == [] and "is at work on this machine" in capsys.readouterr().err
    seen = []
    monkeypatch.setattr(fake, "restart", lambda name: seen.append(name) or off_mark.write({"state": "off"}))
    monkeypatch.setattr(fake, "install", lambda *a: seen.append(a))
    refuse, asked = off_mark.refuse_change, []

    def late(what, home=None):  # the mark comes after the first look
        refuse(what, home)
        asked.append(what)
        off_mark.write({"state": "off", "since": 1.0})
    monkeypatch.setattr(off_mark, "refuse_change", late)
    assert cli.main(["service", *argv]) == 1 and seen == [] and asked
