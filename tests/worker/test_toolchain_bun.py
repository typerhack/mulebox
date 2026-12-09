"""bun as a pinned toolchain: the official zip, checked against SHASUMS256.txt. No network."""

import hashlib
import stat
import zipfile

import pytest

from mulebox.worker import toolchain_bun, toolchains
from mulebox.worker.toolchains import ToolchainError

VERSION = "1.4.5"
BUILD = "linux-x64"
STEM = f"bun-{BUILD}"


@pytest.fixture
def bun_dist(tmp_path):
    """A fake bun GitHub release: the zip and SHASUMS256.txt; fetch copies from it."""
    dist = tmp_path / "bun-dist"
    dist.mkdir()
    with zipfile.ZipFile(dist / f"{STEM}.zip", "w") as zipped:
        info = zipfile.ZipInfo(f"{STEM}/bun")
        info.external_attr = (stat.S_IFREG | 0o755) << 16
        zipped.writestr(info, "#!/bin/sh\n")
    digest = hashlib.sha256((dist / f"{STEM}.zip").read_bytes()).hexdigest()
    (dist / "SHASUMS256.txt").write_text(f"{'0' * 64}  bun-darwin-aarch64.zip\n"
                                         f"{digest}  {STEM}.zip\n")
    urls = []

    def fetch(url, dest):
        urls.append(url)
        dest.write_bytes((dist / url.rsplit("/", 1)[1]).read_bytes())

    fetch.urls, fetch.dist = urls, dist
    return fetch


def test_install_bun(paths, bun_dist):
    final = toolchains.install(paths, "bun", VERSION, fetch=bun_dist, build=BUILD)
    assert (final / "bin" / "bun").stat().st_mode & 0o111
    assert (final / "bin" / "bunx").is_symlink() and (final / "bin" / "bunx").resolve().name == "bun"
    base = f"https://github.com/oven-sh/bun/releases/download/bun-v{VERSION}"
    assert bun_dist.urls == [f"{base}/SHASUMS256.txt", f"{base}/{STEM}.zip"]
    assert toolchains.installed(paths) == [("bun", VERSION)]


def test_a_bun_not_listed_or_not_matching_is_not_installed(paths, bun_dist):
    sums = bun_dist.dist / "SHASUMS256.txt"
    sums.write_text(sums.read_text().replace(f"{STEM}.zip", "bun-other.zip"))
    with pytest.raises(ToolchainError, match="not listed"):
        toolchains.install(paths, "bun", VERSION, fetch=bun_dist, build=BUILD)
    sums.write_text(f"{'1' * 64}  {STEM}.zip\n")
    with pytest.raises(ToolchainError, match="does not match"):
        toolchains.install(paths, "bun", VERSION, fetch=bun_dist, build=BUILD)
    assert not (paths.cache / "toolchains" / "bun" / VERSION).exists()


def test_the_build_is_the_machines_as_buns_installer_picks():
    yes, no = (lambda: True), (lambda: False)
    assert toolchain_bun.build("x86_64", "linux", avx2=yes, musl=no) == "linux-x64"
    assert toolchain_bun.build("x86_64", "linux", avx2=no, musl=no) == "linux-x64-baseline"
    assert toolchain_bun.build("x86_64", "linux", avx2=no, musl=yes) == "linux-x64-musl-baseline"
    assert toolchain_bun.build("aarch64", "linux", avx2=no, musl=no) == "linux-aarch64"
    assert toolchain_bun.build("arm64", "darwin", avx2=no, musl=yes) == "darwin-aarch64"
