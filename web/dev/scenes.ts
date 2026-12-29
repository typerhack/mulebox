// Other queues for `npm run dev`, picked with MULEBOX_MOCK_SCENE, to see the Jobs box's lanes
// in the shapes the default queue does not have:
//   split: build-1 runs 2 with 1 waiting for it; build-2 runs 1 with 8 waiting for it.
//   wide:  build-1 has 4 slots, all running, 2 waiting for it (long names, a paused job, a
//          GitHub run); build-2 runs 2 with 1 waiting; 2 jobs for the next free machine and
//          one no machine fits.
//   downloads: the Down meter in each state, on agent jobs and GitHub runs: a known total, no
//          total, no bytes for a while (each), the node's traffic only, a long name, a size alone,
//          and a GitHub run frozen and boosted (the narrowest card).
//   settings: the split queue, with node settings in every state the window shows: build-1
//          as suggested, build-2 with a saved change it could not take, build-3 (with
//          MULEBOX_MOCK_MACHINES=3 or more) on an older mulebox, build-4 (4 or more) in dev mode
//          on 1.25 (no auto_clean, docker_clean, max_size or warn_size); build-2 has a size
//          limit and cleanup on its own off. A change saved in the window
//          is pending for 6 s, then the node has it. MULEBOX_MOCK_CONTROLS=off turns the
//          controls off, so the window is read only.
//   order: the order rules on (dev/order.ts): seven jobs for the next free machine, each with
//          the reason for its place, one moved by hand.
//   quick: Quick jobs first on (dev/quick.ts): build-1 full with a job in its quick place, two
//          rows in the quick lane, a long one passed once, and two that say why they are not quick.
//   fresh: data projects keep fresh in every state, in Settings (M16.23, dev/fresh.ts), the queue as ever
//   light: two jobs in build-1's slots, a quick and a light job beside them, and waiting rows
//          named light (M16.18, dev/light.ts, which also has the Settings' Light jobs).
//   starts: when each waiting job starts, as in the start mockup's option A (dev/starts.ts).
//   looks: a running job in each verdict of "A job that looks stuck" (dev/looks.ts).
//   ends: jobs end every 4 s, passed, failed, cancelled and two at once, each replaced by a new
//          one (M33.15, dev/ends.ts).
//   ahead: waiting jobs that download before they get a slot (M16.22, dev/ahead.ts).
//   quiet: the five cases of a quiet job that is working (M33.13, dev/quiet.ts).
//   relay: transfers through the relay in every state of the M27.21 mockups, the route on a
//          job's page, a finished job's fetch (dev/relay.ts).
//   kinds: History with every kind of run and two smart CI runs, a waiting row of each kind (M33.14, dev/kinds.ts).
//   skipped: why a CI step was skipped: a GitHub run's card with the node's yes, and History and
//          the pages of a yes, a no, a gate job of its own and an older run (M34.8, dev/skipped.ts).
//   resting: a node that rests, one that holds back Docker, one low on disk (dev/resting.ts).
//   tests: nothing running; a finished job in each situation of "Proof that tests ran"
//          (dev/tests.ts), on the Failed, Passed and Recent tabs, the History page and its own page.
//   holds: a held node, a one-slot hold gone quiet, a hold waiting in line, and finished jobs
//          that kept files in each way the Files panel shows (dev/holds.ts).
//   upgrade, upgraded: build-1 upgrading at Restart services, then passed (dev/upgrade.ts).
//   pauses: one pause of every kind in the strip, whole-node stop first; pause: one paused
//          project with nothing waiting (dev/pauses.ts).
//   retired: the default queue, with four retirements and the rule that retires by itself on at
//          30 days, example-docs due in two days (dev/retired.ts, M33.4).
//   notices: one notice of every group for the notices panel (M33.6): build-2 rests, so one line
//          stays in sight; with the default data's two requests, idle project, dev machine out of
//          step and allowed change; example-app is paused; build-1 runs two jobs, one boosted, so
//          boosting the other moves the boost.
//   remote, remote-off, remote-unreachable, remote-none: the Remote access page (M27.10,
//          dev/remote.ts): away on with transfers and an idle session, away off, the relay
//          unreachable, no gateway.
//   remote-decoy: the decoys on two relays' VPSes were used (dev/relays.ts).
//   remote-decoy-off: two relays that are no longer watched.
//   away, away-locked, away-old: the page a dev machine opens away from home (dev/away.ts), its
//          Remote access page with every change open, with codes locked, with an older gateway.
//   home-broken, home-gone, home-updating, home-off, home-fault, and away-relay-off, away-lock-shut,
//          away-unreachable and more: a page with nothing to show and why (dev/screens.ts, M36.7).
//   ask, ask-more, away-ask: a dev machine's question from away, in the notices and on its own page
//          (dev/permission.ts, M36.5).
//   where (with MULEBOX_MOCK_MACHINES=4): where jobs go: nodes in other places, why each job went to
//          its node, and agents' picks, one for the owner to answer (dev/placement.ts, M27.11).
//   mirrors-empty: the default queue with Docker mirrors never changed, Docker Hub alone (M16.17,
//          dev/mirrors.ts); the default data has the mockup's lists and changes.

import { job, type MockJob } from "./fixtures.ts";
import { holdsScene } from "./holds.ts";
import { kindsScene } from "./kinds.ts";
import { skippedScene } from "./skipped.ts";
import { aheadScene } from "./ahead.ts";
import { lightScene } from "./light.ts";
import { looksScene } from "./looks.ts";
import { orderScene } from "./order.ts";
import { quietScene } from "./quiet.ts";
import { relayScene } from "./relay.ts";
import { remoteScene } from "./remote.ts";
import { endsScene } from "./ends.ts";
import { pauseScene, pausesScene } from "./pauses.ts";
import { quickScene } from "./quick.ts";
import { startsScene } from "./starts.ts";
import { whereScene } from "./placement.ts";
import { upgradeScene, upgradedScene } from "./upgrade.ts";
import { RESTING_MACHINES, restingScene } from "./resting.ts";
import { testsScene } from "./tests.ts";

const now = () => Date.now() / 1000;
type More = Record<string, unknown>;

const run = (id: string, worker: string, age: number, cpu: number, more: More = {}) =>
  job(id, { state: "running", worker, started_at: now() - age, elapsed_s: age, usual_s: 240, section: "running",
            doing: { stage: "command", cpu_pct: cpu }, ...more });
const ci = (worker: string): More => ({ kind: "runner", project: "example-org__example-api", job: "CI (backend tests)",
  client: "github", client_os: null, pinned_worker: worker, can_run_on: undefined,
  run_url: "https://github.com/example-org/example-api/actions/runs/2" });
const only = (id: string, worker: string, more: More = {}) =>
  job(id, { section: "queued", can_run_on: [worker], needs: [], ...more });

const LONG = { project: "example-storefront-checkout", job: "check-and-integration", branch: "feature/checkout-address-validation-rework" };

function split() {
  const running = [
    run("A41F9C", "build-1", 134, 320, { branch: "feature/login", boost: true }),
    run("E93B21", "build-1", 62, 180, { project: "example-api", job: "test", branch: "fix/timeouts", client_os: "Linux" }),
    run("C07E55", "build-2", 41, 110, { ...ci("build-2"), doing: { step: "Build site", cpu_pct: 110 }, usual_s: 90 }),
  ];
  const queued = [
    only("W00001", "build-1", { branch: "feature/login", waiting_for: "Waits for the job running on this branch" }),
    only("W00002", "build-2", { project: "example-worker", branch: "chore/deps" }),
    only("W00003", "build-2", { ...LONG, paused: true, client_os: "Linux",
                                waiting_for: "The project example-storefront-checkout is paused. Resume it with `mulebox project resume example-storefront-checkout`" }),
    only("W00004", "build-2", ci("build-2")),
    ...["docs-site", "example-app", "example-api", "web-shop", "example-worker"].map((project, index) =>
      only(`W0001${index}`, "build-2", { project, branch: index % 2 ? "main" : `fix/issue-${40 + index}` })),
  ];
  return { running, queued, machines: { "build-1": { slots: 2, state: "busy" }, "build-2": { slots: 1, state: "busy" } } };
}

function wide() {
  const running = [
    run("A41F9C", "build-1", 134, 320, { branch: "feature/login", boost: true }),
    run("E93B21", "build-1", 362, 0, { project: "example-api", job: "test", branch: "fix/timeouts", client_os: "Linux", paused: true,
                                       question: { reason: "no output and no CPU for 20 min", left_s: 540 } }),
    run("C07E55", "build-1", 41, 110, { ...ci("build-1"), doing: { step: "Build site", cpu_pct: 110 }, usual_s: 90 }),
    run("B0E6F5", "build-1", 12, 640, { ...LONG }),
    run("D2A771", "build-2", 75, 210, { project: "docs-site", job: "build", branch: "draft/pricing" }),
    run("F5C310", "build-2", 20, 90, { project: "example-worker", branch: "chore/deps", client_os: "Linux" }),
  ];
  const queued = [
    only("W00001", "build-1", { ...LONG, paused: true, waiting_for: "Waits for the job running on this branch" }),
    job("W00002", { section: "queued", can_run_on: ["build-1", "build-2"], needs: [], project: "web-shop" }),
    only("W00003", "build-2", ci("build-2")),
    only("W00004", "build-1", ci("build-1")),
    job("W00005", { section: "queued", can_run_on: ["build-1", "build-2"], needs: [], project: "example-api", job: "lint", branch: "feature/rate-limit" }),
    job("W00006", { section: "queued", can_run_on: [], needs: ["gpu"], job: "e2e", waiting_for: "Needs gpu, which no machine offers" }),
  ];
  return { running, queued, machines: { "build-1": { slots: 4, state: "busy" }, "build-2": { slots: 2, state: "busy" } } };
}

const MB = 1000 ** 2;
function downloads() {
  const step = { step: "Run actions/setup-node@v4", cpu_pct: 0 };
  const cache = { what: "cache", name: "npm cache", done_bytes: 12 * MB, total_bytes: 41 * MB, rate_bytes_s: 0.5 * MB,
                  as_of_s: 30, net_bytes_s: 0.6 * MB, net_scope: "job", waiting_on_network: true, quiet_s: 0, stalled: false };
  const pnpm = { what: "package", name: "next@16.4.3", done_bytes: 18 * MB, total_bytes: null, rate_bytes_s: 0.4 * MB,
                 as_of_s: 1, net_bytes_s: 3.1 * MB, net_scope: "machine", waiting_on_network: true, quiet_s: 0, stalled: false };
  const still = { rate_bytes_s: 0, net_bytes_s: 0, quiet_s: 75, stalled: true };
  const running = [
    run("A41F9C", "build-1", 72, 30, { branch: "feat/checkout-form", doing: { stage: "install", cpu_pct: 30, download: pnpm } }),
    run("C07E55", "build-1", 48, 0, { ...ci("build-1"), usual_s: 180, paused: true, boost: true, doing: { ...step, download: cache } }),
    run("E93B21", "build-1", 117, 0, { branch: "feat/checkout-form", doing: { stage: "install", cpu_pct: 0, download: { ...pnpm, ...still } } }),
    run("B0E6F5", "build-1", 93, 0, { ...ci("build-1"), usual_s: 180, doing: { ...step, download: { ...cache, ...still } } }),
    run("D2A771", "build-2", 20, 5, { ...LONG, doing: { stage: "toolchain", cpu_pct: 5, download: {
      what: "tool", name: "chromium-headless-shell-linux-x64-with-a-long-file-name.tar.gz", done_bytes: null, total_bytes: null,
      rate_bytes_s: null, net_bytes_s: 3.1 * MB, net_scope: "machine", quiet_s: null, stalled: null } } }),
    run("F5C310", "build-2", 20, 90, { project: "example-worker", branch: "chore/deps", client_os: "Linux", doing: {
      stage: "install", cpu_pct: 90, download: { what: "package", name: "torch-2.5.1-cp312-cp312-manylinux1_x86_64.whl",
      done_bytes: null, total_bytes: 906.4 * MB, rate_bytes_s: null, net_bytes_s: 3.1 * MB, net_scope: "machine",
      quiet_s: null, stalled: null } } }),
  ];
  return { running, queued: [] as MockJob[], machines: { "build-1": { slots: 4, state: "busy" }, "build-2": { slots: 2, state: "busy" } } };
}

function notices() {
  const running = [
    run("A41F9C", "build-1", 134, 320, { branch: "feature/login", boost: true }),
    run("E93B21", "build-1", 62, 180, { project: "example-api", job: "test", branch: "fix/timeouts", client_os: "Linux" }),
  ];
  const queued = [only("W00001", "build-1", { project: "example-worker", branch: "chore/deps" }),
                  only("W00002", "build-1", { waiting_for: "The project example-app is paused. Resume it with `mulebox project resume example-app`" })];
  const rests = { ...RESTING_MACHINES["build-1"], more: { ...RESTING_MACHINES["build-1"].more, disk_free: 120e9,
    health: { ...RESTING_MACHINES["build-1"].more.health, problems: [{ check: "docker", since: now() - 9 * 60,
      message: "3 jobs in a row could not be set up: Docker did not answer",
      fix: "start Docker: `sudo systemctl start docker` on build-2, then check" }] } } };
  return { running, queued, pauses: pauseScene().pauses, machines: { "build-1": { slots: 2, state: "busy" }, "build-2": rests } };
}

// What each node's settings start as (dev/settings.ts fills in the rest).
export const SETTINGS_SCENE: Record<string, More> = {
  "build-2": { disk: { max_size: "5GB", auto_clean: false }, pending: { slots: 3, priority: "fallback" }, error: "node.toml is a symlink, which is never written through" },
  "build-3": { old: true },
  "build-4": { dev: true, pre126: true },
};

export function makeScene(name: string | undefined) {
  const made = name === "split" || name === "settings" ? split() : name === "wide" ? wide() : name === "where" ? whereScene()
    : name === "downloads" ? downloads() : name === "order" ? orderScene() : name === "quick" ? quickScene() : name === "light" ? lightScene() : name === "ahead" ? aheadScene() : name === "looks" ? looksScene() : name === "starts" ? startsScene()
    : name === "quiet" ? quietScene() : name === "relay" ? relayScene() : name === "ends" ? endsScene() : name === "kinds" ? kindsScene() : name === "skipped" ? skippedScene()
    : name === "tests" ? testsScene() : name === "resting" ? restingScene() : name === "holds" ? holdsScene()
    : name === "pauses" ? pausesScene() : name === "pause" ? pauseScene()
    : name === "upgrade" ? upgradeScene() : name === "upgraded" ? upgradedScene() : name === "notices" ? notices() : name?.startsWith("remote") ? remoteScene() : null;
  if (!made) return null;
  made.queued.forEach((row: MockJob, index) => { row.position = index + 1; row.elapsed_s ??= 25 * (index + 1); });
  const recent: MockJob[] = "recent" in made ? (made.recent as MockJob[]) : [];
  const pauses = "pauses" in made ? made.pauses : undefined;
  return { queue: { running: made.running as MockJob[], queued: made.queued as MockJob[], recent, ...(pauses ? { pauses } : {}) },
           machines: made.machines };
}
