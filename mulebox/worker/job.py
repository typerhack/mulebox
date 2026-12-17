"""State of one claimed job on this worker, from claim until its result is delivered."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from mulebox.common import branch_folder, compose, isolation
from mulebox.common.protocol import Outcome
from mulebox.worker.controls import JobControls
from mulebox.worker.job_meter import JobMeter
from mulebox.worker.logtail import LogTailer
from mulebox.worker.steps import StepTracker


def uses_docker(claim: dict[str, Any]) -> bool:
    """Whether a claimed job makes Docker resources the worker removes: a `compose:` job's
    services, an isolated job's container (isolation.py)."""
    return (compose.COMPOSE_FILES_KEY in (claim.get("env") or {})
            or bool({isolation.CAPABILITY, isolation.WALLED} & set(claim.get("needs") or ())))


def floored(claim: dict[str, Any], floor: str) -> dict[str, Any]:
    """The claim as this node runs it: with the floor `container` (node.toml), every job is
    isolated, also one whose project says nothing (isolation.py). A project that asked for
    `isolation: none` never gets here: such a node does not offer `unisolated`."""
    needs = list(claim.get("needs") or ())
    if floor != isolation.CONTAINER or isolation.CAPABILITY in needs:
        return claim
    return {**claim, "needs": [*needs, isolation.CAPABILITY]}


@dataclass
class ActiveJob:
    job_id: str
    attempt_id: str
    project: str
    tailer: LogTailer
    started_at: float  # agent clock
    last_heartbeat: float
    last_output: float = 0.0  # agent clock: the last bytes in the job's raw log
    handle: Any = None  # executor handle once the process runs
    uses_docker: bool = False  # a `compose:` or isolated job: its Docker resources are torn down
    uses_simulator: bool = False  # its simulator is removed (simulator.py)
    outcome: Outcome | None = None  # set when the job ended
    exit_code: int | None = None
    duration_s: float = 0.0
    cleanup: Any = None  # the background.Task in progress
    install: Any = None  # the background.Task installing the job's toolchain
    launch: Any = None  # starts the job once that is done
    cleaned: bool = False
    cleaning_sent: bool = False
    result_sent: bool = False
    meter: JobMeter = field(default_factory=JobMeter)
    branch: str | None = None
    folder: str | None = None  # the claim's `folder`: a shard's own beside the branch's, or None
    tree: Any = None  # the Path of the project's worktree this job runs in
    setup_key: str | None = None  # set when this job's `setup` counts once it has passed
    install_key: str | None = None  # the same for its `install`
    take: list[str] = field(default_factory=list)  # files `mulebox run --take` brings back
    taking: list[tuple[int, int, bytes]] = field(default_factory=list)  # chunks yet to send
    controls: JobControls = field(default_factory=JobControls)  # pause and boost (controls.py)
    judging: int = 0  # it could not start: its result waits for check number `judging` (agent_health.py)
    node_fault: str | None = None  # why the node, not the job, is at fault; it goes back in line
    rerun_key: str | None = None  # a compose job that may be kept if it fails (rerun.py)
    kept_env: dict[str, str] | None = None  # what a rerun of it needs again (kept.py)
    keep: bool = False  # it ended so that it is kept, if the node keeps any
    reused: Any = None  # the kept.Kept a rerun took over
    home: str | None = None  # the job whose containers, folder and ports a rerun runs with
    slot: str | None = None  # its slot under mulebox.slice, once opened (agent_slots.py)
    unkept: list[Any] = field(default_factory=list)  # kept jobs removed before it starts
    keep_files: list[str] = field(default_factory=list)  # `keep:` for `mulebox fetch` (agent_files.py)
    files_stage: str | None = None  # packing, packed or sending
    files_task: Any = None  # the background.Task packing or sending them
    files_gathered: Any = None  # the files_out.Gathered
    files_pack: Any = None  # (path, sha256) of the pack, or (None, "") with nothing found
    files_refused: str | None = None  # why the coordinator would not take them
    files_report: dict[str, Any] | None = None  # what was kept, for the result

    @property
    def folder_name(self) -> str:
        """The name of the folder under `trees/` this job runs in, before it is made too."""
        return self.tree.name if self.tree is not None else branch_folder.folder(self.branch,
                                                                                 self.folder)

    @property
    def steps(self) -> StepTracker:
        return self.tailer.steps


def job_offset(claim: dict[str, Any]) -> int:
    """Where a job back in line goes on in its log (coordinator/health.py), 0 for a new one."""
    value = claim.get("log_offset")
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0


def ended_badly(outcome: Outcome) -> bool:
    """A stage that ended this way has a failing line; a cancelled one does not."""
    return outcome in (Outcome.FAILED, Outcome.TIMED_OUT)


def outcome_for(exit_code: int, timed_out: bool) -> Outcome:
    if timed_out:
        return Outcome.TIMED_OUT
    return Outcome.PASSED if exit_code == 0 else Outcome.FAILED
