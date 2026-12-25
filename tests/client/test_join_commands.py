"""`mulebox join status` and the note at submit (client/join_commands.py, attention.py; M34.9)."""

from mulebox.client import attention, join_commands, related

from .conftest import git, write

JOB = {"project": "example-app", "job": "check", "pairs": 6, "ended": 5, "both_passed": 3,
       "likely": 4, "likely_ended": 3, "likely_both_passed": 3, "files_known": 6,
       "no_shared_file": 1}


def test_the_counts_in_words_say_nothing_is_joined():
    head, line = join_commands.lines({"days": 14, "jobs": [JOB]}, every=True)
    assert "every branch still gets a run of its own" in head
    assert "example-app check: 6 pairs; both passed in 3 of 5" in line
    assert "no changed file in common in 1 of 6" in line
    assert "no two branches" in join_commands.lines({"days": 14, "jobs": []}, every=False)[0]


def test_the_note_at_submit_names_the_branches():
    [(kind, data, line)] = attention.notices(
        {"same_waiting": [{"job_id": "job-1", "branch": "login", "waited_s": 60.0}]})
    assert kind == "same_waiting" and data["jobs"][0]["job_id"] == "job-1"
    assert "login (1m" in line and "nothing to do" in line


def test_too_many_or_too_long_paths_are_not_sent(monkeypatch, tmp_path):
    from mulebox.client import submit
    from mulebox.common.config import ProjectConfig
    project = ProjectConfig(project="example-app", jobs={"check": "true"})

    def sent(paths):
        monkeypatch.setattr(related, "changed_paths", lambda *a: paths)
        return submit._changed(project, "check", tmp_path)

    assert sent(["a.ts"]) == ["a.ts"]
    assert sent(None) is None and sent(["a"] * 5001) is None
    assert sent(["x" * 220] * 4000) is None


def test_the_paths_sent_hold_deleted_ones_and_no_excluded_ones(make_repo, tmp_path):
    origin = make_repo(tracked={"a.ts": "a\n", "old.ts": "o\n"}, name="origin")
    git(tmp_path, "clone", "-q", str(origin), "clone")
    clone = tmp_path / "clone"
    git(clone, "checkout", "-q", "-b", "work")
    git(clone, "rm", "-q", "old.ts")
    write(clone, {"new.ts": "n\n", ".env": "SECRET=1\n"})
    assert related.changed_paths(clone) == ["new.ts", "old.ts"]
