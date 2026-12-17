"""A job's environment for a unit of mulebox-slices: everything a user unit gave it, in a memfd."""

from __future__ import annotations

import os
import sys

import pytest

from mulebox.worker import slices_env
from mulebox.worker.executor import ExecutorError

WORKER = {"HOME": "/home/alice", "USER": "alice", "PATH": "/usr/bin", "LANG": "C.UTF-8",
          "INVOCATION_ID": "abc", "JOURNAL_STREAM": "8:1", "NOTIFY_SOCKET": "/run/x",
          "LISTEN_FDS": "1", "WATCHDOG_USEC": "5", "MULEBOX_SERVICE": "launchd",
          "MEMORY_PRESSURE_WATCH": "/sys/fs/cgroup/x/memory.pressure",
          "XDG_RUNTIME_DIR": "/run/user/1000"}


def test_the_workers_own_environment_less_what_systemd_gave_its_unit(tmp_path):
    env = slices_env.job_environment({}, WORKER, uid=os.getuid(), run_user=tmp_path)
    for gone in ("INVOCATION_ID", "JOURNAL_STREAM", "NOTIFY_SOCKET", "LISTEN_FDS",
                 "WATCHDOG_USEC", "MULEBOX_SERVICE", "MEMORY_PRESSURE_WATCH"):
        assert gone not in env
    assert env["HOME"] == "/home/alice" and env["LANG"] == "C.UTF-8"
    assert env["XDG_RUNTIME_DIR"] == "/run/user/1000"


def test_the_account_and_the_owners_session_where_the_worker_lacks_them(tmp_path):
    runtime = tmp_path / str(os.getuid())
    runtime.mkdir()
    (runtime / "bus").write_text("")
    env = slices_env.job_environment({}, {}, uid=os.getuid(), run_user=tmp_path)
    assert env["USER"] and env["LOGNAME"] == env["USER"] and env["HOME"] and env["SHELL"]
    assert env["XDG_RUNTIME_DIR"] == str(runtime)
    assert env["DBUS_SESSION_BUS_ADDRESS"] == f"unix:path={runtime}/bus"


def test_no_session_without_the_owners_runtime_folder(tmp_path):
    env = slices_env.job_environment({}, {}, uid=os.getuid(), run_user=tmp_path)
    assert "XDG_RUNTIME_DIR" not in env and "DBUS_SESSION_BUS_ADDRESS" not in env


def test_the_jobs_values_win(tmp_path):
    env = slices_env.job_environment({"PATH": "/opt/node/bin:/usr/bin", "TOKEN": "s3cret"},
                                     WORKER, uid=os.getuid(), run_user=tmp_path)
    assert env["PATH"] == "/opt/node/bin:/usr/bin" and env["TOKEN"] == "s3cret"


def test_a_bad_name_of_the_job_is_refused(tmp_path):
    with pytest.raises(ExecutorError):
        slices_env.job_environment({"A-B": "1"}, {}, run_user=tmp_path)


def test_entries_each_end_with_a_nul():
    assert slices_env.encode({"A": "1", "B": "x=y"}) == b"A=1\0B=x=y\0"


def test_the_launchers_limits_are_checked_first():
    with pytest.raises(ExecutorError, match="names"):
        slices_env.encode({f"V{i}": "" for i in range(513)})
    with pytest.raises(ExecutorError, match="bytes"):
        slices_env.encode({"BIG": "x" * (512 * 1024)})


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="memfd is Linux's")
def test_the_memfd_is_sealed_and_read_from_its_start():
    import fcntl

    fd = slices_env.sealed_memfd(b"A=1\0")
    try:
        seals = fcntl.fcntl(fd, fcntl.F_GET_SEALS)
        for seal in (fcntl.F_SEAL_WRITE, fcntl.F_SEAL_GROW, fcntl.F_SEAL_SHRINK, fcntl.F_SEAL_SEAL):
            assert seals & seal
        assert os.read(fd, 100) == b"A=1\0"
    finally:
        os.close(fd)
