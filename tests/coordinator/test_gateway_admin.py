"""The node's side of `mulebox remote` (gateway_admin.py): which requests pass, what it adds, and
how it runs the gateway; against a stand-in gateway, so no Rust build is needed."""

import json
import os

import pytest

from mulebox.coordinator import gateway_admin
from mulebox.coordinator.store import Store

STAND_IN = """#!/bin/sh
cat > "$(dirname "$0")/asked.json"
echo "$@" > "$(dirname "$0")/argv"
printf '%s\\n' '{"ok": false, "error": "remote.not_paired", "message": "no such device"}'
exit 1
"""


@pytest.fixture
def stand_in(tmp_path):
    program = tmp_path / "bin" / "mulebox-gateway"
    program.parent.mkdir()
    program.write_text(STAND_IN)
    os.chmod(program, 0o755)
    return program


def test_only_the_requests_remote_sends_pass(monkeypatch):
    monkeypatch.setattr(gateway_admin, "projects_of", lambda device, config: [])
    for line in ["", "not json", "[]", '{"command": "reset_2fa"}', '{"command": "serve"}']:
        with pytest.raises(gateway_admin.GatewayError) as refused:
            gateway_admin.prepare(line, None, {})
        assert refused.value.error_code == "remote.request_invalid"


def test_who_asked_and_the_devices_projects_are_the_nodes_word(monkeypatch):
    monkeypatch.setattr(gateway_admin, "projects_of",
                        lambda device, config: ["example-app"] if device == "alice-laptop" else [])
    line = json.dumps({"command": "pair_begin", "name": "alice-laptop", "by": "me",
                       "projects": ["everything"]})
    env = {"SSH_CONNECTION": "192.168.1.50 50000 192.168.1.10 22"}
    ask = gateway_admin.prepare(line, None, env)
    assert ask["by"] == "the owner's ssh login from 192.168.1.50"
    assert ask["projects"] == ["example-app"]


def test_the_dashboard_names_itself_for_the_audit_log_never_a_body_s_word():
    line = json.dumps({"command": "away_off", "by": "someone else"})
    ask = gateway_admin.prepare(line, None, {}, by="the owner on the dashboard")
    assert ask["by"] == "the owner on the dashboard"
    assert gateway_admin.prepare(line, None, {})["by"] == "the owner on the node"


def test_the_projects_are_those_the_device_ran_here(store, staging, monkeypatch):
    from .helpers import submit

    for project, client in [("example-app", "alice-laptop"), ("example-api", "alice-laptop"),
                            ("example-app", "alice-laptop"), ("other-app", "build-2")]:
        submit(store, staging, project=project, client=client)
    monkeypatch.setattr(gateway_admin, "load_node_config", lambda path: None)
    monkeypatch.setattr(gateway_admin, "open_local",
                        lambda node, readonly=False: (Store(staging.db_path).open(), staging))
    assert gateway_admin.projects_of("alice-laptop", None) == ["example-api", "example-app"]
    assert gateway_admin.projects_of("someone-else", None) == []


def test_with_no_node_config_a_device_has_no_projects(tmp_path):
    assert gateway_admin.projects_of("alice-laptop", tmp_path / "none.toml") == []


def test_its_own_store_is_run_as_the_nodes_user(tmp_path, stand_in):
    env = {"MULEBOX_GATEWAY_STORE": str(tmp_path / "store"), "MULEBOX_GATEWAY_BIN": str(stand_in)}
    found = gateway_admin.locate(env, tmp_path)
    assert found == gateway_admin.Gateway(
        [str(stand_in), "--store", str(tmp_path / "store"), "request", "--unprotected"],
        protected=False)
    code, reply = gateway_admin.run(found, {"command": "list", "by": "x"})
    assert code == 1 and reply["error"] == "remote.not_paired" and reply["protected"] is False
    assert json.loads((stand_in.parent / "asked.json").read_text()) == {"command": "list",
                                                                       "by": "x"}


def test_a_binary_sudo_runs_must_be_roots_alone(tmp_path, monkeypatch):
    program = tmp_path / "mulebox-gateway"
    monkeypatch.setattr(gateway_admin, "SYSTEM_BIN", program)
    with pytest.raises(gateway_admin.GatewayError, match="not installed"):
        gateway_admin._check_system_bin()
    program.write_text("")
    with pytest.raises(gateway_admin.GatewayError, match="root") as refused:
        gateway_admin._check_system_bin()  # this test's user owns it, not root
    assert refused.value.error_code == "remote.store"


def test_a_store_of_another_user_goes_through_sudo(tmp_path, monkeypatch):
    class Found:
        st_uid = os.getuid() + 1

    store = tmp_path / "store"
    real_stat = type(store).stat
    monkeypatch.setattr(type(store), "stat",
                        lambda self, **kw: Found() if self == store else real_stat(self, **kw))
    monkeypatch.setattr(gateway_admin, "_check_system_bin", lambda: None)
    monkeypatch.setattr(gateway_admin.pwd, "getpwuid",
                        lambda uid: type("P", (), {"pw_name": "mulebox-gateway"})())
    found = gateway_admin.locate({"MULEBOX_GATEWAY_STORE": str(store)}, tmp_path)
    assert found.protected is True
    assert found.argv == ["sudo", "-n", "-u", "mulebox-gateway",
                          str(gateway_admin.SYSTEM_BIN), "--store", str(store), "request"]


def test_sudo_asking_a_password_names_the_missing_rule(tmp_path):
    program = tmp_path / "sudo"
    program.write_text("#!/bin/sh\necho 'sudo: a password is required' >&2\nexit 1\n")
    os.chmod(program, 0o755)
    with pytest.raises(gateway_admin.GatewayError, match="rule") as refused:
        gateway_admin.run(gateway_admin.Gateway([str(program)], protected=True), {})
    assert refused.value.error_code == "remote.store"


def _words(*words, for_=None, code=None, **limits):
    import argparse
    return argparse.Namespace(words=list(words), for_=for_, code=code,
                              **{name: limits.get(name) for name in gateway_admin.LIMITS})


def test_the_owners_words_on_the_node_become_the_gateways_requests():
    assert gateway_admin.asked(_words("away", "on")) == {"command": "away_on"}
    assert gateway_admin.asked(_words("away", "on", for_="2d")) == {"command": "away_on",
                                                                    "seconds": 172800}
    assert gateway_admin.asked(_words("away", "off")) == {"command": "away_off"}
    assert gateway_admin.asked(_words("limits")) == {"command": "limits"}
    assert gateway_admin.asked(_words("limits", uploads=3)) == {"command": "limits",
                                                               "set": {"uploads": 3}}
    assert gateway_admin.asked(_words("away", "on", code="123456")) == {"command": "away_on",
                                                                        "code": "123456"}
    assert gateway_admin.asked(_words("limits", uploads=3, code="123456")) == {
        "command": "limits", "set": {"uploads": 3}, "code": "123456"}
    assert gateway_admin.asked(_words("limits", code="123456")) == {"command": "limits"}
    assert gateway_admin.asked(_words("nodes", "on", code="123456")) == {"command": "nodes_on",
                                                                         "code": "123456"}
    assert gateway_admin.asked(_words("nodes", "off")) == {"command": "nodes_off"}
    for bad in (_words("away"), _words("nodes"), _words("shell"), _words("away", "on", for_="soon")):
        with pytest.raises(gateway_admin.GatewayError):
            gateway_admin.asked(bad)


def test_away_requests_pass_to_the_gateway_with_who_asked(stand_in, monkeypatch):
    env = {"MULEBOX_GATEWAY_BIN": str(stand_in), "MULEBOX_GATEWAY_STORE": str(stand_in.parent),
           "SSH_CONNECTION": "192.168.1.50 50000 192.168.1.10 22"}
    gateway_admin.answer(json.dumps({"command": "away_on", "seconds": 600}), None, env)
    asked = json.loads((stand_in.parent / "asked.json").read_text())
    assert asked["command"] == "away_on" and asked["seconds"] == 600 and asked["by"]


def test_a_code_is_asked_only_at_a_terminal_and_only_when_needed(monkeypatch):
    monkeypatch.setattr(gateway_admin.getpass, "getpass", lambda prompt: " 123456 ")
    needed = {"ok": False, "error": "remote.code_needed", "message": "needs a code"}
    assert gateway_admin.ask_code(needed, at_terminal=True) == "123456"
    assert gateway_admin.ask_code(needed, at_terminal=False) is None
    assert gateway_admin.ask_code({"ok": False, "error": "remote.code_wrong"}, True) is None
    assert gateway_admin.ask_code({"ok": True}, True) is None


def test_away_switched_goes_into_the_settings_history(store, staging, monkeypatch):
    from mulebox.coordinator import setting_changes

    replies = iter([(0, {"ok": True, "nodes": True}), (0, {"ok": True, "away": True, "until": 2_000_000_000}),
                    (0, {"ok": True, "away": False}), (0, {"ok": True, "always": True, "until": None}),
                    (1, {"ok": False, "error": "remote.code_wrong"})])
    monkeypatch.setattr(gateway_admin, "locate", lambda env: None)
    monkeypatch.setattr(gateway_admin, "run", lambda gateway, ask: next(replies))
    monkeypatch.setattr(gateway_admin, "load_node_config", lambda path: None)
    monkeypatch.setattr(gateway_admin, "open_local",
                        lambda node, readonly=False: (Store(staging.db_path).open(), staging))
    env = {"SSH_CONNECTION": "192.168.1.50 50000 192.168.1.10 22"}
    for ask in ({"command": "nodes_on", "code": "123456"},
                {"command": "away_on", "code": "123456"}, {"command": "away_off"},
                {"command": "always_on", "code": "123456"}, {"command": "away_on", "code": "000000"}):
        gateway_admin.answer(json.dumps(ask), None, env)
    with store.read() as conn:
        away = [r for r in setting_changes.recent(conn) if r["setting"] == "away"]
        assert [r["new"] for r in setting_changes.recent(conn) if r["setting"] == "far_nodes"] == [
            "on"]
        assert not any(setting_changes.undoable(conn, r) for r in away)
    assert [r["new"] for r in reversed(away)] == ["2000000000", "off", "always"], \
        "a refused code changes nothing"
    assert all(r["how"] == "away" and "192.168.1.50" in r["by"] for r in away)


def test_a_store_that_does_not_open_never_hides_the_gateways_answer(monkeypatch):
    import sqlite3

    monkeypatch.setattr(gateway_admin, "locate", lambda env: None)
    monkeypatch.setattr(gateway_admin, "run", lambda gateway, ask: (0, {"ok": True, "until": 1}))
    monkeypatch.setattr(gateway_admin, "load_node_config", lambda path: None)

    def locked(node, readonly=False):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(gateway_admin, "open_local", locked)
    assert gateway_admin.answer('{"command": "away_on", "code": "1"}', None, {}) == \
        (0, {"ok": True, "until": 1})


def test_the_projects_to_pick_from_are_newest_first_with_where_they_came_from(store, staging,
                                                                             monkeypatch):
    from .helpers import submit

    for at, (project, client) in enumerate([("example-app", "alice-laptop"),
                                            ("shop", "alice-desktop"),
                                            ("example-app", "build-2")]):
        submit(store, staging, now=1000.0 + at, project=project, client=client)
    monkeypatch.setattr(gateway_admin, "load_node_config", lambda path: None)
    monkeypatch.setattr(gateway_admin, "open_local",
                        lambda node, readonly=False: (Store(staging.db_path).open(), staging))
    rows = gateway_admin.node_projects(None)
    assert [(r["project"], r["from"]) for r in rows] == [("example-app", "build-2"),
                                                          ("shop", "alice-desktop")]
    assert all(isinstance(r["last_ran"], int) for r in rows)
    ask = gateway_admin.prepare(json.dumps({"command": "projects", "name": "alice-laptop"}),
                                None, {})
    assert ask["command"] == "projects" and "projects" not in ask
