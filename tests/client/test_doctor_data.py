"""`mulebox doctor` on data a project fetches in every run (client/doctor_data.py)."""

from mulebox.client import doctor_data
from mulebox.common.config import load_project_config


def look(tmp_path, data="", step="trivy image app"):
    (tmp_path / ".mulebox.yml").write_text(f"project: example-app\njobs: {{check: 'true'}}\n{data}")
    flows = tmp_path / ".github" / "workflows"
    flows.mkdir(parents=True, exist_ok=True)
    (flows / "ci.yml").write_text(f"jobs:\n  scan:\n    steps:\n      - run: {step}\n")
    return [(one.level, one.text) for one in
            doctor_data.findings(load_project_config(tmp_path / ".mulebox.yml"), tmp_path)]


def test_a_scanner_in_a_workflow_is_named_with_the_guide(tmp_path):
    [(level, text)] = look(tmp_path)
    assert level == "warn" and ".github/workflows/ci.yml" in text and "mulebox guide data" in text


def test_nothing_to_say_once_it_is_kept_fresh_or_not_there(tmp_path):
    kept = look(tmp_path, "data: {scan: {fetch: trivy image --download-db-only, every: 6h}}\n")
    assert [level for level, _ in kept] == ["ok"]
    assert look(tmp_path, step="npm test") == [] == look(tmp_path, step="npm test\n      # trivy later")
