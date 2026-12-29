"""`mulebox off` and the isolated runners (runners/place.py): their containers run while they stand by, so on
2026-12-29 it waited for three runs that were none, for as long as it was let."""

import json

import pytest

from mulebox.common import off_mark
from mulebox.runners import place_idle, place_keeper
from mulebox.worker.docker import DockerError

STANDS = "PID COMMAND\n1 /sbin/docker-init -- /entry.sh\n9 /home/runner/bin/Runner.Listener run --jitconfig x\n"
RUNS = STANDS + "42 /home/runner/bin/Runner.Worker spawnclient 118 121\n"


class Containers(dict):
    """Docker as far as place_idle.py asks: container -> what `docker top` says, or an error."""

    def __call__(self):
        return self

    broken = frozenset()  # the verbs that fail

    def run(self, verb, *args, **_):
        if verb in self.broken:
            raise DockerError("no answer from the daemon")
        if verb == "inspect":
            return "true\n" if args[-1] in self else "false\n"
        if verb == "top":
            assert args[1:] == ("-eo", "pid,args")
            if isinstance(said := self[args[0]], Exception):
                raise said
            return said
        if verb == "ps" and "--format" in args:
            return "\n".join(self)
        if verb == "ps":
            place = args[-1].rpartition("=")[2]
            return "\n".join(name for name in self if name.startswith(f"mulebox-place-{place}-"))
        assert verb == "rm"
        self.pop(args[-1])
        return ""


@pytest.fixture
def containers(monkeypatch):
    found = Containers()
    monkeypatch.setattr(place_idle, "Docker", found)
    return found


def isolated(home, containers, name, top):
    folder = home.path / ".mulebox" / "runners" / name
    folder.mkdir()
    (folder / ".mulebox-runner.json").write_text(json.dumps({"repo": "alice/example-app", "isolated": True}))
    (folder / ".mulebox-place").write_text(f"mulebox-place-{name}-abcdefgh\n")
    containers[f"mulebox-place-{name}-abcdefgh"] = top
    return folder


def test_one_that_stands_by_is_no_run_and_is_gone_before_the_worker_stops(home, typed, containers):
    home.node()
    isolated(home, containers, "ci-1", STANDS)
    home.naps = [lambda: None, containers.clear]  # the worker saw the mark
    code, out, _ = typed("off")
    assert code == 0 and "waiting for" not in out and not home.naps and home.on() == set()


def test_one_with_a_run_is_waited_for(home, typed, containers):
    home.node()
    isolated(home, containers, "ci-1", RUNS)
    home.naps = [lambda: None, containers.clear]
    code, out, _ = typed("off")
    assert code == 0 and "waiting for 1 to end: the GitHub run on runner ci-1" in out


def test_now_leaves_no_container_behind(home, typed, containers):
    home.node()
    isolated(home, containers, "ci-1", RUNS)
    code, out, _ = typed("off", "--now")
    assert code == 0 and "ends interrupted: the GitHub run on runner ci-1" in out
    assert "stopped runner ci-1" in out and not containers


def test_a_docker_that_cannot_say_is_not_taken_for_none(home, typed, containers, monkeypatch):
    home.node()
    isolated(home, containers, "ci-1", DockerError("it hangs"))
    monkeypatch.setattr("mulebox.power.wait.WORKER_SAYS_S", -1.0)
    code, _, err = typed("off")
    assert code == 1 and "`mulebox off --now` does not wait" in err and "worker" in home.on()


def test_the_worker_ends_those_without_a_run_while_off_waits_and_starts_them_after(home, containers, monkeypatch):
    home.node()
    from mulebox.common.config import load_node_config
    from mulebox.worker.paths import NodePaths

    isolated(home, containers, "ci-1", STANDS)
    isolated(home, containers, "ci-2", RUNS)

    class Place:
        def __init__(self, folder, *args, stop, **kwargs):
            self.stop = stop

        def run(self):
            self.stop.wait(10)

    now = [0.0]
    keeper = place_keeper.PlaceKeeper("build-1", None, NodePaths.from_config(load_node_config().roots), make=Place,
                                      clock=lambda: now[0])

    def sync():
        now[0] += place_keeper.SYNC_S
        keeper.sync()
        return set(keeper.running)
    mark = [None]
    monkeypatch.setattr(off_mark, "read", lambda *a: mark[0])
    try:
        assert sync() == {"ci-1", "ci-2"}
        mark[0] = {"state": "turning-off"}
        assert sync() == {"ci-2"}
        for thread in keeper.stopping.values():
            thread.join(5)
        del containers["mulebox-place-ci-1-abcdefgh"]
        assert sync() == {"ci-2"}, "none is started while it waits"
        mark[0] = None
        assert sync() == {"ci-1", "ci-2"}, "`off` was given up"
    finally:
        keeper.shutdown()


def with_a_slot(home, folder):
    """The run of `folder`'s runner holds a slot, as its hook asked for it."""
    home.ask("claim", worker="build-1", capabilities=[], free_slots=0, slots=2)
    said = home.ask("reserve", worker="build-1", runner=folder.name, repository="alice/example-app",
                    idempotency_key="run-1", workflow="ci", job="check", ref="main", run_id="1", run_number="1",
                    run_attempt="1", sha="a" * 40).body
    assert home.ask("acquire", job_id=said["job_id"], slots=2).body["state"] == "running"
    (folder / ".mulebox-reservation").write_text(said["job_id"] + "\n")
    return said["job_id"]


def test_now_releases_the_slot_of_the_run_it_cuts_so_a_second_off_waits_for_nothing(home, typed, containers):
    home.node()
    folder = isolated(home, containers, "ci-1", RUNS)
    job_id = with_a_slot(home, folder)
    assert typed("off", "--now")[0] == 0
    assert not (folder / ".mulebox-reservation").exists()
    assert home.ask("status", job_id=job_id).body["outcome"] == "interrupted"
    code, out, _ = typed("off")
    assert code == 0 and "waiting for" not in out


def test_a_slot_left_by_an_earlier_off_is_released_too(home, typed, containers):
    home.node()
    folder = isolated(home, containers, "ci-1", RUNS)
    assert typed("off", "--now")[0] == 0
    (folder / ".mulebox-reservation").write_text("job-01ARZ3NDEKTSV4RRFFQ69G5FAV\n")
    code, out, _ = typed("off")
    assert code == 0 and "waiting for" not in out and not (folder / ".mulebox-reservation").exists()


def test_an_inspect_that_fails_is_not_taken_for_a_stopped_container(home, containers):
    home.node()
    folder = isolated(home, containers, "ci-1", RUNS)
    containers.broken = {"inspect"}
    assert place_idle.up(folder) is None and place_idle.on_a_run(folder) is None  # it is in the list
    containers.broken = {"inspect", "ps"}
    assert place_idle.on_a_run(folder) is None
    containers.broken = {"inspect"}
    containers.clear()
    assert place_idle.on_a_run(folder) is False  # gone, as the list says


def test_off_does_not_go_on_while_docker_cannot_be_asked(home, typed, containers, monkeypatch):
    home.node()
    isolated(home, containers, "ci-1", RUNS)
    containers.broken = {"inspect"}
    monkeypatch.setattr("mulebox.power.wait.WORKER_SAYS_S", -1.0)
    assert typed("off")[0] == 1 and containers and "worker" in home.on()


def test_a_container_whose_marks_the_worker_took_away_is_still_ended(home, typed, containers, monkeypatch):
    """The worker ended the round, Docker did not remove its container, and only the label tells of it."""
    home.node()
    folder = isolated(home, containers, "ci-1", RUNS)
    (folder / ".mulebox-place").unlink()
    monkeypatch.setattr(place_idle.time, "sleep", lambda s: None)
    containers.broken = {"rm"}
    assert typed("off", "--now")[0] == 1 and home.mark["state"] == "turning-off"
    containers.broken = frozenset()
    code, out, _ = typed("off", "--now")
    assert code == 0 and "stopped runner ci-1" in out and not containers and home.mark["state"] == "off"
    assert "stopped runner" not in typed("off")[1]  # none is left: nothing to say


@pytest.mark.parametrize("broken", [{"rm"}, {"inspect", "ps"}])
def test_a_container_that_is_not_seen_gone_is_a_failed_step(broken, home, typed, containers, monkeypatch):
    home.node()
    isolated(home, containers, "ci-1", RUNS)
    monkeypatch.setattr(place_idle.time, "sleep", lambda s: None)
    containers.broken = broken
    code, out, _ = typed("off", "--now")
    assert code == 1 and "runner ci-1: failed" in out and "stopped runner ci-1" not in out
    assert home.mark["state"] == "turning-off"
    containers.broken = frozenset()
    assert typed("off", "--now")[0] == 0 and not containers and home.mark["state"] == "off"
