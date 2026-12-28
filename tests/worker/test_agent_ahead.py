"""Downloads for waiting jobs, with the real coordinator and the real worker loop in one process
(worker/agent_ahead.py, coordinator/ahead_api.py)."""

import json
import time

import pytest

from mulebox.common import compose, isolation
from mulebox.common.safepath import Roots
from mulebox.coordinator import ahead, leases
from mulebox.coordinator import store as st
from mulebox.coordinator.staging import Staging
from mulebox.coordinator.store import Store
from mulebox.common.ids import new_id
from mulebox.worker import agent_ahead, ahead_script
from mulebox.worker.agent import Agent
from mulebox.worker.docker import Docker
from mulebox.worker.executor import SubprocessExecutor
from mulebox.worker.link import LocalLink

from .fake_docker import FakeDocker, ok


@pytest.fixture
def daemon():
    return FakeDocker()


@pytest.fixture
def home(tmp_path, snapshot):
    """The store, and `add(name, ...)` that puts a job with files in line."""
    (tmp_path / "co").mkdir()
    staging = Staging(Roots.from_config({"staging": str(tmp_path / "co")}), tmp_path / "co")
    store = Store(staging.state_dir / "db.sqlite3")
    store.open()

    def add(name, argv=("true",), **more):
        job_id = new_id("job")
        now = time.time()
        with store.write() as conn:
            st.insert_job(conn, {
                "job_id": job_id, "idempotency_key": name, "kind": "job", "client": "dev",
                "project": "app", "job": "check", "argv": list(argv), "fingerprint": "f" * 64,
                "base_commit": "0" * 40, "branch": name, "timeout_min": 30, "state": "queued",
                "created_at": now, "queued_at": now, **more})
        path = staging.upload_path(job_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(snapshot.read_bytes())
        return job_id

    store.add, store.staging = add, staging
    return store


@pytest.fixture
def agent(node, paths, home, daemon, monkeypatch):
    monkeypatch.setattr(agent_ahead, "GOING_S", 0.1)
    monkeypatch.setattr(agent_ahead, "IDLE_S", 0.1)
    made = Agent(node, LocalLink(home, home.staging, 1), SubprocessExecutor(grace_s=0.5), paths,
                 docker=Docker(daemon))
    yield made
    made.shutdown()


def job(home, job_id):
    with home.read() as conn:
        return st.require_job(conn, job_id)


def until(agent, check, seconds=15):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        agent.step()
        if check():
            return
        time.sleep(0.02)
    raise AssertionError("not in time")


def test_the_step_runs_before_the_slot_and_not_again_in_it(agent, home, tmp_path):
    ran = tmp_path / "ran"
    first = home.add("a", ("sh", "-c", f"echo job >> {ran}"), 
                     download=f"cat README.md >> {ran}; echo 'mulebox: image redis:7 from m.example.com'; "
                              "echo mulebox-pull-try: $MULEBOX_JOB_ID begin redis:7 m.example.com/library/redis:7 1; "
                              "echo mulebox-pull-try: $MULEBOX_JOB_ID end served 3")
    until(agent, lambda: job(home, first)["state"] == "finished")
    assert job(home, first)["outcome"] == "passed"
    assert ran.read_text() == "hello\njob\n"  # the job's own files, once
    logs = "".join(p.read_text() for p in home.staging.logs_dir.rglob("*") if p.is_file())
    assert "mulebox: image redis:7 from m.example.com, while the job waited in line" in logs
    assert "mulebox-pull-try" not in logs
    with home.read() as conn:
        tried = conn.execute("SELECT job_id, source, outcome, seconds FROM image_tries").fetchall()
    assert [tuple(row) for row in tried] == [(first, "m.example.com", "served", 2.0)]


def test_a_job_with_nothing_to_download_goes_first_and_a_slot_never_downloads(agent, home, tmp_path):
    gate = tmp_path / "gate"
    slow = home.add("a", download=f"while [ ! -e {gate} ]; do sleep 0.05; done")
    free = home.add("b")
    until(agent, lambda: job(home, free)["state"] == "finished")
    assert job(home, slow)["state"] == "queued" and not agent.active
    waiting = job(home, slow)
    with home.read() as conn:
        assert ahead.for_rows(conn, [waiting])[slow]["state"] == ahead.DOWNLOADING
    gate.touch()
    until(agent, lambda: job(home, slow)["state"] == "finished")
    assert job(home, slow)["outcome"] == "passed"


def test_a_step_that_fails_twice_runs_in_the_slot_and_ends_nothing(agent, home, tmp_path):
    ran = tmp_path / "ran"
    bad = home.add("a", download=f"echo x >> {ran}; exit 3")
    until(agent, lambda: job(home, bad)["state"] == "finished")
    assert job(home, bad)["outcome"] == "passed" and ran.read_text() == "x\nx\nx\n"


def test_a_cancelled_job_stops_its_download_and_leaves_no_folder(agent, home, paths):
    gone = home.add("a", download="sleep 60")
    until(agent, lambda: any(d.handle for d in agent._ahead_state()["going"].values()))
    with home.write() as conn:
        leases.cancel(conn, st.require_job(conn, gone), time.time())
    until(agent, lambda: not agent._ahead_state()["going"])
    assert not paths.job_dir("app", gone).exists() and not agent.executor.list_orphans()


def test_a_download_with_no_sign_of_life_ends_as_failed(agent, home, monkeypatch):
    monkeypatch.setattr(agent_ahead, "STALL_S", 0.2)
    monkeypatch.setattr(agent_ahead, "QUIET_KIB_S", 1e12)
    stuck = home.add("a", download="[ -n \"$ONCE\" ] || sleep 60", env={"ONCE": ""})
    until(agent, lambda: job(home, stuck)["state"] != "queued")  # twice, then it has its slot


def _state(home, job_id):
    with home.read() as conn:
        return next(iter((ahead.read(conn).get(job_id) or {}).values()), {}).get("state")


def test_a_node_that_isolates_every_job_downloads_none_ahead(node, paths, home, tmp_path):
    import dataclasses
    agent = Agent(dataclasses.replace(node, isolation=isolation.CONTAINER),
                  LocalLink(home, home.staging, 1), SubprocessExecutor(grace_s=0.5), paths)
    agent._ahead_heard({"ahead": True})
    assert not agent._ahead_state()["offered"]


def test_only_missing_images_are_pulled_and_nothing_is_built(tmp_path):
    (tmp_path / "Dockerfile").write_text("FROM alpine:3.21\n")
    model = {"services": {
        "db": {"image": "postgres:17", "platform": "linux/amd64"},
        "api": {"image": "app:dev", "build": {"context": str(tmp_path), "dockerfile": "Dockerfile"}},
        "worker": {"image": "app:dev"}, "own": {"image": "mine:1", "pull_policy": "never"}}}
    images = ahead_script.wanted(model, tmp_path)
    assert images.services == (("postgres:17", "linux/amd64"),) and images.bases == ("alpine:3.21",)
    lines = ahead_script.image_lines(images, tmp_path / "images", None)
    assert len(lines) == 2 and all(" pull" in line and "up" not in line.split() for line in lines)
    assert lines[1].endswith("|| true") and not lines[0].endswith("|| true")  # a base is the build's
    written = json.loads((tmp_path / "images" / f"0-{ahead_script.IMAGES_FILE}").read_text())
    assert written["services"]["image"] == {"image": "postgres:17", "platform": "linux/amd64"}


def test_a_compose_file_that_cannot_be_read_leaves_the_job_to_say_so(agent, home, daemon):
    daemon.responses[("compose", "config")] = ok("not json")
    bad = home.add("a", env={compose.COMPOSE_FILES_KEY: "compose.yml"})
    until(agent, lambda: _state(home, bad) == ahead.READY or job(home, bad)["state"] != "queued")


def test_a_compose_job_with_every_image_passes_a_download_that_holds_the_place(agent, home, daemon, tmp_path):
    with home.write() as conn:
        conn.execute("UPDATE workers SET settings = json_set(coalesce(settings, '{}'), '$.downloads', 1)")
    gate = tmp_path / "gate"
    slow = home.add("a", download=f"while [ ! -e {gate} ]; do sleep 0.05; done")
    until(agent, lambda: _state(home, slow) == ahead.DOWNLOADING)
    daemon.responses[("compose", "config")] = ok(json.dumps({"services": {"db": {"image": "postgres:17"}}}))
    has = home.add("b", env={compose.COMPOSE_FILES_KEY: "compose.yml"})
    until(agent, lambda: job(home, has)["state"] != "queued")
    assert job(home, slow)["state"] == "queued"
    gate.touch()


def test_a_node_changed_to_isolate_every_job_stops_its_download_first(agent, home):
    import dataclasses
    slow = home.add("a", download="sleep 60")
    until(agent, lambda: any(d.handle for d in agent._ahead_state()["going"].values()))
    agent.node = dataclasses.replace(agent.node, isolation=isolation.CONTAINER)
    agent._ahead_tick(time.time())
    assert agent._ahead_state()["going"][slow].stopping
    until(agent, lambda: not agent._ahead_state()["going"])
    assert not any(name.endswith("-ahead") for name in agent.executor.list_orphans())


def test_a_folder_that_cannot_be_removed_keeps_the_job_from_its_slot(agent, home, monkeypatch):
    monkeypatch.setattr(agent_ahead, "CLEAN_AGAIN_S", 0.05)
    clean, fails = agent.cleaner.clean, [1, 1]

    def flaky(*args, **kwargs):
        if fails:
            fails.pop()
            raise OSError("busy")
        return clean(*args, **kwargs)

    monkeypatch.setattr(agent.cleaner, "clean", flaky)
    one = home.add("a", download="true")
    until(agent, lambda: job(home, one)["state"] == "finished")
    assert job(home, one)["outcome"] == "passed" and not fails


def test_a_step_that_gives_no_amount_says_that_it_goes_on(agent, home, tmp_path):
    gate = tmp_path / "gate"
    quiet = home.add("a", download=f"echo Fetching the list; while [ ! -e {gate} ]; do sleep 0.05; done")

    def said():
        with home.read() as conn:
            found = ahead.for_rows(conn, [st.require_job(conn, quiet)]).get(quiet) or {}
        return found.get("download") or {}
    until(agent, lambda: said().get("last_line"))
    assert said()["what"] == "step" and said()["last_line"] == "Fetching the list" and said()["quiet_s"] < 15
    gate.touch()
