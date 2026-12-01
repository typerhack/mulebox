"""Sharded jobs end to end: the real client and the real coordinator code on this machine
(docs/design.md, One job across slots). `FakeWorker` (test_detached.py) plays the worker."""

import json
import re
import threading
import time

import pytest
from client.conftest import write
from client.test_detached import FakeWorker

from mulebox import cli
from mulebox.client import shard_result
from mulebox.common.config import ConfigError, load_project_config
from mulebox.common.protocol import MessageType

SHARDED = """project: example-app
jobs:
  check: echo ok
  test:
    shards:
      unit: echo unit
      api: echo api
      e2e: echo e2e
"""
GROUP_RE = r"grp-[0-9A-Z]{26}"
CODES = {"test:unit": 0, "test:api": 3, "test:e2e": 0}


class ShardWorker(FakeWorker):
    """Runs each shard with its own log and exit code, and keeps every claim it got."""

    def __init__(self, store, staging, codes=CODES):
        super().__init__(store, staging)
        self.codes, self.claims = codes, []

    def run(self, claim):
        self.claims.append(claim)
        name = claim["job"]
        self.log = (f"{name} line\n", f"{name} {'boom' if self.codes[name] else 'fine'}\n")
        self.exit_code = self.codes[name]
        super().run(claim)


@pytest.fixture
def sharded(make_repo, monkeypatch):
    repo = make_repo(tracked={".mulebox.yml": SHARDED})
    monkeypatch.chdir(repo)
    return repo


def work(worker, count):
    thread = threading.Thread(target=lambda: [worker.run_next() for _ in range(count)],
                              daemon=True)
    thread.start()
    return thread


def test_a_sharded_check_runs_every_shard_and_gives_one_result(local, sharded, capsys):
    worker = ShardWorker(local.store, local.staging)
    thread = work(worker, 3)
    code = cli.main(["check", "test"])
    thread.join(10)
    out, err = capsys.readouterr()
    assert code == 3, err  # the failing shard's own code
    for name in ("unit", "api", "e2e"):
        assert f"test:{name} line\n" in out
    assert "test:api boom" in out
    assert re.search(rf"group {GROUP_RE}: failed, exit 3", err)
    assert "failure summary of job" in err and "| test:api boom" in err
    groups = {c["job"]: c.get("folder") for c in worker.claims}
    assert groups == {"test:unit": None, "test:api": "api", "test:e2e": "e2e"}
    rows = [local.store.get_job(c["job_id"]) for c in worker.claims]
    assert len({row["group_id"] for row in rows}) == 1


def test_shards_of_one_branch_run_at_once(local, sharded, capsys):
    assert cli.main(["check", "test", "--detach"]) == 0
    worker = ShardWorker(local.store, local.staging)
    claims = [worker.send(MessageType.CLAIM, worker="build-1", capabilities=[], free_slots=3,
                          version="9.0.0").body for _ in range(3)]  # none ended: own folders
    assert sorted(c["job"] for c in claims) == ["test:api", "test:e2e", "test:unit"]


def test_a_worker_too_old_for_folders_gets_the_first_shard_only(local, sharded, capsys):
    assert cli.main(["check", "test", "--detach"]) == 0
    worker = ShardWorker(local.store, local.staging)
    old = lambda: worker.send(MessageType.CLAIM, worker="build-1", capabilities=[],  # noqa: E731
                              free_slots=3, version="1.52.0").body
    assert old()["job"] == "test:unit"
    assert "job_id" not in old()


def test_detach_then_wait_on_the_group_gives_the_same_result(local, sharded, capsys):
    assert cli.main(["check", "test", "--detach"]) == 0
    group = capsys.readouterr().out.strip()
    assert re.fullmatch(GROUP_RE, group)
    worker = ShardWorker(local.store, local.staging)
    for _ in range(3):
        worker.run_next()
    assert cli.main(["wait", group]) == 3
    out, err = capsys.readouterr()
    assert "test:e2e fine" in out and "exit 3" in err
    assert cli.main(["status", group, "--json"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert [row["shard"] for row in status["jobs"]] == ["unit", "api", "e2e"]


def test_json_end_names_every_shard(local, sharded, capsys):
    thread = work(ShardWorker(local.store, local.staging), 3)
    assert cli.main(["check", "test", "--json"]) == 3
    thread.join(10)
    end = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert end["exit"] == 3 and end["outcome"] == "failed"
    assert [(s["name"], s["exit_code"]) for s in end["shards"]] == [
        ("unit", 0), ("api", 3), ("e2e", 0)]
    assert end["shards"][1]["summary"][0].startswith("failure summary of job")


def test_cancel_of_a_group_cancels_every_shard(local, sharded, capsys):
    assert cli.main(["check", "test", "--detach"]) == 0
    group = capsys.readouterr().out.strip()
    assert cli.main(["cancel", group]) == 0
    rows = local.store.select_jobs if hasattr(local.store, "select_jobs") else None
    with local.store.read() as conn:
        states = [r["state"] for r in conn.execute("SELECT state FROM jobs WHERE group_id = ?",
                                                   (group,))]
    assert states == ["finished"] * 3, rows


def test_one_shard_alone_runs_in_its_own_folder(local, sharded, capsys):
    """So a `--from-stage` rerun of it reads the files its kept containers mount."""
    worker = ShardWorker(local.store, local.staging)
    thread = work(worker, 1)
    assert cli.main(["check", "test", "--shard", "api"]) == 3
    thread.join(10)
    assert worker.claims[0]["job"] == "test:api" and worker.claims[0]["folder"] == "api"
    assert local.store.get_job(worker.claims[0]["job_id"])["group_id"] is not None


def test_the_first_shard_alone_runs_in_the_branchs_folder(local, sharded, capsys):
    worker = ShardWorker(local.store, local.staging)
    thread = work(worker, 1)
    assert cli.main(["check", "test", "--shard", "unit"]) == 0
    thread.join(10)
    assert "folder" not in worker.claims[0]
    assert local.store.get_job(worker.claims[0]["job_id"])["group_id"] is None


def test_a_sharded_check_on_the_same_files_runs_again(local, sharded, capsys):
    """A reused job would stay in its old group, and the new group id would miss it."""
    worker = ShardWorker(local.store, local.staging, codes={n: 0 for n in CODES})
    thread = work(worker, 6)
    assert cli.main(["check", "test"]) == 0
    assert cli.main(["check", "test"]) == 0
    thread.join(10)
    assert len(worker.claims) == 6


def test_a_groups_logs_summary_names_each_shard(local, sharded, capsys):
    worker = ShardWorker(local.store, local.staging)
    thread = work(worker, 3)
    assert cli.main(["check", "test", "--detach"]) == 0
    group = capsys.readouterr().out.strip()
    thread.join(10)
    assert cli.main(["logs", group, "--summary"]) == 0
    out = capsys.readouterr()
    assert "shard api" in out.err and "exit code 3" in out.out + out.err


def test_a_shards_notices_reach_the_dev_machine_as_they_come():
    import io
    from mulebox.client.shards import Said
    err = io.StringIO()
    said = Said("api", err)
    said.write("mulebox: queued, position 2\nmulebox: check-in: is all")
    said.write(" well?\nplain\n")
    assert err.getvalue().splitlines() == [
        "mulebox: shard api: queued, position 2", "mulebox: shard api: check-in: is all well?",
        "shard api: plain"]


def test_a_group_listing_a_path_for_a_shard_is_refused():
    from mulebox.client import shard_commands
    from mulebox.common.errors import MuleboxError
    from mulebox.common.protocol import Message

    class Remote:
        def call(self, msg):
            return Message(MessageType.GROUP_OK, msg.request_id, {"group": "g", "jobs": [
                {"job": "test:/home/alice/example-app", "job_id": "job-01HZZZZZZZZZZZZZZZZZZZZZZZ"}]})
    with pytest.raises(MuleboxError, match="not a shard name"):
        shard_commands.members(Remote(), "grp-01HZZZZZZZZZZZZZZZZZZZZZZZ")


def test_an_older_coordinator_gives_job_ids_not_a_group(capsys):
    import io
    from mulebox.client import shards
    from mulebox.client.submit import Streams
    out, err = io.StringIO(), io.StringIO()
    sent = [shards.Shard("unit", "job-01HAAAAAAAAAAAAAAAAAAAAAAA"),
            shards.Shard("api", "job-01HBBBBBBBBBBBBBBBBBBBBBBB")]
    assert shards._left_running("grp-x", sent, Streams(out=out, err=err), kept=False) == 0
    assert out.getvalue().split() == [s.job_id for s in sent] and "grp-x" not in err.getvalue()


def test_an_unknown_shard_is_a_usage_error(local, sharded, capsys):
    assert cli.main(["check", "test", "--shard", "nope"]) == 2
    assert "no shard 'nope'" in capsys.readouterr().err


PASS = {"outcome": "passed", "exit_code": 0}
OWN = lambda code: {"outcome": "failed", "exit_code": code}  # noqa: E731 - its command's own code
NOT_STARTED = {"outcome": "failed", "exit_code": None}
TIMED_OUT = {"outcome": "timed_out", "exit_code": None}
CANCELLED = {"outcome": "cancelled", "exit_code": None}


@pytest.mark.parametrize("results, expected", [
    ([PASS, PASS], 0), ([PASS, OWN(3), OWN(1)], 3), ([NOT_STARTED, PASS], 5),
    ([CANCELLED, NOT_STARTED], 5), ([TIMED_OUT, OWN(2)], 2),
    ([OWN(5), OWN(1)], 5),  # a command that exits 5 itself is still its own failure, first
    ([NOT_STARTED, OWN(8)], 8)])
def test_the_group_code_is_the_first_own_failure_else_the_worst(results, expected):
    assert shard_result.code_of(results) == expected


@pytest.mark.parametrize("yml, problem", [
    ("    shards:\n      only: echo one\n", "2 to 16 shards"),
    ("    run: echo x\n    shards:\n      a: echo a\n      b: echo b\n", "beside shards"),
    ("    shards:\n      Bad: echo a\n      b: echo b\n", "lowercase"),
])
def test_bad_shards_are_refused(tmp_path, yml, problem):
    write(tmp_path, {".mulebox.yml": f"project: example-app\njobs:\n  check:\n{yml}"})
    with pytest.raises(ConfigError, match=problem):
        load_project_config(tmp_path / ".mulebox.yml")


def test_shards_keep_the_files_order_and_a_joined_command(tmp_path):
    write(tmp_path, {".mulebox.yml": SHARDED})
    project = load_project_config(tmp_path / ".mulebox.yml")
    assert project.job_options["test"].shards == (
        ("unit", "echo unit"), ("api", "echo api"), ("e2e", "echo e2e"))
    assert project.jobs["test"] == "echo unit\necho api\necho e2e"
    time.sleep(0)
