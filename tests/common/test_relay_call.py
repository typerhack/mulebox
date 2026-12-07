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
