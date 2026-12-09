"""uv and Python as pinned toolchains: uv's release checked against its SHA-256, Python installed
by it into a store that never moves. No network."""

import hashlib
import subprocess

import pytest

from mulebox.common.config import ProjectConfig
from mulebox.worker import toolchain_uv, toolchains
from mulebox.worker.toolchains import ToolchainError, ToolchainNetwork

from .fakes import make_tar

UV = "0.13.13"
TARGET = "x86_64-unknown-linux-musl"
STEM = f"uv-{TARGET}"


@pytest.fixture
def uv_dist(tmp_path):
    """A fake uv GitHub release: the tarball and its .sha256; fetch copies from it."""
    dist = tmp_path / "uv-dist"
    dist.mkdir()
    tarball = make_tar(dist / f"{STEM}.tar.gz", {f"{STEM}/uv": "#!/bin/sh\n",
                                                 f"{STEM}/uvx": "#!/bin/sh\n"}, mode="w:gz")
    digest = hashlib.sha256(tarball.read_bytes()).hexdigest()
    (dist / f"{STEM}.tar.gz.sha256").write_text(f"{digest}  {STEM}.tar.gz\n")
    urls = []

    def fetch(url, dest):
        urls.append(url)
        dest.write_bytes((dist / url.rsplit("/", 1)[1]).read_bytes())

    fetch.urls, fetch.dist = urls, dist
    return fetch


def uv_that_installs(calls, fail=None):
    """A stand-in for `uv python install`: makes the install folder uv would, or fails."""
    def run(argv, env):
        calls.append((argv, env))
        if fail:
            return subprocess.CompletedProcess(argv, 2, "", fail)
        store = env["UV_PYTHON_INSTALL_DIR"]
        home = f"{store}/cpython-{argv[3]}-linux-x86_64-gnu"
        subprocess.run(["mkdir", "-p", f"{home}/bin", f"{home}/lib"], check=True)
        subprocess.run(["touch", f"{home}/bin/python3"], check=True)
        return subprocess.CompletedProcess(argv, 0, "", "")
    return run


def test_install_uv(paths, uv_dist):
    final = toolchains.install(paths, "uv", UV, fetch=uv_dist, build=TARGET)
    assert (final / "bin" / "uv").exists() and (final / "bin" / "uvx").exists()
    base = f"https://github.com/astral-sh/uv/releases/download/{UV}"
    assert uv_dist.urls == [f"{base}/{STEM}.tar.gz.sha256", f"{base}/{STEM}.tar.gz"]


def test_a_uv_that_does_not_match_its_sha256_is_not_installed(paths, uv_dist):
    (uv_dist.dist / f"{STEM}.tar.gz.sha256").write_text("0" * 64)
    with pytest.raises(ToolchainError, match="does not match"):
        toolchains.install(paths, "uv", UV, fetch=uv_dist, build=TARGET)
    assert not (paths.cache / "toolchains" / "uv" / UV).exists()


def test_python_is_installed_by_the_newest_uv_into_a_store_it_never_leaves(paths, uv_dist):
    toolchains.install(paths, "uv", UV, fetch=uv_dist, build=TARGET)
    calls = []
    final = toolchains.install(paths, "python", "3.12.8", run=uv_that_installs(calls))
    argv, env = calls[0]
    assert argv[0] == str(paths.cache / "toolchains" / "uv" / UV / "bin" / "uv")
    assert argv[1:4] == ["python", "install", "3.12.8"]
    store = paths.cache / "toolchains" / "python" / ".store"
    assert final.is_symlink() and final.resolve() == (store / "cpython-3.12.8-linux-x86_64-gnu")
    assert (final / "bin" / "python3").exists() and (final / "lib").is_dir()  # a venv needs lib
    assert ("python", "3.12.8") in toolchains.installed(paths)  # the store is not a version
    assert toolchains.install(paths, "python", "3.12.8", run=None) == final


def test_python_needs_uv_and_a_lost_network_is_said_as_one(paths, uv_dist):
    with pytest.raises(ToolchainError, match="pin uv"):
        toolchains.install(paths, "python", "3.12.8", run=uv_that_installs([]))
    toolchains.install(paths, "uv", UV, fetch=uv_dist, build=TARGET)
    lost = ("error: Failed to install\n  cause: error sending request for url\n"
            "  cause: operation timed out\n")
    with pytest.raises(ToolchainNetwork, match="operation timed out"):
        toolchains.install(paths, "python", "3.12.8", run=uv_that_installs([], lost),
                           sleep=lambda s: None)
    with pytest.raises(ToolchainError, match="No download found"):
        toolchains.install(paths, "python", "3.12.99",
                           run=uv_that_installs([], "error: No download found for 3.12.99\n"))


def test_uv_first_then_python_and_what_a_job_runs_with(paths):
    assert toolchains.missing(paths, {"python": "3.12.8", "uv": UV}) == [("uv", UV),
                                                                         ("python", "3.12.8")]
    env = toolchain_uv.env_for(paths, {"python": "3.12.8"})
    assert env["UV_PYTHON"].endswith("toolchains/python/3.12.8/bin/python3")
    assert env["UV_PYTHON_DOWNLOADS"] == "never" and toolchain_uv.env_for(paths, {}) == {}
    assert toolchain_uv.target("x86_64", "linux") == TARGET
    assert toolchain_uv.target("arm64", "darwin") == "aarch64-apple-darwin"
    project = ProjectConfig(project="a", jobs={"t": "pytest"}, toolchain={"python": "3.12.8",
                                                                         "uv": UV})
    assert {"toolchain-uv", "toolchain-python"} <= set(project.all_needs)
