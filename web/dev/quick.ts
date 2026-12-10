// The `quick` scene: Quick jobs first on (docs/design.md, Order modes and the quick lane), as in
// the mockup the user picked (docs/design-system/m33/order.html, the queue side): build-1 with
// its four slots busy and one job in its quick place, and five waiting for it: two in the quick
// lane, a long one passed once, one that is usually short but ran long once, one with no history.

import { job, type MockJob } from "./fixtures.ts";
import { setRules } from "./order.ts";

export function quickScene() {
  setRules({ mode: "quick", projects: { "example-api": 1, "example-reports": -1 }, branches: { main: 1, "release/*": -1 },
             workflows: { "Nightly build": -1 } },
           [{ runs: 20, longest_s: 14, can: true }, { runs: 20, longest_s: 44, can: true }, { runs: 20, longest_s: 1265, can: true },
            { runs: 20, longest_s: 540, can: true }, { runs: 0, longest_s: null, can: true }]);
  const now = Date.now() / 1000;
  const run = (id: string, age: number, usual: number, more: Record<string, unknown>) =>
    job(id, { state: "running", worker: "build-1", started_at: now - age, elapsed_s: age, usual_s: usual, section: "running",
              doing: { stage: "command", cpu_pct: 180 }, ...more });
  const lane = { by_hand: false, level: 0, levels: [], limit_s: 60, passed: false, quick: false };
  const wait = (id: string, waited: number, reason: string, order: Record<string, unknown>, more: Record<string, unknown>) =>
    job(id, { section: "queued", can_run_on: ["build-1"], needs: [], elapsed_s: waited, place_reason: `${reason}; then by arrival`,
              order: { ...lane, ...order }, ...(typeof order.usual_s === "number" ? { usual_s: order.usual_s } : {}), ...more });
  const queued: MockJob[] = [
    wait("Q00001", 4, "quick lane: usually 12s", { quick: true, runs: 20, usual_s: 12, longest_s: 14 },
         { project: "example-web", job: "lint", branch: "main" }),
    wait("Q00002", 2, "quick lane: usually 38s", { quick: true, runs: 20, usual_s: 38, longest_s: 44 },
         { job: "typecheck", branch: "feature/login" }),
    wait("Q00003", 860, "a quick job took a slot ahead of it once; the next free slot is its",
         { passed: true, runs: 20, usual_s: 760, longest_s: 1265 }, { project: "example-api", job: "e2e", branch: "main" }),
    wait("Q00004", 545, "not quick: took 9m once in its last 20 runs", { runs: 20, usual_s: 48, longest_s: 540 },
         { project: "example-docs", job: "build", branch: "main", client_os: "Linux" }),
    wait("Q00005", 401, "no usual length yet", { runs: 0, usual_s: null }, { project: "example-mobile", job: "check", branch: "fix/typos" }),
  ];
  const running = [
    run("A41F9C", 134, 240, { branch: "feature/login" }),
    run("B0E6F5", 410, 720, { project: "example-storefront-checkout", job: "check-and-integration", branch: "feature/checkout-address-validation-rework" }),
    run("C07E55", 41, 180, { kind: "runner", project: "example-org__example-api", job: "CI", client: "github", client_os: null,
                             pinned_worker: "build-1", workflow: "CI", doing: { step: "Run tests", cpu_pct: 110 },
                             run_url: "https://github.com/example-org/example-api/actions/runs/3" }),
    run("D2A771", 95, 300, { project: "example-worker", job: "test", branch: "fix/retry", client_os: "Linux" }),
    run("E93B21", 3, 5, { job: "scan", place: "quick", doing: { stage: "command", cpu_pct: 40 } }),
  ];
  return { running, queued, machines: { "build-1": { slots: 4, state: "busy", more: { quick_place: "busy", free_slots: 0 } },
                                        "build-2": { slots: 2, state: "available", more: { quick_place: "free" } } } };
}
