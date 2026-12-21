"""An upgrade to a signed release that the node fetches itself (coordinator/upgrade_release.py,
M27.20): made only for a node that can, forward only, one per node, handed out until taken, kept
while it fetches, and ended failed before its turn when the fetch fails."""

import pytest

from mulebox.common.upgrade_release_feature import CAPABILITY, REPLY_FIELD, newer
from mulebox.coordinator import api, queue, upgrade_release

from .helpers import request


def ask(store, staging, now=1000.0, **body):
    reply = api.handle(store, staging, request("upgrade", **body), now)
    return reply.type, reply.body


def seen(store, worker="wrk-a", version="1.156.0", offers=(CAPABILITY,), now=999.0):
    """The worker as its claims report it."""
    queue.claim(store, worker, ["linux", *offers], 0, 10, now=now, version=version)


def release(store, staging, version="1.157.0", now=1000.0, **extra):
    return ask(store, staging, now, action="release", worker="wrk-a", version=version, **extra)


def test_a_node_that_can_gets_a_row_handed_out_until_its_waiter_takes_it(store, staging):
    seen(store)
    kind, made = release(store, staging)
    assert kind == "status_ok" and made["state"] == "queued" and made["position"] == 1
    with store.read() as conn:
        out = upgrade_release.hand_out(conn, "wrk-a", 1001.0)
        assert out == {REPLY_FIELD: [{"job_id": made["job_id"], "version": "1.157.0"}]}
        assert upgrade_release.hand_out(conn, "wrk-b", 1001.0) == {}
        assert upgrade_release.hand_out(conn, "wrk-a", 1000.0 + 901) == {}  # let go by then


def test_asked_again_the_same_row_answers(store, staging):
    seen(store)
    first = release(store, staging)[1]
    assert release(store, staging, now=1005.0)[1]["job_id"] == first["job_id"]
    kind, other = release(store, staging, version="1.158.0", now=1006.0)
    assert kind == "error" and "already in line" in other["message"]


@pytest.mark.parametrize("version, code", [("1.156.0", "upgrade.not_newer"),
                                           ("1.155.9", "upgrade.not_newer"),
                                           ("1.157", "upgrade.not_newer"),
                                           ("01.157.0", "upgrade.not_newer")])
def test_forward_only(store, staging, version, code):
    seen(store)
    kind, body = release(store, staging, version=version)
    assert kind == "error" and body["error_code"] == code


def test_a_node_that_cannot_is_refused_with_no_row(store, staging):
    seen(store, offers=())
    kind, body = release(store, staging)
    assert kind == "error" and body["error_code"] == "upgrade.unsupported"
    with store.read() as conn:
        assert upgrade_release.hand_out(conn, "wrk-a", 1001.0) == {}


def test_only_its_two_fields(store, staging):
    seen(store)
    kind, body = release(store, staging, code="123456")
    assert kind == "error" and "takes no code" in body["message"]


def test_renew_keeps_it_while_fetching_and_a_failed_fetch_ends_it_before_its_turn(store, staging):
    seen(store)
    job_id = release(store, staging)[1]["job_id"]
    kind, kept = ask(store, staging, 1800.0, action="renew", job_id=job_id)
    assert kind == "status_ok" and kept["state"] == "queued"
    kind, done = ask(store, staging, 1810.0, action="done", job_id=job_id, passed=False,
                     log="mulebox: [upgrade.check_failed] the wheel is not the one\n")
    assert kind == "status_ok" and done["outcome"] == "failed"
    assert ask(store, staging, 1820.0, action="renew", job_id=job_id)[0] == "error"
    assert staging.log_path(job_id).read_text().startswith("mulebox: [upgrade.check_failed]")


def test_a_queued_upgrade_from_a_dev_machine_cannot_be_failed_before_its_turn(store, staging):
    seen(store)
    job_id = ask(store, staging, action="queue", worker="wrk-a", version="9.9.9")[1]["job_id"]
    kind, body = ask(store, staging, action="done", job_id=job_id, passed=False)
    assert kind == "error" and "not installing" in body["message"]


def test_versions_compare_as_numbers():
    assert newer("1.10.0", "1.9.9") and not newer("1.9.9", "1.10.0")
    assert not newer("1.2.3", "1.2.3") and not newer("x", "1.0.0")
