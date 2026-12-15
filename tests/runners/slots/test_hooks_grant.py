"""A just-in-time runner's run binds to the slot granted for it (M16.12 step 2): no wait."""

import io
import json

from mulebox.common.protocol import JobState, MessageType
from mulebox.runners import hooks, jit_files, reservation_file
from mulebox.worker.link import request

from .conftest import RUNNER
from .helpers import Clock


def test_the_run_takes_its_granted_slot_at_once(gh_env, link, paths, store):
    job = {"repo": "example-org/example-app", "gh_job_id": 70, "run_id": 4242, "attempt": 1,
           "name": "test", "created_at": "2026-12-15T08:00:00Z", "runner": "build-1-base"}
    [grant] = link.call(request(MessageType.GH_QUEUE, worker="build-1", jobs=[job])).body["grants"]
    folder = reservation_file.runner_dir(paths, RUNNER)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / jit_files.INFO).write_text(json.dumps({"grant": grant["job_id"]}))
    (folder / jit_files.META).write_text(json.dumps({"mode": "jit"}))
    clock = Clock()
    assert hooks.started(gh_env, "build-1", link, paths, clock=clock, sleep=clock.sleep,
                         out=io.StringIO()) == 0
    assert clock.sleeps == 0
    assert reservation_file.read(paths, RUNNER) == grant["job_id"]
    bound = store.get_job(grant["job_id"])
    assert bound["state"] == JobState.RUNNING and bound["runner"] == RUNNER


def test_a_grant_file_left_in_a_runner_that_listens_again_binds_nothing(paths, tmp_path):
    folder = tmp_path / "r"
    folder.mkdir()
    (folder / jit_files.ONCE).write_text(json.dumps({"grant": "job-01ABC"}))
    (folder / jit_files.META).write_text(json.dumps({"mode": "listen"}))
    assert jit_files.grant_of(folder) is None
    (folder / jit_files.META).write_text(json.dumps({"mode": "once"}))
    assert jit_files.grant_of(folder) == "job-01ABC"
