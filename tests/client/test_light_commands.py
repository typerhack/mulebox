"""`mulebox light` (client/light_commands.py)."""

import argparse

import pytest

from mulebox.client import light_commands


def args(action="list", name=None, **extra):
    return argparse.Namespace(**{"action": action, "name": name, "project": None,
                                 "workflow": None, **extra})


def test_each_action_is_its_request():
    assert light_commands.body_for(args()) == {"action": "read"}
    body = light_commands.body_for(args("on", "build-1"))
    assert (body["action"], body["worker"], body["on"]) == ("node", "build-1", True) and body["by"]
    body = light_commands.body_for(args("slot", "test", project="example-app", workflow="ci"))
    assert (body["project"], body["job"], body["kind"], body["workflow"]) == (
        "example-app", "test", "runner", "ci")
    for wrong in (args("slot"), args("on"), args("list", "x")):
        with pytest.raises(light_commands.LightUsage):
            light_commands.body_for(wrong)


def test_the_list_says_what_each_job_does_and_why():
    text = "\n".join(light_commands.lines({
        "nodes": [{"name": "build-1", "on": True, "can": True, "job_id": "job-1"},
                  {"name": "mac-1", "on": False, "can": False, "job_id": None}],
        "jobs": [{"project": "example-app", "job": "scan", "kind": "job", "light": False,
                  "code": "counting", "text": "3 of the 5 measured runs it needs so far", "usual_s": 600},
                 {"project": "example-app", "job": "lint", "light": True, "slot": True,
                  "text": "its last 5 runs averaged 0.1 cores at most"},
                 {"project": "example-app", "job": "test", "kind": "runner", "workflow": "ci",
                  "light": True, "text": "its last 5 runs averaged 0.2 cores at most"}]}))
    assert "build-1: on, job-1 is in it" in text and "mac-1: cannot have one" in text
    assert "example-app scan, usually 10m" in text and "not known yet, 3 of the 5" in text
    assert "example-app test (GitHub, ci): light, its last" in text
    assert "example-app lint: always takes a slot" in text
