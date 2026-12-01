"""The newest release on PyPI (common/latest_release.py), never asked for real in tests."""

from mulebox.common import latest_release


def test_it_reads_pypis_json():
    assert latest_release.latest(lambda url, t: b'{"info": {"version": "1.55.2"}}') == "1.55.2"


def test_it_tolerates_no_network_and_a_bad_answer():
    def down(url, t):
        raise OSError("offline")
    assert latest_release.latest(down) is None
    assert latest_release.latest(lambda url, t: b"not json") is None
    assert latest_release.latest(lambda url, t: b'{"info": {}}') is None
