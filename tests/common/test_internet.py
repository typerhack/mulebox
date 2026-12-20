"""The internet report as every part reads it (common/internet.py, M33.16)."""

from mulebox.common import internet


def host(name, ok, since=100.0):
    return {"host": name, "use": "other", "ok": ok, "since": since}


def test_the_state_of_a_set_of_hosts_and_since_when():
    assert internet.summary([]) == ("unknown", None)
    assert internet.summary([host("a", None)]) == ("unknown", None)
    assert internet.summary([host("a", True, 10), host("b", True, 20)]) == ("connected", 20)
    assert internet.summary([host("a", False, 10), host("b", False, 20)]) == ("out", 20)
    assert internet.summary([host("a", False, 10), host("b", True, 5), host("c", False, 30)]) \
        == ("partly", 10)


def test_sentences_for_what_is_wrong_and_nothing_else():
    out = {"state": "out", "since": None, "hosts": [host("a.example", False), host("b.example", False)]}
    assert internet.sentence("build-1", out).endswith(
        "; tried a.example, b.example, none answered")
    part = {"state": "partly", "since": None,
            "hosts": [host("a.example", False), host("b.example", True)]}
    assert internet.sentence("build-1", part).startswith("build-1 does not reach a.example since")
    assert internet.sentence("build-1", {**part, "stale": True}) is None
    assert internet.sentence("build-1", {"state": "connected", "hosts": []}) is None
    assert internet.sentence("build-1", None) is None


def test_a_report_is_cleaned_and_a_broken_one_dropped():
    assert internet.checked("out") is None and internet.checked({"state": "x"}) is None
    found = internet.checked({"state": "partly", "round": True, "checked_at": "x",
                              "hosts": [{"host": "a.example", "use": "pypi", "ok": "yes",
                                         "error": "e" * 500}]})
    assert found["round"] == 0 and found["checked_at"] is None
    assert found["hosts"][0]["ok"] is None and len(found["hosts"][0]["error"]) == 120
    assert internet.stale(found, 0) and not internet.stale({"checked_at": 10}, 50)


def test_a_malformed_report_never_raises_and_its_bad_fields_are_dropped():
    assert internet.checked({"state": "out", "hosts": 3})["hosts"] == []
    assert internet.checked({"state": "out", "hosts": [{"host": "a.example", "use": ["x"]}]})[
        "hosts"][0]["use"] == "other"
    assert internet.checked({"state": "out", "round": -2, "answers": "x", "boot": [1]}) \
        == {"state": "out", "since": None, "checked_at": None, "round": 0, "answers": 0,
            "boot": None, "every_s": None, "hosts": []}
    assert internet.checked({"state": ["out"]}) is None  # unhashable: dropped, not raised
