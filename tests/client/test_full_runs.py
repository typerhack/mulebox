"""A related run counted from the branch's last full run (client/full_runs.py, M34.10)."""

import argparse
import json
import os
import stat

import pytest

from mulebox.client import checkout_tree, full_runs, related, related_run
from mulebox.common.config import ProjectConfig
from mulebox.common.config_jobs import JobOptions
from mulebox.common.errors import MuleboxError

from .conftest import git, write

FULL_WHEN = ("migrations/**",)
PROJECT = ProjectConfig(project="example-app",
                        jobs={"check": "pnpm check", "lint": "eslint .",
                              "related": "vitest related --run {files}"},
                        job_options={"related": JobOptions(narrows="check", full_when=FULL_WHEN)})
PASSED = {"state": "finished", "outcome": "passed", "exit_code": 0}
FAILED = {"state": "finished", "outcome": "failed", "exit_code": 1, "tests": {"ran": 12}}


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    return tmp_path / "home"


@pytest.fixture
def repo(make_repo):
    """A branch whose migration, changed at its start, rules a run from the merge base out."""
    repo = make_repo(tracked={"src/a.ts": "a\n", "src/b.ts": "b\n", "migrations/1.sql": "1\n",
                              "package.json": '{"name": "x", "version": "1.0.0"}'})
    git(repo, "checkout", "-q", "-b", "work")
    write(repo, {"migrations/1.sql": "2\n"})
    return repo


def files(repo):
    return checkout_tree.collect(repo).entries


def remember(repo, job_id="job-1", job="check", branch="work"):
    full_runs.remember(PROJECT, job, branch, job_id, files(repo))


def latest(states):
    def ask(job_id):
        if job_id not in states:
            raise MuleboxError("no such job")
        return states[job_id]
    return full_runs.latest("example-app", "check", "work", ask)


def since(repo, ignore=()):
    return related.since_run(repo, latest({"job-1": PASSED}).files, (), ignore, FULL_WHEN)


def test_only_what_changed_since_the_full_run_counts(repo):
    remember(repo)
    assert since(repo) == related.Change(())
    write(repo, {"src/a.ts": "a2\n", "src/new.ts": "n\n"})
    assert since(repo) == related.Change(("src/a.ts", "src/new.ts"))
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "a commit changes nothing here")
    assert since(repo) == related.Change(("src/a.ts", "src/new.ts"))


def test_the_rules_of_the_full_job_hold_since_then_too(repo):
    remember(repo)
    write(repo, {"migrations/1.sql": "3\n"})
    assert "migrations/1.sql" in since(repo).full_why
    write(repo, {"migrations/1.sql": "2\n"})
    (repo / "src/b.ts").unlink()
    assert "deleted or renamed: src/b.ts" in since(repo).full_why


def test_an_ignored_path_and_a_version_bump_are_no_change(repo):
    write(repo, {"LOG.md": "1\n"})
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "work")
    remember(repo)
    write(repo, {"LOG.md": "2\n", "package.json": '{"name": "x", "version": "1.0.1"}'})
    assert since(repo, ignore=("LOG.md",)) == related.Change(())
    write(repo, {"package.json": '{"name": "y", "version": "1.0.1"}'})
    assert "package.json" in since(repo).full_why


def test_the_newest_run_that_tested_its_files_is_taken(repo):
    for n, job_id in enumerate(("job-1", "job-2", "job-3")):
        remember(repo, job_id)
        path = next(full_runs._folder().glob(f"*-{job_id}.json.gz"))
        os.utime(path, (path.stat().st_mtime + n, path.stat().st_mtime + n))
    states = {"job-1": PASSED, "job-2": FAILED, "job-3": {"state": "running"}}
    assert (latest(states).job_id, latest(states).passed) == ("job-2", False)
    for untested in ({**FAILED, "tests": {}}, {**FAILED, "exit_code": None}, None,
                     {"state": "finished", "outcome": "cancelled", "exit_code": None}):
        assert latest({**states, "job-2": untested or {"state": "queued"}}).job_id == "job-1"
    assert latest({}) is None


def test_only_a_narrowed_job_of_a_real_branch_is_kept_and_privately(repo, home):
    remember(repo, job="lint")
    remember(repo, branch="HEAD")
    assert not (home / ".mulebox").exists()
    for n in range(5):
        remember(repo, f"job-{n}")
    kept = list(full_runs._folder().iterdir())
    assert len(kept) == full_runs.KEEP
    assert {stat.S_IMODE(path.stat().st_mode) for path in kept} == {0o600}


def test_a_broken_record_is_as_none(repo):
    remember(repo)
    path = next(full_runs._folder().iterdir())
    for broken in (b"not gzip", path.read_bytes()[:10] + b"\xff" * 40):
        path.write_bytes(broken)
        assert latest({"job-1": PASSED}) is None
    assert full_runs.after_failure("job-1", FAILED) is None


def test_a_record_out_of_date_is_not_taken_and_goes(repo):
    remember(repo)
    path = next(full_runs._folder().iterdir())
    os.utime(path, (1, 1))
    assert latest({"job-1": PASSED}) is None and not path.exists()


def test_a_record_another_agent_removes_meanwhile_is_passed_over(repo, monkeypatch):
    remember(repo)
    gone = full_runs._folder() / "gone.json.gz"
    kept = list(full_runs._folder().iterdir())
    monkeypatch.setattr(full_runs.Path, "glob", lambda self, pattern: iter([gone, *kept]))
    assert latest({"job-1": PASSED}).job_id == "job-1"


def test_a_partial_clone_is_never_asked_for_an_old_file(repo):
    remember(repo)
    write(repo, {"package.json": '{"name": "x", "version": "1.0.1"}'})
    assert since(repo) == related.Change(())
    git(repo, "config", "remote.origin.promisor", "true")
    assert "package.json" in since(repo).full_why


def test_a_version_bump_with_a_new_mode_is_a_change(repo):
    remember(repo)
    write(repo, {"package.json": '{"name": "x", "version": "1.0.1"}'})
    (repo / "package.json").chmod(0o755)
    assert "package.json" in since(repo).full_why


def test_a_failed_full_run_names_the_related_job(repo):
    remember(repo)
    assert "`mulebox check related`" in full_runs.after_failure("job-1", FAILED)
    assert full_runs.after_failure("job-1", PASSED) is None
    assert full_runs.after_failure("job-1", {**FAILED, "tests": {}}) is None
    assert full_runs.after_failure("job-other", FAILED) is None


def test_the_command_counts_from_the_last_full_run_and_says_so(repo, monkeypatch, capsys):
    remember(repo)
    write(repo, {"src/a.ts": "a2\n"})
    ran = []

    class Node:
        def call(self, message):
            assert message.body == {"job_id": "job-1"}
            return argparse.Namespace(body=FAILED)

    monkeypatch.setattr(related_run, "standard", lambda *a: False)
    monkeypatch.setattr(related_run, "run_job",
                        lambda project, name, *a, **k: ran.append(project.jobs[name]) or 0)
    args = argparse.Namespace(job="related", code=None, detach=False, on=None, keep=[])
    code = related_run.check(args, PROJECT, repo, PROJECT.job_options["related"],
                             lambda: pytest.fail("ran in full"), lambda **k: Node())
    assert code == 0 and ran == ["vitest related --run src/a.ts"]
    assert "1 changed file since the full check job-1, which failed" in capsys.readouterr().err


def test_a_record_holds_no_content(repo):
    import gzip
    remember(repo)
    data = json.loads(gzip.decompress(next(full_runs._folder().iterdir()).read_bytes()))
    mode, oid = data["files"]["src/a.ts"]
    assert mode == "100644" and oid == git(repo, "hash-object", "src/a.ts").strip()
