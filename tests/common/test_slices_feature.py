"""Slices as the coordinator, client and dashboard hear of them (common/slices_feature.py, M16.14)."""

from mulebox.common import boost_use, slices_feature


def test_a_report_keeps_exactly_its_keys():
    said = slices_feature.report(True, "unavailable", 50, "no service at /run/x", None)
    assert said == {"setting": True, "state": "unavailable", "why": "no service at /run/x",
                    "version": None, "weight": 50}
    assert slices_feature.clean({**said, "extra": 1}) == said
    assert slices_feature.report(True, "on", 70, "ignored")["why"] is None


def test_a_report_that_is_not_one_is_dropped():
    for bad in (None, [], {"state": "maybe", "setting": True, "weight": 50},
                {"state": "on", "setting": "yes", "weight": 50},
                {"state": "on", "setting": True, "weight": True}):
        assert slices_feature.clean(bad) is None


def test_reach_fields_of_an_activity():
    assert slices_feature.reach_fields({}) == {"boost_reach": None, "boost_outside": None}
    assert slices_feature.reach_fields({"boost_reach": "partial", "boost_outside": 2}) == {
        "boost_reach": "partial", "boost_outside": 2}
    assert slices_feature.reach_fields({"boost_reach": "x", "boost_outside": -1}) == {
        "boost_reach": None, "boost_outside": None}


def test_status_says_a_boost_out_of_reach_of_some_containers():
    body = {"boost": True, "activity": {"boost_reach": "partial", "boost_outside": 2,
                                        "cpu_waiting_pct": 0.0}}
    assert boost_use.status_line(body).startswith("  Boosted; 2 containers out of its reach")
    one = {**body, "activity": {**body["activity"], "boost_outside": 1}}
    assert "1 container out" in boost_use.status_line(one)
    full = {**body, "activity": {**body["activity"], "boost_reach": "full"}}
    assert boost_use.status_line(full).startswith("  Boosted, using what it asks")
    assert boost_use.outside(False, "partial", 2) is None
