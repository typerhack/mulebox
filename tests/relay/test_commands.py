"""`mulebox relay home`, `status`, `on` and `off`, and the CLI's answers."""

import json

import pytest

from mulebox.cli import main
from mulebox.relay import homes, paths, state
from mulebox.relay.errors import RelayError
from mulebox.relay.system import Done


def installed(vps, **record):
    here = vps.layout.at(paths.INSTALLED)
    here.parent.mkdir(parents=True, exist_ok=True)
    here.write_text(json.dumps({"name": "m.example.com", "cdn": "none", "port": 8478,
                                "version": "1.0.0", **record}))
    vps.layout.at(paths.BINARY).parent.mkdir(parents=True, exist_ok=True)
    vps.layout.at(paths.BINARY).write_text("")


def test_a_home_is_added_by_the_relays_own_program_as_its_user(vps):
    installed(vps)
    vps.answers[f"{paths.BINARY} --state"] = Done(0, "mbh1_" + "a" * 64 + "\n")
    assert homes.add(vps, "home-a") == "mbh1_" + "a" * 64
    assert vps.ran[-1] == (paths.BINARY, "--state", paths.STATE, "home", "add", "home-a",
                           f"as:{paths.USER}")


def test_the_relays_refusal_comes_back_with_its_code(vps):
    installed(vps)
    vps.answers[f"{paths.BINARY} --state"] = Done(
        1, err="mulebox-relay: the home home-a exists; --replace gives it a new token "
               "[relay.home]\n")
    with pytest.raises(RelayError) as caught:
        homes.add(vps, "home-a")
    assert caught.value.error_code == "relay.home"
    assert str(caught.value).startswith("the home home-a exists")


def test_homes_need_an_installed_relay_and_root(vps):
    with pytest.raises(RelayError) as caught:
        homes.listing(vps)
    assert caught.value.error_code == "relay.not_installed"
    vps.root_user = False
    with pytest.raises(RelayError) as caught:
        homes.listing(vps)
    assert caught.value.error_code == "relay.not_root"


def test_status_reads_the_record_the_service_and_the_status_file(vps):
    assert state.status(vps) == {"installed": False, "on": False}
    installed(vps)
    vps.answers["systemctl is-active"] = Done(3, "inactive\n")
    assert state.status(vps)["on"] is False
    vps.answers["systemctl is-active"] = Done(0, "active\n")
    status = vps.layout.at(paths.STATUS)
    status.parent.mkdir(parents=True)
    status.write_text(json.dumps({"relay": "1.0.0", "connections": 3, "refused": 9,
                                  "homes_online": [{"name": "home-a"}]}))
    found = state.status(vps)
    assert found["on"] and found["homes_online"] == ["home-a"] and found["connections"] == 3


def test_on_and_off_by_hand_and_off_is_off_at_boot_too(vps):
    installed(vps)
    state.switch(vps, True)
    state.switch(vps, False)
    assert vps.commands("systemctl") == [("systemctl", "start", paths.SERVICE),
                                         ("systemctl", "disable", paths.SERVICE),
                                         ("systemctl", "stop", paths.SERVICE)]


def test_on_for_a_time_sets_the_end_as_the_relays_user_before_it_starts(vps, monkeypatch):
    installed(vps)
    vps.layout.at(paths.BINARY).write_bytes(b"relay")
    monkeypatch.setattr(state.time, "time", lambda: 1000.5)
    assert state.switch(vps, True, 3 * 3600) == 11800
    told = (paths.BINARY, "--state", paths.STATE, "until", f"as:{paths.USER}")
    assert vps.told == ["11800\n"]
    assert vps.ran.index(told) < vps.ran.index(("systemctl", "start", paths.SERVICE))


def test_a_time_that_cannot_hold_is_refused_and_starts_nothing(vps, capsys, monkeypatch):
    installed(vps)
    vps.layout.at(paths.BINARY).write_bytes(b"relay")
    vps.answers[f"{paths.BINARY} --state"] = Done(2, err="mulebox-relay: no [usage.invalid]")
    with pytest.raises(RelayError) as caught:
        state.switch(vps, True, 60)
    assert caught.value.error_code == "usage.invalid"
    mark = vps.layout.at(f"{paths.STATE}/{paths.NODES_FILE}")
    mark.parent.mkdir(parents=True, exist_ok=True)
    mark.write_text("on\n")
    with pytest.raises(RelayError) as caught:
        state.switch(vps, True, 60)
    assert caught.value.error_code == "relay.conflict"
    assert not vps.commands("systemctl")
    for wrong in ("8d", "0m", "soon"):
        assert main(["relay", "on", "--for", wrong]) == 2
        assert "[usage.invalid]" in capsys.readouterr().err


def test_the_cli_status_answers_where_nothing_is_installed(capsys, monkeypatch):
    monkeypatch.setattr(state, "status", lambda system: {"installed": False, "on": False})
    assert main(["relay", "status", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == {"installed": False, "on": False}


def test_the_cli_says_root_is_needed_with_its_code(capsys, monkeypatch):
    monkeypatch.setattr("os.geteuid", lambda: 1000)
    assert main(["relay", "off"]) == 2
    assert "[relay.not_root]" in capsys.readouterr().err


def test_plan_json_lists_the_steps_and_needs_no_root(vps, pem, capsys, monkeypatch):
    monkeypatch.setattr("mulebox.relay.commands.System", lambda: vps)
    monkeypatch.setattr("mulebox.relay.cloudflare.fetch", lambda url: "198.51.100.0/24\n")
    vps.root_user = False
    assert main(["relay", "plan", "--name", "m.example.com", "--cert", pem[0], "--key", pem[1],
                 "--binary", str(vps.layout.root / "built-relay"), "--json"]) == 0
    body = json.loads(capsys.readouterr().out)
    assert body["needs_root"] and not body["refusals"] and body["found"]["web"] == "nginx"
    assert vps.changing() == []


def test_a_refused_plan_exits_with_its_codes_exit(vps, capsys, monkeypatch):
    monkeypatch.setattr("mulebox.relay.commands.System", lambda: vps)
    monkeypatch.setattr("mulebox.relay.cloudflare.fetch", lambda url: "198.51.100.0/24\n")
    vps.active = set()
    assert main(["relay", "plan", "--name", "m.example.com"]) == 2
    assert "REFUSED [relay.web_server]" in capsys.readouterr().out


def test_print_gives_the_site_alone(vps, capsys, monkeypatch):
    monkeypatch.setattr("mulebox.relay.commands.System", lambda: vps)
    monkeypatch.setattr("mulebox.relay.cloudflare.fetch", lambda url: "198.51.100.0/24\n")
    assert main(["relay", "plan", "--name", "m.example.com", "--web-server", "caddy",
                 "--print"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("# mulebox relay for m.example.com") and "handle_errors" in out
