"""An isolated runner's container outlives a worker restart (place_handover.py)."""

import json
import subprocess
import threading

import pytest

from mulebox.common.gate_files import ADMITTED
from mulebox.runners.hooks import KEY_ENV
from mulebox.runners import place, place_container, place_handover, place_manage, supervise
from mulebox.worker.docker import DockerError

from .test_place_parts import REPO, FakeDocker
from .test_place_run import FakeGh, add


class DeleteGh(FakeGh):
    """GitHub: a DELETE answers `deleted` (False: it gave the runner a job)."""

    def __init__(self, deleted=True, **kw):
        super().__init__(**kw)
        self.deleted = deleted

    def __call__(self, argv):
        done = super().__call__(argv)
        if "DELETE" in argv and not self.deleted:
            return subprocess.CompletedProcess(argv, 1, "", "Runner is still running a job")
        return done


class LiveDocker(FakeDocker):
    """Docker with containers that keep running until `ended`."""

    silent = False  # it answers no question

    def __init__(self, running=()):
        super().__init__()
        self.live = set(running)

    def run(self, *args, **kw):
        if args[:2] == ("rm", "--force"):
            self.live.discard(args[-1])
        if self.silent and args[0] in ("inspect", "ps"):
            raise DockerError("no answer from the daemon")
        if args[0] == "inspect":
            self.calls.append(args)
            return "true" if args[-1] in self.live else "false"
        return super().run(*args, **kw)


class StopOnStart:
    """The `docker run` client: the worker is told to stop as soon as the container starts;
    the client then dies of the same signal, the container does not."""

    def __init__(self, stop, docker, container, io_dir, ask):
        self.stdin, self.stop, self.code = self, stop, None
        self.docker, self.container, self.io_dir, self.ask = docker, container, io_dir, ask

    def write(self, data):
        self.docker.live.add(self.container)
        if self.ask:
            (self.io_dir / "request.json").write_text(json.dumps({"GITHUB_ACTOR": "alice"}))
        self.stop.set()

    def close(self):
        pass

    def poll(self):
        return self.code  # the client lives on: it ignores the stop signal

    def wait(self, timeout=None):
        return self.code

    def kill(self):
        self.code = -9


def run_round(machine, paths, monkeypatch, gh, ask):
    """One round in which the worker is told to stop; returns its parts and the client."""
    folder = add(machine, FakeGh())
    released = []
    monkeypatch.setattr(place.hooks, "completed", lambda *a, **k: released.append(1))
    monkeypatch.setattr(place, "POLL_S", 0.0)
    docker, stop = LiveDocker(), threading.Event()

    def popen(argv, **_):
        name = argv[argv.index("--name") + 1]
        io_dir = folder / ("io-" + name.rsplit("-", 1)[1])
        return StopOnStart(stop, docker, name, io_dir, ask)

    clients = []

    def popen_kept(argv, **kw):
        clients.append(popen(argv, **kw))
        return clients[-1]

    runner = place.Place(folder, "build-1", None, paths, stop=stop, docker=docker, gh=gh,
                         version=lambda: "2.338.2", popen=popen_kept)
    runner.clients = clients
    released.clear()
    runner.round()
    return folder, runner, docker, released


def test_the_container_has_no_signal_passed_on(tmp_path):
    argv = place_container.run_argv("c", "p", "img", hooks_dir=tmp_path, io_dir=tmp_path,
                                    diag_dir=tmp_path, memory_mb=1024)
    assert "--sig-proxy=false" in argv and "--rm" in argv


def test_a_job_that_asked_outlives_the_worker(machine, paths, monkeypatch):
    folder, runner, docker, released = run_round(machine, paths, monkeypatch, DeleteGh(), True)
    assert runner.handed_over and len(docker.live) == 1
    assert (folder / ".mulebox-place").exists()  # supervision keeps its slot
    assert released == [1]  # only the one before the round: its reservation stays
    assert (folder / ".mulebox-round").read_text().startswith("unanswered ")  # for the next one
    assert runner.clients[0].code == -9  # its client is killed, so the worker's stop is quick


def test_a_runner_github_gave_a_job_outlives_the_worker(machine, paths, monkeypatch):
    gh = DeleteGh(deleted=False)
    folder, runner, docker, released = run_round(machine, paths, monkeypatch, gh, False)
    assert runner.handed_over and len(docker.live) == 1
    assert [c for c in gh.calls if "DELETE" in c]


def test_an_idle_runner_github_deleted_goes_with_the_worker(machine, paths, monkeypatch):
    gh = DeleteGh(deleted=True)
    folder, runner, docker, released = run_round(machine, paths, monkeypatch, gh, False)
    assert not runner.handed_over and not docker.live
    assert not (folder / ".mulebox-place").exists() and released == [1, 1]


def held_place(machine, paths, monkeypatch, gh, request=None, answer=None):
    folder = add(machine, FakeGh())
    container = place_handover.container_name("place-1", "abcd1234")
    io_dir = folder / "io-abcd1234"
    io_dir.mkdir()
    if request is not None:
        (io_dir / "request.json").write_text(json.dumps(request))
    if answer is not None:
        (io_dir / "answer.json").write_text(json.dumps(answer))
    (folder / ".mulebox-place").write_text(container + "\n")
    docker = LiveDocker([container])
    released = []
    monkeypatch.setattr(place.hooks, "completed", lambda *a, **k: released.append(1))
    monkeypatch.setattr(place, "POLL_S", 0.0)
    runner = place.Place(folder, "build-1", None, paths, stop=threading.Event(), docker=docker,
                         gh=gh, version=lambda: "2.338.2", popen=None)
    return folder, runner, docker, container, io_dir, released


def test_the_next_worker_answers_a_job_and_ends_its_round(machine, paths, monkeypatch):
    folder, runner, docker, container, io_dir, released = held_place(
        machine, paths, monkeypatch, FakeGh(), request={"GITHUB_ACTOR": "alice"})
    decided = []

    def handle(request, **kw):
        decided.append(request)
        docker.live.discard(container)  # granted, the job runs and ends
        return True, "mulebox: slot granted", False

    monkeypatch.setattr(place.place_bridge, "handle", handle)
    runner.round()
    assert decided and json.loads((io_dir / "answer.json").read_text())["ok"] is True
    assert released and not (folder / ".mulebox-place").exists()
    assert ("rm", "--force", container) in docker.calls  # the round ended as usual
    assert not [c for c in docker.calls if c and c[0] == "build"]  # no new container yet


def test_an_answered_job_is_not_decided_again(machine, paths, monkeypatch):
    folder, runner, docker, container, io_dir, released = held_place(
        machine, paths, monkeypatch, FakeGh(), request={"GITHUB_ACTOR": "alice"},
        answer={"ok": True, "message": ""})
    monkeypatch.setattr(place.place_bridge, "handle", lambda *a, **k: 1 / 0)
    polls = []

    def inspect_then_end(*args, **kw):
        polls.append(1)
        if len(polls) > 3:
            docker.live.discard(container)
        return LiveDocker.run(docker, *args, **kw)

    monkeypatch.setattr(docker, "run", inspect_then_end)
    runner.round()
    assert released and not (folder / ".mulebox-place").exists()


def test_a_held_container_is_kept_again_when_github_lists_no_runner(machine, paths,
                                                                    monkeypatch):
    folder, runner, docker, container, io_dir, released = held_place(
        machine, paths, monkeypatch, FakeGh(listed=""))
    runner.stop.set()
    runner._watch(place_handover.Held(docker, container), container, io_dir, REPO, None)
    assert runner.handed_over and container in docker.live


def never():
    raise AssertionError("Docker answers, so nothing is waited for")


def test_held_needs_a_running_container_of_its_own_place(machine, paths):
    folder = add(machine, FakeGh())
    (folder / "io-abcd1234").mkdir()
    for marker in ("mulebox-place-other-abcd1234", "mulebox-place-place-1-../../x"):
        (folder / ".mulebox-place").write_text(marker + "\n")
        assert place_handover.held(LiveDocker([marker]), "place-1", folder, "io-", never) is None
    name = "mulebox-place-place-1-abcd1234"
    (folder / ".mulebox-place").write_text(name + "\n")
    assert place_handover.held(LiveDocker(), "place-1", folder, "io-", never) is None  # not running
    assert place_handover.held(LiveDocker([name]), "place-1", folder, "io-", never) == (
        name, folder / "io-abcd1234")


GATE = {"GITHUB_REPOSITORY": REPO, "GITHUB_ACTOR": "alice", "GITHUB_JOB": "mulebox-gate"}


def next_worker(folder, paths, monkeypatch, docker):
    """The worker after the upgrade: its place, and the rounds whose questions it answered. The
    container ends once its job has an answer."""
    served, run = [], docker.run

    def run_until_answered(*args, **kw):
        if list(folder.glob("io-*/answer.json")):
            docker.live.clear()
        return run(*args, **kw)

    monkeypatch.setattr(docker, "run", run_until_answered)
    monkeypatch.setattr(place.place_bridge, "handle", lambda *a, **k: (True, "granted", False))
    monkeypatch.setattr(place.place_bridge.place_gate, "serve",
                        lambda io_dir, **kw: served.append(kw))
    return place.Place(folder, "build-1", None, paths, stop=threading.Event(), docker=docker,
                       gh=FakeGh(), version=lambda: "2.338.2", popen=None), served


@pytest.mark.parametrize("asked_before", [True, False])
def test_a_gate_job_waiting_through_an_upgrade_gets_its_answer(machine, paths, monkeypatch,
                                                              asked_before):
    """Whether its job had asked when the worker stopped, or came to the idle container later."""
    folder, _, docker, _ = run_round(machine, paths, monkeypatch, DeleteGh(deleted=False),
                                     asked_before)
    [io_dir] = folder.glob("io-*")
    (io_dir / "request.json").write_text(json.dumps(GATE))
    runner, served = next_worker(folder, paths, monkeypatch, docker)
    runner.round()
    assert json.loads((io_dir / "answer.json").read_text())[ADMITTED] is True
    [kw] = served
    assert kw["reservation"] == place.place_bridge.job_env(GATE, io_dir, "place-1")[KEY_ENV]
    assert not (folder / ".mulebox-round").exists()  # nothing left for a later worker


def test_a_job_already_let_in_cannot_pass_for_a_waiting_gate_job(machine, paths, monkeypatch):
    """Its steps can rewrite the round's folder: take the answer away, claim another job."""
    folder, _, docker, _ = run_round(machine, paths, monkeypatch, DeleteGh(), True)
    [io_dir] = folder.glob("io-*")
    (io_dir / "request.json").write_text(json.dumps({**GATE, "GITHUB_JOB": "tests"}))
    monkeypatch.setattr(place.place_bridge, "handle", lambda *a, **k: (True, "granted", False))
    second = place.Place(folder, "build-1", None, paths, stop=threading.Event(), docker=docker,
                         gh=FakeGh(), version=lambda: "2.338.2", popen=None)
    write = place.place_bridge.answer

    def answer_then_stop(*args, **kw):
        write(*args, **kw)
        second.stop.set()  # the next upgrade, with the job running

    with monkeypatch.context() as stopping:
        stopping.setattr(place.place_bridge, "answer", answer_then_stop)
        second.round()
    assert second.handed_over and docker.live
    assert json.loads((io_dir / "answer.json").read_text())["ok"] is True
    assert not (folder / ".mulebox-round").exists()
    (io_dir / "answer.json").unlink()
    (io_dir / "request.json").write_text(json.dumps(GATE))
    runner, served = next_worker(folder, paths, monkeypatch, docker)
    runner.round()
    assert ADMITTED not in json.loads((io_dir / "answer.json").read_text()) and served == []


@pytest.mark.parametrize("answered", ["tests", None])
def test_an_older_worker_in_between_leaves_nothing_to_trust(machine, paths, monkeypatch, answered):
    """Upgrade, rollback, upgrade: every mulebox since 1.4.0 writes its process id to
    `.mulebox-round` as its round starts and removes the file as it ends; one killed leaves it."""
    folder, _, docker, _ = run_round(machine, paths, monkeypatch, DeleteGh(), True)
    [io_dir] = folder.glob("io-*")
    (folder / ".mulebox-round").write_text("4242\n")  # the older one took the container over,
    if answered:  # let an ordinary job in and stopped
        (folder / ".mulebox-round").unlink()
    (io_dir / "request.json").write_text(json.dumps(GATE))  # the job's own forgery
    runner, served = next_worker(folder, paths, monkeypatch, docker)
    runner.round()
    said = json.loads((io_dir / "answer.json").read_text())
    assert said["ok"] is True and ADMITTED not in said and served == []


def test_a_gate_job_may_ask_after_two_upgrades_in_a_row(machine, paths, monkeypatch):
    folder, _, docker, _ = run_round(machine, paths, monkeypatch, DeleteGh(), True)
    [io_dir] = folder.glob("io-*")
    (io_dir / "request.json").write_text(json.dumps(GATE))
    second, _ = next_worker(folder, paths, monkeypatch, docker)
    second.stop.set()
    second.round()
    assert second.handed_over and not (io_dir / "answer.json").exists()
    third, served = next_worker(folder, paths, monkeypatch, docker)
    third.round()
    assert json.loads((io_dir / "answer.json").read_text())[ADMITTED] is True and served


@pytest.mark.parametrize("left", [None, "unanswered mulebox-place-place-1-zzzz9999\n"])
def test_a_container_no_worker_vouched_for_may_not_ask(machine, paths, monkeypatch, left):
    """One an older mulebox left, or a word about another container."""
    folder, _, docker, _, io_dir, _ = held_place(machine, paths, monkeypatch, FakeGh(),
                                                 request=GATE)
    if left is not None:
        (folder / ".mulebox-round").write_text(left)
    runner, served = next_worker(folder, paths, monkeypatch, docker)
    runner.round()
    said = json.loads((io_dir / "answer.json").read_text())
    assert said["ok"] is True and ADMITTED not in said and served == []


def test_a_job_is_answered_whatever_happens_to_the_nodes_files(machine, paths, monkeypatch):
    """Once its slot is granted only the answer itself is written: nothing before it can fail
    and leave the container waiting with its slot held."""
    folder, _, docker, _ = run_round(machine, paths, monkeypatch, DeleteGh(), True)
    [io_dir] = folder.glob("io-*")
    runner, _ = next_worker(folder, paths, monkeypatch, docker)

    def refuse(*a, **k):
        raise OSError("read-only")

    deciding = runner._decide

    def decide(*args):
        with pytest.MonkeyPatch.context() as broken:
            broken.setattr(place, "remove_tree", refuse)
            broken.setattr(place_handover, "remove_tree", refuse, raising=False)
            deciding(*args)
        docker.live.clear()

    monkeypatch.setattr(runner, "_decide", decide)
    runner.round()
    assert json.loads((io_dir / "answer.json").read_text())["ok"] is True


def test_remove_does_not_wait_for_a_round_left_to_a_worker_that_never_came(machine, paths,
                                                                           monkeypatch):
    folder, _, docker, _ = run_round(machine, paths, monkeypatch, DeleteGh(), True)
    assert place_handover.vouched(paths, folder)
    place_manage.remove_isolated(machine, "place-1", gh=FakeGh(), docker=docker, wait_s=0)
    assert not folder.exists()


def asked_again(monkeypatch, runner, then, times=3):
    """What the place does each time it waits; `then` after `times` waits."""
    waits, wait = [], runner.stop.wait

    def waited(seconds):
        waits.append(seconds)
        if len(waits) == times:
            then()
        return wait(0)
    monkeypatch.setattr(runner.stop, "wait", waited)
    return waits


def test_a_docker_that_cannot_say_ends_no_run_at_a_takeover(machine, paths, monkeypatch):
    folder, runner, docker, container, io_dir, released = held_place(
        machine, paths, monkeypatch, FakeGh(), request={"GITHUB_ACTOR": "alice"}, answer={"ok": True, "message": ""})
    docker.silent = True
    seen = []

    def answers():
        seen.append((container in docker.live, list(released), (folder / ".mulebox-place").exists()))
        docker.silent = False
        asked_again(monkeypatch, runner, lambda: docker.live.discard(container))  # taken over, and followed
    waits = asked_again(monkeypatch, runner, answers)
    runner.round()
    assert seen == [(True, [], True)] and waits[:3] == [place.ASK_AGAIN_S] * 3
    assert released == [1] and not docker.live and not (folder / ".mulebox-place").exists()


def test_a_docker_that_cannot_say_ends_no_run_that_is_followed(machine, paths, monkeypatch):
    folder, runner, docker, container, io_dir, released = held_place(
        machine, paths, monkeypatch, FakeGh(), request={"GITHUB_ACTOR": "alice"}, answer={"ok": True, "message": ""})

    came = []

    def back():
        came.append((container in docker.live, list(released)))
        docker.live.discard(container)
        docker.silent = False
    asked_again(monkeypatch, runner, lambda: (setattr(docker, "silent", True),
                                              asked_again(monkeypatch, runner, back)))
    runner.round()
    assert came == [(True, [])] and released == [1]


def test_a_worker_stopped_while_docker_cannot_say_leaves_it_to_the_next(machine, paths, monkeypatch):
    folder, runner, docker, container, io_dir, released = held_place(
        machine, paths, monkeypatch, FakeGh(), request={"GITHUB_ACTOR": "alice"})
    (folder / ".mulebox-round").write_text(f"unanswered {container}\n")
    docker.silent = True
    asked_again(monkeypatch, runner, runner.stop.set)
    runner.round()
    assert runner.handed_over and container in docker.live and not released
    assert ("rm", "--force", container) not in docker.calls
    assert (folder / ".mulebox-round").read_text() == f"unanswered {container}\n"  # its question is not lost


@pytest.mark.parametrize("silent", [True, False])
def test_a_new_container_is_removed_only_when_seen_not_running(silent, machine, paths, monkeypatch):
    """Docker did not say in time whether it started (mirror_mount.Mount.started)."""
    folder, runner, docker, container, io_dir, released = held_place(machine, paths, monkeypatch, FakeGh())
    docker.silent, tries = silent, []

    class Copy:
        def started(self, up, ended):
            tries.append(up() or ended())
            if len(tries) == 3:
                docker.silent = False
            return tries[-1]

        def release(self):
            pass
    if not silent:
        docker.live.clear()
    client = type("Client", (), {"stdin": type("In", (), {"write": lambda s, d: None, "close": lambda s: None})(),
                                 "poll": lambda s: None, "wait": lambda s, timeout=None: 0})()
    runner.popen = lambda *a, **k: client
    monkeypatch.setattr(runner, "_watch", lambda *a: setattr(runner, "handed_over", True) or True)
    client.kill = lambda: None
    runner._start_and_watch([], place.jit.JitRunner(1, "place-1-abcd1234", "x"), container, io_dir, REPO, Copy())
    assert (("rm", "--force", container) in docker.calls) is not silent
    assert len(tries) == (4 if silent else 1)


def test_a_run_keeps_its_slot_while_docker_cannot_say(machine, paths, monkeypatch):
    folder, _, docker, *_ = held_place(machine, paths, monkeypatch, FakeGh())
    monkeypatch.setattr("mulebox.worker.docker.Docker", lambda: docker)
    docker.silent = True
    assert supervise.place_alive(folder)
    docker.silent = False
    docker.live.clear()
    assert not supervise.place_alive(folder)
