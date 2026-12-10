"""The job-started hook reads the run's own `timeout-minutes` from its runner's own earlier
checkout (M16.12), and nowhere else; whatever goes wrong gives no limit, never an error."""

import json
import subprocess

import pytest

from mulebox.common import workflow_jobs
from mulebox.runners import job_timeout, layout
from mulebox.worker.paths import NodePaths

FILE = ".github/workflows/ci.yml"
TEXT = "jobs:\n  test:\n    runs-on: mulebox\n    timeout-minutes: 30\n  other:\n    runs-on: mulebox\n"
RUNNER = "build-1-example-app"


def _git(folder, *argv):
    return subprocess.run(["git", "-C", str(folder), *argv], check=True, capture_output=True,
                          text=True).stdout.strip()


def _commit(folder, text=TEXT):
    (folder / ".github" / "workflows").mkdir(parents=True, exist_ok=True)
    (folder / FILE).write_text(text)
    _git(folder, "add", ".")
    _git(folder, "-c", "user.name=alice", "-c", "user.email=alice@example.com", "commit", "-qm",
         "x")
    return _git(folder, "rev-parse", "HEAD")


@pytest.fixture
def paths(tmp_path):
    roots = {}
    for key in ("jobs", "cache", "staging", "runners"):
        (tmp_path / key).mkdir()
        roots[key] = str(tmp_path / key)
    return NodePaths.from_config(roots)


def _repo(paths, runner=RUNNER):
    folder = paths.runners / runner / "_work" / "example-app" / "example-app"
    folder.mkdir(parents=True)
    _git(folder, "init", "-q")
    return folder


@pytest.fixture
def checkout(paths):
    """An earlier run's checkout in this runner's work folder, holding the workflow at a commit."""
    folder = _repo(paths)
    return folder, _commit(folder)


def env(sha, job="test", **extra):
    return {"GITHUB_WORKFLOW_REF": f"example-org/example-app/{FILE}@refs/heads/main",
            "GITHUB_WORKFLOW_SHA": sha, "GITHUB_JOB": job, "RUNNER_NAME": RUNNER,
            "GITHUB_REPOSITORY": "example-org/example-app", **extra}


def test_the_runs_own_limit_from_its_commit(checkout, paths):
    _, sha = checkout
    assert job_timeout.read(env(sha), paths) == 30
    assert job_timeout.read(env(sha, "other"), paths) == 360  # GitHub's default
    assert job_timeout.read(env(sha, "missing"), paths) is None


def test_a_commit_the_checkout_lacks_is_unknown(checkout, paths):
    assert job_timeout.read(env("b" * 40), paths) is None


def test_the_folder_is_the_runners_own_never_one_the_job_names(checkout, paths):
    _, sha = checkout
    other = _repo(paths, "build-1-other")
    other_sha = _commit(other, TEXT.replace("30", "45"))
    said = env(other_sha, GITHUB_WORKSPACE=str(other))  # a workspace named by the job
    assert job_timeout.read(said, paths) is None  # this runner's checkout lacks that commit
    assert job_timeout.read(env(sha, RUNNER_NAME="build-1-other"), paths) is None


def test_an_isolated_runner_is_never_read(checkout, paths):
    _, sha = checkout
    (paths.runners / RUNNER / layout.META_FILE).write_text(json.dumps({"isolated": True}))
    calls = []
    assert job_timeout.read(env(sha), paths, run=lambda argv, n: calls.append(argv)) is None
    assert calls == []


def test_a_git_pointer_alternates_or_a_link_are_refused(checkout, paths, tmp_path):
    folder, sha = checkout
    (folder / ".git" / "objects" / "info").mkdir(parents=True, exist_ok=True)
    (folder / ".git" / "objects" / "info" / "alternates").write_text(str(tmp_path) + "\n")
    assert job_timeout.read(env(sha), paths) is None
    (folder / ".git" / "objects" / "info" / "alternates").unlink()
    real = folder / ".git"
    real.rename(tmp_path / "elsewhere.git")
    (folder / ".git").write_text(f"gitdir: {tmp_path / 'elsewhere.git'}\n")
    assert job_timeout.read(env(sha), paths) is None
    (folder / ".git").unlink()
    (folder / ".git").symlink_to(tmp_path / "elsewhere.git")
    assert job_timeout.read(env(sha), paths) is None


def test_a_link_on_the_way_is_refused(paths, tmp_path):
    outside = tmp_path / "outside" / "example-app"
    outside.mkdir(parents=True)
    _git(outside, "init", "-q")
    sha = _commit(outside)
    work = paths.runners / RUNNER / "_work" / "example-app"
    work.mkdir(parents=True)
    (work / "example-app").symlink_to(outside)
    assert job_timeout.read(env(sha), paths) is None


def test_replace_refs_do_not_change_the_bytes(checkout, paths):
    folder, sha = checkout
    blob = _git(folder, "rev-parse", f"{sha}:{FILE}")
    fake = subprocess.run(["git", "-C", str(folder), "hash-object", "-w", "--stdin"],
                          input=TEXT.replace("30", "5"), capture_output=True, text=True,
                          check=True).stdout.strip()
    _git(folder, "replace", blob, fake)
    assert job_timeout.read(env(sha), paths) == 30


def test_a_large_blob_is_never_read(checkout, paths):
    _, sha = checkout
    seen = []

    def run(argv, limit):
        seen.append(argv)
        return str(job_timeout.MAX_BYTES + 1).encode()

    assert job_timeout.read(env(sha), paths, run=run) is None
    assert len(seen) == 1 and seen[0][-2] == "-s"


@pytest.mark.parametrize("ref", [
    "", "example-org/example-app/.github/workflows/../../x.yml@refs/heads/main",
    "example-org/example-app/other/ci.yml@refs/heads/main", f"example-org/example-app/{FILE}",
])
def test_a_workflow_ref_that_is_not_one_is_unknown(checkout, paths, ref):
    _, sha = checkout
    assert job_timeout.read({**env(sha), "GITHUB_WORKFLOW_REF": ref}, paths) is None


@pytest.mark.parametrize("text", [
    TEXT.replace("30", ".inf"), TEXT.replace("30", ".nan"), TEXT.replace("30", "-.inf"),
    "jobs: " + "[" * 5000 + "]" * 5000, "\udcff",
])
def test_nothing_in_the_file_can_stop_the_reservation(checkout, paths, text):
    _, sha = checkout
    blob = text.encode("utf-8", "surrogateescape")
    assert job_timeout.read(env(sha), paths, run=lambda argv, n: b"10" if "-s" in argv
                            else blob) in (None, 360)


def test_a_failing_lookup_gives_no_limit(checkout, paths):
    _, sha = checkout

    def boom(argv, limit):
        raise RuntimeError("unexpected")

    assert job_timeout.read(env(sha), paths, run=boom) is None


def test_infinite_or_not_a_number_is_no_limit():
    for value in (float("inf"), float("nan"), -1, 0, True, "30"):
        assert workflow_jobs.limit_min(workflow_jobs.WorkflowJob("x", (), value)) is None


def test_a_git_that_stalls_is_killed_at_the_deadline(monkeypatch):
    import time
    monkeypatch.setattr(job_timeout, "GIT_TIMEOUT_S", 0.5)
    start = time.monotonic()
    assert job_timeout._git(["sh", "-c", "sleep 30"], 10) is None
    assert job_timeout._git(["sh", "-c", "sleep 30 & exit 0"], 10) is None  # a child holds it
    assert time.monotonic() - start < 5
    assert job_timeout._git(["sh", "-c", "yes"], 10) is None  # more than the bound
    assert job_timeout._git(["sh", "-c", "printf 12"], 10) == b"12"


def test_the_callers_git_variables_are_dropped(checkout, paths, monkeypatch, tmp_path):
    _, sha = checkout
    monkeypatch.setenv("GIT_OBJECT_DIRECTORY", str(tmp_path))
    monkeypatch.setenv("GIT_DIR", str(tmp_path))
    assert not any(k in job_timeout._clean_env() for k in ("GIT_OBJECT_DIRECTORY", "GIT_DIR"))
    assert job_timeout.read(env(sha), paths) == 30


@pytest.mark.parametrize("make", ["commondir", "objects-link", "refs-link", "loose-link"])
def test_a_git_that_reaches_outside_is_refused(checkout, paths, tmp_path, make):
    folder, sha = checkout
    git = folder / ".git"
    if make == "commondir":
        (git / "commondir").write_text(str(tmp_path) + "\n")
    elif make == "loose-link":
        (git / "objects" / "zz").symlink_to(tmp_path)
    else:
        name = "objects" if make == "objects-link" else "refs"
        (git / name).rename(tmp_path / name)
        (git / name).symlink_to(tmp_path / name)
    assert job_timeout.read(env(sha), paths) is None
