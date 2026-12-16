"""Who may retire a project, and projects that retire by themselves (coordinator/retire_api.py,
retire_auto.py; M33.4)."""

import pytest

from mulebox.common.protocol import MessageType
from mulebox.coordinator import api, gateway_admin, principal, retire_auto

from .helpers import request
from .test_retire import ask, finished, pack, queued

ALICE = principal.lan_device("alice-laptop", "SHA256:" + "a" * 43)
GATEWAY = gateway_admin.Gateway(["mulebox-gateway"], protected=True)
DAY = 86400.0


@pytest.fixture
def gateway(monkeypatch):
    asked, answers = [], []

    def run(gw, request):
        asked.append(request)
        return 0, answers.pop(0)

    monkeypatch.setattr(gateway_admin, "locate", lambda: GATEWAY)
    monkeypatch.setattr(gateway_admin, "run", run)
    return asked, answers


def test_an_agent_retires_alone_when_all_that_goes_can_be_made_again(store, staging):
    finished(store)
    reply = ask(store, staging, 100.0, ALICE, action="retire", project="example-app",
                why="drill done", by={"agent": "claude"})
    assert reply.type is MessageType.RETIRE_OK, reply.body
    assert reply.body["retirement"]["origin"] == "device alice-laptop"
    assert ask(store, staging, 101.0, ALICE, action="back",
               project="example-app").body["retirement"]["ended_origin"] == "device alice-laptop"


def test_kept_files_need_the_owners_code_from_an_agent(store, staging, gateway):
    asked, answers = gateway
    pack(staging, finished(store, keep=True))
    preview = ask(store, staging, 99.0, ALICE, action="preview", project="example-app").body
    assert preview["needs_code"] is True
    refused = ask(store, staging, 100.0, ALICE, action="retire", project="example-app")
    assert refused.body["error_code"] == "retire.code_needed" and asked == []
    assert ask(store, staging, 100.0, action="list").body["retired"] == []
    answers.append({"ok": True})
    done = ask(store, staging, 101.0, ALICE, action="retire", project="example-app",
               code="123456")
    assert done.type is MessageType.RETIRE_OK, done.body
    assert asked[0]["command"] == "confirm" and "kept files of 1 job" in asked[0]["what"]


def test_the_owner_needs_no_code(store, staging):
    pack(staging, finished(store, keep=True))
    assert ask(store, staging, 100.0, action="retire",
               project="example-app").type is MessageType.RETIRE_OK


def test_retiring_by_itself_is_off_and_the_owners(store, staging):
    finished(store, now=1.0)
    assert retire_auto.run(store, staging, 100 * DAY) == []
    body = ask(store, staging, 100 * DAY, action="auto").body["auto"]
    assert body["days"] == 0 and body["next"] == []
    refused = ask(store, staging, 100 * DAY, ALICE, action="auto", days=15)
    assert refused.body["error_code"] == "retire.owner_only"
    bad = ask(store, staging, 100 * DAY, action="auto", days=7)
    assert bad.type is MessageType.ERROR


def test_a_project_is_warned_three_days_then_retires_by_itself(store, staging):
    finished(store, now=0.0)  # last job: 1.0
    finished(store, now=0.0, project="example-api")
    ask(store, staging, 10 * DAY, action="auto", days=15)
    assert ask(store, staging, 10 * DAY, action="auto").body["auto"]["next"] == []
    now = 13 * DAY  # 3 days before it is due
    assert retire_auto.run(store, staging, now) == []  # warned, not retired
    upcoming = ask(store, staging, now, action="auto").body["auto"]["next"]
    assert [(c["project"], c["warned"]) for c in upcoming] == [("example-api", True),
                                                             ("example-app", True)]
    ask(store, staging, now + 1, action="keep", project="example-api")  # "Keep it"
    assert retire_auto.run(store, staging, 16 * DAY + 1) == ["example-app"]
    row = ask(store, staging, 17 * DAY, action="list").body["retirements"][0]
    assert row["origin"] == "auto" and row["why"] == "no job for 15 days"


def test_turned_on_late_it_still_warns_first_and_checks_again(store, staging):
    finished(store, now=0.0)
    ask(store, staging, 1.0, action="auto", days=15)
    assert retire_auto.run(store, staging, 100 * DAY) == []  # long idle: warned first
    queued(store, staging, now=101 * DAY)  # a job arrives meanwhile
    assert retire_auto.run(store, staging, 104 * DAY) == []


def test_kept_files_and_pins_keep_a_project_from_retiring_by_itself(store, staging):
    pack(staging, finished(store, now=0.0, keep=True))
    finished(store, now=0.0, project="example-api")
    ask(store, staging, 1.0, action="auto", days=15)
    api.handle(store, staging, request("storage_keep", project="example-api"), 1.0)
    assert ask(store, staging, 13 * DAY, action="auto").body["auto"]["next"] == []
    ask(store, staging, 13 * DAY, action="auto", days=15, include_kept=True)
    found = ask(store, staging, 13 * DAY, action="auto").body["auto"]["next"]
    names = [c["project"] for c in found]
    assert names == ["example-app"]


def test_a_code_is_not_spent_on_a_project_that_cannot_retire(store, staging, gateway):
    asked, _ = gateway
    pack(staging, finished(store, keep=True))
    queued(store, staging, now=50.0)
    reply = ask(store, staging, 100.0, ALICE, action="retire", project="example-app",
                code="123456")
    assert reply.body["error_code"] == "retire.blocked" and asked == []
