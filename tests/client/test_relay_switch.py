"""A start for a time that fails, taken back while other machines may switch the same relay
(client/relay_switch.py): in one step on the VPS, where the relay knows how. An older one, and the page:
tests/dashboard/away/test_relay.py."""

import json

import pytest

from mulebox.client import relay_switch
from mulebox.common import ssh
from mulebox.common.errors import MuleboxError


class Vps:
    """A VPS whose relay knows `back` (crates/mulebox-relay/src/until.rs), with what another machine does just
    before one of this machine's words, and a status file that may be stuck."""

    def __init__(self, on, end=None, nodes=False, stuck=False):
        self.on, self.end, self.nodes, self.said, self.between, self.no_start = on, end, nodes, [], {}, False
        self.stuck = json.dumps({"until": end, "nodes": False}) if stuck else None

    def __call__(self, target, argv, stdin=None, **_):
        line, word = " ".join(argv), (stdin or b"").decode().strip()
        for part, other in list(self.between.items()):
            if part in (word or line):
                del self.between[part]
                other(self)
        told = {}
        if word.startswith("back "):
            self.said.append(word)
            _, asked, before = word.split(" ", 2)
            told = {"back": self.end == int(asked), "nodes": self.nodes}
            if told["back"]:
                self.end = {"off": 0, "no end": None}.get(before) if not before.isdigit() else int(before)
        elif word:
            told = {"until": int(word), "was": self.end, "nodes": self.nodes, "can": ["back"]}
            self.end = int(word)
        elif " start " in line:
            if self.no_start:
                raise ssh.SSHUnavailable("no route to vps-1")
            self.on = True
        assert " stop " not in line, "the relay stops itself, under its lock"
        self.on = self.on and (self.nodes or self.end != 0)
        if "is-active" in line:
            status = self.stuck or json.dumps({"until": None if self.nodes else self.end, "nodes": self.nodes})
            return ssh.RemoteResult(0, f"active\n{status if 'cat' in line else ''}".encode() if self.on else b"inactive\n", b"")
        return ssh.RemoteResult(0, json.dumps(told).encode() if word else b"", b"")


ASKED = 2_000_000_000


def other_switch(vps):
    vps.on, vps.end = True, None


def nodes_let_in(vps):
    vps.on = vps.nodes = True


@pytest.mark.parametrize("on, end, stuck, more, words, after", [
    (True, None, True, {}, "it runs as before", (True, None)),
    (True, 1_900_000_000, True, {}, "it runs as before", (True, 1_900_000_000)),
    # another machine's switch just before the undoing
    (False, None, True, {"between": {"back": other_switch}}, "somebody else switched it just now", (True, None)),
    # its status was old already: what the relay had is what goes back, not what the status said
    (True, None, True, {"between": {str(ASKED): lambda vps: setattr(vps, "end", 1_950_000_000)}},
     "it runs as before", (True, 1_950_000_000)),
    (False, None, False, {}, "no route to vps-1.*it is off again", (False, 0)),
    # nodes were let in meanwhile: they need it, and an undoing does not stop it
    (False, None, False, {"between": {" start ": nodes_let_in}}, "it runs on, as nodes", (True, 0)),
])
def test_a_relay_that_knows_the_word_undoes_in_one_step(monkeypatch, on, end, stuck, more, words, after):
    monkeypatch.setattr(relay_switch, "END_WAIT_S", 0)
    vps = Vps(on, end, stuck=stuck)
    vps.__dict__.update(more, no_start=True)
    with pytest.raises(MuleboxError, match=words):
        relay_switch.start("vps-1", ASKED, vps, must_end=True)
    assert (vps.on, vps.end) == after and len(vps.said) == 1


@pytest.mark.parametrize("on, end", [(False, None), (True, None), (True, 1_900_000_000)])
def test_the_relays_answer_confirms_its_end_also_with_a_stuck_status_file(on, end):
    """So two machines at once are never both refused, the later one putting back what the first had asked for."""
    vps = Vps(on, end, stuck=True)
    assert relay_switch.start("vps-1", ASKED, vps, must_end=True) is False
    assert relay_switch.start("vps-1", ASKED + 60, vps, must_end=True) is False
    assert (vps.on, vps.end, vps.said) == (True, ASKED + 60, [])


def test_a_relay_that_nodes_need_is_not_started_for_a_time(monkeypatch):
    vps = Vps(False, 1_800_000_000, nodes=True)
    with pytest.raises(MuleboxError, match="nodes in other places keep the relay on"):
        relay_switch.start("vps-1", ASKED, vps, must_end=True)
    assert not vps.on and vps.end == 1_800_000_000
