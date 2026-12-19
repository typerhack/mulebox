"""tools/mac_try.py with stand-in downloads: a release's Mac binaries run before signing."""

import hashlib
import importlib.util
import io
import subprocess
import tarfile
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "mac_try", Path(__file__).parent.parent / "tools" / "mac_try.py")
mac_try = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(mac_try)

TARGET = "x86_64-apple-darwin"


def _archive(folder: Path, name: str, program: str, data: bytes) -> None:
    with tarfile.open(folder / f"{name}.tar.gz", "w:gz") as tar:
        info = tarfile.TarInfo(program)
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))


@pytest.fixture
def release(tmp_path):
    """A release folder with one archive, and a download that copies from it."""
    shelf = tmp_path / "release"
    shelf.mkdir()
    data = b"#!/bin/sh\necho mulebox-link 1.2.3\n"
    _archive(shelf, f"mulebox-link-1.2.3-{TARGET}", "mulebox-link", data)
    work = tmp_path / "work"
    work.mkdir()

    def download(file, into):
        (into / file).write_bytes((shelf / file).read_bytes())
    return work, download, hashlib.sha256(data).hexdigest()


def _ran(monkeypatch, stdout="mulebox-link 1.2.3\n", code=0):
    seen = []

    def run(argv, **_):
        seen.append(argv)
        return subprocess.CompletedProcess(argv, code, stdout, "")
    monkeypatch.setattr(mac_try.subprocess, "run", run)
    return seen


def test_each_binary_is_matched_to_its_digest_and_run_through_rosetta(monkeypatch, release):
    work, download, digest = release
    seen = _ran(monkeypatch)
    fetched = mac_try.try_binaries("v1.2.3", TARGET, {"mulebox-link": digest}, work, download)
    assert fetched > 0
    assert seen == [["arch", "-x86_64", str(work / f"mulebox-link-1.2.3-{TARGET}"), "--version"]]


def test_a_binary_other_than_the_signed_one_is_refused(monkeypatch, release):
    work, download, _ = release
    _ran(monkeypatch)
    with pytest.raises(SystemExit, match="not the binary the build's signed statement names"):
        mac_try.try_binaries("v1.2.3", TARGET, {"mulebox-link": "0" * 64}, work, download)


def test_a_binary_that_does_not_answer_its_version_is_refused(monkeypatch, release):
    work, download, digest = release
    _ran(monkeypatch, stdout="", code=137)
    with pytest.raises(SystemExit, match="does not run on this Mac: exit 137"):
        mac_try.try_binaries("v1.2.3", TARGET, {"mulebox-link": digest}, work, download)
    _ran(monkeypatch, stdout="mulebox-link 1.2.2")
    with pytest.raises(SystemExit, match="does not run on this Mac: mulebox-link 1.2.2"):
        mac_try.try_binaries("v1.2.3", TARGET, {"mulebox-link": digest}, work, download)


def test_an_apple_chip_binary_runs_natively():
    assert mac_try.ARCH["aarch64-apple-darwin"] == []
    assert mac_try.is_mac("aarch64-apple-darwin") and not mac_try.is_mac("x86_64-unknown-linux-musl")


def test_signing_needs_an_apple_chip_mac_with_rosetta(monkeypatch):
    monkeypatch.setattr(mac_try.platform, "system", lambda: "Linux")
    assert "needs a Mac with an Apple chip" in mac_try.can_run_here()
    monkeypatch.setattr(mac_try.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(mac_try.platform, "machine", lambda: "arm64")
    _ran(monkeypatch, code=1)
    assert mac_try.can_run_here() == mac_try.NO_ROSETTA
    _ran(monkeypatch)
    assert mac_try.can_run_here() is None
