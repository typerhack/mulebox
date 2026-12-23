"""`mulebox check related`: the tests a change touches, or the full job (client/related_run.py)."""

import argparse
import inspect

import pytest

from mulebox.client import related, related_run
from mulebox.client.remote import CoordinatorError
from mulebox.common.config import ProjectConfig
from mulebox.common.config_jobs import JobOptions

REAL_RUN_JOB = inspect.signature(related_run.run_job)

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
        REAL_RUN_JOB.bind(project, name, root, remote, **kw)  # an argument it lacks fails here too
        calls.append((project.jobs[name], kw))
        return 0

    monkeypatch.setattr(related_run, "run_job", run_job)
    return calls


def check(monkeypatch, change, given=None, full=None, mode="smart"):
    monkeypatch.setattr(related, "changes", lambda *a, **k: change)
    monkeypatch.setattr(related_run, "standard", lambda project, connect: mode == "standard")
    fulls = []
    code = related_run.check(given or args(), PROJECT, None, OPTIONS,
                             full or (lambda: fulls.append(1) or 7), lambda **k: "remote")
    return code, fulls


def test_the_changed_files_run_marked_related(monkeypatch, ran, capsys):
    code, fulls = check(monkeypatch, related.Change(("src/a.ts", "src/b c.ts")))
    assert code == 0 and not fulls
    [(command, kw)] = ran
    assert command == "vitest related --run src/a.ts 'src/b c.ts'"
    assert kw["extra"] == {"scope": "related", "narrows": "check"} and kw["again"] is True
    assert kw["where"] == {}
    assert "never a pass of `check`" in capsys.readouterr().err


def test_a_node_picked_for_a_related_run_goes_with_it(monkeypatch, ran):
    check(monkeypatch, related.Change(("a.ts",)), args(on="build-2", why="it has the browsers"))
    where = ran[0][1]["where"]
    assert (where["on"], where["why"]) == ("build-2", "it has the browsers")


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


def test_a_project_set_to_standard_runs_the_full_job(monkeypatch, ran, capsys):
    code, fulls = check(monkeypatch, related.Change(("src/a.ts",)), mode="standard")
    assert code == 7 and fulls == [1] and not ran
    assert "set to standard" in capsys.readouterr().err


def test_standard_is_read_from_the_node_and_an_error_leaves_related_on():
    from mulebox.common.errors import MuleboxError

    class Node:
        def __init__(self, reply=None):
            self.reply = reply

        def call(self, message):
            assert message.body == {"project": "example-app"}
            if self.reply is None:
                raise MuleboxError("unknown message")
            return argparse.Namespace(body=self.reply)

    assert related_run.standard("example-app", lambda: Node({"mode": "standard"})) is True
    assert related_run.standard("example-app", lambda: Node({"mode": "smart"})) is False
    assert related_run.standard("example-app", lambda: Node()) is False
