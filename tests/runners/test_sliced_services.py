"""GitHub runners' units in slots, and listening runners moved between layouts while idle
(runners/sliced_services.py)."""

from __future__ import annotations

import json

import pytest

from mulebox.runners import jit_files, layout, runner_slots
from mulebox.runners.sliced_services import SlicedServices
from mulebox.services.base import RUNNING, STOPPED

from .slices_fakes import GRANT, SLOT, runner_folder, runner_slots as make_slots

LISTEN = "mulebox-listen-build\\x2d1.service"


class Base:
    """The user-unit manager, writing down what it was asked."""

    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.enabled, self.user = {"build-1"}, set()

    def runner_start(self, name, folder):
        self.calls.append(("runner_start", name))

    def runner_stop(self, name):
        self.calls.append(("runner_stop", name))

    def runner_state(self, name):
        return RUNNING if name in self.user else STOPPED

    def runner_boost(self, name, on):
        self.calls.append(("runner_boost", name, on))

    def runner_freeze(self, name, on):
        self.calls.append(("runner_freeze", name, on))

    def once_start(self, name, folder):
        self.calls.append(("once_start", name))

    def runner_enabled(self, name):
        return name in self.enabled

    def runner_user_active(self, name):
        return name in self.user

    def runner_halt(self, name):
        self.calls.append(("runner_halt", name))
        self.user.discard(name)

    def runner_resume(self, name):
        self.calls.append(("runner_resume", name))
        self.user.add(name)


@pytest.fixture
def setup(paths):
    slots, state, show = make_slots()
    base = Base()
    return SlicedServices(base, slots, paths), base, state, show


def jit_folder(paths):
    folder = runner_folder(paths, "build-1-abcdefgh")
    (folder / jit_files.INFO).write_text(json.dumps({"grant": GRANT}))
    return folder


def test_a_jit_runner_runs_in_its_grants_slot(setup, paths):
    sliced, base, state, show = setup
    folder = jit_folder(paths)
    sliced.runner_start("build-1-abcdefgh", folder)
    assert state.client.calls[:2] == [
        ("open", SLOT), ("start", SLOT, "run", [str(folder / "run.sh")], str(folder))]
    assert runner_slots.read(folder) == SLOT and base.calls == []
    show.active.add(f"mulebox-run-{SLOT}.service")
    assert sliced.runner_state("build-1-abcdefgh") == RUNNING
    sliced.runner_boost("build-1-abcdefgh", True)
    sliced.runner_freeze("build-1-abcdefgh", True)
    assert ("level", SLOT, True) in state.client.calls
    assert ("freeze", SLOT, True) in state.client.calls
    sliced.runner_stop("build-1-abcdefgh")
    assert ("close", SLOT) in state.client.calls


def test_a_jit_runner_runs_as_before_with_slots_unusable(setup, paths):
    sliced, base, state, _ = setup
    state.ok = False
    folder = jit_folder(paths)
    sliced.runner_start("build-1-abcdefgh", folder)
    assert base.calls == [("runner_start", "build-1-abcdefgh")]
    assert state.client.calls == [] and runner_slots.read(folder) is None
    sliced.runner_boost("build-1-abcdefgh", True)
    assert base.calls[-1] == ("runner_boost", "build-1-abcdefgh", True)


def test_a_once_round_runs_in_its_grants_slot_and_gives_it_back(setup, paths):
    sliced, base, state, show = setup
    folder = runner_folder(paths, "build-1", {"repo": "alice/example-app", "mode": "once"})
    (folder / jit_files.ONCE).write_text(json.dumps({"grant": GRANT}))
    sliced.once_start("build-1", folder)
    assert ("start", SLOT, "run", [str(folder / "run.sh"), "--once"], str(folder)) \
        in state.client.calls
    show.active.add(f"mulebox-run-{SLOT}.service")
    assert sliced.once_state("build-1") == (True, None)
    show.active.clear()
    show.status[f"mulebox-run-{SLOT}.service"] = "2"
    assert sliced.once_state("build-1") == (False, 2)
    sliced.round_done("build-1")
    assert ("close", SLOT) in state.client.calls and runner_slots.read(folder) is None


def test_once_stop_closes_the_rounds_slot(setup, paths):
    sliced, _, state, _ = setup
    folder = runner_folder(paths, "build-1", {"repo": "alice/example-app", "mode": "once"})
    (folder / jit_files.ONCE).write_text(json.dumps({"grant": GRANT}))
    sliced.once_start("build-1", folder)
    sliced.once_stop("build-1")
    assert ("close", SLOT) in state.client.calls and runner_slots.read(folder) is None


def test_an_idle_listening_runner_moves_into_its_slice(setup, paths):
    sliced, base, state, _ = setup
    folder = runner_folder(paths, "build-1")
    base.user.add("build-1")
    sliced.tend()
    assert ("runner_halt", "build-1") in base.calls
    assert ("start", "build-1", "listen", [str(folder / "run.sh")], str(folder)) \
        in state.client.calls


def test_a_busy_listening_runner_is_not_moved(setup, paths):
    sliced, base, state, _ = setup
    folder = runner_folder(paths, "build-1")
    (folder / layout.RESERVATION_FILE).write_text("{}")
    base.user.add("build-1")
    sliced.tend()
    assert base.calls == [] and state.client.calls == []


def test_a_runner_its_owner_stopped_is_left_alone(setup, paths):
    sliced, base, state, _ = setup
    runner_folder(paths, "build-1")
    base.enabled.clear()
    sliced.tend()
    assert base.calls == [] and state.client.calls == []


def test_slices_off_moves_an_idle_runner_back_to_its_user_unit(paths):
    slots, state, show = make_slots(slices=False)
    base = Base()
    sliced = SlicedServices(base, slots, paths)
    runner_folder(paths, "build-1")
    show.active.add(LISTEN)
    sliced.tend()
    assert ("close", "build-1") in state.client.calls
    assert ("runner_resume", "build-1") in base.calls


def test_a_listener_in_its_slice_is_steered_there(setup, paths):
    sliced, base, state, show = setup
    runner_folder(paths, "build-1")
    show.active.add(LISTEN)
    assert sliced.runner_state("build-1") == RUNNING
    sliced.runner_boost("build-1", True)
    assert ("level", "build-1", True) in state.client.calls and base.calls == []
    sliced.runner_stop("build-1")
    assert ("close", "build-1") in state.client.calls
    assert ("runner_stop", "build-1") in base.calls


def test_with_the_service_gone_a_stopped_runner_listens_in_its_user_unit(setup, paths):
    sliced, base, state, show = setup
    state.ok = False
    runner_folder(paths, "build-1")
    sliced.tend()
    assert base.calls == [("runner_resume", "build-1")] and state.client.calls == []
    show.active.add(LISTEN)  # one already in its slice keeps running there
    base.calls.clear()
    sliced.tend(force=True)
    assert base.calls == []


def test_tend_waits_between_rounds(setup, paths):
    sliced, base, _, _ = setup
    runner_folder(paths, "build-1")
    sliced.tend()
    count = len(base.calls)
    sliced.tend()
    assert len(base.calls) == count


def test_isolated_and_once_runners_are_not_tended(setup, paths):
    sliced, base, state, _ = setup
    runner_folder(paths, "build-1", {"repo": "alice/example-app", "mode": "once"})
    runner_folder(paths, "public-1", {"repo": "alice/example-app", "isolated": True})
    base.enabled |= {"public-1"}
    sliced.tend()
    assert base.calls == [] and state.client.calls == []
