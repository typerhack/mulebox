"""setup's first job taken back when setup is stopped (client/setup_prove.py, M32.7)."""

import os
import signal
import subprocess
import sys
import time

import pytest

from mulebox.client import setup, setup_prove
from mulebox.common import interrupts


class Child:
    """A waiting `mulebox check`: it ends only once told, as Ctrl-C tells it."""

    def __init__(self, *args, **kw):
        self.signals, self.returncode = [], None

    def communicate(self, timeout=None):
        if not self.signals:
            raise KeyboardInterrupt  # setup stopped while the job waits
        self.returncode = 130
        return "", "mulebox: job job-1 cancelled"

    def send_signal(self, sig):
        self.signals.append(sig)

    def kill(self):
        pass


def test_a_stopped_setup_tells_its_check_to_take_the_job_back(monkeypatch):
    made, starts = [], []
    monkeypatch.setattr(setup_prove, "_git", lambda *a: None)
    monkeypatch.setattr(setup_prove.subprocess, "Popen",
                        lambda *a, **kw: starts.append(kw["preexec_fn"]) or made.append(Child()) or made[-1])
    with pytest.raises(setup.SetupError, match="waited: mulebox: job job-1 cancelled"):
        setup_prove.prove("build-1", lambda line: None)
    assert made[0].signals == [signal.SIGINT]
    assert starts == [setup_prove._hears_ctrl_c]  # a background setup's child still hears it


def test_the_first_job_runs_on_any_system(monkeypatch):
    """A Mac node passes setup's first job too: it asks for no system (os: any)."""
    from pathlib import Path

    from mulebox.common.config import load_project_config
    seen = []

    def popen(argv, cwd, **kw):
        seen.append(load_project_config(Path(cwd, ".mulebox.yml")))
        raise KeyboardInterrupt
    monkeypatch.setattr(setup_prove, "_git", lambda *a: None)
    monkeypatch.setattr(setup_prove.subprocess, "Popen", popen)
    with pytest.raises(BaseException):
        setup_prove.prove("build-1", lambda line: None)
    assert seen and seen[0].system == "any"


def test_the_child_hears_ctrl_c_even_when_setup_ignores_it():
    before = signal.signal(signal.SIGINT, signal.SIG_IGN)  # as `&` starts a setup
    try:
        script = "import signal; print(signal.getsignal(signal.SIGINT) is signal.SIG_IGN)"
        done = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True,
                              preexec_fn=setup_prove._hears_ctrl_c, check=True)
        assert done.stdout.strip() == "False"
    finally:
        signal.signal(signal.SIGINT, before)


def test_a_kill_becomes_ctrl_c_and_the_handlers_come_back():
    before = signal.getsignal(signal.SIGTERM)
    with pytest.raises(KeyboardInterrupt):
        with interrupts.killed_as(interrupts.as_ctrl_c):
            os.kill(os.getpid(), signal.SIGTERM)
            time.sleep(1)
    assert signal.getsignal(signal.SIGTERM) is before


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals")
def test_a_killed_setup_process_runs_its_cleanup(tmp_path):
    script = ("import os, signal, time\n"
              "from mulebox.common import interrupts\n"
              "try:\n"
              "    with interrupts.killed_as(interrupts.as_ctrl_c):\n"
              "        os.kill(os.getpid(), signal.SIGTERM); time.sleep(5)\n"
              "except KeyboardInterrupt:\n"
              "    print('taken back')\n")
    done = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True,
                          timeout=10, env={**os.environ, "PYTHONPATH": os.getcwd()})
    assert done.stdout.strip() == "taken back"
