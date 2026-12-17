"""Which slot a GitHub runner's run is in, read from its folder (runners/runner_slots.py), and the
service's side of it (runners/runner_slices.py)."""

from __future__ import annotations

import json

from mulebox.runners import jit_files, runner_slots
from mulebox.services.base import ServiceError

from .slices_fakes import GRANT, SLOT, runner_folder, runner_slots as make_slots

OTHER = "01JFZ8D4X2K3M4N5P6Q7R8S9TW"


def test_a_jit_runners_slot_counts_while_its_folder_is_there(paths):
    folder = runner_folder(paths, "build-1-abcdefgh")
    (folder / jit_files.INFO).write_text(json.dumps({"grant": GRANT}))
    runner_slots.write(paths, folder, SLOT)
    assert runner_slots.round_slot(folder) == SLOT
    assert runner_slots.held(paths) == {SLOT}


def test_a_once_rounds_slot_counts_only_while_its_round_names_that_grant(paths):
    folder = runner_folder(paths, "build-1", {"repo": "alice/example-app", "mode": "once"})
    runner_slots.write(paths, folder, SLOT)
    assert runner_slots.round_slot(folder) is None  # no round: a file left from one
    (folder / jit_files.ONCE).write_text(json.dumps({"grant": GRANT}))
    assert runner_slots.round_slot(folder) == SLOT
    (folder / jit_files.ONCE).write_text(json.dumps({"grant": "job-" + OTHER}))
    assert runner_slots.round_slot(folder) is None


def test_an_isolated_rounds_slot_counts_and_is_not_read_as_a_host_runs(paths, tmp_path):
    folder = runner_folder(paths, "public-1", {"repo": "alice/example-app", "isolated": True})
    runner_slots.write(paths, folder, SLOT)
    assert runner_slots.round_slot(folder) == SLOT
    group = tmp_path / "cg" / "mulebox.slice" / f"mulebox-{SLOT}.slice"
    group.mkdir(parents=True)
    assert runner_slots.group_of(paths, "public-1", tmp_path / "cg") is None


def test_a_slot_file_that_names_no_ulid_is_ignored(paths):
    folder = runner_folder(paths, "build-1-abcdefgh")
    (folder / jit_files.INFO).write_text("{}")
    (folder / runner_slots.SLOT_FILE).write_text("../../etc\n")
    assert runner_slots.round_slot(folder) is None
    assert runner_slots.held(paths) == set()


def test_registered_runners_are_the_runner_folders(paths):
    runner_folder(paths, "build-1")
    jit = runner_folder(paths, "build-1-abcdefgh")
    (jit / jit_files.INFO).write_text("{}")
    assert runner_slots.registered(paths) == {"build-1"}


def test_a_host_runs_group_is_its_rounds_slice_or_its_permanent_one(paths, tmp_path):
    root = tmp_path / "cg"
    folder = runner_folder(paths, "build-1-abcdefgh")
    (folder / jit_files.INFO).write_text("{}")
    runner_slots.write(paths, folder, SLOT)
    assert runner_slots.group_of(paths, "build-1-abcdefgh", root) is None  # not made yet
    round_group = root / "mulebox.slice" / f"mulebox-{SLOT}.slice"
    round_group.mkdir(parents=True)
    assert runner_slots.group_of(paths, "build-1-abcdefgh", root) == round_group
    runner_folder(paths, "build-1")
    listen = root / "mulebox.slice" / "mulebox-runner\\x2dbuild\\x2d1.slice"
    listen.mkdir()
    assert runner_slots.group_of(paths, "build-1", root) == listen


def test_a_runner_unit_starts_with_the_runners_env_and_a_fresh_log(paths):
    slots, state, _ = make_slots()
    folder = runner_folder(paths, "build-1")
    (folder / ".mulebox-unit.log").write_text("old")
    unit = slots.start("build-1", "listen", [str(folder / "run.sh")], folder)
    assert unit == "mulebox-listen-build-1"
    assert ("start", "build-1", "listen", [str(folder / "run.sh")], str(folder)) \
        in state.client.calls
    env = dict(e.split("=", 1) for e in state.client.env.decode().split("\0") if e)
    assert env["RUNNER_MANUALLY_TRAP_SIG"] == "1" and env["PATH"] == "/usr/bin"
    assert (folder / ".mulebox-unit.log").read_text() == ""


def test_a_slot_held_is_named_before_it_opens_and_forgotten_on_close(paths):
    slots, state, _ = make_slots()
    folder = runner_folder(paths, "public-1", {"isolated": True})
    assert slots.open_held(paths, folder, SLOT)
    assert runner_slots.read(folder) == SLOT and ("open", SLOT) in state.client.calls
    slots.close_held(paths, folder)
    assert runner_slots.read(folder) is None and ("close", SLOT) in state.client.calls


def test_no_slot_is_held_when_slots_are_off(paths):
    slots, state, _ = make_slots(slices=False)
    folder = runner_folder(paths, "public-1", {"isolated": True})
    assert not slots.open_held(paths, folder, SLOT)
    assert runner_slots.read(folder) is None and state.client.calls == []


def test_setting_a_closed_slot_back_to_normal_is_no_error(paths):
    slots, state, _ = make_slots()
    state.client.missing.add(SLOT)
    slots.level(SLOT, False)
    slots.freeze(SLOT, False)
    try:
        slots.level(SLOT, True)
    except ServiceError:
        pass
    else:
        raise AssertionError("a boost of a slot that is gone must fail")


def test_a_units_state_reads_systemctl(paths):
    slots, _, show = make_slots()
    show.active.add("mulebox-run-x.service")
    show.status["mulebox-run-y.service"] = "1"
    assert slots.unit_state("mulebox-run-x.service") == ("active", 0)
    assert slots.unit_state("mulebox-run-y.service") == ("failed", 1)
    assert slots.unit_state("mulebox-run-z.service")[0] == "not-found"
    assert slots.active("mulebox-run-x.service") and not slots.active("mulebox-run-z.service")
