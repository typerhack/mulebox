"""The relays a paired machine keeps (common/relay_files.py): what mulebox-link reads must stay good
whatever the gateway says, and wherever a write stops."""

import json
import os

import pytest

from mulebox.common import private_file, relay_files as rf

HOME = {"id": "first", "name": "home", "url": "wss://m.example.com"}
TRAVEL = {"id": "00112233445566ff", "name": "travel", "url": "wss://t.example.com"}


def read(folder, name):
    return json.loads((folder / name).read_text())


@pytest.fixture
def kept(tmp_path):
    (tmp_path / "relay.json").write_text(json.dumps({"url": HOME["url"], "token": "old"}))
    return tmp_path


def two(folder):
    """The backup is new here, so the gateway hands over its token alone."""
    return rf.keep(folder, [{**HOME, "hash": rf.hashes(folder)[0]}, {**TRAVEL, "token": "t2"}])


def test_one_relay_leaves_nothing_but_the_file_it_had(kept):
    assert rf.keep(kept, [{**HOME, "hash": rf.hashes(kept)[0]}]) is False
    assert read(kept, "relay.json")["token"] == "old" and not (kept / "relays.json").exists()


def test_a_backup_comes_with_its_own_token_and_goes_again(kept):
    assert two(kept) is True
    assert [(r["id"], r["token"]) for r in read(kept, "relays.json")["relays"]] == [
        ("first", "old"), (TRAVEL["id"], "t2")]
    assert read(kept, "relay.json")["token"] == "old"  # an older mulebox-link goes on with it
    assert os.stat(kept / "relays.json").st_mode & 0o777 == 0o600
    (kept / "relay-used.json").write_text(json.dumps({"id": TRAVEL["id"], "backup": True, "at": 5}))
    assert rf.used(kept)["backup"] is True
    # The backup alone, now its own: the token that is held here is not handed over again.
    assert rf.keep(kept, [{**TRAVEL, "hash": rf._hash("t2")}]) is True
    assert read(kept, "relay.json")["token"] == "t2"
    assert not (kept / "relays.json").exists() and rf.used(kept) is None
    assert rf.keep(kept, []) is True and not (kept / "relay.json").exists() and rf.held(kept) == []


def test_a_write_that_stops_between_the_two_files_leaves_a_relay_that_works(kept, monkeypatch):
    two(kept)
    real, wrote = private_file.write, []

    def stops(path, text):
        if path.name == "relay.json":
            raise OSError("the power went")
        wrote.append(path.name)
        real(path, text)

    monkeypatch.setattr(private_file, "write", stops)
    with pytest.raises(OSError):
        rf.keep(kept, [{**TRAVEL, "token": "t3"}, {**HOME, "hash": rf._hash("old")}])
    assert wrote == ["relays.json"]
    assert [r["token"] for r in rf.held(kept)] == ["old"]  # relays.json is not believed: they disagree
    assert rf._hash("t3") in rf.hashes(kept)  # and the new token is still said to be held


@pytest.mark.parametrize("told", [
    None, {}, "x", [1], [{**HOME}], [{**HOME, "hash": "0" * 64}], [{**HOME, "id": "../x", "token": "t"}],
    [{"id": "first", "token": "t"}], [{**HOME, "token": "t"}] * 3])
def test_an_answer_that_is_none_changes_nothing(kept, told):
    before = {p.name: p.read_text() for p in kept.iterdir()}
    with pytest.raises(ValueError):
        rf.keep(kept, told)
    assert {p.name: p.read_text() for p in kept.iterdir()} == before


def test_when_it_is_asked_again(kept):
    assert rf.due(kept, 100)
    rf.asked(kept, 100)
    assert not rf.due(kept, 100 + rf.EVERY_S - 1) and rf.due(kept, 100 + rf.EVERY_S)
    assert rf.due(kept, 50)  # a clock that was set back
    two(kept)
    (kept / "relay-used.json").write_text(json.dumps({"id": TRAVEL["id"], "backup": True, "at": 200}))
    assert not rf.due(kept, 300) and rf.due(kept, 100 + rf.RETRY_S)
    rf.asked(kept, 5000)
    rf.doubt(kept, "relay.busy")
    assert not rf.due(kept, 5001)
    rf.doubt(kept, "relay.refused")
    assert rf.due(kept, 5001)
