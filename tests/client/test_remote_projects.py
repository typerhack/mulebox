"""`mulebox remote projects` (remote_projects.py, M27.14): the node's projects to pick from, the
list set with a code only when it adds one, and a checklist at a terminal."""

import json

import pytest

from mulebox.client import remote_pair, remote_projects
from mulebox.client.remote_pair import RemoteError
from mulebox.common.config import load_client_config
from mulebox.common import ssh

from .test_remote_pair import Gateway, home  # noqa: F401 - the fixture

NODE = [{"project": "shop", "last_ran": 1_800_000_000, "from": "alice-desktop"},
        {"project": "example-app", "last_ran": 1_790_000_000, "from": "alice-laptop"}]


def listed(projects):
    return {"ok": True, "device": "alice-laptop", "projects": projects, "node_projects": NODE}


def test_the_nodes_projects_come_with_whether_each_is_on_the_list(home, monkeypatch):
    monkeypatch.setattr(ssh, "run_remote", Gateway([listed(["example-app", "gone"])]).run_remote)
    found = remote_projects.show(load_client_config(), "alice-laptop")
    assert [(r["project"], r["allowed"]) for r in found["node_projects"]] == [
        ("shop", False), ("example-app", True), ("gone", True)]


def test_a_list_that_adds_asks_the_code_and_one_that_takes_off_does_not(home, monkeypatch):
    config = load_client_config()
    needed = {"ok": False, "error": "remote.code_needed", "message": "needs a code"}
    gateway = Gateway([needed, {"ok": True, "projects": ["example-app", "shop"]}])
    monkeypatch.setattr(ssh, "run_remote", gateway.run_remote)
    said = []
    reply = remote_projects.set_list(config, "alice-laptop", ["example-app", "shop"], None,
                                     lambda: "123456", said.append)
    assert reply["projects"] == ["example-app", "shop"]
    assert "code" not in gateway.asked[0] and gateway.asked[1]["code"] == "123456"
    gateway = Gateway([{"ok": True, "projects": []}])
    monkeypatch.setattr(ssh, "run_remote", gateway.run_remote)
    remote_projects.set_list(config, "alice-laptop", [], None, None, said.append)
    assert gateway.asked == [{"command": "projects", "name": "alice-laptop", "set": []}]
    gateway = Gateway([needed])
    monkeypatch.setattr(ssh, "run_remote", gateway.run_remote)
    with pytest.raises(RemoteError) as refused:  # no person, no code: the agent asks the user
        remote_projects.set_list(config, "alice-laptop", ["shop"], None, None, said.append)
    assert refused.value.error_code == "remote.code_needed"


def test_add_remove_and_set_and_the_numbers_picked():
    assert remote_projects.changed(["a", "b"], ["c"], ["a"], None) == ["b", "c"]
    assert remote_projects.changed(["a", "b"], ["d"], [], ["c"]) == ["c", "d"]
    rows = [{"project": "shop"}, {"project": "example-app"}]
    assert remote_projects.picked(rows, "2, 1") == ["example-app", "shop"]
    assert remote_projects.picked(rows, "  ") is None
    with pytest.raises(ValueError):
        remote_projects.picked(rows, "3")


def test_the_command_prints_json_and_sets_with_a_code(home, monkeypatch, capsys):
    from mulebox import cli

    gateway = Gateway([listed(["example-app"]), listed(["example-app"]),
                       {"ok": True, "projects": ["example-app", "shop"], "added": ["shop"]}])
    monkeypatch.setattr(ssh, "run_remote", gateway.run_remote)
    assert cli.main(["remote", "projects", "--device", "alice-laptop", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["projects"] == ["example-app"] and out["node_projects"][0]["project"] == "shop"
    assert cli.main(["remote", "projects", "--device", "alice-laptop", "--add", "shop",
                     "--code", "654321"]) == 0
    assert gateway.asked[-1] == {"command": "projects", "name": "alice-laptop",
                                 "set": ["example-app", "shop"], "code": "654321"}
    assert "example-app, shop" in capsys.readouterr().err


def test_at_a_terminal_the_owner_ticks_the_projects(home, monkeypatch, capsys):
    from mulebox import cli

    monkeypatch.setattr(remote_pair, "interactive", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt: "1")
    gateway = Gateway([listed(["example-app"]), {"ok": True, "projects": ["shop"]}])
    monkeypatch.setattr(ssh, "run_remote", gateway.run_remote)
    assert cli.main(["remote", "projects", "--device", "alice-laptop", "--code", "1"]) == 0
    assert gateway.asked[-1]["set"] == ["shop"]
    shown = capsys.readouterr().out
    assert "[ ] shop" in shown and "[x] example-app" in shown


def test_with_no_pairing_and_no_device_named_it_says_so(home):
    with pytest.raises(RemoteError) as refused:
        remote_projects.this_device()
    assert refused.value.error_code == "remote.not_paired"


@pytest.mark.parametrize("link, carried", [("/bin/mulebox-link", True), (None, False)])
def test_a_submit_carries_the_code_through_the_relay_only(home, monkeypatch, link, carried):
    from mulebox.client import route
    from mulebox.client.remote import CoordinatorError, Remote, request
    from mulebox.common.protocol import MessageType

    sent = []

    def run_remote(target, argv, stdin=None, **_):
        sent.append(json.loads(stdin))
        reply = {"v": 1, "type": "error", "request_id": "r",
                 "body": {"code": "not_found", "message": "only what was sent counts here"}}
        return ssh.RemoteResult(0, (json.dumps(reply) + "\n").encode(), b"")

    monkeypatch.setattr(ssh, "run_remote", run_remote)
    remote = Remote(load_client_config(), owner=True)
    remote.route, remote.project_code = route.Route(link=link), " 123456 "
    from tests.coordinator.helpers import submit_body

    for msg in (request(MessageType.SUBMIT, **submit_body(project="shop")),
                request(MessageType.STATUS, job_id="job-1")):
        with pytest.raises(CoordinatorError):
            remote.call(msg)
    assert sent[0]["body"].get("project_code") == ("123456" if carried else None)
    assert "project_code" not in sent[1]["body"]


def test_compose_from_away_is_turned_on_with_a_code_and_off_with_none(home, monkeypatch, capsys):
    from mulebox import cli

    shown = {**listed(["example-app"]), "compose": ["shop"]}
    gateway = Gateway([shown, {"ok": True, "compose": ["example-app", "shop"]},
                       shown, {"ok": True, "compose": []}])
    monkeypatch.setattr(ssh, "run_remote", gateway.run_remote)
    assert cli.main(["remote", "projects", "--device", "alice-laptop", "--compose-on",
                     "example-app", "--code", "111111"]) == 0
    assert gateway.asked[1] == {"command": "projects", "name": "alice-laptop",
                                "compose": ["example-app", "shop"], "code": "111111"}
    assert cli.main(["remote", "projects", "--device", "alice-laptop", "--compose-off",
                     "shop"]) == 0
    assert gateway.asked[3] == {"command": "projects", "name": "alice-laptop", "compose": []}
    assert "no project" in capsys.readouterr().err


def test_compose_on_with_add_is_refused_and_one_off_the_list_is_named(home, monkeypatch, capsys):
    from mulebox import cli

    shown = {**listed(["example-app"]), "compose": []}
    gateway = Gateway([shown, shown, {"ok": True, "compose": ["shop"]}])
    monkeypatch.setattr(ssh, "run_remote", gateway.run_remote)
    assert cli.main(["remote", "projects", "--device", "alice-laptop", "--add", "shop",
                     "--compose-on", "shop", "--code", "111111"]) != 0
    assert "one at a time" in capsys.readouterr().err and len(gateway.asked) == 1
    assert cli.main(["remote", "projects", "--device", "alice-laptop", "--compose-on", "shop",
                     "--code", "111111"]) == 0
    assert "not on its list yet" in capsys.readouterr().err
