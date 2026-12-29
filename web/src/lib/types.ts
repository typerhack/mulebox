// The shapes the dashboard's API sends (docs/interfaces-m2.md). Every field a server may
// leave out is optional: an older server, or a worker that has not reported, is not an error.

import type { AccessNews, PermissionAsk } from "./permission";
import type { FreshRow } from "./freshData";
import type { PasswordAsk } from "./password";
import type { Health } from "./health";
import type { Internet } from "./internet";

import type { Ask, Change } from "./asks";
import type { FilesKept, FilesPack } from "./files";
import type { HeldBy, Hold } from "./hold";
import type { Pause, PauseBy } from "./pauses";
import type { OrderAsk } from "./orderAsks";
import type { DecoyOff, DecoyUsed } from "./relays";
import type { RemoteRoute } from "./route";

import type { Order } from "./orderTypes";
import type { SmartAnswer } from "./smartTypes";

export type { SmartAnswer } from "./smartTypes";

export type * from "./orderTypes";

export type JobKind = "job" | "runner" | "upgrade" | "hold";

export interface Question {
  number?: number;
  since?: number;
  reason: string;
  left_s: number;
}

// What a running job is downloading (docs/interfaces.md, download_watch.py). The printed
// figures (`done_bytes`, `total_bytes`, `rate_bytes_s`, `as_of_s` seconds old) can trail on a
// GitHub run; `net_bytes_s` is measured now, the job's own or the whole node's (`net_scope`).
export interface Download {
  what?: string | null;
  name?: string | null;
  step?: string | null;
  done_bytes?: number | null;
  total_bytes?: number | null;
  rate_bytes_s?: number | null;
  as_of_s?: number | null;
  net_bytes_s?: number | null;
  net_scope?: "job" | "machine" | null;
  waiting_on_network?: boolean | null;
  quiet_s?: number | null;
  stalled?: boolean | null;
  last_line?: string | null;   // of a `step` (a project's own download that gives no amount)
}

// A waiting job's download before its slot (coordinator/ahead.py).
export interface Ahead {
  state: "downloading" | "waiting" | "ready" | "failed" | string;
  text: string;
  worker?: string | null;
  since?: number | null;
  download?: Download | null;
}

// When a waiting row starts (dashboard/estimates.py, M16.13): times, never seconds from now, so
// the page counts down. No `start_at`: not known, `unknown_ahead` naming who ahead has no usual
// length, or `none` saying why (paused). `limit_min` and `sent_at` come with `likely_cancelled`.
export interface Choice { kind: "boost" | "elsewhere" | "github" | string; start_at?: number; node?: string }
export interface Estimate {
  start_at?: number;
  end_at?: number;
  none?: string;
  unknown_ahead?: string[];
  after?: string;  // the job on its branch whose end it waits for
  late?: string;   // the job past its usual time whose slot it waits for: free at any moment, not yet
  choices?: Choice[];
  likely_cancelled?: boolean;
  limit_min?: number | null;
  sent_at?: number | null;
}

export interface Doing {
  stage?: string | null;
  step?: string | null;
  cpu_pct?: number | null;
  cpu_waiting_pct?: number | null;  // its tasks' wait for a core, % of the last 10 s (M16.14)
  boost_reach?: "full" | "partial" | "best-effort" | null;  // how far a boost reaches (M16.14)
  boost_outside?: number | null;  // with `partial`, its containers outside its slice
  unseen?: string[] | null;    // work Docker did for it that its cores leave out ("docker build")
  peak_memory?: number | null; // the most it held so far, in bytes
  last_line?: string | null;   // the last thing it printed, redacted by the worker (M33.9)
  output_at?: number | null;   // the coordinator's time that line came, so its age counts up
  download?: Download | null;
  progress?: Progress | null;
}

// How far a running job is (coordinator/progress.py): `pct` the figure of the source named,
// `whole` the whole job's percentage from its stages' usual lengths, null with too little history.
// A GitHub job's (common/ci_progress.py) also has `step` of `steps`, and source `steps` when it is
// counted against the steps the job lists, with too few passed runs to time them.
export interface Progress {
  pct: number | null;      // null for a count with nothing to measure it against
  source: "counter" | "tests" | "stages" | "steps" | "count" | string;
  step?: number | null;
  steps?: number | null;
  runner?: string | null;
  done?: number | null;
  total?: number | null;
  stage?: string | null;
  runs?: number | null;
  text: string;
  whole?: number | null;
}

// What a running job looks like from outside (docs/design.md, A job that looks stuck): one
// verdict from its output, CPU, I/O, services and log, with the coordinator's own sentence.
// `since` (epoch seconds) and `quiet_s` come with waiting, asking and stuck, and with the calm
// verdicts of a quiet job that is fine (common/quiet_verdicts.py, M33.13): `quiet_working` with
// `figure`, what of its own moves, and `quiet_usual` with the stage's usual longest quiet.
export type Verdict = "working" | "slow" | "waiting" | "asking" | "stuck" | "quiet_working" | "quiet_usual";
export interface Looks {
  verdict: Verdict | string;
  text?: string | null;
  stage?: string | null;
  last_line?: string | null;
  limit_s?: number | null;
  since?: number | null;
  quiet_s?: number | null;
  figure?: string | null;        // quiet_working: "reading and writing 3.1 MB/s"
  usual_gap_s?: number | null;   // quiet_usual: the stage's longest quiet in its passed runs
  usual_runs?: number | null;
  holds_until?: number | null;   // calm verdicts: the coordinator's time their evidence ends
}

// The tests a finished job ran, as its log's runner summaries say (docs/design.md, Proof that
// tests ran; coordinator/test_proof.py). `verdict` is null for a job that did not pass, or
// one with no summary; `compared` is the pass it was held to.
export interface RunnerCount { ran?: number | null; skipped?: number | null }
export interface Tests {
  mode?: string | null;
  base?: string | null;
  fewer?: string | null;                       // the agent's reason for fewer tests
  runners?: Record<string, RunnerCount> | null;
  ran?: number | null;
  skipped?: number | null;
  verdict?: "ok" | "zero" | "fewer" | "allowed" | "missing" | string | null;
  compared?: { job_id?: string | null; branch?: string | null; ran?: number | null; finished_at?: number | null;
               runners?: Record<string, RunnerCount> | null } | null;
  command_exit?: number | null;
  lines?: Record<string, string[]> | null;     // each runner's summary lines, as in the log
}

export interface CiResult {
  outcome?: string;
  step?: string;
  message?: string;
}

// A transfer through the relay as the node counts it (coordinator/transfers.py, M27.21): an
// upload or delta of a job's files, or a fetch of what it kept. `quiet_s` is how long no byte came.
export interface Transfer {
  kind: "upload" | "delta" | "download";
  device?: string | null;
  bytes: number;
  total?: number | null;
  bytes_s?: number | null;
  started_at?: number;
  updated_at?: number;
  resumes?: number;
  state: "moving" | "dropped" | "done";
  quiet_s?: number;
}

// The node picked for one job, by whom and why (coordinator/node_pick.py): `waiting` until the owner
// answers an agent's pick.
export interface NodePick {
  node: string;
  only: boolean;                   // that node alone, else that node first
  state: "in_force" | "waiting" | "declined" | string;
  why?: string | null;
  by?: PauseBy | null;
  at: number;
}

export interface Job {
  job_id: string;
  transfer?: Transfer | null;      // a transfer through the relay moving or just ended (M27.21)
  via_relay?: string | null;       // the device that sent it through the relay, kept for good
  project?: string | null;
  retired?: boolean;               // its project is retired now (a History row, M33.4)
  job?: string | null;
  branch?: string | null;
  client?: string | null;
  client_os?: string | null;
  state: string;
  outcome?: string | null;
  shown_state?: string | null;
  exit_code?: number | null;
  worker?: string | null;
  pick?: NodePick | null;
  placed?: { node: string; why: string } | null;  // why that node took it (coordinator/job_places.py)
  group?: string | null;          // a sharded job's, the same on each of its shards
  pinned_worker?: string | null;
  kind: JobKind;
  section?: "running" | "queued" | "recent";
  position?: number | null;
  elapsed_s?: number | null;
  duration_s?: number | null;
  usual_s?: number | null;
  estimate?: Estimate | null;     // a waiting row's start (M16.13)
  created_at?: number | null;
  started_at?: number | null;
  finished_at?: number | null;
  paused?: boolean;
  boost?: boolean;
  boost_taken_from?: string[];    // a boost's reply only: running jobs there that lost theirs (M16.9)
  cancel_requested?: boolean;
  may_cancel?: boolean;            // away from home: this machine sent it (coordinator/board_api.py)
  run_url?: string | null;
  ci_result?: CiResult | null;
  question?: Question | null;
  doing?: Doing | null;
  looks?: Looks | null;
  tests?: Tests | null;
  scope?: string | null;                     // "related": only the tests a change reaches (M33.12)
  narrows?: string | null;                   // the full job a related run stands in for
  gate?: boolean;                            // a full run of the project's gate job
  run_kind?: RunKind;                        // what kind of run (M33.14, lib/runKinds.ts)
  smart?: SmartAnswer[];                     // a GitHub run's answers from the node (smart CI)
  hold?: Hold | null;             // a person's hold on a node (lib/hold.ts)
  keep?: string[];                // the `keep:` entries it asked for (its page only)
  files?: FilesKept | null;       // what it kept (lib/files.ts); a row has the counts only
  upgrade_steps?: Step[];         // an upgrade's steps so far, while it runs (UpgradeSteps.tsx)
  upgrade_usual?: Usual | null;   // what its steps usually take on its node (coordinator/upgrade_usual.py)
  needs?: string[];
  can_run_on?: string[];
  waiting_for?: string | null;
  branch_busy?: string | null;
  held_by?: string[];             // nodes whose own checks keep it waiting (A node that rests)
  retries?: number;               // put back in line once, as its node could not set it up
  workflow?: string | null;
  // Why a waiting row stands where it does, while an order rule is on or it was moved
  // (docs/design.md, Order of the line).
  place_reason?: string | null;
  order?: Order | null;
  place?: "quick" | "light" | null;  // running in its node's quick or light place, beside the slots (M16.11, M16.18)
  light?: { light: boolean; code: string; text: string; after?: string[] } | null;  // a light job: when it starts, or why it left the place (M16.18)
  ahead?: Ahead | null;           // its download while it waits (M16.22)
  moved?: "front" | "before" | "after" | null;
}

export interface Step {
  stage: string;
  started_at: number;
  finished_at: number | null;
  exit_code?: number | null;
  bytes_downloaded?: number | null;
  failing_line?: string | null;
}

export interface Usual {
  runs?: number;
  job_s?: number | null;
  stages?: Record<string, number>;
}

export interface Activity {
  output_idle_s?: number | null;
  job_cpu_pct?: number | null;
}

export interface JobDetail extends Job {
  base_commit?: string | null;
  timeout_min?: number | null;
  toolchain?: unknown;
  setup?: string | null;
  command?: string | null;
  stop_text?: string | null;
  steps?: Step[];
  usual?: Usual | null;
  ci_usual?: Usual | null;   // a GitHub job's usual length of each step (coordinator/ci_steps.py)
  failed_stage?: string | null;
  activity?: Activity | null;
  log_size?: number;
  files_pack?: FilesPack | null;
  project_retired?: boolean;       // its project is retired now (M33.4)
}

export interface QueueSnapshot {
  now: number;
  running: Job[];
  queued: Job[];
  recent: Job[];
  // Set when the node started today: `recent` holds only today's jobs (coordinator/fresh_day.py).
  fresh_since?: number;
  // Every pause in force, whole-node stops first (lib/pauses.ts); absent from an older server.
  pauses?: Pause[];
}

export type MachineState = "available" | "busy" | "offline" | "draining" | "dev" | "resting";

export interface Machine {
  name: string;
  state: MachineState | string;
  slots: number;
  free_slots: number;
  held_slots?: number;            // slots a person holds, not free and not running a job
  held?: HeldBy | null;
  quick_place?: "free" | "busy" | null;  // one more place for a quick job; null while not in force
  light_place?: "free" | "busy" | null;  // one for a light job; null while off (M16.18)
  capabilities: string[];
  last_seen?: number | null;
  cpu_pct?: number | null;
  mem_pct?: number | null;
  cores?: number | null;
  net_in_kib_s?: number | null;
  net_out_kib_s?: number | null;
  jobs: Job[];
  host?: boolean;
  version?: string | null;
  priority?: string | null;       // null before the worker reported its settings
  settings_pending?: boolean;     // a change from afar waits for the node (Node settings)
  health?: Health | null;         // null while offline or before 1.41
  disk_free?: number | null;      // its fullest disk, as it last said
  disk_total?: number | null;
  internet?: Internet | null;     // whether it reaches the internet; null while offline or before 1.150
  fresh_data?: FreshRow[] | null; // what projects keep fresh there, as last heard; null before 1.204 (M16.23)
}

export interface Notice {
  kind: string;
  level: "danger" | "warning" | string;
  name?: string;
  text: string;
  fix: string;
}

export interface MachinesPanel {
  machines: Machine[];
  total: number;
  online: number;
  free_slots: number;
  notices?: Notice[];
  asks?: Ask[];          // agents' requests that wait for the owner (lib/asks.ts)
  allowed?: Change[];    // changes applied without asking in the last day
  password_ask?: PasswordAsk | null;  // an agent asks for a dashboard password (M35.1)
  permission_asks?: PermissionAsk[];  // dev machines away from home ask for more (M36.5)
  access_news?: AccessNews[];  // allowed, revoked or locked from away and not seen yet, at home only (M36.5)
  order_asks?: OrderAsk[];  // agents' suggested orders of nodes that wait for the owner (M27.11)
  logo?: { logo: string; at: number } | null;  // the logo picked for every browser; null until the first pick (M31.6)
  decoys_used?: DecoyUsed[];  // relays whose VPS was broken into, as far as their decoy tells (M36)
  decoys_off?: DecoyOff[];    // relays whose decoy watches nothing any more
  data_off?: [string, string][];  // project and name no node fetches, the owner's switch (M16.23)
  route?: RemoteRoute | null;  // how the node is reached from away; `off` while away mode is off, null with no gateway (M27.10)
}

export type { Disk, MachineMetrics, Sample } from "./metricTypes";
export type { ImageSource, ImageStats, Saved, SavedCi, SavedRelated, StatDay, StatRow, Stats } from "./statTypes";

// What kind of run a job is (coordinator/run_kinds.py, M33.14).
export type RunKind = "gate" | "related" | "ordinary" | "ci" | "upgrade" | "hold";
