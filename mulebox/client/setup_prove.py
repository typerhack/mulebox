"""The first job of `mulebox setup`: a real job through the real queue, in a scratch project,
then the project's folder on the node removed. A setup stopped (Ctrl-C, or a kill, which
setup_commands.py turns into one) while the job waits takes it back out of the line.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from mulebox.common import ssh

CHECK_PROJECT = "mulebox-setup-check"


def _this_mulebox() -> list[str]:
    """How to run the mulebox that is running."""
    return [sys.executable, "-m", "mulebox"]


def _git(folder: str, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=mulebox", "-c", "user.email=mulebox@example.com",
                    *args], cwd=folder, capture_output=True, check=True)


TAKE_BACK_S = 60


def _take_back(child: subprocess.Popen[str]) -> None:
    """A waiting `mulebox check` cancels its job on Ctrl-C; a kill of setup alone never reaches
    it, so it is told here, and given the time to say so to the coordinator."""
    child.send_signal(signal.SIGINT)
    try:
        child.communicate(timeout=TAKE_BACK_S)
    except subprocess.TimeoutExpired:
        child.kill()
        child.communicate()


def prove(target: str, say: Any) -> None:
    """A real job through the real queue, in a scratch project; nothing of it stays."""
    from mulebox.client import setup  # which imports this module
    with tempfile.TemporaryDirectory(prefix="mulebox-setup-") as folder:
        Path(folder, ".mulebox.yml").write_text(
            f"project: {CHECK_PROJECT}\njobs:\n  check: uname -sr\n", encoding="utf-8")
        Path(folder, "client.toml").write_text(f'coordinator = "{target}"\n', encoding="utf-8")
        Path(folder, ".gitignore").write_text("client.toml\n", encoding="utf-8")
        _git(folder, "init", "-q")
        _git(folder, "add", "-A")
        _git(folder, "commit", "-q", "-m", "check")
        env = {**os.environ, "MULEBOX_CONFIG": str(Path(folder, "client.toml"))}
        child = subprocess.Popen([*_this_mulebox(), "check", "--again"], cwd=folder, env=env,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            _, err = child.communicate()
        except KeyboardInterrupt:  # also a kill (setup_commands.py): the job leaves the line
            _take_back(child)
            raise setup.SetupError("stopped; its first job was taken back") from None
    if child.returncode != 0:
        raise setup.SetupError(f"the first job did not pass (exit {child.returncode}):\n{err}")
    say("a first job passed")
    ssh.run_remote(target, [setup.PROGRAM, "project-home", "reset", CHECK_PROJECT, "--yes"],
                   timeout_s=setup.LOGIN_TIMEOUT_S, connect_timeout_s=setup.CONNECT_S)
