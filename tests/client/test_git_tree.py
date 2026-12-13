"""The files sent, told the git way, and whether they are exactly a commit (client/git_tree.py,
M34.1)."""

import os

import pytest

from mulebox.client import git_tree
from mulebox.client.snapshot import make_snapshot

from .conftest import git, write


@pytest.fixture
def snap(request):
    made = []

    def take(root, excludes=(), ignore_changes=()):
        made.append(make_snapshot(root, excludes, ignore_changes))
        return made[-1]

    yield take
    for one in made:
        one.discard()


def head(repo):
    return git(repo, "rev-parse", "HEAD").strip()


def test_a_clean_worktree_is_its_commit(make_repo, snap):
    repo = make_repo(tracked={"src/a.py": "print(1)\n", "run.sh": "echo hi\n"})
    shot = snap(repo)
    assert shot.commit == head(repo) == shot.base_commit and shot.left_out == 0
    assert len(shot.tree) == 64


def test_blob_ids_are_gits(make_repo):
    repo = make_repo(tracked={"a.txt": "hello\n"})
    blob = git_tree.BlobHash(6)
    blob.update(b"hello\n")
    assert blob.hexdigest() == git(repo, "hash-object", "a.txt").strip()
    os.symlink("a.txt", repo / "link")
    git(repo, "add", "link")
    staged = git(repo, "ls-files", "-s", "link").split()
    assert staged[0] == git_tree.LINK_MODE and staged[1] == git_tree.link_blob("a.txt")


@pytest.mark.parametrize("change", ["edit", "untracked", "delete", "exec"])
def test_anything_not_in_the_commit_makes_it_no_commit(make_repo, snap, change):
    repo = make_repo(tracked={"a.py": "x = 1\n", "b.py": "y = 2\n"})
    if change == "edit":
        write(repo, {"a.py": "x = 2\n"})
    elif change == "untracked":
        write(repo, {"new.py": "z = 3\n"})
    elif change == "delete":
        (repo / "b.py").unlink()
    else:
        os.chmod(repo / "a.py", 0o755)
    assert snap(repo).commit == ""


def test_a_commit_made_after_the_head_was_read_is_not_taken(make_repo, snap, monkeypatch):
    """The files of a newer commit are not the commit read before the snapshot."""
    repo = make_repo(tracked={"a.py": "x = 1\n"})
    first = head(repo)
    from mulebox.client import gitinfo
    real = gitinfo.branch

    def then_commit(root):  # read right after the head
        write(repo, {"a.py": "x = 2\n"})
        git(repo, "commit", "-q", "-am", "second")
        return real(root)

    monkeypatch.setattr(gitinfo, "branch", then_commit)
    shot = snap(repo)
    assert shot.base_commit == first and shot.commit == ""


def test_permission_bits_other_than_exec_do_not_matter(make_repo, snap):
    repo = make_repo(tracked={"a.py": "x = 1\n"})
    os.chmod(repo / "a.py", 0o644)
    before = snap(repo)
    os.chmod(repo / "a.py", 0o664)
    after = snap(repo)
    assert before.tree == after.tree and after.commit == head(repo)
    assert before.fingerprint != after.fingerprint  # the fingerprint keeps full bits


def test_excluded_tracked_files_are_counted_as_left_out(make_repo, snap):
    repo = make_repo(tracked={"a.py": "x = 1\n", ".env": "A=1\n", "big/data.bin": "0"})
    shot = snap(repo, excludes=["big/"])
    assert shot.commit == head(repo) and shot.left_out == 2


def test_links_inside_count_and_links_outside_are_left_out(make_repo, snap):
    repo = make_repo(tracked={"a.py": "x = 1\n"})
    os.symlink("a.py", repo / "inside")
    os.symlink("/etc/hosts", repo / "outside")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "links")
    shot = snap(repo)
    assert shot.commit == head(repo) and shot.left_out == 1


def test_an_ignore_changes_path_still_has_to_be_the_commit(make_repo, snap):
    repo = make_repo(tracked={"a.py": "x = 1\n", "notes.md": "one\n"})
    clean = snap(repo, ignore_changes=["notes.md"])
    write(repo, {"notes.md": "two\n"})
    edited = snap(repo, ignore_changes=["notes.md"])
    assert clean.commit == head(repo) and edited.commit == ""
    assert clean.tree == edited.tree


def test_a_project_in_a_subfolder_is_compared_with_its_subtree(make_repo, snap):
    repo = make_repo(tracked={"app/.mulebox.yml": "project: app\njobs:\n  check: true\n",
                              "app/a.py": "x = 1\n", "other/b.py": "y = 2\n"})
    assert snap(repo / "app").commit == head(repo)
    write(repo, {"other/b.py": "y = 3\n"})  # outside the project: not sent, not compared
    assert snap(repo / "app").commit == head(repo)


def test_the_job_body_sends_them(make_repo, snap):
    from mulebox.client.job_body import submit_body
    from mulebox.common.config import ProjectConfig
    repo = make_repo(tracked={"a.py": "x = 1\n"})
    shot = snap(repo)
    body = submit_body(ProjectConfig(project="example-app", jobs={"check": "true"}), "check",
                       ["true"], shot)
    assert body["commit"] == head(repo) and body["tree"] == shot.tree and body["left_out"] == 0
    write(repo, {"a.py": "x = 2\n"})
    body = submit_body(ProjectConfig(project="example-app", jobs={"check": "true"}), "check",
                       ["true"], snap(repo))
    assert "commit" not in body and "tree" in body


def test_a_checkout_gives_the_same_tree_as_its_snapshot(make_repo, snap, tmp_path):
    """M34.4: CI's checkout, made with another umask, matches the pass sent from the dev
    machine."""
    from mulebox.client import checkout_tree
    repo = make_repo(tracked={"a.py": "x = 1\n", "run.sh": "echo\n", ".env": "A=1\n"})
    os.chmod(repo / "run.sh", 0o755)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "exec")
    sent = snap(repo)
    other = tmp_path / "ci"
    git(tmp_path, "clone", "-q", str(repo), str(other))
    os.chmod(other / "a.py", 0o664)
    found = checkout_tree.files_of(other)
    assert found.tree == sent.tree and found.commit == head(other) and found.left_out == 1
