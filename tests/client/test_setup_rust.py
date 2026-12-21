"""`mulebox setup`'s step for the Rust programs, with a stand-in for the release, cargo and ssh:
the right build in the right folder, checked first, and setup goes on when one is missing."""

import hashlib
import io
import os
import re
import subprocess
import tarfile
from pathlib import Path

import pytest

from mulebox.client import rust_build, setup_rust
from mulebox.common import rust_release, ssh
from mulebox.common.rust_release import Asset, NoRelease

VERSION = "1.68.0"


def program(name: str, version: str = VERSION) -> bytes:
    """A stand-in binary: a script printing its version line, as the real ones do."""
    return f"#!/bin/sh\necho '{name} {version}'\n".encode()


def packed(name: str, body: bytes) -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as tar:
        info = tarfile.TarInfo(name)
        info.size, info.mode = len(body), 0o755
        tar.addfile(info, io.BytesIO(body))
    return out.getvalue()


def release(*assets: Asset, bad_sha: bool = False):
    files = {}
    for asset in assets:
        archive = packed(asset.name, program(asset.name, asset.version))
        sha = "0" * 64 if bad_sha else hashlib.sha256(archive).hexdigest()
        files[asset.url] = archive
        files[f"{asset.url}.sha256"] = f"{sha}  {asset.file}\n".encode()

    def get(url):
        if url not in files:
            raise NoRelease(f"{url} does not exist")
        return files[url]
    return get


class NoCargo:
    @staticmethod
    def why_not(target):
        return "cargo is not installed here (https://rustup.rs)"

    @staticmethod
    def build(name, target):
        raise AssertionError("not built")


class Cargo:
    def __init__(self, folder: Path):
        self.folder, self.built = folder, []

    def why_not(self, target):
        return None

    def build(self, name, target):
        self.built.append((name, target))
        path = self.folder / name
        path.write_bytes(program(name))
        return path


HERE = rust_release.target_of(os.uname().sysname, os.uname().machine)
LINUX = "x86_64-unknown-linux-musl"


def test_a_released_program_is_checked_and_put_here(tmp_path):
    said = []
    get = release(Asset("mulebox-link", VERSION, HERE))
    assert setup_rust.for_here(said.append, VERSION, tmp_path, get=get) == ["mulebox-link"]
    path = tmp_path / ".mulebox" / "bin" / "mulebox-link"
    assert path.stat().st_mode & 0o777 == 0o755
    assert subprocess.run([path, "--version"], capture_output=True, text=True).stdout.strip() \
        == f"mulebox-link {VERSION}"
    assert said == [f"mulebox-link {VERSION} is in ~/.mulebox/bin/ here"]
    # Run again, the program there is this version: nothing is downloaded.
    assert setup_rust.for_here(said.append, VERSION, tmp_path, get=release()) == ["mulebox-link"]


def test_a_program_failing_its_check_is_never_written(tmp_path):
    said = []
    get = release(Asset("mulebox-link", VERSION, HERE), bad_sha=True)
    assert setup_rust.for_here(said.append, VERSION, tmp_path, get=get, builder=Cargo(tmp_path)) \
        == []
    assert not (tmp_path / ".mulebox" / "bin" / "mulebox-link").exists()
    assert "SHA-256" in said[0]


def test_with_no_release_cargo_builds_it(tmp_path):
    said = []
    cargo = Cargo(tmp_path)
    assert setup_rust.obtain("mulebox-link", HERE, VERSION, said.append, get=release(),
                             builder=cargo) == program("mulebox-link")
    assert cargo.built == [("mulebox-link", HERE)]
    assert "building it with cargo" in said[0]


def test_with_no_release_and_no_cargo_it_says_what_is_missing():
    said = []
    assert setup_rust.obtain("mulebox-gateway", LINUX, VERSION, said.append, get=release(),
                             builder=NoCargo) is None
    assert "no release on GitHub yet" in said[0] and "cargo is not installed" in said[0]
    assert "cargo build --release --locked -p mulebox-gateway" in said[0]


class Node:
    """The node over ssh: `uname`, the version of what is in ~/.mulebox/bin, and a sent file."""

    def __init__(self, system="Linux\nx86_64", has=""):
        self.system, self.has, self.sent = system, has, None

    def run_remote(self, target, argv, **_):
        script = argv[-1]
        out = self.system if script.startswith("uname") else self.has
        return ssh.RemoteResult(0, out.encode(), b"")

    def run_with_file(self, target, argv, source, **_):
        name = re.search(r'/(mulebox-[a-z-]+)" --version', argv[-1]).group(1)
        self.sent = {**(self.sent or {}), name: source.read_bytes()}
        return ssh.RemoteResult(0, f"{name} {VERSION}\n".encode(), b"")


@pytest.fixture
def node(monkeypatch):
    stand_in = Node()
    monkeypatch.setattr(setup_rust.ssh, "run_remote", stand_in.run_remote)
    monkeypatch.setattr(setup_rust.sshio, "run_with_file", stand_in.run_with_file)
    return stand_in


def test_the_node_gets_the_build_for_its_system_and_chip(node):
    said = []
    names = ("mulebox-gateway", "mulebox-link", "mulebox-slices")
    get = release(*(Asset(name, VERSION, LINUX) for name in names))
    assert setup_rust.for_node("build-1", said.append, VERSION, get=get) == list(names)
    assert node.sent == {name: program(name) for name in names}
    assert said == [f"{name} {VERSION} is in ~/.mulebox/bin/ on build-1" for name in names]


def test_a_mac_node_gets_no_slices_service_which_is_linux_only(node):
    node.system = "Darwin\narm64"
    get = release(Asset("mulebox-gateway", VERSION, "aarch64-apple-darwin"),
                  Asset("mulebox-link", VERSION, "aarch64-apple-darwin"))
    assert setup_rust.for_node("build-1", print, VERSION, get=get) == ["mulebox-gateway",
                                                                      "mulebox-link"]
    assert list(node.sent) == ["mulebox-gateway", "mulebox-link"]


def test_the_node_keeps_a_program_of_this_version(node):
    node.has = f"mulebox-gateway {VERSION}"
    # mulebox-link and mulebox-slices are not there and has no release here: said missing, never built in a test
    assert setup_rust.for_node("build-1", print, VERSION, get=release(),
                               builder=NoCargo) == ["mulebox-gateway"]
    assert node.sent is None


def test_a_node_with_no_build_is_said(node):
    node.system = "SunOS\nsparc"
    said = []
    assert setup_rust.for_node("build-1", said.append, VERSION, get=release()) == []
    assert "no mulebox-gateway" in said[0]


def test_setup_goes_on_when_nothing_could_be_had(node, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(setup_rust.Path, "home", lambda: tmp_path)
    said = []
    assert setup_rust.run("build-1", said.append, VERSION, get=release(), builder=NoCargo) == []
    assert len(said) == 4 and all("missing" in line for line in said)  # node's 3, the dev link


def test_an_ssh_failure_is_said_not_raised(monkeypatch, tmp_path):
    def down(*a, **k):
        raise ssh.SSHUnavailable("no route")
    monkeypatch.setattr(setup_rust.ssh, "run_remote", down)
    monkeypatch.setattr(setup_rust.Path, "home", lambda: tmp_path)
    said = []
    setup_rust.run("build-1", said.append, VERSION, get=release(), builder=NoCargo)
    assert "no route" in said[0]


def test_cargo_builds_only_from_a_checkout_for_a_target_it_has(tmp_path):
    def rustc(argv, **_):
        out = {"rustc": "host: aarch64-apple-darwin\n", "rustup": "aarch64-apple-darwin\n"}
        return subprocess.CompletedProcess(argv, 0, out[argv[0]], "")

    def cargo(name):
        return "/usr/bin/cargo"
    assert "not a checkout" in rust_build.why_not(LINUX, tmp_path, rustc, cargo)
    (tmp_path / "Cargo.toml").write_text("")
    (tmp_path / "crates").mkdir()
    assert rust_build.why_not("aarch64-apple-darwin", tmp_path, rustc, cargo) is None
    assert "rustup target add" in rust_build.why_not(LINUX, tmp_path, rustc, cargo)
    assert "cargo is not installed" in rust_build.why_not(LINUX, tmp_path, rustc, lambda n: None)


def test_a_failed_cargo_build_says_its_last_lines(tmp_path):
    def cargo(argv, **_):
        assert argv[:4] == ["cargo", "build", "--release", "--locked"]
        return subprocess.CompletedProcess(argv, 101, "", "error: linker `cc` not found\n")
    with pytest.raises(rust_release.ReleaseError, match="linker"):
        rust_build.build("mulebox-gateway", LINUX, tmp_path, cargo)
