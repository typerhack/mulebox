"""The decoy on a relay's VPS as the dashboard has it (remote_decoy.py, remote_relays.py)."""

import pytest

from mulebox.dashboard import machines, remote_route
from mulebox.dashboard.data import DashboardData

from .conftest import NOW
from .test_controls import ask as post
from .test_remote_api import HOME_TOKEN, gateway  # noqa: F401  (the fixture)
from .test_remote_relays import TRAVEL, relay, status

HASH = "ab" * 32
USED = {"count": 3, "through": 7, "generation": "0f" * 8, "first": NOW - 600, "last": NOW - 60, "from": "192.0.2.44"}


def with_decoys(*used):
    rows = [relay("first"), relay(TRAVEL)]
    for row, uses in zip(rows, used):
        row["decoy"] = {"listed": True, "used": uses, "hash": "never shown"}
    return status(*rows)


def test_every_page_hears_of_a_use_and_of_which_relay(gateway, store, staging):  # noqa: F811
    replies, clock = gateway[0], [NOW]
    replies["away_status"] = with_decoys(None, USED)
    cache = remote_route.RouteCache(clock=lambda: clock[0])
    data = DashboardData(store, staging, route=cache)
    panel = data.machines(NOW)
    assert panel["decoys_used"] == [{"relay": TRAVEL, "name": TRAVEL[:4], "host": f"{TRAVEL[:4]}.example.com", **USED}]
    assert "never shown" not in str(panel)
    before = machines.fingerprint(panel)
    replies["away_status"] = {"ok": False, "error": "remote.store"}
    clock[0] += 11
    assert data.machines(NOW)["decoys_used"], "an alarm is not taken back by a gateway that fails"
    replies["away_status"] = with_decoys(None, {**USED, "count": 4, "through": 8})
    clock[0] += 11
    assert machines.fingerprint(data.machines(NOW)) != before, "open pages are told"
    before = machines.fingerprint(data.machines(NOW))
    replies["away_status"] = with_decoys(None, {**USED, "count": 4, "through": 8, "generation": "1e" * 8})
    clock[0] += 11
    assert machines.fingerprint(data.machines(NOW)) != before, "another decoy, used as often"
    replies["away_status"] = with_decoys(None, None)
    data.access_changed()  # as Seen does
    assert data.machines(NOW)["decoys_used"] == []


def test_a_gateway_or_relay_without_one_says_nothing(gateway, call, store, staging):  # noqa: F811
    async def go(client):
        return (await (await client.get("/api/remote")).json())["relays"]
    gateway[0]["away_status"] = status(relay("first"), relay(TRAVEL))  # an older gateway
    assert all("decoy" not in row for row in call(go))
    panel = DashboardData(store, staging, route=remote_route.RouteCache(clock=lambda: NOW)).machines(NOW)
    assert panel["decoys_used"] == []
    gateway[0]["away_status"] = with_decoys(USED)
    gateway[0]["away_status"]["relays"][1]["decoy"] = None
    assert [row["decoy"] for row in call(go)] == [{"listed": True}, None]


def test_the_row_has_every_use_and_an_alarm_that_went_is_told(gateway, call, store, staging):  # noqa: F811
    async def go(client):
        return (await (await client.get("/api/remote")).json())["relays"]
    away = gateway[0]["away_status"] = with_decoys(None, None)
    kept = {"listed": True, "refused": False, "total": 12, "last": NOW - 60}
    away["relays"][0]["decoy"] = {**kept, "used": None, "hash": "never shown"}  # all of them marked seen
    away["relays"][1]["decoy"] = {"lost": True}
    assert [row["decoy"] for row in call(go)] == [kept, {"lost": True}]

    clock = [NOW]
    data = DashboardData(store, staging, route=remote_route.RouteCache(clock=lambda: clock[0]))
    lost = {"relay": TRAVEL, "name": TRAVEL[:4], "host": f"{TRAVEL[:4]}.example.com", "why": "lost"}
    panel = data.machines(NOW)
    assert (panel["decoys_used"], panel["decoys_off"]) == ([], [lost])
    away["relays"][0]["decoy"]["refused"] = True
    for connected in (True, False):
        away["relays"][0]["service"]["connected"] = connected
        clock[0] += 11
        found = data.machines(NOW)
        assert [n["why"] for n in found["decoys_off"]] == (["refused", "lost"] if connected else ["lost"])
        assert (machines.fingerprint(found) != machines.fingerprint(panel)) is connected


def test_the_hash_and_seen_go_to_the_gateway(gateway, lan):  # noqa: F811
    replies, asked = gateway
    replies["relay_decoy"] = replies["decoy_seen"] = {"ok": True}
    for path, body in (("decoy", {"relay": "first", "hash": f" {HASH}\n"}),
                       ("decoy", {"relay": TRAVEL, "hash": HASH, "code": "123456"}),
                       ("decoy-seen", {"relay": TRAVEL, "through": 7, "generation": USED["generation"]}),
                       ("decoy-seen", {"relay": TRAVEL, "through": 7})):  # an older page, which the gateway refuses
        assert post(lan, f"/api/remote/{path}", body)[0] == 200
    assert asked == [("relay_decoy", {"decoy": HASH, "relay": "first"}),
                     ("relay_decoy", {"decoy": HASH, "relay": TRAVEL, "code": "123456"}),
                     ("decoy_seen", {"through": 7, "generation": USED["generation"], "relay": TRAVEL}),
                     ("decoy_seen", {"through": 7, "relay": TRAVEL})]


@pytest.mark.parametrize("path, body", [
    ("decoy", {"relay": "first", "hash": HOME_TOKEN}), ("decoy", {"relay": "first", "hash": f"mbd1_{HASH}"}),
    ("decoy", {"relay": "first"}), ("decoy", {"hash": HASH}), ("decoy", {"relay": "first", "hash": HASH, "code": 1}),
    ("decoy-seen", {"relay": "first"}), ("decoy-seen", {"relay": "first", "through": True}),
    ("decoy-seen", {"relay": "first", "through": 1, "generation": "a b"}),
    ("decoy-seen", {"relay": "../x", "through": 1}), ("decoy-seen", {"through": 1})])
def test_a_token_in_its_place_goes_nowhere(gateway, lan, caplog, path, body):  # noqa: F811
    caplog.set_level("DEBUG")
    code, said, _ = post(lan, f"/api/remote/{path}", body)
    assert code == 400 and gateway[1] == []
    assert HASH not in said + caplog.text and HOME_TOKEN not in said + caplog.text
