// The `upgrade` and `upgraded` scenes for `npm run dev` (M32.5, the page across the restart):
// `upgrade` has build-1, the dashboard's own node, upgrading to MULEBOX_MOCK_TO (9.9.9 unless
// set), at Restart services; stop the dev server to see the card while the page cannot hear it.
// `upgraded` has that upgrade passed a few seconds ago: start it again with
// MULEBOX_MOCK_VERSION set to the same version, and the page open from before reloads on the new
// version, carrying its view, then says "Upgraded to" it once it has read `/healthz`.

import { job, type MockJob } from "./fixtures.ts";

const now = () => Date.now() / 1000;
const TO = process.env.MULEBOX_MOCK_TO ?? "9.9.9";
const step = (stage: string, from: number, to: number | null) =>
  ({ stage, started_at: now() - from, finished_at: to === null ? null : now() - to, exit_code: 0 });
const behind = (id: string, project: string, position: number) => job(id, {
  project, section: "queued", position, can_run_on: ["build-1"],
  waiting_for: "it starts once the upgrade of build-1 is done" });

function upgradeJob(more: Record<string, unknown>): MockJob {
  return job("UPGR05", { kind: "upgrade", project: "mulebox", job: "upgrade", branch: TO, client: "alice-mac",
    pinned_worker: "build-1", worker: "build-1", started_at: now() - 75, ...more });
}

export function upgradeScene() {
  const running = [upgradeJob({ state: "running", section: "running", elapsed_s: 75,
    upgrade_usual: { runs: 3, job_s: 88, stages: { install: 6, restart: 20, trial: 61, programs: 1 } },
    upgrade_steps: [step("prepare", 300, 296), step("send", 296, 290), step("install", 30, 25), step("restart", 25, null)] })];
  return { running, queued: [behind("NEXT01", "example-app", 1), behind("NEXT02", "example-api", 2)],
           machines: { "build-1": { state: "busy" } } };
}

export function upgradedScene() {
  const recent = [upgradeJob({ state: "finished", outcome: "passed", shown_state: "passed", exit_code: 0,
    section: "recent", finished_at: now() - 5, duration_s: 92 })];
  return { running: [] as MockJob[], queued: [behind("NEXT01", "example-app", 1), behind("NEXT02", "example-api", 2)], recent,
           machines: { "build-1": { state: "available" } } };
}
