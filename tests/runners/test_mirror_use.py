"""How isolated runners use the node's checkout copy (M23.14): the container's mount only with a
copy and its label always the copy mounted, the job's fetch begun after the guard and waited for
briefly after the slot, then stopped, a doubtful copy turned off for the job, retired copies kept
while a container uses them, the keeper making copies only while wanted, the copy gone with the
repository's last runner, and the reset."""

import argparse
import json
import subprocess
import threading
import time

import pytest

from mulebox.runners import commands_mirror, mirror, mirror_keeper, mirror_mount
from mulebox.runners import mirror_use, place, place_bridge, place_hook, place_keeper
from mulebox.runners import place_manage
from mulebox.runners.mirror import BrokenCopy
from mulebox.runners.mirror_git import MirrorError
from mulebox.runners.names import RunnerUsageError

from .test_place_parts import REPO, FakeDocker, place_folder, request, run_hook
from .test_place_run import FakeGh, add, make_place

SHA = "0123456789abcdef0123456789abcdef01234567"


def fake_copy(paths, gen="01kabcdefghjkmnpqrst"):
    copy = mirror.path(paths, REPO)
    (copy / "objects").mkdir(parents=True)
    (copy / mirror.GEN).write_text(gen + "\n")
    return copy, gen


def test_no_copy_no_mount_and_no_variable(paths):
    found = mirror_mount.Mount(paths, REPO)
    assert (found.args, found.gen) == ([], None)


def test_a_copy_is_mounted_whole_read_only_with_the_label_of_what_is_mounted(paths, monkeypatch):
    copy, gen = fake_copy(paths)
    found = mirror_mount.Mount(paths, REPO)
    assert found.gen == gen
    assert f"type=bind,src={copy},dst=/mulebox-mirror,readonly" in found.args
    assert "GIT_ALTERNATE_OBJECT_DIRECTORIES=/mulebox-mirror/objects" in found.args
    assert f"mulebox.mirror={gen}" in found.args
    monkeypatch.setattr(mirror, "RETIRE_WAIT_S", 0.2)
    with pytest.raises(MirrorError, match="busy"):  # no rename while Docker may still mount it
        mirror.retire(paths, REPO)
    assert found.started(lambda: True, lambda: False)
    found.release()
    assert mirror.retire(paths, REPO) == gen


def test_a_container_not_running_in_time_is_reported(paths):
    fake_copy(paths)
    found = mirror_mount.Mount(paths, REPO)
    assert found.started(lambda: False, lambda: False, wait_s=0.1, sleep=lambda s: None) is False
    found.release()
    assert mirror_mount.Mount(paths, REPO).started(lambda: False, lambda: True) is True


def test_a_round_starts_its_container_with_the_copy(machine, paths, monkeypatch):
    folder = add(machine, FakeGh())
    monkeypatch.setattr(place.hooks, "completed", lambda *a, **k: 0)
    monkeypatch.setattr(place, "POLL_S", 0.0)
    runner = make_place(paths, folder, FakeGh(), ask=False)
    runner.round()  # before the copy: as before
    assert not any("mulebox-mirror" in a for a in runner.procs[0][0])
    _, gen = fake_copy(paths)
    runner.round()
    assert any(a.endswith("dst=/mulebox-mirror,readonly") for a in runner.procs[1][0])
    assert runner.mirror_gen == gen
    assert mirror.retire(paths, REPO) == gen  # the round let go of the copy


def test_the_fetch_begins_after_the_guard_and_its_line_comes_before_the_slot(paths):
    folder, io_dir = place_folder(paths)
    order = []

    def warm():
        order.append("fetch")
        return lambda: order.append("waited") or "mulebox: the copy holds this commit"

    def reserve(env, worker, link, paths_, out):
        order.append("slot")
        out.write("mulebox: slot granted\n")
        return 0

    ok, message, _ = place_bridge.handle(request(), folder=folder, io_dir=io_dir,
                                         worker="build-1", link=None, paths=paths,
                                         reserve=reserve, warm=warm)
    assert ok and order == ["fetch", "slot", "waited"]
    assert message == "mulebox: the copy holds this commit\nmulebox: slot granted"
    order.clear()
    ok, _, _ = place_bridge.handle(request("mallory"), folder=folder, io_dir=io_dir,
                                   worker="build-1", link=None, paths=paths,
                                   reserve=reserve, warm=warm)
    assert not ok and order == []  # refused: no fetch, no slot


def wait(waiter):
    return waiter(threading.Event())


def test_start_fetches_the_runners_own_repository_and_says_how_it_went(paths):
    _, gen = fake_copy(paths)
    calls = []

    def fetch(paths_, repo, sha, *, token, limit_s, cancel, gen):
        calls.append((repo, sha, token(), gen))
        return True

    meta = {"repo": REPO, "public": True}
    asked = {**request(), "GITHUB_REPOSITORY": "someone/else", "GITHUB_SHA": SHA}
    line, usable = wait(mirror_use.start(paths, meta, gen, asked, FakeGh(), fetch=fetch))
    assert calls == [(REPO, SHA, None, gen)]  # the metadata's repository; no token when public
    assert "fetched this commit" in line and "nothing more" in line and usable


def test_start_without_a_copy_or_with_a_renewed_one_fetches_nothing(paths):
    def fetch(*a, **k):
        raise AssertionError("no fetch")

    meta = {"repo": REPO, "public": True}
    line, usable = wait(mirror_use.start(paths, meta, None, request(), FakeGh(), fetch=fetch))
    assert "no copy" in line and usable  # nothing mounted: nothing to turn off
    fake_copy(paths)
    line, usable = wait(mirror_use.start(paths, meta, "01kolderolderolderold", request(),
                                         FakeGh(), fetch=fetch))
    assert "renewed" in line and not usable


def test_a_failed_fetch_is_one_line_keeps_the_copy_on_and_the_job_goes_on(paths):
    _, gen = fake_copy(paths)
    meta = {"repo": REPO, "public": True}

    def broken(*a, **k):
        raise MirrorError("git fetch failed: fatal: unable to access")

    line, usable = wait(mirror_use.start(paths, meta, gen, request(), FakeGh(), fetch=broken))
    assert line.startswith("mulebox:") and "unable to access" in line and "as before" in line
    assert "\n" not in line and usable  # the copy is as it was: checkout fetches the rest


def test_a_slow_fetch_is_stopped_soon_after_the_slot(paths):
    _, gen = fake_copy(paths)
    stopped = []

    def slow(*a, cancel, **k):
        cancel.wait(30)
        stopped.append(cancel.is_set())
        raise MirrorError("git fetch given up and stopped")

    waiter = mirror_use.start(paths, {"repo": REPO, "public": True}, gen, request(), FakeGh(),
                              after_slot_s=0.2, fetch=slow)
    began = time.monotonic()
    line, usable = wait(waiter)
    assert time.monotonic() - began < 5 and stopped == [True]  # git killed, not left running
    assert "did not end within 0 s of the slot" in line and usable


def test_a_broken_copy_is_turned_off_and_made_again(paths):
    _, gen = fake_copy(paths)

    def broken(*a, **k):
        raise BrokenCopy("it holds 0123 without all a checkout needs")

    line, usable = wait(mirror_use.start(paths, {"repo": REPO, "public": True}, gen, request(),
                                         FakeGh(), fetch=broken))
    assert "made again" in line and not usable
    for _ in range(50):
        if mirror.retired(paths, REPO):
            break
        time.sleep(0.05)
    assert list(mirror.retired(paths, REPO)) == [gen]


def test_a_private_repository_uses_the_nodes_gh_token(paths):
    def gh(argv):
        assert argv == ["gh", "auth", "token"]
        return subprocess.CompletedProcess(argv, 0, "gho_example123\n", "")

    assert mirror_use.token({"public": False}, gh) == "gho_example123"
    assert mirror_use.token({"public": True}, gh) is None
    with pytest.raises(MirrorError):
        mirror_use.token({"public": False},
                         lambda argv: subprocess.CompletedProcess(argv, 1, "", "not logged in"))


def test_a_retired_copy_stays_while_a_container_started_with_it_runs(paths):
    _, gen = fake_copy(paths)
    assert mirror_mount.drop(FakeDocker(containers=[gen]), paths, REPO) is True
    assert list(mirror.retired(paths, REPO)) == [gen]  # an idle or kept container uses it
    assert mirror_mount.sweep(FakeDocker(containers=[]), paths) != []
    assert mirror.retired(paths, REPO) == {}


def test_a_copy_retired_while_docker_is_read_is_left_for_later(paths):
    _, first = fake_copy(paths)
    mirror.retire(paths, REPO)

    class Racing(FakeDocker):
        def run(self, *args, **kw):
            if args[0] == "ps":  # a container started with a new copy, which is then retired
                fake_copy(paths, "01knewernewernewerne")
                mirror.retire(paths, REPO)
            return super().run(*args, **kw)

    gone = mirror_mount.sweep(Racing(), paths)
    assert [p.name for p in gone] == [f".retired-example-app.git-{first}"]
    assert list(mirror.retired(paths, REPO)) == ["01knewernewernewerne"]


class DownDocker(FakeDocker):
    def run(self, *args, **kw):
        if args[0] == "ps":
            raise mirror_mount.DockerError("docker is down")
        return super().run(*args, **kw)


def test_nothing_is_swept_when_docker_cannot_say(paths):
    _, gen = fake_copy(paths)
    mirror.retire(paths, REPO)
    assert mirror_mount.sweep(DownDocker(), paths) == []
    assert list(mirror.retired(paths, REPO)) == [gen]


def test_the_keeper_makes_a_missing_copy_once_and_retries_later(machine, paths):
    folder = add(machine, FakeGh())
    made, now = [], [0.0]

    def make(paths_, repo, *, token, wanted):
        made.append((repo, token(), wanted()))
        raise MirrorError("network down")

    keeper = mirror_keeper.MirrorKeeper(paths, gh=FakeGh(), docker=FakeDocker(), make=make,
                                        clock=lambda: now[0])
    keeper.sync([folder])
    for thread in keeper.making.values():
        thread.join(5)
    keeper.sync([folder])  # failed: not again before 10 minutes
    assert made == [(REPO, None, True)]
    now[0] = 601.0
    keeper.sync([folder])
    for thread in keeper.making.values():
        thread.join(5)
    assert len(made) == 2
    fake_copy(paths)
    now[0] = 99999.0
    keeper.sync([folder])
    assert len(made) == 2  # a whole copy is never made again


def test_a_copy_is_wanted_only_while_an_isolated_runner_of_it_stays(machine, paths):
    assert not mirror_keeper.wanted(paths, REPO)
    add(machine, FakeGh())
    assert mirror_keeper.wanted(paths, REPO)
    place_manage.remove_isolated(machine, "place-1", gh=FakeGh(), docker=FakeDocker())
    assert not mirror_keeper.wanted(paths, REPO)


def test_the_place_keeper_hands_its_places_to_the_mirrors(machine, paths):
    seen = []

    class Mirrors:
        def sync(self, folders):
            seen.append([f.name for f in folders])

    class Stub:
        def __init__(self, folder, *a, stop):
            self.stop = stop

        def run(self):
            self.stop.wait(5)

    add(machine, FakeGh())
    keeper = place_keeper.PlaceKeeper("build-1", None, paths, make=Stub, mirrors=Mirrors())
    keeper.sync()
    keeper.shutdown()
    assert seen == [["place-1"]]


def test_the_copy_goes_with_the_repositorys_last_runner(machine, paths):
    add(machine, FakeGh(), count=2)
    fake_copy(paths)
    place_manage.remove_isolated(machine, "place-1-2", gh=FakeGh(), docker=FakeDocker())
    assert mirror.generation(paths, mirror.path(paths, REPO)) is not None  # place-1 uses it
    place_manage.remove_isolated(machine, "place-1", gh=FakeGh(), docker=FakeDocker())
    assert not mirror.path(paths, REPO).parent.exists()


def test_reset_retires_an_isolated_runners_copy(machine, paths, monkeypatch, capsys):
    add(machine, FakeGh())
    _, gen = fake_copy(paths)
    monkeypatch.setattr(commands_mirror, "_machine", lambda args: machine)
    monkeypatch.setattr("mulebox.worker.docker.Docker", lambda: FakeDocker(containers=[gen]))
    assert commands_mirror._reset(argparse.Namespace(runner="place-1")) == 0
    assert "retired" in capsys.readouterr().out
    assert mirror.generation(paths, mirror.path(paths, REPO)) is None
    assert list(mirror.retired(paths, REPO)) == [gen]  # a container still uses it
    with pytest.raises(RunnerUsageError):
        commands_mirror._reset(argparse.Namespace(runner="nothing"))
    assert commands_mirror._list(argparse.Namespace()) == 0
    assert REPO in capsys.readouterr().out


def round_with(machine, paths, monkeypatch, start):
    folder = add(machine, FakeGh())
    fake_copy(paths)
    monkeypatch.setattr(place.hooks, "completed", lambda *a, **k: 0)
    monkeypatch.setattr(place, "POLL_S", 0.02)  # the fake container ends after 200 polls
    monkeypatch.setattr(mirror_mount, "START_WAIT_S", 0.0)
    monkeypatch.setattr(place.guard, "refusal", lambda env, meta: None)

    def started(env, worker, link, paths_, *, sleep, out):
        out.write("mulebox: slot granted\n")
        return 0

    monkeypatch.setattr(place.hooks, "started", started)
    monkeypatch.setattr(mirror_use, "start", start)
    runner = make_place(paths, folder, FakeGh())
    runner.round()
    return json.loads((runner.procs[0][1].io_dir / "answer.json").read_text())


def test_the_answer_carries_the_copys_line(machine, paths, monkeypatch):
    answer = round_with(machine, paths, monkeypatch, lambda paths_, meta, g, req, gh: (
        lambda gone: (f"mulebox: the node's copy of {REPO} holds this commit", True)))
    assert answer["ok"] is True and "copy_off" not in answer
    assert answer["message"].splitlines() == [
        f"mulebox: the node's copy of {REPO} holds this commit", "mulebox: slot granted"]


def test_a_copy_that_cannot_be_trusted_is_turned_off_in_the_answer(machine, paths, monkeypatch):
    def start(*a):
        raise ValueError("the copy's folder vanished")  # its message used after the except

    answer = round_with(machine, paths, monkeypatch, start)
    assert answer["ok"] is True and answer["copy_off"] is True
    assert "vanished" in answer["message"]


def test_the_hook_turns_the_copy_off_through_github_env(tmp_path, monkeypatch):
    empty = tmp_path / "no-copy" / "objects"
    monkeypatch.setattr(place_hook, "STARTED_PY",
                        place_hook.STARTED_PY.replace(place_hook.NO_COPY, str(empty)))
    github_env = tmp_path / "github_env"
    github_env.write_text("")
    proc, _ = run_hook(tmp_path, {"ok": True, "message": "m", "copy_off": True},
                       {"GITHUB_ENV": str(github_env)})
    assert proc.returncode == 0 and empty.is_dir()
    assert github_env.read_text() == f"GIT_ALTERNATE_OBJECT_DIRECTORIES={empty}\n"

