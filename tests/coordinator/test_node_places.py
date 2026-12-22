"""Fable's review of 1.170.0: stores of 1.168.2 and 1.169.0, estimates by each node's place, and
the reason a picked node missed its job."""

import pytest

from mulebox.common.protocol import MessageType
from mulebox.coordinator import principal
from mulebox.coordinator.store import Store

from .test_node_choice import claim
from .test_node_measure import first, measure, status
from .test_node_pick import nodes, waiting
from .test_placement import LINUX, ask, codes, far_claim, steps  # noqa: F401 - a fixture


def test_a_store_of_1_169_0_still_gives_jobs(tmp_path, staging):
    path = tmp_path / "old.db"
    with Store(path).open() as store, store.write() as conn:
        conn.execute("DROP TABLE far_waits")
        conn.execute("CREATE TABLE far_waits (job_id TEXT, worker TEXT, whom TEXT, since REAL, "
                     "seen REAL, PRIMARY KEY (job_id, worker, whom))")
        conn.execute("ALTER TABLE node_picks DROP COLUMN left_at")
    with Store(path).open() as store:
        nodes(store, staging)
        waiting(store, staging)
        assert far_claim(store, staging, 10.5).type is MessageType.CLAIM_NONE
        assert claim(store, staging, "home-1", 11.0, caps=LINUX).type is MessageType.CLAIM_OK


@pytest.fixture
def far_first(store, staging, codes):  # noqa: F811
    nodes(store, staging)
    ask(store, staging, now=10.0, action="set", system="linux", code="1", caller=principal.OWNER,
        steps=steps(("office-1", 0), ("home-1", 600), ("home-2", 600)))


def test_a_busy_far_node_first_in_the_order_holds_nothing_back(store, staging, far_first):
    waiting(store, staging, branch="a")
    assert far_claim(store, staging, 11.0).type is MessageType.CLAIM_OK
    with store.write() as conn:  # its one slot, which its claim here did not say
        conn.execute("UPDATE workers SET slots = 1 WHERE worker = 'office-1'")
    job = waiting(store, staging, branch="b")
    found = status(store, staging, job, 12.0)["estimate"]
    assert found["start_s"] == 0 and found["node"] == "home-1"
    assert first(measure(store, staging, now=12.0, job_id=job)) == ["home-1"]
    assert claim(store, staging, "home-1", 12.0, caps=LINUX).body["job_id"] == job


def test_a_paused_pick_says_it_could_not_take_it(store, staging):
    nodes(store, staging)
    job = waiting(store, staging, prefer="home-2")
    with store.write() as conn:
        conn.execute("UPDATE workers SET draining = 1 WHERE worker = 'home-2'")
    assert claim(store, staging, "home-1", 11.0, caps=LINUX).body["job_id"] == job
    why = status(store, staging, job)["placed"]["why"]
    assert why == "home-2, picked for it, could not take it now; it was free first"


def test_the_only_node_that_can_says_so(store, staging):
    nodes(store, staging)
    claim(store, staging, "home-2", 9.5, caps=[*LINUX, "docker"])
    job = waiting(store, staging, needs=["linux", "docker"])
    claim(store, staging, "home-2", 11.0, caps=[*LINUX, "docker"])
    assert status(store, staging, job)["placed"]["why"] == "no other node can run it now"


def test_a_node_in_dev_mode_is_open_with_on_alone(store, staging):
    nodes(store, staging)
    claim(store, staging, "home-2", 9.5, caps=LINUX, dev=True)
    found = measure(store, staging)
    assert found["home-2"]["can_run"] and found["home-2"]["only_on"]
    assert first(found) == ["home-1"]
