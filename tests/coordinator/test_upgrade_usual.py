"""What an upgrade usually takes on a node (coordinator/upgrade_usual.py, M32.4)."""

from mulebox.coordinator import steps, upgrade_usual, usual
from mulebox.coordinator import store as st
from .helpers import submit_body


def make(conn, n, worker="build-1", outcome="passed", job="upgrade", lengths=(3.0, 20.0, 60.0)):
    job_id = f"job-{worker}-{n}"
    body = submit_body(branch="1.0.0")
    st.insert_job(conn, {
        **{k: body[k] for k in ("argv", "idempotency_key", "fingerprint", "base_commit", "client")},
        "idempotency_key": job_id, "job_id": job_id, "kind": "upgrade", "project": "mulebox",
        "job": job, "branch": "1.0.0", "state": "finished", "outcome": outcome, "created_at": n,
        "pinned_worker": worker, "worker": worker, "timeout_min": 30})
    seq = st.require_job(conn, job_id)["seq"]
    at, rows = 1000.0 * n, [{"seq": 0, "stage": "prepare", "started_at": 1000.0 * n - 500,
                             "finished_at": 1000.0 * n - 499, "exit_code": 0}]
    for place, (stage, length) in enumerate(zip(("install", "restart", "trial"), lengths), start=2):
        rows.append({"seq": place, "stage": stage, "started_at": at, "finished_at": at + length,
                     "exit_code": 0})
        at += length
    steps.save(conn, job_id, steps.rows_from({"steps": rows}))
    return {"job_id": job_id, "seq": seq, "kind": "upgrade", "job": job, "pinned_worker": worker}


def test_the_median_of_the_nodes_part_from_its_earlier_passed_upgrades(store):
    with store.write() as conn:
        make(conn, 1, lengths=(3.0, 20.0, 60.0))
        make(conn, 2, lengths=(5.0, 30.0, 61.0))
        make(conn, 3, lengths=(4.0, 22.0, 62.0))
        make(conn, 4, outcome="failed", lengths=(1.0, 1.0, 1.0))
        make(conn, 5, worker="build-2", lengths=(1.0, 1.0, 1.0))
        make(conn, 6, job="restart", lengths=(1.0, 1.0, 1.0))
        now = make(conn, 7)
        seen = upgrade_usual.for_upgrade(conn, now)
        assert seen == {"runs": 3, "job_s": 88.0,  # the wait and the dev machine's prepare left out
                        "stages": {"install": 4.0, "restart": 22.0, "trial": 61.0}}
        assert usual.for_job(conn, now) == seen
        assert usual.lengths(conn, [{**now, "argv": []}])[now["job_id"]] == 88.0


def test_none_before_any_upgrade_reported_its_steps(store):
    with store.write() as conn:
        first = make(conn, 1)
        assert upgrade_usual.for_upgrade(conn, first) is None
