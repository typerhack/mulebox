// The `pauses` and `pause` scenes for `npm run dev` (docs/design.md, Pauses say who and why;
// docs/design-system/pauses/). `pauses`: one pause of every kind, whole-node stop first, as
// coordinator/pauses.py lists them: every node stopped for an upgrade, an upgrade of build-2
// waiting in line, a hold of build-1 waiting, build-2 draining (by a person, no reason),
// example-app paused by Claude Code with a session, and one job paused by Codex with none.
// `pause`: example-app paused with nothing waiting, the case where the page used to show nothing.
// Resume and Release drop the pause, as the coordinator does (dropPause, from dev/mock.ts).

import { job, type MockJob } from "./fixtures.ts";

const now = () => Date.now() / 1000;
const MIN = 60;
const clock = (t: number) => new Date(t * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
export type MockPause = Record<string, unknown> & { kind: string; target: string; job_id?: string };

const claude = { agent: "Claude Code", session: "7f3a91c2e4", machine: "alice-mac", from: "example-tool" };
const app = (): MockPause => ({ kind: "project", target: "example-app", by: claude, who: "Claude Code (session 7f3a91c2) on alice-mac, from example-tool",
  why: "drill for a new feature, 3 min", at: now() - 8 * MIN, until: now() + 22 * MIN });
const running = (id: string, worker: string, more: Record<string, unknown> = {}) =>
  job(id, { state: "running", worker, section: "running", started_at: now() - 134, elapsed_s: 134, usual_s: 240,
            doing: { stage: "command", cpu_pct: 210 }, ...more });

export function pausesScene() {
  const upgrade = job("UPGR01", { kind: "upgrade", project: "mulebox", job: "upgrade", branch: "1.63.0", client: "alice-mac", section: "queued",
    pinned_worker: "build-2", can_run_on: ["build-2"], waiting_for: "it installs once the jobs running on build-2 end; nothing new starts there meanwhile" });
  const hold = job("H0LD03", { kind: "hold", project: "mulebox", job: "hold", branch: "the whole node", client: "dev-3", section: "queued",
    pinned_worker: "build-1", hold: { slots: 0, for_s: 90 * MIN }, waiting_for: "it takes build-1 once it is free and nothing ahead in line could start there" });
  const shop = job("SHOP01", { project: "example-shop", job: "integration", branch: "fix/cart-total", section: "queued", can_run_on: ["build-1"], paused: true,
    waiting_for: `paused by Codex on alice-mac, from example-shop at ${clock(now() - 5 * MIN)}: "waiting for a fix to its migration"; for the owner: \`mulebox resume job-01EXAMPLESHOP01\` lets it start` });
  const appJob = job("APP001", { branch: "feature/login-form", section: "queued", can_run_on: ["build-1"],
    waiting_for: `project example-app is paused by Claude Code (session 7f3a91c2) on alice-mac, from example-tool at ${clock(now() - 8 * MIN)}: "drill for a new feature, 3 min", until ${clock(now() + 22 * MIN)}; for the owner: \`mulebox project resume example-app\` lets it go on` });
  const queued = [upgrade, hold, appJob, shop, job("BLOG01", { project: "example-blog", section: "queued", can_run_on: ["build-1"],
    waiting_for: "every node is stopped for an upgrade; it starts once the upgrade is done" })];
  const pauses: MockPause[] = [
    { kind: "node", target: "every node", by: {}, who: "alice on alice-mac", why: "an upgrade", at: now() - 2 * MIN, until: now() + 13 * MIN },
    { kind: "upgrade", target: "build-2", job_id: upgrade.job_id, state: "queued", by: {}, who: "alice-mac", why: "upgrade to 1.63.0", at: now() - 3 * MIN, until: null },
    { kind: "hold", target: "build-1", job_id: hold.job_id, state: "queued", holds: "the whole node", by: { person: "dev-3", machine: "dev-3" },
      who: "dev-3 on dev-3", why: "a benchmark by hand", at: now() - MIN, until: null },
    { kind: "machine", target: "build-2", by: { person: "alice", machine: "alice-mac" }, who: "alice on alice-mac", why: null, at: now() - 30 * MIN, until: null },
    app(),
    { kind: "job", target: shop.job_id, project: "example-shop", state: "queued", by: { agent: "Codex", machine: "alice-mac", from: "example-shop" },
      who: "Codex on alice-mac, from example-shop", why: "waiting for a fix to its migration", at: now() - 5 * MIN, until: null },
  ];
  return { running: [running("RUN001", "build-1", { project: "example-api", job: "unit" }), running("RUN002", "build-2", { project: "example-docs", job: "lint" })],
           queued: queued as MockJob[], pauses, machines: { "build-1": { slots: 2, state: "available" }, "build-2": { slots: 2, state: "draining" } } };
}

export function pauseScene() {
  return { running: [running("RUN001", "build-1", { project: "example-api", job: "unit" })], queued: [] as MockJob[], pauses: [app()],
           machines: { "build-1": { slots: 2, state: "available" }, "build-2": { slots: 2, state: "available" } } };
}

// What Resume or Release lifts: the pause goes from the list, as on the coordinator.
export function dropPause(pauses: MockPause[] | undefined, kind: string, target: string) {
  if (!pauses) return;
  const at = pauses.findIndex((p) => p.kind === kind && (p.job_id ?? p.target) === target);
  if (at >= 0) pauses.splice(at, 1);
}
