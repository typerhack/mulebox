// The `ends` scene for `npm run dev` (MULEBOX_MOCK_SCENE=ends): jobs end every few seconds, in
// turn passed, failed, cancelled and two at once, so a card's end (M33.15,
// docs/design-system/m33/job-ends.html, option A) is seen again and again. build-1 runs three
// cards with one job waiting beside them; build-2 runs one. Each ended job is replaced by a new
// one, so the lanes stay full.

import { job, type MockJob } from "./fixtures.ts";

const now = () => Date.now() / 1000;
const NAMES = [["example-app", "test"], ["example-portal", "integration"], ["example-app", "build"], ["example-api", "check"],
               ["example-worker", "lint"], ["docs-site", "build"]];
const LINES = ["PASS src/login/form.test.ts (14 tests) 212ms", "Seeding database: appointments",
               "webpack 5.91.0 compiling production bundle", "ok 41 - guards/path.sh"];
let made = 0;

function fresh(worker: string): MockJob {
  const n = made++, [project, name] = NAMES[n % NAMES.length], age = 40 + (n * 37) % 200;
  return job(`E${String(n).padStart(5, "0")}`, { state: "running", worker, project, job: name, section: "running",
    branch: n % 2 ? "main" : `feature/item-${n}`, started_at: now() - age, elapsed_s: age, usual_s: 240 + (n % 3) * 120,
    doing: { stage: "command", cpu_pct: 80 + (n * 53) % 400, last_line: LINES[n % LINES.length], output_at: now() - 1 } });
}

export function endsScene() {
  const running = [fresh("build-1"), fresh("build-1"), fresh("build-1"), fresh("build-2")];
  const queued = [job("W00001", { section: "queued", can_run_on: ["build-1"], needs: [], project: "example-api", job: "test" })];
  return { running, queued, recent: [] as MockJob[], machines: { "build-1": { slots: 3, state: "busy" }, "build-2": { slots: 2, state: "busy" } } };
}

const TURNS = [["passed"], ["failed"], ["cancelled"], ["passed", "failed"]];
let turn = 0;

// One turn: the running jobs end as listed, each replaced on its machine by a new one.
export function endsTick(queue: { running: MockJob[]; recent: MockJob[] }) {
  for (const row of queue.running) {
    Object.assign(row, { elapsed_s: (row.elapsed_s as number) + 4 });
    Object.assign(row.doing as object, { output_at: now() - 1 });
  }
  const ends = TURNS[turn++ % TURNS.length];
  ends.forEach((state, index) => {
    const at = (turn + index) % queue.running.length, row = queue.running[at];
    queue.running.splice(at, 1, fresh(row.worker as string));
    Object.assign(row, { state: "finished", outcome: state, shown_state: state, section: "recent", finished_at: now(),
                         duration_s: row.elapsed_s, exit_code: state === "passed" ? 0 : state === "failed" ? 1 : null });
    queue.recent.unshift(row);
  });
  queue.recent.splice(20);
}
