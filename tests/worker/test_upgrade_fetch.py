"""The node's side of an upgrade to a signed release (worker/release_order.py, upgrade_fetch.py,
M27.20): one waiter per row, forward only, and a failed fetch ends the row before its turn."""

import fcntl

from mulebox.common.upgrade_release_feature import REPLY_FIELD
from mulebox.worker import release_fetch, release_order, upgrade_fetch, upgrade_left

JOB = "job-01MABS8XGRXXAM871VA9WV3Y0Z"


def test_a_row_handed_out_starts_one_waiter(tmp_path):
    started, detached = set(), []
    reply = {REPLY_FIELD: [{"job_id": JOB, "version": "1.158.0"},
                           {"job_id": "not-a-job", "version": "1.158.0"},
                           {"job_id": JOB.replace("Z", "Y"), "version": "latest"}]}
    took = release_order.take(reply, tmp_path, started, "/bin/mulebox",
                              lambda name, argv: detached.append((name, argv)))
    assert took == [JOB]
    assert detached == [(f"mulebox-upgrade-{JOB.lower()}",
                         ["/bin/mulebox", "upgrade-fetch", JOB, "--version", "1.158.0"])]
    assert release_order.take(reply, tmp_path, started, "/bin/mulebox",
                              lambda *a: detached.append(a)) == []  # handed out again


def test_after_a_worker_restart_a_running_waiter_is_left_alone(tmp_path):
    bundle = tmp_path / upgrade_fetch.folder_name(JOB)
    bundle.mkdir()
    lock = upgrade_left.hold(bundle, JOB)
    try:
        assert release_order.take({REPLY_FIELD: [{"job_id": JOB, "version": "1.158.0"}]},
                                  tmp_path, set(), "/bin/mulebox",
                                  lambda *a: (_ for _ in ()).throw(AssertionError)) == []
    finally:
        lock.close()
    assert not release_order.waiter_runs(bundle)
    with (bundle / upgrade_left.LOCK).open("a") as again:  # free once the waiter is gone
        fcntl.flock(again, fcntl.LOCK_EX | fcntl.LOCK_NB)


def test_forward_only(monkeypatch):
    monkeypatch.setattr(upgrade_fetch, "get_version", lambda: "1.158.0")
    assert upgrade_fetch._forward("1.158.1") is None
    assert "upgrade.not_newer" in upgrade_fetch._forward("1.158.0")
    assert "upgrade.not_newer" in upgrade_fetch._forward("1.99.0")


def test_a_failed_fetch_says_its_code_and_marks_the_prepare_step(tmp_path, monkeypatch):
    def refuse(*a, **k):
        raise release_fetch.CheckFailed("the wheel is not the one the signed manifest names")
    monkeypatch.setattr(release_fetch, "fetch", refuse)
    why = upgrade_fetch.fetched(object(), JOB, "1.158.0", tmp_path)
    assert why.startswith("[upgrade.check_failed] the wheel")
    steps = (tmp_path / "steps.jsonl").read_text()
    assert '"step": "prepare"' in steps and '"passed": false' in steps
