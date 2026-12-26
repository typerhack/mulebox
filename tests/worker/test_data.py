"""What a project keeps fresh on the node (design.md, Data a project keeps fresh; M16.23)."""

import os
import signal
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from mulebox import cli
from mulebox.common import fresh_data
from mulebox.common.config import ConfigError, load_project_config
from mulebox.common.data_config import DataSource
from mulebox.common.errors import MuleboxError
from mulebox.worker import agent_data, caches, data_commands, data_fetch, data_store
from mulebox.worker.agent_data import KeepingFresh

HOUR = 3600
GOOD = 'date +%s%N > "$MULEBOX_DATA_DIR/list"'


def source(fetch=GOOD, name="scan", every_s=6 * HOUR, max_age_s=24 * HOUR):
    return DataSource(name, fetch, every_s, max_age_s)


def fetch(paths, entry, limit_s=20.0, enough=lambda _: False):
    return data_fetch.fetch(paths, entry, data_store.remover(paths, entry.project, "w"), limit_s,
                            os.environ, enough)


def project(tmp_path, data):
    (tmp_path / ".mulebox.yml").write_text(f"project: example-app\njobs: {{check: 'true'}}\n{data}")
    return tmp_path / ".mulebox.yml"


# -- the setting ---------------------------------------------------------------------------

def test_the_setting_reads_times_and_gives_max_age_a_default(tmp_path):
    path = project(tmp_path, "data:\n  a: {fetch: x, every: 6h}\n  b: {fetch: y, every: 1h, max_age: 2d}\n")
    assert load_project_config(path).data == (
        DataSource("a", "x", 6 * HOUR, 24 * HOUR), DataSource("b", "y", HOUR, 48 * HOUR))


@pytest.mark.parametrize("data, says", [
    ("data: {a: {fetch: x}}", "data.a.every"),
    ("data: {a: {fetch: x, every: 30m}}", "between 1h and 30d"),
    ("data: {a: {fetch: x, every: 6}}", "data.a.every"),
    ("data: {a: {fetch: x, every: 6h, max_age: 1h}}", "must not be shorter"),
    ("data: {../a: {fetch: x, every: 6h}}", "a name may only"),
    ("data: {a: {fetch: x, every: 6h, when: now}}", "when"),
])
def test_a_setting_that_cannot_work_is_refused(tmp_path, data, says):
    with pytest.raises(ConfigError, match=says):
        load_project_config(project(tmp_path, data + "\n"))


# -- copies ----------------------------------------------------------------------------------

def test_a_copy_stays_for_its_readers_four_hours_after_a_newer_one(paths):
    entry = data_store.register(paths, "example-app", source())
    made = [fetch(paths, entry) for _ in range(3)]
    assert [one.path for one in entry.copies()] == [one.path for one in made]
    for one, hours in zip(made, (9, 5, 3)):
        one.path.rename(one.path.with_name(str(int((time.time() - hours * HOUR) * 1000))))
    fetch(paths, entry)
    ages = [round((time.time() - one.at) / HOUR) for one in entry.copies()]
    assert ages == [5, 3, 0] and not list(entry.folder.glob("incoming-*"))


@pytest.mark.parametrize("bad, why", [
    ("echo half > list; echo no network; exit 7", "exit 7): no network"),
    ("echo half > list; false | true", "exit 1"),
    ("true", "wrote nothing"),
])
def test_a_failed_fetch_leaves_the_old_copy_and_says_why(paths, bad, why):
    entry = data_store.register(paths, "example-app", source(f"[ -e ../go ] && {{ {bad}; exit; }}; echo 1 > list"))
    first = fetch(paths, entry)
    (entry.folder / "go").touch()
    for tries in (1, 2):
        with pytest.raises(data_fetch.FetchFailed):
            fetch(paths, entry)
        assert entry.failures()["tries"] == tries and why in entry.failures()["why"]
    assert entry.newest() == first and (first.path / "list").read_text() == "1\n"
    assert not list(entry.folder.glob("incoming-*"))
    (entry.folder / "go").unlink()
    fetch(paths, entry)
    assert entry.failures() == {}


def test_a_fetch_that_takes_too_long_is_stopped_with_what_it_started(paths):
    entry = data_store.register(paths, "example-app", source(
        "(trap '' TERM; exec sleep 60) & echo $! > ../pid; wait"))
    with pytest.raises(data_fetch.FetchFailed, match="too long"):
        fetch(paths, entry, limit_s=1.0)
    pid = int((entry.folder / "pid").read_text())
    for _ in range(50):
        if subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()[:1] in ("", "Z"):
            return
        time.sleep(0.1)
    pytest.fail("the command's own child still runs")


def test_a_long_fetch_says_that_it_goes_on(paths, monkeypatch):
    monkeypatch.setattr(data_fetch, "BEAT_S", 0.2)
    entry, heard = data_store.register(paths, "example-app", source(f"sleep 0.7; {GOOD}")), []
    copy = data_fetch.fetch(paths, entry, data_store.remover(paths, "example-app", "w"), 20.0, os.environ, beat=heard.append)
    assert copy == entry.newest()
    assert len(heard) >= 2 and heard == sorted(heard)


def test_a_copy_made_while_this_one_waited_is_used(paths):
    entry = data_store.register(paths, "example-app", source("echo x >> ../runs; sleep 1; echo 1 > list"))
    found = []
    both = [threading.Thread(target=lambda: found.append(
        fetch(paths, entry, enough=data_commands._young))) for _ in range(2)]
    for one in both:
        one.start()
    for one in both:
        one.join()
    assert found[0] == found[1] and (entry.folder / "runs").read_text() == "x\n"


def test_a_removed_project_is_not_made_again_by_a_fetch_that_was_running(paths):
    entry = data_store.register(paths, "example-app", source("echo 1 > list; touch ../on; sleep 2"))
    failed = []

    def run():
        try:
            fetch(paths, entry)
        except data_fetch.FetchFailed as exc:
            failed.append(str(exc))
    running = threading.Thread(target=run)
    running.start()
    while not (entry.folder / "on").exists():
        time.sleep(0.02)
    caches.clear(paths, "example-app")
    again = data_store.register(paths, "example-app", entry.source)  # a run asks right after
    (again.folder / "lock").touch()
    (again.folder / "incoming-other").mkdir()
    running.join()
    assert failed and not again.copies() and again.failures() == {}
    assert (again.folder / "incoming-other").exists()


def test_a_changed_command_starts_with_no_copy(paths):
    old = data_store.register(paths, "example-app", source())
    fetch(paths, old)
    new = data_store.register(paths, "example-app", source("echo 2 > list"))
    assert new.newest() is None and old.newest() is not None
    slower = data_store.register(paths, "example-app", source(every_s=12 * HOUR))
    assert slower.newest() == old.newest()


def test_when_it_is_due(paths):
    entry = data_store.register(paths, "example-app", source())
    assert entry.due_at() == 0.0
    copy = fetch(paths, entry)
    assert entry.due_at() == copy.at + 6 * HOUR
    now = copy.at + 7 * HOUR
    (entry.folder / "failed.json").write_text(f'{{"tries": 3, "at": {now}, "why": "x"}}')
    assert entry.due_at() == now + 4 * data_store.RETRY_S


def test_what_no_run_uses_goes_sooner_once_replaced(paths):
    now, day = time.time(), 86400
    old = data_store.register(paths, "example-app", source("a"), now - 3 * day)
    only = data_store.register(paths, "example-app", source("b", name="other"), now - 3 * day)
    assert data_store.unused(data_store.entries(paths), now) == []
    new = data_store.register(paths, "example-app", source("c"), now)
    assert data_store.unused([old, only, new], now) == [old]
    assert data_store.unused([old, only, new], now + 12 * day) == [old, only]


def test_a_run_that_comes_while_it_would_be_removed_keeps_it(paths, monkeypatch):
    entry, now = data_store.register(paths, "example-app", source(), time.time() - 20 * 86400), time.time()
    first = data_store.unused

    def asked_meanwhile(found, at):
        gone = first(found, at)
        os.utime(entry.folder / "used", (now, now))
        return gone
    monkeypatch.setattr(data_store, "unused", asked_meanwhile)
    assert data_store.remove_unused(paths, "w", now) == [] and entry.folder.is_dir()


def test_runs_that_ask_first_at_once_all_register(paths):
    failed = []

    def ask():
        try:
            data_store.register(paths, "example-app", source())
        except Exception as exc:  # noqa: BLE001
            failed.append(exc)
    many = [threading.Thread(target=ask) for _ in range(16)]
    for one in many:
        one.start()
    for one in many:
        one.join()
    assert failed == [] and len(data_store.entries(paths)) == 1


def test_the_nodes_own_fetch_does_nothing_when_a_run_was_first(paths):
    entry = data_store.register(paths, "example-app", source())
    copy = fetch(paths, entry)
    assert fetch(paths, entry, enough=lambda one: one.due_at() > time.time()) == copy


def test_clearing_the_projects_caches_removes_copies_and_schedule(paths):
    fetch(paths, data_store.register(paths, "example-app", source()))
    caches.clear(paths, "example-app")
    assert data_store.entries(paths) == [] and not paths.packages_dir("example-app").exists()


def test_a_link_in_place_of_an_entry_is_not_followed(paths, tmp_path):
    entry = data_store.register(paths, "example-app", source())
    entry.folder.rename(tmp_path / "elsewhere")
    entry.folder.symlink_to(tmp_path / "elsewhere")
    assert data_store.entries(paths) == []
    with pytest.raises(MuleboxError):
        data_store.register(paths, "example-app", source())


# -- what a run asks --------------------------------------------------------------------------

@pytest.fixture
def here(tmp_path, node, paths, monkeypatch):
    """`ask(data)`: `mulebox data path scan` in a project with that setting."""
    monkeypatch.setattr(data_commands, "_node", lambda: (node, paths))
    before = signal.getsignal(signal.SIGTERM)
    folder = tmp_path / "checkout"
    folder.mkdir()
    monkeypatch.chdir(folder)

    def ask(fetch=GOOD, name="scan"):
        project(folder, f"data:\n  scan:\n    fetch: '{fetch}'\n    every: 6h\n    max_age: 1d\n")
        return cli.main(["data", "path", name])
    yield ask
    signal.signal(signal.SIGTERM, before)


def test_the_first_run_fetches_and_the_next_reads_the_copy(here, paths, capsys):
    assert here() == 0
    first = capsys.readouterr()
    assert "no copy yet" in first.err and os.path.isfile(f"{first.out.strip()}/list")
    assert here() == 0
    second = capsys.readouterr()
    assert second.out == first.out and "fetching" not in second.err


def test_a_copy_past_its_age_is_fetched_again_and_never_handed_out(here, paths, capsys):
    flaky = "[ ! -e ../../../down ] && echo 1 > list"
    assert here(flaky) == 0
    [entry] = data_store.entries(paths)
    copy = entry.newest()
    old = entry.folder / "copies" / str(int((time.time() - 25 * HOUR) * 1000))
    copy.path.rename(old)
    (paths.packages_dir("example-app") / "down").touch()
    capsys.readouterr()
    assert here(flaky) == 1
    said = capsys.readouterr()
    assert said.out == "" and "error [data.fetch]" in said.err
    (paths.packages_dir("example-app") / "down").unlink()
    assert here(flaky) == 0
    assert capsys.readouterr().out.strip() != str(old)


def test_a_name_the_project_does_not_have(here, capsys):
    assert here(name="other") == 1
    assert "it has: scan" in capsys.readouterr().err


def test_away_from_a_node_it_says_so(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(data_commands, "node_config_path", lambda: tmp_path / "none.toml")
    assert cli.main(["data", "path", "scan"]) == 1
    assert "error [data.not_here]" in capsys.readouterr().err


# -- the node's own fetches ---------------------------------------------------------------------

class Node(KeepingFresh):
    def __init__(self, node, paths):
        self.node, self.paths, self.docker, self.supervisor = node, paths, None, None
        self.active, self.finishing, self.able, self.rest = {}, [], True, False
        self.machine = SimpleNamespace(job_env={}, search_path=None, job_path=())
        self.started, self.stopped, self.code = [], [], None
        self._data_heard({"data_off": []})
        self.executor = SimpleNamespace(start=lambda spec: self.started.append(spec) or spec,
                                        poll=lambda _: self.code, stop=self.stopped.append)

    def _ahead_able(self):
        return self.able

    def _health_report(self, now):
        return {"resting": self.rest}


@pytest.fixture
def keeper(node, paths):
    return Node(node, paths)


def test_it_fetches_one_at_a_time_when_due_and_quiet(keeper, paths):
    first = data_store.register(paths, "example-app", source())
    data_store.register(paths, "example-api", source("echo 1 > list"))
    fetch(paths, first)
    now = time.time() + 7 * HOUR
    keeper._data_tick(now, False)
    [spec] = keeper.started
    assert spec.argv[-2:] == ("example-api", data_store.key_of(source("echo 1 > list")))
    assert spec.cores == agent_data.CORES and spec.name.startswith("mulebox-job-")
    keeper._data_tick(now + 6, False)
    assert len(keeper.started) == 1
    keeper.code = 0
    keeper._data_tick(now + 12, False)
    assert len(keeper.started) == 1
    keeper._data_tick(now + 80, False)
    assert len(keeper.started) == 2


def test_a_busy_node_waits_an_hour_and_no_longer(keeper, paths):
    copy = fetch(paths, data_store.register(paths, "example-app", source()))
    keeper.active = {"a": 1}
    due = copy.at + 6 * HOUR
    keeper._data_tick(due + 120, False)
    assert keeper.started == []
    keeper._data_tick(due + agent_data.PATIENCE_S + 1, False)
    assert len(keeper.started) == 1


@pytest.mark.parametrize("stop", ["removing", "isolated"])
def test_it_stops_for_a_removal_and_where_every_job_is_isolated(keeper, paths, stop):
    data_store.register(paths, "example-app", source())
    keeper._data_tick(time.time(), False)
    keeper.able = stop != "isolated"
    keeper._data_tick(time.time() + 1, stop == "removing")
    assert keeper._data["beside"].wait(5) and len(keeper.stopped) == 1
    keeper._data_tick(time.time() + 500, stop == "removing")
    assert len(keeper.started) == 1


def test_what_no_run_uses_is_removed_and_not_fetched(keeper, paths):
    entry = data_store.register(paths, "example-app", source(), time.time() - 20 * 86400)
    keeper._data_tick(time.time(), False)
    assert keeper._data["beside"].wait(5) and not entry.folder.exists() and keeper.started == []


def test_nothing_starts_before_the_coordinator_said_what_is_off(node, paths):
    data_store.register(paths, "example-app", source())
    keeper = Node(node, paths)
    keeper._data["off"] = None
    keeper._data_tick(time.time(), False)
    assert keeper.started == []
    keeper._data_heard({})  # a coordinator before 1.204
    keeper._data_tick(time.time() + 61, False)
    assert len(keeper.started) == 1


def test_switched_off_is_not_fetched_until_asked_for_now(keeper, paths):
    entry = data_store.register(paths, "example-app", source())
    off = {"data_off": [["example-app", "scan"]]}
    keeper._data_heard(off)
    keeper.active = {"a": 1}
    keeper._data_tick(time.time(), False)
    assert keeper.started == []
    keeper._data_heard({**off, "data_fetch": [["example-app", "scan"], ["example-app", "gone"], "x"]})
    assert keeper._data_fields(time.time())["fresh_data"][0]["asked"] is True
    now = time.time() + 1
    keeper._data_tick(now, False)
    assert "--if-due" not in keeper.started[0].argv
    [said] = keeper._data_fields(now)["fresh_data"]
    assert said["fetching_since"] == now and not said["asked"]
    keeper.code = 0
    fetch(paths, entry)
    keeper._data_tick(now + 6, False)
    [said] = fresh_data.checked(keeper._data_fields(now + 6)["fresh_data"])
    assert said["fetching_since"] is None and said["size"] > 0 and said["copy_at"] == entry.newest().at
    assert said["fetch"] == GOOD and said["failed"] is None


def test_only_the_command_asked_with_last_is_told(keeper, paths):
    now = time.time()
    data_store.register(paths, "example-app", source("old"), now - 60)
    data_store.register(paths, "example-app", source("new"), now)
    assert [one["fetch"] for one in keeper._data_fields(now)["fresh_data"]] == ["new"]


def test_the_units_command_is_the_real_one(keeper, node, paths, monkeypatch, capsys):
    entry = data_store.register(paths, "example-app", source())
    keeper._data_tick(time.time(), False)
    argv = keeper.started[0].argv
    assert argv[:3] == (sys.executable, "-m", "mulebox")
    monkeypatch.setattr(data_commands, "_node", lambda: (node, paths))
    before = signal.getsignal(signal.SIGTERM)
    try:
        assert cli.main(list(argv[3:])) == 0
        assert entry.newest() is not None
        assert cli.main(["data", "list"]) == 0
    finally:
        signal.signal(signal.SIGTERM, before)
    assert entry.folder.name in capsys.readouterr().out
