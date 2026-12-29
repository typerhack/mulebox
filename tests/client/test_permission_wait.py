"""A job from away that the owner has yet to allow: the question told at once, the wait, the job sent by
itself (client/permission_wait.py, remote_ask.py; M36.5), against the coordinator's own code."""

import io
import json
from types import SimpleNamespace

import pytest

from mulebox import cli
from mulebox.client import json_end, permission_wait, remote, remote_ask, remote_pair
from mulebox.client.remote import CoordinatorError, request
from mulebox.common import compose
from mulebox.common.protocol import MessageType, encode
from mulebox.common.relay_call import RelayRefused
from mulebox.common.ssh import SSHUnavailable
from mulebox.coordinator import principal, rpc
from tests.coordinator.conftest import root_map, staging, store  # noqa: F401
from tests.coordinator.helpers import submit_body

COMPOSE = {compose.COMPOSE_FILES_KEY: "compose.yml"}
AWAY, HOME = SimpleNamespace(relay=True), SimpleNamespace(relay=False)


class Node:
    """The way to the node from away: the gateway's list check, then the coordinator. `steps` run one at
    each look of a command that waits."""

    def __init__(self, store, staging):  # noqa: F811
        self.store, self.staging = store, staging
        self.projects, self.composes, self.asks = {"example-app"}, set(), True
        self.route, self.now, self.steps, self.sent, self.drops = AWAY, 1000.0, [], [], 0
        self.home_after = None

    def tick(self, seconds):
        self.now += seconds
        if self.steps:
            self.steps.pop(0)()

    def dropped(self):
        self.drops += 1
        if self.drops == self.home_after:
            self.route = HOME

    def call(self, msg):
        self.sent.append(msg)
        caller = principal.lan_device("alice-laptop") if not self.route.relay else principal.device(
            "alice-laptop", frozenset(self.projects), 5, frozenset(self.composes), "sha256:a", True, self.asks)
        if self.route.relay and msg.type is MessageType.SUBMIT and msg.body["project"] not in self.projects:
            raise RelayRefused("through the relay: not on the projects", error_code="remote.code_needed")
        if self.route.relay and not self.asks and msg.type is MessageType.PERMISSION:
            raise RelayRefused("`permission` is for the LAN only", error_code="remote.not_allowed")
        out = io.BytesIO()
        rpc.run_rpc(self.store, self.staging, io.BytesIO(encode(msg)), out, io.StringIO(),
                    clock=lambda: self.now, sleep=self.tick, caller=caller)
        return remote.read_reply(out.getvalue(), msg)

    def tell(self, action, **body):
        return self.call(request(MessageType.PERMISSION, action=action, **body)).body

    def last_ask(self):
        return self.tell("list")["asks"][-1]["id"]


@pytest.fixture
def node(store, staging):  # noqa: F811
    return Node(store, staging)


def send(node, waits=True, **body):
    err = io.StringIO()
    waiter = permission_wait.Waiter(err, waits, node.tick, lambda: node.now)
    try:
        return permission_wait.submit(node, submit_body(**body), waiter).body, err.getvalue()
    except Exception as exc:  # noqa: BLE001 - looked at by the test
        return exc, err.getvalue()


def test_the_question_is_told_before_the_wait_and_the_job_starts_by_itself(node):
    def allow():
        node.composes.add("example-app")
        node.tell("look")

    node.steps = [lambda: None, allow]
    reply, said = send(node, env=COMPOSE)
    assert reply["state"] == "uploading", reply
    lines = said.splitlines()
    ask = next(line for line in lines if "--ask" in line).split()[-1]
    assert lines == [
        "mulebox: your user must allow this first; nothing was uploaded. Give them this question and this "
        "command now, as they are:",
        "mulebox:   Let alice-laptop run compose jobs of example-app from away?",
        f"mulebox:   mulebox dashboard open --ask {ask}",
        "mulebox: they answer on the page it opens, with a code from their authenticator app. Never ask for "
        "the code",
        "mulebox: waiting for the answer, 10 minutes at most: once they allow it, the job starts by itself. "
        "Do not send it again meanwhile",
        "mulebox: your user allowed it; sending the job"]
    submits = [m for m in node.sent if m.type is MessageType.SUBMIT]
    assert submits[0].body["can"] == ["asks-v1"], "the client says that it knows questions"
    assert len(submits) == 2 and submits[0].body == submits[1].body, "the same job, by the same key"


def test_a_project_off_the_list_is_asked_then_its_compose_jobs(node):
    node.steps = [lambda: (node.projects.add("shop"), node.tell("look")),
                  lambda: (node.composes.add("shop"), node.tell("look"))]
    reply, said = send(node, project="shop", env=COMPOSE)
    assert reply["state"] == "uploading", reply
    assert "Let alice-laptop send jobs of shop from away?" in said
    assert "Let alice-laptop run compose jobs of shop from away?" in said


def test_not_now_is_told_at_once_with_its_own_code(node):
    node.steps = [lambda: node.tell("decline", ask=node.last_ask())]
    exc, said = send(node, env=COMPOSE)
    assert exc.error_code == "remote.ask_declined" and node.now < 1010
    assert "not now" in str(exc) and "7 days" in exc.fix and exc.ask["state"] == "declined"
    again, said = send(node, env=COMPOSE)
    assert again.error_code == "remote.ask_declined" and said == "", "not asked again, and no wait"
    node.steps = [lambda: node.tell("decline", ask=node.last_ask())]
    assert send(node, project="shop")[0].error_code == "remote.ask_declined"
    assert send(node, project="shop")[0].error_code == "remote.ask_declined"


def test_nobody_answers_and_the_question_still_waits(node):
    exc, _ = send(node, env=COMPOSE)
    assert exc.error_code == "remote.compose_refused" and 1600 <= node.now < 1700
    assert exc.fix.startswith("no answer came in 10 minutes") and exc.ask["command"] in exc.fix
    assert "Send the job again once they allowed it" in exc.fix
    assert len([m for m in node.sent if m.type is MessageType.PERMISSION]) <= 14, "held, not asked again and again"


def test_a_command_that_cannot_wait_gives_the_words_in_its_error(node):
    exc, said = send(node, waits=False, env=COMPOSE)
    assert exc.error_code == "remote.compose_refused" and said == ""
    assert exc.ask["question"] in exc.fix and "never ask for the code" in exc.fix
    exc, _ = send(node, waits=False, project="shop")
    assert exc.error_code == "remote.code_needed" and isinstance(exc, RelayRefused)
    assert "Let alice-laptop send jobs of shop from away?" in exc.fix


def lose(node, times):
    """The node answers nothing to the next `times` waits."""
    real, left = node.call, [times]

    def call(msg):
        if msg.type is MessageType.PERMISSION and msg.body["action"] == "wait" and left[0]:
            left[0] -= 1
            raise SSHUnavailable("the relay is out of reach", error_code="relay.unreachable")
        return real(msg)

    node.call = call


def test_a_network_lost_while_it_waits_is_waited_out(node):
    lose(node, 3)
    node.steps = [lambda: None, lambda: None, lambda: None,
                  lambda: (node.composes.add("example-app"), node.tell("look"))]
    reply, said = send(node, env=COMPOSE)
    assert reply["state"] == "uploading", reply
    assert said.count("does not answer; still waiting") == 1 and "answers again" in said
    assert node.drops == 3


def test_a_dev_machine_back_home_sends_its_job_there(node):
    lose(node, 9)
    node.home_after = 2
    reply, _ = send(node, env=COMPOSE)
    assert reply["state"] == "uploading" and node.route is HOME


def test_a_device_revoked_while_it_waits_stops(node):
    real = node.call

    def call(msg):
        if msg.type is MessageType.PERMISSION and msg.body["action"] == "wait":
            raise RelayRefused("this device was revoked", error_code="remote.revoked")
        return real(msg)

    node.call = call
    assert send(node, env=COMPOSE)[0].error_code == "remote.revoked"


def test_an_older_gateway_or_node_leaves_the_refusal_as_it_was(node):
    node.asks = False
    exc, said = send(node, env=COMPOSE)
    assert exc.error_code == "remote.compose_refused" and "Remote access" in exc.fix and said == ""
    exc, said = send(node, project="shop")
    assert exc.error_code == "remote.code_needed" and exc.fix is None and said == ""
    node.asks, real = True, node.call

    def older(msg):  # a coordinator that knows no such message
        if msg.type is MessageType.PERMISSION:
            raise CoordinatorError("unknown message type", "bad_request", error_code="request.invalid")
        return real(msg)

    node.call = older
    assert send(node, project="shop")[0].error_code == "remote.code_needed"


def test_with_json_the_question_is_an_event_before_the_wait(node, capsys):
    node.steps = [lambda: node.tell("decline", ask=node.last_ask())]
    with json_end.collecting(io.StringIO()):
        _, said = send(node, env=COMPOSE)
    event = json.loads(next(line for line in said.splitlines() if line.startswith("{")))
    assert event["event"] == "ask" and event["command"].startswith("mulebox dashboard open --ask ask-")


@pytest.fixture
def folder(make_repo, monkeypatch, node):
    root = make_repo(tracked={".mulebox.yml": "project: example-app\ncompose: [c.yml]\njobs:\n  check: x\n",
                              "c.yml": "services: {}\n"})
    monkeypatch.chdir(root)
    monkeypatch.setattr(remote_ask, "Remote", lambda config: node)
    monkeypatch.setattr(remote_ask, "load_client_config", lambda: None)


def test_remote_ask_gives_the_question_before_a_job_is_sent(node, folder, capsys):
    assert cli.main(["remote", "ask"]) == 0
    out, err = capsys.readouterr()
    assert out.splitlines()[0] == "Let alice-laptop run compose jobs of example-app from away?"
    assert out.splitlines()[1].startswith("mulebox dashboard open --ask ask-") and "Never ask for the code" in err
    assert cli.main(["remote", "ask", "shop", "--json"]) == 0
    said = json.loads(capsys.readouterr().out)
    assert said["ask"]["question"] == "Let alice-laptop send jobs of shop from away?" and said["then"] == []
    node.tell("decline", ask=said["ask"]["id"])
    assert cli.main(["remote", "ask", "shop"]) == 4
    assert "remote.ask_declined" in capsys.readouterr().err
    node.composes.add("example-app")
    assert cli.main(["remote", "ask"]) == 0 and "already" in capsys.readouterr().err
    node.asks = False
    assert cli.main(["remote", "ask", "blog"]) == 4
    assert "--code <code>" in capsys.readouterr().err


def test_status_from_away_says_what_would_be_refused(node, folder, monkeypatch, capsys):
    from mulebox.client import remote_state

    monkeypatch.setattr(remote_state, "read", lambda: {"device": "alice-laptop", "node": "build-1"})
    monkeypatch.setattr(remote_pair, "Remote", lambda config: node)
    found = remote_pair.status(None)
    [line] = remote_ask.refused_here(found)
    assert line.startswith("compose jobs of example-app are refused from away: `mulebox remote ask` gives")
    node.asks = False
    [line] = remote_ask.refused_here(remote_pair.status(None))
    assert "Remote access" in line and "remote ask" not in line
