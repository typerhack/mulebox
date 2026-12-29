"""`mulebox check` of a sharded job (docs/design.md, One job across slots).

One snapshot, then one job per shard with the group's id. The first shard uploads; the others
find the same files in the project's base and send next to nothing (delta.py). Every shard is
followed at once, on a thread of its own; its log is printed in one block, under a line naming
it, as it ends, so logs never interleave. The end is one result (shard_result.py).

`wait`, `status`, `logs` and `cancel` of a group id start from its shards as the coordinator
lists them (`group`); see shard_commands.py.
"""

from __future__ import annotations

import dataclasses
import io as textio
import queue
import threading
from pathlib import Path
from typing import Any

from mulebox.client import attention, fetch, json_end, permission_wait, report, send_job, sent_files, shard_result
from mulebox.client.job_body import submit_body
from mulebox.client.remote import request
from mulebox.client.snapshot import make_snapshot
from mulebox.client.submit import Streams, Watcher, left_out, stale_check
from mulebox.common import shards, units
from mulebox.common.config import ProjectConfig
from mulebox.common.config_jobs import JobOptions, for_job
from mulebox.common.errors import MuleboxError
from mulebox.common.protocol import MessageType

POLL_S = 0.5  # how often the main thread looks up from waiting, so Ctrl-C is felt
OLD_NODE = ("the node's mulebox is older than shards: they run, but one after another, as each "
            "waits for the branch's folder. `mulebox setup <host>` upgrades it")


def of(project: ProjectConfig, name: str) -> shards.Shards:
    return project.job_options.get(name, JobOptions()).shards


def alone(project: ProjectConfig, name: str, shard: str) -> tuple[ProjectConfig, str, dict]:
    """`check <job> --shard <name>`: the project with that shard as a job of its own, and what
    its submit adds: the shard's own folder on the node, so a `--from-stage` rerun reads the
    same files its kept containers mount (a folder needs a group: one of its own)."""
    found = dict(of(project, name))
    if shard not in found:
        known = ", ".join(found) or "none"
        raise ValueError(f"job {name!r} has no shard {shard!r} (shards: {known})")
    target = shards.job_name(name, shard)
    options = dataclasses.replace(project.job_options[name], shards=())
    folder = shards.folder_of(tuple(found.items()), shard)
    extra = {"group": shards.new_group(), "folder": folder} if folder else {}
    return dataclasses.replace(project, jobs={**project.jobs, target: found[shard]},
                               job_options={**project.job_options, target: options}), target, extra


@dataclasses.dataclass
class Shard:
    name: str
    job_id: str
    result: dict[str, Any] | None = None  # set once it ended
    watcher: Watcher | None = None
    kept: bool = True  # the coordinator kept the group (an older one does not)


def run(project: ProjectConfig, name: str, root: Path, remote: Any,
        streams: Streams | None = None, *, detach: bool = False, again: bool = False,
        where: dict[str, Any] | None = None, fewer_tests: str | None = None,
        keep: tuple[str, ...] = ()) -> int:
    """Send every shard of job `name` and follow them; the group's exit code."""
    io = streams or Streams()
    groups = of(project, name)
    project, dropped = for_job(project, name)
    project = fetch.with_keep(project, keep)
    if dropped and (project.compose or project.host_ports):
        report.status(io.err, left_out(dropped))
    snap = make_snapshot(root, project.exclude, project.ignore_changes)
    sent_files.note(snap.commit)
    group, sent = shards.new_group(), []
    try:
        report.status(io.err, f"snapshot {snap.files} files, {units.size(snap.size)}")
        for shard, command in groups:
            body = submit_body(project, shards.job_name(name, shard), ["bash", "-e", "-c", command],
                               snap, detach, reuse=False, where=where,
                               fewer_tests=fewer_tests, group=group,
                               folder=shards.folder_of(groups, shard))
            reply = permission_wait.submit(remote, body, permission_wait.Waiter(
                io.err, not detach, io.sleep, io.clock)).body
            if not sent:
                attention.tell(reply, io.err)
                report.dashboard_hint(io.err, reply)
                if reply.get("group") != group and "already" not in reply:
                    report.status(io.err, OLD_NODE)
            sent.append(_sent(shard, reply, io))
            sent[-1].kept = reply.get("group") == group
            send_job.upload(remote, sent[-1].job_id, reply, snap, io.err)
        snap.discard()
        report.status(io.err, f"group {group} ({project.project} {name}): {len(sent)} shards, "
                      + ", ".join(f"{s.name} {s.job_id}" for s in sent))
        if detach:
            return _left_running(group, sent, io, kept=sent[0].kept)
        follow(remote, sent, io)
    except KeyboardInterrupt:
        return cancel(remote, sent, io)
    finally:
        snap.discard()
    stale_check(root, project, snap.fingerprint, io)
    return shard_result.finish(group, sent, io.err)


def _sent(shard: str, reply: dict[str, Any], io: Streams) -> Shard:
    already = reply.get("already")
    if not isinstance(already, dict):
        return Shard(shard, reply["job_id"])
    report.status(io.err, f"shard {shard}: {attention.already_line(already)}")
    done = already if already.get("state") == "finished" else None
    return Shard(shard, reply["job_id"], result=done)


def _left_running(group: str, sent: list[Shard], io: Streams, kept: bool = True) -> int:
    if not kept:  # an older coordinator: no group to wait on, only its jobs
        for shard in sent:
            io.out.write(f"{shard.job_id}\n")
        io.out.flush()
        json_end.record(detached=True, jobs={s.name: s.job_id for s in sent})
        report.status(io.err, "the coordinator is older than shards, so there is no group to come "
                      "back to: wait on each job, " + ", ".join(
                          f"mulebox wait {s.job_id} ({s.name})" for s in sent))
        return 0
    io.out.write(f"{group}\n")
    io.out.flush()
    json_end.record(group=group, detached=True, jobs={s.name: s.job_id for s in sent})
    report.status(io.err, f"group {group} runs on without this client. Its output and result, "
                  f"once it ends: mulebox wait {group}, in the background")
    return 0


def follow(remote: Any, sent: list[Shard], io: Streams, lease: bool = True) -> None:
    """Follow every shard still to end; print each one's log in one block as it ends."""
    ended: queue.Queue[tuple[Shard, BaseException | None]] = queue.Queue()
    left = [s for s in sent if s.result is None]
    for shard in left:
        shard.watcher = Watcher(remote, Streams(out=textio.StringIO(), err=Said(shard.name, io.err),
                                                sleep=io.sleep, clock=io.clock))
        shard.watcher.job_id = shard.job_id
        threading.Thread(target=_follow_one, args=(shard, lease, ended), daemon=True,
                         name=f"mulebox-shard-{shard.name}").start()
    lost: list[BaseException] = []
    for done in range(1, len(left) + 1):
        shard, error = _next(ended)
        if error is not None:
            lost.append(error)
            report.status(io.err, f"shard {shard.name}: {error}")
            continue
        assert shard.result is not None and shard.watcher is not None
        report.status(io.err, f"shard {shard.name} {shard_result.words(shard.result)}, "
                      f"{len(left) - done} of {len(sent)} left; its log:")
        io.out.write(shard.watcher.io.out.getvalue())
        io.out.flush()
    if lost:
        raise lost[0]


class Said:
    """A shard's notices as they come (its place in line, a check-in question, a stuck warning,
    a lost connection), each line named after the shard; its log stays buffered."""

    _lock = threading.Lock()

    def __init__(self, name: str, err: Any) -> None:
        self.name, self.err, self.part = name, err, ""

    def write(self, text: str) -> int:
        self.part += text
        *lines, self.part = self.part.split("\n")
        with self._lock:
            for line in lines:
                said = line.removeprefix(report.PREFIX)
                self.err.write(f"{report.PREFIX if said != line else ''}shard {self.name}: {said}\n")
            self.err.flush()
        return len(text)

    def flush(self) -> None:
        pass

    def isatty(self) -> bool:
        return False


def _next(ended: queue.Queue) -> tuple[Shard, BaseException | None]:
    while True:
        try:
            return ended.get(timeout=POLL_S)
        except queue.Empty:
            continue


def _follow_one(shard: Shard, lease: bool, ended: queue.Queue) -> None:
    try:
        assert shard.watcher is not None
        shard.result = shard.watcher.follow(lease=lease)
        ended.put((shard, None))
    except BaseException as exc:  # noqa: BLE001 - told to the main thread, which decides
        ended.put((shard, exc if isinstance(exc, (MuleboxError, OSError)) else
                   MuleboxError(f"lost shard {shard.name}: {exc}")))


def cancel(remote: Any, sent: list[Shard], io: Streams) -> int:
    """Ctrl-C: every shard that has not ended is cancelled; nothing waits for it to confirm."""
    for shard in sent:
        if shard.result is None:
            report.status(io.err, f"cancelling shard {shard.name} ({shard.job_id})")
            try:
                remote.call(request(MessageType.CANCEL, job_id=shard.job_id))
            except (MuleboxError, OSError) as exc:
                report.status(io.err, f"cancel of {shard.job_id} failed: {exc}")
    if not sent:
        report.status(io.err, "cancelled before the job was submitted")
    return report.EXIT_CANCELLED
