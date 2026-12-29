"""Remote access from end to end with the real programs (M27.6): `mulebox-link call` as a device
away from home, the relay's own binary on a loopback port, `mulebox-gateway serve` with its store
in a temporary folder, and the coordinator's remote entry with a real store. Nothing leaves this
machine. Skipped where the Rust binaries are not built (`cargo build`)."""

import base64
import hashlib
import hmac
import json
import os
import shutil
import socket
import struct
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import pytest

from mulebox.client import remote_pair
from mulebox.common import isolation, ssh
from mulebox.common.config import load_client_config
from mulebox.common.protocol import encode
from mulebox.coordinator import gateway_admin, remote_entry

from .helpers import request, submit, submit_body

REAL_RUN_REMOTE = ssh.run_remote  # the fixture stands in for ssh at pairing only

TARGET = Path(__file__).resolve().parents[2] / "target" / "debug"
RELAY, GATEWAY, LINK = (TARGET / n for n in ("mulebox-relay", "mulebox-gateway", "mulebox-link"))
pytestmark = pytest.mark.skipif(not all(os.access(b, os.X_OK) for b in (RELAY, GATEWAY, LINK)),
                                reason="the Rust binaries are not built here")


def totp(secret: str, ahead: int = 0) -> str:
    """The app's code now, or `ahead` steps on (the gateway takes the next step's too, and a
    code of each step once)."""
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    mac = hmac.new(key, struct.pack(">Q", int(time.time()) // 30 + ahead), hashlib.sha1).digest()
    offset = mac[-1] & 0x0F
    return f"{(struct.unpack('>I', mac[offset:offset + 4])[0] & 0x7FFFFFFF) % 1_000_000:06d}"


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def until(check, what: str, seconds: float = 10.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if found := check():
            return found
        time.sleep(0.1)
    raise AssertionError(f"timed out waiting for {what}")


@pytest.fixture
def home(tmp_path, monkeypatch, node, store, staging):
    """Paired device, relay, gateway and entry, all up, with away mode on."""
    monkeypatch.setenv("HOME", str(tmp_path))
    config = tmp_path / ".config" / "mulebox" / "client.toml"
    config.parent.mkdir(parents=True)
    config.write_text('coordinator = "build-1"\n')
    gw = tmp_path / "gateway"
    for name, value in (("MULEBOX_CONFIG", config), ("MULEBOX_LINK_BIN", LINK),
                        ("MULEBOX_GATEWAY_BIN", GATEWAY), ("MULEBOX_GATEWAY_STORE", gw)):
        monkeypatch.setenv(name, str(value))
    monkeypatch.setattr(gateway_admin, "projects_of", lambda device, cfg: ["example-app"])

    def run_remote(target, argv, stdin=None, check=True, **_):
        code, reply = gateway_admin.answer(stdin.decode(), None, os.environ)
        return ssh.RemoteResult(code, (json.dumps(reply) + "\n").encode(), b"")

    monkeypatch.setattr(ssh, "run_remote", run_remote)
    secret = {}
    monkeypatch.setattr(remote_pair, "_show_setup", lambda begun, say: secret.update(begun))
    monkeypatch.setattr(remote_pair, "interactive", lambda: True)
    short = Path(tempfile.mkdtemp(prefix="mbe-", dir="/tmp"))
    procs: list[subprocess.Popen] = []
    stop = threading.Event()
    try:
        state = short / "relay"
        state.mkdir(mode=0o700)
        home_token = subprocess.run([RELAY, "--state", state, "home", "add", "home-a"],
                                    capture_output=True, check=True, text=True).stdout.strip()
        port = free_port()
        (short / "relay.json").write_text(json.dumps(
            {"listen": f"127.0.0.1:{port}", "state": str(state)}))
        procs.append(subprocess.Popen([RELAY, "serve", "--config", short / "relay.json"],
                                      stderr=subprocess.DEVNULL))
        url = f"ws://127.0.0.1:{port}"
        subprocess.run([GATEWAY, "--store", gw, "relay", "set", "--url", url],
                       input=home_token + "\n", text=True, check=True, capture_output=True)
        remote_pair.pair(load_client_config(), lambda line: None, "alice-laptop", None,
                         lambda: totp(secret["secret"]))
        # Turning away mode on needs a code (exposure.rs); pairing used this step's.
        assert ask({"command": "away_on", "seconds": 600})[1]["error"] == "remote.code_needed"
        assert ask({"command": "away_on", "seconds": 600,
                    "code": totp(secret["secret"], ahead=1)})[0] == 0
        entry = short / "entry.sock"
        threading.Thread(target=remote_entry.serve, args=(entry, node, stop),
                         daemon=True).start()
        until(entry.exists, "the entry")
        procs.append(subprocess.Popen([GATEWAY, "--store", gw, "serve", "--entry", entry],
                                      stderr=subprocess.DEVNULL))
        until(lambda: (ask({"command": "away_status"})[1].get("service") or {}).get("connected"),
              "the gateway's connection to the relay")
        yield {"store": store, "staging": staging, "gw": gw, "token": home_token, "procs": procs,
               "short": short, "secret": secret["secret"]}
    finally:
        stop.set()
        for proc in procs:
            proc.terminate()
            proc.wait(10)
        shutil.rmtree(short, ignore_errors=True)


def ask(line: dict) -> tuple[int, dict]:
    return gateway_admin.answer(json.dumps(line), None, os.environ)


def link(*words: str, data: bytes = b"", timeout: float = 30) -> subprocess.CompletedProcess:
    return subprocess.run([LINK, "call", *words], input=data, capture_output=True,
                          timeout=timeout, check=False)


def first(done: subprocess.CompletedProcess) -> dict:
    return json.loads(done.stdout.splitlines()[0])


def test_a_device_away_sends_and_follows_a_job_through_the_relay(home):
    theirs = submit(home["store"], home["staging"], project="other-app")
    done = link("rpc", data=encode(request("submit", **submit_body(client="someone-else"))))
    assert done.returncode == 0, done.stderr
    job = first(done)["body"]["job_id"]
    snapshot = b"snapshot bytes"
    done = link("rpc-upload", job, hashlib.sha256(snapshot).hexdigest(), data=snapshot)
    assert done.returncode == 0, done.stderr
    status = first(link("rpc", data=encode(request("status", job_id=job))))["body"]
    assert status["state"] == "queued"
    queue = first(link("rpc", data=encode(request("queue"))))["body"]
    assert {j["project"] for j in queue["jobs"]} == {"example-app"}
    with home["store"].read() as conn:
        assert conn.execute("SELECT client FROM jobs WHERE job_id = ?", (job,)).fetchone()[0] == (
            "alice-laptop")
    done = link("rpc", data=encode(request("status", job_id=theirs)))
    assert done.returncode == 4 and b"[remote.project_not_allowed]" in done.stderr
    audit = [json.loads(l) for l in (home["gw"] / "requests.jsonl").read_text().splitlines()]
    sent = [l for l in audit if l.get("event") == "request" and l.get("message") == "submit"]
    assert sent[0]["device"] == "alice-laptop" and sent[0]["project"] == "example-app"
    text = (home["gw"] / "requests.jsonl").read_text()
    assert home["token"] not in text and "snapshot bytes" not in text


def test_what_is_not_open_from_away_and_a_device_over_its_limit(home):
    done = link("rpc", data=encode(request("drain", worker="build-1", seconds=60)))
    assert done.returncode == 4 and b"[remote.not_allowed]" in done.stderr
    done = link("rpc-download", "job-1")
    assert done.returncode == 4 and b"[remote.not_allowed]" in done.stderr
    assert ask({"command": "limits", "set": {"queued_jobs": 1}})[0] == 0
    time.sleep(1.5)  # the service reads its limits each second
    line = lambda: encode(request("submit", **submit_body()))  # noqa: E731
    assert link("rpc", data=line()).returncode == 0
    done = link("rpc", data=line())
    assert done.returncode == 4 and b"[remote.limit]" in done.stderr


def test_a_device_revoked_mid_stream_is_cut_off(home):
    job = submit(home["store"], home["staging"], client="alice-laptop")
    watching = subprocess.Popen([LINK, "call", "rpc"], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    watching.stdin.write(encode(request("watch", job_id=job, offset=0)))
    watching.stdin.flush()
    time.sleep(1.0)
    assert watching.poll() is None, "the watch is open"
    assert ask({"command": "revoke", "name": "alice-laptop"})[0] == 0
    # Its stdin stays open, as a live watch's does: the program must end all the same.
    watching.wait(timeout=5)
    err = watching.stderr.read()
    watching.stdin.close()
    assert watching.returncode == 4 and b"[remote.revoked]" in err, err
    # Refused at once: by the gateway while the relay still lists its token (control.rs,
    # BYE_GRACE, so the Bye above comes first), then by the relay, which no longer does.
    done = link("rpc", data=encode(request("queue")))
    assert done.returncode != 0 and not done.stdout
    time.sleep(1.5)
    done = link("rpc", data=encode(request("queue")))
    assert done.returncode == 3 and b"[remote.away_off]" in done.stderr  # its token listed out


def test_with_away_mode_off_the_relay_has_nothing_for_the_device(home):
    assert ask({"command": "away_off"})[0] == 0
    until(lambda: not (ask({"command": "away_status"})[1].get("service") or {}).get("connected"), "away off",
          seconds=10)
    done = link("rpc", data=encode(request("queue")))
    assert done.returncode == 3 and b"[remote.away_off]" in done.stderr


def test_the_clients_own_requests_go_through_the_relay(home, monkeypatch, tmp_path):
    """The client's route (client/route.py): with MULEBOX_ROUTE=relay, Remote's call, upload and
    watch go through mulebox-link, as they would away from home."""
    from mulebox.client.remote import Remote, request as client_request
    from mulebox.common.protocol import MessageType

    monkeypatch.setattr(ssh, "run_remote", REAL_RUN_REMOTE)
    monkeypatch.setenv("MULEBOX_ROUTE", "relay")
    remote = Remote(load_client_config())
    assert remote.route.relay
    reply = remote.call(client_request(MessageType.SUBMIT, **submit_body()))
    job = reply.body["job_id"]
    snapshot = tmp_path / "snapshot.tar.gz"
    snapshot.write_bytes(b"snapshot bytes")
    assert remote.upload(job, snapshot, hashlib.sha256(b"snapshot bytes").hexdigest()).type is (
        MessageType.STATUS_OK)
    status = remote.call(client_request(MessageType.STATUS, job_id=job))
    assert status.body["state"] == "queued"
    sent = (home["gw"] / "requests.jsonl").read_text()
    assert '"rpc-upload-resume"' in sent  # the upload that resumes, not the old one
    watching = remote.watch(job)
    first = next(watching)
    assert first.body.get("job_id") == job
    watching.close()
    with pytest.raises(Exception) as refused:
        remote.version()  # not open from away: refused before anything is sent
    assert getattr(refused.value, "error_code", None) == "remote.not_allowed"


def test_calls_go_through_a_held_session_that_ends_with_its_folder(home, tmp_path):
    """`mulebox-link hold` (M27.7): `call` starts it, later calls go through its warm session, a
    revoked device's calls are refused through it, and it stops once its folder is gone."""
    short = Path(tempfile.mkdtemp(prefix="mbh-", dir="/tmp"))
    try:
        device = short / "remote"
        shutil.copytree(tmp_path / ".mulebox" / "remote", device)
        status = encode(request("queue"))
        for _ in range(3):
            done = subprocess.run([LINK, "call", "--dir", device, "rpc"], input=status,
                                  capture_output=True, timeout=30, check=False)
            assert done.returncode == 0, done.stderr
        assert (device / "hold.sock").exists()
        held = subprocess.run(["pgrep", "-f", f"mulebox-link hold --dir {device}"],
                              capture_output=True, text=True, check=False).stdout.split()
        assert len(held) == 1
        second = subprocess.run([LINK, "hold", "--dir", device], capture_output=True,
                                timeout=10, check=False)  # one per folder: it leaves at once
        assert second.returncode == 0
        assert subprocess.run(["pgrep", "-f", f"mulebox-link hold --dir {device}"],
                              capture_output=True, text=True,
                              check=False).stdout.split() == held
        assert (device / "hold.sock").exists()
        assert ask({"command": "revoke", "name": "alice-laptop"})[0] == 0
        done = subprocess.run([LINK, "call", "--dir", device, "rpc"], input=status,
                              capture_output=True, timeout=30, check=False)
        assert done.returncode != 0 and b"mulebox-link: " in done.stderr
    finally:
        shutil.rmtree(short, ignore_errors=True)
    until(lambda: subprocess.run(["pgrep", "-f", f"mulebox-link hold --dir {short}"],
                                 capture_output=True, check=False).returncode != 0,
          "the held sessions to stop", seconds=10)


def test_a_delta_and_a_fetch_through_the_relay_use_the_streams_that_resume(
        home, monkeypatch, tmp_path):
    """The rest of M27.7's transfers: a delta goes as `rpc-upload-delta-resume`, and `mulebox
    fetch` comes as `rpc-download-resume`, end to end through the real link, relay and gateway."""
    import io

    from mulebox.client.remote import Remote, request as client_request
    from mulebox.common import manifest
    from mulebox.common.protocol import MessageType
    from mulebox.coordinator import api, files

    from .test_delta import FILES, archive, listed, sha

    monkeypatch.setattr(ssh, "run_remote", REAL_RUN_REMOTE)
    monkeypatch.setenv("MULEBOX_ROUTE", "relay")
    remote = Remote(load_client_config())
    store, staging = home["store"], home["staging"]

    def submitted(**extra):
        return remote.call(client_request(MessageType.SUBMIT, **submit_body(**extra))).body["job_id"]

    first, whole = submitted(keep=["out/"]), tmp_path / "whole.tar.gz"
    whole.write_bytes(archive(FILES))
    remote.upload(first, whole, sha(whole.read_bytes()))
    second, part = submitted(), tmp_path / "delta.tar.gz"
    changed = {**FILES, "src/a.py": b"a = 9\n"}
    part.write_bytes(archive({"src/a.py": b"a = 9\n"}))
    reply = remote.upload_delta(second, part, sha(part.read_bytes()),
                                manifest.digest(listed(archive(changed))))
    assert reply.body["state"] == "queued", reply.body
    # The first job runs, keeps a pack and ends, as a worker would make it.
    pack = os.urandom(300_000)

    def worker(kind, **body):
        return api.handle(store, staging, request(kind, **body), time.time(), cluster_slots=10).body
    # A job from away needs a node that walls it off (M27.8; away_jobs.py).
    claim = worker("claim", worker="wrk-a", free_slots=1,
                   capabilities=["node", "docker", *isolation.from_away([])])
    assert claim["job_id"] == first
    job = {"job_id": first, "attempt_id": claim["attempt_id"]}
    worker("job_update", state="running", **job)
    files.receive(store, staging, first, sha(pack), io.BytesIO(pack))
    worker("result", outcome="passed", exit_code=0, duration_s=1.0,
           files={"count": 1, "bytes": len(pack), "packed": True}, **job)
    dest = tmp_path / "files.tar.gz"
    remote.download_files(first, dest)
    assert dest.read_bytes() == pack
    sent = (home["gw"] / "requests.jsonl").read_text()
    assert '"rpc-upload-delta-resume"' in sent and '"rpc-download-resume"' in sent


def test_a_project_off_the_list_is_refused_before_any_upload_and_the_owner_sets_it(
        home, monkeypatch):
    from mulebox.coordinator.store import Store

    monkeypatch.setattr(gateway_admin, "load_node_config", lambda path: None)
    monkeypatch.setattr(gateway_admin, "open_local", lambda node, readonly=False: (
        Store(home["staging"].db_path).open(), home["staging"]))
    done = link("rpc", data=encode(request("submit", **submit_body(project="vacation"))))
    assert done.returncode == 4 and b"[remote.code_needed]" in done.stderr, done.stderr
    assert b"vacation" in done.stderr and b"--code" in done.stderr
    with home["store"].read() as conn:
        assert conn.execute("SELECT COUNT(*) FROM jobs WHERE project = 'vacation'").fetchone()[0] == 0
    submit(home["store"], home["staging"], project="shop", client="alice-desktop")
    code, reply = ask({"command": "projects", "name": "alice-laptop"})
    assert code == 0 and reply["projects"] == ["example-app"], reply
    assert reply["node_projects"][0]["project"] == "shop"
    code, reply = ask({"command": "projects", "name": "alice-laptop", "set": ["shop"]})
    assert reply["error"] == "remote.code_needed"  # adding asks the owner's code
    code, reply = ask({"command": "projects", "name": "alice-laptop", "set": []})
    assert code == 0 and reply["projects"] == []  # taking off asks none
    time.sleep(1.5)  # the service reads the table each second; a request reads it fresh anyway
    done = link("rpc", data=encode(request("submit", **submit_body())))
    assert done.returncode == 4 and b"[remote.code_needed]" in done.stderr


def test_the_dashboard_of_a_device_away_from_home(home, monkeypatch):
    """M27.22 whole: `mulebox dashboard open`'s own server, started as a process, shows the page its
    node's queue through the relay as it changes, follows a log, and cancels this device's job."""
    import http.client
    from urllib.parse import urlencode

    from mulebox.client.remote import Remote, request as client_request
    from mulebox.common.protocol import MessageType
    from mulebox.dashboard.away import door, running

    monkeypatch.setattr(ssh, "run_remote", REAL_RUN_REMOTE)
    monkeypatch.setenv("MULEBOX_ROUTE", "relay")
    monkeypatch.setenv("PYTHONPATH", str(Path(__file__).resolve().parents[2]))
    found = running.ensure("build-1")
    cookie, key = {}, []

    def send(method, path, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", found["port"], timeout=30)
        if key and path.startswith("/api/"):
            path += f"{'&' if '?' in path else '?'}key={key[0]}"
        conn.request(method, path, headers={**cookie, **(headers or {})})
        return conn.getresponse()

    def event(stream, kind, what=lambda body: True):
        name = None
        while line := stream.readline().decode():
            if line.startswith("event:"):
                name = line[6:].strip()
            elif line.startswith("data:") and name == kind and what(json.loads(line[5:])):
                return json.loads(line[5:])
        raise AssertionError(f"the stream ended with no such {kind}")

    try:
        assert send("GET", "/api/queue").status == 401
        came = send("GET", "/open?" + urlencode({"pass": door.new_pass(found["secret"])}))
        assert came.status == 303
        cookie["Cookie"] = came.headers["Set-Cookie"].split(";")[0]
        assert send("GET", "/api/queue").status == 401  # the cookie alone
        key.append(came.headers["Location"].partition("#key=")[2])
        assert b"data-away" in send("GET", "/").read() or send("GET", "/").status == 503  # not built
        events = send("GET", "/api/events")
        assert events.status == 200 and event(events, "queue")["queued"] == []
        theirs = submit(home["store"], home["staging"], time.time(), project="secret-app")
        job = Remote(load_client_config()).call(
            client_request(MessageType.SUBMIT, **submit_body())).body["job_id"]
        rows = event(events, "queue", lambda body: body["queued"])["queued"]
        assert [(row["job_id"], row["may_cancel"]) for row in rows] == [(job, True)]
        hidden = send("GET", f"/api/jobs/{theirs}")
        said = hidden.read()
        assert hidden.status == 404 and b"secret" not in said, said
        log = send("GET", f"/api/jobs/{job}/log?offset=0")
        assert event(log, "state")["state"] in ("queued", "uploading")
        done = send("POST", f"/api/jobs/{job}/cancel",
                    {"X-Mulebox-Token": key[0], "Origin": f"http://127.0.0.1:{found['port']}"})
        assert done.status == 200, done.read()
        assert event(log, "end")["outcome"] == "cancelled"
        assert '"board"' in (home["gw"] / "requests.jsonl").read_text()
    finally:
        running._ask(found, "/stop", **{"pass": door.new_pass(found["secret"])})
    until(lambda: running._read(running.folder()) is None, "the page's server to stop")
