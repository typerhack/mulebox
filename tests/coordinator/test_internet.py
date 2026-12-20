"""Whether each node reaches the internet, on the coordinator (coordinator/internet.py, M33.16),
with the real store and API."""

from mulebox.common import internet as net
from mulebox.common.protocol import MessageType
from mulebox.coordinator import internet, workers
from mulebox.dashboard import machines

from .test_api import T0, call
from .test_health import claim, row


def report(state="connected", at=T0, round_=3, **host):
    hosts = [{"host": "registry-1.docker.io", "use": "docker-hub", "ok": state != "out",
              "ms": 40.0, "error": None, "since": at - 60, **host},
             {"host": "pypi.org", "use": "pypi", "ok": state == "connected", "ms": None,
              "error": None if state == "connected" else "no answer", "since": at - 60}]
    found, since = net.summary(hosts)
    assert found == state
    return {"state": state, "since": since, "checked_at": at, "round": round_, "every_s": 30,
            "hosts": hosts}


def test_a_claim_keeps_the_report_and_an_older_worker_leaves_it(store, staging):
    claim(store, staging, internet=report("partly"))
    found = internet.of(row(store), T0 + 10)
    assert found["state"] == "partly" and not found["stale"] and found["round"] == 3
    assert found["hosts"][1]["error"] == "no answer"
    claim(store, staging, now=T0 + 1)  # no field: a worker of 1.149 under the same name
    assert internet.of(row(store), T0 + 10) is None  # the old report is not kept for it


def test_a_report_older_than_90_s_is_not_known_never_connected(store, staging):
    claim(store, staging, internet=report("connected"))
    old = internet.of(row(store), T0 + net.STALE_S + 1)
    assert old["state"] == "unknown" and old["stale"] and old["said"] == "connected"
    claim(store, staging, worker="build-2")
    assert internet.of(row(store, "build-2"), T0) is None  # a worker before 1.150


def test_a_broken_report_never_fails_a_claim_and_is_dropped(store, staging):
    for bad in ("out", {"state": "nope"}, {"state": "out", "hosts": "x"}, None):
        assert claim(store, staging, internet=bad).type is MessageType.CLAIM_NONE
    claim(store, staging, internet={"state": "out", "hosts": [{"host": 3}, {"host": "a.example"}],
                                    "checked_at": T0})
    assert internet.of(row(store), T0)["hosts"] == [
        {"host": "a.example", "use": "other", "ok": None, "ms": None, "error": None,
         "since": None}]


def test_a_heartbeat_keeps_it_too(store, staging):
    from .test_reservations import acquire, reserve
    claim(store, staging)
    slot = reserve(store, staging)
    acquire(store, staging, slot)
    claim(store, staging, now=T0 + 1, internet=report("out", at=T0 + 1))
    call(store, staging, "heartbeat", now=T0 + 2, job_id=slot, lease="worker")
    assert internet.of(row(store), T0 + 2)["state"] == "out"  # a runner supervisor's: kept


def test_replies_name_the_node_s_first_mirror_only_when_there_is_one(store, staging):
    assert "probe_mirror" not in claim(store, staging).body
    call(store, staging, "mirrors", action="set",
         sources=["docker.io", "mirror.example.com:5000/hub", "m2.example.com"])
    assert claim(store, staging).body["probe_mirror"] == "mirror.example.com:5000/hub"
    call(store, staging, "mirrors", project="example-app", action="set",
         sources=["own.example.com"])  # a project's list is not the node's
    assert claim(store, staging).body["probe_mirror"] == "mirror.example.com:5000/hub"


def test_machines_and_the_dashboard_carry_it_only_while_online(store, staging):
    claim(store, staging, internet=report("out"))
    listed = call(store, staging, "machines", now=T0 + 5).body["workers"][0]
    assert listed["internet"]["state"] == "out"
    assert call(store, staging, "machines", now=T0 + 60).body["workers"][0]["internet"] is None
    w = row(store)
    assert machines.machine(w, [], T0 + 5)["internet"]["state"] == "out"
    assert machines.machine(w, [], T0 + 60)["internet"] is None  # offline: not counted
    one = machines.fingerprint({"machines": [machines.machine(w, [], T0 + 5)]})
    claim(store, staging, now=T0 + 6, internet=report("out", round_=4))
    two = machines.fingerprint({"machines": [machines.machine(row(store), [], T0 + 7)]})
    assert one != two  # a new round reaches the page: "checked 12 s ago", Check now


def test_status_names_a_node_without_internet_for_a_job_not_yet_ended(store, staging):
    claim(store, staging, internet=report("out"))
    claim(store, staging, worker="build-2", internet=report("connected"))
    with store.read() as conn:
        waiting = internet.status_field(conn, {"state": "queued", "worker": None}, T0 + 1)
        on_two = internet.status_field(conn, {"state": "running", "worker": "build-2"}, T0 + 1)
        ended = internet.status_field(conn, {"state": "finished", "worker": "build-1"}, T0 + 1)
        assert workers.get(conn, "build-1") is not None
    assert waiting == {"internet": [waiting["internet"][0]]}
    assert waiting["internet"][0].startswith("build-1 has no internet since ")
    assert "tried registry-1.docker.io, pypi.org, none answered" in waiting["internet"][0]
    assert on_two == {} and ended == {}


def test_check_now_is_an_ask_of_its_own_handed_out_once(store, staging):
    from mulebox.coordinator import api
    from .helpers import request
    claim(store, staging)
    reply = api.handle(store, staging, request("machine", worker="build-1", action="check-internet"), T0)
    assert reply.type is MessageType.MACHINE_OK
    first = claim(store, staging, now=T0 + 1).body
    assert first.get("internet_check") is True and "health_check" not in first
    assert "internet_check" not in claim(store, staging, now=T0 + 2).body
    api.handle(store, staging, request("machine", worker="build-1", action="check-internet"), T0)
    assert "internet_check" not in claim(store, staging, now=T0 + internet.CHECK_WAIT_S + 1).body


def test_a_job_s_heartbeat_without_the_field_drops_an_old_report(store, staging):
    from .helpers import claimed
    job = claimed(store, staging, now=T0)
    beat = {"job_id": job["job_id"], "lease": "worker", "attempt_id": job["attempt_id"]}
    call(store, staging, "heartbeat", now=T0 + 1, internet=report("out"), **beat)
    assert internet.of(row(store, "wrk-a"), T0 + 2)["state"] == "out"
    call(store, staging, "heartbeat", now=T0 + 2, **beat)  # the worker went back to 1.149
    assert internet.of(row(store, "wrk-a"), T0 + 2) is None
