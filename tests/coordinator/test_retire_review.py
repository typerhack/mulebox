"""Retired projects, from a review (M33.4): races between deciding and removing, case on the
disk, the rule that retires by itself, and long lists."""

from contextlib import contextmanager

import pytest

from mulebox.common.protocol import MessageType
from mulebox.coordinator import (api, files, gate_answers, principal, retire_act, retire_auto,
                                 retire_checks, retire_cleanup, retired)
from mulebox.coordinator.errors import BadRequest

from .helpers import queued, request, submit_body
from .test_retire import ask, claim, finished, pack, retire, retire_orders, started
from .test_retire_who import ALICE, DAY, gateway  # noqa: F401 - the fixture

BUILD_1 = principal.worker("build-1")


def test_kept_files_are_decided_once_inside_the_retirement(store, staging, monkeypatch):
    """A pack that appears between a first look and the retirement never goes without the
    owner's code: what goes is decided once, in the retirement's own write."""
    job_id = finished(store, keep=True)
    pack(staging, job_id)
    real, calls = retire_checks.kept_files, []

    def appearing(conn, staging_, project):
        calls.append(project)
        return [] if len(calls) == 1 else real(conn, staging_, project)
    monkeypatch.setattr(retire_checks, "kept_files", appearing)
    reply = ask(store, staging, 100.0, ALICE, action="retire", project="example-app")
    assert reply.body.get("error_code") == "retire.code_needed", reply.body
    assert files.pack_size(staging, job_id) is not None


def test_a_cleanup_holds_the_node_until_it_answers_however_long(store, staging):
    claim(store, staging, "build-1", 1.0, free=0)
    finished(store)
    retire(store, staging)
    orders = retire_orders(claim(store, staging, "build-1", 101.0, free=0))
    assert started(store, staging, orders[0], 101.5) is True
    queued(store, staging, now=102.0)  # brings it back while the removal runs
    late = 101.0 + retire_cleanup.RETRY_S + 30
    assert claim(store, staging, "build-1", late).type is MessageType.CLAIM_NONE
    api.handle(store, staging, request("order_done", order_id=orders[0]["order_id"],
                                       exit_code=0, output="", freed=1), late + 1)
    assert claim(store, staging, "build-1", late + 2).type is MessageType.CLAIM_OK


def test_a_restarted_node_gives_its_cleanup_back(store, staging):
    claim(store, staging, "build-1", 1.0, free=0)
    finished(store)
    retire(store, staging)
    retire_orders(claim(store, staging, "build-1", 101.0, free=0))
    body = {"worker": "build-1", "capabilities": ["node", "project-retire"], "free_slots": 0,
            "restarted": True}
    again = api.handle(store, staging, request("claim", **body), 200.0)
    assert len(retire_orders(again)) == 1  # the order died with the worker: handed out again


def test_the_worker_asks_whether_its_order_is_still_current(store, staging):
    claim(store, staging, "build-1", 1.0)
    finished(store)
    generation = retire(store, staging)["id"]
    retire_orders(claim(store, staging, "build-1", 101.0))

    def current(now):
        reply = api.handle(store, staging, request(
            "retire", action="current", worker="build-1", project="example-app",
            generation=generation), now, caller=BUILD_1)
        assert reply.type is MessageType.RETIRE_OK, reply.body
        return reply.body["current"]
    assert current(102.0) is True
    ask(store, staging, 103.0, action="back", project="example-app")
    assert current(104.0) is False
    for body in ({"action": "retire"}, {"action": "current", "worker": "build-2"}, {}):
        with pytest.raises(BadRequest, match="may not"):
            principal.check(store, BUILD_1, request("retire", project="example-app", **body))
    principal.check(store, BUILD_1, request("retire", action="current", worker="build-1"))


def test_names_that_differ_only_in_case_share_a_folder(store, staging):
    finished(store, project="Example-App")
    queued(store, staging, now=50.0)  # example-app waits
    reply = ask(store, staging, 100.0, action="retire", project="Example-App")
    assert reply.body.get("error_code") == "retire.blocked", reply.body


def test_a_cleanup_holds_jobs_of_the_same_name_in_another_case(store, staging):
    claim(store, staging, "build-1", 1.0, free=0)
    finished(store, project="Example-App")
    retire(store, staging, project="Example-App")
    order = retire_orders(claim(store, staging, "build-1", 101.0, free=0))[0]
    assert started(store, staging, order, 101.5) is True
    queued(store, staging, now=102.0)  # example-app, not the retired one
    with store.write() as conn:
        assert "example-app" in retire_cleanup.busy(conn, "build-1", 102.0)
        assert not retire_cleanup.current(conn, "build-1", "Example-App", 1, 102.0)  # stops
    assert claim(store, staging, "build-1", 103.0).type is MessageType.CLAIM_NONE


class LateSubmit:
    """The store, with a job of the project sent and its new snapshot kept right after the
    retirement's write commits."""

    def __init__(self, store, staging):
        self.store, self.staging, self.done = store, staging, False

    def read(self):
        return self.store.read()

    @contextmanager
    def write(self):
        with self.store.write() as conn:
            yield conn
        if not self.done:
            self.done = True
            api.handle(self.store, self.staging, request("submit", **submit_body()), 150.0)
            self.staging.bases_dir.joinpath(
                self.staging._base_name("example-app")).write_bytes(b"new base")


def test_the_coordinators_removal_never_takes_a_new_snapshot(store, staging):
    finished(store)
    base = staging.bases_dir / staging._base_name("example-app")
    base.write_bytes(b"old base")
    retire_act.retire(LateSubmit(store, staging), staging, "example-app", 100.0, why=None,
                      by=None, origin="owner")
    assert base.read_bytes() == b"new base"


class TurnedOff(LateSubmit):
    """The store, with the rule turned off right after the warnings are written."""

    @contextmanager
    def write(self):
        with self.store.write() as conn:
            yield conn
        if not self.done:
            self.done = True
            ask(self.store, self.staging, 1.0, action="auto", days=0)


def test_retiring_by_itself_checks_the_rule_again_at_the_moment(store, staging):
    finished(store, now=0.0)
    ask(store, staging, 1.0, action="auto", days=15)
    retire_auto.run(store, staging, 13 * DAY)  # warned
    assert retire_auto.run(TurnedOff(store, staging), staging, 17 * DAY) == []
    assert ask(store, staging, 17 * DAY, action="list").body["retired"] == []


def test_keep_it_pressed_meanwhile_keeps_it(store, staging, monkeypatch):
    finished(store, now=0.0)
    ask(store, staging, 1.0, action="auto", days=15)
    retire_auto.run(store, staging, 13 * DAY)
    real = retire_auto.candidates

    def stale(conn, staging_, now, setting):
        found = real(conn, staging_, now, setting)
        retire_auto.keep(conn, "example-app", now)  # pressed while the run decides
        return found
    monkeypatch.setattr(retire_auto, "candidates", stale)
    assert retire_auto.run(store, staging, 17 * DAY) == []


def test_every_warned_project_is_shown(store, staging):
    for n in range(12):
        finished(store, now=0.0, project=f"drill-{n:02d}")
    ask(store, staging, 1.0, action="auto", days=15)
    retire_auto.run(store, staging, 13 * DAY)
    shown = ask(store, staging, 13 * DAY, action="auto").body["auto"]["next"]
    assert len(shown) == 12


def test_turning_the_rule_off_forgets_its_warnings(store, staging):
    finished(store, now=0.0)
    ask(store, staging, 1.0, action="auto", days=15)
    retire_auto.run(store, staging, 13 * DAY)  # warned at 13 days
    ask(store, staging, 14 * DAY, action="auto", days=0)
    ask(store, staging, 15 * DAY, action="auto", days=15)
    assert retire_auto.run(store, staging, 16 * DAY + 1) == []  # warned again, not retired
    assert retire_auto.run(store, staging, 19 * DAY + 2) == ["example-app"]


def test_a_project_filter_keeps_retired_projects_out_of_the_picker(store, staging):
    finished(store)
    finished(store, project="example-api")
    retire(store, staging)
    stats = api.handle(store, staging, request("stats", project="example-api"), 101.0).body
    assert stats["choices"]["project"] == ["example-api"]


def test_the_time_saved_band_leaves_retired_projects_out(store, staging):
    finished(store)
    with store.write() as conn:
        conn.execute(gate_answers.TABLE)
        conn.execute("INSERT INTO gate_answers (project, job, tree, passed, why, asked_at, "
                     "usual_s) VALUES ('example-app', 'check', 't', 1, 'x', 50.0, 60.0)")
    retire(store, staging)
    saved = api.handle(store, staging, request("stats"), 101.0).body["saved"]
    assert saved["ci"]["by"] == [] and saved["ci"]["yes"] == 1  # the total stays


def test_every_retirement_in_force_is_listed_past_the_page(store, staging):
    finished(store, project="old-drill")
    with store.write() as conn:
        retired.take(conn, "old-drill", why=None, by=None, origin="owner", now=1.0, files=[],
                     files_bytes=0, snapshot_bytes=0)
        for n in range(retired.SHOWN + 5):
            project = f"p-{n}"
            retired.take(conn, project, why=None, by=None, origin="owner", now=2.0 + n,
                         files=[], files_bytes=0, snapshot_bytes=0)
            retired.end(conn, project, 3.0 + n, how=retired.BY_HAND, origin="owner")
    rows = ask(store, staging, 1000.0, action="list", ended=True).body
    assert "old-drill" in [r["project"] for r in rows["retirements"]]
    assert rows["next_before"] is not None
    more = ask(store, staging, 1000.0, action="list", ended=True,
               before=rows["next_before"]).body["retirements"]
    assert more and all(r["ended_at"] is not None for r in more)

