"""`fresh:`: generated paths a job starts without, checked the same on every side."""

import pytest

from mulebox.client.job_body import job_env
from mulebox.common import fresh_paths
from mulebox.common.config import ConfigError, load_project_config


def _config(tmp_path, fresh):
    path = tmp_path / ".mulebox.yml"
    path.write_text(f"project: example-app\njobs:\n  check: pnpm check\nfresh: {fresh}\n")
    return load_project_config(path)


def test_paths_are_read_once_each_without_a_trailing_slash(tmp_path):
    config = _config(tmp_path, "[.next/types/, .next/dev/types, .next/types]")
    assert config.fresh == (".next/types", ".next/dev/types")


def test_a_project_without_it_starts_nothing_fresh(tmp_path):
    path = tmp_path / ".mulebox.yml"
    path.write_text("project: example-app\njobs:\n  check: pnpm check\n")
    config = load_project_config(path)
    assert config.fresh == () and fresh_paths.CAPABILITY not in config.all_needs
    assert fresh_paths.KEY not in job_env(config)


@pytest.mark.parametrize("entry", ["/etc", "../other", "a/../../b", ".", ".git", ".git/hooks",
                                   ".next/*", "**/types", ".mulebox/files", ""])
def test_a_path_outside_the_project_or_a_pattern_is_refused(tmp_path, entry):
    with pytest.raises(ConfigError, match="fresh"):
        _config(tmp_path, f"['{entry}']")


def test_a_job_with_paths_needs_a_worker_that_knows_them(tmp_path):
    config = _config(tmp_path, "[.next/types, .next/dev/types]")
    assert fresh_paths.CAPABILITY in config.all_needs
    env = job_env(config)
    assert fresh_paths.split(env[fresh_paths.KEY]) == (".next/types", ".next/dev/types")


@pytest.mark.parametrize("value", ["../x", "/etc/passwd", "a\n.git", ".next/*"])
def test_the_worker_checks_a_tampered_list_again(value):
    with pytest.raises(ValueError):
        fresh_paths.split(value)


def test_an_empty_value_is_no_paths():
    assert fresh_paths.split(None) == () and fresh_paths.split("") == ()


def test_too_many_paths_are_refused():
    with pytest.raises(ValueError, match="at most"):
        fresh_paths.checked([f"gen/{n}" for n in range(fresh_paths.MAX_ENTRIES + 1)])
