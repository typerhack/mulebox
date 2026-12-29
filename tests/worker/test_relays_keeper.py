"""A node in another place keeps up with its relays (worker/relays_keeper.py)."""

import json

from mulebox.common import relay_files
from mulebox.common.protocol import Message, MessageType
from mulebox.worker.relays_keeper import LOOK_S, RelaysKeeper


class Link:
    def __init__(self, creds, *told):
        self.creds, self.told, self.asked = creds, list(told), []

    def call(self, msg):
        self.asked.append(msg.body["have"])
        told = self.told.pop(0)
        if told is None:
            return Message(MessageType.ERROR, "r", {"code": "bad_request", "message": "no"})
        return Message(MessageType.RELAYS_OK, "r", {"features": [], "relays": told})


def step(keeper, now):
    keeper.tick(now)
    if keeper._task is not None:
        assert keeper._task.wait(5)


def test_it_asks_once_a_day_takes_a_backup_and_never_drops_its_last_relay(tmp_path):
    (tmp_path / "relay.json").write_text(json.dumps({"url": "wss://m.example.com", "token": "a"}))
    own = {"id": "first", "name": "home", "url": "wss://m.example.com", "hash": relay_files._hash("a")}
    other = {"id": "0" * 16, "name": "travel", "url": "wss://t.example.com", "token": "b"}
    link, clock = Link(tmp_path, None, [own, other], []), [1000.0]
    keeper = RelaysKeeper(link, wall=lambda: clock[0])
    step(keeper, 0)  # an older gateway: again in an hour
    step(keeper, LOOK_S)
    assert len(link.asked) == 1
    clock[0] += relay_files.RETRY_S
    step(keeper, 2 * LOOK_S)
    assert [r["token"] for r in relay_files.held(tmp_path)] == ["a", "b"]
    clock[0] += relay_files.EVERY_S
    step(keeper, 3 * LOOK_S)
    assert len(link.asked) == 3 and len(relay_files.held(tmp_path)) == 2
