"""A release's binary: the right build for a machine, and nothing used that fails its check."""

import hashlib
import io
import tarfile

import pytest

from mulebox.common import rust_release
from mulebox.common.rust_release import Asset, NoRelease, ReleaseError
from mulebox.common.rust_release import download as real_download  # before conftest's guard

ASSET = Asset("mulebox-gateway", "1.68.0", "x86_64-unknown-linux-musl")
PROGRAM = b"\x7fELF a stand-in for the program"


def archive(members: dict[str, bytes], links: tuple[str, ...] = ()) -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as tar:
        for name, body in members.items():
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(body), 0o755
            tar.addfile(info, io.BytesIO(body))
        for name in links:
            info = tarfile.TarInfo(name)
            info.type, info.linkname = tarfile.SYMTYPE, "/bin/sh"
            tar.addfile(info)
    return out.getvalue()


def release(packed: bytes, sha: str | None = None, name: str = ASSET.file):
    """A downloader holding one asset and its SHA-256 file, as binaries.yml writes them."""
    sha = sha or hashlib.sha256(packed).hexdigest()
    files = {ASSET.url: packed, f"{ASSET.url}.sha256": f"{sha}  {name}\n".encode()}
    asked = []

    def get(url):
        asked.append(url)
        if url not in files:
            raise NoRelease(f"{url} does not exist")
        return files[url]
    get.asked = asked
    return get


def test_each_system_and_chip_takes_the_build_of_the_workflow():
    assert rust_release.target_of("Linux", "x86_64") == "x86_64-unknown-linux-musl"
    assert rust_release.target_of("Linux", "aarch64") == "aarch64-unknown-linux-musl"
    assert rust_release.target_of("Darwin", "arm64\n") == "aarch64-apple-darwin"
    assert rust_release.target_of("Darwin", "x86_64") == "x86_64-apple-darwin"
    assert rust_release.target_of("FreeBSD", "amd64") is None


def test_the_asset_is_the_exact_versions_on_github():
    assert ASSET.file == "mulebox-gateway-1.68.0-x86_64-unknown-linux-musl.tar.gz"
    assert ASSET.url == ("https://github.com/typerhack/mulebox/releases/download/v1.68.0/"
                         "mulebox-gateway-1.68.0-x86_64-unknown-linux-musl.tar.gz")


def test_a_checked_archive_gives_its_program():
    get = release(archive({"mulebox-gateway": PROGRAM}))
    assert rust_release.fetch(ASSET, get) == PROGRAM
    assert get.asked == [ASSET.url, f"{ASSET.url}.sha256"]


def test_an_archive_that_fails_its_sha256_is_not_opened():
    packed = archive({"mulebox-gateway": PROGRAM})
    with pytest.raises(ReleaseError, match="does not match its SHA-256"):
        rust_release.fetch(ASSET, release(packed, sha="0" * 64))


def test_a_sha256_file_for_another_file_is_refused():
    packed = archive({"mulebox-gateway": PROGRAM})
    with pytest.raises(ReleaseError, match="not one for it"):
        rust_release.fetch(ASSET, release(packed, name="mulebox-link-1.68.0.tar.gz"))
    with pytest.raises(ReleaseError, match="not one for it"):
        rust_release.expected_sha256("not a hash", ASSET.file)


def test_only_a_plain_file_of_the_programs_name_is_taken():
    for packed in (archive({"other": PROGRAM}), archive({"../mulebox-gateway": PROGRAM}),
                   archive({}, links=("mulebox-gateway",)), b"not an archive"):
        with pytest.raises(ReleaseError):
            rust_release.fetch(ASSET, release(packed))


def test_a_version_with_no_release_says_so():
    with pytest.raises(NoRelease):
        rust_release.fetch(Asset("mulebox-gateway", "9.9.9", ASSET.target), release(b""))


def test_only_https_is_downloaded():
    with pytest.raises(ReleaseError, match="not https"):
        real_download("http://example.com/x")
