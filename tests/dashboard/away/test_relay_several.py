"""Several relays on the dev machine's own page (M36.4): each switched on the VPS that a terminal named for it,
by its id and never by a host."""

import json

import pytest

from mulebox.client import relays, remote_state
from mulebox.common import relay_files, ssh

from .test_relay import HOME, act, look, page, world  # noqa: F401  (the fixtures)

TRAVEL, OTHER = "00112233445566ff", "ff66554433221100"


@pytest.fixture
def two(world, monkeypatch):  # noqa: F811
    world.up, world.did, ends = {"vps-2"}, [], {}

    def run_remote(target, argv, stdin=None, **_):
        line = " ".join(argv)
        world.did.append((target, line, stdin))
        if " start " in line:
            world.up.add(target)
        if " stop " in line:
            world.up.discard(target)
        if line.endswith("until"):
            ends[target] = int(stdin) if stdin.strip().isdigit() else None
        said = b"active\n" + json.dumps({"until": ends.get(target), "nodes": False}).encode()
        said = said if target in world.up else b"inactive\n"
        return ssh.RemoteResult(0, said if "is-active" in line else b"", b"")

    monkeypatch.setattr(ssh, "run_remote", run_remote)
    relay_files.keep(remote_state.folder(), [
        {"id": "first", "name": "home", "url": "wss://m.example.com", "token": "a"},
        {"id": TRAVEL, "name": "travel", "url": "wss://t.example.com", "token": "b"}])
    relays.vps("vps-1")
    relays.vps("vps-2", TRAVEL)
    return world


def test_away_each_has_a_row_and_is_off_only_when_all_it_uses_are(page, two):  # noqa: F811
    async def scene(client):
        said = await look(client)
        assert [(r["id"], r["name"], r["use"], r["vps"], r["relay"]["state"]) for r in said["relays"]] == [
            ("first", "home", "own", True, "off"), (TRAVEL, "travel", "backup", True, "on")]
        assert said["relay"]["state"] == "on"  # the backup runs, so a silent node is not the relay's doing
        assert "vps-" not in json.dumps(said) and "example.com" not in json.dumps(said)
        assert (await act(client, {"act": "off", "relay": TRAVEL})).status == 200
        assert (await look(client))["relay"]["state"] == "off"
        assert (await act(client, {"act": "on", "seconds": 600, "relay": TRAVEL})).status == 200
    page(scene)
    assert two.up == {"vps-2"} and not any(" start " in line for where, line, _ in two.did if where == "vps-1")


@pytest.mark.parametrize("relay", ["vps-2", "t.example.com", "", None, 5, "../first", TRAVEL.upper()])
def test_a_relay_is_named_by_its_id_and_nothing_else(page, two, relay):  # noqa: F811
    async def scene(client):
        assert (await act(client, {"act": "off", "relay": relay})).status == 400
    page(scene)
    assert two.did == []


def test_an_id_with_no_vps_named_here_reaches_no_ssh(page, two):  # noqa: F811
    async def scene(client):
        reply = await act(client, {"act": "off", "relay": OTHER})
        assert reply.status == 409 and (await reply.json())["error"] == "remote.vps_unknown"
    page(scene)
    assert two.did == []


def test_at_home_a_code_opens_the_lock_of_that_relay_alone(page, two):  # noqa: F811
    rows = [{"id": i, "name": n, "away": False, "always": False, "until": None, "service": {},
             "host": f"{n}.example.com", "url": f"wss://{n}.example.com"} for i, n in (
        ("first", "home"), (TRAVEL, "travel"), (OTHER, "work"))]
    two.gateway = {"away_status": {"ok": True, "features": ["always-v1", "relays-v1"], "relays": rows, "away": False},
                   "away_on": {"ok": True, "until": 2_000_000_000, "relay_id": TRAVEL}}

    async def scene(client):
        said = await look(client)
        assert [(r["name"], r["use"], r["vps"], r["lock"]["on"]) for r in said["relays"]] == [
            ("home", "own", True, False), ("travel", "backup", True, False), ("work", None, False, False)]
        assert (said["relays"][1]["host"], said["relays"][1]["url"]) == ("travel.example.com", "wss://travel.example.com")
        # What the page showed is what the gateway holds the code to, not what the node says by then.
        assert (await act(client, {"act": "on", "seconds": 600, "code": "123456", "relay": TRAVEL,
                                   "url": "wss://shown.example.com"})).status == 200
        assert (await act(client, {"act": "off", "lock": True, "relay": TRAVEL})).status == 200
    page(scene, way=HOME)
    opened = [a for a in two.asked if a["command"] in ("away_on", "away_off")]
    assert opened == [{"command": "away_on", "relay": TRAVEL, "url": "wss://shown.example.com", "seconds": 600,
                       "code": "123456"},
                      {"command": "away_off", "relay": TRAVEL}]
