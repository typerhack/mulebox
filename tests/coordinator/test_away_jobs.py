"""A job a device sends from away runs isolated and walled; an Apple or compose job is refused
(coordinator/away_jobs.py, principal.py; M27.8)."""

import io
import json

from mulebox.common import compose, isolation
from mulebox.common.protocol import encode
from mulebox.coordinator import api, away_jobs, needs, principal, rpc
from mulebox.coordinator import store as st

from .helpers import request, submit_body

AWAY = principal.device("alice-laptop", frozenset({"example-app"}), 5)
HOME = principal.lan_device("alice-laptop")


HERE = {"url": "http://192.168.1.50:8090", "at_node": "http://127.0.0.1:8091"}


def call(store, staging, caller, dashboard=None, **extra) -> dict:
    out = io.BytesIO()
    msg = request("submit", **submit_body(**extra))
    rpc.run_rpc(store, staging, io.BytesIO(encode(msg)), out, io.StringIO(),
                clock=lambda: 1000.0, sleep=lambda s: None, caller=caller, dashboard=dashboard)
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


def test_a_device_from_away_is_told_what_it_may_do_and_no_one_else_is(store, staging):
    def asked(caller, dashboard=None):
        out = io.BytesIO()
        rpc.run_rpc(store, staging, io.BytesIO(encode(request("machines"))), out, io.StringIO(),
                    clock=lambda: 1000.0, sleep=lambda s: None, caller=caller,
                    dashboard=dashboard)
        return json.loads(out.getvalue().splitlines()[0])["body"]

    device = principal.device("alice-laptop", frozenset({"shop", "example-app"}), 5,
                              frozenset({"shop"}))
    assert asked(device)["away"] == {"device": "alice-laptop", "compose": ["shop"],
                                     "projects": ["example-app", "shop"]}
    body = asked(device, HERE)
    assert body["away"]["at_node"] == HERE["at_node"] and "dashboard" not in body
    assert "away" not in asked(HOME) and "away" not in asked(principal.OWNER)


def test_a_compose_job_from_away_is_refused_with_all_its_user_needs(store, staging):
    reply = call(store, staging, AWAY, HERE, env={compose.COMPOSE_FILES_KEY: "compose.yml"})
    assert reply["body"]["error_code"] == "remote.compose_refused"
    fix, ask = reply["body"]["fix"], reply["body"]["ask"]
    command = "mulebox remote projects --device alice-laptop --compose-on example-app"
    assert fix.startswith("ask your user") and "only at home" in fix and f"`{command}`" in fix
    assert "http://127.0.0.1:8091/#/remote" in fix and "Compose from away" in fix
    assert "send the job again" in fix
    assert "192.168.1.50" not in json.dumps(reply)  # no LAN address for a device away
    assert (ask["at_home"], ask["from_away"], ask["project"]) == (command, None, "example-app")
    assert ask["dashboard"]["at_node"] == "http://127.0.0.1:8091/#/remote"
    with store.read() as conn:
        assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 0


def test_where_the_gateway_takes_it_from_away_the_refusal_says_that_first(store, staging):
    caller = principal.device("alice-laptop", frozenset({"example-app"}), 5, remote_page=True)
    reply = call(store, staging, caller, HERE, env={compose.COMPOSE_FILES_KEY: "compose.yml"})
    fix, ask = reply["body"]["fix"], reply["body"]["ask"]
    assert "From here: `mulebox dashboard open`" in fix and "only at home:" not in fix
    assert "--compose-on example-app" in fix and ask["from_away"] == "mulebox dashboard open"
    assert api._allowed_away(caller, None)["away"]["remote_page"] is True


def test_a_project_off_the_list_is_refused_with_the_way_from_here(store, staging):
    device = principal.device("alice-laptop", frozenset({"shop"}), 5)
    body = call(store, staging, device)["body"]
    assert body["error_code"] == "remote.project_not_allowed"
    assert body["ask"]["from_away"] == "mulebox check --code <code>"
    assert "--add example-app" in body["fix"] and "127.0.0.1" not in body["fix"]  # not known: not said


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
