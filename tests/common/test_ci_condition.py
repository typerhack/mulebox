"""Whether a step's `if:` was false on the node's answer alone (common/ci_condition.py, M34.8)."""

import time

import pytest

from mulebox.common.ci_condition import skipped_on, skips_on

IF = "(success() && (steps.ask.outputs.passed != 'true'))"
BOTH = "(success() && (steps.scope.outputs.docs_only != 'true') && (steps.ask.outputs.passed != 'true'))"


@pytest.mark.parametrize("condition", [
    IF, "steps.ask.outputs.passed != 'true'", "'true' != steps.ask.outputs.passed",
    "!cancelled() && steps.ask.outputs.passed == 'false'", "always() && ('false' == steps.ask.outputs.passed)",
    "(success() && (steps.ask.outputs.passed != 'TRUE'))",
])
def test_the_shapes_that_skip_on_a_yes(condition):
    assert skips_on(condition) == "ask"


@pytest.mark.parametrize("condition", [
    None, "", "success()", "failure()",
    "steps.ask.outputs.passed == 'true'",                       # runs on a yes
    "steps.ask.outputs.passed == 'true' && false",
    "steps.ask.outputs.passed != 'true' && false",              # false alone skips it
    "steps.ask.outputs.passed != 'true' || github.event_name == 'push'",
    "!steps.ask.outputs.passed",                                # 'true' and 'false' are both true
    "steps.ask.outputs.passed != 'true' && steps.other.outputs.passed != 'true'",
    "needs.mulebox-gate.outputs.passed != 'true'",              # another job's answer
    "success() && contains(github.ref, 'steps.ask.outputs.passed != ''true''')",
    "steps.ask.outputs.passed != 'true' ... cut",
])
def test_anything_else_is_not_counted(condition):
    assert skips_on(condition) is None


@pytest.mark.parametrize(("written", "expanded"), [
    (IF, "(true && ('true' != 'true'))"),
    (BOTH, "(true && ('false' != 'true') && ('true' != 'true'))"),
    (BOTH, "(true && ('' != 'true') && ('true' != 'true'))"),
    ("steps.scope.outputs.code == 'TRUE' && !cancelled() && 'false' == steps.ask.outputs.passed",
     "('true' == 'TRUE') && !false && ('false' == 'true')"),
    ("contains(github.ref, 'x') && steps.ask.outputs.passed == 'false'", "true && ('true' == 'false')"),
    ("github.head_ref != 'a' && steps.ask.outputs.passed != 'true'", "('it''s && (b' != 'a') && ('true' != 'true')"),
])
def test_the_answer_alone_was_false(written, expanded):
    assert skipped_on(written, expanded) == "ask"


@pytest.mark.parametrize(("written", "expanded"), [
    (BOTH, ""),
    (BOTH, "(true && ('true' != 'true') && (steps['ask']['outputs']['passed'] != 'true'))"),  # the docs term
    (BOTH, "(false && (steps['scope']['outputs']['docs_only'] != 'true') && (steps['ask']['outputs']['passed'] != 'true'))"),
    ("steps.ask.outputs.passed != 'true' && steps.scope.outputs.docs_only != 'true'",
     "('true' != 'true') && (steps['scope']['outputs']['docs_only'] != 'true')"),  # never read: not known
    (BOTH, "(true && ('false' != 'true') && ('false' != 'true'))"),
    (BOTH, "(true && ('false' != 'true') && ('***' != '***'))"),                   # a secret's mask
    ("github.actor == 'a' && steps.ask.outputs.passed != 'true'", "('***' == '***') && ('true' != 'true')"),
    ("github.run_number > 5 && steps.ask.outputs.passed != 'true'", "(7 > 5) && ('true' != 'true')"),
    ("(github.ref == 'a' || true) && steps.ask.outputs.passed != 'true'", "(('b' == 'a') || true) && ('true' != 'true')"),
    ("steps.other.outputs.passed != 'true' && steps.ask.outputs.passed != 'true'", "('false' != 'true') && ('true' != 'true')"),
    ("steps.ask.outputs.skip != 'true'", "('true' != 'true')"),                    # not the node's answer
    (BOTH, "(true && ('false"),                                                    # a value of several lines
])
def test_anything_less_certain_is_not_counted_with_its_values_either(written, expanded):
    assert skipped_on(written, expanded) is None


@pytest.mark.parametrize(("written", "expanded"), [
    ("steps.ask.outputs.passed == 'true' && steps.ask.outputs.passed != 'true'", "('true' == 'true') && ('true' != 'true')"),
    ("steps.ASK.outputs.passed == 'true' && steps.ask.outputs.passed != 'true'", "('true' == 'true') && ('true' != 'true')"),
    ("steps['ask'].outputs.passed == 'true' && steps.ask.outputs.passed != 'true'", "('true' == 'true') && ('true' != 'true')"),
    ("steps.ask.outputs['passed'] == 'true' && steps.ask.outputs.passed != 'true'", "('true' == 'true') && ('true' != 'true')"),
    ("steps.ask.outputs.job != '' && steps.ask.outputs.passed != 'true'", "('7F3K2A' != '') && ('true' != 'true')"),
    ("contains(toJSON(steps), 'x') && steps.ask.outputs.passed != 'true'", "true && ('true' != 'true')"),
    ("contains(steps.*.outputs.passed, 'true') && steps.ask.outputs.passed != 'true'", "true && ('true' != 'true')"),
])
def test_a_condition_that_reads_the_answer_twice_may_be_false_either_way(written, expanded):
    assert skipped_on(written, expanded) is None


def test_another_step_and_the_word_in_a_text_are_no_second_reading():
    assert skipped_on("steps.build.outcome == 'success' && github.ref != 'steps.ask' && steps.ask.outputs.passed != 'true'",
                      "('success' == 'success') && ('main' != 'steps.ask') && ('true' != 'true')") == "ask"


def test_a_long_or_deep_condition_is_refused_fast():
    deep = "(" * 200_000 + "steps.ask.outputs.passed != 'true'" + ")" * 200_000
    quotes = "steps.ask.outputs.passed != 'true' && " + "'" * 400_001
    begun = time.perf_counter()
    assert skips_on(deep) is None and skipped_on(deep, deep) is None and skips_on(quotes) is None
    assert skips_on("(" * 60 + "steps.ask.outputs.passed != 'true'" + ")" * 60) is None  # deeper than GitHub takes
    assert time.perf_counter() - begun < 0.5
    assert skips_on("(" * 40 + "steps.ask.outputs.passed != 'true'" + ")" * 40) == "ask"
