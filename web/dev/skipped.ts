// The `skipped` scene for `npm run dev` (MULEBOX_MOCK_SCENE=skipped, M34.8): why a CI step was
// skipped. A GitHub run running with the node's proven yes (its card's line); finished runs for
// History and their pages: a proven yes that skipped steps in the job that asked, a no, a gate
// job of its own whose yes the node cannot show skipped anything (no "So", no "saved"), a job
// that asked twice (a no, then a yes on another step), a no whose step the node could not tell
// (shown above the steps), and an older run with no answer kept. The
// answers carry what coordinator/skip_proof.py proves (`asked_in`, `skipped`); each run's page
// has its own log, as the worker writes it.

import { job, type MockJob } from "./fixtures.ts";
import { TEST_LOGS } from "./tests.ts";

const now = () => Date.now() / 1000;
type More = Record<string, unknown>;
const GATE = "job-01EXAMPLE7F3K2A";
const iso = (t: number) => new Date(t * 1000).toISOString().replace(/\.\d+Z$/, "Z");
const CI: More = { kind: "runner", client: "github", client_os: null, worker: "build-1", run_kind: "ci",
                   run_url: "https://github.com/example-org/example-app/actions/runs/7" };
const USUAL = { runs: 6, stages: { "Set up job\n1": 2, "Checkout\n1": 4, "Ask the node\n1": 1, "Install\n1": 41, "Test\n1": 302,
                                   "Lint\n1": 22, "Complete job\n1": 1 } };

// A step as the worker writes it: its start, its output, its end.
type Step = [name: string, took: number, result?: string, output?: string[]];
function log(start: number, steps: Step[]): string[] {
  let t = Math.floor(start);
  return steps.flatMap(([name, took, result = "passed", output]) => {
    const from = t;
    t += took;
    return [`mulebox: step at ${iso(from)}: ${name}`, ...(output ? [`--- output of ${name}`, ...output] : []),
            `mulebox: step ${result} at ${iso(t)}: ${name}`];
  });
}
// A step as the node names it (coordinator/skip_proof.py): its name and the second it started.
type Ref = { name: string; started_at: number };
function ref(start: number, steps: Step[], name: string, nth = 0): Ref {
  let t = Math.floor(start);
  for (const [stepName, took] of steps) {
    if (stepName === name && nth-- === 0) return { name, started_at: t };
    t += took;
  }
  throw new Error(`no step ${name}`);
}
const ASKED_YES = ["$ mulebox passed check", "example-app: these files passed check on build-1 in job 7F3K2A.", "passed=true"];
const ASKED_NO = ["$ mulebox passed check", "example-app: no full pass of exactly these files in the last 24 hours.", "passed=false"];
const heavy = (yes: boolean): Step[] => yes
  ? [["Install", 0, "skipped"], ["Test", 0, "skipped"], ["Lint", 0, "skipped"]]
  : [["Install", 44], ["Test", 309, "failed"], ["Lint", 0, "skipped"]];
const inJob = (yes: boolean): Step[] => [["Set up job", 2], ["Checkout", 4], ["Ask the node", 1, "passed", yes ? ASKED_YES : ASKED_NO],
  ...heavy(yes), ["Upload coverage", 0, "skipped"], ["Complete job", 1]];
const proof = (start: number, steps: Step[], names: string[]) => names.map((name) => ref(start, steps, name));
const yes = (asked: number, asker: Ref | null, skipped: Ref[], usual = 372, passedAt = now() - 1800) => ({
  passed: true, why: "these files passed the full job", job: "check", job_id: GATE, asked_at: asked, usual_s: usual,
  passed_at: passedAt, took_s: usual, asked_in: asker, skipped });
const no = (asked: number, asker: Ref | null) => ({ passed: false, why: "no full pass of exactly these files in the last 24 hours",
  job: "check", job_id: null, asked_at: asked, usual_s: null, asked_in: asker, skipped: [] });

function finished(id: string, end: number, took: number, state: string, steps: Step[], more: More): MockJob {
  const row = job(id, { ...CI, project: "example-org__example-app", state: "finished", outcome: state, shown_state: state,
                        exit_code: state === "passed" ? 0 : 1, section: "recent", started_at: end - took, finished_at: end,
                        duration_s: took, ci_usual: USUAL, ...more });
  TEST_LOGS[row.job_id] = log(end - took, steps);
  return row;
}

export function skippedScene() {
  const t = now();
  const heavyNames = ["Install", "Test", "Lint"];
  // Running: it asked 6 s in and the node said yes; its heavy steps are skipped, it ends soon.
  const started = t - 12;
  const live = inJob(true).slice(0, 7);
  const running = [job("R7N4WS", { ...CI, project: "example-org__example-app", job: "test", branch: "chore/ci-smart-gate",
    state: "running", section: "running", started_at: started, elapsed_s: 12, usual_s: 380, ci_usual: USUAL,
    doing: { stage: "Complete job", cpu_pct: 4 },
    smart: [yes(started + 6.5, ref(started, live, "Ask the node"), proof(started, live, heavyNames))] })];
  TEST_LOGS[running[0].job_id] = log(started, live);
  const twice: Step[] = [["Set up job", 2], ["Ask the node", 1, "passed", ASKED_NO], ["Install", 44], ["Ask the node", 1, "passed", ASKED_YES],
    ["Test", 0, "skipped"], ["Complete job", 1]];
  const gate: Step[] = [["Set up job", 2], ["Checkout", 4], ["Ask the node", 1, "passed", ASKED_YES],
    ["Post Run actions/checkout@v4", 0], ["Complete job", 1]];
  const yesStart = t - 600 - 9, noStart = t - 3000 - 362, gateStart = t - 5400 - 8, twiceStart = t - 7200 - 49;
  // An answer whose step the node could not tell (an older worker, say): shown above the steps.
  const unplaced = no(noStart + 6.5, null);
  const recent = [
    finished("K2M9QD", t - 600, 9, "passed", inJob(true), { job: "test", branch: "chore/ci-smart-gate",
      smart: [yes(yesStart + 6.5, ref(yesStart, inJob(true), "Ask the node"), proof(yesStart, inJob(true), heavyNames))] }),
    finished("G0A711", t - 3000, 362, "failed", inJob(false), { job: "test", branch: "fix/upload-guards",
      ci_result: { outcome: "failed", step: "Test", message: "Process completed with exit code 1." },
      smart: [no(noStart + 6.5, ref(noStart, inJob(false), "Ask the node"))] }),
    finished("X2Y6UV", t - 5400, 8, "passed", gate, { job: "mulebox-gate", branch: "main",
      smart: [yes(gateStart + 6.5, ref(gateStart, gate, "Ask the node"), [], 460, t - 6000)] }),
    finished("P4T2WC", t - 7200, 49, "passed", twice, { job: "test", branch: "feature/two-asks",
      smart: [no(twiceStart + 2.5, ref(twiceStart, twice, "Ask the node")),
              yes(twiceStart + 47.5, ref(twiceStart, twice, "Ask the node", 1), proof(twiceStart, twice, ["Test"]))] }),
    finished("B5U8NP", t - 9000, 360, "failed", inJob(false), { job: "test", branch: "fix/older-worker",
      ci_result: { outcome: "failed", step: "Test", message: "Process completed with exit code 1." }, smart: [unplaced] }),
    finished("D7R2MN", t - 86400 * 2, 371, "passed", [["Set up job", 2], ["Checkout", 4], ["Install", 42], ["Test", 301], ["Lint", 21],
      ["Upload coverage", 0, "skipped"], ["Complete job", 1]], { job: "test", branch: "main" }),
  ];
  return { running, queued: [] as MockJob[], recent, machines: { "build-1": { slots: 2, state: "busy" } } };
}
