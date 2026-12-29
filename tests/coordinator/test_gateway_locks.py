"""The gateway's locks as one (coordinator/gateway_locks.py)."""

import json

import pytest

from mulebox.coordinator import bar, gateway_admin, gateway_locks
from mulebox.coordinator.principal import DEVICE_ROLE, OWNER, Principal


def relay(until, *users):
    return {"away": True, "until": until, "users": [{"name": name, "role": "device"} for name in users]}


TWO = {"ok": True, "away": True, "until": 100, "relays": [relay(100, "alice-mac"), relay(900, "bob-pc")]}


@pytest.mark.parametrize("device, said", [
    (None, (True, 900)), ("alice-mac", (True, 100)), ("bob-pc", (True, 900)), ("carol-pc", (False, None))])
def test_a_machine_away_is_let_in_by_the_relays_it_uses_alone(device, said):
    assert gateway_locks.open_until(TWO, device) == said


def test_a_gateway_that_knows_one_relay_has_that_one_for_everybody():
    assert gateway_locks.open_until({"away": True, "until": 100}, "alice-mac") == (True, 100)


def test_the_bar_of_a_device_ends_with_its_own_relays(monkeypatch):
    monkeypatch.setattr(gateway_admin, "installed", lambda env: True)
    monkeypatch.setattr(gateway_admin, "answer", lambda line, *a, **k: (0, dict(TWO, asked=json.loads(line))))
    assert bar.away_until(OWNER) == {"away_open": True, "away_until": 900}
    assert bar.away_until(Principal(DEVICE_ROLE, "alice-mac")) == {"away_open": True, "away_until": 100}
    monkeypatch.setattr(gateway_admin, "answer", lambda *a, **k: (0, {"ok": True, "away": True, "always": True, "until": None}))
    assert bar.away_until(OWNER) == {"away_open": True, "away_until": None}
