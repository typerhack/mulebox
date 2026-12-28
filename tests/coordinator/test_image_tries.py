"""What each source of Docker images gave, as the statistics tell it (coordinator/image_tries.py)."""

from mulebox.client import stats_images
from mulebox.coordinator import api

from .helpers import queued, request

NOW = 1000.0


def ran(store, staging, now, pulls, outcome="passed", ended=None, **extra):
    job_id = queued(store, staging, now, **extra)
    claim = api.handle(store, staging, request("claim", worker="wrk-a", capabilities=[], free_slots=1), now)
    reply = api.handle(store, staging, request(
        "result", job_id=job_id, attempt_id=claim.body["attempt_id"], outcome=outcome, duration_s=5.0, pulls=pulls,
        **(ended or {"exit_code": 0})), now + 5)
    assert "error" not in reply.body, reply.body


def one(source, outcome="served", image="postgres:16", **more):
    return {"image": image, "source": source, "outcome": outcome, "seconds": 10.0,
            "bytes": 50_000_000 if outcome == "served" else None, **more}


def images(store, staging, **asked):
    return api.handle(store, staging, request("stats", **asked), NOW + 500).body["images"]


def sources(store, staging, *names, **more):
    reply = api.handle(store, staging, request("mirrors", action="set", sources=list(names), **more), NOW)
    assert "error" not in reply.body, reply.body


def test_docker_hub_alone_has_nothing_to_compare(store, staging):
    found = images(store, staging)
    assert found["hub_alone"] and found["since"] is None and stats_images.lines(found) == []


def test_each_source_in_the_order_asked_with_what_it_passed_on(store, staging):
    sources(store, staging, "m.example.com", "docker.io", "n.example.com")
    ran(store, staging, NOW, [one("m.example.com"), one("m.example.com", "lost", "redis:7"), one("docker.io", image="redis:7"),
                              one("old.example.com", bytes=None)])
    ran(store, staging, NOW + 100, [one("m.example.com", "absent", "x:1"), one("docker.io", "absent", "x:1")], project="other-app")
    found = images(store, staging)
    first, hub, never, left = found["sources"]
    assert (first["source"], first["place"], first["asked"], first["served"], first["bytes"]) == ("m.example.com", 1, 3, 1, 50_000_000)
    assert first["passed_on"] == {"absent": 1, "lost": 1, "refused": 0, "failed": 0}
    assert (first["speed"], first["waited_s"]) == (5_000_000, 20.0)
    assert (hub["place"], hub["asked"], hub["served"]) == (2, 2, 1)
    assert (never["source"], never["asked"], never["speed"]) == ("n.example.com", 0, None)
    assert left["left"] and left["unsized"] == 1 and left["speed"] is None
    assert found["unserved"] == 1 and found["since"] == NOW + 5 and not found["hub_alone"]
    said = "\n".join(stats_images.lines(found))
    assert "passed on 2: 1 did not have it, 1 out of reach, 20s lost" in said and "never asked" in said
    # the page's filters and its two periods
    assert images(store, staging, project="other-app")["sources"][0]["served"] == 0
    assert [row["asked"] for row in images(store, staging, **{"from": NOW + 50})["sources"]] == [1, 1, 0]


def test_a_try_counts_when_it_was_made_and_a_stopped_job_says_nothing_of_its_images(store, staging):
    ran(store, staging, NOW + 100, [one("m.example.com", "lost", ago=60.0)], outcome="cancelled")
    found = images(store, staging)
    assert found["since"] == NOW + 45 and found["unserved"] == 0 and found["sources"][-1]["asked"] == 1


def test_a_job_put_back_in_line_keeps_what_it_downloaded(store, staging):
    ran(store, staging, NOW, [one("m.example.com")], outcome="failed", ended={"exit_code": None, "node_fault": "no room"})
    with store.read() as conn:
        assert conn.execute("SELECT state FROM jobs").fetchone()[0] == "queued"
        assert conn.execute("SELECT COUNT(*) FROM image_tries").fetchone()[0] == 1


def test_a_projects_own_source_carries_its_name(store, staging):
    sources(store, staging, "p.example.com", project="example-app")
    rows = images(store, staging)["sources"]
    assert [(row["source"], row["place"], row["projects"]) for row in rows] == [
        ("docker.io", 1, []), ("p.example.com", None, ["example-app"])]
    chosen = images(store, staging, project="example-app")["sources"]
    assert [(row["source"], row["place"]) for row in chosen] == [("p.example.com", 1), ("docker.io", 2)]
