// The `starts` scene (M16.13, option A of docs/design-system/m16/start-estimate.html): build-1
// with two running and six waiting, as the mockup draws them: a start in minutes, a boost and
// another node to start sooner, a GitHub run likely to be cancelled, a row whose end is not known
// and one whose start is not known; a paused one starts "when resumed", one behind a job on its
// branch and one behind a job past its usual time "when free". build-2 is free.

import { job, type MockJob } from "./fixtures.ts";

const now = () => Date.now() / 1000;
const min = (m: number) => now() + m * 60;
type More = Record<string, unknown>;

const run = (id: string, age: number, usual: number, more: More) =>
  job(id, { state: "running", worker: "build-1", started_at: now() - age, elapsed_s: age, usual_s: usual, section: "running",
            doing: { stage: "command", cpu_pct: 220 }, ...more });
const wait = (id: string, waited: number, estimate: More, more: More) =>
  job(id, { section: "queued", can_run_on: ["build-1"], needs: [], elapsed_s: waited, estimate, ...more });
const boost = { kind: "boost", start_at: min(4) };

export function startsScene() {
  const running = [
    run("R00001", 130, 360, { job: "test", branch: "main" }),
    run("R00002", 302, 840, { project: "docs-site", job: "build", branch: "main" }),
  ];
  const queued: MockJob[] = [
    wait("S00001", 554, { start_at: min(4), end_at: min(7.2) }, { job: "check", branch: "feature/login", usual_s: 190 }),
    wait("S00002", 460, { start_at: min(7.2), end_at: min(8.5), choices: [boost] }, { project: "docs-site", job: "lint", branch: "main", usual_s: 80, moved: true }),
    wait("S00003", 362, { start_at: min(8.5), end_at: min(25.5), choices: [boost, { kind: "github" }], likely_cancelled: true,
                          limit_min: 30, sent_at: now() - 362 - 6 * 60 },
         { kind: "runner", project: "example-org__example-app", job: "CI (e2e)", branch: "release/2.4", client: "github",
           client_os: null, pinned_worker: "build-1", can_run_on: undefined, usual_s: 1020,
           run_url: "https://github.com/example-org/example-app/actions/runs/7" }),
    wait("S00004", 277, { start_at: min(9), end_at: min(17), choices: [boost, { kind: "elsewhere", node: "build-2", start_at: now() }] },
         { project: "example-api", job: "test", branch: "fix/cart", pinned_worker: "build-1", usual_s: 480 }),
    wait("S00005", 135, { start_at: min(17), choices: [boost] }, { project: "docs-site", job: "links", branch: "main" }),
    wait("S00006", 41, { unknown_ahead: ["job-01EXAMPLES00005"], choices: [boost] }, { job: "build", branch: "main", usual_s: 300, can_run_on: ["build-1", "build-2"] }),
    wait("S00007", 20, { none: "paused" }, { project: "example-worker", job: "check", branch: "chore/deps", paused: true, usual_s: 120, can_run_on: ["build-1", "build-2"] }),
    wait("S00008", 12, { start_at: min(0.5), end_at: min(2.5) }, { project: "example-web", job: "lint", branch: "main", usual_s: 120,
                                                              can_run_on: ["build-1", "build-2"] }),
    wait("S00009", 10, { start_at: now(), end_at: min(3), after: running[0].job_id }, { job: "check", branch: "main", usual_s: 180, branch_busy: running[0].job_id }),
    wait("S00010", 9, { start_at: now(), end_at: min(2), late: running[1].job_id, choices: [{ kind: "boost" }] }, { project: "example-api", job: "lint", branch: "main", usual_s: 120, can_run_on: ["build-1", "build-2"] }),
    wait("S00011", 8, { start_at: min(5), end_at: min(6), after: running[0].job_id }, { job: "lint", branch: "main", usual_s: 60, branch_busy: running[0].job_id }),
  ];
  return { running, queued, machines: { "build-1": { slots: 2, state: "busy" }, "build-2": { slots: 2, state: "busy" } } };
}
