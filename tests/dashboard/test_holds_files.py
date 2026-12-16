"""Holds and kept files on the dashboard (M14.16, M14.17): the rows, the Machines box's held
slots, Release, and the download of a job's pack."""

import hashlib
import io
import os

from mulebox.coordinator import files, node_hold
from mulebox.dashboard import machines
from mulebox.dashboard.cancel import TOKEN_HEADER
from tests.coordinator.test_attendance import T0, call as ask, running
from tests.coordinator.test_node_hold import held, hold, node, turn

from .test_controls import ask as post

KEEP = ["test-results/", "coverage/lcov.info"]
PACK = b"a tar.gz, as far as the dashboard cares"
SAID = {"count": 3, "bytes": 120, "left_out": ["coverage/lcov.info: matches nothing"],
        "left_out_count": 1, "packed": True}


def kept(store, staging, pack=PACK):
    job = running(store, staging, keep=KEEP)
    if pack is not None:
        files.receive(store, staging, job["job_id"], hashlib.sha256(pack).hexdigest(), io.BytesIO(pack))
    ask(store, staging, "result", T0 + 50, outcome="failed", exit_code=1, duration_s=1.0,
        files=SAID, **job)
    return job["job_id"]


def test_a_waiting_hold_is_a_row_with_how_much_it_takes(store, staging, data):
    node(store, staging)
    made = hold(store, staging, T0 + 1, slots=1, client="dev-1").body
    row = data.queue_snapshot(T0 + 2)["queued"][0]
    assert (row["job_id"], row["kind"], row["pinned_worker"], row["client"]) == (
        made["job_id"], "hold", "wrk-a", "dev-1")
    assert row["hold"] == {"slots": 1, "for_s": node_hold.DEFAULT_FOR_S}
    assert "it takes wrk-a once" in row["waiting_for"]


def test_a_held_node_says_until_when_and_when_its_dev_machine_went_quiet(store, staging, data):
    node(store, staging)
    job_id = held(store, staging)
    row = data.queue_snapshot(T0 + 2)["running"][0]
    assert row["hold"] == {"slots": 0, "for_s": 7200.0, "until": T0 + 1 + 7200.0}
    turn(store, staging, job_id, T0 + 30)
    quiet = data.queue_snapshot(T0 + 30 + node_hold.QUIET_AFTER_S)["running"][0]["hold"]
    assert (quiet["quiet_since"], quiet["quiet_s"], quiet["ends_at"]) == (
        T0 + 30, node_hold.QUIET_AFTER_S, T0 + 30 + node_hold.LEASE_S)
    assert data.job(job_id, T0 + 31)["hold"]["until"] == T0 + 1 + 7200.0


def test_held_slots_are_not_free_and_are_told_from_busy_ones(store, staging, data):
    node(store, staging)
    job_id = held(store, staging, slots=1, client="dev-1")
    row = data.machines(T0 + 2)["machines"][0]
    assert (row["slots"], row["free_slots"], row["held_slots"]) == (2, 1, 1)
    assert row["held"] == {"job_id": job_id, "client": "dev-1", "until": T0 + 1 + 7200.0}


def test_the_whole_node_held_leaves_nothing_free():
    worker = {"worker": "wrk-a", "slots": 3, "last_seen": T0, "capabilities": []}
    whole = {"job_id": "job-1", "project": "mulebox", "job": "hold", "kind": "hold", "worker": "wrk-a",
             "hold_slots": 0, "client": "dev-1", "started_at": T0, "timeout_min": 120}
    row = machines.machine(worker, [whole], T0)
    assert (row["free_slots"], row["held_slots"], row["state"]) == (0, 3, machines.BUSY)
    assert machines.machine(worker, [], T0)["held"] is None


def test_release_goes_through_the_coordinator_like_mulebox_release(lan):
    status, answer, asked = post(lan, "/api/jobs/job-1/release", None)
    assert status == 200 and answer["state"] == "finished" and asked == [("job-1", "release")]
    status, _, asked = post(lan, "/api/jobs/job-1/release", None,
                            headers={"Origin": "http://evil.example", TOKEN_HEADER: "x"})
    assert status == 403 and asked == []


def test_a_finished_row_has_the_counts_and_its_page_the_rest(store, staging):
    from mulebox.dashboard.data import DashboardData

    job_id = kept(store, staging)
    data = DashboardData(store, staging, files_days=3)
    row = data.queue_snapshot(T0 + 60)["recent"][0]
    assert row["files"] == {"count": 3, "bytes": 120, "left_out_count": 1} and "keep" not in row
    assert data.history()["jobs"][0]["files"]["count"] == 3
    page = data.job(job_id, T0 + 60)
    assert page["keep"] == KEEP and page["files"]["left_out"] == SAID["left_out"]
    assert page["files_pack"] == {"days": 3, "until": T0 + 50 + 3 * 86400.0, "bytes": len(PACK),
                                  "retired_at": None}


def test_a_pack_that_is_gone_reads_as_null(store, staging, data):
    job_id = kept(store, staging, pack=None)
    assert data.job(job_id, T0 + 60)["files_pack"]["bytes"] is None


def test_the_pack_downloads_as_an_attachment(store, staging, call):
    job_id = kept(store, staging)

    async def go(client):
        reply = await client.get(f"/api/jobs/{job_id}/files.tar.gz")
        return reply.status, reply.headers, await reply.read()

    status, headers, body = call(go)
    assert status == 200 and body == PACK
    assert headers["Content-Disposition"] == f'attachment; filename="mulebox-files-{job_id}.tar.gz"'
    assert headers["Content-Type"] == "application/gzip" and headers["X-Content-Type-Options"] == "nosniff"


def test_no_pack_no_job_and_a_symlink_are_not_found(store, staging, call, tmp_path):
    gone = kept(store, staging, pack=None)
    plain = running(store, staging, project="example-api")["job_id"]
    linked = kept(store, staging)
    secret = tmp_path / "secret"
    secret.write_text("not for a browser")
    pack = files.folder(staging) / f"{linked}.tar.gz"
    pack.unlink()
    os.symlink(secret, pack)

    async def go(client):
        paths = [gone, plain, linked, "job-nope", "..%2F..%2Fstore"]
        return [(await client.get(f"/api/jobs/{name}/files.tar.gz")).status for name in paths]

    assert call(go) == [404, 404, 404, 404, 404]
