"""The `related` job form in `.mulebox.yml` (common/related_jobs.py, M34.2)."""

import pytest

from mulebox.common.config import ConfigError, load_project_config

RELATED = """  related:
    narrows: check
    run: pnpm -s exec vitest related --run {files}
    full_when: [vitest.config.*, tests/setup/**]
"""


def load(tmp_path, jobs):
    path = tmp_path / ".mulebox.yml"
    path.write_text("project: example-app\njobs:\n  check: pnpm check\n" + jobs)
    return load_project_config(path)


def test_a_job_narrows_the_full_one(tmp_path):
    project = load(tmp_path, RELATED)
    option = project.job_options["related"]
    assert option.narrows == "check"
    assert option.full_when == ("vitest.config.*", "tests/setup/**")
    assert "check" not in project.job_options
    assert option.base is None
    assert load(tmp_path, RELATED + "    base: release/2.x\n").job_options["related"].base == (
        "release/2.x")


@pytest.mark.parametrize("jobs, where", [
    ("  related:\n    narrows: check\n    run: pnpm test\n", "jobs.related.run"),
    ("  related:\n    narrows: lint\n    run: x {files}\n", "jobs.related.narrows"),
    ("  related:\n    narrows: related\n    run: x {files}\n", "jobs.related.narrows"),
    ("  related:\n    run: x {files}\n    full_when: [a]\n", "jobs.related.full_when"),
    ("  related:\n    narrows: check\n    run: x {files}\n  deeper:\n    narrows: related\n"
     "    run: y {files}\n", "jobs.deeper.narrows"),
    ("  related:\n    run: x {files}\n    base: next\n", "jobs.related.base"),
    (RELATED + "    base: --exec=x\n", "jobs.related.base"),
    (RELATED + "    base: a..b\n", "jobs.related.base"),
])
def test_a_wrong_form_is_refused_with_where(tmp_path, jobs, where):
    with pytest.raises(ConfigError) as caught:
        load(tmp_path, jobs)
    assert where in str(caught.value)
