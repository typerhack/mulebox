"""Whether the node reaches the internet, checked by the worker (worker/internet.py, M33.16).
Never against the real network: the probe is given, and the one real handshake test talks to a
port on this machine that never answers."""

import socket
import threading
import time

from mulebox.worker import background, internet, internet_probe


def now_start(work):
    """A round run at once, in the test's thread."""
    task = background.Task(work)
    task.run()
    return task


class Net:
    """Hosts that answer or not, as the test says."""

    def __init__(self):
        self.down: set[str] = set()
        self.asked: list[str] = []

    def __call__(self, host):
        self.asked.append(host)
        return (False, None, "no answer") if host in self.down else (True, 12.0, None)


def rounds(watch, *times):
    for at in times:
        watch.tick(at)  # starts the round
        watch.tick(at)  # takes it


def make(net):
    return internet.Watch(probe=net, start=now_start)


def test_nothing_is_said_before_the_first_round_then_connected():
    net = Net()
    watch = make(net)
    assert watch.report() is None and watch.fields() == {}
    rounds(watch, 100.0)
    found = watch.report()
    assert found["state"] == "connected" and found["round"] == 1 and found["checked_at"] == 100.0
    assert [h["host"] for h in found["hosts"]] == ["registry-1.docker.io", "pypi.org",
                                                   "registry.npmjs.org", "github.com"]
    assert found["hosts"][0]["ms"] == 12.0


def test_one_failed_round_changes_nothing_two_in_a_row_do_and_one_answer_brings_it_back():
    net = Net()
    watch = make(net)
    rounds(watch, 100.0)
    net.down = {"registry-1.docker.io", "pypi.org", "registry.npmjs.org", "github.com"}
    rounds(watch, 130.0)
    assert watch.report()["state"] == "connected"  # one lost round: no flapping
    assert watch.report()["hosts"][0]["error"] == "no answer"
    rounds(watch, 160.0)
    found = watch.report()
    assert found["state"] == "out" and found["since"] == 130.0  # since the first failure
    net.down = {"registry-1.docker.io"}
    rounds(watch, 190.0)
    found = watch.report()
    assert found["state"] == "partly" and found["since"] == 130.0
    net.down = set()
    rounds(watch, 220.0)
    assert watch.report()["state"] == "connected" and watch.report()["since"] == 220.0


def test_a_failure_at_the_start_is_not_known_until_the_second():
    net = Net()
    net.down = {"pypi.org", "registry-1.docker.io", "registry.npmjs.org", "github.com"}
    watch = make(net)
    rounds(watch, 100.0)
    assert watch.report()["state"] == "unknown"
    rounds(watch, 130.0)
    assert watch.report()["state"] == "out"


def test_rounds_come_every_30_s_or_at_once_when_asked():  # Check now, or `machine check`
    net = Net()
    watch = make(net)
    rounds(watch, 100.0)
    rounds(watch, 110.0)
    assert watch.round == 1  # not due yet
    watch.follow({"health_check": True})  # Check now, through a reply
    rounds(watch, 111.0)
    assert watch.round == 2
    rounds(watch, 141.0)
    assert watch.round == 3


def test_the_node_s_first_mirror_is_checked_too_and_dropped_with_it():
    net = Net()
    watch = make(net)
    watch.follow({"probe_mirror": "mirror.example.com:5000/hub"})
    rounds(watch, 100.0)
    assert "mirror.example.com:5000" in net.asked
    assert watch.report()["hosts"][-1] == {"host": "mirror.example.com:5000", "use": "mirror",
                                           "ok": True, "ms": 12.0, "error": None,
                                           "since": 100.0}
    watch.follow({})
    assert [h.use for h in watch.hosts] == ["docker-hub", "pypi", "npm", "github"]


def test_a_round_never_blocks_the_loop():
    started = []
    watch = internet.Watch(probe=Net(), start=lambda work: started.append(work) or background.Task(work))
    watch.tick(100.0)
    watch.tick(200.0)  # the first round has not ended: no second one
    assert len(started) == 1 and watch.report() is None


def test_a_real_handshake_with_a_port_that_never_speaks_says_no_answer():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()  # the kernel takes the connection; nothing ever answers the handshake
        port = sock.getsockname()[1]
        assert internet.reach(f"127.0.0.1:{port}", 0.3) == (False, None, "no answer")


def test_a_probe_past_its_deadline_is_no_answer_and_the_round_does_not_wait_for_it():
    stuck = threading.Event()  # a name lookup that never returns (getaddrinfo has no timeout)

    def hangs(host):
        if host == "b.example":
            stuck.wait(30)
        return (True, 5.0, None)

    start = time.monotonic()
    found = internet_probe.probe_all(["a.example", "b.example"], hangs, timeout_s=0.2)
    assert time.monotonic() - start < 2
    assert found == [("a.example", (True, 5.0, None)), ("b.example", (False, None, "no answer"))]
    stuck.set()


def test_reach_with_a_stuck_name_lookup_never_holds_up_the_round(monkeypatch):
    stuck = threading.Event()
    monkeypatch.setattr(internet_probe.socket, "getaddrinfo", lambda *a, **k: stuck.wait(30))
    start = time.monotonic()
    found = internet_probe.probe_all(["pypi.org"], internet_probe.reach, timeout_s=0.2)
    assert found == [("pypi.org", (False, None, "no answer"))] and time.monotonic() - start < 2
    stuck.set()


def test_a_probe_that_raises_is_not_reached_never_a_crash():
    def breaks(host):
        raise RuntimeError("odd")
    assert internet_probe.probe_all(["a.example"], breaks, timeout_s=1) == [
        ("a.example", (False, None, "unreachable"))]


def test_a_broken_round_counts_for_nothing_so_the_last_report_turns_stale():
    def broken_start(work):
        task = background.Task(lambda: (_ for _ in ()).throw(RuntimeError("broke")))
        task.run()
        return task
    watch = make(Net())
    rounds(watch, 100.0)
    watch._start = broken_start
    rounds(watch, 130.0)
    found = watch.report()
    assert found["checked_at"] == 100.0 and found["round"] == 1  # never fresh
    assert watch.next_at == 130.0 + internet.AGAIN_S


def test_after_a_failed_round_the_next_comes_sooner_so_a_loss_shows_within_a_minute():
    net = Net()
    watch = make(net)
    rounds(watch, 100.0)  # all well: next at 130
    net.down = {h for h, _ in internet.internet.HOSTS}
    rounds(watch, 130.0)  # first failure: next at 140, not 160
    assert watch.next_at == 140.0
    rounds(watch, 140.0)
    assert watch.report()["state"] == "out"  # 40 s after the last good round, at most 70 s
    net.down = set()
    rounds(watch, 150.0)
    assert watch.next_at == 180.0  # all well again: every 30 s


def test_a_partial_outage_keeps_its_start_while_it_stays_partial():
    net = Net()
    watch = make(net)
    rounds(watch, 100.0)
    net.down = {"pypi.org"}
    rounds(watch, 130.0, 140.0)
    assert watch.report()["state"] == "partly" and watch.report()["since"] == 130.0
    net.down = {"pypi.org", "github.com"}
    rounds(watch, 150.0, 160.0)
    net.down = {"github.com"}  # the first to fail is back, another is still out
    rounds(watch, 170.0)
    assert watch.report()["state"] == "partly" and watch.report()["since"] == 130.0


def test_check_now_is_answered_only_by_a_round_that_started_after_it():
    net = Net()
    pending = []
    watch = internet.Watch(probe=net, start=lambda work: pending.append(background.Task(work)) or pending[-1],
                           boot=5.0)
    watch.tick(100.0)  # a scheduled round starts
    watch.follow({"internet_check": True})  # asked while it runs
    pending[-1].run()
    watch.tick(101.0)  # the scheduled round ends: not the answer; the asked one starts
    assert watch.report()["answers"] == 0 and watch.report()["boot"] == 5.0
    pending[-1].run()
    watch.tick(102.0)
    assert watch.report()["answers"] == 1 and watch.round == 2
