"""An upgrade to a release asked from away (principal.py, upgrade_release.py; M27.20): the device
checks first and asks, its row stamped with its key, only that key follows it, and a lan device
key may not ask at all."""

import io
import json

from mulebox.common.protocol import encode
from mulebox.common.upgrade_release_feature import CAPABILITY
from mulebox.coordinator import principal, queue, rpc, transfers
from mulebox.coordinator.principal import OWNER

from .helpers import request

AWAY = principal.device("laptop", frozenset({"example-app"}), 5, key="SHA256:laptop")
OTHER = principal.device("phone", frozenset({"example-app"}), 5, key="SHA256:phone")
LAN = principal.lan_device("desk", key="SHA256:desk")


def call(store, staging, caller, now=1000.0, **body):
    out = io.BytesIO()
    rpc.run_rpc(store, staging, io.BytesIO(encode(request("upgrade", **body))), out,
                io.StringIO(), clock=lambda: now, sleep=lambda s: None, caller=caller)
    reply = json.loads(out.getvalue().splitlines()[0])
    return reply["type"], reply["body"]


def seen(store, version="1.158.0"):
    queue.claim(store, "build-1", ["linux", CAPABILITY], 0, 10, now=999.0, version=version)


def test_a_device_checks_then_asks_and_its_row_is_its_own(store, staging):
    seen(store)
    kind, can = call(store, staging, AWAY, action="release_check", worker="build-1",
                     version="1.159.0")
    assert kind == "upgrade_ok" and can["can"] and can["running"] == "1.158.0"
    kind, made = call(store, staging, AWAY, action="release", worker="build-1",
                      version="1.159.0", client="someone else", key="SHA256:forged")
    assert kind == "status_ok"
    with store.read() as conn:
        row = conn.execute("SELECT client, fingerprint FROM jobs WHERE job_id = ?",
                           (made["job_id"],)).fetchone()
    assert row["client"] == "laptop"  # its certificate's name, not what it said
    assert row["fingerprint"] == "SHA256:laptop"  # the key it came with, not what it said
    with store.read() as conn:  # its card says it came through the relay
        assert transfers.sent_through(conn, [made["job_id"]]) == {made["job_id"]: "laptop"}
    kind, followed = call(store, staging, AWAY, action="follow", job_id=made["job_id"])
    assert kind == "status_ok" and followed["state"] == "queued"
    assert set(followed) == {"job_id", "worker", "version", "state", "steps", "usual"}
    kind, body = call(store, staging, OTHER, action="follow", job_id=made["job_id"])
    assert kind == "error" and "another key" in body["message"]


def test_a_check_that_cannot_makes_nothing(store, staging):
    seen(store, version="1.159.0")
    kind, body = call(store, staging, AWAY, action="release_check", worker="build-1",
                      version="1.159.0")
    assert kind == "error" and body["error_code"] == "upgrade.not_newer"
    with store.read() as conn:
        assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 0


def test_a_device_gets_no_other_upgrade_action(store, staging):
    for action in ("queue", "turn", "done", "renew", "look", "step"):
        kind, body = call(store, staging, AWAY, action=action, worker="build-1",
                          version="9.9.9", job_id="job-01MABS8XGRXXAM871VA9WV3Y0Z")
        assert kind == "error" and "may not" in body["message"], action


def test_a_lan_device_key_may_not_ask_for_an_upgrade(store, staging):
    seen(store)
    kind, body = call(store, staging, LAN, action="release", worker="build-1", version="1.159.0")
    assert kind == "error" and body["error_code"] == "device.key_refused"


def test_a_failed_fetch_says_why_to_the_one_following(store, staging):
    seen(store)
    job_id = call(store, staging, OWNER, action="release", worker="build-1",
                  version="1.159.0")[1]["job_id"]
    call(store, staging, OWNER, action="done", job_id=job_id, passed=False,
         log="mulebox: [upgrade.not_signed] release 1.159.0 has no signed manifest yet\n")
    kind, followed = call(store, staging, OWNER, action="follow", job_id=job_id)
    assert followed["outcome"] == "failed"
    assert followed["why"].startswith("[upgrade.not_signed]")
