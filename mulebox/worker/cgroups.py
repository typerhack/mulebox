"""One job's CPU and network, from the files of the kernel's control groups (cgroup v2).

A job's own processes are in its systemd unit. Its compose services are in the containers' scopes,
which Docker creates: `system.slice/docker-<id>.scope` with the systemd driver, `docker/<id>` with
cgroupfs. Each container has its own network namespace, so `/proc/<pid>/net/dev` of any process
in it counts that container's traffic alone. A unit shares the machine's namespace, so a job's own
processes have no network reading, only CPU and the bytes they read and write
(`/proc/<pid>/io`: files, pipes and sockets alike, so a slow download at next to no CPU still
counts). A file that cannot be read is no reading.

With slices (M16.14) a job's slot is `mulebox.slice/mulebox-<ULID>.slice`, holding its unit and
its containers (`docker-<id>.scope`, placed there by `--cgroup-parent`): one group for all of it.
"""

from __future__ import annotations

import os
from pathlib import Path

from mulebox.common.proc import PROC
from mulebox.common.slices_feature import PARENT, runner_slice_name, slice_name
from mulebox.worker.executor import UNIT_PREFIX

ROOT = Path("/sys/fs/cgroup")
SYSTEM_SLICE = "system.slice"  # Docker's service, and with the systemd driver its containers
_USAGE = "usage_usec"


def net_bytes(text: str) -> int:
    """Received plus sent bytes of every interface but loopback, from a `net/dev` file."""
    total = 0
    for line in text.splitlines():
        name, colon, rest = line.partition(":")
        fields = rest.split()
        if colon and name.strip() != "lo" and len(fields) > 8:
            total += int(fields[0]) + int(fields[8])
    return total


def unit_group(unit: str, root: Path = ROOT) -> Path:
    """A transient `systemd-run --user` unit, in the user manager's default slice."""
    uid = os.getuid()
    return root / f"user.slice/user-{uid}.slice/user@{uid}.service/app.slice/{unit}.service"


def slot_group(slot: str, root: Path = ROOT) -> Path:
    """A job slot's slice under mulebox.slice (worker/slice_exec.py)."""
    return root / PARENT / slice_name(slot)


def runner_slot_group(runner: str, root: Path = ROOT) -> Path:
    """A listening runner's permanent slice under mulebox.slice (runners/runner_slots.py)."""
    return root / PARENT / runner_slice_name(runner)


def slot_unit_group(slot: str, root: Path = ROOT) -> Path:
    """The job's own unit in its slot, `mulebox-job-<ULID>.service`."""
    return slot_group(slot, root) / f"mulebox-job-{slot}.service"


def container_group(container: str, root: Path = ROOT, slot: str | None = None) -> Path | None:
    """A container's scope: in the job's slot first when it has one, else where Docker puts it."""
    places = [slot_group(slot, root) / f"docker-{container}.scope"] if slot else []
    for group in (*places, root / f"system.slice/docker-{container}.scope",
                  root / "docker" / container):
        if group.is_dir():
            return group
    return None


def memory_bytes(group: Path) -> int | None:
    """Memory used by everything in `group` now: `memory.current` less the page cache the kernel
    can drop at once (`inactive_file` in `memory.stat`), the working set, as the machine's own
    "used" leaves out what it could free. A build that reads many files is not counted for them."""
    try:
        current = int((group / "memory.current").read_text(encoding="ascii").strip())
    except (OSError, ValueError):
        return None
    try:
        for line in (group / "memory.stat").read_text(encoding="ascii").splitlines():
            key, _, value = line.partition(" ")
            if key == "inactive_file":
                return max(0, current - int(value))
    except (OSError, ValueError):
        pass
    return current


def job_unit_groups(root: Path = ROOT) -> list[Path]:
    """The groups of the agent job units running now (worker/executor.py `unit_name`), and the
    job slots' slices, which hold their containers too (a runner's slice is left out)."""
    try:
        units = [group for group in unit_group("x", root).parent.glob(f"{UNIT_PREFIX}*.service")
                 if group.is_dir()]
        slots = [group for group in (root / PARENT).glob("mulebox-*.slice")
                 if group.is_dir() and "\\x2d" not in group.name]
    except OSError:
        return []
    return units + slots


def cpu_seconds(group: Path) -> float | None:
    """CPU time used by everything in `group`, children included, since it was made."""
    try:
        for line in (group / "cpu.stat").read_text(encoding="ascii").splitlines():
            key, _, value = line.partition(" ")
            if key == _USAGE:
                return int(value) / 1_000_000
    except (OSError, ValueError):
        pass
    return None


def cpu_waiting_pct(group: Path) -> float | None:
    """How much of the last 10 s any task in `group` waited for a core (`cpu.pressure`, `some
    avg10`, in percent): a job short of CPU waits, one using what it asks does not. None where the
    kernel has no pressure files or the group is gone."""
    try:
        for line in (group / "cpu.pressure").read_text(encoding="ascii").splitlines():
            kind, _, rest = line.partition(" ")
            if kind == "some":
                fields = dict(part.split("=", 1) for part in rest.split() if "=" in part)
                return float(fields["avg10"])
    except (OSError, ValueError, KeyError):
        pass
    return None


def waiting_pct(groups: list[Path | None]) -> float | None:
    """The most any of a job's groups waited (its unit, its containers): they sit in different
    places, so the one that waited most says whether the job is short. None when any part could
    not be read, or was not found (None in `groups`): a starved container unread would leave a
    calm unit speaking for the job."""
    found = [cpu_waiting_pct(group) if group is not None else None for group in groups]
    return None if not found or None in found else max(v for v in found if v is not None)


def group_net_bytes(group: Path, proc: Path = PROC) -> int | None:
    """Traffic of the network namespace of the first process in `group`."""
    try:
        pids = (group / "cgroup.procs").read_text(encoding="ascii").split()
        return net_bytes((proc / pids[0] / "net" / "dev").read_text(encoding="ascii"))
    except (OSError, ValueError, IndexError):
        return None


def io_bytes(group: Path, proc: Path = PROC) -> dict[str, int] | None:
    """Bytes each process in `group` has read and written (`rchar` plus `wchar`), by pid. A
    process of another user, or one that just ended, is left out; None when the group cannot be
    read at all."""
    try:
        pids = (group / "cgroup.procs").read_text(encoding="ascii").split()
    except OSError:
        return None
    out: dict[str, int] = {}
    for pid in pids:
        try:
            text = (proc / pid / "io").read_text(encoding="ascii")
        except OSError:
            continue
        fields = dict(line.split(": ", 1) for line in text.splitlines() if ": " in line)
        try:
            out[pid] = int(fields["rchar"]) + int(fields["wchar"])
        except (KeyError, ValueError):
            continue
    return out


def runner_group(runner: str, root: Path = ROOT) -> Path | None:
    """A GitHub runner's service, `mulebox-runner@<name>.service`, in the user manager. systemd
    puts a template's instances in a slice of their own, so both places are looked at."""
    uid = os.getuid()
    apps = root / f"user.slice/user-{uid}.slice/user@{uid}.service/app.slice"
    unit = f"mulebox-runner@{runner}.service"
    once = f"mulebox-runner-once@{runner}.service"  # its `--once` round (M16.12), while one runs
    for group in (apps / "app-mulebox\\x2drunner.slice" / unit, apps / unit,
                  apps / "app-mulebox\\x2drunner\\x2donce.slice" / once, apps / once):
        if group.is_dir():
            return group
    return None
