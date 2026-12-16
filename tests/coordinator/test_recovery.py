import io

from mulebox.common.protocol import JobState, Outcome
from mulebox.coordinator import leases, recovery

from .helpers import claimed, queued, snapshot, submit

T0 = 1000.0


def test_recover_interrupts_only_expired_active_jobs(store, staging):
    stale = claimed(store, staging, now=T0)
    fresh = claimed(store, staging, now=T0, worker="wrk-b")
    waiting = queued(store, staging, now=T0)
    now = T0 + leases.WORKER_LEASE_S + 5
    leases.renew_worker(store, fresh["job_id"], fresh["attempt_id"], now - 1)
    assert recovery.recover(store, now, staging) == [stale["job_id"]]
    assert store.get_job(stale["job_id"])["outcome"] == Outcome.INTERRUPTED
    assert store.get_job(fresh["job_id"])["state"] == JobState.STARTING
    assert store.get_job(waiting)["state"] == JobState.QUEUED  # never replayed or dropped


def test_recover_removes_uploads_nobody_needs(store, staging):
    stale = claimed(store, staging, now=T0)
    keep = queued(store, staging, now=T0)
    uploading = submit(store, staging, now=T0)
    unknown = "job-01JC3X0000000000000000000Z"
    data, digest = snapshot()
    staging.write_upload(unknown, io.BytesIO(data), digest)
    (staging.uploads_dir / f".{uploading}.ffff.part").write_bytes(b"in progress")
    (staging.uploads_dir / f".{keep}.eeee.part").write_bytes(b"left over")
    recovery.recover(store, T0 + 1000, staging)
    names = sorted(p.name for p in staging.uploads_dir.iterdir())
    assert names == sorted([f"{keep}.tar.gz", f".{uploading}.ffff.part"])
    assert stale["job_id"] not in " ".join(names)


def test_release_worker_interrupts_only_that_workers_jobs(store, staging):
    mine = claimed(store, staging, now=T0, worker="wrk-a")
    other = claimed(store, staging, now=T0, worker="wrk-b")
    waiting = queued(store, staging, now=T0)
    assert recovery.release_worker(store, "wrk-a", T0 + 1) == [mine["job_id"]]
    assert store.get_job(mine["job_id"])["outcome"] == Outcome.INTERRUPTED
    assert store.get_job(other["job_id"])["state"] == JobState.STARTING
    assert store.get_job(waiting)["state"] == JobState.QUEUED


def test_a_job_lost_in_an_outage_ends_when_its_worker_was_last_heard(store, staging):
    """A power cut: the coordinator starts two hours later; the job ran about 10 s."""
    job = claimed(store, staging, now=T0)
    leases.renew_worker(store, job["job_id"], job["attempt_id"], T0 + 10)
    later = T0 + 2 * 3600
    assert recovery.recover(store, later, staging) == [job["job_id"]]
    ended = store.get_job(job["job_id"])
    assert ended["outcome"] == Outcome.INTERRUPTED
    assert ended["finished_at"] == T0 + 10 and ended["finished_at"] - ended["started_at"] == 10


def test_the_sweep_ends_a_lost_job_at_its_last_heartbeat_never_before_its_start(store, staging):
    job = claimed(store, staging, now=T0)
    leases.renew_worker(store, job["job_id"], job["attempt_id"], T0 + 30)
    leases.expire(store, T0 + 30 + leases.WORKER_LEASE_S + 600)
    assert store.get_job(job["job_id"])["finished_at"] == T0 + 30
    assert leases.last_heard({"kind": "job", "worker_lease_until": T0 + 1, "started_at": T0},
                             T0 + 900) == T0  # a lease set before the start: the start
    assert leases.last_heard({"kind": "upgrade", "worker_lease_until": T0}, T0 + 9) == T0 + 9
