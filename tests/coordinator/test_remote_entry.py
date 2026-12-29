"""A device from away (M27.6): the `device` principal, its replies filtered to its projects, and
the coordinator's remote entry the gateway passes its requests to."""

import json
import re
import socket
import threading
from pathlib import Path

import pytest

from mulebox.common import remote_frames as rf
from mulebox.common.protocol import REQUIRED_FIELDS, Message, MessageType, encode
from mulebox.coordinator import api, principal, remote_entry, remote_views
from mulebox.coordinator.errors import BadRequest

from .helpers import queued, request, snapshot, submit, submit_body

AWAY = principal.device("alice-laptop", frozenset({"example-app"}), 2)


def test_a_device_sends_jobs_of_its_projects_only_and_as_itself(store, staging):
    with pytest.raises(BadRequest) as other:
        principal.check(store, AWAY, request("submit", **submit_body(project="other-app")))
    assert other.value.error_code == "remote.project_not_allowed"
    msg = principal.stamp(AWAY, request("submit", **submit_body(client="someone-else")))
    principal.check(store, AWAY, msg)
    assert msg.body["client"] == "alice-laptop"


def test_a_device_acts_only_on_jobs_of_its_projects(store, staging):
    mine = submit(store, staging, project="example-app", client="alice-laptop")
    theirs = submit(store, staging, project="other-app")
    principal.check(store, AWAY, request("status", job_id=mine))
    for type_ in ("status", "cancel", "logs", "watch"):
        with pytest.raises(BadRequest) as refused:
            principal.check(store, AWAY, request(type_, job_id=theirs, offset=0))
        assert refused.value.error_code == "remote.project_not_allowed"


def test_a_device_sends_files_only_for_a_job_it_sent(store, staging):
    other_device = submit(store, staging, project="example-app", client="alice-desktop")
    principal.check_job(store, AWAY, other_device)  # reading its status and log is fine
    with pytest.raises(BadRequest):
        principal.check_job(store, AWAY, other_device, sending=True)


def test_a_device_fetches_only_the_files_of_a_job_it_sent(store, staging):
    mine = submit(store, staging, project="example-app", client="alice-laptop")
    other_device = submit(store, staging, project="example-app", client="alice-desktop")
    principal.check_job(store, AWAY, mine, fetching=True)
    with pytest.raises(BadRequest, match="fetch the files kept by"):
        principal.check_job(store, AWAY, other_device, fetching=True)
    principal.check_job(store, principal.OWNER, other_device, fetching=True)  # at home: all


def test_a_device_has_no_more_jobs_waiting_than_its_limit(store, staging):
    for _ in range(2):
        queued(store, staging, client="alice-laptop")
    with pytest.raises(BadRequest) as over:
        principal.check(store, AWAY, request("submit", **submit_body()))
    assert over.value.error_code == "remote.limit"
    principal.check(store, principal.device("alice-laptop", frozenset({"example-app"}), 3),
                    request("submit", **submit_body()))


@pytest.mark.parametrize("type_", ["stats", "usage", "storage", "drain", "machine",
                                   "node_settings", "job_control", "claim", "reach",
                                   "remote_read", "remote_change"])
def test_what_is_not_for_away_is_refused(store, type_):
    with pytest.raises(BadRequest) as refused:
        kind = MessageType(type_)
        body = {name: "x" for name in REQUIRED_FIELDS[kind]}
        principal.check(store, AWAY, Message(kind, "req-1", body))
    assert refused.value.error_code == "remote.not_allowed"


def test_replies_lose_what_belongs_to_other_projects():
    reply = Message(MessageType.QUEUE_OK, "req-1", {
        "jobs": [{"project": "example-app", "job_id": "a"}, {"project": "other-app"}],
        "machines": [{"worker": "build-1", "running": [{"project": "other-app"}]}],
        "choices": {"project": ["other-app"]}, "dashboard": "http://192.168.1.50:8080"})
    shaped = remote_views.shape(AWAY, reply).body
    assert shaped["jobs"] == [{"project": "example-app", "job_id": "a"}]
    assert shaped["machines"] == [{"worker": "build-1", "running": []}]
    assert "choices" not in shaped and "dashboard" not in shaped
    assert remote_views.shape(principal.OWNER, reply) is reply


def test_a_waiting_job_keeps_its_choices_from_away():
    """Only the history's `choices` at the top of a reply go, not a waiting job's estimate's."""
    estimate = {"start_s": 1800, "choices": [{"kind": "boost", "start_s": 60}]}
    body = {"job_id": "a", "state": "queued", "project": "example-app", "estimate": estimate}
    reply = Message(MessageType.STATUS_OK, "req-1", body)
    assert remote_views.shape(AWAY, reply).body["estimate"] == estimate


def test_the_gateways_messages_are_the_principals(tmp_path):
    """The gateway (allow.rs) and the coordinator keep one list of what is open from away."""
    allow = (Path(__file__).resolve().parents[2] / "crates" / "mulebox-gateway" / "src"
             / "allow.rs").read_text()
    listed = allow.split("pub const MESSAGES")[1].split("];")[0]
    assert set(re.findall(r'"([a-z_]+)"', listed)) == {str(t) for t in principal.DEVICE_MESSAGES}
    own = allow.split("pub const GATEWAY_MESSAGES")[1].split("];")[0]
    assert set(re.findall(r'"([a-z_]+)"', own)) == {str(t) for t in principal.GATEWAY_MESSAGES}
    roles = principal.WORKER_MESSAGES, *principal._ROLE_MESSAGES.values()
    assert not any(principal.GATEWAY_MESSAGES & listed for listed in roles)
    page = (Path(__file__).resolve().parents[2] / "crates" / "mulebox-gateway" / "src"
            / "remote_page.rs").read_text()
    assert f'FEATURE: &str = "{principal.REMOTE_PAGE}"' in page
    ops = allow.split("pub const OPS")[1].split("];")[0]
    assert {op: int(n) for op, n in re.findall(r'\("([a-z-]+)", (\d)\)', ops)} == remote_entry.OPS


# -- the entry, on a socket pair ------------------------------------------------------------


def ask(node, op: str, args: list[str], data: bytes, **said) -> tuple[bytes, bytes, dict]:
    ours, theirs = socket.socketpair()
    thread = threading.Thread(target=remote_entry.handle, args=(theirs, node))
    thread.start()
    head = {"v": 1, "op": op, "args": args, "device": "alice-laptop",
            "fingerprint": "sha256:" + "0" * 64, "projects": ["example-app"], "queued_jobs": 20,
            **said}
    sender = rf.Sender(ours)
    sender.send_json(rf.OPEN, head)
    if data:
        sender.send(rf.DATA, data)
    sender.send(rf.END)
    out, err, end = b"", b"", None
    while (frame := rf.read(ours)) is not None:
        kind, body = frame
        if kind == rf.DATA:
            out += body
        elif kind == rf.ERR:
            err += body
        elif kind == rf.EXIT:
            end = json.loads(body)
    ours.close()
    thread.join(5)
    assert not thread.is_alive()
    return out, err, end


def test_the_entry_runs_a_request_as_the_device(node, store, staging):
    theirs = submit(store, staging, project="other-app")
    line = encode(request("submit", **submit_body(client="someone-else")))
    out, _, end = ask(node, "rpc", [], line)
    reply = json.loads(out.splitlines()[0])
    assert reply["type"] == "submit_ok" and end == {"code": 0, "project": "example-app"}
    with store.read() as conn:
        clients = {row[0] for row in conn.execute("SELECT client FROM jobs WHERE project = ?",
                                                  ("example-app",))}
    assert clients == {"alice-laptop"}
    out, _, end = ask(node, "rpc", [], encode(request("status", job_id=theirs)))
    assert end["code"] == 4 and end["error"] == "remote.project_not_allowed"
    out, _, _ = ask(node, "rpc", [], encode(request("queue")))
    assert {job["project"] for job in json.loads(out.splitlines()[0])["body"]["jobs"]} == {
        "example-app"}


def test_the_entry_takes_an_upload_for_the_devices_own_job(node, store, staging):
    mine = submit(store, staging, client="alice-laptop")
    data, digest = snapshot()
    out, _, end = ask(node, "rpc-upload", [mine, digest], data)
    assert end["code"] == 0, (out, end)
    other = submit(store, staging, client="alice-desktop")
    _, _, end = ask(node, "rpc-upload", [other, digest], data)
    assert end["code"] == 4


@pytest.mark.parametrize("op, args, said, code", [
    ("rpc-download", ["job-1"], {}, "remote.not_allowed"),
    ("rpc-upload", ["job-1"], {}, "remote.not_allowed"),
    ("rpc", [], {"v": 2}, "remote.request_invalid"),
    ("rpc", [], {"projects": "example-app"}, "remote.request_invalid"),
])
def test_the_entry_refuses_a_header_it_does_not_take(node, op, args, said, code):
    _, _, end = ask(node, op, args, b"", **said)
    assert end == {"code": 4, "error": code, "message": end["message"]}


def test_the_gateways_own_messages_are_refused_when_one_is_passed_on(node, store):
    """They never come: the node's user would read the owner's code."""
    for kind, body in (("remote_read", {}), ("remote_change", {"change": "lock"})):
        _, _, end = ask(node, "rpc", [], encode(request(kind, **body)))
        assert (end["code"], end["error"]) == (4, "remote.not_allowed")
        said = api.handle(store, None, request(kind, **body), 1000.0)  # the owner's own ssh, too
        assert said.body["code"] == "bad_request"


def test_a_gateway_says_in_its_header_that_permissions_change_from_away():
    head = {"v": 1, "op": "rpc", "args": [], "device": "alice-laptop", "projects": [], "queued_jobs": 1}
    for can, page in ((["remote-page-v1", "x"], True), (["x"], False), (None, False)):
        said = json.dumps({**head, "features": can}).encode()
        assert remote_entry.header(said)[2].remote_page is page
    assert not remote_entry.header(json.dumps(head).encode())[2].remote_page


def test_the_entry_is_found_only_where_remote_access_is_set_up(tmp_path, monkeypatch):
    monkeypatch.setattr(remote_entry, "SYSTEM_DIR", tmp_path / "none")
    assert remote_entry.socket_path({}, tmp_path) is None
    (tmp_path / ".mulebox" / "gateway").mkdir(parents=True)
    path = remote_entry.socket_path({}, tmp_path)
    assert path == tmp_path / ".mulebox" / "remote-entry" / "entry.sock"
    assert path.parent.stat().st_mode & 0o777 == 0o700
    assert remote_entry.socket_path({"MULEBOX_REMOTE_ENTRY": "/x/e.sock"}, tmp_path) == Path(
        "/x/e.sock")


def test_the_client_sends_from_away_only_what_the_node_opens_from_away():
    from mulebox.client import route
    assert route.OPEN_FROM_AWAY == set(remote_entry.OPS)


def test_a_second_entry_never_takes_or_removes_the_first_ones_socket(node):
    import tempfile
    import threading
    import time
    with tempfile.TemporaryDirectory(dir="/tmp") as folder:  # short: a socket's path is
        path = Path(folder) / "e.sock"                       # limited to about 100 bytes
        first, second = threading.Event(), threading.Event()
        running = threading.Thread(target=remote_entry.serve, args=(path, node, first))
        running.start()
        for _ in range(100):
            if remote_entry._answers(path):
                break
            time.sleep(0.02)
        inode = path.stat().st_ino
        remote_entry.serve(path, node, second)  # returns at once: one already listens there
        assert path.stat().st_ino == inode and remote_entry._answers(path)
        first.set()
        running.join(5)
        assert not path.exists()
