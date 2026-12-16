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
    monkeypatch.setattr(pc, "link", lambda: (_ for _ in ()).throw(AssertionError("asked")))
    found = pc.ask(project(repo), "check", repo)
    assert found["passed"] is False and "not exactly its commit" in found["why"]


def test_an_error_is_no_and_github_output_says_false(make_repo, monkeypatch, tmp_path, capsys):
    repo = make_repo(tracked={"a.py": "x = 1\n"})

    class Down:
        def call(self, message):
            raise MuleboxError("node unreachable")

    monkeypatch.setattr(pc, "link", lambda: Down())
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

    monkeypatch.setattr(pc, "link", lambda: Up())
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


def test_on_a_node_with_no_client_config_it_asks_through_the_node_s_link(monkeypatch, tmp_path):
    """A CI job on the node's runner: no client.toml there, the node's own link (M34.4)."""
    node_toml = tmp_path / "node.toml"
    node_toml.write_text("")
    monkeypatch.setattr(pc, "client_config_path", lambda: tmp_path / "client.toml")
    monkeypatch.setattr(pc, "node_config_path", lambda: node_toml)
    monkeypatch.setattr(pc, "connect", lambda: (_ for _ in ()).throw(AssertionError("client")))
    seen = []

    class Node:
        roots = ()

    monkeypatch.setattr("mulebox.common.config.load_node_config", lambda path: Node())
    monkeypatch.setattr("mulebox.worker.paths.NodePaths.from_config", lambda roots: "paths")
    monkeypatch.setattr("mulebox.worker.commands.open_link",
                        lambda node, paths: seen.append((node, paths)) or "node-link")
    assert pc.link() == "node-link" and seen[0][1] == "paths"


def test_a_dev_machine_asks_through_its_client_config(monkeypatch, tmp_path):
    client_toml = tmp_path / "client.toml"
    client_toml.write_text("")
    monkeypatch.setattr(pc, "client_config_path", lambda: client_toml)
    monkeypatch.setattr(pc, "node_config_path", lambda: tmp_path / "node.toml")
    monkeypatch.setattr(pc, "connect", lambda: "client-link")
    assert pc.link() == "client-link"


BODY = {"project": "example-app", "job": "check", "argv": ["make"], "tree": "d" * 64}


def test_a_host_runner_names_its_reservation_and_a_dev_machine_none(monkeypatch):
    """The key the started hook reserved the slot under, so the node knows which row asked
    (M33.14)."""
    sent = []

    class Link:
        def call(self, message):
            sent.append(message.body)
            return type("Reply", (), {"body": {"passed": False, "why": "no"}})()

    monkeypatch.setattr(pc, "link", Link)
    for name in ("GITHUB_REPOSITORY", "GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT", "GITHUB_JOB",
                 "RUNNER_NAME"):
        monkeypatch.delenv(name, raising=False)
    pc.call_node(BODY)
    for name, value in (("GITHUB_REPOSITORY", "example-org/example-app"), ("GITHUB_RUN_ID", "7"),
                        ("GITHUB_RUN_ATTEMPT", "2"), ("GITHUB_JOB", "gate"),
                        ("RUNNER_NAME", "build-1-example-app")):
        monkeypatch.setenv(name, value)
    pc.call_node(BODY)
    assert "reservation" not in sent[0]
    assert sent[1]["reservation"] == "gh-example-org/example-app-7-2-gate-build-1-example-app"
