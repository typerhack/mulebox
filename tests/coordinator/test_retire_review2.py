"""Retired projects, from a second review (M33.4): warnings that outlive their spell, orders
a node never got, names in another case, removals that failed, and totals."""

from mulebox.common.protocol import MessageType
from mulebox.coordinator import files, retire_auto, retire_cleanup, retire_here, retired

from .test_retire import ask, claim, finished, pack, retire, retire_orders, started
from .test_retire_who import DAY


def test_a_new_job_clears_a_warning(store, staging):
    finished(store, now=0.0)
    ask(store, staging, 1.0, action="auto", days=15)
    retire_auto.run(store, staging, 13 * DAY)  # warned
    finished(store, now=14 * DAY)  # a job: a new idle spell, due at 29 days
    assert retire_auto.run(store, staging, 29 * DAY + 2) == []  # warned afresh, not retired
    assert retire_auto.run(store, staging, 32 * DAY + 3) == ["example-app"]


def test_a_change_of_period_clears_a_warning(store, staging):
    finished(store, now=0.0)
    ask(store, staging, 1.0, action="auto", days=60)
    assert retire_auto.run(store, staging, 58 * DAY) == []  # warned under 60 days
    ask(store, staging, 77 * DAY, action="auto", days=15)
    assert retire_auto.run(store, staging, 77 * DAY + 1) == []  # warned afresh
    assert retire_auto.run(store, staging, 80 * DAY + 2) == ["example-app"]


def test_an_order_holds_the_node_only_once_the_worker_started_it(store, staging):
    claim(store, staging, "build-1", 1.0, free=0)
    finished(store)
    retire(store, staging)
    order = retire_orders(claim(store, staging, "build-1", 101.0, free=0))[0]
    with store.read() as conn:
        assert retire_cleanup.busy(conn, "build-1", 102.0) == set()  # not started yet
    assert started(store, staging, order, 103.0) is True
    with store.read() as conn:
        assert retire_cleanup.busy(conn, "build-1", 104.0) == {"example-app"}


def test_an_order_the_node_never_got_goes_out_again(store, staging):
    claim(store, staging, "build-1", 1.0, free=0)
    finished(store)
    retire(store, staging)
    lost = retire_orders(claim(store, staging, "build-1", 101.0, free=0))[0]
    assert retire_orders(claim(store, staging, "build-1", 110.0, free=0)) == []  # not at once
    again = retire_orders(claim(store, staging, "build-1", 101.0 + retire_cleanup.START_S + 1,
                                free=0))
    assert len(again) == 1 and again[0]["order_id"] != lost["order_id"]
    assert started(store, staging, lost, 300.0) is False  # the lost one, arriving late
    assert started(store, staging, again[0], 301.0) is True


def test_names_in_another_case_with_only_history_may_each_retire(store, staging):
    finished(store, project="Example-App")
    finished(store, project="example-app")
    preview = ask(store, staging, 99.0, action="preview", project="example-app").body
    assert preview["blockers"] == [] and preview["twins"] == ["Example-App"]
    retire(store, staging, project="example-app")
    retire(store, staging, now=101.0, project="Example-App")


def test_a_cleanup_under_way_for_a_twin_holds_the_other(store, staging):
    claim(store, staging, "build-1", 1.0, free=0)
    finished(store, project="Example-App")
    finished(store, project="example-app")
    retire(store, staging, project="Example-App")
    order = retire_orders(claim(store, staging, "build-1", 101.0, free=0))[0]
    started(store, staging, order, 102.0)
    reply = ask(store, staging, 103.0, action="retire", project="example-app")
    assert reply.body.get("error_code") == "retire.blocked", reply.body


def test_a_removal_that_failed_is_not_counted_and_is_tried_again(store, staging, monkeypatch):
    job_id = finished(store, keep=True)
    pack(staging, job_id)
    base = staging.bases_dir / staging._base_name("example-app")
    base.write_bytes(b"12345")
    real = files.remove

    def refused(staging_, job):
        raise OSError("read-only file system")
    monkeypatch.setattr(files, "remove", refused)
    row = retire(store, staging)
    assert row["kept_files"] == {"jobs": 0, "bytes": 0} and row["snapshot_bytes"] == 5
    assert row["left"] == [{"what": "kept files", "job_id": job_id,
                            "error": "read-only file system"}]
    with store.read() as conn:
        assert retired.files_removed(conn, "example-app", job_id) is None
    monkeypatch.setattr(files, "remove", real)
    assert retire_here.retry(store, staging, 200.0) == 1
    row = ask(store, staging, 201.0, action="list").body["retirements"][0]
    assert row["left"] == [] and row["kept_files"] == {"jobs": 1, "bytes": 10}
    assert job_id not in files.job_ids(staging)


def test_the_list_says_the_totals_of_every_retirement(store, staging):
    with store.write() as conn:
        for n in range(retired.SHOWN + 5):
            retired.take(conn, f"p-{n}", why=None, by=None, origin="owner", now=1.0 + n,
                         files=[], files_bytes=0, snapshot_bytes=10)
            if n:
                retired.end(conn, f"p-{n}", 2.0 + n, how=retired.BY_HAND, origin="owner")
    body = ask(store, staging, 1000.0, action="list", ended=True).body
    assert body["totals"] == {"retirements": retired.SHOWN + 5, "in_force": 1,
                              "freed": 10 * (retired.SHOWN + 5)}
    assert MessageType.RETIRE_OK
