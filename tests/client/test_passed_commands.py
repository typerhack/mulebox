"""`mulebox passed`: CI's question whether exactly its files passed (client/passed_commands.py)."""

import argparse

from mulebox.client import passed_commands as pc
from mulebox.common.config import load_project_config
from mulebox.common.errors import MuleboxError

from .conftest import write


class Reply:
    def __init__(self, body):
        self.body = body


def project(repo):
    return load_project_config(repo / ".mulebox.yml")


def test_a_clean_checkout_asks_with_its_tree_and_recipe(make_repo, monkeypatch):
    repo = make_repo(tracked={"a.py": "x = 1\n"})
    body, why = pc.question(project(repo), "check", repo)
    assert why == "" and len(body["tree"]) == 64
    assert body["argv"] == ["bash", "-e", "-c", "echo ok"] and body["tests"] == {"mode": "auto"}


def test_a_changed_checkout_is_no_without_asking(make_repo, monkeypatch):
    repo = make_repo(tracked={"a.py": "x = 1\n"})
    write(repo, {"a.py": "x = 2\n"})
    monkeypatch.setattr(pc, "connect", lambda: (_ for _ in ()).throw(AssertionError("asked")))
    found = pc.ask(project(repo), "check", repo)
    assert found["passed"] is False and "not exactly its commit" in found["why"]


def test_an_error_is_no_and_github_output_says_false(make_repo, monkeypatch, tmp_path, capsys):
    repo = make_repo(tracked={"a.py": "x = 1\n"})

    class Down:
        def call(self, message):
            raise MuleboxError("node unreachable")

    monkeypatch.setattr(pc, "connect", lambda: Down())
    monkeypatch.setattr(pc, "project_here", lambda: (project(repo), repo))
    output = tmp_path / "out"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    assert pc._passed(argparse.Namespace(job="check", json=False)) == 0
    assert output.read_text() == "passed=false\n"
    assert "no, the node could not answer" in capsys.readouterr().err


def test_a_yes_is_said_with_its_job(make_repo, monkeypatch, tmp_path, capsys):
    repo = make_repo(tracked={"a.py": "x = 1\n"})

    class Up:
        def call(self, message):
            assert message.body["job"] == "check"
            return Reply({"passed": True, "why": "these files passed the full job",
                          "job_id": "job-1"})

    monkeypatch.setattr(pc, "connect", lambda: Up())
    monkeypatch.setattr(pc, "project_here", lambda: (project(repo), repo))
    output = tmp_path / "out"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    assert pc._passed(argparse.Namespace(job="check", json=True)) == 0
    assert output.read_text() == "passed=true\n"
    assert '"passed": true' in capsys.readouterr().out


def test_a_checkout_error_is_a_no_and_exits_0(monkeypatch, tmp_path):
    from mulebox.client.gitinfo import GitError

    def broken():
        raise GitError("cannot inspect checkout")

    monkeypatch.setattr(pc, "project_here", broken)
    output = tmp_path / "out"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    assert pc._passed(argparse.Namespace(job="check", json=False)) == 0
    assert output.read_text() == "passed=false\n"
