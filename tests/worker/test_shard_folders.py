"""A shard's own folder beside its branch's (design.md, One job across slots): made with its own
git worktree, its own remembered setup, and kept, removed and reset with its branch."""

import subprocess

import pytest

from mulebox.common import branch_folder
from mulebox.common.ids import new_id
from mulebox.common.storage_policy import StoragePolicy
from mulebox.worker import project_disk, project_work
from mulebox.worker import project_home as home
from mulebox.worker.agent import Agent
from mulebox.worker.job import ActiveJob
from mulebox.worker.storage_rules import DAY, KEPT, LATEST, REMOVE, RUNNING, Folder, plan

from .conftest import make_tar

FILES = {".gitignore": "node_modules/\n", "README.md": "hello\n"}
PROJECT = "example-app"


@pytest.fixture
def send(paths, tmp_path):
    def run(branch="main", shard=None, files=None):
        snapshot = make_tar(tmp_path / f"{new_id('up')}.tar.gz", files or FILES)
        return home.prepare(paths, PROJECT, branch, new_id("job"), snapshot, shard).tree
    return run


def test_folder_names_and_their_branch():
    own = branch_folder.slug("feature/a")
    assert branch_folder.folder("feature/a") == own
    assert branch_folder.folder("feature/a", "api") == f"{own}@api"
    assert branch_folder.base(f"{own}@api") == own and branch_folder.base(own) == own
    assert branch_folder.shard_of(f"{own}@api") == "api" and branch_folder.shard_of(own) is None
    for bad in ("", "Api", "a/b", "..", "x" * 21, "a@b"):
        with pytest.raises(ValueError):
            branch_folder.folder("main", bad)


def test_a_shard_gets_its_own_worktree_beside_the_branch(send, paths):
    own, shard = send(), send(shard="api")
    assert shard.parent == own.parent and shard.name == f"{own.name}@api"
    (shard / "node_modules").mkdir()
    assert not (own / "node_modules").exists()  # nothing shared but the repository
    for tree in (own, shard):
        status = subprocess.run(["git", "status", "--porcelain"], cwd=tree, capture_output=True,
                                text=True, check=True).stdout
        assert status == "" and (tree / "README.md").read_text() == "hello\n"


def test_a_shard_remembers_its_setup_apart_from_the_branch(send, paths):
    send(), send(shard="api")
    home.remember_setup(paths, PROJECT, "main", "key-1", shard="api")
    assert home.is_current(paths, PROJECT, "main", "key-1", shard="api")
    assert not home.is_current(paths, PROJECT, "main", "key-1")
    assert not home.is_current(paths, PROJECT, "main", "key-1", shard="unit")
    home.remember_setup(paths, PROJECT, "main", "key-2", home.INSTALL)
    home.forget_setup(paths, PROJECT, "main", home.INSTALL, "api")
    assert home.is_current(paths, PROJECT, "main", "key-2", home.INSTALL)


def folder(name, days_ago):
    return Folder(PROJECT, name, 1, 1000 * DAY - days_ago * DAY)


def test_a_shard_folder_is_kept_and_gone_with_its_branch_and_running_alone():
    gone, kept, live = (branch_folder.slug(b) for b in ("pr/1", "pr/2", "main"))
    folders = [folder(live, 1), folder(f"{gone}@api", 1), folder(f"{kept}@api", 30),
               folder(f"{live}@api", 1), folder(f"{live}@unit", 1)]
    result = plan(folders, StoragePolicy(), 1000 * DAY, {(PROJECT, kept)},
                  {(PROJECT, f"{live}@unit")}, gone={(PROJECT, gone)})
    fates = {f.folder: f.fate for f in result.folders}
    assert fates[f"{gone}@api"] == REMOVE and fates[f"{kept}@api"] == KEPT
    assert fates[f"{live}@unit"] == RUNNING and fates[live] in (LATEST, "stays")


def test_unused_dates_a_shard_folder_by_its_branch():
    old, new = branch_folder.slug("old"), branch_folder.slug("new")
    names = [old, f"{old}@api", new, f"{new}@api"]
    assert set(project_disk.unused(names, {"old": 10.0, "new": 300.0}, cutoff=100.0)) == {
        old, f"{old}@api"}


def test_reset_of_a_branch_removes_its_shard_folders(node, paths, send):
    own, shard, other = send("feature/a"), send("feature/a", "api"), send("main")
    said = []
    project_work.reset(node, paths, PROJECT, "feature/a", False, True, said.append)
    assert not own.exists() and not shard.exists() and other.is_dir()
    assert any(str(shard) in line for line in said)


def test_the_folders_in_use_name_the_shard_folder(node, fake_link, paths):
    agent = Agent(node, fake_link, None, paths)
    job = ActiveJob(new_id("job"), "att-1", PROJECT, tailer=None, started_at=0.0,
                    last_heartbeat=0.0)
    job.branch, job.folder = "main", "api"
    agent.active[job.job_id] = job
    assert agent._in_use() == ({(PROJECT, f"{branch_folder.slug('main')}@api")}, set())
