"""Data projects keep fresh, on the dashboard (dashboard/fresh_data_api.py, M16.23)."""

from .test_controls import ask


def test_a_change_is_the_data_request_made_by_the_dashboard(lan):
    body = {"action": "fetch", "node": "build-1", "project": "example-app", "name": "trivy"}
    status, _, asked = ask(lan, "/api/fresh-data", body)
    assert status == 200
    kind, sent = asked[0]
    assert kind == "data" and {**sent, **body} == sent and sent["by"] == "the dashboard"
    for wrong in ({}, [], {**body, "project": 3}, {"action": "off", "project": "a"},
                  {"action": "fetch", "project": "a", "name": "b"}):
        status, _, asked = ask(lan, "/api/fresh-data", wrong)
        assert status == 400 and not asked
