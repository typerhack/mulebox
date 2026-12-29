"""A machine under tmp_path: its own home, a real store, and a service manager whose systemctl or
launchctl is a stand-in with a state. No service, process or icon of the machine the suite runs on is
looked at."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from mulebox.cli import main
from mulebox.client import tray
from mulebox.common import icon_state, off_mark
from mulebox.coordinator import api, queue
from mulebox.coordinator.node import open_local
from mulebox.common.config import load_node_config
from mulebox.power import dev, machine, notes, processes
from mulebox.runners import supervise
from mulebox.services import manager as service_manager
from mulebox.services.launchd import LaunchdServices
from mulebox.services.systemd import SystemdServices
from tests.coordinator.helpers import queued, request
from tests.services.test_launchd import FakeLaunchd

ROOTS = ("jobs", "cache", "staging", "runners")
UNITS = ("coordinator", "dashboard", "worker")


class FakeSystemctl:
    """systemctl --user as far as the services need it: what is enabled and what is active."""

    def __init__(self) -> None:
        self.enabled: set[str] = set()
        self.active: set[str] = set()
        self.fails: set[str] = set()  # "<verb> <unit>"
        self.calls: list[str] = []

    def __call__(self, argv):
        words = [w for w in list(argv)[1:] if w not in ("--user", "--quiet")]
        verb, rest = words[0], [w for w in words[1:] if not w.startswith("-")]
        name, now = rest[0] if rest else "", "--now" in words
        self.calls.append(" ".join(words))
        code, out = 0, ""
        if f"{verb} {name}" in self.fails:
            code, out = 1, "Job failed"
        elif verb == "is-active":
            code = 0 if name in self.active else 3
        elif verb == "is-enabled":
            code = 0 if name in self.enabled else 1
        elif verb == "enable":
            self.enabled.add(name)
            self.active |= {name} if now else set()
        elif verb == "disable":
            self.enabled.discard(name)
            self.active -= {name} if now else set()
        elif verb == "show":
            out = f"ActiveState={'active' if name in self.active else 'inactive'}\nExecMainStatus=0\n"
        return subprocess.CompletedProcess(argv, code, out, out)


class FakeIcon:
    """The icon as tray_linux.py and tray_macos.py answer for it."""

    def __init__(self) -> None:
        self.installed = self.running = self.autostart_on = False
        self.hidden = None

    def status(self):
        return {"installed": self.installed, "running": self.running, "hidden": self.hidden,
                "autostart": self.autostart_on}

    def hide(self, until_login=False):
        self.running, self.hidden = False, "until-login" if until_login else "for-good"
        self.autostart_on = self.autostart_on and until_login
        return self.status()

    def show(self):
        self.running, self.autostart_on, self.hidden = True, True, None
        return self.status()

    def autostart(self, on):
        self.autostart_on = on
        return self.status()


class Home:
    def __init__(self, path: Path, monkeypatch) -> None:
        self.path, self.monkeypatch = path, monkeypatch
        self.icon, self.listed = FakeIcon(), []
        self.systemctl, self.launchctl = FakeSystemctl(), FakeLaunchd()
        self.now, self.claimed = 0.0, None
        self.ps: list[str] | None = []  # every process's command line
        self.naps: list = []  # what happens, one by one, each time the command waits

    # --- what is there ----------------------------------------------------------------------------
    def node(self, roles='["coordinator", "worker"]', more: str = "", mac: bool = False) -> None:
        for name in ROOTS:
            (self.path / ".mulebox" / name).mkdir(parents=True, exist_ok=True)
        config = self.path / ".config" / "mulebox"
        config.mkdir(parents=True, exist_ok=True)
        rows = "\n".join(f'{n} = "{self.path}/.mulebox/{n}"' for n in ROOTS)
        (config / "node.toml").write_text(f'name = "build-1"\nroles = {roles}\n{more}\n[roots]\n{rows}\n')
        if mac:
            self.manager = LaunchdServices(home=self.path, run=self.launchctl, uid=501, path="/usr/bin",
                                           sleep=lambda s: None)
        else:
            self.manager = SystemdServices(home=self.path, run=self.systemctl)
        self.monkeypatch.setattr(service_manager, "for_platform", lambda: self.manager)
        self.manager.install(load_node_config().roles, lambda _: None)
        if "coordinator" in roles and "worker" in roles:  # its worker asked for a job once
            self.ask("claim", worker="build-1", capabilities=[], free_slots=0)

    def dev(self) -> None:
        config = self.path / ".config" / "mulebox"
        config.mkdir(parents=True, exist_ok=True)
        (config / "client.toml").write_text('coordinator = "build-1"\n')

    def runner(self, name: str, on: bool = True) -> None:
        folder = self.path / ".mulebox" / "runners" / name
        folder.mkdir()
        (folder / ".mulebox-runner.json").write_text('{"repo": "alice/example-app"}')
        if on:
            self.manager.runner_start(name, folder)

    def store(self):
        return open_local(load_node_config())

    def ask(self, kind: str, **body):
        store, staging = self.store()
        return api.handle(store, staging, request(kind, **body), 2000.0)

    def running(self, **extra) -> str:
        store, staging = self.store()
        queued(store, staging, **extra)
        self.claimed = queue.claim(store, "build-1", [], 2, 5, now=1000.0)
        return self.claimed["job_id"]

    def ends(self) -> None:
        """The job of `running` passes."""
        said = {key: self.claimed[key] for key in ("job_id", "attempt_id")}
        reply = self.ask("result", **said, outcome="passed", exit_code=0, duration_s=5.0)
        assert reply.type != "error", reply.body

    def waits(self) -> str:
        return queued(*self.store())

    def on(self) -> set[str]:
        """Which services and runners are on, whichever manager this is."""
        names = {n for n in UNITS if self.manager.is_on(n)}
        folders = (self.path / ".mulebox" / "runners").iterdir()
        return names | {f.name for f in folders if self.manager.runner_on(f.name)}

    @property
    def mark(self):
        return off_mark.read()

    def tick(self, seconds: float) -> None:
        self.now += seconds

    def nap(self, _seconds: float) -> None:
        assert self.naps, "it waits for ever"
        self.naps.pop(0)()


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USER", "alice")
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.setenv("MULEBOX_GATEWAY_STORE", str(tmp_path / "no-gateway"))
    made = Home(tmp_path, monkeypatch)
    monkeypatch.setattr(tray, "part", lambda system=None: made.icon)
    monkeypatch.setattr(icon_state, "read", lambda *a: {
        "os": "linux", "notify": None,
        "state": "none" if not made.icon.installed else made.icon.hidden or "on"})
    monkeypatch.setattr(supervise, "ps_commands", lambda: made.ps)
    monkeypatch.setattr(processes, "listing", lambda *a, **k: list(made.listed))
    real = machine.here

    def here():
        found = real()
        found.sleep = made.nap
        if found.services:
            found.services.sleep, found.services.clock = made.tick, lambda: made.now
        return found
    monkeypatch.setattr(machine, "here", here)
    monkeypatch.setattr(dev.os, "kill", lambda pid, sig: pytest.fail("a real process was signalled"))
    monkeypatch.setattr("mulebox.client.dev_machine.name", lambda: "alice-mac")
    monkeypatch.setattr(notes, "away", lambda: None)
    return made


@pytest.fixture
def typed(capsys):
    """`typed("off")` -> exit code, stdout, stderr."""
    def run(*words: str):
        capsys.readouterr()
        code = main(list(words))
        said = capsys.readouterr()
        return code, said.out, said.err
    return run
