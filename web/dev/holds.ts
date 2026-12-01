// The `holds` scene for `npm run dev` (MULEBOX_MOCK_SCENE=holds; docs/design.md, Holding a node
// and Files back): build-1 is held whole by dev-1 with two jobs waiting for it; build-2 runs a
// job beside a one-slot hold whose dev machine went quiet, and a hold for dev-3 waits in its
// line with a job behind it. Release answers and frees the node. The finished jobs kept files
// in each way the Files panel shows: some left out, all kept, nothing matched, gone after
// files_days, and one that named nothing.

import { job, type MockJob } from "./fixtures.ts";

const now = () => Date.now() / 1000;
const HOUR = 3600, DAY = 86400, MB = 1e6;
const clock = (t: number) => new Date(t * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

const hold = (id: string, node: string, client: string, more: Record<string, unknown>) =>
  job(id, { kind: "hold", project: "mulebox", job: "hold", branch: "the whole node", client, client_os: null,
            pinned_worker: node, can_run_on: undefined, ...more });

export function holdsScene() {
  const whole = hold("H0LD01", "build-1", "dev-1", {
    state: "running", worker: "build-1", section: "running", started_at: now() - 42 * 60, elapsed_s: 42 * 60,
    hold: { slots: 0, for_s: 2 * HOUR, until: now() + 78 * 60 } });
  const one = hold("H0LD02", "build-2", "dev-2", {
    state: "running", worker: "build-2", section: "running", branch: "1 slot", started_at: now() - 25 * 60, elapsed_s: 25 * 60,
    hold: { slots: 1, for_s: HOUR, until: now() + 35 * 60, quiet_since: now() - 70, quiet_s: 70, ends_at: now() + 50 } });
  const waiting = hold("H0LD03", "build-2", "dev-3", {
    section: "queued", hold: { slots: 0, for_s: 90 * 60 },
    waiting_for: "it takes build-2 once it is free and nothing ahead in line could start there" });
  const running = [
    whole, one,
    job("A41F9C", { state: "running", worker: "build-2", branch: "feature/login-form", section: "running", started_at: now() - 134,
                    elapsed_s: 134, usual_s: 240, doing: { stage: "command", cpu_pct: 320 } }),
  ];
  const only = (id: string, node: string, more: Record<string, unknown>) =>
    job(id, { section: "queued", can_run_on: [node], needs: [], ...more });
  const held = `build-1 is held (the whole node) by dev-1 until ${clock(now() + 78 * 60)} at most (${whole.job_id})`;
  const queued = [
    only("W00001", "build-1", { project: "example-api", job: "unit", client_os: "Linux", waiting_for: held }),
    only("W00002", "build-2", { project: "example-shop", job: "integration", branch: "fix/cart-total", client_os: "Linux" }),
    waiting,
    only("W00003", "build-1", { project: "example-site", job: "build", branch: "chore/deps", waiting_for: held }),
    only("W00004", "build-2", { project: "example-worker", branch: "chore/deps",
      waiting_for: `a hold of build-2 is ahead of it in line (${waiting.job_id}): nothing behind it starts there until it ends` }),
  ];
  const done = (id: string, outcome: string, ended: number, more: Record<string, unknown>) =>
    job(id, { state: "finished", outcome, shown_state: outcome, worker: "build-1", section: "recent", started_at: now() - ended - 372,
              finished_at: now() - ended, elapsed_s: 372, duration_s: 372, exit_code: outcome === "passed" ? 0 : 1, ...more });
  const pack = (ended: number, size: number | null) => ({ days: 7, until: now() - ended + 7 * DAY, bytes: size });
  const recent = [
    done("F1LE01", "failed", 20 * 60, { job: "e2e", branch: "fix/cart-total",
      keep: ["playwright-report/", "test-results/**/*.png", "test-results/**/trace.zip", "coverage/lcov.info", "test-results/latest"],
      files: { count: 23, bytes: 187.3 * MB, left_out_count: 3, packed: true, left_out: [
        "test-results/cart-total-chromium/trace.zip: past keep_files_max (200.0 MB)", "coverage/lcov.info: matches nothing",
        "test-results/latest: is a link, not followed"] },
      files_pack: pack(20 * 60, 61.2 * MB) }),
    done("F1LE02", "passed", 35 * 60, { project: "example-api", job: "unit", client_os: "Linux", worker: "build-2", keep: ["coverage/"],
      files: { count: 2, bytes: 1.2 * MB, left_out: [], left_out_count: 0, packed: true }, files_pack: pack(35 * 60, 0.3 * MB) }),
    done("F1LE03", "passed", 47 * 60, { project: "example-site", job: "build", branch: "chore/deps" }),
    done("F1LE04", "failed", 56 * 60, { project: "example-shop", job: "integration", branch: "feature/gift-cards", client_os: "Linux", exit_code: 2,
      keep: ["reports/junit.xml", "screenshots/"],
      files: { count: 0, bytes: 0, left_out_count: 2, packed: false, left_out: ["reports/junit.xml: matches nothing", "screenshots/: matches nothing"] },
      files_pack: pack(56 * 60, null) }),
    done("F1LE05", "failed", 9 * DAY, { job: "e2e", keep: ["playwright-report/", "test-results/"],
      files: { count: 31, bytes: 164 * MB, left_out: [], left_out_count: 0, packed: true }, files_pack: pack(9 * DAY, null) }),
    hold("H0LD00", "build-1", "dev-1", { state: "finished", outcome: "passed", shown_state: "passed", worker: "build-1", section: "recent",
      started_at: now() - 3 * HOUR, finished_at: now() - 2 * HOUR, elapsed_s: HOUR, duration_s: HOUR, exit_code: 0, hold: { slots: 0, for_s: 2 * HOUR } }),
  ] as MockJob[];
  return { running: running as MockJob[], queued: queued as MockJob[], recent,
           machines: { "build-1": { slots: 2, state: "busy" }, "build-2": { slots: 2, state: "busy" } } };
}
