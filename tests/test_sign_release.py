"""The parts of tools/sign_release.py that need no network: asset names, archives, the manifest."""

import hashlib
import importlib.util
import io
import json
import tarfile
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "sign_release", Path(__file__).parent.parent / "tools" / "sign_release.py")
sign_release = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(sign_release)


def _archive(members: dict[str, bytes]) -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as tar:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return out.getvalue()


def test_only_this_versions_binaries_are_assets():
    assert sign_release.asset("mulebox-gateway-1.76.0-x86_64-unknown-linux-musl.tar.gz",
                              "1.76.0") == ("mulebox-gateway", "x86_64-unknown-linux-musl")
    assert sign_release.asset("mulebox-gateway-upgrade-1.76.0-aarch64-apple-darwin.tar.gz",
                              "1.76.0") == ("mulebox-gateway-upgrade", "aarch64-apple-darwin")
    for other in ("mulebox-gateway-1.75.0-x86_64-unknown-linux-musl.tar.gz",
                  "mulebox-gateway-1.76.0-x86_64-unknown-linux-musl.tar.gz.sha256",
                  "mulebox-1.76.0-manifest.json", "../x-1.76.0-a-b.tar.gz"):
        assert sign_release.asset(other, "1.76.0") is None


def test_an_archive_must_hold_exactly_its_one_program():
    assert sign_release.plain_binary(_archive({"mulebox-gateway": b"elf"}),
                                     "mulebox-gateway") == b"elf"
    for members in ({"other": b"x"}, {"mulebox-gateway": b"x", "extra": b"y"}):
        with pytest.raises(ValueError):
            sign_release.plain_binary(_archive(members), "mulebox-gateway")


def test_the_manifest_names_each_plain_binary_in_order():
    body = json.loads(sign_release.manifest("1.76.0", "a" * 40, [
        ("mulebox-link", "x86_64-apple-darwin", b"b"),
        ("mulebox-gateway", "x86_64-unknown-linux-musl", b"a")]))
    assert body["tag"] == "v1.76.0" and body["format"] == 1
    assert [e["program"] for e in body["files"]] == ["mulebox-gateway", "mulebox-link"]
    assert body["files"][0]["sha256"] == hashlib.sha256(b"a").hexdigest()
    with pytest.raises(ValueError):
        sign_release.manifest("1.76.0", "not a commit", [])


def test_the_rust_tests_read_what_this_writes():
    fixture = (Path(__file__).parent.parent / "crates" / "mulebox-release" / "tests" / "data"
               / "manifest-from-python.json")
    assert fixture.read_bytes() == sign_release.manifest("1.76.0", "a" * 40, [
        ("mulebox-gateway", "x86_64-unknown-linux-musl", b"gateway"),
        ("mulebox-gateway-upgrade", "x86_64-unknown-linux-musl", b"upgrader")])


def test_only_a_whole_release_is_signed():
    every = {(p, t) for p in sign_release.PROGRAMS for t in sign_release.TARGETS}
    assert sign_release.missing(every) == []
    assert sign_release.missing(every - {("mulebox-link", "x86_64-apple-darwin")}) == [
        "mulebox-link for x86_64-apple-darwin"]


def test_the_targets_are_the_ones_binaries_yml_builds():
    from mulebox.common import rust_release
    assert set(sign_release.TARGETS) == set(rust_release.TARGETS.values())
    workflow = (Path(__file__).parent.parent / ".github" / "workflows" / "binaries.yml").read_text()
    for program in sign_release.PROGRAMS:
        assert program in workflow
    assert f'-eq {len(sign_release.PROGRAMS) * len(sign_release.TARGETS)}' in workflow
