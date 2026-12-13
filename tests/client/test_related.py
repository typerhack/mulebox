"""The files a change touches, and when the full job runs instead (client/related.py, M34.2)."""

import pytest

from mulebox.client import related

from .conftest import git, write


def test_the_rules_on_a_list_of_paths():
    assert related.decide(["src/a.ts", "src/b.ts"]) == related.Change(("src/a.ts", "src/b.ts"))
    assert related.decide([]).full_why is None
    why = related.decide(["src/a.ts", "pnpm-lock.yaml"]).full_why
    assert why == "pnpm-lock.yaml changed, which can reach every test"
    for path in ("web/package.json", ".mulebox.yml", "tsconfig.base.json", "requirements-dev.txt",
                 "docker-compose.ci.yml", "Cargo.lock"):
        assert related.decide([path]).full_why, path
    assert "full_when" in related.decide(["tests/setup/db.ts"], ("tests/setup/**",)).full_why
    assert related.decide(["ops/stack.yml"], compose=("ops/stack.yml",)).full_why
    many = [f"src/{n}.ts" for n in range(related.MAX_FILES + 1)]
    assert "more than 300" in related.decide(many).full_why


def test_the_command_gets_the_paths_quoted():
    assert related.command("vitest related --run {files}", ("a b.ts", "c.ts")) == (
        "vitest related --run 'a b.ts' c.ts")


@pytest.fixture
def cloned(make_repo, tmp_path):
    """A repository with an origin whose default branch is main, on a branch of its own."""
    origin = make_repo(tracked={"src/a.ts": "a\n", "src/b.ts": "b\n", "old.ts": "o\n"},
                       name="origin")
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", str(origin), str(clone))
    git(clone, "checkout", "-q", "-b", "work")
    return clone


def test_changes_since_the_merge_base_with_uncommitted_and_untracked(cloned):
    write(cloned, {"src/a.ts": "a2\n"})
    git(cloned, "commit", "-qam", "edit a")
    write(cloned, {"src/b.ts": "b2\n", "src/new.ts": "n\n", ".env": "SECRET=1\n"})
    found = related.changes(cloned)
    assert found == related.Change(("src/a.ts", "src/b.ts", "src/new.ts"))


def test_nothing_changed_is_an_empty_selection(cloned):
    assert related.changes(cloned) == related.Change(())


def test_a_deleted_or_renamed_file_runs_the_full_job(cloned):
    git(cloned, "mv", "old.ts", "renamed.ts")
    assert "old.ts" in related.changes(cloned).full_why


def test_no_default_branch_runs_the_full_job(make_repo):
    repo = make_repo(tracked={"a.ts": "a\n"})
    assert "default branch" in related.changes(repo).full_why


def test_a_project_in_a_subfolder_sees_its_own_paths(make_repo, tmp_path):
    origin = make_repo(tracked={"app/.mulebox.yml": "x", "app/a.ts": "a\n", "lib/b.ts": "b\n"},
                       name="origin")
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", str(origin), str(clone))
    write(clone, {"app/a.ts": "a2\n", "lib/b.ts": "b2\n"})
    assert related.changes(clone / "app") == related.Change(("a.ts",))
