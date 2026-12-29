"""`mulebox setup`: each step stops with what to do, and a job is never stopped by accident."""

import pytest

from mulebox.client import setup
from mulebox.common import ssh
from mulebox.common.config import load_client_config


def test_a_failed_login_says_what_to_do(monkeypatch):
    def refuse(*args, **kwargs):
        raise ssh.SSHUnavailable("Permission denied")

    monkeypatch.setattr(setup.ssh, "run_remote", refuse)
    with pytest.raises(setup.SetupError, match="ssh-copy-id build-1"):
        setup.check_login("build-1")


@pytest.mark.parametrize(("ssh_says", "advice", "not_advice"), [
    ("ssh: Could not resolve hostname host: nodename nor servname provided, or not known",
     "does not know a machine called build-1", "ssh-copy-id"),
    ("ssh: connect to host build-1 port 22: Connection timed out", "cannot reach build-1",
     "ssh-copy-id"),
    ("alice@build-1: Permission denied (publickey)", "ssh-copy-id build-1", "cannot reach"),
])
def test_a_failed_login_names_its_cause(ssh_says, advice, not_advice, monkeypatch):
    def fail(*args, **kwargs):
        raise ssh.SSHUnavailable(f"cannot connect to build-1 over ssh (exit 255): {ssh_says}")

    monkeypatch.setattr(setup.ssh, "run_remote", fail)
    with pytest.raises(setup.SetupError) as caught:
        setup.check_login("build-1")
    assert advice in str(caught.value) and not_advice not in str(caught.value)


@pytest.mark.parametrize("target", ["-oProxyCommand=x", "-", "bad host", ""])
def test_a_bad_target_is_refused_before_any_ssh(target, monkeypatch):
    monkeypatch.setattr(setup.ssh.subprocess, "Popen", None)
    with pytest.raises(setup.SetupError):
        setup.check_login(target)


def test_running_jobs_stop_an_upgrade(monkeypatch):
    done = []
    monkeypatch.setattr(setup, "check_login", lambda target: None)
    monkeypatch.setattr(setup, "running_jobs", lambda target: ["job-1"])
    monkeypatch.setattr(setup, "install", done.append)
    with pytest.raises(setup.SetupError, match="--now"):
        setup.run("build-1", lambda line: None)
    assert done == []


def test_now_goes_ahead_and_every_step_runs_in_order(monkeypatch):
    done = []
    monkeypatch.setattr(setup, "check_login", lambda target: done.append("login"))
    monkeypatch.setattr(setup, "running_jobs", lambda target: ["job-1"])
    monkeypatch.setattr(setup, "install", lambda target: done.append("install"))
    monkeypatch.setattr(setup, "find_offers",
                        lambda target, say, in_line=False: done.append("offers"))
    monkeypatch.setattr(setup.setup_rust, "run", lambda target, say: done.append("rust"))
    monkeypatch.setattr(setup, "write_client_config", lambda t, say: done.append("config"))
    monkeypatch.setattr(setup.setup_prove, "prove", lambda target, say: done.append("prove"))
    monkeypatch.setattr(setup, "paused_nodes", lambda target: [])
    setup.run("build-1", lambda line: None, now=True)
    assert done == ["login", "install", "offers", "rust", "config", "prove"]


def test_a_paused_node_leaves_the_first_job_out_and_says_who_paused_it(monkeypatch):
    workers = [{"worker": "build-1", "online": True, "draining": True,
                "drain_note": {"by": {"person": "alice"}, "why": "upgrade, 10 min", "at": 0.0}},
               {"worker": "build-2", "online": False, "draining": False}]
    monkeypatch.setattr(setup.Remote, "call",
                        lambda self, msg: type("Reply", (), {"body": {"workers": workers}})())
    [line] = setup.paused_nodes("build-1")
    assert line.startswith("build-1, paused by alice") and "upgrade, 10 min" in line
    workers.append({"worker": "build-3", "online": True, "draining": False})
    assert setup.paused_nodes("build-1") == []
    said, done = [], []
    for name in ("check_login", "install"):
        monkeypatch.setattr(setup, name, lambda target: None)
    monkeypatch.setattr(setup, "running_jobs", lambda target: [])
    monkeypatch.setattr(setup, "find_offers", lambda target, say, in_line=False: None)
    monkeypatch.setattr(setup.setup_rust, "run", lambda target, say: None)
    monkeypatch.setattr(setup, "write_client_config", lambda t, say: False)
    monkeypatch.setattr(setup.setup_prove, "prove", lambda target, say: done.append("prove"))
    monkeypatch.setattr(setup, "paused_nodes", lambda target: ["build-1, paused by alice"])
    setup.run("build-1", said.append)
    assert done == [] and any("first job is left out" in line for line in said)


def test_a_machine_without_mulebox_has_no_jobs(monkeypatch):
    def absent(self, msg):
        raise ssh.SSHUnavailable("no route")

    monkeypatch.setattr(setup.Remote, "call", absent)
    assert setup.running_jobs("build-1") == []


def test_the_client_config_is_written_once(tmp_path, monkeypatch):
    path = tmp_path / "config" / "client.toml"
    monkeypatch.setenv("MULEBOX_CONFIG", str(path))
    setup.write_client_config("build-1", lambda line: None)
    assert load_client_config(path).coordinator == "build-1"
    said = []
    setup.write_client_config("build-2", said.append)
    assert load_client_config(path).coordinator == "build-1"
    assert "build-2" in said[0]


def test_docker_advice(monkeypatch):
    said = []
    reply = type("R", (), {"stdout": b'{"docker":"no-access","added":[],"capabilities":[]}'})
    monkeypatch.setattr(setup.ssh, "run_remote", lambda *a, **k: reply)
    setup.find_offers("build-1", said.append)
    assert "plain jobs" in said[0] and "usermod" in said[1]


def test_the_command_gives_advice_not_a_traceback(monkeypatch, capsys):
    from mulebox import cli

    def refuse(*args, **kwargs):
        raise ssh.SSHUnavailable("Permission denied")

    monkeypatch.setattr(setup.ssh, "run_remote", refuse)
    assert cli.main(["setup", "build-1"]) == 1
    err = capsys.readouterr().err
    assert "ssh-copy-id" in err and "Traceback" not in err


def test_a_later_step_failing_is_still_advice(monkeypatch):
    def broken(target):
        raise OSError("connection reset")

    monkeypatch.setattr(setup, "check_login", lambda target: None)
    monkeypatch.setattr(setup, "running_jobs", lambda target: [])
    monkeypatch.setattr(setup, "install", broken)
    with pytest.raises(setup.SetupError, match="run it again"):
        setup.run("build-1", lambda line: None)


def _steps(monkeypatch, drains, order):
    monkeypatch.setattr(setup, "check_login", lambda target: None)
    monkeypatch.setattr(setup, "install", lambda target: order.append("install"))
    monkeypatch.setattr(setup, "find_offers", lambda target, say, in_line=False: None)
    monkeypatch.setattr(setup.setup_rust, "run", lambda target, say: None)
    monkeypatch.setattr(setup, "write_client_config", lambda target, say: None)
    monkeypatch.setattr(setup.setup_prove, "prove", lambda target, say: order.append("prove"))
    monkeypatch.setattr(setup, "paused_nodes", lambda target: [])

    def drain(target, seconds):
        order.append(seconds)
        return drains.pop(0) if drains else []
    monkeypatch.setattr(setup, "_drain", drain)
    monkeypatch.setattr(setup.time, "sleep", lambda seconds: order.append("slept"))
    monkeypatch.setattr(setup, "_in_line", lambda target, say: False)  # a node before 0.89


def test_when_idle_waits_then_upgrades_then_lets_jobs_go_before_the_first_job(monkeypatch):
    order = []
    _steps(monkeypatch, [["job-1"], []], order)
    setup.run("build-1", lambda line: None, when_idle=True)
    assert order == [setup.HOLD_WHILE_WAITING_S, "slept", setup.HOLD_WHILE_WAITING_S,
                     setup.HOLD_WHILE_INSTALLING_S, "install", 0, "prove"]


def test_when_idle_ends_its_hold_if_the_install_fails(monkeypatch):
    order = []
    _steps(monkeypatch, [[]], order)

    def fail(target):
        raise OSError("no")
    monkeypatch.setattr(setup, "install", fail)
    with pytest.raises(setup.SetupError):
        setup.run("build-1", lambda line: None, when_idle=True)
    assert order[-1] == 0


def test_when_idle_falls_back_to_watching_a_machine_that_cannot_hold(monkeypatch):
    order = []
    _steps(monkeypatch, [None, None, None], order)
    jobs = [["job-1"], []]
    monkeypatch.setattr(setup, "running_jobs", lambda target: jobs.pop(0))
    assert setup.wait_until_idle("build-1", lambda line: None) is False


def test_when_idle_upgrades_through_the_line_with_no_drain(monkeypatch):
    order = []
    _steps(monkeypatch, [], order)
    monkeypatch.setattr(setup, "_in_line", lambda target, say: order.append("in line") or True)
    monkeypatch.setattr(setup, "find_offers",
                        lambda target, say, in_line: order.append(("offers", in_line)))
    setup.run("build-1", lambda line: None, when_idle=True)
    assert order == ["in line", ("offers", True), "prove"]  # the node installed it; no hold


@pytest.mark.parametrize("in_line, restart", [(False, setup._RESTART),
                                              (True, setup._RESTART_IN_LINE)])
def test_a_new_offer_restarts_the_worker_and_waits_for_jobs_once_they_run(monkeypatch, in_line,
                                                                         restart):
    ran = []

    def run_remote(target, argv, **kw):
        ran.append(argv)
        out = b'{"added": ["docker"], "capabilities": ["docker"], "docker": "ok"}'
        return setup.ssh.RemoteResult(0, out, b"")
    monkeypatch.setattr(setup.ssh, "run_remote", run_remote)
    setup.find_offers("build-1", lambda line: None, in_line=in_line)
    assert ran[1] == ["sh", "-c", restart]


def _node(monkeypatch, there, queued):
    from mulebox.client import setup_follow, setup_queued

    monkeypatch.setattr(setup.ssh, "run_remote",
                        lambda *a, **k: setup.ssh.RemoteResult(0 if there else 1, b"", b""))

    def in_line(target, say):
        if not queued:
            raise setup_queued.TooOld("too old")
    monkeypatch.setattr(setup_follow, "upgrade_in_line", in_line)


@pytest.mark.parametrize("there, queued, expected", [
    (True, True, True), (True, False, False), (False, True, False)])
def test_the_line_is_used_when_the_node_has_one(monkeypatch, there, queued, expected):
    _node(monkeypatch, there, queued)
    assert setup._in_line("build-1", lambda line: None) is expected


def test_a_node_that_is_off_is_refused_before_anything_is_built(monkeypatch):
    def there(target, argv, **kwargs):
        assert "off.json" in argv[-1]
        raise ssh.RemoteError("failed", exit_code=setup.OFF_EXIT, stderr=b"")
    monkeypatch.setattr(setup.ssh, "run_remote", there)
    with pytest.raises(setup.SetupError, match="mulebox is off on build-1") as caught:
        setup.check_login("build-1")
    assert caught.value.error_code == "node.off" and "mulebox on build-1" in caught.value.fix
