"""A dev machine's device key (M27.12): its gate, its line, and what the lan device may send."""

import io
import json
import os

from types import SimpleNamespace

import pytest

from mulebox.common.protocol import MessageType, encode
from mulebox.coordinator import authorized_keys as keys
from mulebox.coordinator import device_gate, device_keys, principal, rpc
from mulebox.coordinator.device_keys import DeviceRefused, gate_command, key_line
from mulebox.coordinator.errors import BadRequest

from .helpers import request, snapshot, submit, submit_body

JOB = "job-01JC3X0000000000000000000Z"
SHA = "a" * 64
KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIDaIrnm5lyz7sqJKCS4TgKfKhNTSAZf+rS8l0NRK6p+0 x"  # a throwaway
GATE = "/home/alice/.mulebox/bin/mulebox"
LAPTOP = principal.lan_device("alice-laptop")


def message(type_: str, **body) -> SimpleNamespace:
    """What the check reads of a request; the protocol's own field checks come later."""
    return SimpleNamespace(type=MessageType(type_), body=body)


def call(store, staging, msg, caller=LAPTOP) -> dict:
    out = io.BytesIO()
    rpc.run_rpc(store, staging, io.BytesIO(encode(msg)), out, io.StringIO(),
                clock=lambda: 1000.0, sleep=lambda s: None, caller=caller)
    return json.loads(out.getvalue().splitlines()[0])


@pytest.mark.parametrize("original, expected", [
    (".mulebox/bin/mulebox rpc", ("rpc", [])),
    (f"{GATE} rpc-upload {JOB} {SHA}", ("rpc-upload", [JOB, SHA])),
    (f".mulebox/bin/mulebox rpc-upload-plan {JOB}", ("rpc-upload-plan", [JOB])),
    (f".mulebox/bin/mulebox rpc-upload-delta {JOB} {SHA} {SHA}",
     ("rpc-upload-delta", [JOB, SHA, SHA])),
    (f".mulebox/bin/mulebox rpc-download-files {JOB}", ("rpc-download-files", [JOB])),
    (".mulebox/bin/mulebox version", ("version", [])),
    (".mulebox/bin/mulebox project-home list --json", ("project-list", [])),
])
def test_gate_lets_mulebox_requests_through(original, expected):
    assert gate_command(original) == expected


@pytest.mark.parametrize("original", [
    None, "", "bash", "bash -i", "sh -c 'mulebox rpc'", ".mulebox/bin/mulebox rpc; id",
    f".mulebox/bin/mulebox rpc-download {JOB}",  # a worker's snapshot download
    ".mulebox/bin/mulebox rpc-upload ../x " + SHA, f".mulebox/bin/mulebox rpc-upload {JOB} xyz",
    ".mulebox/bin/mulebox project-home reset example-app --yes",
    ".mulebox/bin/mulebox project-home list", ".mulebox/bin/mulebox service restart worker",
    ".mulebox/bin/mulebox authorize-device x", ".mulebox/bin/mulebox setup pc",
    ".mulebox/bin/mulebox rpc extra", "'unclosed", "/bin/mulebox-evil rpc",
])
def test_gate_refuses_a_shell_and_anything_else(original):
    with pytest.raises(DeviceRefused) as caught:
        gate_command(original)
    assert caught.value.error_code == "device.key_refused"


def test_key_line_runs_only_the_gate_and_forwards_only_the_dashboard():
    line = key_line("alice-laptop", KEY, GATE, 8090)
    assert line.startswith(f'command="{GATE} ssh-gate --device alice-laptop",restrict,'
                           'port-forwarding,permitopen="127.0.0.1:8090",'
                           'permitopen="localhost:8090",permitlisten="127.0.0.1:1" ssh-ed25519 ')
    assert line.endswith(" mulebox-device:alice-laptop")
    assert "pty" not in line and "agent-forwarding" not in line


@pytest.mark.parametrize("name, key, port", [
    ("alice laptop", KEY, 8090), ("-x", KEY, 8090), ("a", "not a key", 8090),
    ("a", KEY, 0), ("a", KEY, True), ("a", KEY + "\nssh-ed25519 AAAA second", 8090),
])
def test_key_line_refuses_bad_input(name, key, port):
    with pytest.raises(DeviceRefused):
        key_line(name, key, GATE, port)


def test_authorize_is_idempotent_and_keeps_other_lines(tmp_path):
    folder = tmp_path / ".ssh"
    folder.mkdir()
    (folder / "authorized_keys").write_text("ssh-ed25519 AAAAmine alice@dev\n"
                                            'command="x ssh-gate --worker b",restrict '
                                            "ssh-ed25519 AAAAw mulebox-worker:b\n")
    device_keys.authorize("alice-laptop", KEY, tmp_path, 8090)
    path = device_keys.authorize("alice-laptop", KEY, tmp_path, 8091)
    lines = path.read_text().splitlines()
    assert lines[:2] == ["ssh-ed25519 AAAAmine alice@dev",
                         'command="x ssh-gate --worker b",restrict ssh-ed25519 AAAAw '
                         "mulebox-worker:b"]
    assert len(lines) == 3 and '"127.0.0.1:8091"' in lines[2]
    assert os.stat(path).st_mode & 0o777 == 0o600
    [found] = device_keys.listing(tmp_path)
    assert (found.name, found.key_type, found.port) == ("alice-laptop", "ssh-ed25519", 8091)
    assert found.fingerprint == "SHA256:1AUhZljsHTTD1Nv5YZ+htMuX/8sgQLby9aODImvdwqs"  # ssh-keygen -l


def test_deauthorize_cuts_off_only_that_device(tmp_path):
    device_keys.authorize("alice-laptop", KEY, tmp_path, 8090)
    device_keys.authorize("bob-laptop", KEY, tmp_path, 8090)
    assert device_keys.deauthorize("alice-laptop", tmp_path) is True
    assert [d.name for d in device_keys.listing(tmp_path)] == ["bob-laptop"]
    assert device_keys.deauthorize("alice-laptop", tmp_path) is False


@pytest.mark.parametrize("type_, body", [
    ("status", {"job_id": JOB}), ("queue", {}), ("history", {}), ("projects", {}),
    ("machines", {}), ("stats", {}), ("usage", {}), ("storage", {}), ("logs", {"job_id": JOB}),
    ("watch", {"job_id": JOB}), ("cancel", {"job_id": JOB}), ("job_ok", {"job_id": JOB}),
    ("take", {"job_id": JOB}), ("group", {}), ("heartbeat", {"job_id": JOB, "lease": "client"}),
    ("asks", {}), ("asks", {"action": "ask"}), ("reach", {"hosts": ["192.168.1.1"]}),
    ("job_control", {"job_id": JOB, "action": "up"}), ("hold", {"action": "make"}),
    ("queue_rules", {"action": "set"}), ("project_pause", {"action": "pause"}),
    ("project_order", {"action": "reset"}), ("storage_keep", {"project": "x"}),
    ("machine", {"worker": "build-1", "action": "check"}),
    ("node_settings", {"worker": "build-1"}),
    ("node_settings", {"worker": "build-1", "dev_machine": {"client": "x"}}),
])
def test_a_lan_device_may_do_what_an_agent_does(store, type_, body):
    principal.check(store, LAPTOP, message(type_, **body))


@pytest.mark.parametrize("type_, body", [
    ("asks", {"action": "answer"}), ("asks", {"action": "undo"}), ("asks", {"action": "agents"}),
    ("machine", {"worker": "build-1", "action": "drain"}),
    ("machine", {"worker": "build-1", "action": "resume"}),
    ("machine", {"worker": "build-1", "action": "remove"}),
    ("node_settings", {"worker": "build-1", "slots": 3}),
    ("node_settings", {"worker": "build-1", "cancel": True}),
    ("drain", {"seconds": 60}), ("upgrade", {"job_id": JOB}),
    ("heartbeat", {"job_id": JOB, "lease": "worker"}),
    ("claim", {"worker": "x", "capabilities": [], "free_slots": 1}),
    ("result", {"job_id": JOB}), ("reserve", {}), ("acquire", {}), ("release", {}),
    ("runner_jobs", {}), ("taken", {}), ("order_done", {}), ("job_update", {}),
    ("log_chunk", {}), ("steps", {}), ("submit_ok", {}), ("upload_done", {}),
])
def test_a_lan_device_may_not_do_the_owners_or_a_workers_part(store, type_, body):
    with pytest.raises(BadRequest, match="may not") as caught:
        principal.check(store, LAPTOP, message(type_, **body))
    assert caught.value.error_code == "device.key_refused" and "for the owner" in caught.value.fix


DENIED = {  # the owner's, a worker's, or not a request
    MessageType.DRAIN, MessageType.UPGRADE, MessageType.CLAIM, MessageType.AHEAD, MessageType.JOB_UPDATE,
    MessageType.LOG_CHUNK, MessageType.STEPS, MessageType.RESULT, MessageType.RESERVE,
    MessageType.ACQUIRE, MessageType.RELEASE, MessageType.RUNNER_JOBS, MessageType.TAKEN,
    MessageType.ORDER_DONE, MessageType.UPLOAD_DONE, MessageType.ERROR, MessageType.CLAIM_NONE,
    MessageType.GH_QUEUE,  # a worker's alone (M16.12)
    MessageType.PERMISSION,  # a device away from home asks, the owner answers (M36.5)
    MessageType.REMOTE_READ, MessageType.REMOTE_CHANGE, MessageType.RELAYS,  # the gateway answers them itself (M36)
    MessageType.BOARD,  # a device away from home; at home the node's own dashboard opens (M27.22)
}


def test_every_message_type_is_decided():
    """A new message type must be placed on purpose: in the lan device's list, or denied."""
    replies = {t for t in MessageType if t.value.endswith("_ok")} - {MessageType.JOB_OK}
    assert set(MessageType) - replies == principal.LAN_DEVICE_MESSAGES | DENIED
    assert not principal.LAN_DEVICE_MESSAGES & (DENIED | replies)


def test_an_owner_only_request_through_the_gate_is_refused(store, staging):
    reply = call(store, staging, request("drain", seconds=60))
    assert reply["type"] == "error" and reply["body"]["error_code"] == "device.key_refused"


def test_a_devices_job_carries_its_name_whatever_it_says(store, staging):
    body = submit_body(client="someone-else", dev_machine={"client": "someone-else"})
    reply = call(store, staging, request("submit", **body))
    assert reply["type"] == "submit_ok"
    with store.read() as conn:
        row = conn.execute("SELECT client FROM jobs WHERE job_id = ?",
                           (reply["body"]["job_id"],)).fetchone()
    assert row["client"] == "alice-laptop"


def test_a_device_uploads_and_fetches_only_its_own_jobs(store, staging):
    mine = call(store, staging, request("submit", **submit_body()))["body"]["job_id"]
    theirs = submit(store, staging)  # sent with the owner's login, by "alice@dev machine"
    data, sha = snapshot()
    out = io.BytesIO()
    assert rpc.run_upload(store, staging, theirs, sha, io.BytesIO(data), out, io.StringIO(),
                          caller=LAPTOP) != 0
    assert b"may not" in out.getvalue()
    out = io.BytesIO()
    assert rpc.run_upload(store, staging, mine, sha, io.BytesIO(data), out, io.StringIO(),
                          caller=LAPTOP) == 0
    err = io.StringIO()
    assert rpc.run_download(store, staging, theirs, io.BytesIO(), err, kept=True,
                            caller=LAPTOP) == 4
    assert "may not" in err.getvalue()


def test_the_gate_command_refuses_a_shell(monkeypatch, capsys):
    monkeypatch.setenv("SSH_ORIGINAL_COMMAND", "bash -i")
    args = type("Args", (), {"device": "alice-laptop"})()
    assert device_gate.gate(args, lambda a, action: 0) == 2
    assert "[device.key_refused]" in capsys.readouterr().err


def test_the_gate_answers_version(monkeypatch, capsys):
    monkeypatch.setenv("SSH_ORIGINAL_COMMAND", ".mulebox/bin/mulebox version")
    args = type("Args", (), {"device": "alice-laptop"})()
    assert device_gate.gate(args, lambda a, action: 1) == 0
    assert capsys.readouterr().out.strip()


def test_the_gate_knows_the_keys_fingerprint_from_its_own_line(tmp_path):
    path = keys.path_in(tmp_path)
    path.parent.mkdir(parents=True)
    assert device_keys.fingerprint_of("alice-laptop", tmp_path) is None
    line = key_line("alice-laptop", KEY, GATE, 8090)
    path.write_text(line + "\nssh-ed25519 AAAAother someone\n")
    assert device_keys.fingerprint_of("alice-laptop", tmp_path) == keys.fingerprint(KEY.split()[1])
    assert device_keys.fingerprint_of("bob-desktop", tmp_path) is None
    path.write_text(line + "\n" + line + "\n")  # not alone: no one's
    assert device_keys.fingerprint_of("alice-laptop", tmp_path) is None


def test_the_gate_names_the_caller_by_its_lines_key(monkeypatch, tmp_path):
    path = keys.path_in(tmp_path)
    path.parent.mkdir(parents=True)
    path.write_text(key_line("alice-laptop", KEY, GATE, 8090) + "\n")
    monkeypatch.setattr(device_gate.Path, "home", lambda: tmp_path)
    monkeypatch.setenv("SSH_ORIGINAL_COMMAND", ".mulebox/bin/mulebox rpc")
    seen = {}
    monkeypatch.setattr(device_gate.rpc, "run_rpc",
                        lambda *a, caller, **k: seen.setdefault("caller", caller) and 0)
    args = SimpleNamespace(device="alice-laptop", cluster_slots=1, dashboard=None)
    device_gate.gate(args, lambda a, action: action(None, None))
    assert seen["caller"].key == keys.fingerprint(KEY.split()[1])
    assert seen["caller"].name == "alice-laptop"
