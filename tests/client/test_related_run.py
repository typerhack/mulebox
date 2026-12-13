"""`mulebox check related`: the tests a change touches, or the full job (client/related_run.py)."""

import argparse

import pytest

from mulebox.client import related, related_run
from mulebox.client.remote import CoordinatorError
from mulebox.common.config import ProjectConfig
from mulebox.common.config_jobs import JobOptions

OPTIONS = JobOptions(narrows="check", full_when=("migrations/**",))
PROJECT = ProjectConfig(project="example-app", jobs={"check": "pnpm check",
                                                     "related": "vitest related --run {files}"},
                        job_options={"related": OPTIONS})


def args(**extra):
    base = dict(job="related", code=None, detach=False, on=None, keep=[], shard=None,
                from_stage=None, fewer_tests=None)
    return argparse.Namespace(**{**base, **extra})


@pytest.fixture
def ran(monkeypatch):
    calls = []

    def run_job(project, name, root, remote, **kw):
        calls.append((project.jobs[name], kw))
        return 0

    monkeypatch.setattr(related_run, "run_job", run_job)
    return calls


def check(monkeypatch, change, given=None, full=None):
    monkeypatch.setattr(related, "changes", lambda *a, **k: change)
    fulls = []
    code = related_run.check(given or args(), PROJECT, None, OPTIONS,
                             full or (lambda: fulls.append(1) or 7), lambda **k: "remote")
    return code, fulls


def test_the_changed_files_run_marked_related(monkeypatch, ran, capsys):
    code, fulls = check(monkeypatch, related.Change(("src/a.ts", "src/b c.ts")))
    assert code == 0 and not fulls
    [(command, kw)] = ran
    assert command == "vitest related --run src/a.ts 'src/b c.ts'"
    assert kw["extra"] == {"scope": "related"} and kw["again"] is True
    assert "never a pass of `check`" in capsys.readouterr().err


def test_in_doubt_the_full_job_runs_and_says_why(monkeypatch, ran, capsys):
    code, fulls = check(monkeypatch, related.Change(("pnpm-lock.yaml",), "pnpm-lock.yaml "
                                                    "changed, which can reach every test"))
    assert code == 7 and fulls == [1] and not ran
    assert "running the full `check` instead of `related`: pnpm-lock.yaml" in (
        capsys.readouterr().err)


def test_nothing_changed_runs_nothing_and_says_so(monkeypatch, ran, capsys):
    code, fulls = check(monkeypatch, related.Change(()))
    assert code == 0 and not fulls and not ran
    assert "nothing was run" in capsys.readouterr().err


def test_flags_of_the_full_job_run_the_full_job(monkeypatch, ran):
    code, fulls = check(monkeypatch, related.Change(("a.ts",)), args(fewer_tests="why"))
    assert fulls == [1] and not ran


def test_a_node_that_does_not_keep_it_apart_gets_the_full_job(monkeypatch, capsys):
    def too_old(*a, **k):
        raise CoordinatorError("too old", error_code="node.too_old")

    monkeypatch.setattr(related_run, "run_job", too_old)
    code, fulls = check(monkeypatch, related.Change(("a.ts",)))
    assert code == 7 and fulls == [1]
    assert "does not keep related runs apart" in capsys.readouterr().err
