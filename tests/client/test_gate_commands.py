"""`mulebox gate`: whether the workflow asks the node (client/gate_commands.py, M34.7)."""

from mulebox.client import gate_commands


def test_the_workflow_that_asks_is_found(tmp_path):
    flows = tmp_path / ".github" / "workflows"
    flows.mkdir(parents=True)
    (flows / "ci.yml").write_text("steps:\n  - run: mulebox passed check\n")
    (flows / "deploy.yaml").write_text("steps:\n  - run: make deploy\n")
    (tmp_path / ".git").mkdir()
    (tmp_path / "app").mkdir()
    assert gate_commands.workflow_asks(tmp_path / "app") == [".github/workflows/ci.yml"]


def test_none_without_workflows(tmp_path):
    (tmp_path / ".git").mkdir()
    assert gate_commands.workflow_asks(tmp_path) == []
