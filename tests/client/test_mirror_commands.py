"""client/mirror_commands.py: `mulebox mirrors` as requests (M16.17)."""

import argparse

import pytest

from mulebox.client import mirror_commands
from mulebox.client.mirror_commands import MirrorsUsage


def args(action, *sources, at=None, project=None):
    return argparse.Namespace(action=action, sources=list(sources), at=at, project=project,
                              json=False)


def test_each_action_is_one_request(monkeypatch):
    monkeypatch.setattr(mirror_commands.actor, "who", lambda: {"agent": "Claude Code"})
    assert mirror_commands.body_for(args("list"), None) == {"action": "read"}
    assert mirror_commands.body_for(args("add", "m.example.com", at=1), "example-app") == {
        "action": "add", "source": "m.example.com", "at": 1, "project": "example-app",
        "by": {"agent": "Claude Code"}}
    assert mirror_commands.body_for(args("move", "docker.io", "2"), None)["at"] == 2
    assert mirror_commands.body_for(args("set", "docker.io", "m.example.com"), None)[
        "sources"] == ["docker.io", "m.example.com"]


@pytest.mark.parametrize("given", [args("add"), args("move", "docker.io"),
                                   args("move", "docker.io", "first"), args("set"),
                                   args("clear", "x")])
def test_sources_that_do_not_fit_the_action_are_a_usage_error(given):
    with pytest.raises(MirrorsUsage):
        mirror_commands.body_for(given, None)
