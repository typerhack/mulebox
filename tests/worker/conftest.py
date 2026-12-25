"""Shared worker fixtures: four roots under tmp_path, a snapshot, a fake coordinator link."""

import pytest

from mulebox.common.config import NodeConfig
from mulebox.worker.paths import NodePaths

from .fakes import FakeLink, make_tar

ROOT_KEYS = ("jobs", "cache", "staging", "runners")


@pytest.fixture(autouse=True)
def healthy_node(request, monkeypatch):
    """The worker loop's own checks find nothing, so a test does not hang on this machine's
    Docker or Xcode: on a machine without Docker its check could withhold `docker` from a claim
    (seen on GitHub's macOS machines). test_health.py tests the checks themselves."""
    if request.module.__name__.endswith("test_health"):
        return
    from mulebox.worker import health
    monkeypatch.setattr(health, "run_all", lambda *args, **kwargs: [])


@pytest.fixture
def roots_config(tmp_path):
    config = {}
    for key in ROOT_KEYS:
        (tmp_path / key).mkdir()
        config[key] = str(tmp_path / key)
    return config


@pytest.fixture
def paths(roots_config):
    return NodePaths.from_config(roots_config)


@pytest.fixture
def node(roots_config):
    return NodeConfig(name="build-1", roles=("coordinator", "worker"), roots=roots_config,
                      capabilities=("node",))


@pytest.fixture
def snapshot(tmp_path):
    (tmp_path / "upload").mkdir()
    return make_tar(tmp_path / "upload" / "snap.tar.gz",
                    {"README.md": "hello\n", "src/app.sh": "echo app\n"})


@pytest.fixture
def ignored_snapshot(snapshot):
    make_tar(snapshot, {".gitignore": "ignored.txt\n", "README.md": "hello\n"})
    return snapshot


@pytest.fixture
def fake_link(snapshot):
    return FakeLink(snapshot)


@pytest.fixture(autouse=True)
def no_icon_of_this_machine(request, monkeypatch):
    """A worker made in a test says nothing of the real icon in this machine's desktop bar (seen on a
    node that has one); test_desktop_icon.py tests what it says."""
    if request.module.__name__.endswith("test_desktop_icon"):
        return
    from mulebox.worker import desktop_icon
    monkeypatch.setattr(desktop_icon.Watch, "fields", lambda self, now: {})
