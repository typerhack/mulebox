"""What a bar makes of a node's answers, a new one's and an older one's (M31.2)."""

import json
import sys
import time
from dataclasses import replace

import pytest

from mulebox.cli import main
from mulebox.client import route
from mulebox.client.bar import page, status
from mulebox.client.bar.ask import Asker, facts_of
from mulebox.client.bar.keep import Keep
from mulebox.client.remote import CoordinatorError
from mulebox.common import ssh
from mulebox.coordinator import api
from mulebox.dashboard.away import running

from .bar_cases import facts, finished
from .test_bar_follow import ask, home  # noqa: F401 - the fixture is used by name

WORKER = {"worker": "build-1", "online": True, "slots": 2, "draining": False, "version": "1.184.0"}


def job(job_id, state, **more):
    return {"job_id": job_id, "project": "example-app", "job": "check", "branch": "main",
            "client": "alice-laptop", "kind": "job", "state": state, "outcome": None,
            "exit_code": None, "worker": None, "created_at": 1.0, "started_at": None,
            "finished_at": None, **more}


def test_an_older_node_is_asked_the_older_way(fake, client_config):
    fake.scenario(
        machine_version="1.184.0", dashboard={"url": "http://192.168.1.50:8090"},
        workers=[WORKER, {**WORKER, "worker": "mac-1", "slots": 1, "draining": True, "drain_note": {
            "by": {"person": "alice"}, "why": "macOS update", "at": 5.0}}],
        unknown_requests=["asks", "project_pause"],
        jobs=[job("j-1", "running", worker="build-1", started_at=2.0),
              job("j-2", "queued", estimate={"start_s": 90}),
              job("j-3", "finished", outcome="failed", exit_code=1, finished_at=9.0),
              job("j-4", "finished", outcome="failed", finished_at=9.0, client="bob-laptop"),
              job("j-5", "finished", outcome="failed", finished_at=9.0, kind="runner")])
    asker = Asker(client_config)
    found = asker.ask()
    assert found.node_version == "1.184.0" and not found.watch
    assert [(j["job_id"], j["mine"]) for j in found.running] == [("j-1", True)]
    assert (found.waiting, found.next_start_s) == (1, 90)
    assert [j["job_id"] for j in found.finished] == ["j-3"]
    assert [(n["name"], n["busy"], n["paused"]) for n in found.nodes] == [
        ("build-1", 1, False), ("mac-1", 0, True)]
    assert found.needs[0]["by"] == "alice" and found.needs[0]["why"] == "macOS update"
    assert found.lacks == ["watch", "away_until", "asks", "paused_projects"] and found.logo is None
    before = len(fake.requests())
    asker.ask()
    assert [r["type"] for r in fake.requests()[before:]] == ["queue"]  # the rest is kept a while


def test_a_github_run_is_never_one_to_cancel_whatever_a_node_says():
    body = {"jobs": [job("j-1", "running"), job("j-2", "running", kind="runner"),
                     job("j-3", "running", kind="runner", may_cancel=True)]}
    found = facts_of(body, {}, target="build-1", via="lan", at=1.0, lacks=[])
    assert {j["job_id"]: j["may_cancel"] for j in found.running} == {
        "j-1": None, "j-2": False, "j-3": False}


def test_an_older_nodes_long_queue_is_counted_whole(fake, client_config):
    rows = [job(f"q-{n}", "queued") for n in range(120)]
    rows += [job(f"r-{n}", "running", worker="build-1", started_at=2.0) for n in range(60)]
    fake.scenario(workers=[{**WORKER, "slots": 99}], unknown_requests=["asks", "project_pause"],
                  jobs=[*rows, job("j-3", "finished", outcome="failed", finished_at=9.0)])
    asker = Asker(client_config)
    found = asker.ask()
    said = status.build(found, set(), status.Tries(1.0), "build-1")
    assert said["counts"] == {"running": 60, "waiting": 120, "needs_you": 1}
    assert found.nodes[0]["busy"] == 60 and [j["job_id"] for j in found.finished] == ["j-3"]


class OldNode:
    """The coordinator's own code, as a node from before M31.2 answers: `bar` is a word it ignores."""

    route = route.SSH

    def __init__(self, store, staging):
        self.store, self.staging, self.no_password = store, staging, False

    def call(self, msg):
        if self.no_password and msg.body.get("action") == "password_read":
            raise CoordinatorError("coordinator: action", "bad_request")
        body = {k: v for k, v in msg.body.items() if k != "bar"}
        return api.handle(self.store, self.staging, replace(msg, body=body), time.time())


def test_an_older_node_says_an_agent_asks_for_the_dashboards_password(local, client_config):
    ask(local, "asks", action="password_ask", reason="a guest is on the network", client="alice")
    node = OldNode(local.store, local.staging)
    found = Asker(client_config, connect=lambda config: node).ask()
    assert not found.watch and [need["what"] for need in found.needs] == ["password"]
    node.no_password = True  # a node older still, which has no such ask
    found = Asker(client_config, connect=lambda config: node).ask()
    assert found.needs == [] and "asks" not in found.lacks
    node.no_password = False
    ask(local, "asks", action="password_answer", what="not_now")
    assert Asker(client_config, connect=lambda config: node).ask().needs == []


def told(*jobs):
    """What a bar makes of a newer node's `jobs`."""
    return facts_of({"jobs": [job(f"j-{n}", "finished", **{"mine": True, "outcome": "failed", **more})
                              for n, more in enumerate(jobs)]}, {}, target="build-1", via="lan",
                    at=100.0, lacks=[])


@pytest.mark.parametrize("name", ["branch", "job", "project"])
def test_a_pass_on_another_long_name_clears_no_failure(name, tmp_path):
    keep = Keep("build-1", tmp_path)
    keep.mark_seen(None)
    long = "feature-" + "x" * 60
    bad = {"finished_at": 9.0, name: long + "-one"}
    keep.pending(told(bad, {"finished_at": 10.0, "outcome": "passed", name: long + "-two"}))
    assert [j["job_id"] for j in keep.pending(told())] == ["j-0"]
    assert not keep.pending(told(bad, {"finished_at": 10.0, "outcome": "passed", name: long + "-one"}))


def test_a_failure_within_the_second_after_a_pass_is_the_later_one(tmp_path):
    keep = Keep("build-1", tmp_path)
    keep.mark_seen(None)
    found = told({"finished_at": 9.9}, {"finished_at": 9.1, "outcome": "passed"})
    waiting = keep.pending(found)
    assert [j["job_id"] for j in waiting] == ["j-0"]
    said = status.build(found, set(), status.Tries(100.0), "build-1", waiting)
    assert said["needs_you"][0]["at"] == 9 and [j["finished_at"] for j in said["mine"]] == [9, 9]
    assert set(said["mine"][0]) == {"job_id", "project", "job", "branch", "outcome", "finished_at",
                                    "exit_code", "seen"}


def test_the_new_node_answers_it_all_at_once(local, client_config):
    ask(local, "claim", worker="build-1", capabilities=[], free_slots=2)
    found = Asker(client_config).ask()
    assert found.watch and found.lacks == [] and found.via == "lan"
    assert found.nodes == [{"name": "build-1", "id": "build-1", "online": True, "slots": 2, "busy": 0,
                            "paused": False, "off": None}]


def test_seen_and_the_waybar_line_through_the_command(local, capsys):
    ask(local, "claim", worker="build-1", capabilities=[], free_slots=2)
    assert main(["status", "--bar"]) == 0
    assert json.loads(capsys.readouterr().out)["state"] == "idle"
    ask(local, "machine", worker="build-1", action="drain", by={"person": "alice"})
    assert main(["status", "--bar", "--waybar", "--seen"]) == 0
    said = json.loads(capsys.readouterr().out)
    assert said["text"] == "‖" and said["class"] == ["needs", "paused"]


@pytest.fixture
def opened(fake, client_config):
    urls = []

    def go(job_id=None, up=(), ask_id=None, **scenario):
        fake.scenario(**scenario)
        import io
        code = page.open_page(client_config, job_id, 8090, 8091, io.StringIO(),
                              probe=lambda url: url in up, opener=urls.append, ask_id=ask_id)
        return code, urls[-1] if urls else None
    return go


def test_a_click_opens_the_lan_address_and_leaves_no_tunnel(opened):
    lan = "http://192.168.1.50:8090"
    assert opened(up=[lan], dashboard={"url": lan}) == (0, lan)


def test_a_click_uses_the_tunnel_an_earlier_one_left(opened):
    here = "http://127.0.0.1:8090"
    assert opened("j-7", up=[here]) == (0, f"{here}/#/job/j-7")


def test_a_click_needs_a_real_id_and_away_this_machine_serves_the_page(opened, client_config, monkeypatch):
    with pytest.raises(page.PageError):
        opened("--x")
    monkeypatch.setattr(route, "choose", lambda target: route.Route("mulebox-link"))
    monkeypatch.setattr(running, "ensure", lambda target: {"port": 8097, "secret": "s"})
    code, url = opened("j-7")
    assert code == 0 and url.startswith("http://127.0.0.1:8097/open?pass=") and url.endswith("&job=j-7")
    assert opened(ask_id="ask-0123456789ab")[1].endswith("&ask=ask-0123456789ab")


def test_a_question_an_agent_gave_opens_its_own_page_and_nothing_else(opened):
    lan = "http://192.168.1.50:8090"
    assert opened(ask_id="ask-0123456789ab", up=[lan], dashboard={"url": lan}) == (0, f"{lan}/#/ask/ask-0123456789ab")
    with pytest.raises(page.PageError, match="not a question's id"):
        opened(ask_id="ask-x&key=y")


@pytest.mark.parametrize(("relay", "home_answers", "where"), [
    ("off", True, "http://127.0.0.1:8090/#/job/j-7"),      # at home, and the node was slow to answer
    ("hangs", True, "http://127.0.0.1:8090/#/job/j-7"),
    ("off", False, "http://127.0.0.1:8097/open?pass="),   # away, and away mode is off: the page says so
    ("on", True, "http://127.0.0.1:8097/open?pass=")])
def test_a_click_goes_home_when_the_relay_was_only_chosen_for_a_slow_node(
        opened, monkeypatch, relay, home_answers, where):
    over_ssh = ssh.run_remote

    def run_remote(target, argv, *, command=None, **more):
        if command and relay == "off":
            raise ssh.SSHUnavailable("through the relay: off", error_code="remote.away_off")
        if command and relay == "hangs":
            raise ssh.RemoteTimeout("20 s")
        return over_ssh(target, argv, command=None, **more)

    monkeypatch.setattr(ssh, "run_remote", run_remote)
    monkeypatch.setattr(route, "choose", lambda target: route.Route("mulebox-link", auto=True))
    monkeypatch.setattr(route, "_probe", lambda target, timeout_s: home_answers)
    monkeypatch.setattr(running, "ensure", lambda target: {"port": 8097, "secret": "s"})
    code, url = opened("j-7", up=["http://127.0.0.1:8090"])
    assert code == 0 and url.startswith(where)


@pytest.fixture
def own_page(monkeypatch):
    monkeypatch.setattr(running, "ensure", lambda target: {"port": 8097, "secret": "s"})


@pytest.mark.usefixtures("own_page")
def test_with_the_relay_off_the_page_opens_at_its_switch_without_waiting_for_the_node(
        client_config, monkeypatch, capsys):
    from threading import Event
    never, urls = Event(), []
    monkeypatch.setattr(route, "choose", lambda target: route.Route("mulebox-link", auto=True))
    monkeypatch.setattr(page, "_away", lambda remote: never.wait(20))
    monkeypatch.setattr(page, "relay_off", lambda: True)
    began = time.monotonic()
    assert page.open_page(client_config, "j-7", 8090, 8091, sys.stderr, opener=urls.append) == 0
    never.set()
    assert time.monotonic() - began < 5 and urls[0].endswith("&view=remote") and "job=" not in urls[0]
    assert "the relay is off" in capsys.readouterr().err


@pytest.mark.usefixtures("own_page")
def test_a_vps_that_says_on_or_nothing_leaves_the_way_to_the_node(client_config, monkeypatch):
    urls = []
    monkeypatch.setattr(route, "choose", lambda target: route.Route("mulebox-link", auto=True))
    monkeypatch.setattr(page, "_away", lambda remote: True)
    monkeypatch.setattr(page, "relay_off", lambda: False)
    page.open_page(client_config, None, 8090, 8091, sys.stderr, opener=urls.append)
    assert "view=" not in urls[0]


@pytest.mark.usefixtures("own_page")
def test_the_relays_switch_opens_at_home_too_and_not_on_the_node_itself(client_config, monkeypatch):
    urls = []
    monkeypatch.setattr(route, "choose", lambda target: pytest.fail("no node is asked"))
    page.open_page(client_config, None, 8090, 8091, sys.stderr, opener=urls.append, relay=True)
    assert urls[0].endswith("&view=remote")
    with pytest.raises(page.PageError):
        page.open_page(replace(client_config, here="coordinator"), None, 8090, 8091, sys.stderr, relay=True)


def test_a_pairing_that_ends_within_two_weeks_is_said(client_config, monkeypatch, tmp_path):
    from mulebox.client import remote_state, trust_note
    monkeypatch.setenv("HOME", str(tmp_path))
    kept = {"node": "build-1", "paired_at": 0, "total_days": 90}
    remote_state.write(remote_state.folder() / remote_state.PAIRING, json.dumps(kept))
    day = 86_400
    assert trust_note.text("build-1", 75 * day) is None and trust_note.text("build-1", 90 * day) is None
    assert "in 14 days" in trust_note.text("build-1", 76 * day)
    assert trust_note.text("build-2", 80 * day) is None


def test_the_latest_failure_is_the_newest_unseen_and_then_seen(client_config):
    keep = Keep("build-1")
    keep.mark_seen(None)
    keep.write_last(facts(finished=[finished("j-9", "a", "c", "passed", 0),
                                    finished("j-8", "a", "b", "failed", 5)]), 0, 1.0)
    assert page.latest_failure(client_config) == "j-8"
    keep.write_last(facts(finished=[finished("j-9", "a", "c", "passed", 0)]), 0, 1.0)
    assert page.latest_failure(client_config) is None


@pytest.mark.parametrize("logo, said", [("b", "b"), (None, None), ({"x": 1}, None), ("-x y", None)])
def test_the_logo_of_this_mulebox_reaches_the_json_as_the_node_gives_it(logo, said):
    found = facts_of({"jobs": []}, {"logo": logo}, target="build-1", via="lan", at=1.0, lacks=[])
    assert found.logo == said
    assert status.build(found, set(), status.Tries(1.0), "build-1")["logo"] == said


@pytest.mark.parametrize("given, said", [(True, True), (False, False), (None, None), ("yes", None)])
def test_whether_to_show_the_number_reaches_the_json(given, said):
    found = facts_of({"jobs": []}, {"show_count": given}, target="build-1", via="lan", at=1.0, lacks=[])
    assert status.build(found, set(), status.Tries(1.0), "build-1")["show_count"] is said


@pytest.mark.parametrize(("kind", "job", "is_one"), [
    ("upgrade", "upgrade", True), ("upgrade", "restart", False), ("job", "upgrade", False)])
def test_a_restart_or_a_job_of_that_name_is_no_upgrade(kind, job, is_one):
    row = {"job_id": "j-1", "state": "running", "kind": kind, "job": job}
    found = facts_of({"jobs": [row]}, {}, target="build-1", via="lan", at=1.0, lacks=[])
    assert found.running[0]["upgrade"] is is_one
