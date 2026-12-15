"""The started hook script, run by sh for real: it fails closed when mulebox fails."""

import shutil
import subprocess
import sys
import time

import pytest

from mulebox.runners import layout


@pytest.fixture
def script(tmp_path):
    def make(code):
        home = tmp_path / "home"
        (home / ".mulebox" / "bin").mkdir(parents=True, exist_ok=True)
        fake = home / ".mulebox" / "bin" / "mulebox"
        fake.write_text(f"#!/bin/sh\nexit {code}\n")
        fake.chmod(0o755)
        path = tmp_path / "started.sh"
        path.write_text(layout.STARTED_SCRIPT)
        return path, {"HOME": str(home), "PATH": "/usr/bin:/bin"}
    return make


# macOS kills a copied system shell as it starts, so a fake Runner.Worker runs only on Linux.
linux_only = pytest.mark.skipif(sys.platform != "linux", reason="a copied /bin/sh runs on Linux")


def test_an_admitted_job_goes_on(script):
    path, env = script(0)
    assert subprocess.run(["/bin/sh", str(path)], env=env, timeout=10).returncode == 0


def test_an_admitted_job_gets_mulebox_on_its_path(script, tmp_path):
    path, env = script(0)
    github_path = tmp_path / "add_path"
    github_path.write_text("")
    env = {**env, "GITHUB_PATH": str(github_path)}
    assert subprocess.run(["/bin/sh", "-e", str(path)], env=env, timeout=10).returncode == 0
    assert github_path.read_text() == f"{env['HOME']}/.mulebox/bin\n"


def test_a_path_file_it_cannot_write_never_fails_the_job(script, tmp_path):
    path, env = script(0)
    env = {**env, "GITHUB_PATH": str(tmp_path / "missing" / "add_path")}
    assert subprocess.run(["/bin/sh", "-e", str(path)], env=env, timeout=10,
                          stderr=subprocess.DEVNULL).returncode == 0


def test_a_refused_job_gets_no_path(script, tmp_path):
    path, env = script(1)
    github_path = tmp_path / "add_path"
    github_path.write_text("")
    env = {**env, "GITHUB_PATH": str(github_path)}
    subprocess.run(["/bin/sh", "-c", f"/bin/sh {path} & sleep 1; kill $! 2>/dev/null"], env=env,
                   timeout=10)
    assert github_path.read_text() == ""


def test_a_failure_kills_a_parent_that_is_the_runner_s_worker(script, tmp_path):
    path, env = script(1)
    worker = tmp_path / "bin" / "Runner.Worker"  # a shell under the runner's process name
    worker.parent.mkdir()
    shutil.copy("/bin/sh", worker)
    parent = subprocess.Popen([str(worker), "-c", f"/bin/sh {path}; sleep 30"], env=env)
    assert parent.wait(timeout=10) == -9  # killed before its next step


@linux_only
def test_a_job_github_cancelled_is_let_end(script, tmp_path):
    """GitHub cancelled the job while it waited: its runner process is ending it, and a kill
    would keep the runner from its next job for GitHub's 5 minutes."""
    path, env = script(layout.CANCELLED_EXIT)
    worker = tmp_path / "bin" / "Runner.Worker"
    worker.parent.mkdir()
    shutil.copy("/bin/sh", worker)
    parent = subprocess.Popen([str(worker), "-c", f"/bin/sh -e {path}; exit $(( $? + 6 ))"],
                              env=env)
    assert parent.wait(timeout=10) == 7  # the script failed (1), and its parent lived on


@linux_only
def test_under_bash_e_a_failure_still_kills(script, tmp_path):
    """The runner runs the hook as `bash -e`: a failure must not end the script early."""
    path, env = script(1)
    worker = tmp_path / "bin" / "Runner.Worker"
    worker.parent.mkdir()
    shutil.copy("/bin/sh", worker)
    parent = subprocess.Popen([str(worker), "-c", f"/bin/sh -e {path}; sleep 30"], env=env)
    assert parent.wait(timeout=10) == -9


def test_a_failure_under_an_unknown_parent_waits_it_out(script):
    """Not sure the parent is the job's: the script holds while it lives, then ends."""
    path, env = script(1)
    parent = subprocess.Popen(["/bin/sh", "-c", f"/bin/sh {path} & echo $!; sleep 3"], env=env,
                              stdout=subprocess.PIPE, text=True)
    child = int(parent.stdout.readline())
    time.sleep(1)
    assert _alive(child)  # held while its parent lives
    parent.wait(timeout=10)
    deadline = time.monotonic() + 10
    while _alive(child) and time.monotonic() < deadline:
        time.sleep(0.2)
    assert not _alive(child)  # and gone with it


def _alive(pid):
    proc = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True)
    return proc.returncode == 0 and not proc.stdout.strip().startswith("Z")
