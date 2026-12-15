"""runners/once_host.py: `--once` rounds for a host runner in `once` mode (M16.12 step 3)."""

import json

import pytest

from mulebox.common.errors import MuleboxError
from mulebox.common.protocol import Message, MessageType
from mulebox.runners import jit_files, layout, once_host, runner_mode

NAME = "build-1-app"


class Services:
    def __init__(self, active=True, status=None):
        self.calls, self.active, self.status = [], active, status

    def once_start(self, name, folder):
        self.calls.append(("once", name))

    def once_state(self, name):
        return self.active, self.status

    def once_stop(self, name):
        self.calls.append(("once_stop", name))

    def runner_start(self, name, folder):
        self.calls.append(("start", name))

    def runner_stop(self, name):
        self.calls.append(("stop", name))


class Link:
    def __init__(self):
        self.sent = []

    def call(self, msg):
        self.sent.append(msg)
        return Message(MessageType.STATUS_OK, msg.request_id, {"job_id": "x", "state": "finished"})


@pytest.fixture
def folder(paths):
    f = paths.runners / NAME
    f.mkdir()
    layout.write_meta(paths, f, {"name": NAME, "repo": "alice/app", "mode": "once",
                                 "version": "2.339.0"})
    return f


def round_of(folder):
    return jit_files.read(folder / jit_files.ONCE)


def test_a_round_starts_with_its_grant_kept_for_the_hook(paths, folder):
    services = Services()
    once_host.start(paths, services, NAME, "job-1", clock=lambda: 100.0)
    assert services.calls == [("once", NAME)]
    assert jit_files.grant_of(folder) == "job-1" and once_host.grants(paths) == {"job-1"}
    with pytest.raises(MuleboxError):
        once_host.start(paths, services, NAME, "job-2")  # one round at a time


def test_a_round_given_no_job_is_stopped_and_its_slot_given_back(paths, folder):
    services, link = Services(), Link()
    once_host.start(paths, services, NAME, "job-1", clock=lambda: 100.0)
    once_host.tend(paths, services, link, clock=lambda: 150.0)
    assert round_of(folder) is not None
    once_host.tend(paths, services, link, clock=lambda: 100.0 + once_host.NO_JOB_S)
    assert ("once_stop", NAME) in services.calls and round_of(folder) is None
    assert link.sent[0].type is MessageType.RELEASE and link.sent[0].body["job_id"] == "job-1"
    assert runner_mode.of(layout.read_meta(folder)) == "once"


def test_a_round_with_its_job_is_left_and_once_ended_gives_its_slot_back(paths, folder):
    services, link = Services(), Link()
    once_host.start(paths, services, NAME, "job-1", clock=lambda: 100.0)
    (folder / layout.RESERVATION_FILE).write_text("job-1")
    once_host.tend(paths, services, link, clock=lambda: 900.0)
    assert round_of(folder)["ran"] is True and link.sent == []
    (folder / layout.RESERVATION_FILE).unlink()
    services.active, services.status = False, 0
    once_host.tend(paths, services, link, clock=lambda: 950.0)
    assert round_of(folder) is None and len(link.sent) == 1
    assert runner_mode.of(layout.read_meta(folder)) == "once"


def test_a_round_that_failed_before_any_job_puts_the_runner_back_to_listen(paths, folder):
    services, link = Services(active=False, status=1), Link()
    once_host.start(paths, services, NAME, "job-1", clock=lambda: 100.0)
    once_host.tend(paths, services, link, clock=lambda: 110.0)
    assert runner_mode.of(layout.read_meta(folder)) == "listen"
    assert ("start", NAME) in services.calls and round_of(folder) is None


def test_a_runner_newer_than_tried_is_refused(paths, folder):
    layout.write_meta(paths, folder, {**layout.read_meta(folder), "version": "2.340.0"})
    with pytest.raises(MuleboxError):
        once_host.start(paths, Services(), NAME, "job-1")
    assert round_of(folder) is None
    assert once_host.version_ok({"version": "2.339.0"}) and once_host.version_ok({})


def test_once_mode_stops_the_service_and_listen_ends_a_round(paths, folder):
    layout.write_meta(paths, folder, {**layout.read_meta(folder), "mode": "listen"})
    services = Services()
    runner_mode.set_mode(paths, NAME, "once", services)
    (folder / jit_files.ONCE).write_text(json.dumps({"grant": "job-1"}))
    runner_mode.set_mode(paths, NAME, "listen", services)
    assert services.calls == [("stop", NAME), ("once_stop", NAME), ("start", NAME)]
    assert not (folder / jit_files.ONCE).exists()


def test_once_needs_systemd(paths, folder):
    layout.write_meta(paths, folder, {**layout.read_meta(folder), "mode": "listen"})

    class Launchd:
        def runner_stop(self, name):
            pass

    with pytest.raises(runner_mode.RunnerUsageError):
        runner_mode.set_mode(paths, NAME, "once", Launchd())


def test_a_reservation_file_a_crash_left_does_not_keep_an_idle_round(paths, folder):
    services, link = Services(), Link()
    (folder / layout.RESERVATION_FILE).write_text("job-old\n")
    once_host.start(paths, services, NAME, "job-1", clock=lambda: 100.0)
    once_host.tend(paths, services, link, clock=lambda: 100.0 + once_host.NO_JOB_S)
    assert ("once_stop", NAME) in services.calls and round_of(folder) is None


def test_a_stop_that_fails_keeps_the_slot(paths, folder):
    class Stuck(Services):
        def once_stop(self, name):
            raise once_host.ServiceError("still runs")

    services, link = Stuck(), Link()
    once_host.start(paths, services, NAME, "job-1", clock=lambda: 100.0)
    once_host.tend(paths, services, link, clock=lambda: 100.0 + once_host.NO_JOB_S)
    assert round_of(folder) is not None and link.sent == []


def test_a_round_stopped_by_the_worker_is_no_failure(paths, folder):
    services, link = Services(active=False, status=143), Link()
    once_host.start(paths, services, NAME, "job-1", clock=lambda: 100.0)
    once_host.tend(paths, services, link, clock=lambda: 110.0)
    assert runner_mode.of(layout.read_meta(folder)) == "once"


def test_a_round_still_ending_keeps_the_next_grant_waiting(paths, folder):
    once_host.start(paths, Services(), NAME, "job-1")
    with pytest.raises(once_host.RoundBusy):
        once_host.start(paths, Services(), NAME, "job-2")


def test_a_round_whose_state_cannot_be_read_is_kept(paths, folder):
    class Unknown(Services):
        def once_state(self, name):
            raise once_host.ServiceError("systemctl failed")

    services, link = Unknown(), Link()
    once_host.start(paths, services, NAME, "job-1", clock=lambda: 100.0)
    once_host.tend(paths, services, link, clock=lambda: 9999.0)
    assert round_of(folder) is not None and link.sent == []
