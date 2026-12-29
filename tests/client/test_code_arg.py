"""Every `--code` takes `-` for stdin (client/code_arg.py): seen 2026-12-21, when `away on
--code -` sent `-` itself as the code and spent one of the five tries."""

import argparse
import io

import pytest

from mulebox.client import away_commands, code_arg
from mulebox.client.guard import UsageError


def test_a_dash_reads_the_first_line_of_stdin(monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(" 123456 \nmore\n"))
    assert code_arg.read("-") == "123456"
    assert code_arg.read(" 654321 ") == "654321"
    assert code_arg.read(None) is None and code_arg.read("") is None


def test_a_dash_with_nothing_on_stdin_is_refused_here(monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    with pytest.raises(UsageError, match="no code on stdin"):
        code_arg.read("-")


def test_away_on_sends_the_code_from_stdin(monkeypatch, tmp_path):
    seen = {}
    monkeypatch.setattr(away_commands.away.remote_state, "folder", lambda: tmp_path)
    monkeypatch.setattr("sys.stdin", io.StringIO("123456\n"))
    monkeypatch.setattr(away_commands.away, "turn_on",
                        lambda config, target, seconds, code, *rest, **more: seen.update(code=code)
                        or {"until": 0, "relay": "on"})
    monkeypatch.setattr(away_commands, "load_client_config", lambda: None)
    parser = argparse.ArgumentParser()
    away_commands.register(parser.add_subparsers())
    args = parser.parse_args(["away", "on", "--for", "1h", "--code", "-", "--vps", "vps-1"])
    try:
        args.func(args)
    except Exception:  # noqa: BLE001 - what it says after is not this test's
        pass
    assert seen["code"] == "123456"
    assert (tmp_path / away_commands.away.FILE).is_file()  # kept there, never in the real one
