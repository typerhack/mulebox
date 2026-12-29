"""Who sent a request, and what it may do: a worker only as itself, on jobs it holds (M27.2)."""

import io
import json

import pytest

from mulebox.common import off_mark
from mulebox.common.protocol import Message, MessageType, encode
from mulebox.coordinator import api, principal, rpc
from mulebox.coordinator.errors import BadRequest
from mulebox.coordinator.principal import DEVICE_ROLE, OWNER, Principal

from .helpers import claimed, queued, request, snapshot, submit_body

BUILD_2, BUILD_3 = principal.worker("build-2"), principal.worker("build-3")
DEVICE = Principal(DEVICE_ROLE, "laptop")


def call(store, staging, msg: Message, caller: Principal) -> dict:
    out = io.BytesIO()
    rpc.run_rpc(store, staging, io.BytesIO(encode(msg)), out, io.StringIO(),
                clock=lambda: 1000.0, sleep=lambda s: None, caller=caller)
    return json.loads(out.getvalue().splitlines()[0])


def refused(reply: dict) -> bool:
    return reply["type"] == "error" and "may not" in reply["body"]["message"]


def test_the_owner_may_send_anything(store, staging):
    assert call(store, staging, request("submit", **submit_body()), OWNER)["type"] == "submit_ok"


def test_a_worker_may_not_send_a_clients_request(store, staging):
    reply = call(store, staging, request("submit", **submit_body()), BUILD_2)
    assert refused(reply) and reply["body"]["error_code"] == "worker.key_refused"


def test_a_worker_claims_only_as_itself(store, staging):
    queued(store, staging)
    body = {"capabilities": ["node", "docker"], "free_slots": 1}
    assert refused(call(store, staging, request("claim", worker="build-3", **body), BUILD_2))
    assert call(store, staging, request("claim", worker="build-2", **body),
                BUILD_2)["type"] == "claim_ok"


def test_a_worker_reports_only_on_its_own_job(store, staging):
    job = claimed(store, staging, worker="build-2")
    beat = request("heartbeat", job_id=job["job_id"], attempt_id=job["attempt_id"],
                   lease="worker")
    assert refused(call(store, staging, beat, BUILD_3))
    assert call(store, staging, beat, BUILD_2)["type"] == "status_ok"
    done = request("result", job_id=job["job_id"], attempt_id=job["attempt_id"],
                   outcome="passed", exit_code=0, duration_s=1.0)
    assert refused(call(store, staging, done, BUILD_3))


def test_a_worker_downloads_only_the_snapshot_of_a_job_it_holds(store, staging):
    job = claimed(store, staging, worker="build-2")
    out, err = io.BytesIO(), io.StringIO()
    assert rpc.run_download(store, staging, job["job_id"], out, err, caller=BUILD_3) == 4
    assert out.getvalue() == b"" and "may not" in err.getvalue()
    out = io.BytesIO()
    assert rpc.run_download(store, staging, job["job_id"], out, err, caller=BUILD_2) == 0
    assert out.getvalue() == snapshot()[0]


def test_a_worker_may_not_download_a_job_still_in_line(store, staging):
    job_id = queued(store, staging)
    assert rpc.run_download(store, staging, job_id, io.BytesIO(), io.StringIO(),
                            caller=BUILD_2) == 4


def test_a_worker_may_not_ask_for_an_upgrade_to_a_release(store, staging):
    body = {"action": "release", "worker": "build-2", "version": "9.9.9"}
    assert refused(call(store, staging, request("upgrade", **body), BUILD_2))
    assert not refused(call(store, staging, request("upgrade", **body), OWNER))


def test_a_worker_may_not_answer_another_nodes_order(store, staging):
    with store.write() as conn:
        conn.execute("INSERT INTO project_orders (order_id, grp, worker, body, created_at) "
                     "VALUES ('ord-1', 'grp-1', 'build-3', '{}', 1000.0)")
    reply = call(store, staging, request("order_done", order_id="ord-1", exit_code=0), BUILD_2)
    assert refused(reply)


@pytest.mark.parametrize("type_, body, allowed", [
    ("status", {"job_id": "job-01JC3X0000000000000000000Z"}, True),
    ("asks", {}, True),
    ("asks", {"action": "ask"}, True),
    ("asks", {"action": "approve"}, False),
    ("drain", {"worker": "build-2", "seconds": 0}, False),
    ("node_settings", {"worker": "build-2"}, False),
    ("reach", {"hosts": ["192.168.1.1"]}, False),
    ("claim", {"worker": "laptop", "capabilities": [], "free_slots": 1}, False),
])
def test_a_device_gets_job_operations_only(store, type_, body, allowed):
    msg = request(type_, **body)
    if allowed:
        principal.check(store, DEVICE, msg)
    else:
        with pytest.raises(BadRequest, match="may not"):
            principal.check(store, DEVICE, msg)


def test_every_list_names_only_real_messages():
    assert principal.DEVICE_MESSAGES <= set(MessageType)
    assert not principal.DEVICE_MESSAGES & {MessageType.CLAIM, MessageType.MACHINE,
                                            MessageType.JOB_CONTROL}
    # an upgrade from away: a release and its read alone (M27.20), never from a lan device key
    assert principal._ACTIONS[(principal.DEVICE_ROLE, MessageType.UPGRADE)] == {
        "release_check", "release", "follow"}
    assert MessageType.UPGRADE not in principal.LAN_DEVICE_MESSAGES


def test_a_device_away_hears_that_mulebox_is_off_in_every_reply_and_never_who_or_why(store, staging, tmp_path, monkeypatch):
    """Requests over the whole path (rpc.py): the queue, a status, a watch, the machines and a refusal."""
    monkeypatch.setenv("HOME", str(tmp_path))
    away, by = principal.device("alice-laptop", frozenset({"example-app"}), 2), {"person": "bob", "machine": "bob-mac"}
    why = 'moving, by train; "soon"'
    job_id = queued(store, staging, project="example-app")

    def said(caller, kind, **body):
        out = io.BytesIO()
        ticks = iter(range(1000, 1100))
        rpc.run_rpc(store, staging, io.BytesIO(encode(request(kind, **body))), out, caller=caller,
                    clock=lambda: float(next(ticks)), sleep=lambda s: api.handle(
                        store, staging, request("cancel", job_id=job_id), 1050.0))
        return out.getvalue().decode()
    api.handle(store, staging, request("claim", worker="build-1", capabilities=[], free_slots=0), 999.0)
    api.handle(store, staging, request("machine", worker="build-1", action="drain", off=True, by=by,
                                       why=f"mulebox off: {why}"), 999.0)
    paused = [said(away, "queue"), said(away, "machines"), said(away, "queue", bar=True)]
    assert "paused by the owner" in paused[0]
    off_mark.write({"state": "turning-off", "since": 990.0, "by": by, "why": why, "node": "build-1"})
    asked = [("queue", {}), ("queue", {"bar": True}), ("status", {"job_id": job_id}), ("machines", {}),
             ("submit", submit_body(project="example-app")), ("watch", {"job_id": job_id, "offset": 0})]
    assert all("train" in said(OWNER, kind, **body) for kind, body in asked[:-1])
    replies = [said(away, kind, **body) for kind, body in asked]
    for text in [*paused, *replies]:
        assert text and not any(word in text for word in ("bob", "train", "soon")), text
    for text in (replies[0], replies[2], replies[4], replies[5]):
        assert "mulebox is being turned off since" in text, text
    assert '"node.off"' in replies[4] and "nothing was put in line" in replies[4]
    found = json.loads(replies[0])["body"]["off"]
    assert found == {"state": "turning-off", "since": 990.0, "node": "build-1"}
