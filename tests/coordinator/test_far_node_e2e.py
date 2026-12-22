"""A node in another place, end to end: the worker's own link (worker/relay_link.py) through the
real `mulebox-link`, relay and gateway to the real coordinator (M27.11, step 3)."""

import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import pytest

from mulebox.common.protocol import MessageType
from mulebox.worker.cert_keeper import CertKeeper
from mulebox.worker.link import LinkError, request as ask_for
from mulebox.worker.relay_link import RelayLink

from .helpers import queued, snapshot
from .test_remote_gateway_e2e import LINK, ask, home, pytestmark, totp, until  # noqa: F401


@pytest.fixture
def pairing_secret(monkeypatch):
    """The 2FA secret the first pairing shows, kept for a code of a later step."""
    from . import test_remote_gateway_e2e as e2e
    kept = {}
    real = e2e.totp
    monkeypatch.setattr(e2e, "totp", lambda secret, ahead=0: (kept.update(secret=secret),
                                                              real(secret, ahead))[1])
    return kept


def next_code(gw: Path, secret: str) -> str:
    """A code of a step not used yet: the fixture took this one and the next."""
    path = gw / "two_factor.json"
    saved = json.loads(path.read_text())
    for key in [k for k in saved if "step" in k or "used" in k]:
        saved[key] = {} if isinstance(saved[key], dict) else 0
    path.write_text(json.dumps(saved))
    return totp(secret)


def test_a_node_in_another_place_runs_a_job_of_its_project_and_no_other(pairing_secret, home):  # noqa: F811
    store, staging, gw = home["store"], home["staging"], home["gw"]
    folder = Path(tempfile.mkdtemp(prefix="mbf-", dir="/tmp"))
    try:
        creds = folder / "far"
        creds.mkdir(mode=0o700)
        key = json.loads(subprocess.run([LINK, "key", "--out", creds / "device.key"], check=True,
                                        capture_output=True).stdout)
        code, begun = ask({"command": "pair_begin", "name": "office-1", "role": "node",
                           "algorithm": key["algorithm"], "public_key": key["public_key"],
                           "label": "build-1", "setup_ok": False})
        assert code == 0 and begun["role"] == "node", begun
        code, done = ask({"command": "pair_finish", "pairing": begun["pairing"],
                          "code": next_code(gw, pairing_secret["secret"])})
        assert code == 0 and done["role"] == "node", done
        for name, text in (("device.crt", done["certificate"]),
                           ("root.crt", done["root_certificate"]),
                           ("pairing.json", json.dumps(
                               {"gateway_pin": done["gateway_pin"],
                                "certificate_ends": done["certificate_ends"]})),
                           ("relay.json", json.dumps({"url": done["relay"],
                                                      "token": done["relay_token"]}))):
            (creds / name).write_text(text)
        far = RelayLink(creds, folder / "staging", str(LINK))

        def claim():
            return far.call(ask_for(MessageType.CLAIM, worker="office-1", capabilities=["node"],
                                    free_slots=1, slots=1))
        with pytest.raises(LinkError) as shut:
            claim()
        assert shut.value.error_code in ("remote.nodes_off", "remote.away_off"), "not let in yet"
        assert ask({"command": "nodes_on", "code": next_code(gw, pairing_secret["secret"])})[0] == 0
        projects = {"command": "projects", "name": "office-1", "set": ["example-app"],
                    "code": next_code(gw, pairing_secret["secret"])}
        code, reply = ask(projects)
        assert code == 0, reply

        def answers():
            try:
                return claim().type is MessageType.CLAIM_NONE
            except LinkError:
                return False
        until(answers, "the gateway to let the node in")
        queued(store, staging, time.time(), project="other-app")
        assert claim().type is MessageType.CLAIM_NONE, "a project the owner did not pick"
        job = queued(store, staging, time.time(), project="example-app")
        got = claim()
        assert got.type is MessageType.CLAIM_OK and got.body["job_id"] == job
        far.fetch_snapshot(job, folder / "snapshot")
        assert (folder / "snapshot").read_bytes() == snapshot()[0]
        of = {"job_id": job, "attempt_id": got.body["attempt_id"]}
        assert far.call(ask_for(MessageType.JOB_UPDATE, state="running", **of)).type is not (
            MessageType.ERROR)
        assert far.call(ask_for(MessageType.RESULT, outcome="passed", exit_code=0, duration_s=1.0,
                                **of)).type is not MessageType.ERROR
        with store.read() as conn:
            assert conn.execute("SELECT outcome FROM jobs WHERE job_id = ?",
                                (job,)).fetchone()[0] == "passed"
        # Its certificate has 5 days left: the worker's own check gets another, and works with it.
        table = json.loads((gw / "devices.json").read_text())
        soon = int(time.time()) + 5 * 86_400
        table["nodes"][0]["cert_until"] = soon
        (gw / "devices.json").write_text(json.dumps(table))
        kept = json.loads((creds / "pairing.json").read_text())
        (creds / "pairing.json").write_text(json.dumps({**kept, "certificate_ends": soon}))
        CertKeeper(far).check()
        renewed = json.loads((creds / "pairing.json").read_text())
        assert renewed["certificate_ends"] > time.time() + 80 * 86_400
        assert (creds / "device.crt").read_text() != done["certificate"]
        shutil.copytree(creds, folder / "again", ignore=shutil.ignore_patterns("hold.*"))
        fresh = RelayLink(folder / "again", folder / "staging", str(LINK))  # a session of its own
        assert fresh.call(ask_for(MessageType.CLAIM, worker="office-1", capabilities=["node"],
                                  free_slots=1, slots=1)).type is MessageType.CLAIM_NONE
        assert ask({"command": "revoke", "name": "office-1"})[0] == 0
        time.sleep(1.5)
        with pytest.raises(LinkError):
            claim()
    finally:
        shutil.rmtree(folder, ignore_errors=True)
