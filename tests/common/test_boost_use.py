"""Whether a boosted job is short of CPU, in `mulebox status`'s words (M16.14)."""

from mulebox.client import attention
from mulebox.common import boost_use


def body(boost, waiting):
    return {"job_id": "j1", "boost": boost, "activity": {"elapsed_s": 60, "cpu_waiting_pct": waiting}}


def test_a_boosted_job_waiting_under_ten_percent_uses_what_it_asks():
    assert boost_use.using_what_it_asks(1, 9.9)
    assert not boost_use.using_what_it_asks(1, 10.0)
    assert not boost_use.using_what_it_asks(0, 0.0)
    assert not boost_use.using_what_it_asks(1, None)  # an older worker: nothing said
    assert not boost_use.using_what_it_asks(1, True)


def test_status_says_it_in_the_cards_words():
    assert boost_use.status_line(body(1, 0.2)) == (
        "  Boosted, using what it asks: never waited for a core in the last 10 s")
    assert boost_use.status_line(body(1, 4.4)) == (
        "  Boosted, using what it asks: waited for a core 4% of the last 10 s")
    assert boost_use.status_line(body(1, 30.0)) is None
    assert boost_use.status_line({"job_id": "j1", "boost": 1}) is None


def test_status_lines_carry_the_wait_and_the_boosted_line():
    lines = attention.status_lines(body(1, 3.0))
    assert "waiting for a core 3% of the time" in lines[0]
    assert lines[1].startswith("  Boosted, using what it asks")
    assert len(attention.status_lines(body(0, 3.0))) == 1


def test_a_card_redraws_when_its_wait_crosses_the_line():
    from mulebox.common.view_marks import doing_mark

    def mark(waiting):
        return doing_mark({"doing": {"stage": "command", "cpu_pct": 40, "cpu_waiting_pct": waiting}})

    assert mark(9.0) != mark(30.0)
    assert mark(None) != mark(1.0)


def test_the_wait_is_marked_as_the_line_words_it():
    from mulebox.common.view_marks import doing_mark

    def mark(waiting):
        return doing_mark({"doing": {"stage": "command", "cpu_pct": 40, "cpu_waiting_pct": waiting}})

    assert boost_use.shown(0.3) == "never" and boost_use.shown(9.4) == "9"
    assert boost_use.shown(12.0) == "short" and boost_use.shown(None) is None
    assert mark(0.2) == mark(0.9)
    assert mark(0.2) != mark(9.0)  # "never waited" would stay on the card otherwise
    assert mark(30.0) == mark(60.0)


def test_a_whole_percent_rounds_halves_up_as_the_card_does():
    assert boost_use.waited_text(2.5) == "waited for a core 3% of the last 10 s"
