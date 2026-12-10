"""A workflow's jobs and GitHub's time limit on them (M16.12), and how mulebox says it."""

import pytest

from mulebox.common import gh_clock, workflow_jobs
from mulebox.runners import hooks

WORKFLOW = """
name: CI
on: [push]
jobs:
  test:
    runs-on: [self-hosted, mulebox]
    timeout-minutes: 30
    steps:
      - run: make test
        timeout-minutes: 20
  lint:
    runs-on: ubuntu-latest
    timeout-minutes: 5
  build:
    runs-on: {group: home, labels: [Mulebox]}
  matrix:
    runs-on: mulebox
    timeout-minutes: ${{ matrix.minutes }}
  long:
    runs-on: self-hosted
    timeout-minutes: 600
  called:
    uses: ./.github/workflows/reusable.yml
"""


def test_each_job_with_its_labels_and_limits():
    jobs = workflow_jobs.parse(WORKFLOW)
    assert sorted(jobs) == ["build", "called", "lint", "long", "matrix", "test"]
    assert jobs["test"].labels == ("self-hosted", "mulebox") and jobs["test"].timeout == 30
    assert jobs["test"].step_limits == 1
    assert jobs["build"].labels == ("Mulebox",) and jobs["build"].timeout is None


def test_what_github_gives_each_job():
    jobs = workflow_jobs.parse(WORKFLOW)
    assert workflow_jobs.limit_min(jobs["test"]) == 30
    assert workflow_jobs.limit_min(jobs["build"]) == workflow_jobs.GITHUB_DEFAULT_MIN
    assert workflow_jobs.limit_min(jobs["matrix"]) is None  # an expression: only GitHub knows
    assert workflow_jobs.limit_min(jobs["called"]) is None


def test_only_a_limit_under_the_default_on_mulebox_runners_is_tight():
    jobs = workflow_jobs.parse(WORKFLOW)
    assert [key for key, job in jobs.items() if workflow_jobs.tight(job)] == ["test"]
    assert workflow_jobs.on_mulebox(jobs["build"])  # labels are not case-sensitive on GitHub
    assert not workflow_jobs.on_mulebox(jobs["lint"])


@pytest.mark.parametrize("text", ["", "jobs: [1, 2]", "a: b: c", "- just\n- a list", "\t:"])
def test_anything_else_has_no_jobs(text):
    assert workflow_jobs.parse(text) == {}


def test_yaml_tags_are_refused_not_run():
    assert workflow_jobs.parse("jobs: !!python/object/apply:os.system ['true']") == {}


def test_the_note_names_the_limit_when_known():
    assert gh_clock.note(30, 125) == ("GitHub's time limit counts this wait: timeout-minutes 30 "
                                      "for this job, 2m 05s of it waited so far")
    assert gh_clock.note(None).endswith("the job's timeout-minutes (360 unless its workflow "
                                        "sets one)")
    assert "limits on steps do not count the wait" in gh_clock.hook_line(30)


def test_the_wait_said_is_the_hooks_own():
    assert gh_clock.HOOK_WAIT_MIN == hooks.DEFAULT_TIMEOUT_MIN


def test_the_fix_names_the_nodes_own_wait_not_a_fixed_maximum():
    assert "the runner's MULEBOX_HOOK_TIMEOUT_MIN, 120 minutes unless the node sets it" \
        in gh_clock.FIX
    assert "up to 120" not in gh_clock.FIX


def test_deep_nesting_or_odd_numbers_give_no_jobs_or_no_limit():
    assert workflow_jobs.parse("jobs: " + "[" * 5000 + "]" * 5000) == {}
    found = workflow_jobs.parse("jobs:\n  t:\n    runs-on: mulebox\n    timeout-minutes: .inf\n")
    assert workflow_jobs.limit_min(found["t"]) is None and not workflow_jobs.tight(found["t"])


def test_aliases_are_not_expanded():
    laughs = "a: &a [x, x, x, x, x, x, x, x, x]\n" + "".join(
        f"{n}: &{n} [*{p}, *{p}, *{p}, *{p}, *{p}, *{p}, *{p}, *{p}, *{p}]\n"
        for p, n in zip("abcdefgh", "bcdefghi")) + "jobs: {t: {runs-on: mulebox, x: *i}}\n"
    assert workflow_jobs.parse(laughs) == {}


def test_an_integer_too_large_for_a_float_is_no_limit():
    found = workflow_jobs.parse("jobs:\n  t:\n    runs-on: mulebox\n    timeout-minutes: "
                                + "9" * 400 + "\n")
    assert workflow_jobs.limit_min(found["t"]) is None and not workflow_jobs.tight(found["t"])
