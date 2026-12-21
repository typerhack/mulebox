"""A signed release fetched and checked by the node itself (worker/release_fetch.py, M27.20), with
a stand-in GitHub and a stand-in `mulebox-link verify-release`: every check, in its order."""

import hashlib
import io
import json
import tarfile
import zipfile

import pytest

from mulebox.common.rust_release import NoRelease
from mulebox.worker import release_fetch as rf

V = "1.158.0"
TARGET = "x86_64-unknown-linux-musl"
LOCK = b"pyyaml==6.0.3 --hash=sha256:" + b"1" * 64 + b"\n"


def _sha(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def wheel(version=V, lock=LOCK, meta_version=None) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr(f"mulebox-{version}.dist-info/METADATA",
                         f"Metadata-Version: 2.4\nName: mulebox\nVersion: {meta_version or version}\n")
        for name in ("install.sh", "venv.sh", "node.toml.example"):
            archive.writestr(f"mulebox/machine/{name}", f"# {name}\n")
        archive.writestr("mulebox/machine/requirements.lock", lock)
    return out.getvalue()


def archive(name: str, body: bytes) -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as tar:
        info = tarfile.TarInfo(name)
        info.size = len(body)
        tar.addfile(info, io.BytesIO(body))
    return out.getvalue()


class GitHub:
    """A release's files by address, and a manifest made from them unless one is given."""

    def __init__(self, version=V, wheel_bytes=None, manifest=None, lock=LOCK):
        self.wheel = wheel_bytes if wheel_bytes is not None else wheel(version)
        programs = {"mulebox-gateway": b"gateway", "mulebox-gateway-upgrade": b"upgrader"}
        self.files = {rf.wheel_name(V): self.wheel}
        entries = [{"program": "mulebox", "target": "py3-none-any", "sha256": _sha(self.wheel)},
                   {"program": "mulebox", "target": "requirements", "sha256": _sha(lock)}]
        for name, body in programs.items():
            packed = archive(name, body)
            file = f"{name}-{V}-{TARGET}.tar.gz"
            self.files[file] = packed
            self.files[file + ".sha256"] = f"{_sha(packed)}  {file}\n".encode()
            entries.append({"program": name, "target": TARGET, "sha256": _sha(body)})
        self.manifest = manifest or {"format": 1, "version": version, "tag": f"v{version}",
                                     "commit": "a" * 40, "files": entries}
        self.files[f"mulebox-{V}-manifest.json"] = json.dumps(self.manifest).encode()
        self.files[f"mulebox-{V}-manifest.json.sig"] = b"signature"
        self.asked = []

    def get(self, address, most):
        name = address.rsplit("/", 1)[1]
        self.asked.append((name, most))
        if name not in self.files:
            raise NoRelease(f"{address} does not exist")
        return self.files[name]


@pytest.fixture
def link(tmp_path):
    """A stand-in mulebox-link: prints the manifest when the signature is "signature"."""
    path = tmp_path / "mulebox-link"
    path.write_text('#!/bin/sh\n[ "$(cat "$3")" = signature ] || { echo bad signature >&2; '
                    'exit 1; }\ncat "$2"\n')
    path.chmod(0o755)
    return path


def test_a_signed_release_makes_the_bundle_a_dev_machine_sends(link, tmp_path):
    hub = GitHub()
    got = rf.fetch(V, TARGET, ["mulebox-gateway"], link, hub.get)
    assert got[rf.wheel_name(V)] == hub.wheel and got["requirements.lock"] == LOCK
    assert got["rust/mulebox-gateway"] == b"gateway"
    assert got["rust/mulebox-gateway-upgrade"] == b"upgrader"
    assert {"install.sh", "venv.sh", "node.toml.example", "rust/manifest.json",
            "rust/manifest.sig"} <= set(got)
    assert hub.asked[0] == (f"mulebox-{V}-manifest.json", rf.MANIFEST_MAX)  # signature first
    folder = tmp_path / "bundle"
    folder.mkdir()
    rf.write(folder, got)
    assert (folder / "install.sh").stat().st_mode & 0o111
    assert (folder / "rust" / "mulebox-gateway").read_bytes() == b"gateway"


def test_a_node_keeping_no_gateway_fetches_none(link):
    got = rf.fetch(V, TARGET, [], link, GitHub().get)
    assert not [name for name in got if name.startswith("rust/")]


def test_no_manifest_yet_is_not_signed(link):
    hub = GitHub()
    del hub.files[f"mulebox-{V}-manifest.json"]
    with pytest.raises(rf.NotSigned):
        rf.fetch(V, TARGET, [], link, hub.get)


def test_a_bad_signature_is_a_failed_check_and_nothing_else_is_fetched(link):
    hub = GitHub()
    hub.files[f"mulebox-{V}-manifest.json.sig"] = b"forged"
    with pytest.raises(rf.CheckFailed, match="not signed"):
        rf.fetch(V, TARGET, [], link, hub.get)
    assert [name for name, _ in hub.asked] == [f"mulebox-{V}-manifest.json",
                                               f"mulebox-{V}-manifest.json.sig"]


def test_no_mulebox_link_is_unsupported(tmp_path):
    with pytest.raises(rf.Unsupported):
        rf.fetch(V, TARGET, [], tmp_path / "none", GitHub().get)


def test_a_manifest_of_another_version_is_refused(link):
    hub = GitHub()
    hub.manifest = {**hub.manifest, "version": "1.157.0", "tag": "v1.157.0"}
    hub.files[f"mulebox-{V}-manifest.json"] = json.dumps(hub.manifest).encode()
    with pytest.raises(rf.CheckFailed, match="of 1.157.0"):
        rf.fetch(V, TARGET, [], link, hub.get)


def test_a_swapped_wheel_is_refused(link):
    hub = GitHub()
    hub.files[rf.wheel_name(V)] = wheel(lock=b"something else\n")
    with pytest.raises(rf.CheckFailed, match="the wheel"):
        rf.fetch(V, TARGET, [], link, hub.get)


def test_a_wheel_that_is_not_its_version_is_refused(link):
    hub = GitHub(wheel_bytes=wheel(meta_version="1.157.0"))
    with pytest.raises(rf.CheckFailed, match="does not say"):
        rf.fetch(V, TARGET, [], link, hub.get)


def test_a_lock_that_is_not_the_signed_one_is_refused(link):
    hub = GitHub(lock=b"another lock\n")
    with pytest.raises(rf.CheckFailed, match="dependency lock"):
        rf.fetch(V, TARGET, [], link, hub.get)


def test_a_release_before_1_156_names_no_wheel(link):
    hub = GitHub()
    hub.manifest = {**hub.manifest,
                    "files": [f for f in hub.manifest["files"] if f["program"] != "mulebox"]}
    hub.files[f"mulebox-{V}-manifest.json"] = json.dumps(hub.manifest).encode()
    with pytest.raises(rf.CheckFailed, match="before 1.156.0"):
        rf.fetch(V, TARGET, [], link, hub.get)


def test_a_swapped_gateway_is_refused(link):
    hub = GitHub()
    file = f"mulebox-gateway-{V}-{TARGET}.tar.gz"
    hub.files[file] = archive("mulebox-gateway", b"evil")
    hub.files[file + ".sha256"] = f"{_sha(hub.files[file])}  {file}\n".encode()
    with pytest.raises(rf.CheckFailed, match="mulebox-gateway"):
        rf.fetch(V, TARGET, ["mulebox-gateway"], link, hub.get)


def test_a_missing_file_is_a_failed_fetch(link):
    hub = GitHub()
    del hub.files[rf.wheel_name(V)]
    with pytest.raises(rf.FetchFailed):
        rf.fetch(V, TARGET, [], link, hub.get)


def test_redirects_go_to_github_only():
    handler = rf._GitHubOnly()
    with pytest.raises(rf.FetchFailed, match="not GitHub"):
        handler.redirect_request(None, None, 302, "", {}, "https://example.com/x")
