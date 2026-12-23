"""A node of the owner's in another place (M27.11): it runs only its projects' jobs, acts only on
jobs it claimed, never takes a home node's name, and its pass is no proof for CI."""

import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from mulebox.common import remote_frames as rf
from mulebox.common.protocol import Message, MessageType, encode
from mulebox.coordinator import (api, far_nodes, principal, remote_entry, worker_api,
                                 workers)
from mulebox.coordinator.context import Request
from mulebox.coordinator.errors import BadRequest
from mulebox.coordinator.principal import FAR_WORKER_MESSAGES

from .helpers import claimed, queued, request, submit, submit_body
from .test_passed import ask as ask_passed
from .test_passed import ran
from .test_remote_entry import ask

FAR = principal.far_worker("office-1", frozenset({"example-app"}), "sha256:aa")
BUILD = principal.worker("build-2")
CAN = {"capabilities": ["node", "docker"], "free_slots": 1}


def send(store, staging, msg: Message, caller=FAR, now=1000.0) -> Message:
    principal.check(store, caller, msg)
    return api.handle(store, staging, msg, now, cluster_slots=10, caller=caller)


def claim(store, staging, caller=FAR, name=None, now=1000.0) -> Message:
    return send(store, staging, request("claim", worker=name or caller.name, **CAN), caller, now)


def code_of(call) -> str:
    with pytest.raises(BadRequest) as refused:
        call()
    return refused.value.error_code


def test_it_is_given_only_jobs_of_its_projects(store, staging):
    queued(store, staging, project="other-app")
    assert claim(store, staging).type is MessageType.CLAIM_NONE
    mine = queued(store, staging, project="example-app")
    reply = claim(store, staging)
    assert reply.type is MessageType.CLAIM_OK and reply.body["job_id"] == mine


def test_its_sweep_is_told_of_its_own_projects_alone(store, staging):
    # Every home has branches deleted since: the drill of 2026-12-23 found each claim refused.
    for project in ("example-app", "other-app"):
        for at, branch, left in ((10.0, "feature/a", ["main", "feature/a"]), (20.0, "main", ["main"])):
            submit(store, staging, now=at, project=project, branch=branch, branches=left)
    with store.write() as conn:
        conn.execute("UPDATE jobs SET state = 'finished', outcome = 'passed'")
        for project in ("example-app", "other-app"):
            conn.execute("INSERT INTO storage_keeps (project, branch, created_at) VALUES (?, 'main', 5)",
                         (project,))
    reply = claim(store, staging, now=30.0)
    assert reply.type is MessageType.CLAIM_NONE, reply.body
    assert reply.body["storage_gone"] == {"example-app": ["feature/a"]}
    assert reply.body["storage_keeps"] == [{"project": "example-app", "branch": "main"}]
    home = claim(store, staging, BUILD, now=30.0)
    assert set(home.body["storage_gone"]) == {"example-app", "other-app"}


def test_a_job_sent_to_it_by_name_is_held_to_its_projects_too(store, staging):
    claim(store, staging)
    job = queued(store, staging, project="other-app")
    with store.write() as conn:
        conn.execute("UPDATE jobs SET pinned_worker = 'office-1' WHERE job_id = ?", (job,))
    assert claim(store, staging).type is MessageType.CLAIM_NONE
    # nor may it read the files of what only waits for it
    assert code_of(lambda: principal.check_job(store, FAR, job)) == "remote.not_allowed"


def test_a_project_taken_off_its_list_is_given_no_more(store, staging):
    queued(store, staging, project="example-app")
    none = principal.far_worker("office-1", frozenset(), "sha256:aa")
    assert claim(store, staging, none).type is MessageType.CLAIM_NONE


def test_it_acts_only_on_a_job_it_claimed(store, staging):
    theirs = claimed(store, staging, worker="build-2")
    with pytest.raises(BadRequest):
        principal.check_job(store, FAR, theirs["job_id"])
    beat = request("heartbeat", job_id=theirs["job_id"], attempt_id=theirs["attempt_id"],
                   lease="worker")
    assert code_of(lambda: send(store, staging, beat)) == "remote.not_allowed"
    mine = queued(store, staging)
    claim(store, staging, now=2000.0)  # build-2 is gone by then, or the job would stay home
    principal.check_job(store, FAR, mine)


def test_it_speaks_only_for_itself(store, staging):
    assert code_of(lambda: claim(store, staging, name="build-2")) == "remote.not_allowed"


@pytest.mark.parametrize("type_", sorted(set(MessageType) - FAR_WORKER_MESSAGES))
def test_everything_else_is_refused(store, type_):
    msg = SimpleNamespace(type=type_, body={})  # refused by its type, whatever it says
    assert code_of(lambda: principal.check(store, FAR, msg)) == "remote.not_allowed"


def test_it_never_acts_under_a_home_nodes_name(store, staging):
    """Paired under a home node's name, it would hold that node's jobs."""
    job = claimed(store, staging, worker="build-2")
    twin = principal.far_worker("build-2", frozenset({"example-app"}), "sha256:bb")
    assert code_of(lambda: claim(store, staging, twin)) == "remote.node_name"
    assert code_of(lambda: principal.check_job(store, twin, job["job_id"])) == "remote.node_name"
    beat = request("heartbeat", job_id=job["job_id"], attempt_id=job["attempt_id"], lease="worker")
    assert code_of(lambda: send(store, staging, beat, twin)) == "remote.node_name"


def test_a_home_nodes_key_never_takes_a_far_nodes_name(store, staging):
    claim(store, staging)
    assert code_of(lambda: claim(store, staging, principal.worker("office-1"))) \
        == "remote.node_name"
    with store.write() as conn:
        workers.forget(conn, "office-1")  # `mulebox machine remove`
        assert not far_nodes.is_far(conn, "office-1")
    claim(store, staging, principal.worker("office-1"))


def test_its_pass_is_no_proof_for_ci(store, staging):
    job = ran(store, staging)
    assert ask_passed(store, staging)["passed"]
    with store.write() as conn:
        worker = conn.execute("SELECT worker FROM jobs WHERE job_id = ?",
                              (job["job_id"],)).fetchone()[0]
        far_nodes.claimed(conn, job["job_id"])
        workers.forget(conn, worker)  # and still none once the node is removed
    assert not ask_passed(store, staging)["passed"]


# -- what a broken-into node says of itself reaches no other ----------------------------------


def test_its_slots_and_jobs_never_hold_back_a_home_node(store, staging):
    def home(now=1000.0):
        principal.check(store, BUILD, msg := request("claim", worker="build-2", slots=1, **CAN))
        return api.handle(store, staging, msg, now, cluster_slots=1, caller=BUILD)
    for _ in range(4):
        queued(store, staging)
    lots = request("claim", worker="office-1", capabilities=["node", "docker"], slots=2,
                   free_slots=60)
    held = [send(store, staging, lots).type for _ in range(3)]
    assert held == [MessageType.CLAIM_OK] * 2 + [MessageType.CLAIM_NONE]  # its slots, no more
    assert home().type is MessageType.CLAIM_OK


def test_a_count_of_slots_past_reason_is_refused(store, staging):
    for caller, name in ((FAR, "office-1"), (BUILD, "build-2")):
        claim_ = request("claim", worker=name, capabilities=[], free_slots=0, slots=10**12)
        with pytest.raises(BadRequest):
            principal.check(store, caller, claim_)
            worker_api.claim(Request(store, staging, claim_, 1000.0, 1, None, caller))


def test_a_home_node_leaves_no_job_to_it(store, staging):
    best = {"slots": 9, "settings": {"slots": 9, "priority": "preferred"}}
    send(store, staging, request("claim", worker="office-1", capabilities=["node", "docker"],
                                 free_slots=9, **best))
    queued(store, staging)
    assert claim(store, staging, BUILD).type is MessageType.CLAIM_OK


def test_a_job_is_not_accepted_for_what_only_it_offers_without_the_project(store, staging):
    claim(store, staging, BUILD)
    send(store, staging, request("claim", worker="office-1", capabilities=["node", "xcode"],
                                 free_slots=1, slots=1))
    body = submit_body(project="other-app", needs=["xcode"])
    reply = api.handle(store, staging, request("submit", **body), 1000.0)
    assert reply.type is MessageType.ERROR and reply.body["error_code"] == "job.no_node"
    reply = api.handle(store, staging, request("submit", **{**body, "on": "office-1"}), 1000.0)
    assert reply.body["error_code"] == "remote.project_not_allowed"
    submit(store, staging, needs=["xcode"])  # example-app may go there


def test_it_hears_of_its_own_projects_only(store, staging):
    with store.write() as conn:
        for project in ("example-app", "other-app"):
            conn.execute("INSERT INTO storage_keeps (project, branch, created_at) "
                         "VALUES (?, '', 1)", (project,))
    assert [k["project"] for k in claim(store, staging).body["storage_keeps"]] == ["example-app"]
    assert len(claim(store, staging, BUILD).body["storage_keeps"]) == 2


def test_orders_for_other_projects_never_go_to_it(store, staging):
    claim(store, staging)
    claim(store, staging, BUILD)
    def nodes(**body):
        reply = api.handle(store, staging, request("project_order", **body), 1001.0)
        assert reply.type is MessageType.PROJECT_ORDER_OK, reply.body
        assert "office-1" not in reply.body["offline"]
        return reply.body["nodes"]
    assert nodes(action="clean", yes=False) == ["build-2"]
    assert nodes(action="reset", project="other-app", yes=False) == ["build-2"]
    assert nodes(action="reset", project="example-app", yes=False) == ["build-2", "office-1"]


def test_its_log_is_held_to_a_size(store, staging, monkeypatch):
    monkeypatch.setattr(far_nodes, "MAX_LOG", 10)
    queued(store, staging)
    job = claim(store, staging).body
    said = {"job_id": job["job_id"], "attempt_id": job["attempt_id"], "offset": 0}
    send(store, staging, request("log_chunk", data="ten bytes\n", **said))
    reply = send(store, staging, request("log_chunk", data="eleven bytes", **said))
    assert reply.body["error_code"] == "remote.limit"


def test_a_project_taken_off_gives_no_more_of_its_files(store, staging):
    job = queued(store, staging)
    claim(store, staging)
    principal.check_job(store, FAR, job, snapshot=True)
    off = principal.far_worker("office-1", frozenset({"shop"}), "sha256:aa")
    assert code_of(lambda: principal.check_job(store, off, job, snapshot=True)) \
        == "remote.project_not_allowed"
    principal.check_job(store, off, job)  # it may still report how the job it has went


# -- the entry ------------------------------------------------------------------------------


def as_node(node, op, args, data, **said):
    return ask(node, op, args, data, v=2, role="node", device="office-1", **said)


def test_the_entry_takes_a_nodes_header(node, store, staging):
    job = queued(store, staging)
    out, _, end = as_node(node, "rpc", [], encode(request("claim", worker="office-1", **CAN)))
    assert end["code"] == 0 and json.loads(out)["body"]["job_id"] == job
    out, _, end = as_node(node, "rpc-download", [job], b"")
    assert end["code"] == 0 and out == b"snapshot bytes"


def test_the_entry_never_takes_a_node_for_a_device(node, store, staging):
    waiting = submit(store, staging)
    line = encode(request("status", job_id=waiting))
    assert as_node(node, "rpc", [], line)[2]["error"] == "remote.not_allowed"
    assert as_node(node, "rpc-download-files", [waiting], b"")[2]["error"] == "remote.not_allowed"
    # version 1 is a device's alone, and version 2 a node's alone
    assert ask(node, "rpc", [], line, role="node")[2]["error"] == "remote.request_invalid"
    assert ask(node, "rpc", [], line, v=2)[2]["error"] == "remote.request_invalid"
    # and a device has no node's stream
    assert ask(node, "rpc-download", [waiting], b"")[2]["error"] == "remote.not_allowed"


def test_the_gateways_lists_are_the_coordinators():
    allow = (Path(__file__).resolve().parents[2] / "crates" / "mulebox-gateway" / "src"
             / "allow.rs").read_text()
    listed = allow.split("pub const NODE_MESSAGES")[1].split("];")[0]
    assert set(re.findall(r'"([a-z_]+)"', listed)) == {str(t) for t in FAR_WORKER_MESSAGES}
    ops = allow.split("pub const NODE_OPS")[1].split("];")[0]
    assert {op: int(n) for op, n in re.findall(r'\("([a-z-]+)", (\d)\)', ops)} \
        == remote_entry.NODE_OPS


def test_a_snapshot_on_its_way_to_it_is_counted_and_one_for_home_is_not(store, staging):
    import io

    from mulebox.coordinator import rpc, transfers
    job = queued(store, staging, project="example-app")
    claim(store, staging)
    out = io.BytesIO()
    assert rpc.run_download(store, staging, job, out, caller=FAR) == rpc.EXIT_OK
    with store.read() as conn:
        kind, device, sent, total, state = conn.execute(
            "SELECT kind, device, bytes, total, state FROM relay_transfers").fetchone()
        assert transfers.to_nodes(conn, 1000.0) == {}  # done: nothing moves any more
    assert (kind, device, state) == ("to-node", "office-1", "done")
    assert sent == total == len(out.getvalue())
    other = queued(store, staging, project="example-app", branch="other")
    assert rpc.run_download(store, staging, other, io.BytesIO()) == rpc.EXIT_OK
    with store.read() as conn:
        assert conn.execute("SELECT count(*) FROM relay_transfers").fetchone()[0] == 1
