"""runners/jit_host.py: just-in-time runners for a host runner in `jit` mode (M16.12 step 2)."""

import json
import os
from types import SimpleNamespace

import pytest

from mulebox.common.protocol import Message, MessageType
from mulebox.runners import jit_files, jit_host, layout
from mulebox.runners.github import GitHubError

BASE = "build-1-app"


class Services:
    def __init__(self, state="running"):
        self.calls, self.state = [], state

    def runner_state(self, name):
        return self.state

    def runner_start(self, name, folder):
        self.calls.append(("start", name))

    def runner_stop(self, name):
        self.calls.append(("stop", name))


class Gh:
    def __init__(self, fail=False, delete_ok=True):
        self.calls, self.fail, self.delete_ok = [], fail, delete_ok

    def __call__(self, argv):
        self.calls.append(argv)
        if "DELETE" in argv:
            return SimpleNamespace(stdout="", stderr="", returncode=0 if self.delete_ok else 1)
        if self.fail:
            return SimpleNamespace(stdout="", stderr="must be an admin", returncode=1)
        return SimpleNamespace(stdout=json.dumps({"runner": {"id": 42}, "encoded_jit_config": "c0nf"}),
                               stderr="", returncode=0)


class Link:
    def __init__(self):
        self.sent = []

    def call(self, msg):
        self.sent.append(msg)
        return Message(MessageType.STATUS_OK, msg.request_id, {"job_id": "x", "state": "finished"})


@pytest.fixture
def base(paths):
    folder = paths.runners / BASE
    (folder / "bin").mkdir(parents=True)
    (folder / "bin" / "Runner.Listener").write_text("program")
    (folder / "_work").mkdir()
    (folder / "run.sh").write_text("#!/bin/bash\n")
    (folder / ".env").write_text("ACTIONS_RUNNER_HOOK_JOB_STARTED=/hooks/started.sh\n")
    (folder / ".credentials").write_text("secret")
    layout.write_meta(paths, folder, {"name": BASE, "repo": "alice/app", "labels": ["mulebox"],
                                      "mode": "jit"})
    return folder


def make(paths, services, gh, clock=lambda: 1000.0):
    return jit_host.make(paths, services, BASE, "job-1", "alice/app", ["mulebox"], "Linux",
                         run=gh, clock=clock)


def test_a_runner_is_made_beside_its_base_and_started(paths, base):
    services, gh = Services(), Gh()
    folder = make(paths, services, gh)
    assert folder.name.startswith(BASE + "-") and services.calls == [("start", folder.name)]
    assert os.stat(folder / "bin" / "Runner.Listener").st_ino == \
        os.stat(base / "bin" / "Runner.Listener").st_ino  # hard-linked: no space
    assert not (folder / "_work").exists() and not (folder / ".credentials").exists()
    assert (folder / ".env").read_text() == (base / ".env").read_text()
    assert (folder / jit_files.CONFIG).read_text() == "c0nf\n"
    assert oct((folder / jit_files.CONFIG).stat().st_mode & 0o777) == "0o600"
    assert jit_files.grant_of(folder) == "job-1" and jit_files.info(folder)["runner_id"] == 42
    assert "--jitconfig" in (folder / "run.sh").read_text()
    assert layout.read_meta(folder)["jit_of"] == BASE
    labels = [a for a in gh.calls[0] if a.startswith("labels[]=")]
    assert labels[:2] == ["labels[]=self-hosted", "labels[]=Linux"] and "labels[]=mulebox" in labels


def test_listings_of_runners_skip_it(paths, base):
    make(paths, Services(), Gh())
    assert [f.name for f in layout.runner_folders(paths)] == [BASE]
    assert jit_host.grants(paths) == {"job-1"}


def test_a_refused_runner_leaves_no_folder(paths, base):
    with pytest.raises(GitHubError):
        make(paths, Services(), Gh(fail=True))
    assert [p.name for p in paths.runners.iterdir()] == [BASE]


def test_a_runner_given_no_job_is_deleted_on_github_stopped_and_its_slot_given_back(paths, base):
    services, gh, link = Services(), Gh(), Link()
    folder = make(paths, services, gh)
    jit_host.tend(paths, services, link, run=gh, clock=lambda: 1000.0 + 30)
    assert folder.exists()
    jit_host.tend(paths, services, link, run=gh, clock=lambda: 1000.0 + jit_host.NO_JOB_S)
    assert not folder.exists() and ("stop", folder.name) in services.calls
    assert any("DELETE" in c for c in gh.calls)
    assert link.sent[0].type is MessageType.RELEASE and link.sent[0].body["job_id"] == "job-1"


def test_a_runner_github_would_not_delete_is_kept(paths, base):
    services, gh = Services(), Gh(delete_ok=False)
    folder = make(paths, services, gh)
    jit_host.tend(paths, services, Link(), run=gh, clock=lambda: 1000.0 + jit_host.NO_JOB_S)
    assert folder.exists()


def test_a_busy_runner_is_left_and_once_ended_removed_after_its_last_lines(paths, base):
    services, gh, link = Services(), Gh(), Link()
    folder = make(paths, services, gh)
    (folder / layout.RESERVATION_FILE).write_text("job-1")
    jit_host.tend(paths, services, link, run=gh, clock=lambda: 1000.0 + 500)
    assert folder.exists() and jit_files.info(folder)["ran"] is True
    (folder / layout.RESERVATION_FILE).unlink()
    (folder / jit_files.DONE).touch()
    ended = (folder / jit_files.DONE).stat().st_mtime
    jit_host.tend(paths, services, link, run=gh, clock=lambda: ended + 10)
    assert folder.exists()
    jit_host.tend(paths, services, link, run=gh, clock=lambda: ended + jit_host.KEEP_S)
    assert not folder.exists() and not any("DELETE" in c for c in gh.calls)


def test_an_ended_runner_with_a_crash_s_reservation_file_is_still_removed(paths, base):
    services, gh = Services(), Gh()
    folder = make(paths, services, gh)
    (folder / layout.RESERVATION_FILE).write_text("job-1")
    (folder / jit_files.DONE).touch()
    ended = (folder / jit_files.DONE).stat().st_mtime
    jit_host.tend(paths, services, Link(), run=gh, clock=lambda: ended + jit_host.KEEP_S)
    assert not folder.exists()


def test_a_runner_whose_service_ended_with_no_done_file_is_removed_after_its_last_lines(
        paths, base):
    services, gh, link = Services(), Gh(), Link()
    folder = make(paths, services, gh)
    (folder / layout.RESERVATION_FILE).write_text("job-1")  # a crash's, or a power cut's
    jit_host.tend(paths, services, link, run=gh, clock=lambda: 1000.0 + 500)
    assert not (folder / jit_files.DONE).exists()
    services.state = "stopped"  # a unit in a slot is not restarted, nor anything after a reboot
    jit_host.tend(paths, services, link, run=gh, clock=lambda: 1000.0 + 510)
    ended = (folder / jit_files.DONE).stat().st_mtime
    jit_host.tend(paths, services, link, run=gh, clock=lambda: ended + jit_host.KEEP_S)
    assert not folder.exists() and ("stop", folder.name) in services.calls
    assert [m.body["job_id"] for m in link.sent] == ["job-1"]


def test_the_wrapper_says_done_as_soon_as_the_runner_ends(tmp_path):
    import subprocess
    import time

    (tmp_path / "run.sh").write_text(jit_files.WRAPPER.replace("exec sleep 86400", "exit 0"))
    (tmp_path / jit_files.REAL_RUN).write_text("#!/bin/sh\necho \"$2\" > got\nexit 3\n")
    for name in ("run.sh", jit_files.REAL_RUN):
        os.chmod(tmp_path / name, 0o755)
    (tmp_path / jit_files.CONFIG).write_text("c0nf")
    subprocess.run([str(tmp_path / "run.sh")], timeout=10, check=True)
    assert (tmp_path / "got").read_text() == "c0nf\n"
    assert (tmp_path / jit_files.DONE).exists() and not (tmp_path / jit_files.CONFIG).exists()


def test_the_run_asks_the_slot_s_size_not_the_runner_s_now(paths, base):
    layout.write_meta(paths, base, {**layout.read_meta(base), "size": {"cores": 8}})
    folder = jit_host.make(paths, Services(), BASE, "job-1", "alice/app", [], "Linux",
                           size={"cores": 2}, run=Gh())
    assert layout.read_meta(folder)["size"] == {"cores": 2}
    other = jit_host.make(paths, Services(), BASE, "job-2", "alice/app", [], "Linux", run=Gh())
    assert "size" not in layout.read_meta(other)
