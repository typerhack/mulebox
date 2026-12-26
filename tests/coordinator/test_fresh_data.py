"""Data projects keep fresh, on the coordinator (coordinator/fresh_data.py, M16.23)."""

import pytest

from mulebox.common import fresh_data as report
from mulebox.common.protocol import MessageType
from mulebox.coordinator import fresh_data, retired, setting_changes
from mulebox.dashboard import machines

from .test_api import T0, call
from .test_health import claim, row

ROW = {"project": "example-app", "name": "trivy", "fetch": "trivy ...", "every_s": 21600,
       "max_age_s": 86400, "copy_at": T0 - 60, "size": 9, "due_at": T0 + 9, "used_at": T0,
       "failed": {"at": T0, "tries": 2, "why": "no network"}}


def ask(store, staging, action, now=T0, **more):
    return call(store, staging, MessageType.DATA, now=now, action=action,
                **{"project": "example-app", "name": "trivy", **more})


def test_a_report_is_kept_and_bad_rows_are_left_out(store, staging):
    claim(store, staging, fresh_data=[ROW, "x", {**ROW, "project": "../up"}, {**ROW, "every_s": "6"},
                                      {**ROW, "name": "b", "size": -1, "failed": "x"}])
    first, second = fresh_data.of(row(store))
    assert first["failed"]["why"] == "no network" and first["copy_at"] == T0 - 60
    assert second["size"] is None and second["failed"] is None
    claim(store, staging, now=T0 + 1)  # an older worker under the same name
    assert fresh_data.of(row(store)) is None
    assert report.checked([]) == []


def test_what_a_node_sends_is_redacted_and_bounded():
    sent = report.report([{**ROW, "fetch": "curl -H hunter2secret " + "x" * 9000, "path": "/home/alice/x",
                           "failed": {"at": T0, "tries": 1, "why": "https://bob:pw12345@example.com refused"}}] * 200,
                         ["hunter2secret"])
    assert len(sent) == 100 and len(sent[0]["fetch"]) == 300 and "path" not in sent[0]
    assert "hunter2secret" not in sent[0]["fetch"] and "pw12345" not in sent[0]["failed"]["why"]


def test_the_switch_reaches_every_reply_and_is_kept_in_the_history(store, staging):
    assert claim(store, staging).body["data_off"] == []
    assert ask(store, staging, "off", by="the dashboard").body["off"] == [["example-app", "trivy"]]
    ask(store, staging, "off")
    assert claim(store, staging, worker="build-2").body["data_off"] == [["example-app", "trivy"]]
    with store.read() as conn:
        [change] = setting_changes.recent(conn)
    assert (change["setting"], change["old"], change["new"], change["how"], change["undoable"]) == (
        "example-app/trivy", True, False, "data", False)
    assert ask(store, staging, "on").body["off"] == []


def test_fetch_now_reaches_its_node_once_and_only_while_it_is_there(store, staging):
    claim(store, staging, fresh_data=[ROW])
    node = row(store)["worker"]
    ask(store, staging, "fetch", node=node)
    ask(store, staging, "fetch", node=node)
    assert "data_fetch" not in claim(store, staging, worker="build-2").body
    assert claim(store, staging, now=T0 + 1, fresh_data=[ROW]).body["data_fetch"] == [["example-app", "trivy"]]
    assert "data_fetch" not in claim(store, staging, now=T0 + 2, fresh_data=[ROW]).body
    assert ask(store, staging, "fetch", node=node, name="other").type is MessageType.ERROR
    late = ask(store, staging, "fetch", node=node, now=T0 + 3600)
    assert late.type is MessageType.ERROR and "offline" in late.body["message"]


@pytest.mark.parametrize("wrong", [{"action": "remove"}, {"project": "../x"}, {"name": ""}])
def test_a_wrong_request_is_refused(store, staging, wrong):
    body = {"action": "off", **wrong}
    assert ask(store, staging, body.pop("action"), **body).type is MessageType.ERROR


def test_retiring_the_project_takes_its_switch_away(store, staging):
    ask(store, staging, "off")
    with store.write() as conn:
        retired.take(conn, "example-app", why=None, by=None, origin="cli", now=T0, files=[],
                     files_bytes=0, snapshot_bytes=0)
        assert fresh_data.switched_off(conn) == []


def test_the_panel_hears_of_a_change(store, staging):
    def panel(**more):
        claim(store, staging, fresh_data=[{**ROW, **more}])
        return machines.snapshot([row(store)], [], T0)
    before = panel()
    assert before["machines"][0]["fresh_data"][0]["name"] == "trivy"
    assert machines.fingerprint(before) == machines.fingerprint(panel())
    assert machines.fingerprint(before) != machines.fingerprint(panel(copy_at=T0))
