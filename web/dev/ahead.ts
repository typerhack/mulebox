// Jobs that download while they wait (M16.22) for `npm run dev`: both slots busy, three waiting jobs
// downloading, one by a step that gives no amount, one ready, one with nothing to download, one waiting for its turn.

import { job } from "./fixtures.ts";

const MB = 2 ** 20;

export function aheadScene() {
  const at = Date.now() / 1000;
  const run = (id: string, age: number, usual: number, more: Record<string, unknown>) =>
    job(id, { state: "running", worker: "build-1", started_at: at - age, elapsed_s: age, usual_s: usual, section: "running",
              doing: { stage: "command", unseen: [], output_at: at - 1, cpu_pct: 380, last_line: "tests/test_queue.py ......" }, ...more });
  const wait = (id: string, more: Record<string, unknown>) => job(id, { section: "queued", can_run_on: ["build-1"], needs: [], usual_s: 420, ...more });
  const going = (text: string, download: object | null) => ({ waiting_for: "downloading, moves to a slot when ready",
    ahead: { state: "downloading", text, worker: "build-1", since: at - 200, download } });
  const running = [run("5A1000", 250, 540, { branch: "main", job: "test" }), run("5A1100", 90, 300, { project: "docs-site", job: "build", branch: "nav-rework" })];
  const queued = [
    wait("5A2000", { job: "e2e", branch: "main", ...going("downloading, moves to a slot when ready",
      { what: "image", name: null, done_bytes: 312 * MB, total_bytes: 906 * MB, rate_bytes_s: 1.4 * MB, as_of_s: 1, stalled: false }) }),
    wait("5A2100", { project: "docs-site", job: "links", branch: "nav-rework", ...going("downloading, moves to a slot when ready",
      { what: "browser", name: "Chromium 141", done_bytes: 38 * MB, total_bytes: null, rate_bytes_s: 0.6 * MB, as_of_s: 1, stalled: false }) }),
    wait("5A2150", { job: "security", branch: "main", ...going("downloading, moves to a slot when ready",
      { what: "step", quiet_s: 125, last_line: "INFO [vulndb] Downloading artifact... repo=\"registry.example.com/trivy-db:2\"" }) }),
    wait("5A2200", { job: "e2e", branch: "fix/login", ahead: { state: "ready", text: "downloaded, ready for a slot", worker: "build-1", since: at - 30, download: null },
                     estimate: { start_at: at + 210, end_at: at + 630 } }),
    wait("5A2300", { job: "lint", branch: "fix/path-guards", usual_s: 40, estimate: { start_at: at + 290, end_at: at + 330 } }),
    wait("5A2400", { job: "e2e", branch: "fix/upload", waiting_for: "waits for its turn to download",
                     ahead: { state: "waiting", text: "waits for its turn to download", worker: null, since: null, download: null } }),
    wait("5A2500", { project: "docs-site", job: "preview", branch: "main", ahead: { state: "failed", text: "its download failed twice, so it downloads in its slot", worker: "build-1", since: at - 60, download: null },
                     estimate: { start_at: at + 640, end_at: at + 1060 } }),
  ].map((row, i) => ({ ...row, position: i + 1 }));
  return { running, queued, machines: { "build-1": { slots: 2, state: "busy", more: { free_slots: 0 } } } };
}
