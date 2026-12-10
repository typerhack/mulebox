"""`mulebox doctor` and `mulebox init` warn of a workflow job whose time limit a wait for a slot
would use (M16.12), and never fail for it."""

import json

import pytest

from mulebox import cli
from mulebox.client import init_ci, init_detect, skill_install, workflow_check
from mulebox.common.config import PROJECT_FILE
from mulebox.version import get_version

TIGHT = """
on: push
jobs:
  test:
    runs-on: [self-hosted, mulebox]
    timeout-minutes: 30
    steps:
      - run: make test
        timeout-minutes: 20
  hosted:
    runs-on: ubuntu-latest
    timeout-minutes: 10
"""
FINE = "jobs:\n  test:\n    runs-on: mulebox\n    steps:\n      - run: x\n        timeout-minutes: 20\n"
YML = "project: example-app\njobs:\n  check: make test\n"


def _workflow(root, text, name="ci.yml"):
    folder = root / ".github" / "workflows"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(text)


def test_a_tight_job_on_mulebox_runners_is_named_with_the_fix(tmp_path):
    _workflow(tmp_path, TIGHT)
    _workflow(tmp_path, FINE, "fine.yaml")
    (found,) = workflow_check.warnings(tmp_path)
    assert found.startswith(".github/workflows/ci.yml: job `test` runs on mulebox runners "
                            "(self-hosted, mulebox) with timeout-minutes 30")
    assert "a step's `timeout-minutes` starts when the step runs" in found
    assert "propose it, do not make it unasked" in found
    assert "1 of its steps have a limit already" in found


def test_no_workflows_or_broken_ones_say_nothing(tmp_path):
    assert workflow_check.warnings(tmp_path) == []
    _workflow(tmp_path, "jobs: [: broken")
    assert workflow_check.findings(tmp_path) == []


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    folder = tmp_path / "home"
    folder.mkdir()
    monkeypatch.setenv("HOME", str(folder))
    monkeypatch.delenv(skill_install.ENV_FOLDER, raising=False)


def test_doctor_warns_and_passes(fake, make_repo, monkeypatch, capsys):
    root = make_repo(tracked={".mulebox.yml": YML, ".github/workflows/ci.yml": TIGHT})
    monkeypatch.chdir(root)
    fake.scenario(machine_version=get_version(), workers=[{
        "worker": "build-1", "online": True, "capabilities": [], "version": get_version()}])
    assert cli.main(["doctor", "--json"]) == 0
    found = [f for f in json.loads(capsys.readouterr().out)["findings"]
             if f["topic"] == "workflow"]
    assert [f["level"] for f in found] == ["warn"] and "job `test`" in found[0]["text"]


@pytest.fixture
def project(tmp_path, monkeypatch):
    root = tmp_path / "example-app"
    root.mkdir()
    monkeypatch.chdir(root)
    monkeypatch.setattr(init_detect, "local_version", lambda tool: None)
    monkeypatch.setattr(init_ci, "newest_node", lambda major: None)
    (root / "package.json").write_text(json.dumps({"scripts": {"test": "vitest"}}))
    (root / "package-lock.json").write_text("{}")
    _workflow(root, TIGHT)
    return root


def test_init_writes_the_file_and_warns(project, capsys):
    assert cli.main(["init"]) == 0
    out = capsys.readouterr().out
    assert (project / PROJECT_FILE).is_file()
    assert "  warning: .github/workflows/ci.yml: job `test`" in out
    assert "warning" not in (project / PROJECT_FILE).read_text()


def test_init_print_keeps_stdout_the_file(project, capsys):
    assert cli.main(["init", "--print"]) == 0
    said = capsys.readouterr()
    assert "warning" not in said.out and said.err.startswith("warning: .github/workflows/ci.yml")


def test_links_odd_files_and_large_ones_are_not_read(tmp_path):
    _workflow(tmp_path, TIGHT)
    folder = tmp_path / ".github" / "workflows"
    (folder / "zero.yml").symlink_to("/dev/zero")
    (folder / "copy.yml").symlink_to(folder / "ci.yml")
    (folder / "big.yml").write_text(TIGHT + "#" * init_ci.MAX_WORKFLOW_BYTES)
    assert [path for path, _ in init_ci.workflow_files(tmp_path)] == [".github/workflows/ci.yml"]


def test_a_folder_named_like_a_workflow_is_skipped(tmp_path):
    _workflow(tmp_path, TIGHT)
    (tmp_path / ".github" / "workflows" / "dir.yml").mkdir()
    assert len(workflow_check.warnings(tmp_path)) == 1


def test_linked_workflow_folders_are_not_scanned(tmp_path):
    elsewhere = tmp_path / "elsewhere"
    _workflow(elsewhere, TIGHT)
    project = tmp_path / "project"
    project.mkdir()
    (project / ".github").symlink_to(elsewhere / ".github")
    assert workflow_check.warnings(project) == []
    (project / ".github").unlink()
    (project / ".github").mkdir()
    (project / ".github" / "workflows").symlink_to(elsewhere / ".github" / "workflows")
    assert workflow_check.warnings(project) == []
