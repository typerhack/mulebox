"""The `light` request, its words and the start of a waiting light job (M16.18)."""

from mulebox.coordinator import api, light_state

from .helpers import queued, request
from .test_light_place import CAPS, QUIET, SCAN, T, claim, finished, load, past, turn_on
from mulebox.coordinator import queue


def ask(store, staging, now=T, **body):
    return api.handle(store, staging, request("light", **body), now)


def node(store, name="wrk-a", caps=CAPS):
    queue.claim(store, name, caps, 0, 10, now=T, slots=2, load=load())


def test_the_owner_turns_a_node_on_and_names_a_job(store, staging):
    node(store)
    past(store, staging)
    body = ask(store, staging).body
    assert body["nodes"] == [{"name": "wrk-a", "on": False, "can": True, "job_id": None}]
    assert [(f["job"], f["light"], f["usual_s"]) for f in body["fits"]] == [("scan", True, 600.0)]
    by = {"agent": "Claude Code"}
    ask(store, staging, action="node", worker="wrk-a", on=True, by=by)
    body = ask(store, staging, action="add", project="example-app", job="scan", by=by).body
    assert body["nodes"][0]["on"] and body["fits"] == []
    assert body["jobs"][0]["light"] and "averaged 0.1 cores at most" in body["jobs"][0]["text"]
    assert body["changes"][0]["added"][0]["job"] == "scan" and body["changes"][0]["by"] == by
    assert ask(store, staging, action="remove", project="example-app", job="scan").body["jobs"] == []


def test_what_cannot_be_is_refused_with_its_code(store, staging):
    node(store)
    node(store, "mac-1", ["darwin"])

    def code(**body):
        return ask(store, staging, **body).body["error_code"]
    assert code(action="node", worker="nobody", on=True) == "light.no_node"
    assert code(action="node", worker="mac-1", on=True) == "light.no_slices"
    assert code(action="add", project="example-app", job="run") == "light.any_command"
    assert code(action="remove", project="example-app", job="scan") == "light.not_named"
    assert code(action="set", nodes=[], jobs=[], base="old") == "light.changed"


def test_set_replaces_both_lists_from_the_version_read(store, staging):
    node(store)
    base = ask(store, staging).body["version"]
    body = ask(store, staging, action="set", nodes=["wrk-a"], base=base, jobs=[
        {"project": "example-app", "job": "test", "kind": "runner", "workflow": "ci"}]).body
    assert body["jobs"][0]["workflow"] == "ci" and body["version"] != base
    with store.read() as conn:
        assert light_state.choices(conn)["jobs"] == [("example-app", "test", "runner", "ci")]


def said(store, staging, job_id, now=T + 9):
    return api.handle(store, staging, request("status", job_id=job_id), now).body


def test_a_light_job_of_a_paused_project_has_no_start(store, staging):
    past(store, staging)
    turn_on(store, SCAN)
    node(store)
    scan = queued(store, staging, now=T, job="scan")
    assert said(store, staging, scan)["estimate"]["start_s"] == 0
    api.handle(store, staging, request("project_pause", action="pause", projects=["example-app"]), T)
    assert said(store, staging, scan)["estimate"] == {"none": "paused"}


def test_a_row_says_why_it_runs_there_waits_or_takes_a_slot(store, staging):
    past(store, staging)
    turn_on(store, SCAN, ("example-app", "loud", "job", ""))
    for n in (1, 2):
        queued(store, staging, now=T - 9, job="build", project=f"p{n}")
        claim(store, T - 8, 3 - n)
    first = queued(store, staging, now=T, job="scan")
    assert said(store, staging, first)["light"]["text"] == (
        "light: it starts beside the slots and takes none")
    assert claim(store, T + 1, 0)["place"] == "light"
    second = queued(store, staging, now=T + 2, job="scan", branch="other")
    body = said(store, staging, second)
    assert body["light"]["after"] == [first] and "waits for the light place" in body["light"]["text"]
    assert 570 <= body["estimate"]["start_s"] <= 600  # when the first is done, not a free slot
    finished(store, staging, {**QUIET, "unseen": ["docker build"]}, job="loud")
    loud = queued(store, staging, now=T + 3, job="loud")
    light = said(store, staging, loud)["light"]
    assert light["code"] == "unseen" and "waits for a slot" in light["text"]
    other = queued(store, staging, now=T + 4, job="build")
    assert "light" not in said(store, staging, other)
