"""How long a browser stays signed in, and that a restart changes nothing about it."""

import json
import stat

import pytest

from mulebox.dashboard.sessions import DAY_S, FILE_NAME, MAX_SESSIONS, Sessions


class Clock:
    now = 1_000_000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def start(clock, tmp_path):
    """The dashboard's start, with the password's hash it finds."""
    return lambda password="hash-1": Sessions(clock, tmp_path, password)


def test_unused_for_seven_days_it_ends_and_asking_is_no_use(clock, start):
    sessions = start()
    token = sessions.create()
    assert not sessions.valid("other") and not sessions.valid(None)
    for _ in range(6):
        clock.now += DAY_S
        assert sessions.valid(token)  # the open page's own requests
    clock.now += DAY_S
    assert not sessions.valid(token) and sessions.count() == 0
    sessions.used(token)  # too late
    assert not sessions.valid(token)


def test_used_it_lasts_thirty_days_and_no_longer(clock, start):
    sessions = start()
    token = sessions.create()
    for _ in range(29):
        clock.now += DAY_S
        sessions.used(token)
        assert sessions.valid(token)
    clock.now += DAY_S
    sessions.used(token)
    assert not sessions.valid(token) and not start().valid(token)


def test_a_restart_keeps_it_with_its_last_use(clock, start):
    token = start().create()
    clock.now += 6 * DAY_S
    start().used(token)
    clock.now += 6 * DAY_S
    assert start().valid(token)
    clock.now += DAY_S
    assert not start().valid(token)


def test_a_use_is_written_at_most_hourly(clock, start, tmp_path):
    sessions = start()
    token = sessions.create()
    first = (tmp_path / FILE_NAME).stat().st_ino, (tmp_path / FILE_NAME).read_text()
    clock.now += 60
    sessions.used(token)
    assert ((tmp_path / FILE_NAME).stat().st_ino, (tmp_path / FILE_NAME).read_text()) == first
    clock.now += 3600
    sessions.used(token)
    assert (tmp_path / FILE_NAME).read_text() != first[1]


def test_what_ends_it_at_once_holds_after_a_restart(start):
    sessions = start()
    out, kept, other = sessions.create(), sessions.create(), sessions.create()
    sessions.end(out)
    assert not start().valid(out) and start().valid(other)
    assert sessions.end_others(kept) == 1
    assert not start().valid(other) and start().valid(kept)
    assert sessions.new_password("hash-2") == 1
    assert not sessions.valid(kept) and not start("hash-2").valid(kept) and not start().valid(kept)


def test_a_password_changed_while_the_dashboard_was_down_ends_them(start):
    token = start().create()
    assert not start("hash-2").valid(token)
    assert not start(None).valid(token)


def test_the_file_is_private_and_holds_no_token(start, tmp_path):
    token = start().create()
    path = tmp_path / FILE_NAME
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert token not in path.read_text() and "hash-1" not in path.read_text()


@pytest.mark.parametrize("text", ["", "{", "[]", "null", '{"password": 1}', "\udcff"])
def test_a_broken_file_is_no_sign_ins(start, tmp_path, text):
    token = start().create()
    (tmp_path / FILE_NAME).write_bytes(text.encode("utf-8", "surrogateescape"))
    sessions = start()
    assert not sessions.valid(token) and sessions.count() == 0
    fresh = sessions.create()
    assert start().valid(fresh)


def test_a_sign_in_dated_ahead_of_the_clock_does_not_count(clock, start, tmp_path):
    token = start().create()
    said = json.loads((tmp_path / FILE_NAME).read_text())
    said["signed_in"][0][1:] = [clock.now + 400 * DAY_S] * 2
    (tmp_path / FILE_NAME).write_text(json.dumps(said))
    assert not start().valid(token)


def test_an_ending_that_cannot_be_written_does_not_come_back(start, monkeypatch):
    sessions = start()
    token = sessions.create()

    def full(path, text):
        raise OSError("no space left")
    monkeypatch.setattr("mulebox.dashboard.sessions.write_private", full)
    sessions.end(token)
    assert not sessions.valid(token) and not start().valid(token)


def test_they_stay_bounded_the_oldest_going_first(start):
    sessions = start()
    tokens = [sessions.create() for _ in range(MAX_SESSIONS + 1)]
    assert not sessions.valid(tokens[0]) and sessions.valid(tokens[-1])
