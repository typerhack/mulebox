"""Light jobs on the dashboard (dashboard/light_api.py, M16.18)."""

from .test_controls import ask


def test_the_page_reads_the_whole_view(call):
    async def go(client):
        return await (await client.get("/api/light")).json()
    body = call(go)
    assert body["jobs"] == [] and body["need"] == 5 and body["version"]


def test_a_change_is_the_light_request_made_by_the_dashboard(lan):
    jobs = [{"project": "example-app", "job": "scan", "kind": "job", "workflow": None}]
    status, _, asked = ask(lan, "/api/light", {"nodes": ["build-1"], "jobs": jobs, "base": "abc"})
    assert status == 200
    kind, sent = asked[0]
    assert kind == "light" and sent["action"] == "set" and sent["base"] == "abc"
    assert sent["jobs"] == jobs and sent["by"]["person"] == "the dashboard"
    for wrong in ({}, {"nodes": [], "jobs": []}, {"nodes": "x", "jobs": [], "base": "a"}, []):
        status, _, asked = ask(lan, "/api/light", wrong)
        assert status == 400 and not asked
