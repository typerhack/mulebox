"""An own ssh connection where the user's shared one cannot be made, as in an agent's sandbox."""

import os
import stat

import pytest

from mulebox.common import ssh, ssh_mux


@pytest.fixture
def fake_ssh(tmp_path, monkeypatch):
    """An ssh whose `-G` prints the given settings and counts its calls."""
    script = tmp_path / "ssh"
    calls = tmp_path / "calls"

    def make(lines):
        body = "\\n".join(lines)
        script.write_text(f'#!/bin/sh\necho x >> "{calls}"\nprintf "{body}\\n"\n')
        script.chmod(script.stat().st_mode | stat.S_IXUSR)
        monkeypatch.setattr(ssh, "SSH_BINARY", str(script))
        ssh_mux.needs_own_connection.cache_clear()
        return str(script)
    yield make
    ssh_mux.needs_own_connection.cache_clear()


def _short_dir():
    """A unix socket path must stay under about 104 bytes; pytest's folders can be longer."""
    folder = f"/tmp/mb-{os.getpid()}-{os.urandom(2).hex()}"
    os.mkdir(folder)
    return folder


def test_a_folder_it_can_write_keeps_the_users_shared_connection(fake_ssh, tmp_path):
    folder = _short_dir()
    try:
        fake_ssh(["controlmaster auto", f"controlpath {folder}/cm-alice@build-1:22"])
        assert "ControlPath=none" not in ssh.ssh_base_argv("build-1")
        assert os.listdir(folder) == []  # the probe socket is gone
    finally:
        os.rmdir(folder)


@pytest.mark.skipif(os.geteuid() == 0, reason="root makes a socket anywhere")
def test_a_folder_it_cannot_write_gets_an_own_connection(fake_ssh, tmp_path):
    """Seen with Codex: its sandbox keeps ~/.ssh read-only, and every mulebox call failed."""
    folder = _short_dir()
    os.chmod(folder, 0o500)
    try:
        fake_ssh(["controlmaster auto", f"controlpath {folder}/cm-alice@build-1:22"])
        argv = ssh.ssh_base_argv("build-1")
        assert argv[-5:] == ["-o", "ControlMaster=no", "-o", "ControlPath=none", "build-1"]
    finally:
        os.chmod(folder, 0o700)
        os.rmdir(folder)


@pytest.mark.parametrize("lines", [["controlmaster false"], ["controlmaster no"],
                                   ["controlmaster auto", "controlpath none"], []])
def test_no_sharing_configured_changes_nothing(fake_ssh, lines):
    fake_ssh(lines)
    assert "ControlPath=none" not in ssh.ssh_base_argv("build-1")


def test_ssh_is_asked_once_per_target(fake_ssh, tmp_path):
    fake_ssh(["controlmaster false"])
    for _ in range(3):
        ssh.ssh_base_argv("build-1")
    ssh.ssh_base_argv("build-2")
    assert (tmp_path / "calls").read_text().count("x") == 2


def test_an_ssh_that_cannot_start_changes_nothing(monkeypatch):
    ssh_mux.needs_own_connection.cache_clear()
    assert ssh_mux.options("/nonexistent/ssh", "build-1") == ()
    ssh_mux.needs_own_connection.cache_clear()
