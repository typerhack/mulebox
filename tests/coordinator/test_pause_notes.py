"""Every pause says who made it and why (pause_notes.py, pauses.py)."""

from mulebox.coordinator import api, pauses, queue

from .helpers import claimed, queued, request

AGENT = {"agent": "Claude Code", "session": "7f3a91c2-aaaa", "machine": "alice-mac",
         "from": "example-tool"}


def ask(store, staging, kind, now=1000.0, **body):
    return api.handle(store, staging, request(kind, **body), now).body


def active(store, now=1001.0):
    with store.read() as conn:
        return pauses.active(conn, now)


def test_a_project_pause_names_its_agent_and_reason_where_its_job_waits(store, staging):
    held = queued(store, staging, now=1.0, project="example-app")
    reply = ask(store, staging, "project_pause", action="pause", projects=["example-app"],
                by=AGENT, why="drill for a new feature, 3 min")
    assert reply["notes"]["example-app"]["by"]["agent"] == "Claude Code"
    reason = ask(store, staging, "status", 1001.0, job_id=held)["waiting_for"]
    assert "Claude Code (session 7f3a91c2) on alice-mac, from example-tool" in reason
    assert '"drill for a new feature, 3 min"' in reason
    [pause] = active(store)
    assert pause["kind"] == "project" and pause["target"] == "example-app" and pause["until"]
    ask(store, staging, "project_pause", action="resume", projects=["example-app"])
    assert active(store) == []


def test_a_pause_with_nothing_waiting_is_still_listed(store, staging):
    ask(store, staging, "project_pause", action="pause", projects=["example-idle"], by=AGENT,
        why="x")
    assert [p["target"] for p in active(store)] == ["example-idle"]


def test_a_drained_machine_keeps_its_first_note_while_drain_asks_again(store, staging):
    queue.claim(store, "build-2", [], 0, 5, now=1.0)
    ask(store, staging, "machine", worker="build-2", action="drain",
        by={"person": "alice", "machine": "alice-mac"})
    ask(store, staging, "machine", 1500.0, worker="build-2", action="drain")  # --wait asks again
    [pause] = active(store)
    assert pause["kind"] == "machine" and pause["by"]["person"] == "alice"
    assert pause["at"] == 1000.0 and pause["why"] is None
    machines = ask(store, staging, "machines")["workers"]
    assert machines[0]["drain_note"]["by"]["person"] == "alice"
    ask(store, staging, "machine", worker="build-2", action="resume")
    assert active(store) == []


def test_a_paused_job_names_who_paused_it(store, staging):
    job = queued(store, staging, now=1.0)
    ask(store, staging, "job_control", job_id=job, action="pause", by=AGENT, why="wait for me")
    reason = ask(store, staging, "status", 1001.0, job_id=job)["waiting_for"]
    assert reason.startswith("paused by Claude Code") and '"wait for me"' in reason
    assert [p["kind"] for p in active(store)] == ["job"]


def test_an_upgrade_drain_stops_every_node_and_says_who(store, staging):
    ask(store, staging, "drain", seconds=600, by=AGENT, why="upgrade to 9.9.9")
    ask(store, staging, "drain", 1100.0, seconds=600, by={"agent": "someone else"}, why="renewal")
    [pause] = active(store, 1200.0)
    assert pause["kind"] == "node" and pause["why"] == "upgrade to 9.9.9"
    assert "Claude Code" in pause["who"] and pause["until"] == 1700.0
    ask(store, staging, "drain", 1300.0, seconds=0)
    assert active(store, 1301.0) == []


def test_a_queued_upgrade_and_a_hold_are_listed_with_who(store, staging):
    queue.claim(store, "build-1", [], 0, 5, now=1.0)
    claimed(store, staging, worker="build-1")
    ask(store, staging, "upgrade", action="queue", worker="build-1", version="9.9.9",
        client="setup by Claude Code on alice-mac")
    ask(store, staging, "hold", action="make", node="build-1", slots=0, client="alice-mac",
        by=AGENT, why="profiling, 20 min")
    kinds = {p["kind"]: p for p in active(store)}
    assert kinds["upgrade"]["who"] == "setup by Claude Code on alice-mac"
    assert kinds["upgrade"]["why"] == "upgrade to 9.9.9"
    assert kinds["hold"]["why"] == "profiling, 20 min" and "Claude Code" in kinds["hold"]["who"]
