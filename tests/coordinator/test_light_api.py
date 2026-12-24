"""The `light` request, its words and the start of a waiting light job (M16.18)."""

from mulebox.coordinator import api, estimate_light, light_state, start_estimate

from .helpers import queued, request
from .test_light_place import CAPS, QUIET, T, claim, finished, load, past
from mulebox.coordinator import queue


def ask(store, staging, now=T, **body):
    return api.handle(store, staging, request("light", **body), now)


def node(store, name="wrk-a", caps=CAPS):
    queue.claim(store, name, caps, 0, 10, now=T, slots=2, load=load())


def test_mulebox_finds_the_light_jobs_and_a_person_makes_exceptions(store, staging):
    node(store)
    past(store, staging)
    past(store, staging, job="new", runs=2)
    past(store, staging, job="loud", usage={**QUIET, "cpu_s": 900.0})
    body = ask(store, staging).body
    assert body["nodes"] == [{"name": "wrk-a", "on": True, "can": True, "job_id": None}]
    assert [(j["job"], j["code"], j["slot"]) for j in body["jobs"]] == [
        ("scan", "light", False), ("new", "counting", False), ("loud", "busy", False)]
    by = {"agent": "Claude Code"}
    body = ask(store, staging, action="node", worker="wrk-a", on=False, by=by).body
    assert not body["nodes"][0]["on"] and body["changes"][0]["off"] == ["wrk-a"]
    body = ask(store, staging, action="slot", project="example-app", job="scan", by=by).body
    assert body["jobs"][0]["slot"] and body["jobs"][0]["light"]  # its runs are light, still
    assert body["changes"][0]["slot"][0]["job"] == "scan" and body["changes"][0]["by"] == by
    body = ask(store, staging, action="auto", project="example-app", job="scan").body
    assert not body["jobs"][0]["slot"] and body["changes"][0]["auto"][0]["job"] == "scan"


def test_what_cannot_be_is_refused_with_its_code(store, staging):
    node(store)
    node(store, "mac-1", ["darwin"])

    def code(**body):
        return ask(store, staging, **body).body["error_code"]
    assert code(action="node", worker="nobody", on=True) == "light.no_node"
    assert code(action="node", worker="mac-1", on=True) == "light.no_slices"
    assert code(action="auto", project="example-app", job="scan") == "light.not_named"
    assert code(action="set", off=[], slots=[], base="old") == "light.changed"


def test_set_replaces_the_exceptions_from_the_version_read(store, staging):
    node(store)
    base = ask(store, staging).body["version"]
    body = ask(store, staging, action="set", off=["wrk-a"], base=base, slots=[
        {"project": "example-app", "job": "test", "kind": "runner", "workflow": "ci"}]).body
    assert body["jobs"][0]["workflow"] == "ci" and body["version"] != base
    with store.read() as conn:
        assert light_state.choices(conn)["slots"] == [("example-app", "test", "runner", "ci")]


def said(store, staging, job_id, now=T + 9):
    return api.handle(store, staging, request("status", job_id=job_id), now).body


def test_a_light_job_of_a_paused_project_has_no_start(store, staging):
    past(store, staging)
    node(store)
    scan = queued(store, staging, now=T, job="scan")
    assert said(store, staging, scan)["estimate"]["start_s"] == 0
    api.handle(store, staging, request("project_pause", action="pause", projects=["example-app"]), T)
    assert said(store, staging, scan)["estimate"] == {"none": "paused"}


def test_a_light_row_says_so_and_any_other_nothing(store, staging):
    past(store, staging)
    for n in (1, 2):
        queued(store, staging, now=T - 9, job="build", project=f"p{n}")
        claim(store, T - 8, 3 - n)
    first = queued(store, staging, now=T, job="scan")
    assert said(store, staging, first)["light"]["text"] == (
        "light: it starts beside the slots and takes none")
    assert claim(store, T + 1, 0)["place"] == "light"
    second = queued(store, staging, now=T + 2, job="scan", branch="other")
    body = said(store, staging, second)
    assert body["light"]["after"] == [first] and "leaves the light place" in body["light"]["text"]
    assert 570 <= body["estimate"]["start_s"] <= 600  # when the first is done, not a free slot
    finished(store, staging, {**QUIET, "unseen": ["docker build"]}, job="loud")
    loud = queued(store, staging, now=T + 3, job="loud")
    assert "light" not in said(store, staging, loud)
    other = queued(store, staging, now=T + 4, job="build")
    assert "light" not in said(store, staging, other)


def test_a_light_job_holds_an_upgrade_back_though_its_place_was_switched_off(store, staging):
    past(store, staging)
    node(store)
    first = queued(store, staging, now=T, job="scan")
    assert claim(store, T + 1, 0)["place"] == "light"
    ask(store, staging, action="node", worker="wrk-a", on=False)
    with store.read() as conn:
        nodes = start_estimate.read_nodes(conn, T + 2, 2)
        assert estimate_light.read(conn, [], nodes, T + 2).free["wrk-a"][1] == first
