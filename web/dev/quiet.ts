// The `quiet` scene for `npm run dev` (MULEBOX_MOCK_SCENE=quiet): the five cases of
// docs/design-system/m33/quiet-working.html (M33.13), with the coordinator's sentences:
// (a) quiet within the stage's usual quiet, (b) quiet while its own data moves, (c) a runner's
// dots, counted and never shown as the Output line, (d) the card of (a) past twice its usual
// quiet, (e) quiet with no evidence and no history, which gets nothing. quietTick keeps (c)'s
// output fresh, and (a) and (b) their evidence, as a node's new reports would.

import { job, type MockJob } from "./fixtures.ts";

const now = () => Date.now() / 1000;
type More = Record<string, unknown>;
const LINE = "webpack 5.91.0 compiling production bundle";

const run = (id: string, worker: string, age: number, more: More) =>
  job(id, { state: "running", worker, started_at: now() - age, elapsed_s: age, section: "running", ...more });
// `since` moves with the clock, so the quiet time reads the same on every load and counts on.
const looks = (verdict: string, seconds: number, text: string, more: More = {}) =>
  ({ verdict, text, stage: "command", limit_s: 120, since: now() - seconds, quiet_s: seconds, ...more });

export function quietScene() {
  const running = [
    run("A41F9C", "build-1", 185, { branch: "feature/login-form", usual_s: 360,
      doing: { stage: "command", cpu_pct: 0, last_line: LINE, output_at: now() - 70 },
      looks: looks("quiet_usual", 70, "Quiet, as usual: no output for 1m 10s; up to 2m 30s between lines is usual in "
        + "stage command, from its last 5 passed runs.", { limit_s: 300, usual_gap_s: 150, usual_runs: 5, holds_until: now() + 80 }) }),
    run("H1B822", "build-1", 140, { project: "example-clinic", job: "integration", branch: "fix/upload-guards", usual_s: 540,
      doing: { stage: "command", cpu_pct: 10, last_line: "Seeding database: appointments", output_at: now() - 45 },
      looks: looks("quiet_working", 45, "Quiet, still working: no output for 45s, and reading and writing 3.1 MB/s.",
        { figure: "reading and writing 3.1 MB/s", holds_until: now() + 26 }) }),
    run("G0A711", "build-2", 72, { project: "example-clinic", job: "test", branch: "fix/path-guards", usual_s: 300,
      // only dots arrive: the node sends no last line, so the card has the count line and no Output row
      doing: { stage: "command", cpu_pct: 120, last_line: null, output_at: now() - 2, dots: true,
        progress: { pct: null, source: "count", runner: "dots", done: 120, total: null, whole: null,
          text: "about 120 tests passed so far (counted from the runner's dots; nothing earlier to measure against, so no percentage)" } },
      looks: { verdict: "working", text: "", stage: "command", limit_s: 120 } }),
    run("A52E07", "build-2", 435, { branch: "feature/login-form", job: "build", usual_s: 360,
      doing: { stage: "command", cpu_pct: 0, last_line: LINE, output_at: now() - 320 },
      looks: looks("stuck", 320, `Looks stuck: no output, no CPU and no data moving for 5m 20s in stage command. Last line: "${LINE}".`,
        { limit_s: 300 }) }),
    run("F5C310", "build-3", 90, { job: "run", branch: "chore/deps", usual_s: null,
      doing: { stage: "command", cpu_pct: 0, last_line: "Running smoke checks against the staging build", output_at: now() - 50 },
      looks: { verdict: "working", text: "", stage: "command", limit_s: 120 } }),
  ];
  const queued: MockJob[] = [job("W00002", { section: "queued", can_run_on: ["build-1", "build-2", "build-3"], needs: [] })];
  return { running, queued, machines: { "build-1": { slots: 2, state: "busy" }, "build-2": { slots: 2, state: "busy" },
                                        "build-3": { slots: 2, state: "busy" } } };
}

// (c) prints a row of dots every tick: its output stays fresh and its count grows.
export function quietTick(running: MockJob[]) {
  for (const row of running) {
    // (a) and (b) stay as drawn: each tick is a new report with the same quiet and evidence
    const seen = row.looks as { verdict?: string; since?: number; quiet_s?: number; holds_until?: number } | undefined;
    const held = seen?.verdict === "quiet_working" ? [45, 26] : seen?.verdict === "quiet_usual" ? [70, 80] : null;
    if (seen && held) {
      Object.assign(seen, { since: now() - held[0], quiet_s: held[0], holds_until: now() + held[1] });
      Object.assign(row.doing as object, { output_at: now() - held[0] });
    }
    const doing = row.doing as { dots?: boolean; output_at?: number; progress?: { done: number } } | undefined;
    if (!doing?.dots) continue;
    doing.output_at = now();
    if (doing.progress) doing.progress.done += 7;
  }
}
