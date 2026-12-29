"""For every test, with `MULEBOX_SERVICE` unset: the Xcode and simulators of the machine the suite runs on are not seen
(worker/xcode.py), so a Mac with Xcode, such as GitHub's, gives the same results as Linux, and
no worker made in a test lists or removes the machine's own simulators. Tests of xcode.py pass
their own folders."""

import itertools
import logging
import sys
from pathlib import Path

import pytest

from mulebox.common import log, off_mark, rust_release, ssh_mux
from mulebox.coordinator import fresh_day, remote_entry
from mulebox.worker import internet, tool_path, xcode

sys.path.insert(0, str(Path(__file__).parent))
import ready_store  # noqa: E402
import unsynced  # noqa: E402


@pytest.fixture(autouse=True)
def logging_put_back():
    """A command called in a test sets up mulebox's own logging, some for warnings alone, which hid the lines a later test of
    the same process looked for (2026-12-29)."""
    logger = logging.getLogger("mulebox")
    saved = (list(logger.handlers), logger.level, logger.propagate)
    yield
    log._remove_own_handlers(logger)
    logger.handlers[:] = saved[0]
    logger.setLevel(saved[1])
    logger.propagate = saved[2]


@pytest.fixture(autouse=True)
def no_login_shell(request, monkeypatch):
    """No worker made in a test runs the login shell of the machine the suite runs on, or finds
    the tools there (worker/tool_path.py), so the results are the same everywhere;
    test_tool_path.py tests both."""
    if request.module.__name__.endswith("test_tool_path"):
        return
    monkeypatch.setattr(tool_path, "login_path", lambda *args, **kwargs: None)
    monkeypatch.setattr(tool_path, "found", lambda path: {})


@pytest.fixture(autouse=True)
def nothing_forced_to_disk(monkeypatch):
    """Neither mulebox nor git waits for the disk in a test (tests/unsynced.py says why);
    test_store_durability.py checks the real setting."""
    unsynced.turn_off(monkeypatch.setattr)
    monkeypatch.setenv("GIT_TEST_FSYNC", "0")


@pytest.fixture(autouse=True)
def new_stores_copied(request, monkeypatch, tmp_path_factory):
    """tests/ready_store.py."""
    if request.module.__name__.rpartition(".")[2] not in ready_store.REAL:
        ready_store.use(monkeypatch, tmp_path_factory.getbasetemp())


@pytest.fixture(autouse=True)
def no_xcode_of_this_machine(monkeypatch, tmp_path_factory):
    monkeypatch.setattr(xcode, "APPLICATIONS", tmp_path_factory.getbasetemp() / "no-applications")
    monkeypatch.setattr(xcode, "SELECTED", lambda: None)
    monkeypatch.setattr(xcode, "_INVENTORY", xcode.Inventory(ask=dict, start=lambda work: work()))
    monkeypatch.setattr(xcode, "simulators", lambda platform=None: None)


@pytest.fixture(autouse=True)
def no_desktop_settings_of_this_machine(monkeypatch):
    """GNOME's settings are read from and written to memory: the suite runs on nodes with a desktop, whose
    owner's list of extensions a test changed on 2026-12-25 (client/tray_gnome.py)."""
    monkeypatch.setenv("GSETTINGS_BACKEND", "memory")


@pytest.fixture(autouse=True)
def not_a_mulebox_service(monkeypatch):
    """The suite run under a Mac node's worker does not start its fake ssh disclaimed
    (common/disclaim.py); the worker leaves the marker out of a job's environment too."""
    monkeypatch.delenv("MULEBOX_SERVICE", raising=False)


@pytest.fixture(autouse=True)
def ssh_shares_as_configured(monkeypatch, request):
    """No `ssh -G` against the tests' stand-ins for ssh, which count every call; the check
    itself is tested with its own ssh in tests/common/test_ssh_mux.py."""
    if "test_ssh_mux" not in request.node.nodeid:
        monkeypatch.setattr(ssh_mux, "needs_own_connection", lambda binary, target: False)


@pytest.fixture(autouse=True)
def no_fresh_start_of_this_machine(monkeypatch):
    """The queue shows its last finished jobs whenever the machine running the suite booted (a CI
    machine boots each run); tests of the day's fresh start give their own boot."""
    monkeypatch.setattr(fresh_day, "BOOT", lambda: None)


@pytest.fixture(autouse=True)
def no_remote_entry_of_this_machine(monkeypatch, tmp_path_factory):
    """On a node with remote access the real entry's folder exists: a test that starts the
    coordinator's service must never listen there (it once cut the live entry)."""
    monkeypatch.delenv("MULEBOX_REMOTE_ENTRY", raising=False)
    nowhere = tmp_path_factory.getbasetemp() / f"no-remote-entry-{next(_COUNT)}"
    nowhere.mkdir()  # not mktemp, which reads through every folder there to number one
    monkeypatch.setattr(remote_entry, "SYSTEM_DIR", nowhere / "remote")
    monkeypatch.setattr(remote_entry, "_home", lambda: nowhere)


_COUNT = itertools.count()
_AGENT_MARKERS = ("MULEBOX_AGENT", "AI_AGENT", "CLAUDECODE", "CLAUDE_CODE_SESSION_ID",
                  "CODEX_THREAD_ID", "CODEX_SESSION_ID", "CODEX_SANDBOX")


@pytest.fixture(autouse=True)
def _no_agent_around(monkeypatch):
    """The suite runs as a person: an agent that runs it (client/actor.py) changes nothing."""
    for name in _AGENT_MARKERS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def no_release_downloads(monkeypatch):
    """No test reaches GitHub: one that needs a release passes its own downloader
    (tests/client/test_setup_rust.py)."""
    def refuse(url):
        raise AssertionError(f"a test tried to download {url}")
    monkeypatch.setattr(rust_release, "download", refuse)


@pytest.fixture(autouse=True)
def no_internet_checks(monkeypatch, request):
    """No worker made in a test reaches out to the internet's hosts (worker/internet.py): each
    answers at once; tests of the watch give their own probe."""
    if not request.module.__name__.endswith("test_internet_probe"):
        monkeypatch.setattr(internet, "reach", lambda host, timeout_s=None: (True, 1.0, None))


@pytest.fixture(autouse=True)
def not_off_on_this_machine(monkeypatch, tmp_path_factory):
    """`mulebox off` on the machine the suite runs on turns nothing off in a test that keeps that
    machine's home (common/off_mark.py), and no test writes its mark or lock there."""
    real, theirs = off_mark.path, Path.home()
    elsewhere = tmp_path_factory.getbasetemp() / f"no-mark-{next(_COUNT)}"

    def path(home=None):
        found = real(home)
        return found if found != real(theirs) else elsewhere / off_mark.FILE
    monkeypatch.setattr(off_mark, "path", path)
