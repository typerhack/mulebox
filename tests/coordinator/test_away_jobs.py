"""A job a device sends from away runs isolated and walled; an Apple or compose job is refused
(coordinator/away_jobs.py, principal.py; M27.8)."""

import io
import json

from mulebox.common import compose, isolation
from mulebox.common.protocol import encode
from mulebox.coordinator import away_jobs, needs, principal, rpc
from mulebox.coordinator import store as st

from .helpers import request, submit_body

AWAY = principal.device("alice-laptop", frozenset({"example-app"}), 5)
HOME = principal.lan_device("alice-laptop")


def call(store, staging, caller, **extra) -> dict:
    out = io.BytesIO()
    msg = request("submit", **submit_body(**extra))
    rpc.run_rpc(store, staging, io.BytesIO(encode(msg)), out, io.StringIO(),
                clock=lambda: 1000.0, sleep=lambda s: None, caller=caller)
    return json.loads(out.getvalue().splitlines()[0])


def needs_of(store, job_id):
    with store.read() as conn:
        return st.require_job(conn, job_id)["needs"]


def test_a_job_from_away_is_isolated_and_walled_whatever_its_project_asks(store, staging):
    reply = call(store, staging, AWAY, needs=[isolation.UNISOLATED, "playwright"])
    assert reply["type"] == "submit_ok", reply
    have = needs_of(store, reply["body"]["job_id"])
    assert {isolation.CAPABILITY, isolation.WALLED, "playwright", "linux"} <= set(have)
    assert isolation.UNISOLATED not in have


def test_a_job_from_home_is_left_as_its_project_says(store, staging):
    reply = call(store, staging, HOME, needs=[isolation.UNISOLATED])
    have = needs_of(store, reply["body"]["job_id"])
    assert isolation.WALLED not in have and isolation.UNISOLATED in have


def test_an_apple_job_from_away_is_refused_before_anything_goes_up(store, staging):
    for extra in ({"os": "macos"}, {"needs": ["xcode"]}):
        reply = call(store, staging, AWAY, **extra)
        assert reply["type"] == "error", reply
        assert reply["body"]["error_code"] == "remote.apple_refused"
        assert "at home" in reply["body"]["fix"]
    assert call(store, staging, AWAY, os="any")["type"] == "submit_ok"


def test_a_compose_job_the_owner_allowed_runs_walled_on_a_node_that_walls_compose(store,
                                                                                 staging):
    allowed = principal.device("alice-laptop", frozenset({"example-app"}), 5,
                               frozenset({"example-app"}))
    reply = call(store, staging, allowed, env={compose.COMPOSE_FILES_KEY: "compose.yml"})
    assert reply["type"] == "submit_ok", reply
    have = needs_of(store, reply["body"]["job_id"])
    assert {isolation.WALLED, isolation.WALLED_COMPOSE} <= set(have)
    other = principal.device("alice-laptop", frozenset({"example-app", "shop"}), 5,
                             frozenset({"shop"}))
    reply = call(store, staging, other, env={compose.COMPOSE_FILES_KEY: "compose.yml"})
    assert reply["body"]["error_code"] == "remote.compose_refused"
    assert "--compose-on" in reply["body"]["fix"]


def test_a_compose_job_from_away_is_refused(store, staging):
    reply = call(store, staging, AWAY, env={compose.COMPOSE_FILES_KEY: "compose.yml"})
    assert reply["body"]["error_code"] == "remote.compose_refused"
    with store.read() as conn:
        assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 0


def test_odd_fields_from_an_older_client_do_not_break_the_rules():
    assert away_jobs.refusal({"needs": "x", "os": 3, "env": []}) is None
    assert away_jobs.shaped({"needs": None})["needs"] == [isolation.CAPABILITY, isolation.WALLED]


def test_a_job_from_away_never_takes_over_a_kept_job(store, staging):
    reply = call(store, staging, AWAY, from_stage="command")
    assert reply["type"] == "submit_ok" and "rerun" not in reply["body"]
    with store.read() as conn:
        job = st.require_job(conn, reply["body"]["job_id"])
    assert job["from_stage"] is None and job["pinned_worker"] is None


def test_with_no_node_that_walls_the_refusal_says_to_upgrade():
    old = {"worker": "build-1", "capabilities": ["docker", "isolated", "linux"]}  # before 1.78.0
    said = needs.refusal([old], [isolation.CAPABILITY, isolation.WALLED, "linux"])
    assert said is not None and "1.78.0" in said and "run the job at home" in said
    walls = {"worker": "build-2", "capabilities": ["docker", "isolated", "walled", "linux"]}
    assert needs.refusal([old, walls], [isolation.CAPABILITY, isolation.WALLED, "linux"]) is None
