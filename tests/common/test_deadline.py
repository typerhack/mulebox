"""One deadline for several calls: each takes the smaller of its own limit and what is left."""

from mulebox.common.deadline import UNBOUNDED, Deadline


def test_a_call_gets_its_own_limit_or_what_is_left():
    now = [100.0]
    deadline = Deadline(30, clock=lambda: now[0])
    assert deadline.bounded and deadline.left(60) == 30 and deadline.left(10) == 10
    now[0] = 125.0
    assert deadline.left(60) == 5 and not deadline.passed()
    now[0] = 131.0
    assert deadline.left(60) < 0 and deadline.passed()


def test_no_budget_keeps_every_limit():
    assert UNBOUNDED.left(60) == 60 and not UNBOUNDED.passed() and not UNBOUNDED.bounded
