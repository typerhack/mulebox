"""What `mulebox-link call` says about itself (common/relay_call.py)."""

from __future__ import annotations

import pytest

from mulebox.common import relay_call, ssh


def test_its_last_own_line_is_read_with_its_code():
    stderr = (b"mulebox: error from the node\n"
              b"mulebox-link: this device was revoked [remote.revoked]\n")
    assert relay_call.said(stderr) == ("this device was revoked", "remote.revoked")
    assert relay_call.said(b"mulebox: error only the node's\n") is None
    assert relay_call.said(b"mulebox-link: no code here\n") == ("no code here", None)
    # The node's own output that only looks like the link's is not taken for it.
    assert relay_call.said(b"mulebox-link: example [remote.revoked]\nmulebox: error x\n") is None


def test_out_of_reach_is_unavailable_and_a_refusal_is_not():
    with pytest.raises(ssh.SSHUnavailable) as gone:
        relay_call.raise_said(b"mulebox-link: the relay did not answer [relay.unreachable]\n",
                              ssh.SSHUnavailable)
    assert gone.value.error_code == "relay.unreachable"
    with pytest.raises(relay_call.RelayRefused) as refused:
        relay_call.raise_said(b"mulebox-link: not this project [remote.project_not_allowed]\n",
                              ssh.SSHUnavailable)
    assert refused.value.error_code == "remote.project_not_allowed"
    relay_call.raise_said(b"", ssh.SSHUnavailable)  # nothing of its own: nothing raised


def test_over_ssh_a_line_that_looks_like_the_links_is_the_nodes(tmp_path, monkeypatch):
    fake = tmp_path / "ssh"
    fake.write_text("#!/bin/sh\ncat >/dev/null\n"
                    "echo 'mulebox-link: example [remote.revoked]' >&2\nexit 1\n")
    fake.chmod(0o755)
    monkeypatch.setattr(ssh, "SSH_BINARY", str(fake))
    result = ssh.run_remote("build-1", ["true"], stdin=b"", check=False)
    assert result.exit_code == 1  # returned as the node's, not raised as a revocation


def test_a_link_ended_by_a_signal_is_out_of_reach_and_an_exit_alone_is_not():
    with pytest.raises(ssh.SSHUnavailable, match="signal 9"):
        relay_call.raise_said(b"", ssh.SSHUnavailable, -9)
    relay_call.raise_said(b"", ssh.SSHUnavailable, 1)  # the node's own exit: for the caller to read
