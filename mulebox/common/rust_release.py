"""mulebox's Rust binaries from a GitHub release (docs/phases.md, M28.2): which build a machine
takes, where it is, and how it is checked before anything runs it.

A tag's binaries workflow (.github/workflows/binaries.yml) publishes each binary as an asset of
the release for that tag, `<name>-<version>-<target>.tar.gz`, beside its SHA-256 file
`<asset>.sha256` (`shasum -a 256` output). `fetch` downloads both over https from
github.com/typerhack/mulebox for the exact version, compares the archive's SHA-256 with the file
before it opens the archive, and takes out the one program of that name; a file that fails a
check is never written where it could be run. The download itself is a parameter, so the tests
never reach the network.
"""

from __future__ import annotations

import hashlib
import io
import re
import tarfile
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass

from mulebox.common.errors import MuleboxError

REPOSITORY = "https://github.com/typerhack/mulebox"
MAX_BYTES = 64 * 1024 * 1024  # a binary is about 5 to 15 MB packed
TIMEOUT_S = 60

# `uname -s` and `uname -m` -> the target the binaries workflow builds for that system and chip.
TARGETS = {
    ("Linux", "x86_64"): "x86_64-unknown-linux-musl",
    ("Linux", "amd64"): "x86_64-unknown-linux-musl",
    ("Linux", "aarch64"): "aarch64-unknown-linux-musl",
    ("Linux", "arm64"): "aarch64-unknown-linux-musl",
    ("Darwin", "arm64"): "aarch64-apple-darwin",
    ("Darwin", "aarch64"): "aarch64-apple-darwin",
    ("Darwin", "x86_64"): "x86_64-apple-darwin",
}


class ReleaseError(MuleboxError):
    """A binary could not be had from a release, or failed its check."""

    error_code = "remote.not_installed"


class NoRelease(ReleaseError):
    """The release or the asset does not exist (HTTP 404): a version with no release yet."""


Download = Callable[[str], bytes]


@dataclass(frozen=True)
class Asset:
    name: str      # the program, such as mulebox-gateway
    version: str
    target: str

    @property
    def file(self) -> str:
        return f"{self.name}-{self.version}-{self.target}.tar.gz"

    @property
    def url(self) -> str:
        return f"{REPOSITORY}/releases/download/v{self.version}/{self.file}"


def target_of(system: str, machine: str) -> str | None:
    """The build for a machine by its `uname -s` and `uname -m`, or None for one with none."""
    return TARGETS.get((system.strip(), machine.strip()))


class _HttpsOnly(urllib.request.HTTPRedirectHandler):
    """GitHub sends a release's file from another host: follow it over https only."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith("https://"):
            raise ReleaseError(f"a download was sent to {newurl}, which is not https")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url: str) -> bytes:
    """The bytes at an https address, at most MAX_BYTES; NoRelease for a 404."""
    if not url.startswith("https://"):
        raise ReleaseError(f"{url} is not https")
    opener = urllib.request.build_opener(_HttpsOnly())
    try:
        with opener.open(urllib.request.Request(url, headers={"User-Agent": "mulebox"}),
                         timeout=TIMEOUT_S) as answer:
            body = answer.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise NoRelease(f"{url} does not exist") from None
        raise ReleaseError(f"{url}: HTTP {exc.code}") from None
    except (urllib.error.URLError, OSError) as exc:
        raise ReleaseError(f"{url} could not be downloaded: {exc}") from None
    if len(body) > MAX_BYTES:
        raise ReleaseError(f"{url} is larger than {MAX_BYTES // (1024 * 1024)} MB")
    return body


def expected_sha256(text: str, file: str) -> str:
    """The SHA-256 a `.sha256` file gives for `file`."""
    match = re.fullmatch(r"([0-9a-f]{64})[ \t]+\*?(\S+)\s*", text.strip() + "\n")
    if not match or match.group(2) != file:
        raise ReleaseError(f"the SHA-256 file of {file} is not one for it")
    return match.group(1)


def program_of(archive: bytes, name: str) -> bytes:
    """The one program `name` in a checked archive: a plain file, never a link or a path."""
    try:
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
            member = next((m for m in tar.getmembers() if m.name == name), None)
            if member is None or not member.isreg() or member.size > MAX_BYTES:
                raise ReleaseError(f"the archive holds no program called {name}")
            data = tar.extractfile(member)
            body = data.read() if data else b""
    except (tarfile.TarError, OSError, EOFError) as exc:
        raise ReleaseError(f"the archive of {name} does not open: {exc}") from None
    if not body:
        raise ReleaseError(f"the program {name} in the archive is empty")
    return body


def fetch(asset: Asset, get: Download) -> bytes:
    """The program of `asset`, its archive checked against the release's SHA-256 first."""
    archive = get(asset.url)
    wanted = expected_sha256(get(f"{asset.url}.sha256").decode("utf-8", "replace"), asset.file)
    found = hashlib.sha256(archive).hexdigest()
    if found != wanted:
        raise ReleaseError(f"{asset.file} does not match its SHA-256 (got {found[:16]}..., "
                           f"the release says {wanted[:16]}...): it was not used")
    return program_of(archive, asset.name)
