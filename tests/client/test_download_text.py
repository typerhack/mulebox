"""A download as `mulebox status` says it, and as a card's fingerprint sees it change."""

from mulebox.client.attention import activity_text, download_text, status_lines
from mulebox.common import status, view_marks

CACHE = {"what": "cache", "name": "pip cache", "step": "Run actions/setup-python@6d4fd22",
         "done_bytes": 1418315, "total_bytes": 9806923, "rate_bytes_s": 104857.6, "as_of_s": 75.0,
         "net_bytes_s": 614400.0, "net_scope": "job", "waiting_on_network": True,
         "quiet_s": 95.0, "stalled": True}


def test_status_says_what_is_downloading_how_far_and_that_it_waits_on_the_network():
    lines = status_lines({"job_id": "job-1", "activity": {"elapsed_s": 300.0, "download": CACHE}})
    assert lines[0].endswith(
        "downloading pip cache: 1.4 MB of 9.8 MB (14%) at 104.9 KB/s, as printed 1m 15s ago, "
        "network 614.4 KB/s (its own), waiting on the network, stalled: no byte for 1m 35s")


def test_a_download_with_only_a_name_and_a_size_says_so():
    text = activity_text({"download": {"what": "package", "name": "torch.whl",
                                       "total_bytes": 906_400_000, "net_bytes_s": 2048.0,
                                       "net_scope": "machine"}})
    assert text == "downloading torch.whl (906.4 MB), network 2.0 KB/s (the machine's)"
    assert activity_text({"download": {"what": "network", "waiting_on_network": True}}) == (
        "downloading, by its own traffic, waiting on the network")


def test_a_cards_fingerprint_follows_the_download_in_steps():
    def card(**download):
        return [{"job_id": "job-1", "state": "running", "doing": {"download": {**CACHE, **download}}}]

    same = view_marks.fingerprint(card(done_bytes=1418315))
    assert view_marks.fingerprint(card(done_bytes=1418315 + 1000)) == same  # under 5 % more
    assert view_marks.fingerprint(card(done_bytes=5612619)) != same
    assert view_marks.fingerprint(card(done_bytes=1418315, stalled=False)) != same
    assert view_marks.fingerprint(card(done_bytes=1418315, rate_bytes_s=1.0)) == same
    assert view_marks.download_mark({"what": "image", "done_bytes": 9 * 1024 * 1024}) == (
        "image", None, 2, None, None)
    assert view_marks.download_mark(None) is None


def test_a_waiting_row_moves_with_its_download_and_a_silent_step_says_it_goes_on():
    def row(state="downloading", **download):
        return [{"job_id": "job-1", "state": "queued", "ahead": {"state": state, "download": download or None}}]

    images = view_marks.fingerprint(row(what="image", done_bytes=2 ** 20))
    assert view_marks.fingerprint(row(what="image", done_bytes=2 ** 20 + 1000)) == images
    assert view_marks.fingerprint(row(what="image", done_bytes=2 ** 24)) != images
    silent = {"what": "step", "last_line": "Fetching the list", "quiet_s": 125.0}
    step = view_marks.fingerprint(row(**silent))
    assert view_marks.fingerprint(row(**{**silent, "quiet_s": 130.0})) == step
    assert view_marks.fingerprint(row(**{**silent, "quiet_s": 160.0})) != step
    assert view_marks.fingerprint(row(**{**silent, "last_line": "Done"})) != step
    assert view_marks.fingerprint(row("ready")) != view_marks.fingerprint(row())
    assert download_text(silent) == ("going on, its step gives no amount; last output 2m 05s ago: "
                                     "Fetching the list")
    assert download_text({"what": "step", "quiet_s": 3.0}) == "going on, its step gives no amount"
