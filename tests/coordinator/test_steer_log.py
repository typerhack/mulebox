"""Every steering of a job and every change of the order rules is kept with its origin, the
dashboard's included (M16.13, the owner's decision 2026-12-10)."""

from mulebox.common import steer_text
from mulebox.coordinator import api, device_keys, principal
from mulebox.dashboard import canceller

from .helpers import queued, request

ALICE = principal.lan_device("alice-laptop", "SHA256:" + "a" * 43)


def handle(store, staging, caller, type_, now=1000.0, **body):
    return api.handle(store, staging, request(type_, **body), now, caller=caller).body


def test_the_dashboards_steering_is_kept_with_its_origin(store, staging):
    job_id = queued(store, staging)
    dash = principal.DASHBOARD
    handle(store, staging, dash, "job_control", job_id=job_id, action="boost", now=1001.0)
    handle(store, staging, dash, "job_control", job_id=job_id, action="resume", now=1002.0)
    handle(store, staging, principal.OWNER, "job_control", job_id=job_id, action="pause",
           now=1003.0)  # a resume of a job not paused above changed nothing: no row
    handle(store, staging, dash, "cancel", job_id=job_id, now=1004.0)
    handle(store, staging, dash, "cancel", job_id=job_id, now=1005.0)  # nothing left to change
    steered = handle(store, staging, principal.OWNER, "status", job_id=job_id)["steered"]
    assert [(r["action"], r["origin"]) for r in steered] == [
        ("boost", "dashboard"), ("pause", "owner"), ("cancel", "dashboard")]
    assert steer_text.job_lines({"steered": steered})[0].startswith(
        "steered: boost by dashboard, ")


def test_a_device_keys_steering_names_the_device(store, staging):
    body = handle(store, staging, ALICE, "submit", project="example-app", job="check",
                  argv=["true"], idempotency_key="k-1", fingerprint="f" * 64,
                  base_commit="a" * 40, client="alice-laptop", branch="b-1")
    handle(store, staging, ALICE, "job_control", job_id=body["job_id"], action="pause")
    steered = handle(store, staging, ALICE, "status", job_id=body["job_id"])["steered"]
    assert steered[0]["origin"] == "device alice-laptop"


def test_a_change_of_the_order_rules_is_kept_with_its_origin(store, staging):
    dash = principal.DASHBOARD
    change = {"projects": {"example-app": 2}}
    done = handle(store, staging, dash, "queue_rules", action="set", rules=change)
    assert done["history"][-1]["origin"] == "dashboard"
    assert done["history"][-1]["detail"] == change
    handle(store, staging, dash, "queue_rules", action="set", rules=change)  # no change: no row
    handle(store, staging, principal.OWNER, "queue_rules", action="reset", now=1001.0)
    history = handle(store, staging, principal.OWNER, "queue_rules", action="get")["history"]
    assert [(r["action"], r["origin"]) for r in history] == [("set", "dashboard"),
                                                             ("reset", "owner")]
    assert steer_text.rules_line({"history": history})[0].startswith("Last changed: reset by owner")


def test_the_dashboard_says_it_is_the_dashboard_and_a_key_cannot():
    assert "--from-dashboard" in canceller.rpc_command(None)
    refused = None
    try:
        device_keys.gate_command("mulebox rpc --from-dashboard")
    except device_keys.DeviceRefused as exc:
        refused = exc
    assert refused is not None
