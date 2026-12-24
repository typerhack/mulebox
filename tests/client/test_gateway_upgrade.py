"""setup's step that upgrades the gateway's service (client/gateway_upgrade.py), on a stand-in
node and release; the signature itself is mulebox-link's (crates/mulebox-release's tests)."""

import hashlib
import json
import os
import subprocess
from pathlib import Path

import pytest

from mulebox.client import gateway_upgrade, setup_rust
from mulebox.common import ssh
from mulebox.common.rust_release import NoRelease, ReleaseError

TARGET = "x86_64-unknown-linux-musl"
UPGRADER = b"the upgrader"
MANIFEST = {"version": "1.76.0", "files": [
    {"program": "mulebox-gateway-upgrade", "target": TARGET,
     "sha256": hashlib.sha256(UPGRADER).hexdigest()}]}


class Node:
    def __init__(self, **state):
        self.state = {"user": "alice", "home": "/home/alice", **state}
        self.staged, self.ran = {}, []

    def on_node(self, target, script):
        if "uname" in script:
            return "Linux\nx86_64"
        if "id -un" in script:
            return "\n".join(f"{k}={v}" for k, v in self.state.items())
        return ""

    def run_with_file(self, target, argv, file, **_):
        self.staged[Path(file).name] = Path(file).read_bytes()
        return ssh.RemoteResult(0, b"", b"")

    def run_remote(self, target, argv, **_):
        self.ran.append(argv)
        return ssh.RemoteResult(0, b"mulebox-gateway-upgrade: upgraded: 1.75.0 -> 1.76.0\n", b"")


@pytest.fixture
def node(monkeypatch):
    found = Node(gateway_installed="yes", running="mulebox-gateway 1.75.0")
    monkeypatch.setattr(setup_rust, "on_node", found.on_node)
    monkeypatch.setattr(gateway_upgrade.sshio, "run_with_file", found.run_with_file)
    monkeypatch.setattr(gateway_upgrade.ssh, "run_remote", found.run_remote)
    monkeypatch.setattr(gateway_upgrade, "verified", lambda m, s, link: MANIFEST)
    monkeypatch.setattr(setup_rust, "obtain", lambda *a, **k: UPGRADER)
    return found


def _run(get=lambda url: b"signed bytes"):
    said = []
    done = gateway_upgrade.run("build-1", said.append, "1.76.0", Path("/x/mulebox-link"), get=get)
    return done, said


def test_nothing_where_the_service_is_not_set_up_or_newer(node):
    node.state.pop("gateway_installed")
    assert _run()[0] == "not set up"
    node.state.update(gateway_installed="yes", running="mulebox-gateway 1.80.0", upgrader="yes")
    done, said = _run()
    assert done == "newer" and "upgrade mulebox" in said[-1]
    assert node.ran == [] and node.staged == {}


def test_the_same_version_still_runs_the_upgrader_to_finish_a_stopped_run(node, monkeypatch):
    node.state.update(running="mulebox-gateway 1.76.0", upgrader="yes")
    monkeypatch.setattr(gateway_upgrade.ssh, "run_remote", lambda *a, **k: ssh.RemoteResult(
        0, b"mulebox-gateway-upgrade: already: 1.76.0\n", b""))
    assert _run()[0] == "current"


def test_a_release_not_signed_yet_leaves_the_service_as_it_is(node):
    def get(url):
        raise NoRelease(url)
    done, said = _run(get)
    assert done == "unsigned" and "no signed manifest yet" in said[0]


def test_without_the_upgrader_the_owner_gets_the_one_time_line(node):
    done, said = _run()
    assert done == "needs the one-time line" and node.ran == []
    assert set(node.staged) == {"manifest.json", "manifest.sig", "mulebox-gateway-upgrade"}
    line = said[-1]
    assert MANIFEST["files"][0]["sha256"] in line and "--setup alice" in line
    assert line.index("sha256sum -c") < line.index("install -o root")


def test_with_the_upgrader_it_upgrades_with_no_password(node):
    node.state["upgrader"] = "yes"
    done, said = _run()
    assert done == "upgraded"
    assert node.ran == [["sudo", "-n", "/usr/local/sbin/mulebox-gateway-upgrade"]]
    assert said[-1] == "the gateway: upgraded: 1.75.0 -> 1.76.0"


def test_the_first_run_after_2fa_setup_names_the_version_it_found_and_no_service(node, monkeypatch):
    node.state["upgrader"] = "yes"
    monkeypatch.setattr(gateway_upgrade.ssh, "run_remote", lambda *a, **k: ssh.RemoteResult(
        0, b"mulebox-gateway-upgrade: upgraded: mulebox-gateway before -> 1.76.0\n", b""))
    done, said = _run()
    assert done == "upgraded"
    assert said[-1] == "the gateway: upgraded: mulebox-gateway 1.75.0 -> 1.76.0"
    node.state["running"] = "mulebox-gateway 1.76.0"
    assert _run()[1][-1] == "the gateway: already: mulebox-gateway 1.76.0"


def test_an_upgrader_not_the_one_the_manifest_names_is_never_staged(node, monkeypatch):
    monkeypatch.setattr(setup_rust, "obtain", lambda *a, **k: b"something else")
    with pytest.raises(ReleaseError):
        _run()
    assert node.staged == {}


LINK = Path(__file__).resolve().parents[2] / "target" / "debug" / "mulebox-link"


@pytest.mark.skipif(not os.access(LINK, os.X_OK), reason="mulebox-link is not built here")
def test_mulebox_link_refuses_a_manifest_it_did_not_see_signed():
    manifest = json.dumps({"format": 1, "version": "1.76.0", "tag": "v1.76.0",
                           "commit": "a" * 40, "files": []}).encode()
    sig = b"mulebox-release-signature 1\nkey cbcce507a0af1ace\nsig " + b"00" * 64 + b"\n"
    with pytest.raises(ReleaseError):
        gateway_upgrade.verified(manifest, sig, LINK)
    with pytest.raises(ReleaseError):
        gateway_upgrade.verified(manifest, b"not a signature", LINK)
    assert subprocess.run([str(LINK), "--version"], capture_output=True).returncode == 0


def test_a_current_gateway_without_the_upgrader_still_gets_the_line(node):
    node.state["running"] = "mulebox-gateway 1.76.0"
    assert _run()[0] == "needs the one-time line"


def test_a_node_with_slices_alone_has_its_service_upgraded_too(node, monkeypatch):
    node.state.pop("gateway_installed")
    node.state.update(slices="yes", upgrader="yes")
    scripts = []
    plain = node.on_node
    monkeypatch.setattr(setup_rust, "on_node", lambda t, s: scripts.append(s) or plain(t, s))
    done, said = _run()
    assert done == "upgraded" and said[-1].startswith("mulebox-slices: upgraded")
    copied = next(s for s in scripts if "mkdir -p -m 700" in s and "cp " in s)
    assert "mulebox-slices" in copied and "mulebox-gateway\"" not in copied


def test_both_programs_are_staged_where_both_are_installed(node, monkeypatch):
    node.state.update(slices="yes", upgrader="yes")
    scripts = []
    plain = node.on_node
    monkeypatch.setattr(setup_rust, "on_node", lambda t, s: scripts.append(s) or plain(t, s))
    done, said = _run()
    copied = next(s for s in scripts if "mkdir -p -m 700" in s and "cp " in s)
    assert done == "upgraded" and "mulebox-gateway" in copied and "mulebox-slices" in copied
    assert said[-1].startswith("the gateway and mulebox-slices: ")
