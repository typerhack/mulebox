"""`job_path` of node.toml: folders of tools installed in a home folder, for every job."""

import pytest

from mulebox.common.config import load_node_config
from mulebox.common.config_reader import ConfigError

from .test_config_job_env import BASE


def load(tmp_path, line):
    path = tmp_path / "node.toml"
    path.write_text(line + "\n" + BASE)
    return load_node_config(path)


def test_it_is_empty_by_default(tmp_path):
    assert load(tmp_path, "").job_path == ()


def test_home_folders_are_the_service_users(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", "/home/alice")
    config = load(tmp_path, 'job_path = ["~/.cargo/bin", "/opt/go/bin"]')
    assert config.job_path == ("/home/alice/.cargo/bin", "/opt/go/bin")


@pytest.mark.parametrize("folder", [".cargo/bin", "~alice/bin", "/opt/a:/opt/b"])
def test_a_folder_that_is_not_one_absolute_folder_is_refused(tmp_path, folder):
    with pytest.raises(ConfigError) as caught:
        load(tmp_path, f'job_path = ["/usr/local/go/bin", "{folder}"]')
    assert caught.value.field == "job_path[1]"
