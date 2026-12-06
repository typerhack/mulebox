"""`doctor` says which ssh key exchange the node and the dev machine agree on."""

import subprocess

from mulebox.client import ssh_kex
from mulebox.client.doctor import OK, WARN


KNOWN = "curve25519-sha256\nsntrup761x25519-sha512@openssh.com\nmlkem768x25519-sha256\n"


def _ssh_says(monkeypatch, stderr: bytes, calls: list | None = None, code: int = 0,
              known: str = KNOWN) -> None:
    def run(argv, **_kwargs):
        if argv[1:] == ["-Q", "kex"]:
            return subprocess.CompletedProcess(argv, 0, known, "")
        if calls is not None:
            calls.append(argv)
        return subprocess.CompletedProcess(argv, code, b"", stderr)
    monkeypatch.setattr(ssh_kex.subprocess, "run", run)


def test_a_post_quantum_exchange_is_ok(monkeypatch):
    calls: list = []
    _ssh_says(monkeypatch, b"debug1: kex: algorithm: sntrup761x25519-sha512@openssh.com\n", calls)
    [found] = ssh_kex.findings("build-1", 10)
    assert found.level == OK and "sntrup761x25519" in found.text
    argv = calls[0]
    assert "-v" in argv and "ControlPath=none" in argv and argv[-2:] == ["build-1", "true"]
    assert not any("KexAlgorithms" in part for part in argv)  # the user's settings stay


def test_a_classical_exchange_warns_with_the_fix(monkeypatch):
    _ssh_says(monkeypatch, b"debug1: kex: algorithm: ecdh-sha2-nistp256\n"
                           b"debug1: kex: host key algorithm: ssh-ed25519\n")
    [found] = ssh_kex.findings("build-1", 10)
    assert found.level == WARN
    assert "ecdh-sha2-nistp256" in found.text and "Host build-1" in found.text
    assert "For the owner:" in found.text
    assert "KexAlgorithms ^mlkem768x25519-sha256,sntrup761x25519-sha512@openssh.com" in found.text


def test_the_suggested_line_names_only_what_this_ssh_knows(monkeypatch):
    _ssh_says(monkeypatch, b"debug1: kex: algorithm: ecdh-sha2-nistp256\n",
              known="curve25519-sha256\nsntrup761x25519-sha512@openssh.com\n")  # OpenSSH 9.0 to 9.8
    [found] = ssh_kex.findings("build-1", 10)
    assert "KexAlgorithms ^sntrup761x25519-sha512@openssh.com`" in found.text
    assert "mlkem" not in found.text


def test_an_ssh_without_any_says_to_upgrade(monkeypatch):
    _ssh_says(monkeypatch, b"debug1: kex: algorithm: ecdh-sha2-nistp256\n",
              known="curve25519-sha256\n")
    [found] = ssh_kex.findings("build-1", 10)
    assert "KexAlgorithms" not in found.text and "upgrade OpenSSH here" in found.text


def test_through_a_jump_host_the_nodes_exchange_counts(monkeypatch):
    _ssh_says(monkeypatch, b"debug1: kex: algorithm: mlkem768x25519-sha256\n"   # the jump host
                           b"debug1: kex: algorithm: ecdh-sha2-nistp256\n")     # the node
    [found] = ssh_kex.findings("build-1", 10)
    assert found.level == WARN and "ecdh-sha2-nistp256" in found.text


def test_a_connection_that_failed_says_nothing(monkeypatch):
    _ssh_says(monkeypatch, b"debug1: kex: algorithm: mlkem768x25519-sha256\n", code=255)
    assert ssh_kex.findings("build-1", 10) == []


def test_nothing_said_when_ssh_cannot_tell(monkeypatch):
    _ssh_says(monkeypatch, b"ssh: connect to host build-1 port 22: Connection refused\n")
    assert ssh_kex.findings("build-1", 10) == []


def test_nothing_said_when_ssh_cannot_run(monkeypatch):
    def run(argv, **_kwargs):
        raise OSError("no ssh")
    monkeypatch.setattr(ssh_kex.subprocess, "run", run)
    assert ssh_kex.findings("build-1", 10) == []
