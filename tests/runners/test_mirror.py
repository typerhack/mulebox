"""The node's checkout copy of a repository (M23.14), with real git against a local repository
standing in for GitHub: made whole or not at all, a job's commit fetched under a ref and checked
whole, one git at a time (the lock outliving its worker), refs pruned by when they were written,
no symlink followed, retired and swept, never touched in place."""

import fcntl
import os
import stat
import subprocess
import threading
import time

import pytest

from mulebox.runners import layout, mirror, mirror_git, mirror_lock
from mulebox.runners.mirror import BrokenCopy
from mulebox.runners.mirror_git import MirrorError

REPO = "example-org/example-app"


def git(cwd, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                          cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def commit(src, n):
    (src / "f.txt").write_text(f"change {n}\n" * 50)
    git(src, "add", "f.txt")
    git(src, "commit", "-q", "-m", f"c{n}")
    return git(src, "rev-parse", "HEAD")


@pytest.fixture
def src(tmp_path):
    folder = tmp_path / "src"
    folder.mkdir()
    git(folder, "init", "-q", "-b", "main")
    git(folder, "config", "uploadpack.allowAnySHA1InWant", "true")
    commit(folder, 0)
    return folder


def job_refs(copy):
    return git(copy, "for-each-ref", "--format=%(refname)", "refs/mulebox/").split()


def test_made_whole_bare_never_shallow_and_quiet(paths, src):
    gen = mirror.make(paths, REPO, source=str(src))
    copy = mirror.path(paths, REPO)
    assert copy == paths.runners / "_mirrors" / "example-org" / "example-app.git"
    assert mirror.generation(paths, copy) == gen
    assert git(copy, "rev-parse", "--is-bare-repository") == "true"
    assert not (copy / "shallow").exists()
    assert git(copy, "config", "gc.auto") == "0"
    assert git(copy, "config", "maintenance.auto") == "false"
    assert git(copy, "config", "transfer.fsckObjects") == "true"
    assert "extraheader" not in (copy / "config").read_text()  # no token ever written
    assert git(copy, "rev-parse", "refs/heads/main") == git(src, "rev-parse", "HEAD")
    packs = [p for p in (copy / "objects").rglob("*") if p.is_file()]
    assert packs and all(p.stat().st_mode & stat.S_IROTH for p in packs)  # the container reads
    assert mirror.make(paths, REPO, source=str(src)) == gen  # kept, not made again
    assert [p.name for p in copy.parent.iterdir() if p.name.startswith(".making-")] == []
    assert layout.runner_folders(paths) == []  # `_mirrors` is no runner


def test_a_failed_make_leaves_nothing(paths, tmp_path):
    with pytest.raises(MirrorError):
        mirror.make(paths, REPO, source=str(tmp_path / "nowhere"))
    assert mirror.generation(paths, mirror.path(paths, REPO)) is None
    assert [p.name for p in mirror.path(paths, REPO).parent.iterdir()
            if p.name.startswith(".making-")] == []


def test_a_copy_no_longer_wanted_is_never_put_in_place(paths, src):
    assert mirror.make(paths, REPO, source=str(src), wanted=lambda: False) is None
    assert mirror.generation(paths, mirror.path(paths, REPO)) is None
    assert [p.name for p in mirror.path(paths, REPO).parent.iterdir()
            if p.name.startswith(".making-")] == []


def test_job_commit_fetched_under_a_ref_then_had(paths, src):
    mirror.make(paths, REPO, source=str(src))
    copy = mirror.path(paths, REPO)
    sha = commit(src, 1)
    git(src, "commit", "-q", "--amend", "-m", "c1 amended")  # sha no longer on any branch
    assert mirror.fetch_commit(paths, REPO, sha, source=str(src)) is True
    [ref] = job_refs(copy)
    assert ref.endswith(f"-{sha}") and git(copy, "rev-parse", ref) == sha
    assert mirror.fetch_commit(paths, REPO, sha, source=str(src)) is False
    [again] = job_refs(copy)
    assert again > ref  # written anew, one ref per commit


def test_fetch_refuses_what_is_not_a_commit_id_a_missing_or_a_renewed_copy(paths, src):
    with pytest.raises(MirrorError, match="no copy"):
        mirror.fetch_commit(paths, REPO, "a" * 40, source=str(src))
    gen = mirror.make(paths, REPO, source=str(src))
    for bad in ("main", "a" * 39, "A" * 40, "--upload-pack=x" + "a" * 26, ""):
        with pytest.raises(MirrorError, match="commit id"):
            mirror.fetch_commit(paths, REPO, bad, source=str(src))
    with pytest.raises(MirrorError, match="renewed"):
        mirror.fetch_commit(paths, REPO, commit(src, 1), source=str(src), gen=gen + "x")


def test_a_copy_holding_a_commit_without_its_blobs_is_broken(paths, src):
    mirror.make(paths, REPO, source=str(src))
    copy = mirror.path(paths, REPO)
    sha = git(src, "rev-parse", "HEAD")
    blob = git(src, "rev-parse", "HEAD:f.txt")
    unpack(copy)  # loose objects, so one can go
    loose = copy / "objects" / blob[:2] / blob[2:]
    loose.unlink()
    with pytest.raises(BrokenCopy, match="without all a checkout needs"):
        mirror.fetch_commit(paths, REPO, sha, source=str(src))


def unpack(copy):
    """Every pack of the copy unpacked into loose objects, the packs removed."""
    for pack in (copy / "objects" / "pack").glob("*.pack"):
        data = pack.read_bytes()
        for part in pack.parent.glob(pack.stem + ".*"):
            part.unlink()
        subprocess.run(["git", "unpack-objects", "-q"], cwd=copy, input=data, check=True)


def test_one_git_at_a_time_and_the_lock_lives_with_git(paths, src):
    mirror.make(paths, REPO, source=str(src))
    copy = mirror.path(paths, REPO)
    fd = mirror_lock.take(paths, copy, "fetch")
    child = subprocess.Popen(["sleep", "2"], pass_fds=(fd,))  # as git gets it
    os.close(fd)  # the worker is gone; git still holds the lock
    with pytest.raises(MirrorError, match="busy"):
        mirror.fetch_commit(paths, REPO, commit(src, 2), source=str(src), limit_s=0.3)
    child.wait()
    assert mirror.fetch_commit(paths, REPO, commit(src, 3), source=str(src)) is True


def test_a_cancel_stops_the_wait_for_the_lock(paths, src):
    mirror.make(paths, REPO, source=str(src))
    copy = mirror.path(paths, REPO)
    cancel = threading.Event()
    with mirror_lock.held(paths, copy, "fetch"):
        threading.Timer(0.2, cancel.set).start()
        began = time.monotonic()
        with pytest.raises(MirrorError):
            mirror.fetch_commit(paths, REPO, commit(src, 4), source=str(src), cancel=cancel)
        assert time.monotonic() - began < 5


def test_refs_pruned_by_when_written_never_the_newest(paths, src, monkeypatch):
    mirror.make(paths, REPO, source=str(src))
    copy = mirror.path(paths, REPO)
    monkeypatch.setattr(mirror, "KEEP_REFS", 2)
    old = commit(src, 1)
    newer = [commit(src, n) for n in (2, 3)]
    for sha in newer:
        mirror.fetch_commit(paths, REPO, sha, source=str(src))
    # a commit older by its date, had already (a cache hit) and written last: its ref stays,
    # the oldest written goes
    assert mirror.fetch_commit(paths, REPO, old, source=str(src)) is False
    kept = job_refs(copy)
    assert len(kept) == 2 and any(r.endswith(old) for r in kept)
    assert not any(r.endswith(newer[0]) for r in kept)
    assert git(copy, "cat-file", "-t", newer[0]) == "commit"  # objects stay for borrowers


def test_a_symlink_on_the_way_is_never_followed(paths, src, tmp_path):
    elsewhere = tmp_path / "elsewhere"
    mirror.make(paths, REPO, source=str(src))
    owner = mirror.path(paths, REPO).parent
    owner.rename(elsewhere)
    owner.symlink_to(elsewhere)  # the owner folder replaced by a link to a whole copy
    assert mirror.generation(paths, mirror.path(paths, REPO)) is None
    with pytest.raises(MirrorError, match="no copy"):
        mirror.fetch_commit(paths, REPO, commit(src, 5), source=str(src))
    assert mirror.retired(paths, REPO) == {}
    assert mirror.retire(paths, REPO) is None
    with pytest.raises(Exception):
        mirror_lock.take(paths, mirror.path(paths, REPO), "use")


def test_retire_and_sweep_only_what_no_container_uses(paths, src):
    gen = mirror.make(paths, REPO, source=str(src))
    assert mirror.retire(paths, REPO) == gen
    assert mirror.generation(paths, mirror.path(paths, REPO)) is None
    assert list(mirror.retired(paths, REPO)) == [gen]
    assert mirror.repos(paths) == [REPO]
    assert mirror.sweep(paths, REPO, {gen}) == []  # a container still started with it
    assert mirror.sweep(paths, REPO, set(), seen={}) == []  # not listed before Docker was read
    assert len(mirror.sweep(paths, REPO, set())) == 1
    mirror.tidy(paths, REPO)
    assert not mirror.path(paths, REPO).parent.exists()
    assert mirror.retire(paths, REPO) is None


def test_retire_waits_for_a_starting_container(paths, src):
    mirror.make(paths, REPO, source=str(src))
    copy = mirror.path(paths, REPO)
    fd = mirror_lock.take(paths, copy, "use", shared=True)
    try:
        held = mirror_lock.take(paths, copy, "use", shared=True)  # two may start at once
        mirror_lock.give(held)
        with pytest.raises(MirrorError, match="busy"):
            mirror_lock.take(paths, copy, "use", wait_s=0.2)
    finally:
        mirror_lock.give(fd)
    assert mirror.retire(paths, REPO) is not None


def test_git_gets_the_token_in_its_environment_only(monkeypatch):
    seen = {}

    class Proc:
        pid, returncode = 1, 0

        def __init__(self, argv, **kw):
            seen.update(argv=argv, env=kw["env"], session=kw["start_new_session"],
                        fds=kw["pass_fds"])

        def communicate(self, timeout=None):
            return "", None

    monkeypatch.setattr(mirror_git.subprocess, "Popen", Proc)
    mirror_git.run(["fetch", "https://github.com/example-org/example-app"], token="ghs_secret123",
                   keep=(7,))
    assert not any("ghs_secret123" in a for a in seen["argv"])
    env = seen["env"]
    assert env["GIT_TERMINAL_PROMPT"] == "0" and env["GIT_CONFIG_GLOBAL"] == os.devnull
    assert env["GIT_CONFIG_KEY_0"] == "http.https://github.com/.extraheader"
    assert env["GIT_CONFIG_VALUE_0"].startswith("AUTHORIZATION: basic ")
    assert seen["session"] is True and seen["fds"] == (7,)
    mirror_git.run(["fetch", "x"])
    assert "GIT_CONFIG_COUNT" not in seen["env"]


class Slow:
    pid, returncode = 4242, None

    def __init__(self, argv, **kw):
        self.killed = False

    def communicate(self, timeout=None):
        if not self.killed:
            time.sleep(min(timeout or 0, 0.05))
            raise subprocess.TimeoutExpired("git", timeout)
        return "", None


def test_git_over_its_limit_or_cancelled_is_killed_as_a_group(monkeypatch):
    killed = []
    procs = []

    def popen(argv, **kw):
        procs.append(Slow(argv, **kw))
        return procs[-1]

    def killpg(pid, sig):
        killed.append(pid)
        procs[-1].killed = True

    monkeypatch.setattr(mirror_git.os, "killpg", killpg)
    monkeypatch.setattr(mirror_git.subprocess, "Popen", popen)
    with pytest.raises(MirrorError, match="within 0 s"):
        mirror_git.run(["fetch", "x"], timeout_s=0.2)
    cancel = threading.Event()
    threading.Timer(0.1, cancel.set).start()
    with pytest.raises(MirrorError, match="stopped"):
        mirror_git.run(["fetch", "x"], timeout_s=30, cancel=cancel)
    assert killed == [4242, 4242]
    with pytest.raises(MirrorError, match="before it started"):
        mirror_git.run(["fetch", "x"], cancel=cancel)  # set already: never started
    assert len(procs) == 2


def test_the_fetch_lock_is_exclusive_across_descriptors(paths, src):
    mirror.make(paths, REPO, source=str(src))
    fd = mirror_lock.take(paths, mirror.path(paths, REPO), "fetch")
    try:
        other = os.open(mirror.path(paths, REPO).parent / ".example-app.git.fetch", os.O_RDWR)
        with pytest.raises(BlockingIOError):
            fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.close(other)
    finally:
        mirror_lock.give(fd)
