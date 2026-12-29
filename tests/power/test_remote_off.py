"""`mulebox off <node>` from a dev machine: the same command there, over the owner's ssh."""

import io
import json
import shlex

import pytest

from mulebox.common.errors import MuleboxError
from mulebox.power import remote

BY = {"by": {"person": "alice"}, "why": "it's \"late\"; $(x)"}


class Ssh:
    def __init__(self, out=b"", err=b"", code=0, ctrl_c=False) -> None:
        self.lines, self.stderr, self.code, self.ctrl_c = out.splitlines(True), io.BytesIO(err), code, ctrl_c
        self.stdin, self.stdout, self.options = io.BytesIO(), self, {}
        self.pid, self.returncode = 1, None

    def __call__(self, command, **options):
        self.command, self.options = command, options
        return self

    def readline(self):
        if self.ctrl_c:
            self.ctrl_c = False
            raise KeyboardInterrupt
        return self.lines.pop(0) if self.lines else b""

    def close(self):
        pass

    def wait(self, timeout=None):
        self.returncode = self.code
        return self.code

    def poll(self):
        return self.returncode

    def kill(self):
        pass


def run(ssh, *words):
    out, err = [], []
    return remote.run("build-1", list(words or ("off",)), BY, out.append, err.append, popen=ssh), out, err


def test_it_is_typed_there_with_who_asked_and_its_lines_come_back():
    ssh = Ssh(b"mulebox: build-1 takes no new job\nmulebox: stopped worker\n")
    code, out, err = run(ssh, "off", "--now")
    assert (code, err) == (0, []) and out[1] == "mulebox: stopped worker"
    far = shlex.split(ssh.command[-1])
    assert far[:3] == [".mulebox/bin/mulebox", "off", "--now"] and json.loads(far[-1]) == BY


def test_ctrl_c_closes_its_stdin_and_waits_for_the_far_side_to_undo():
    ssh = Ssh(b"mulebox: mulebox stays on\n", code=130, ctrl_c=True)
    code, out, _ = run(ssh)
    assert code == 130 and ssh.stdin.closed and out == ["mulebox: mulebox stays on"]
    assert ssh.options["start_new_session"]  # else Ctrl-C would kill the ssh itself


@pytest.mark.parametrize(("err", "code", "says"), [
    (b"ssh: connect to host build-1 port 22: Operation timed out", 255, "cannot connect"),
    (b"mulebox: there is no command 'off'", 2, "too old")])
def test_a_node_out_of_reach_or_too_old_says_so(err, code, says):
    with pytest.raises(MuleboxError, match=says):
        run(Ssh(err=err, code=code))


def test_a_name_that_is_this_machine_is_turned_off_here(home, typed, monkeypatch):
    monkeypatch.setattr(remote, "run", lambda *a, **k: pytest.fail("went over ssh"))
    home.node()
    assert typed("off", "build-1")[0] == 0 and home.on() == set()
    assert typed("on", "alice-mac")[0] == 0 and home.mark is None


def test_another_name_goes_there_and_touches_nothing_here(home, typed, monkeypatch):
    asked = []
    monkeypatch.setattr(remote, "run", lambda node, words, said, *a: asked.append((node, words, said)) or 0)
    home.dev()
    assert typed("off", "build-2", "--now", "--reason", "late")[0] == 0 and typed("on", "build-2")[0] == 0
    assert [a[:2] for a in asked] == [("build-2", ["off", "--now"]), ("build-2", ["on"])]
    assert asked[0][2]["why"] == "late" and asked[0][2]["by"]["person"] == "alice" and home.mark is None


def test_what_the_dev_machine_said_is_cleaned_there(home, typed, monkeypatch):
    from mulebox.power import commands

    monkeypatch.setattr(commands, "_follow_the_line", lambda: None)
    home.node()
    assert typed("off", "--told", json.dumps({"by": {"person": "bob\x1b[31m", "x": 1}, "why": 7}))[0] == 0
    assert "\x1b" not in json.dumps(home.mark, ensure_ascii=False) and "x" not in home.mark["by"]
    assert typed("off", "--told", "not json")[0] == 0
