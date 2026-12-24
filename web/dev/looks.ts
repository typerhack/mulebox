// The `looks` scene for `npm run dev` (MULEBOX_MOCK_SCENE=looks): a running job in each
// verdict of "A job that looks stuck" (docs/design.md), with the coordinator's sentences:
// working (nothing shown), slow, waiting on purpose, asking for input and stuck, and a job
// with no verdict at all. One waits behind them. With M33.9's Output row: a job writing a line
// every 2 s with no CPU, the same boosted and never waiting for a core (M16.14), a count with no total, and the quiet ones' last lines
// aged with them (looksTick moves the writers' lines on).

import { job, type MockJob } from "./fixtures.ts";

const now = () => Date.now() / 1000;
type More = Record<string, unknown>;
const MB = 1000 ** 2;

const run = (id: string, worker: string, age: number, more: More) =>
  job(id, { state: "running", worker, started_at: now() - age, elapsed_s: age, usual_s: 240, section: "running",
            doing: { stage: "command", cpu_pct: 0 }, ...more });
// `since` moves with the clock, so the quiet time reads the same on every load and counts on.
const quiet = (verdict: string, seconds: number, stage: string, last_line: string, text: string) =>
  ({ verdict, text, stage, last_line, limit_s: 120, since: now() - seconds, quiet_s: seconds });

export function looksScene() {
  const running = [
    run("A41F9C", "build-1", 134, { branch: "feature/login-form", doing: { stage: "command", cpu_pct: 320,
      progress: { pct: 45, source: "counter", runner: "pytest", done: 45, total: 100, text: "45% (pytest's own counter)", whole: 55 } },
      looks: { verdict: "working", text: "", stage: "command", last_line: "vitest run", limit_s: 120 } }),
    run("4F30C2", "build-1", 200, { project: "docs-site", job: "preview", branch: "nav-rework", usual_s: 420,
      doing: { stage: "command", cpu_pct: 20, unseen: ["docker build"], last_line: "#12 [build 4/6] RUN npm run build", output_at: now() - 4 } }),
    run("B0E6F5", "build-1", 362, { project: "example-shop", branch: "fix/cart-total", client_os: "Linux", usual_s: 180,
      doing: { stage: "toolchain", cpu_pct: 0, download: { what: "tool", name: "node-v22.tar.xz", done_bytes: 41 * MB,
        total_bytes: 300 * MB, rate_bytes_s: 12_000, as_of_s: 2, net_bytes_s: 12_000, net_scope: "job", quiet_s: 0, stalled: false } },
      looks: { verdict: "slow", stage: "toolchain", last_line: "Downloading node-v22.tar.xz", limit_s: 120,
               text: "Downloading slowly: 12 KB/s, 41 MB of 300 MB of node-v22.tar.xz. Nothing else has moved for 3m." } }),
    run("C07E55", "build-1", 581, { project: "example-api", job: "integration", branch: "main", usual_s: 720,
      doing: { stage: "command", cpu_pct: 0, last_line: "Retrying in 60 s (attempt 3 of 5)", output_at: now() - 240 },
      looks: quiet("waiting", 240, "command", "Retrying in 60 s (attempt 3 of 5)",
                   "Quiet for 4m, but its last line says it is waiting: \"Retrying in 60 s (attempt 3 of 5)\".") }),
    run("D2A771", "build-2", 172, { project: "example-site", job: "build", branch: "chore/scaffold", client_os: "Linux", usual_s: 60,
      doing: { stage: "setup", cpu_pct: 0 },
      looks: quiet("asking", 150, "setup", "Overwrite existing files? [y/N]",
                   "Waiting for an answer it will never get, for 2m 30s: \"Overwrite existing files? [y/N]\". Cancel it and make the command non-interactive.") }),
    run("E93B21", "build-2", 331, { job: "migrate", branch: "feature/orders-table", usual_s: 40,
      doing: { stage: "command", cpu_pct: 0, last_line: "Running migrations...", output_at: now() - 310 },
      looks: quiet("stuck", 310, "command", "Running migrations...",
                   "Looks stuck: no output, no CPU, no I/O for 5m 10s in stage command. Last line: \"Running migrations...\". Look at its log or cancel it.") }),
    run("F5C310", "build-2", 20, { project: "example-worker", branch: "chore/deps", doing: { stage: "images", cpu_pct: 90 } }),
    run("G0A711", "build-1", 215, { project: "example-portal", job: "guards", branch: "fix/path-guards", usual_s: 300,
      doing: { stage: "command", cpu_pct: 0, writes: "guards/path.sh" } }),
    run("H1B822", "build-1", 215, { project: "example-portal", job: "guards", branch: "fix/upload-guards", usual_s: 300, boost: true,
      doing: { stage: "command", cpu_pct: 40, cpu_waiting_pct: 0.4, writes: "guards/upload.sh" } }),
    run("J7C933", "build-2", 300, { project: "example-web", job: "run", branch: "feat/ui-tests", usual_s: null,
      doing: { stage: "command", cpu_pct: 180, writes: "src/features/jobs/OutputRow.test.tsx with a very long name that goes past the card",
               progress: { pct: null, source: "count", runner: "vitest", done: 466, total: null,
                           text: "466 tests so far, nothing earlier to measure against", whole: null } } }),
  ];
  const queued: MockJob[] = [job("W00001", { section: "queued", can_run_on: ["build-1", "build-2"], needs: [], project: "docs-site", job: "build" })];
  return { running, queued, machines: { "build-1": { slots: 5, state: "busy" }, "build-2": { slots: 5, state: "busy" } } };
}

// The writers print a line every tick: "ok N - <file>", with its time.
let line = 0;
export function looksTick(running: MockJob[]) {
  line += 1;
  for (const row of running) {
    const doing = row.doing as { writes?: string; last_line?: string; output_at?: number } | undefined;
    if (!doing?.writes) continue;
    doing.last_line = `ok ${line} - ${doing.writes}`;
    doing.output_at = now();
  }
}
