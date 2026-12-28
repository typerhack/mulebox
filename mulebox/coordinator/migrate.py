"""Schema upgrades for the coordinator store, run by `Store.open` in its write transaction.

A new database is created at the current version by store._SCHEMA. An older one is
brought forward one version at a time; each step only adds columns, so jobs written by an
older mulebox stay readable. A database from a newer mulebox is refused, unless it says an
older one may still use it (M23.13): the store keeps `readable_from` in meta, the lowest schema
version whose mulebox reads and writes it correctly, and a mulebox whose own version is at least
that opens it as it is, changing nothing. So a version put back by a failed upgrade trial
(design.md, Upgrades on trial) keeps its node up over the store the newer one migrated, with
every job sent during the trial. A step that only adds columns with a default, or tables,
leaves `READABLE_FROM` as it is; a step an older mulebox would misread (a column it must fill,
a meaning changed) raises it to its own new version. Only a mulebox that knows `readable_from`
(1.109.13 and later) can open a newer store; an older one refuses it as before.

A table an older mulebox can ignore goes in store._SCHEMA alone (IF NOT EXISTS) with no new
version, so the version before an upgrade still opens the store if the upgrade goes back by
itself (design.md, Upgrades on trial): run_limits.py, job_marks.py and steer_log.py are such.

- 1 -> 2 (reservations for GitHub runners, docs/interfaces-m3.md): `jobs.kind` (default
  'job'), `jobs.pinned_worker`, `jobs.runner`, `jobs.run_url`, `workers.slots`.
- 2 -> 3: `jobs.env` (the project's `env:` values, JSON, default '{}').
- 3 -> 4: `workers.toolchains` (JSON, name to versions) and `workers.version`; NULL until a
  worker reports them.
- 4 -> 5: `jobs.detached` (default 0): the job does not depend on its client (leases.py).
- 5 -> 6: the `job_steps` table (steps.py). Only adds a table. The same statement is in
  store._SCHEMA, which runs first, so it says IF NOT EXISTS.
- 6 -> 7: `jobs.env_order` (JSON list, default '[]'): the order of `env:` in the file, which a
  JSON object sorted on the wire and in the store loses.
- 7 -> 8: `jobs.stop_reason`, `jobs.activity` (JSON, default '{}') and `jobs.active_at`
  (attendance.py). An open detached job gets a new client lease: nothing renewed it before, so
  it would count as unattended since the day it started and could stop at the first sweep.
- 8 -> 9: `jobs.check_in_ok` (default 0, the last check-in the agent answered, attendance.py) and
  `jobs.told_at` (reuse.py). Jobs that already finished count as told, or a first command after
  an upgrade would report the whole history.
- 9 -> 10: `workers.disk_free` (bytes on its fullest disk, common/disk.py), NULL until reported.
- 10 -> 11: `jobs.install`, the job's `install` line (worker/install_step.py).
- 11 -> 12: `jobs.worker_version`, the mulebox that ran the job (reuse.py); NULL on older jobs.
- 12 -> 13: `job_steps.network_lost`, a stage that printed a lost connection (usual.py).
- 13 -> 14: `jobs.client_os`, the dev machine's system, for the dashboard; NULL on older jobs and CI.
- 14 -> 15: `workers.draining` (default 0): a draining worker claims no new job (machine_api.py).
- 15 -> 16: `workers.load`, JSON of the machine's `cpu_pct`, `cores` and `mem_pct` as the worker
  last reported them (common/proc.py HostLoad); NULL until it does.
- 16 -> 17: `jobs.ci_result` (JSON, default '{}'): how a GitHub job went, read by the runner's
  completed hook (runners/diary.py). Empty on agent jobs and on reservations released before it,
  whose `passed` only meant the slot was given back.
- 17 -> 18: `jobs.take` (JSON list, default '[]'): files `mulebox run --take` brings back
  (coordinator/taken.py).
- 18 -> 19: the `clients` table: each dev machine's mulebox and skill state (clients.py).
- 19 -> 20: `jobs.paused`, `jobs.priority` and `jobs.boost` (default 0): the owner's controls on
  a job (job_control.py).
- 20 -> 21: `workers.settings` (JSON: the `slots` and `priority` a worker last reported, and why a
  change could not be written), `workers.wanted` (JSON, a change its owner asked for that the
  worker has yet to apply) and `workers.wanted_at` (node_settings.py); NULL until set.
- 21 -> 22: `jobs.pin_side`, `jobs.pin_job` and `jobs.pin_order`: a job moved by hand, at the
  front or just ahead of or behind another job's place (line.py), NULL for the others; and
  `jobs.workflow`, a GitHub run's workflow name from its runner's hook, for the order rules.
- 22 -> 23: `jobs.deferred_at`, when a node first left a job to a better node (node_choice.py),
  so that wait is bounded from then and not from the job's arrival; NULL until then.
- 26 -> 27: `setting_asks` and `setting_changes`: agents' requests for more space and the
  settings history (setting_asks.py, setting_changes.py).
- 23 -> 24: `project_orders`, `project reset` and `clean` for every node (project_orders.py).
- 27 -> 28: `jobs.stuck_after_min`, a project's own longer limit before its job looks stuck
  (common/stuck.py); NULL for the node's.
- 28 -> 29: `jobs.tests` (JSON, default '{}'), the test settings a job was sent with and the tests it ran
  (test_proof.py); empty for older jobs.
- 29 -> 30: `jobs.usage` (JSON, default '{}'), a run's peak cores and memory (usage_report.py).
- 30 -> 31: the usage of agent jobs measured by 1.36.0 and 1.37.0 is dropped: their meter added
  a compose container's whole past CPU into the reading it was first seen in (a job read 10.9
  cores on an 8-core node). GitHub runs' meter never did, so theirs stay.
- 31 -> 32: `jobs.size` (JSON, default '{}'), the cores and memory a job declared (sizes.py);
  empty: one slot's share of its node.
- 32 -> 33: `workers.health` (JSON: the failing checks, withheld capabilities and rest a worker
  last reported, coordinator/health.py), NULL for a healthy or older worker; `workers.check_asked`,
  when `mulebox machine check` asked the node to check itself now; and `jobs.retries` (default 0),
  how often a job went back in line because its node could not set it up.
- 33 -> 34: `clients.install`, how a dev machine installed mulebox (common/upgrade.py KINDS), so
  the dashboard names its upgrade; NULL until it says.
- 34 -> 35: `jobs.from_stage` and `jobs.reuses`, a rerun's stage and the kept job it takes over,
  and `workers.kept`, the failed jobs a worker keeps for a rerun (coordinator/kept.py, rerun.py).
- 35 -> 36: `jobs.keep_files` (JSON list, default '[]'), what a job keeps for `mulebox fetch`, and
  `jobs.files` (JSON), what it kept: count, bytes and what was left out (coordinator/files.py).
- 36 -> 37: `jobs.hold_slots`, how many of its node's slots a hold takes, 0 for the whole node
  (coordinator/node_hold.py).
- 37 -> 38: `jobs.group_id`, the group of a sharded job's shards, and `jobs.folder`, the folder of
  its own a shard after the first runs in on a node (common/shards.py); NULL for other jobs.
- 38 -> 39: the `ci_steps` table, a GitHub job's steps as its runner's diary gives them
  (coordinator/ci_steps.py), kept apart from `job_steps`, whose stages mulebox names.
- 39 -> 40: `workers.commands` (JSON, name to path), the tools a job finds on the node
  (worker/tool_path.py); NULL until reported.
- 40 -> 41: `jobs.git_commit`, the commit the files sent are exactly ("" when they are not),
  `jobs.git_tree`, those files told the git way, and `jobs.left_out`, the commit's entries not
  sent (client/git_tree.py, M34.1); NULL from a client too old to say.
- 41 -> 42: `jobs.scope`, `related` for a run of only the tests a change touches
  (common/related_jobs.py, M34.2); NULL for every other job.
- 42 -> 43: the `gate_answers` table, each answer to CI's question whether its files passed
  (coordinator/passed.py, M34.4).
- 43 -> 44: `gate_modes` and `gate_mode_changes`, smart or standard CI for the node and per
  project, and who switched it (coordinator/gate_mode.py, M34.7).
- 44 -> 45: `jobs.narrows`, the full job a related run stands in for, and `gate_answers.usual_s`,
  that job's usual length when a yes was given, for the time saved (time_saved.py, M34.6).
- 45 -> 46: `job_steps.max_gap_s`, a stage's longest quiet between lines (worker/steps.py), for
  "Quiet, as usual" (common/quiet_verdicts.py, M33.13); NULL for older rows.
- 46 -> 47: `retirements` and `retire_cleanups`, retired projects and their cleanup on each
  node (coordinator/retired.py, M33.4). Only tables: an older mulebox ignores them.
- 47 -> 48: `gate_answers.asked_by`, the runner row that asked (gate_answers.py, M33.14); NULL
  for older answers and from an older mulebox, which ignores the column.
- 48 -> 49: `ci_steps.step_id`, `asks` and `condition`: a GitHub step's `id:`, whether its script
  runs `mulebox passed`, and the `if:` it was skipped on (ci_steps.py, M34.8); NULL from an older worker, and an older mulebox ignores them.
- 49 -> 50: `workers.slices` (JSON), how a worker's job slices stand (common/slices_feature.py,
  M16.14); NULL until a worker reports it, and an older mulebox ignores it.
- 50 -> 51: `image_sources` and `image_source_changes`, where jobs pull Docker images from
  (coordinator/image_sources.py, M16.17). Only tables: an older mulebox ignores them.
- 51 -> 52: `workers.internet` (JSON), whether a worker reaches the internet, and
  `workers.internet_asked`, when Check now asked it to check (coordinator/internet.py, M33.16);
  NULL until used, and an older mulebox ignores them.
- 52 -> 53: `ci_steps.skipped_on`, the `id:` of the step whose yes alone skipped a GitHub step
  (ci_steps.py, M34.8); NULL from an older worker, and an older mulebox ignores it.
- 53 -> 54: `same_work_paths` and `same_work_pairs`, branches that waited with the same job
  (coordinator/same_work.py, M34.9). Only tables: an older mulebox ignores them.
- 54 -> 55: `clients.icon` and `workers.icon` (JSON), where a machine's icon in its desktop's bar
  stands (coordinator/bar_icons.py, M31.6); NULL until it says, and an older mulebox ignores them.
- 55 -> 56: `jobs.download`, the project's step run while a job waits in line (M16.22); NULL for none.
- 56 -> 57: `workers.fresh_data` and `workers.data_asked` (JSON) and `data_off`, data projects keep fresh
  on the nodes (M16.23; coordinator/fresh_data_tables.py); an older mulebox ignores them.
"""

import sqlite3

from mulebox.coordinator import ci_steps, clients, fresh_data_tables, gate_answers, image_source_tables, retired, same_work_tables

from mulebox.common.errors import MuleboxError

from mulebox.coordinator.migrate_tables import (JOB_STEPS, PROJECT_BRANCHES, PROJECT_ORDERS,
                                                 SETTING_ASKS, SETTING_CHANGES, STORAGE_KEEPS,
                                                 STORAGE_SWEEPS)

_STEPS: dict[int, tuple[str, ...]] = {
    1: (
        "ALTER TABLE jobs ADD COLUMN kind TEXT NOT NULL DEFAULT 'job'",
        "ALTER TABLE jobs ADD COLUMN pinned_worker TEXT",
        "ALTER TABLE jobs ADD COLUMN runner TEXT",
        "ALTER TABLE jobs ADD COLUMN run_url TEXT",
        "ALTER TABLE workers ADD COLUMN slots INTEGER",
    ),
    2: ("ALTER TABLE jobs ADD COLUMN env TEXT NOT NULL DEFAULT '{}'",),
    3: ("ALTER TABLE workers ADD COLUMN toolchains TEXT",
        "ALTER TABLE workers ADD COLUMN version TEXT"),
    4: ("ALTER TABLE jobs ADD COLUMN detached INTEGER NOT NULL DEFAULT 0",),
    5: (JOB_STEPS,),
    6: ("ALTER TABLE jobs ADD COLUMN env_order TEXT NOT NULL DEFAULT '[]'",),
    7: ("ALTER TABLE jobs ADD COLUMN stop_reason TEXT",
        "ALTER TABLE jobs ADD COLUMN activity TEXT NOT NULL DEFAULT '{}'",
        "ALTER TABLE jobs ADD COLUMN active_at REAL",
        "UPDATE jobs SET client_lease_until = CAST(strftime('%s', 'now') AS REAL) + 300 "
        "WHERE detached = 1 AND state != 'finished'"),
    8: ("ALTER TABLE jobs ADD COLUMN check_in_ok INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE jobs ADD COLUMN told_at REAL",
        "UPDATE jobs SET told_at = finished_at WHERE state = 'finished'"),
    9: ("ALTER TABLE workers ADD COLUMN disk_free INTEGER",),
    10: ("ALTER TABLE jobs ADD COLUMN install TEXT",),
    11: ("ALTER TABLE jobs ADD COLUMN worker_version TEXT",),
    12: ("ALTER TABLE job_steps ADD COLUMN network_lost INTEGER NOT NULL DEFAULT 0",),
    13: ("ALTER TABLE jobs ADD COLUMN client_os TEXT",),
    14: ("ALTER TABLE workers ADD COLUMN draining INTEGER NOT NULL DEFAULT 0",),
    15: ("ALTER TABLE workers ADD COLUMN load TEXT",),
    16: ("ALTER TABLE jobs ADD COLUMN ci_result TEXT NOT NULL DEFAULT '{}'",),
    17: ("ALTER TABLE jobs ADD COLUMN take TEXT NOT NULL DEFAULT '[]'",),
    18: (clients.TABLE,),
    19: ("ALTER TABLE jobs ADD COLUMN paused INTEGER NOT NULL DEFAULT 0",
         "ALTER TABLE jobs ADD COLUMN priority INTEGER NOT NULL DEFAULT 0",
         "ALTER TABLE jobs ADD COLUMN boost INTEGER NOT NULL DEFAULT 0"),
    20: ("ALTER TABLE workers ADD COLUMN settings TEXT",
         "ALTER TABLE workers ADD COLUMN wanted TEXT",
         "ALTER TABLE workers ADD COLUMN wanted_at REAL"),
    21: ("ALTER TABLE jobs ADD COLUMN pin_side TEXT",
         "ALTER TABLE jobs ADD COLUMN pin_job TEXT",
         "ALTER TABLE jobs ADD COLUMN pin_order REAL",
         "ALTER TABLE jobs ADD COLUMN workflow TEXT"),
    22: ("ALTER TABLE jobs ADD COLUMN deferred_at REAL",),
    23: (PROJECT_ORDERS,),
    24: (STORAGE_KEEPS, "ALTER TABLE workers ADD COLUMN storage TEXT"),
    25: (PROJECT_BRANCHES, STORAGE_SWEEPS),
    26: (SETTING_ASKS, SETTING_CHANGES),
    27: ("ALTER TABLE jobs ADD COLUMN stuck_after_min INTEGER",),
    28: ("ALTER TABLE jobs ADD COLUMN tests TEXT NOT NULL DEFAULT '{}'",),
    29: ("ALTER TABLE jobs ADD COLUMN usage TEXT NOT NULL DEFAULT '{}'",),
    30: ("UPDATE jobs SET usage = '{}' WHERE kind = 'job' "
         "AND worker_version IN ('1.36.0', '1.37.0')",),
    31: ("ALTER TABLE jobs ADD COLUMN size TEXT NOT NULL DEFAULT '{}'",),
    32: ("ALTER TABLE workers ADD COLUMN health TEXT",
         "ALTER TABLE workers ADD COLUMN check_asked REAL",
         "ALTER TABLE jobs ADD COLUMN retries INTEGER NOT NULL DEFAULT 0"),
    33: ("ALTER TABLE clients ADD COLUMN install TEXT",),
    34: ("ALTER TABLE jobs ADD COLUMN from_stage TEXT",
         "ALTER TABLE jobs ADD COLUMN reuses TEXT",
         "ALTER TABLE workers ADD COLUMN kept TEXT"),
    35: ("ALTER TABLE jobs ADD COLUMN keep_files TEXT NOT NULL DEFAULT '[]'",
         "ALTER TABLE jobs ADD COLUMN files TEXT NOT NULL DEFAULT 'null'"),
    36: ("ALTER TABLE jobs ADD COLUMN hold_slots INTEGER NOT NULL DEFAULT 0",),
    37: ("ALTER TABLE jobs ADD COLUMN group_id TEXT",
         "ALTER TABLE jobs ADD COLUMN folder TEXT"),
    38: (ci_steps.TABLE,),
    39: ("ALTER TABLE workers ADD COLUMN commands TEXT",),
    40: ("ALTER TABLE jobs ADD COLUMN git_commit TEXT",
         "ALTER TABLE jobs ADD COLUMN git_tree TEXT",
         "ALTER TABLE jobs ADD COLUMN left_out INTEGER"),
    41: ("ALTER TABLE jobs ADD COLUMN scope TEXT",),
    42: (gate_answers.TABLE,),
    43: gate_answers.MODE_TABLES,
    44: ("ALTER TABLE jobs ADD COLUMN narrows TEXT",
         "ALTER TABLE gate_answers ADD COLUMN usual_s REAL"),
    45: ("ALTER TABLE job_steps ADD COLUMN max_gap_s REAL",),
    46: retired.TABLES,
    47: ("ALTER TABLE gate_answers ADD COLUMN asked_by TEXT",),
    48: ci_steps.NEW_COLUMNS,
    49: ("ALTER TABLE workers ADD COLUMN slices TEXT",),
    50: image_source_tables.TABLES,
    51: ("ALTER TABLE workers ADD COLUMN internet TEXT",
         "ALTER TABLE workers ADD COLUMN internet_asked REAL"),
    52: ci_steps.SKIPPED_ON,
    53: same_work_tables.TABLES,
    54: ("ALTER TABLE clients ADD COLUMN icon TEXT", "ALTER TABLE workers ADD COLUMN icon TEXT"),
    55: ("ALTER TABLE jobs ADD COLUMN download TEXT",),
    56: fresh_data_tables.STEPS,
    57: image_source_tables.TRIES,
}
# Indexes on columns that older schemas lack; created once the columns exist.
_INDEXES = (
    "CREATE INDEX IF NOT EXISTS jobs_kind ON jobs (kind, state, pinned_worker)",
    "CREATE INDEX IF NOT EXISTS jobs_project ON jobs (project, job, seq)",
    # The recent finished jobs, read every second by the dashboard: without it SQLite sorted
    # every finished job to keep 20 (9.7 ms on 1273 jobs, 1.5 ms with it).
    "CREATE INDEX IF NOT EXISTS jobs_finished ON jobs (state, finished_at, seq)",
    "CREATE INDEX IF NOT EXISTS jobs_group ON jobs (group_id)",
    # The gate jobs, read with every dashboard snapshot (gate_mark.py, M33.12): related runs
    # are a few of the jobs, and each project asks CI about one or two jobs.
    "CREATE INDEX IF NOT EXISTS jobs_related ON jobs (project, narrows) WHERE scope IS NOT NULL",
    "CREATE INDEX IF NOT EXISTS gate_answers_job ON gate_answers (project, job)",
    # Read with every claim, twice a second for each node, so never from the jobs themselves,
    # whose rows are large: a project's names in another case (retire_cleanup.py), and each
    # branch's last job (branch_lists.py). And the orders a node has yet to take.
    "CREATE INDEX IF NOT EXISTS jobs_folded ON jobs (lower(project), project, created_at)",
    "CREATE INDEX IF NOT EXISTS jobs_branches ON jobs (project, branch, client, created_at, "
    "kind)",
    "CREATE INDEX IF NOT EXISTS project_orders_waiting ON project_orders (worker, created_at) "
    "WHERE taken_at IS NULL",
)


# The lowest schema version whose mulebox can read and write a store at this version's schema
# (store.SCHEMA_VERSION): raise it to the new version with any step an older mulebox would
# misread, keep it with a step that only adds (tests/coordinator/test_migration.py checks it).
READABLE_FROM = 40


class SchemaTooNew(MuleboxError):
    """The store was written by a newer mulebox."""

    error_code = "node.store"


def current_version(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
    return int(row[0])


def readable_from(conn: sqlite3.Connection) -> int:
    """The lowest schema version that may use this store; its own version when it says none."""
    row = conn.execute("SELECT value FROM meta WHERE key = 'readable_from'").fetchone()
    return int(row[0]) if row is not None else current_version(conn)


def old_shapes(conn: sqlite3.Connection) -> None:
    """Bring two tables made by 1.168.2 to 1.169.0 to today's shape, before the schema is made:
    `far_waits` (counts of the last minute only) is made again, `node_picks` gets `left_at`."""
    def columns(table: str) -> set[str]:
        return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}

    if "whom" in columns("far_waits"):
        conn.execute("DROP TABLE far_waits")
    if (picks := columns("node_picks")) and "left_at" not in picks:
        conn.execute("ALTER TABLE node_picks ADD COLUMN left_at REAL")


def upgrade(conn: sqlite3.Connection, target: int, floor: int = READABLE_FROM) -> int:
    """Bring the schema to `target` inside the caller's transaction; return the old version.
    A store from a newer mulebox that this one may still use is left as it is."""
    found = current_version(conn)
    if found > target:
        if readable_from(conn) > target:
            raise SchemaTooNew(
                f"the mulebox store has schema version {found}, this mulebox knows up to "
                f"{target}; upgrade mulebox on this machine: `mulebox setup <host>` from a dev "
                "machine on the newer mulebox"
            )
        return found  # a newer store this version may use (a failed upgrade went back)
    for version in range(found, target):
        for statement in _STEPS[version]:
            conn.execute(statement)
        conn.execute("UPDATE meta SET value = ? WHERE key = 'schema_version'",
                     (str(version + 1),))
    conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('readable_from', ?)",
                 (str(floor),))
    for statement in _INDEXES:
        conn.execute(statement)
    return found
