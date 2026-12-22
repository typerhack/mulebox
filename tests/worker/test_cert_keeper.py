"""A node in another place keeps its certificate (worker/cert_keeper.py)."""

import json
import os

import pytest

from mulebox.common import private_file
from mulebox.common.errors import MuleboxError
from mulebox.worker.cert_keeper import EVERY_S, RETRY_S, CertKeeper


class Link:
    def __init__(self, creds, *replies):
        self.creds, self.replies, self.asked = creds, list(replies), []

    def renew(self, held_until):
        self.asked.append(held_until)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.fixture
def creds(tmp_path):
    (tmp_path / "device.crt").write_text("old")
    (tmp_path / "pairing.json").write_text(json.dumps({"certificate_ends": 100, "node": "b"}))
    return tmp_path


def held(creds):
    return json.loads((creds / "pairing.json").read_text())


def step(keeper, now):
    keeper.tick(now)
    if keeper._task is not None:
        assert keeper._task.wait(5)


def test_it_asks_once_a_day_and_keeps_what_is_given(creds):
    link = Link(creds, {"certificate": None, "until": 100}, {"certificate": "new", "until": 900})
    keeper = CertKeeper(link)
    for now in (0, 1, EVERY_S - 1):
        step(keeper, now)
    assert link.asked == [100] and (creds / "device.crt").read_text() == "old"
    step(keeper, EVERY_S)
    assert (creds / "device.crt").read_text() == "new"
    assert held(creds) == {"certificate_ends": 900, "node": "b"}
    assert os.stat(creds / "device.crt").st_mode & 0o777 == 0o600


def test_a_failure_is_asked_again_in_an_hour(creds):
    link = Link(creds, MuleboxError("no line"), {"certificate": None, "until": 100})
    keeper = CertKeeper(link)
    step(keeper, 0)
    step(keeper, 10)
    assert len(link.asked) == 1
    step(keeper, 10 + RETRY_S)
    assert len(link.asked) == 2


def test_a_certificate_not_saved_leaves_the_old_date(creds, monkeypatch):
    def full(path, text):
        raise OSError("no space left")
    monkeypatch.setattr(private_file, "write", full)
    keeper = CertKeeper(Link(creds, {"certificate": "new", "until": 900}))
    with pytest.raises(OSError):
        keeper.check()
    assert held(creds)["certificate_ends"] == 100, "so it is asked for again"
