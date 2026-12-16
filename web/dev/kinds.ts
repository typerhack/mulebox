// The `kinds` scene for `npm run dev` (MULEBOX_MOCK_SCENE=kinds, M33.14): History with a finished
// job of every kind, today and yesterday, among them a smart CI run the node let skip (resting on
// a full gate run that is on the page too) and one it made run in full; and a waiting line with a
// row of each kind and nothing running, so the line has its columns, for the Kind column of both.

import { job, type MockJob } from "./fixtures.ts";

const now = () => Date.now() / 1000;
type More = Record<string, unknown>;
const GATE = "job-01EXAMPLE7F3K2A";
const at = (hour: number, minute: number, daysAgo = 0) => {
  const day = new Date();
  day.setDate(day.getDate() - daysAgo);
  day.setHours(hour, minute, 0, 0);
  const t = day.getTime() / 1000;  // before that hour today: earlier today, in the same order
  return t > now() ? now() - (24 - hour) * 300 - minute * 5 : t;
};
const done = (id: string, end: number, took: number, state: string, more: More = {}) =>
  job(id, { state: "finished", outcome: state === "upgraded" ? "passed" : state, shown_state: state === "upgraded" ? "passed" : state,
            exit_code: state === "passed" ? 0 : 1, worker: "build-1", section: "recent", started_at: end - took,
            finished_at: end, duration_s: took, left_out: 0, ...more });
const CI: More = { kind: "runner", client: "github", client_os: null, run_url: "https://github.com/example-org/example-app/actions/runs/7" };
const tests = (ran: number) => ({ mode: "auto", runners: { pytest: { ran, skipped: 0 } }, ran, skipped: 0, verdict: "ok" });

export function kindsScene() {
  const gateEnd = at(14, 47);
  const recent: MockJob[] = [
    done("K2M9QD", at(14, 52), 9, "passed", { ...CI, project: "example-org__example-app", job: "mulebox-gate", branch: "chore/ci-smart-gate",
      run_kind: "ci", smart: [{ passed: true, why: "these files passed the full job", job: "check", job_id: GATE, asked_at: at(14, 52) - 5,
                                usual_s: 372, passed_at: gateEnd }] }),
    done("7F3K2A", gateEnd, 372, "passed", { branch: "chore/ci-smart-gate", gate: true, run_kind: "gate", tests: tests(412) }),
    done("5D1PXA", at(14, 31), 48, "passed", { branch: "chore/ci-smart-gate", job: "related", scope: "related", narrows: "check",
      run_kind: "related", tests: tests(38) }),
    done("3B8TQE", at(14, 22), 52, "failed", { branch: "chore/ci-smart-gate", job: "related", scope: "related", narrows: "check",
      run_kind: "related" }),
    done("H1B822", at(13, 58), 124, "passed", { project: "example-clinic", job: "run", branch: "fix/upload-guards", run_kind: "ordinary" }),
    done("G0A711", at(13, 40), 511, "failed", { ...CI, project: "example-org__example-clinic", job: "test", branch: "fix/upload-guards",
      run_kind: "ci", ci_result: { result: "failed", step: "Run tests", message: "2 tests failed" },
      smart: [{ passed: false, why: "no full pass of exactly these files in the last 24 hours", job: "check", job_id: null,
                asked_at: at(13, 32), usual_s: null }] }),
    done("D7R2MN", at(12, 15), 70, "passed", { ...CI, project: "example-org__example-api", job: "lint", run_kind: "ci" }),
    done("U4C1ZK", at(11, 2), 104, "upgraded", { kind: "upgrade", job: "upgrade", project: "mulebox", branch: "1.134.0", run_kind: "upgrade",
      client: "build-1", client_os: null }),
    done("F5C310", at(10, 20), 62, "cancelled", { project: "example-api", job: "build", branch: "feature/rate-limit-with-a-long-branch-name",
      run_kind: "ordinary" }),
    done("W8E3RT", at(18, 5, 1), 460, "passed", { project: "example-clinic", gate: true, run_kind: "gate", tests: tests(318) }),
    done("X2Y6UV", at(18, 11, 1), 8, "passed", { ...CI, project: "example-org__example-clinic", job: "mulebox-gate", run_kind: "ci",
      smart: [{ passed: true, why: "these files passed the full job", job: "check", job_id: "job-01EXAMPLEW8E3RT", asked_at: at(18, 11, 1) - 4,
                usual_s: 460, passed_at: at(18, 5, 1) }] }),
  ];
  const wait = (id: string, more: More) => job(id, { section: "queued", can_run_on: ["build-1"], needs: [], usual_s: 240,
                                                    estimate: { start_at: now() + 300, end_at: now() + 540 }, ...more });
  const queued = [
    wait("Q00001", { gate: true, run_kind: "gate", branch: "feature/login" }),
    wait("Q00002", { job: "related", scope: "related", narrows: "check", run_kind: "related", branch: "fix/cart" }),
    wait("Q00003", { project: "example-api", job: "build", run_kind: "ordinary", usual_s: null }),
    wait("Q00004", { ...CI, project: "example-org__example-app", job: "mulebox-gate", run_kind: "ci", pinned_worker: "build-1" }),
  ];
  // Nothing running, so the line has the lane's whole width and its columns.
  return { running: [] as MockJob[], queued, recent, machines: { "build-1": { slots: 1, state: "busy" } } };
}
