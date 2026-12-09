"""Go as a pinned toolchain: the official build, checked against its SHA-256. No network."""

import hashlib

import pytest

from mulebox.common.config import ProjectConfig
from mulebox.worker import toolchain_go, toolchains
from mulebox.worker.toolchains import ToolchainError

from .fakes import make_tar

VERSION = "1.22.5"
NAME = f"go{VERSION}.linux-amd64.tar.gz"


@pytest.fixture
def go_dist(tmp_path):
    """A fake dl.google.com/go: the tarball and its .sha256; fetch copies from it."""
    dist = tmp_path / "go-dist"
    dist.mkdir()
    tarball = make_tar(dist / NAME, {"go/bin/go": "#!/bin/sh\n", "go/bin/gofmt": "#!/bin/sh\n",
                                     "go/VERSION": f"go{VERSION}\n"}, mode="w:gz")
    (dist / f"{NAME}.sha256").write_text(hashlib.sha256(tarball.read_bytes()).hexdigest())
    urls = []

    def fetch(url, dest):
        urls.append(url)
        dest.write_bytes((dist / url.rsplit("/", 1)[1]).read_bytes())

    fetch.urls, fetch.dist = urls, dist
    return fetch


def test_install_go(paths, go_dist):
    final = toolchains.install(paths, "go", VERSION, fetch=go_dist, build="linux-amd64")
    assert final == paths.cache / "toolchains" / "go" / VERSION
    assert (final / "bin" / "go").exists() and (final / "bin" / "gofmt").exists()
    assert go_dist.urls == [f"https://dl.google.com/go/{NAME}.sha256",
                            f"https://dl.google.com/go/{NAME}"]
    assert [p.name for p in final.parent.iterdir()] == [VERSION]  # temp folder removed
    assert toolchains.path_for(paths, {"go": VERSION}) == [final / "bin"]
    assert ("go", VERSION) in toolchains.installed(paths)


def test_a_go_that_does_not_match_its_sha256_is_not_installed(paths, go_dist):
    (go_dist.dist / f"{NAME}.sha256").write_text("0" * 64 + "  " + NAME + "\n")
    with pytest.raises(ToolchainError, match="does not match"):
        toolchains.install(paths, "go", VERSION, fetch=go_dist, build="linux-amd64")
    assert not (paths.cache / "toolchains" / "go" / VERSION).exists()
    (go_dist.dist / f"{NAME}.sha256").write_text("<html>not found</html>")
    with pytest.raises(ToolchainError, match="holds no SHA-256"):
        toolchains.install(paths, "go", VERSION, fetch=go_dist, build="linux-amd64")


def test_go_names_each_machine_as_go_does():
    assert toolchain_go.build("x86_64", "linux") == "linux-amd64"
    assert toolchain_go.build("aarch64", "linux") == "linux-arm64"
    assert toolchain_go.build("arm64", "darwin") == "darwin-arm64"


def test_a_job_pinning_go_runs_that_go_and_needs_a_worker_that_installs_it():
    assert toolchain_go.env_for({"go": VERSION}) == {"GOTOOLCHAIN": "local"}
    assert toolchain_go.env_for({"node": "22.22.3"}) == {}
    project = ProjectConfig(project="example-app", jobs={"test": "go test ./..."},
                            toolchain={"go": VERSION})
    assert "toolchain-go" in project.all_needs
    assert "toolchain-go" not in ProjectConfig(project="a", jobs={"t": "go test"}).all_needs
