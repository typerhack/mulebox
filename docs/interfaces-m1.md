# Interfaces for M1.4 - M1.8 (coordinator, worker, client, install)

Contract for the parallel build of the rest of M1. Shared modules: [interfaces.md](interfaces.md).
Design: [design.md](design.md). Changes to this file go through the integrator.

## Decisions for M1 (simplifications, revisit later)

- **Full snapshot, no worker-side clone.** The client sends a tar.gz of the worktree (tracked +
  untracked, not ignored, minus excludes). The worker extracts it; no git remote access is
  needed on nodes. Delta uploads against a cached base are a parking-lot item.
- **No coordinator socket daemon for requests.** `mulebox rpc` opens the SQLite store
  directly (WAL mode, `busy_timeout`, `BEGIN IMMEDIATE` for writes). The coordinator
  service (`mulebox coordinator serve`) only runs periodic sweeps (lease expiry, recovery).
- **One node in M1.** Worker and coordinator run on the same machine as two systemd user
  services. The worker talks to the coordinator through `CoordinatorLink`; M1 ships the
  local link (direct calls) and the ssh link (for M5).
- **Leases.** Client lease 300 s (was 120 s until 0.5.2), renewed by heartbeats every 20 s on the `watch` stream.
  Worker lease 120 s per job, renewed every 20 s. Clock: coordinator `time.time()`.

## Filesystem layout on a node (inside NodeConfig roots)

| Path | Owner | Content |
| --- | --- | --- |
| `<staging>/state/mulebox.db` | coordinator | SQLite store |
| `<staging>/uploads/<job_id>.tar.gz` | coordinator | snapshot; removed when the job finishes |
| `<staging>/bases/<project hash>.tar.gz` | coordinator | a project's last snapshot, what the next upload is compared with |
| `<staging>/logs/<job_id>.log` | coordinator | redacted job log, removed after `log_days` (interfaces-m4.md) |
| `<staging>/files/<job_id>.tar.gz` | coordinator | the files a job kept (`keep:`), for `mulebox fetch`; removed after `files_days` |
| `<staging>/files-out/<job_id>.tar.gz` | worker | a pack on its way to the coordinator; removed once sent, and on the worker's start |
| `<projects>/<project>/repo.git` | worker | the project's repository on this machine |
| `<projects>/<project>/trees/<branch>-<hash>/` | worker | one worktree per branch, kept between jobs: where jobs run |
| `<projects>/<project>/state/<branch>-<hash>.setup` | worker | what the last finished `setup` depended on |
| `<jobs>/<project>/<job_id>/` | worker | the job's scratch files, removed after it |
| `<jobs>/<project>/<job_id>/out.log` | worker | raw unit output (worker redacts before sending) |
| `<cache>/toolchains/<name>/<version>/bin` | worker | pinned toolchains, prepended to PATH |
| `<cache>/packages/<project>/<tool>` | jobs that ask | package caches (interfaces-m4.md) |

`mulebox project-home list|clean|reset` (worker/project_commands.py) is what the client's
`mulebox projects` and `mulebox project` call over ssh.

All creation through `safepath.ensure_dir`, all deletion through `safepath.remove_tree`.

## CLI (registered by each package; `mulebox/cli.py` only dispatches)

Each package has `<pkg>/commands.py` with `register(sub: argparse._SubParsersAction) -> None`.
Every subcommand sets `func=handler`, where `handler(args) -> int` returns the exit code.

| Command | Package | Notes |
| --- | --- | --- |
| `mulebox check [job] [--detach]` | client | default job `check`; exit code = job exit code; `--detach` prints the job id once queued and exits 0 |
| `mulebox run [--detach] -- <cmd...>` | client | ad-hoc argv |
| `mulebox wait <job_id>` | client | what an attached `check` gives (log, summary, exit code), via watch; takes a detached job back |
| `mulebox events --job <job_id> [--json]` | client | state changes from watch with `log: false`, through `status.job_event`; exit code = job exit code. Format: client/events.py |
| `mulebox status <job_id> [--json]` | client | one `status` request; exit 0 whatever the job did |
| `mulebox queue [--watch]` | client | table; `--watch` = live view (M1.7) |
| `mulebox logs <job_id> [-f] [--summary]` | client | `-f` follows via watch without lease; `--summary` reads the log's tail only (client/summary.py). A log that gives nothing for a job whose `log_size` is above 0 has expired: stderr says so, also in `wait`, and the exit code stays what it was |
| `mulebox cancel <job_id>` | client | |
| `mulebox skill install\|update\|status [--config-dir <dir>...]` | client | copies of the packaged skill in Claude config folders (client/skill_install.py); `status --json` for tools |
| `mulebox doctor [--json]` | client | read-only; `machines` request, or `mulebox version` over ssh from a coordinator too old for it. Compose files go through the worker's policy on what they show themselves. Exit 0 ok or warnings, 1 a job would not run, 2 config, 3 unreachable |
| `mulebox rpc` | coordinator | one request line on stdin; replies on stdout |
| `mulebox rpc-upload <job_id> <sha256>` | coordinator | tar.gz bytes on stdin |
| `mulebox rpc-download <job_id>` | coordinator | tar.gz bytes on stdout (ssh link) |
| `mulebox rpc-upload-files <job_id> <sha256>` | coordinator | a job's kept files as tar.gz on stdin, from its worker before its result; a worker key may run it |
| `mulebox rpc-download-files <job_id>` | coordinator | a finished job's kept files as tar.gz on stdout (`mulebox fetch`) |
| `mulebox coordinator serve` | coordinator | sweep loop; recovery first |
| `mulebox worker serve` | worker | claim loop; recovery first |
| `mulebox toolchain install <name> <version>` | worker | node, pnpm |
| `mulebox toolchain list` | worker | |

Exit codes for client failures (not job failures): 2 usage/config error, 3 node
unreachable (`SSHUnavailable`), 4 protocol/remote error, 130 cancelled by Ctrl-C.
A finished job maps: passed -> its exit code (0), failed -> its exit code, or 5 if it could not start (no command ran),
timed_out -> 124 (a worker older than 0.37 only), cancelled -> 130, interrupted -> 75, a
stop (`cancelled` with a `stop_reason`, docs/design.md, Time limits) -> 76. A pass that did not
prove its tests ran becomes `failed` with exit code 8 on the coordinator (coordinator/test_proof.py).

## Wire usage (protocol.py; replies reuse `request_id`)

Every request a dev machine sends other than `submit` carries `dev_machine`: `{client, version,
skill, install, icon}` (client/dev_machine.py; from 1.43.0, `icon` with M31.6: where its icon in the
desktop's bar stands, `{os, state, notify}`, common/icon_state.py). The coordinator keeps it for the dashboard
(coordinator/clients.py) and takes it off the body before the request is handled; an older
coordinator ignores it, and a bad one is left out, never refused. `submit` says the same in its
own fields, `client`, `client_version`, `skill`, `client_install` and `client_icon`. A worker's claims and
heartbeats carry the same `icon` when its node has a desktop.

`submit_ok`, `status`, `queue_ok` and `machines_ok` also carry `dashboard`: `{"url": str | null}`,
null when the dashboard is only reachable through a tunnel, or `null` when it is off. Older
coordinators leave it out, and the client then prints nothing. It also has `at_node`, the page's address on
the node's own screen (`http://127.0.0.1:<port>`), from the same version as `ask` below. A device from away is not told
`dashboard`; its `machines_ok` has `away` (`device`, `projects`, `compose`, and `at_node`), what it may do from there.

`status_ok` is the generic reply carrying `job_id, state` (+ `outcome`, `exit_code`,
`position` when queued, `worker` when active, `estimate_s` and `estimate_runs` when queued
with enough history (coordinator/usual.py), `stage` when a job ended badly in a known stage, `cancel: bool` for worker heartbeats). Errors reply `error` with
codes `not_found`, `bad_request`, `conflict`, `no_worker`, `too_large`, `internal` (`code`) and
`message`; from 1.44 also `error_code` and `fix`, the code and fix the client prints
(common/error_codes.py; design.md, Errors with a code and a fix). A client reads a reply without
them as the code its wire code stands for. Where the owner must allow something, `ask` may say it in
fields: `{what, project, device, code, at_home, from_away, dashboard: {page, control, at_node}}`, the commands and the
address null where there is none (common/away_allow.py); a client that does not know it leaves it out. Where the node
keeps the question for the owner (below, `permission`), `ask` also has `id`, `question`, `command` and `state`.

| Request | Body (required + used extras) | Reply |
| --- | --- | --- |
| submit | project, job, argv, idempotency_key, fingerprint, base_commit, client, + `setup`, `toolchain`, `needs`, `timeout_min`, `branch`, `branches` (the dev machine's own branch names, up to 5000, for the nodes' cleanup; design.md, Disk use and cleanup on its own), `detached`, `tests` (`{mode: auto\|off\|required, base: default branch or null, fewer: reason}`; missing is `auto`), `size` (`{cores, memory}` in bytes, either part; from 1.38, kept in `jobs.size`, schema 32; design.md, Job sizes), `from_stage` (1.46: `install`, `setup` or `command`, a rerun of the last kept job of the project, job and branch; kept in `jobs.from_stage` with `jobs.reuses`, schema 35; coordinator/rerun.py), `group` and `folder` (1.53: a shard of a sharded job, its group's `grp-` id and, for all but the first shard, the folder of its own on a node; design.md, One job across slots) | submit_ok (job_id, state, `detached`); repeat key returns the same job. A client that asked for `detached` and does not see it echoed cancels the job; with `from_stage`, `rerun` (`from_stage`, and `reuses`, `node`, `kept_until`, or a `note` saying why it runs from the start; the job is then pinned to that node) | `group` is echoed when kept (1.53).
| rpc-upload (argv) | job_id, sha256 of the tar.gz | status_ok (state `queued`) or error |
| status | job_id, + `seen` (1.153.2, from a device fetching through the relay: `{kind: download, bytes, bytes_s}`, what has arrived; kept for its own fetch only, coordinator/transfers.py `seen`) | status_ok (+ `transfer` (M27.21); a fetch's `bytes` and `bytes_s` are the device's `seen` once it told them: a transfer of the job through the relay, as the node counts it, `{kind (upload, delta, download), device, bytes, total, bytes_s (the node's speed over its last 20 s, null until it spans a second), started_at, updated_at, resumes, state (moving; dropped, ended short; done), quiet_s}` (1.153.0: moving and dropped rows for 10 minutes since their last byte, done ones for 10 s), coordinator/transfers.py; absent otherwise and from a node before 1.152.0; + `via_relay` (1.153.0): the device a job came from through the relay, kept for good; + `internet` (M33.16): sentences for the nodes that do not reach the internet, of a job not yet ended: its own node once it has one, else every online node; absent when all do; + `steered` when the job was steered: its last 20 `{action, origin, at}`, oldest first, origin `dashboard`, `owner` or `device <name>` (steer_log.py, M16.13); `project`, `job`, `branch`, `kind`, `detached`, `created_at`, `started_at`, `finished_at`, `log_size`, `attended`, `unattended`, `activity` (with `download`, interfaces.md), `looks` (the verdict of common/stuck.py, null when there is none; with `quiet_working` and `quiet_usual`, a quiet job that is fine, common/quiet_verdicts.py, M33.13); `usual` has `gaps` (`{stage: {max_s, runs}}`, the longest quiet between lines from 3 or more passed runs) when known; the activity's `last_line` is never a line of a runner's progress dots; `usage` (the run's peaks, as in heartbeat; `{}` when not measured); the activity's `cpu_waiting_pct` (M16.14: how much of the last 10 s the job's tasks waited for a core, the `some avg10` of its groups' `cpu.pressure`, the most of any; null when any of them could not be read, from a worker that does not read it, and off Linux), `boost_reach` and `boost_outside` (M16.14: how far a boost reaches: `full` for a job in a slot of its own whose containers all sit in its slice, `partial` with `boost_outside` the count outside it, `best-effort` without a slot, `boost_outside` then null; both null from an older worker; common/slices_feature.py) and `cpu_split` (only in `status`, not in check-ins: where the node's CPU went in the worker's last span, in cores: `span_s`, `busy`, `kinds` of /proc/stat (`user`, `nice`, `system`, `iowait`, `irq`, `softirq`, `steal`), `groups` (each top control group, all read or no split), `outside` (task time in no top group), and from the leaf walk every 30 s `busiest` (`[{group, cores}]`, up to 8 leaf groups), `busiest_span_s` and `busiest_partial` (the walk was cut by its budget of groups or time); worker/cpu_split.py, null off Linux and on cgroup v1); `stop_reason` on a stopped job; `kept_on` and `kept_until` on a failed job its node keeps for a rerun, `reuses` and `from_stage` on a rerun; `tests` on a finished job whose log was counted: `runners` (`{name: {ran, skipped}}`), `ran`, `skipped`, `verdict` (`ok`, `zero`, `fewer`, `allowed`, `missing`, `unreached` (1.120.1: a related run that ran none) or null), `compared` (the pass it was held to: `job_id`, `branch`, `ran`, `runners`, `finished_at`), `command_exit` on exit 8, `lines` (`{name: [summary line, ...]}`, up to 5 each as the log has them less colour codes, none for Go: the dashboard finds them by their text), and what it was sent with; queue entries and the watch stream's `result` carry the same) |
| permission | (A submit says `can: ["asks-v1"]` when the client knows questions: only then does a refusal carry one.) `action`, from a device whose gateway says `asks-v1`: `ask` (`kind` compose or project, `project`), `read`, `list`, `wait` (`ask`, the reply held up to 50 s, sooner when answered), `look` (the gateway's table changed: wake those who wait), `decline` (`ask`); from the dashboard `decline`, `answered` (`ask`), `seen` (`ids`). A device reaches its own questions only (coordinator/permission_api.py) | permission_ok (`ask`: the question, interfaces-m2.md; `null` when the device has 5; `asks` for `list`; `look: true` when a waiting command should send its job again) |
| cancel | job_id | status_ok |
| heartbeat | job_id, lease (`client`/`worker`), + `attempt_id`, `activity` (its `download` too, interfaces.md; `moved` (M33.13), which of the job's own signals moved last: `signal` `cpu` (`cores`), `io` (`kib_s`), `service` (`cores`) or `traffic` (`kib_s`), `service` the compose service's name or null, and `ago_s`, null until anything moved; a coordinator before it ignores it, and one with it reads a report without it as no evidence; and `usage`, the run's peaks so far: `peak_cores`, `peak_cores_stage`, `peak_memory` in bytes, `peak_memory_stage`, `cpu_s`, `samples`, `cpu_samples` (1.178: those that told the CPU used), kept in `jobs.usage` apart from the activity; a GitHub run's stage is its step; common/usage.py; `cpu_waiting_pct`, `boost_reach`, `boost_outside` and, from an agent job's worker on Linux, `cpu_split`, as in status (M16.14); a coordinator before them ignores them), `load`, `storage`, `settings`, `health` and `internet` (as in claim) for worker | status_ok (+ `cancel`; `node_settings`, `storage_keeps` and `probe_mirror` as in claim) |
| queue | + `limit` (default 20 recent finished), + `news_for` (a project: its news, below), + `fresh_day` (1.60: true for a person's view; when the node booted today, only jobs finished today, design.md, A fresh start each day) | queue_ok (each job with a live transfer through the relay has `transfer`, and one sent through it `via_relay`, as in status) (jobs: list of job dicts; `fresh_since` (1.60) when `fresh_day` cut the finished jobs, the start of the day; `dashboard`, see below; with `news_for`, `questions`, `finished_away`, `low_disks`, `heavy_nodes` (each with `asked` or `declined` from 1.32, a request for more space that waits or was declined in the last 7 days) and `space_answers` (1.32: this project's requests answered since its agent last heard, told once) and `node_version` (the coordinator's mulebox, in a submit's reply too: client/session_rules.py tells an agent when its own is older)) |
| queue with `bar: true` (M31.2) | + `client` (the asking dev machine's name, used only over the owner's own login), `away` (true: also `away_open` and `away_until`, for which the node runs a program) | queue_ok for a desktop's bar (coordinator/bar.py): `features` (`queue-watch`); `jobs`, every unfinished job and the last 20 finished ones this dev machine sent, each with `mine` (from the key that sent it, job_marks.py), a running one with `usual_s`; `bar`: `now`, `version`, `workers` (`worker`, `online`, `slots`, `busy`, `draining`, `drain_note`), `asks` (`what`: `space` or `password`), `projects_paused` (`project`, `until`, `note`), `away_open` (since 1.220.4) and `away_until` (null when shut and when it has no end), and from away `projects`. From away it holds only the device's projects and no `busy`. An older node ignores `bar` and answers a plain queue |
| queue_watch (M31.2) | + `client` | stream: the queue_ok above at once, again within a second or two of a change and at least every 30 s, until stdin closes; the node ends it after 10 minutes and the client opens another. Sent only after `features` named `queue-watch`. The owner, a dev machine's key at home, and since M27.22 a device from away, of its projects alone (principal.py) |
| board (M27.22) | `action`: `live`, `log` (`job_id`, `offset`), `job` (`job_id`) or `history` (the History page's filters) | board_ok with `action`. `live`, a stream: `now`, and `queue` (the dashboard's snapshot, each row with `may_cancel`) and `machines` when they changed, `loads` (each worker's `last_seen` and `load`) every 5 s; it ends after 5 minutes. `log`, a stream: `chunk` (`offset`, `next_offset`, `data`, `state`, `eof`) as the job writes and at least every 5 s, `ended` on the last. `job` and `history`: one answer under that name. A device from away and the owner only, a device's own projects only; it renews no lease and tells no result (coordinator/board_api.py, board_watch.py) |
| projects | `retired` (M33.4): `all`, or `only`; without it retired projects are left out | projects_ok (projects: `project`, `jobs`, `last_run`, `kind`, `state`, `outcome` of the newest job, `retired`, newest first) |
| retire | `action` `list` (+ `ended`, `before`, `project`), `preview`, `retire` (+ `why`, `by`, `code`), `back`, `keep` (project) or `auto` (+ `days` 0, 15, 30 or 60, `include_kept`), or from a worker's key only `current` (+ `worker`, `project`, `generation`, `order_id`; the first ask starts the order) (M33.4, coordinator/retire_api.py; design.md, Retired projects) | retire_ok with `features` (`retire`, `steer-rules`) and, by action: `retired`, `retirements` (every one in force, past ones a page at a time), `next_before`, `totals` (`retirements`, `in_force`, `freed` of every retirement) and `auto` (every project due next); each retirement's `left` (what the coordinator could not remove: `what`, `job_id`, `error`); the preview (`blockers`, `twins`, `nodes`, `snapshot_bytes`, `kept_files`, `jobs`, `stays`, `needs_code`); `retirement`; `auto`; or `current` (whether that node's cleanup order is still in force). Refusals `retire.blocked`, `retire.already`, `retire.code_needed` (a dev machine's key when kept files would go), `retire.owner_only`. A submit of a retired project brings it back: `submit_ok` carries `brought_back` `{project, retired_at, generation, starts_cold}`. A worker that announces `project-retire` gets `retire` project orders (`project`, `generation`), asks `current` before each removal and answers `order_done` with `freed` |
| logs | job_id, offset | log_chunk (data from offset, `eof: bool`) |
| watch | job_id, offset, + `lease: bool`, `log: bool` (default true) | stream: log_chunk (none with `log: false`) / status_ok lines, final `result` |
| claim | worker, capabilities, free_slots, + `light_place` (M16.18: true asks for a job in the light place, only after a claim's or heartbeat's reply said `light_place: true`; the job comes with `place: light`), `slots` (1.41: its real slots, also while resting with `free_slots` 0), `slices` (M16.14: how its jobs' slices stand, `{setting, state, why, version, weight}`: `setting` node.toml's `slices`, `state` `on`, `off` or `unavailable`, `why` plain words when unavailable else null, `version` mulebox-slices' from its `hello` or null, `weight` the `slice_weight` in use; common/slices_feature.py, kept in `workers.slices`, schema 50; a claim with none keeps the last; a coordinator before it ignores it; `job-slices` among the capabilities while `on`), `health` (1.41: resting, until, problems, withheld, round; common/node_health.py, kept in `workers.health`, schema 33; a withheld capability is left out of `capabilities` and still counts at submit), `toolchains` (name to versions), `version`, `disk_free`, `load` (`cpu_pct`, `mem_pct`, `cores`, `net_in_kib_s`, `net_out_kib_s` of the machine, each or null; for the dashboard's graphs `cpu` per core, `memory` and `disk`, the fullest disk under its roots, each left out unless well formed; interfaces-m2.md, Metrics; and `age_s`, how old the reading is (M16.11; kept as `reported_at`, the coordinator's time less that age; a load with no `age_s` gets none, and its node no quick place)), `storage` (the worker's disk report, once after each sweep), `kept` (1.46: what it keeps for a rerun, `[{job_id, left_s, memory}]`, replacing the list in `workers.kept`, schema 35; also in heartbeat), `settings` (`slots`, `priority`, `keep_cores` and `keep_memory` from 1.38, the disk settings, and `error` when a change asked from afar could not be written; dropped unless well formed), `quick_place` (M16.11: true when the worker can run one job in its quick place, beside its slots; sent only after the coordinator announced the place), `internet` (M33.16: whether the node reaches the internet, `{state, since, checked_at, round, answers, boot, every_s, hosts: [{host, use, ok, ms, error, since}]}`, common/internet.py; kept in `workers.internet`, schema 52; absent before its first round and from a worker before 1.150, which reads as not known, and a claim or a job's heartbeat without it drops what was kept; a coordinator before it ignores it) | claim_ok or claim_none, each with `storage_keeps` (the keep marks), `storage_gone` (project to branches no dev machine has any more), `node_settings` (the change to write into node.toml) and `node_settings_at` while one waits for this worker, and `health_check: true` once after `machine check`, and `quick_place: true` while the order mode has the quick place on (M16.11, the announcement), and `probe_mirror` (M33.16), the first mirror of the node's Docker mirrors, only when it has one, which the worker checks with the internet's hosts, and `internet_check: true` once after `machine check-internet`; claim_ok has `place: "quick"` for a job given into the quick place, which holds no slot; claim_ok has `log_offset` for a job back in line (where its log goes on), and `reuses` and `from_stage` for a rerun | A shard after the first carries `folder` (1.53), and goes only to a worker of 1.53 or later.
| ahead | worker, + `going` (job to its download reading or null), `done` (job to true, false, or `more`: only looked at, and it lacks something), `ending` (how many downloads it still stops, which hold their place), `rest` (true: hand out none) | ahead_ok: `jobs` (as claim_ok, each with no attempt, `check: true` on one only to be looked at, at most 512 KiB in one reply; at most the node's `downloads` going at once), `stop` (jobs whose download must end) | M16.22, 1.199; coordinator/ahead_api.py. Sent only after a claim's reply said `ahead: true`; `ahead_now: true` beside it: one waits, ask at once. A claim with `ahead: true` is given no job whose download is not done. claim_ok has `download` (the project's step) and `downloaded` (it passed ahead, so the slot does not run it). `queue` and `status` give a waiting job `ahead`: `state` (`downloading`, `waiting`, `ready`, `failed`), `text`, `worker`, `since`, `download`. |
| machines | - | machines_ok (`version` of the coordinator; `workers`: worker, online, capabilities, toolchains or null, version or null, slots, disk_free, draining, load or null while offline, `priority` or null before the worker reported it, `pending`: the change waiting for it or null, `health` or null before 1.41, `slices` as the worker's claim said it or null, `internet` (M33.16) as its last report said it with `stale` (true, and `state` `unknown` with `said` the old state, when older than 90 s), null while offline or never reported) |
| node_settings | worker, + `slots` (1 to 64), `priority` (`preferred`, `normal`, `fallback`), `dev`, `keep_cores` (0 or more), `keep_memory` (such as `"4GB"`; 1.38), `keep_free`, `unused_days`, `keep_latest`, `idle_days` (and the other settings of common/storage_policy.py, `slim_hours` from 1.29) or `cancel: true`; with none of them it only reads | node_settings_ok (`worker`, `online`, `draining`, `version`, `running`, `applies`, `current` {slots, priority} or null, `pending` or null, `pending_since`, `error` while a change waits, `suggested` {slots, reason} or null, `choices` {slots: {min, max}, priority: [...]}); not_found for an unknown worker, conflict for one that never reported settings, bad_request for a value out of range. docs/design.md, Node settings |
| project_order | `action` `reset` (project, + branch, caches, yes), `clean` (+ days, yes) or `sweep` (+ `node`, `docker`: the storage cleanup now, 1.26.0); or `group` to read one | project_order_ok (`group`, `nodes`, `offline`, `done`; with `group`, each node's `answers`) |
| storage | + `history` (1 to 500, default 50) | storage_ok (`nodes`: node, online, `report` (a worker's last disk report, design.md, Disk use and cleanup on its own; since 1.25 with `paths`, where its folders are on the node) or null; `keeps`: project, branch or null; `branches`: project to folder name to branch; `history`: the newest cleanups of every node, design.md) |
| storage_keep | project, + `branch`, `keep` (default true; false drops the mark) | storage_keep_ok (`keeps`) |
| asks | + `action`: `read` (default, + `history` 1 to 500), `ask` (`value`, `reason`, + `node`, `setting` (`max_size` only), `project`, `job_id`, `client`), `answer` (`approve`, + `node`, `setting`, `value`, `note`), `undo` (`change`) or `agents` (`option`: `ask` or `allow`); + `by`, who answered, for the history (1.32) | asks_ok (`asks`: the requests that wait; `changes`: the settings history, newest first; `agents`; `ask` after an ask, its `state` `waiting` or `applied`; `change_id` after an answer or undo). bad_request for a size not above the node's, a missing reason or several nodes and none named; not_found with nothing waiting; conflict for an undo of anything but a node's latest change of that setting. docs/design.md, Agents asking for more space |
| machine | worker, action (`drain`, `resume`, `remove`, `check` from 1.41: the node runs its health checks at its next claim or heartbeat, and from 1.150 its internet check; `check-internet` from 1.150: only its internet check, M33.16) | machine_ok (worker, action, `running`: its unfinished jobs and CI jobs waiting for it); `remove` is a conflict while the worker is online or has jobs |
| stats | optional `from`, `to` (epoch seconds; the first job and now by default), `project`, `job`, `client`, `worker`, `kind` (`job` or `runner`), `by` (breakdowns, default all), `day_starts` (ascending, at most 400) | stats_ok with `total`, `by` (name -> rows of `key`, `seconds`, `runs`, `running`, `running_seconds`, `unknown`), `days` (each with `kinds`: seconds per kind), `first_started_at`, `choices` (every value each filter takes); since 1.131.0 `saved` (`ci`: `asked`, `yes`, `seconds`, `no_length`, `by` rows of `project`, `job`, `asked`, `yes`, `seconds`, `no_length`, `usual_s`; `related`: `runs`, `seconds`, `estimate_s`, `estimated_s` (what the runs with an estimate took), `no_estimate`, `since` (the first related run), `by` rows of `project`, `narrows`, `runs`, `seconds`, `estimate_s`, `estimated_s`, `no_estimate`, `usual_s`; `since`, the node's first answer to CI), only the `project` filter applying; docs/design.md, Job minutes, Time saved; since 1.211.0 `images` (`since`, `hub_alone`, `unserved`, `sources`: rows in the order asked of `source`, `place`, `projects`, `left`, `asked`, `served`, `bytes`, `unsized`, `speed` in bytes a second, `waited_s`, `passed_on` by `absent`, `lost`, `refused`, `failed`), under every filter; docs/design.md, Docker mirrors |
| usage | `job_id` for one run; else optional `project`, `job`, `worker`, `kind` (`job` or `runner`), `runs` (the last N finished runs of each job, default 20, at most 500), `all` (true: failed and cancelled runs too) | usage_ok with `machines` (name -> `cores`, `memory` in bytes, from its last report); for one run `run` (`job_id`, `project`, `job`, `kind`, `worker`, `state`, `outcome`, `run_s`, `usage`, `average_cores`); else `jobs`, the most recently run first, each `project`, `job`, `kind`, `runs`, `measured`, `not_measured`, `no_cores` (measured but too short for cores), `cores` and `memory` (`median`, `max` of the peaks, or null), `fits` (`cores` whole, `memory` in 0.5 GB steps, or null), `machines`, `last_finished_at`, and `runs`, `all` as asked; docs/design.md, Job usage |
| project_pause | action `pause` or `resume` (projects, minutes, default 60, at most 1440) or `list` | project_pause_ok with `paused`: project -> when its pause ends. A paused project's jobs and GitHub runs wait with a reason (coordinator/project_pause.py) |
| queue_rules | `action` `get` (default), `set` with `rules`, a partial change, or `reset`; `code`, the user's 2FA code, which a change from a dev machine's key needs (`order.code_needed` without it; design.md, Who may boost) | queue_rules_ok with `features` (`steer-rules` since M16.13), `history` (the last changes of the rules, oldest first: `action` set or reset, `origin` dashboard, owner or `device <name>`, `at`, and for a set the `detail` asked; steer_log.py), `rules` (`projects` and `branches`: name or pattern -> level, `github`, `workflows`: a GitHub workflow's name -> level, `aging_min`, `shortest_first`, `fair_turns`; since M16.11 `mode` arrival, quick or custom, `quick_lane`, `quick_limit_s` 10..600 and `quick_place`, stored apart in `meta` `line_mode` with a stamp of the rules it was written beside, so an older coordinator reads the rest as before and its change or reset leaves the mode unread), `defaults`, `in_force` (M16.11: the rules as the mode applies them), `modes` (M16.11: the modes this coordinator knows; a client sends a mode only when it is listed), `quick_limit` (`min`, `max`), `levels` (`min` -3, `max` 3, `words` low -1, normal 0, high 1) and `projects`, the names of every project that has sent a job or a GitHub run. Since 1.17.7 also `project_activity`, the same projects in the same order as `{name, last_run, runs_7d}` (`last_run`: when its latest job or GitHub run started, or was sent if it has not started, in seconds; `runs_7d`: how many of them in the seven days before the request), and `now`, the coordinator's time of the reply; a project that only has a level and never sent a job is in neither list. In `set`, the maps merge entry by entry and a level of 0 (normal) removes one; a level is a word or a whole number; a switch (`shortest_first`, `fair_turns`, `quick_lane`) turned on with no `mode` moves `arrival` or `quick` to `custom` (from quick with the lane kept on). While any rule is on, every queued row in `status` and `queue` replies has `place_reason` (text) and `order` (`by_hand`, `level`, `levels`: each `rule` of project, branch, github, workflow or waited with its `level`, waited also with `minutes` and `over`, the whole aging steps it is said in; `turn`, `usual_s` and, for a row with no usual length, `counted_as_s` when those rules are on; `moved` `{side, job_id, in_line}` for a row moved by hand; with the quick lane in force `quick`, `passed`, `runs`, `limit_s`, `usual_s` and `longest_s` when known, `workflow_unknown` for a GitHub run whose hook names no workflow, and words such as `quick lane: usually 5s`, `not quick: took 9m once in its last 20 runs`, `no usual length yet` or `a quick job took a slot ahead of it once; the next free slot is its`); a moved row has them with no rule on too; absent with the defaults and nothing moved (coordinator/line.py, line_rules.py; design.md, Order of the line) |
| hold | action `make` (node, slots: 0 for the whole node, for_s, next, client), `turn` or `release` (job_id) | status_ok with `node`, `holds` ("the whole node", "2 slots"), `go` once held and `until`, `ended` once finished (coordinator/node_hold.py). `node.unknown` for a node never seen. Sent by `mulebox hold` and `mulebox release` |
| history | optional project, job, client, worker, kind, run_kind (gate, related, ordinary, ci, upgrade, hold), result (passed, failed, cancelled), q (part of a project, job or branch name), from and to (a period, epoch seconds), before, limit (1 to 200, 50 if left out) | history_ok: `jobs` newest first, each with `run_kind` and a GitHub run the node answered with `smart`, `next_before` to page, `choices`, `counts` and `kinds` on the first page, and `features` (`run_kind`, `period`: the filters this node applies; an older node names none and leaves them out unread) (coordinator/history_api.py, the dashboard's `/api/history` too, docs/interfaces-m2.md). Sent by `mulebox history`, which against an older node shows no rows for a filter it cannot apply and says so (`not_applied` in `--json`, exit 1) |
| group | group (a `grp-` id) | group_ok: `group` and `jobs`, each shard as `queue` lists a job, in the order sent; not_found (`job.not_found`) for an unknown group (coordinator/groups.py). Sent by `wait`, `status`, `logs`, `cancel` and `fetch` given a group id (1.53) |
| upgrade | action `queue` (worker, version, first, client), `turn` or `done` (job_id; passed, log); since 1.159.0 `release` (worker, version, and only `client` and `first` beside: an upgrade to a signed release the node fetches itself, the owner's alone, refused to a worker key) and `renew` (job_id, by its waiter while it fetches); since 1.160.0 `release_check` (as `release`, making nothing) and `follow` (job_id: the row's steps, state, outcome, its node's `usual` upgrade time and, for a fetch that failed, `why`). A device from away may send only `release_check`, `release` and `follow` (its row stamped with its name and key, and only that key follows it); a lan device key none | status_ok (`release_check`: upgrade_ok with `can`, `worker`, `version`, `running`); `turn` adds `go` once the upgrade holds the machine (coordinator/upgrades.py). A conflict for a second upgrade of one machine; `release` asked again for the same version answers with the row waiting. `release` refuses `upgrade.unsupported` for a node that does not announce `upgrade-release-v1`, `upgrade.not_newer` for a version not above the node's. Its row is handed to the node in claim and heartbeat replies as `release_upgrades` (`[{job_id, version}]`), and `done` with `passed: false` ends it before its turn when its fetch failed (coordinator/upgrade_release.py). Sent by `mulebox upgrade-queue|wait|report|fetch` on the machine |
| job_control | job_id, action (`pause`, `resume`, `first`, `up`, `down`, `last`, `boost`, `normal`); `code`, the user's 2FA code for a third `boost`, `first` or `up` in a row of one project from a dev machine's key (design.md, Who may boost; refused with `boost.code_needed` without it, and with `job.not_yours` on a job the key did not send, as `cancel` is) | status_ok with `features` (`steer-rules` since M16.13), `action`, and `paused`, `boost`, `boost_taken_from` (after a `boost` of a running job: the ids of the other running jobs on its machine that lost theirs, as one running job per machine is boosted; absent when none), `moved` (`front`, `before` or `after`: the moved job is pinned there, next to another job's place, and no other job changes; design.md, Order of the line) and a `priority` left from before 1.17.1 while on (also in queue_ok rows and in every status_ok a worker gets, which pauses or boosts a running job from it); a conflict for an upgrade other than a move while it waits, or a GitHub run's slot other than a move, `boost` or `normal` while it waits, a finished or cancelled job, or a move (`first`, `up`, `down`, `last`) on a job not in line; `position` when queued |
| job_update | job_id, state, + attempt_id | status_ok |
| log_chunk (worker) | job_id, offset, data, + attempt_id | status_ok |
| result (worker) | job_id, outcome, exit_code, duration_s, + attempt_id, `usage` (the run's last peaks, as in heartbeat), `node_fault` (1.41: the job could not start and the node's check after it failed: why), `kept` (1.46: `left_s`, `memory`: the job is kept for a rerun) | status_ok; with `node_fault`, the job is `queued` again, once (`jobs.retries`), with a line in its log (coordinator/health.py) |
| taken (worker) | job_id, attempt_id, index, offset, data (base64, at most 512 KiB) | status_ok (+ `size`); only while the job is active, before `result` |
| take | job_id, index, offset | take_ok (`data` base64 from offset, `size`, `eof`; `missing: true` when the run left no such file) |

`submit` may carry `take`: up to 20 relative paths (`mulebox run --take`, common/take_paths.py),
stored as `jobs.take` (schema 18) and sent in `claim_ok`. After a passed command the worker reads
each from the job's worktree (a plain file, no symlink, 16 MiB each, 32 MiB together) and sends
`taken` chunks before `result`; the client fetches them with `take` and writes them into the
project. The coordinator keeps them under `<staging>/taken/` for a day after the job.

`claim_ok` body: `limits: "coordinator"` (no runtime limit on the worker; an older
coordinator sends none and `timeout_min` stays hard), job_id, attempt_id, project, argv,
fingerprint, base_commit, timeout_min,
setup, toolchain, needs, job. Job dicts in queue_ok: job_id, project, job, branch, client,
state, outcome, exit_code, worker, position, created_at, started_at, finished_at (epoch s),
kind, detached. A `result` adds duration_s and fingerprint.

Watch stream: after the `watch` request line the client keeps stdin open and writes a
`heartbeat` line (lease `client`) every 20 s; each renews the client lease if `lease: true`,
or whatever `lease` says for a detached job, which is how `wait` and `events` count as watching.
`reach` (`hosts`, at most 8) answers `reach_ok` with `hosts` as host to true or false: whether a TCP
connection to each opened, for `mulebox doctor`.
A `status_ok` may carry `stage` (`log: false` only, as a job enters a stage), `check_in` (every `timeout_min`, a question: `job_ok` with `job_id` answers it), `stuck` (a running job starts to look stuck: the verdict of common/stuck.py with `number`), `moving` (it works again) or `progress` (1.80.0: how far a running job is passed another tenth or changed source; `pct`, `source` (`counter`, `tests`, `stages`), `runner`, `done`, `total`, `stage`, `runs`, `text`, `whole` (1.81.0: the whole job's share, null without stage history), `number`; design.md, Progress). A `status_ok`'s `activity` and a `check_in` carry the same as `progress`, null when nothing tells. A worker's heartbeat `activity` may carry `progress`, its reading of the output (common/progress_lines.py). `submit` with
`reuse: true` may answer with `already`, the earlier job's result, and that job's id, and
`submit_ok` and `queue` with `news_for` carry `questions` and `finished_away`. The server polls every 0.5 s and writes `log_chunk` for new log bytes and
`status_ok` on state changes; it ends with `result` (job dict fields) and exits 0.
Line cap for any request: 1 MiB (`MAX_LINE_BYTES`). Upload cap: 1 GiB.

Remote command: client and ssh link run `[remote_bin, "rpc"]` via `common.ssh`. A
`remote_bin` starting with `~/` is sent without the `~/` (ssh starts in the home folder;
`shlex.join` would quote `~`).

## Coordinator (`mulebox/coordinator/`)

- `store.py`: `Store(path: Path)`; `open()` creates schema (tables `jobs`, `workers`,
  `meta(schema_version)`); WAL; all writes in `BEGIN IMMEDIATE`. Job rows hold every field
  above plus `idempotency_key UNIQUE`, `attempt_id`, `client_lease_until`,
  `worker_lease_until`, `cancel_requested`, `log_size`, `queued_at`.
  `check_transition` guards every state change.
- `queue.py`: `claim(store, worker, capabilities, free_slots, cluster_slots=1) -> dict | None`
  atomic: oldest `queued` job whose `needs` are a subset of capabilities, only if fewer than
  `cluster_slots` jobs are `starting|running|cleaning`. Sets `starting`, worker, attempt_id,
  worker lease. `position(job_id)`.
- `leases.py`: `renew_client`, `renew_worker`, `expire(store, now)`: an expired client lease
  stops nothing; a stuck job with no answer gets a stop (`attendance.py`); expired worker lease
  -> `finished/interrupted`. Uploading jobs older than 10 min -> `finished/interrupted`.
- `recovery.py`: on coordinator start, jobs in `starting|running|cleaning` whose worker
  lease expired -> `interrupted`. Never replays a job.
- `staging.py`: upload write (temp name in uploads dir, stream, hash, size cap, verify,
  atomic rename), download, remove; log append at offset (idempotent: a chunk whose offset
  is below `log_size` is skipped for the overlap), read from offset.
- `api.py`: `handle(store, staging, msg: Message, now: float) -> Message` for every
  non-streaming request; pure dispatch, no stdin/stdout.
- `rpc.py`: the `rpc`, `rpc-upload`, `rpc-download` entry points (stdin/stdout, line cap,
  the watch stream loop with a stdin heartbeat reader thread).
- `daemon.py`: `serve(node)`: recovery, then every 5 s `leases.expire`; SIGTERM exits.
- Node config: `load_node_config()`; roots via `Roots.from_config(node.roots)`.

## Worker (`mulebox/worker/`)

- `link.py`: `CoordinatorLink` protocol with `call(msg) -> Message` and
  `fetch_snapshot(job_id, dest: Path) -> None`. `LocalLink(store, staging)` calls
  `coordinator.api.handle` (the only worker -> coordinator import); `SSHLink(target,
  remote_bin)` uses `common.ssh`.
- `workspace.py`: `job_dir(...)`, `cleanup(...)` (the job's scratch folder, through safepath)
  and `git(cwd, *args)`, with fixed settings so no hook of a project runs.
- `project_home.py`: `prepare(paths, project, branch, job_id, snapshot) -> Synced(tree, changed,
  lost)` extracts with `tarfile` `filter="data"`, then syncs the branch's worktree and commits it
  (author `mulebox`), so git-based tools work. `setup_key`, `setup_is_current`, `remember_setup`
  and `forget_setup` decide whether `setup` runs.
- `executor.py`: `Executor` protocol: `start(spec) -> handle`, `poll(handle) -> int | None`
  (exit code when done), `stop(handle)`, `list_orphans() -> list[str]`, `kill(name)`.
  `RunSpec(name, argv, cwd, env, log_path, timeout_s)`.
  - `SystemdExecutor`: `systemd-run --user --unit=mulebox-job-<job_id> --collect
    --property=RuntimeMaxSec=<s> --property=KillMode=control-group
    --property=TimeoutStopSec=10s --property=CPUWeight=50 --property=IOWeight=50
    --property=StandardOutput=append:<log> --property=StandardError=append:<log>
    --working-directory=<cwd> --setenv=K=V ... -- <argv>`, each `$` of the argv doubled so
    that systemd leaves `${...}` to bash; state via `systemctl --user show`; timeout recognised by `Result=timeout`.
  - `SubprocessExecutor`: same contract with a process group (tests and macOS dev).
- `toolchains.py`: `path_for(roots, toolchain: dict) -> list[Path]` (missing -> clear error
  naming `mulebox toolchain install`), `install(roots, name, version)`: node from
  nodejs.org tarball verified against `SHASUMS256.txt`; pnpm via that node's npm into
  `<cache>/toolchains/pnpm/<version>`.
- `agent.py`: `serve(node, link, executor)`: recovery (stop orphan `mulebox-job-*` units,
  remove leftover job folders), then loop: claim when a slot is free (poll 1 s), fetch
  snapshot, prepare, `job_update starting->running`, run `bash -c "set -e; <setup>"` then the
  job argv as one script, tail `out.log` through `StreamRedactor` into `log_chunk`s (max
  64 KiB each), heartbeat every 20 s (stop the job on `cancel: true`; stop it if the
  coordinator is unreachable for 120 s), then `cleaning`, cleanup, `result`.
  Env: `MULEBOX=1`, `MULEBOX_JOB_ID`, PATH with toolchains first, HOME unchanged.

Stage rows: `steps`, see [interfaces-m4.md](interfaces-m4.md), Job steps.

## Client (`mulebox/client/`)

- `snapshot.py`: `make_snapshot(root: Path, extra_excludes) -> Snapshot(path, sha256,
  fingerprint, base_commit, branch, files)`: `git ls-files -co --exclude-standard -z`;
  built-in excludes `.secret/`, `.env`, `.env.*`, `secrets/`, `.npmrc`, `.envrc`, `.netrc`, `*.pem`, `*.key`,
  `*.p12`, `*.pfx`, `id_rsa*`, `id_ed25519*`, `id_ecdsa*`, `id_dsa*`, `.git-credentials`, `.pypirc`, `.ssh/`,
  `.aws/`, `.mulebox/`; symlinks stored as links (never followed); tar.gz
  to a temp file. `fingerprint`: sha256 over sorted (path, mode, sha256 of content or link
  target). `current_fingerprint(root, excludes)` for the stale check.
- `remote.py`: `Remote(client_config)`: `call(msg)`, `upload(job_id, path, sha256)`,
  `watch(job_id, offset, lease) -> Iterator[Message]` (writes heartbeats from a thread).
- `submit.py`: `run_job(project_cfg, job_name | argv, root) -> int`: snapshot, submit
  (idempotency key `sub-...`), upload, watch, print log to stdout, status lines to stderr
  (queue position, elapsed), Ctrl-C sends cancel and returns 130, stale warning at the end.
- `tui.py`: `mulebox queue --watch` live view: ANSI full-screen refresh every 2 s, `q` or
  Ctrl-C quits; plain table when stdout is not a TTY.
- `commands.py`: check, run, queue, logs, cancel.

## Install (`mulebox/machine/`, M1.8)

- `mulebox/machine/install.sh` (run on the node): checks Linux, systemd, Python >= 3.12
  and `python3 -m venv` (prints `sudo apt-get install python3-venv` if missing); creates
  `~/.mulebox/venv`, installs the given wheel, links `~/.mulebox/bin/mulebox`; writes
  `~/.config/mulebox/node.toml` from a template if missing (roots under `~/.mulebox/`);
  creates the roots; installs `mulebox-coordinator.service` and `mulebox-worker.service`
  user units; checks `loginctl show-user` Linger and prints how to enable it; never deletes.
- `mulebox setup <ssh-target>` (run on the dev machine, client/setup.py): builds a wheel from the
  running package (client/wheel.py), sends it with these files, runs the install, fills empty
  `capabilities` (`mulebox node-offers`, worker/offers.py), writes `client.toml` if there is none,
  and runs a first job. A failed login check names its cause from ssh's words: an unknown host
  name, a machine out of reach, or a refused login (the only case that gets key advice).
- `docs/install.md`: user steps.

## Decisions made during the build (0.5.0)

Coordinator:
- Extra modules: `errors`, `validate`, `views`, `worker_api`, `uploads`, `watch`, `lineio`,
  `context`, `node` (`open_local(node) -> (Store, Staging)`, used by the worker's local link).
- `api.handle(store, staging, msg, now, *, cluster_slots=1)` never raises. `rpc` passes
  `node.slots` as `cluster_slots` (one node in M1). `rpc`/`rpc-upload` exit 4 on an `error`
  reply (the reply line is still on stdout); bad node config exits 2.
- Uploading jobs ignore the client lease (only the 10 min upload timeout applies); a
  finished upload starts a fresh client lease.
- `job_update finished` is a bad_request: a job ends only through `result`. Log chunks are
  accepted in starting/running/cleaning only; an offset past the end is a conflict.
- Worker replies carry `cancel`; a heartbeat with the current attempt on a finished job
  gets `cancel: true`. `status_ok` for finished jobs carries `duration_s`.
- `watch` also re-sends `status_ok` when the queue position changes.

Worker:
- `systemd-run` without `--collect` (it would unload failed units and lose the exit code
  and `Result=timeout`); failed units are read, then `reset-failed`.
- `Executor.timed_out(handle)`; `NodePaths.from_config(node.roots)` names the roots.
- Heartbeat every 3 s (not 20 s): it is also how fast a cancel is noticed. Lease stays 120 s.
- Job script: `bash -c "set -e\n<setup>\n<shlex.join(argv)>"`.
- Coordinator unreachable for 120 s: stop, clean, report `interrupted` once it answers.
- `SSHLink.fetch_snapshot` holds the archive in memory (streaming is a later item).

Client:
- Symlinks that are absolute or leave the project are skipped (extraction would reject
  them) and reported. Excludes ignore case. Archive members carry no owner names.
- `mulebox run` also sends setup/toolchain/needs/timeout_min; its job name is `run`.
- A named job is sent as `["bash", "-e", "-c", "<cmd>"]` since 0.20.0: before, only the last
  line of a multi-line job decided its exit code.
- The watch stream reconnects up to 3 times, 5 s apart, then exits 3.
- `RemoteTimeout` exits 3. The ssh processes run in their own session so Ctrl-C reaches
  only mulebox, which then sends `cancel`.

Shared: `protocol.MAX_LINE_BYTES` (1 MiB) is the one line cap; `common.ssh` exposes
`ssh_command`, `raise_for_exit`, `cannot_start`, `drain_stream`, `reap` for the client's
streaming upload and watch; `config_reader.NAME_RE` is the one name pattern.

Install: deploy copies the wheel, `install.sh`, `node.toml.example` and `systemd/` to
`~/.mulebox/tmp/`; services follow the roles in node.toml; a replaced venv is moved to
`~/.mulebox/tmp/venv-old-*` (never deleted by the script).

## Changes in 0.5.1
- `claim` body may carry `restarted: true` (first claim after a worker start): the
  coordinator interrupts every active job held by that worker name before claiming.
- `ssh.raise_for_exit`: a negative exit code (local ssh killed by a signal) raises
  `SSHUnavailable`. `ssh.reap` leaves a pipe open while a reader thread is still on it.
