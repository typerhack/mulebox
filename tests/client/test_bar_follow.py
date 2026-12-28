"""When `--follow` asks, what it prints and when it ends (M31.2), on a clock of the test's own; then
the real command against the real coordinator code behind a stand-in for ssh."""

import io
import json
import os
import queue
import subprocess
import sys
import threading
import time

import pytest

from mulebox.client.bar import commands, follow
from mulebox.client.bar.follow import Bar, Follower
from mulebox.client.bar.keep import Keep
from mulebox.common import ssh
from mulebox.common.protocol import Message, MessageType
from mulebox.coordinator import api

from .bar_cases import BUSY, IDLE, MINE, facts, finished

T0 = 1_798_120_920.0


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()


class World:
    """A clock, a node and a reader. `node(now)` gives Facts or None; `asleep`: a jump at a time."""

    def __init__(self, node, until, asleep=None, streams=None):
        self.now, self.node, self.until = T0, node, until
        self.asleep, self.streams, self.asked, self.lines = asleep or {}, streams, [], []
        self.target, self.chosen = "build-1", 0

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds
        for at in [a for a in self.asleep if self.now >= T0 + a]:
            self.now += self.asleep.pop(at)

    def ask(self):
        self.asked.append(self.now - T0)
        found = self.node(self.now - T0)
        if found is None:
            raise ssh.SSHUnavailable("no route")
        return facts(**{**found.kept(), "at": self.now})

    def afresh(self):
        self.chosen += 1

    def remote(self):
        return None

    watch_request = remote

    def told(self, body):
        return facts(**{**body.kept(), "at": self.now})

    def write(self, line):
        self.lines.append((self.now - T0, json.loads(line)))

    def flush(self):
        pass

    def run(self, tmp_path, **options):
        bar = Bar(self, Keep("build-1", tmp_path / "bar"), clock=self.clock, **options)
        Follower(bar, self, sleep=self.sleep, gone=lambda out: self.now >= T0 + self.until,
                 open_stream=lambda *a: self.streams(self)).run()
        return self


def no_watch(found):
    return facts(**{**found.kept(), "watch": False})


def test_it_asks_every_5_s_while_busy_and_every_30_when_idle(tmp_path):
    busy = World(lambda now: no_watch(BUSY), until=21).run(tmp_path)
    assert busy.asked == [0, 5, 10, 15, 20]
    assert len(busy.lines) == 1  # nothing changed: one line
    assert World(lambda now: no_watch(IDLE), until=61).run(tmp_path).asked == [0, 30, 60]


def test_a_quiet_minute_prints_again_as_the_words_age(tmp_path):
    world = World(lambda now: no_watch(IDLE), until=130).run(tmp_path, with_menu=True)
    assert [at for at, _ in world.lines] == [0, 60, 120]


@pytest.mark.parametrize(("no_way_out", "why"), [
    (False, "It does not answer on this network"), (True, "This machine has no network")])
def test_45_s_without_a_word_is_no_connection_and_an_answer_clears_it(tmp_path, monkeypatch, no_way_out, why):
    monkeypatch.setattr(follow, "offline", lambda: no_way_out)
    world = World(lambda now: no_watch(BUSY) if now < 5 or now > 60 else None,
                  until=100).run(tmp_path)
    assert world.asked[:10] == [0, 5, 10, 15, 20, 25, 30, 35, 40, 45] and world.asked[10] == 75
    first = world.lines[0][1]["state"]
    turns = [(at, line["state"]) for (_, before), (at, line) in zip(world.lines, world.lines[1:])
             if line["state"] != before["state"]]
    assert [state for _, state in turns] == ["unreachable", first]
    assert turns[0][0] == 45 and turns[1][0] == 75
    lost = next(line for _, line in world.lines if line["state"] == "unreachable")
    assert lost["at"] == int(T0) and lost["running"]
    assert lost["error"] == "node.unreachable" and lost["why"] == why
    assert world.lines[-1][1]["why"] is None


def test_a_short_break_never_shows_as_no_connection(tmp_path):
    world = World(lambda now: None if 5 <= now < 40 else no_watch(BUSY), until=60).run(tmp_path)
    assert "unreachable" not in [line["state"] for _, line in world.lines] and len(world.asked) > 6


def test_a_cut_shows_within_a_minute_while_the_node_streams(tmp_path):
    streams = Streams([(30, BUSY)])  # cut right after it spoke
    world = World(lambda now: BUSY if now < 30 else None, until=200, streams=streams)
    quick = world.ask

    def ask():
        world.now += 0 if world.now == T0 else 10  # each try takes its time to fail
        return quick()
    world.ask = ask
    lines = world.run(tmp_path).lines
    assert next(at for at, line in lines if line["state"] == "unreachable") - 30 <= 60


def test_waking_from_sleep_says_old_first_and_asks_at_once(tmp_path):
    world = World(lambda now: no_watch(IDLE), until=4 * 3600,
                  asleep={10: 3 * 3600}).run(tmp_path)
    woke = next(i for i, (at, _) in enumerate(world.lines) if at > 3 * 3600)
    assert world.lines[woke][1]["old"] is True
    assert world.lines[woke + 1][1]["old"] is False
    assert world.lines[woke + 1][0] - world.lines[woke][0] < 1
    assert world.chosen == 1  # the way is chosen again: it may be elsewhere now


def test_after_a_sleep_with_no_network_old_facts_do_not_linger(tmp_path):
    world = World(lambda now: no_watch(BUSY) if now < 100 else None, until=4 * 3600,
                  asleep={12: 3 * 3600}).run(tmp_path)
    woke = next(at for at, _ in world.lines if at > 3 * 3600)
    lost = next(at for at, line in world.lines if line["state"] == "unreachable")
    assert lost - woke <= 12
    assert world.asked[-1] - world.asked[-2] == 30  # and then it asks no faster than before


class Streams:
    """A node's stream: `says` at a time since the stream opened, None to end it."""

    def __init__(self, says):
        self.says, self.opened, self.closed = says, 0, 0

    def __call__(self, world):
        self.opened += 1
        outer, began, left = self, world.now, list(self.says)

        class One:
            def next(self, timeout):
                world.sleep(timeout)
                if left and world.now >= began + left[0][0]:
                    return left.pop(0)[1]
                raise queue.Empty

            def close(self):
                outer.closed += 1
        return One()


def test_a_stream_replaces_the_asking(tmp_path):
    streams = Streams([(3, BUSY), (33, BUSY), (53, IDLE)])
    world = World(lambda now: IDLE, until=80, streams=streams).run(tmp_path)
    assert world.asked == [0] and streams.opened == streams.closed == 1
    assert [(round(at), line["counts"]["running"]) for at, line in world.lines] == [
        (0, 0), (3, 2), (53, 0)]


def test_through_the_relay_it_listens_too_and_asks_only_when_refused(tmp_path):
    away = facts(**{**IDLE.kept(), "via": "relay"})
    streams = Streams([(30, away), (60, away)])
    assert World(lambda now: away, until=80, streams=streams).run(tmp_path).asked == [0]
    refused = World(lambda now: away, until=65, streams=Streams([(1, None)])).run(tmp_path / "old")
    assert refused.asked == [0, 6, 36]  # a gateway too old for it: asked, as before


def test_a_silent_stream_is_dropped_and_the_node_asked(tmp_path):
    world = World(lambda now: IDLE, until=200, streams=Streams([])).run(tmp_path)
    assert world.asked == [0, 40, 80, 120, 160]


def test_a_stream_that_ends_at_once_is_not_opened_again_and_again(tmp_path):
    streams = Streams([(1, None)])
    world = World(lambda now: BUSY, until=60, streams=streams).run(tmp_path)
    assert streams.opened == 1 and len(world.asked) < 14


def test_what_a_stream_said_before_a_sleep_is_not_believed(tmp_path):
    streams = Streams([(10, BUSY)])
    world = World(lambda now: IDLE, until=8000, asleep={9: 7200}, streams=streams).run(tmp_path)
    after = [line for at, line in world.lines if at > 7000]
    assert after[0]["old"] and after[0]["state"] == "idle" and not after[1]["old"]


def test_failures_there_at_the_first_run_are_seen_and_a_new_one_is_not(tmp_path):
    new = [finished("j-new", "example-app", "check", "failed", 0, 1), *MINE]
    world = World(lambda now: no_watch(facts(running=[], waiting=0, finished=MINE if now < 5
                                             else new)), until=65).run(tmp_path)
    assert [line["state"] for _, line in world.lines][:2] == ["idle", "needs_you"]


def test_seen_by_another_run_clears_it_within_a_second_or_two(tmp_path):
    keep = Keep("build-1", tmp_path / "bar")
    keep.mark_seen(None)

    def node(now):
        return no_watch(facts(running=[], waiting=0))
    world = World(node, until=20)
    plain = world.sleep

    def sleep(seconds):
        plain(seconds)
        if world.now == T0 + 10:
            keep.mark_seen(keep.last()[0])
    world.sleep = sleep
    world.run(tmp_path)
    assert [(at, line["state"]) for at, line in world.lines] == [(0, "needs_you"), (10, "idle")]


def test_a_failure_that_came_after_the_menu_was_drawn_stays_new(tmp_path):
    keep = Keep("build-1", tmp_path / "bar")
    keep.mark_seen(facts())
    newer = facts(finished=[finished("j-new", "a", "b", "failed", 0, 1), *MINE])
    assert "j-new" not in keep.seen(newer) and "j-2" in keep.seen(newer)


def test_another_coordinators_facts_are_not_this_ones(tmp_path):
    Keep("build-1", tmp_path).write_last(BUSY, 0, T0)
    assert Keep("build-2", tmp_path).last()[0] is None
    assert Keep("build-1", tmp_path).last()[0] == BUSY
    assert (tmp_path / "last.json").stat().st_mode & 0o777 == 0o600


def test_once_with_old_facts_it_tries_three_times_before_unreachable(fake, monkeypatch, capsys):
    from mulebox.cli import main
    monkeypatch.setattr(commands, "BETWEEN_S", 0.0)
    keep = Keep("build-1")
    keep.write_last(facts(at=time.time() - 5), 0, time.time())
    fake.scenario(down=True)
    assert main(["status", "--bar"]) == 0
    said = json.loads(capsys.readouterr().out)
    assert said["old"] and said["state"] != "unreachable"
    keep.write_last(facts(at=time.time() - 3600), 0, time.time())
    assert main(["status", "--bar"]) == 0
    assert json.loads(capsys.readouterr().out)["state"] == "unreachable"


@pytest.mark.parametrize("argv", [["status"], ["status", "--follow"], ["status", "--bar", "j-1"],
                                  ["status", "--bar", "--menu", "--waybar"]])
def test_options_that_do_not_go_together(fake, argv):
    from mulebox.cli import main
    assert main(argv) == 2


@pytest.mark.parametrize("missed", [0, 5])
def test_what_was_known_is_drawn_at_once_as_old(tmp_path, missed):
    Keep("build-1", tmp_path / "bar").write_last(facts(at=T0 - 3600), missed, T0 - 3600)
    world = World(lambda now: no_watch(IDLE), until=3)
    slow = world.ask

    def ask():
        world.now += 4
        return slow()
    world.ask = ask
    lines = world.run(tmp_path).lines
    assert [(at, line["old"], line["at"]) for at, line in lines] == [
        (0, True, int(T0) - 3600), (4, False, int(T0) + 4)]
    assert lines[0][1]["state"] != "unreachable"  # not before a try


def test_two_bars_that_share_their_facts_do_not_hurry_each_other(tmp_path):
    keep = Keep("build-1", tmp_path / "bar")
    for found, times in ((BUSY, [0, 5, 10, 15]), (IDLE, [0])):
        world = World(lambda now: no_watch(found), until=18)  # noqa: B023 - run at once
        plain = world.sleep

        def sleep(seconds):
            plain(seconds)
            keep.write_last(facts(**{**no_watch(found).kept(), "at": world.now}), 0, world.now)  # noqa: B023
        world.sleep = sleep
        assert world.run(tmp_path).asked == times


def test_only_the_failures_named_are_marked_and_the_node_is_not_asked(fake, capsys):
    from mulebox.cli import main
    keep = Keep("build-1")
    keep.mark_seen(None)
    two = [finished("j-new", "a", "b", "failed", 0, 1), finished("j-old", "a", "c", "failed", 60, 1)]
    keep.write_last(facts(at=time.time(), finished=two), 0, time.time())
    assert main(["status", "--bar", "--seen", "j-old,--x"]) == 0
    said = json.loads(capsys.readouterr().out)
    assert [n["job_id"] for n in said["needs_you"]] == ["j-new"]
    assert keep.seen(None) == {"j-old"} and not fake.requests()


def test_a_failure_waits_until_it_is_seen_however_many_results_follow(tmp_path):
    keep = Keep("build-1", tmp_path)
    keep.mark_seen(None)
    bad = finished("j-bad", "example-app", "check", "failed", 900, 1)

    def pending(rows):
        return [job["job_id"] for job in keep.pending(facts(finished=rows))]
    assert pending([bad]) == ["j-bad"]
    others = [finished(f"p-{n}", "example-api", "test", "passed", n) for n in range(20)]
    assert pending(others) == ["j-bad"]
    elsewhere = finished("p-b", "example-app", "check", "passed", 1, branch="topic")
    assert pending([elsewhere, *others]) == ["j-bad"]  # another branch proves nothing of it
    earlier = finished("p-e", "example-app", "check", "passed", 1000)
    assert pending([*others, earlier]) == ["j-bad"]
    again = finished("p-a", "example-app", "check", "passed", 1)
    assert pending([again, *others]) == [] and pending(others) == []


def test_the_failures_that_wait_are_capped_and_a_seen_one_goes(tmp_path):
    keep = Keep("build-1", tmp_path)
    keep.mark_seen(None)
    for n in range(40):
        keep.pending(facts(finished=[finished(f"j-{n}", "a", f"job{n}", "failed", 1000 - n, 1)]))
    found = [job["job_id"] for job in keep.pending(facts(finished=[]))]
    assert len(found) == 20 and found[0] == "j-39"
    keep.mark_ids(["j-39"])
    assert keep.pending(facts(finished=[]))[0]["job_id"] == "j-38"


def test_a_stream_keeps_only_the_newest_reply():
    import io as _io

    from mulebox.client.bar.stream import Stream
    from mulebox.common.protocol import encode
    lines = [encode(Message(MessageType.QUEUE_OK, "req-1", {"jobs": [], "bar": {"now": n}}))
             for n in range(500)]
    done = threading.Event()

    class Ends(_io.BytesIO):
        def readline(self, limit=-1):
            line = super().readline(limit)
            if not line:
                done.set()
            return line

    class Remote:
        def open_stream(self, msg):
            return Ends(b"".join(lines))
    stream = Stream(Remote(), None)
    assert done.wait(5)
    held = [v for v in vars(stream).values() if isinstance(v, queue.Queue)]
    assert not any(q.qsize() > 2 for q in held)
    assert stream.next(5.0)["bar"]["now"] == 499
    assert stream.next(5.0) is None and stream.next(0.1) is None
    stream.close()


# The real thing, behind a stand-in for ssh.

def ask(local, kind, now=None, **body):
    return api.handle(local.store, local.staging, Message(MessageType(kind), "req-1", body),
                      now or time.time()).body


def following(tmp_path, *more):
    code = ("import sys; from mulebox.common import ssh; ssh.SSH_BINARY = sys.argv.pop(1); "
            "from mulebox.cli import main; sys.exit(main())")
    return subprocess.Popen([sys.executable, "-c", code, ssh.SSH_BINARY, "status", "--bar",
                             "--follow", *more], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True)


def children(pid):
    found = subprocess.run(["ps", "-axo", "pid=,ppid=,command="], capture_output=True,
                           text=True).stdout.splitlines()
    rows = [line.split(None, 2) for line in found]
    return [row[0] for row in rows if len(row) > 1 and row[1] == str(pid)]


def alive(pid):
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    return True


def gone_soon(pids, seconds=6.0):
    ends = time.monotonic() + seconds
    while any(alive(p) for p in pids):
        if time.monotonic() > ends:
            return False
        time.sleep(0.1)
    return True


@pytest.mark.parametrize("how", ["reader", "signal"])
def test_a_change_comes_soon_and_nothing_is_left_behind(local, tmp_path, how):
    proc = following(tmp_path, "--menu")
    try:
        first = json.loads(proc.stdout.readline())
        assert first["state"] == "idle" and first["lacks"] == [] and first["menu"]
        time.sleep(1.5)  # the stream is open by now
        held = children(proc.pid)
        assert held
        began = time.monotonic()
        ask(local, "claim", worker="build-1", capabilities=[], free_slots=1)
        second = json.loads(proc.stdout.readline())
        assert time.monotonic() - began < 5
        assert second["nodes"][0]["name"] == "build-1"
        if how == "reader":
            proc.stdout.close()
        else:
            proc.terminate()
        assert proc.wait(timeout=10) == 0
        assert gone_soon(held)
        assert proc.stderr.read() == ""
    finally:
        proc.kill()
        proc.wait()
        proc.stderr.close()


def test_reader_gone_is_seen_on_a_pipe():
    read, write = os.pipe()
    with os.fdopen(write, "w") as out:
        assert not follow.reader_gone(out)
        os.close(read)
        assert follow.reader_gone(out)
    assert not follow.reader_gone(io.StringIO())
