"""The gateway's files for an upgrade in line (client/upgrade_rust.py, M32.6)."""

import hashlib
from pathlib import Path

import pytest

from mulebox.client import upgrade_rust
from mulebox.common.rust_release import NoRelease

BUILT = "x86_64-unknown-linux-musl"
BODIES = {"mulebox-gateway": b"gateway", "mulebox-gateway-upgrade": b"upgrader"}


@pytest.fixture
def node(monkeypatch):
    state = {"gateway_installed": "yes"}
    monkeypatch.setattr(upgrade_rust.gateway_upgrade, "node_state", lambda target: state)
    monkeypatch.setattr(upgrade_rust.setup_rust, "node_target", lambda target: BUILT)
    manifest = {"version": "9.9.9", "files": [
        {"program": name, "target": BUILT, "sha256": hashlib.sha256(body).hexdigest()}
        for name, body in BODIES.items()]}
    monkeypatch.setattr(upgrade_rust.gateway_upgrade, "verified", lambda m, s, link: manifest)
    monkeypatch.setattr(upgrade_rust.rust_release, "fetch", lambda asset, get: BODIES[asset.name])
    return state


def gather(get=lambda url: b"signed"):
    said = []
    return upgrade_rust.gather("build-1", "9.9.9", said.append, Path("/link"), get=get), said


def test_a_signed_release_sends_the_gateway_with_the_upgrade(node):
    files, said = gather()
    assert set(files) == {"manifest.json", "manifest.sig", *BODIES}
    assert said == ["the gateway 9.9.9 goes with the upgrade, checked against the signed release"]


def test_nothing_without_a_signed_release_or_a_gateway_service(node):
    def unreleased(url):
        raise NoRelease("no release")
    files, said = gather(unreleased)
    assert files == {} and "no signed release" in said[0]
    node["gateway_installed"] = "no"
    assert gather()[0] == {}


def test_a_program_the_manifest_does_not_name_sends_nothing(node, monkeypatch):
    monkeypatch.setattr(upgrade_rust.rust_release, "fetch", lambda asset, get: b"something else")
    files, said = gather()
    assert files == {} and "is not the one release 9.9.9 names" in said[0]
