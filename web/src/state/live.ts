// The page's live data: one event stream (`/api/events`) into small stores. Views read the
// stores; nothing else asks for the queue, the machines or the host's samples.

import { actionToken, getJson } from "../lib/api";
import { away, keyed } from "../lib/away";
import { carry, takeCarried } from "../lib/carry";
import { followedJobs, follow } from "./followed";
import { heardLogo } from "./logo";
import { routeStore } from "./route";
import { liveStream, type Stream } from "../lib/live";
import { isNewer, otherBuild, reloadWhenFree } from "../lib/upgraded";
import { createStore, useStore } from "../lib/store";
import { heardHello, heardTold, isTold, streamLost } from "../lib/watched";
import type { MachinesPanel, QueueSnapshot, Sample } from "../lib/types";

export const MAX_SAMPLES = 150;  // the server keeps 5 minutes of samples
export const WINDOW_S = 300;

export interface QueueState {
  snapshot: QueueSnapshot | null;
  at: number;  // performance.now() when it came, so times tick from it
}
// `heard`: wall time in ms the page last heard from the coordinator, kept while not connected.
// `gone`: not even the server that made this page answers.
export type Conn = { state: "connecting" | "live" | "lost"; text: string; heard?: number; gone?: boolean };
// `standing`: why the node may have nothing to say, `updating` or `off` (dashboard/standing.py). On a dev
// machine's own page `problem` and its code say why the node does not answer, `relay` whether the VPS says
// that the relay runs, `vps` whether this machine was told which VPS that is.
export type Health = { version?: string; sign_in?: boolean; ok?: boolean; at?: number; standing?: string | null;
                       problem?: string | null; problem_code?: string | null; relay?: string | null; vps?: boolean | null };

export const queueStore = createStore<QueueState>({ snapshot: null, at: 0 });
export const machinesStore = createStore<MachinesPanel | null>(null);
export const samplesStore = createStore<Sample[]>([]);
export const connStore = createStore<Conn>({ state: "connecting", text: "Connecting" });
// `at`: wall seconds this browser read it.
export const healthStore = createStore<Health>({});
// Whole seconds since the page opened; the one clock every ticking time reads.
export const tickStore = createStore(0);

const parse = <T,>(event: MessageEvent<string>) => JSON.parse(event.data) as T;

// The machines panel, and with it the route the header's mark shows (M27.10): null while away
// mode is off, or from a node that reports none.
function takePanel(panel: MachinesPanel) {
  machinesStore.set(panel);
  routeStore.set(panel.route ?? null);
  heardLogo(panel.logo);
}

// Why the stream is not there. `closed`: the browser gave up on it. Else it retries by itself, and this is
// asked only by a page with nothing to show, or a dev machine's own, whose server may have ended for good.
async function whyLost(closed: boolean) {
  if (!closed && !away() && queueStore.get().snapshot) return;
  const asked = Date.now() / 1000;
  const reply = await fetch(keyed("/healthz")).catch(() => null);
  if (connStore.get().state === "live") return;  // back meanwhile
  if (reply?.status === 401) return window.location.assign("/login");
  if (reply?.ok && (away() || !queueStore.get().snapshot)) {  // it answers and what it shows does not come
    healthStore.set({ ...(await reply.json() as Health), at: asked });
  }
  // With nothing to show a screen says why, and that the page goes on trying (features/screens/).
  const text = closed && !away() && queueStore.get().snapshot ? "Closed; reload the page" : connStore.get().text;
  connStore.set({ ...connStore.get(), state: "lost", text, gone: reply === null });
}

// The version the page loaded with, from its first `/healthz`; a later one that differs means
// the dashboard was upgraded under it (lib/upgraded.ts). Read when the stream opens, when the page
// comes back into view, and every minute: a tab the browser put to sleep in the background runs no
// code while the dashboard restarts, and missed the reopening that would have told it (seen in
// Edge, 1.32.2). Not every minute while the stream is open: a server that restarts ends it.
const HEALTH_EVERY_MS = 60_000;
let loaded: string | undefined;
let waiting: (() => void) | undefined;
let heard = 0;  // wall ms of the last event
let stream: Stream | undefined;

// Before a reload for a new version or build: the queue last heard and the place on the page go
// with it (lib/carry.ts), so the new page starts where this one was.
function reloadKeepingView() {
  const { snapshot, at } = queueStore.get();
  if (snapshot) {
    carry({ snapshot, age_ms: performance.now() - at, heard: heard || Date.now(), scroll: window.scrollY,
            saved: Date.now(), followed: followedJobs() });
  }
  window.location.reload();
}

// A build check is due after a reopening that followed a loss, and stays due until it is done:
// a `/healthz` or `/` that fails is tried again RETRY_MS later and at every later read.
const RETRY_MS = 5000;
let buildDue = false;
// Each reopening after a loss starts a new build check (`buildRound`): an answer to an older one,
// such as a `/` from the build before a second reconnect, neither ends nor decides the newer one.
let buildRound = 0;
// A page just reloaded with a carried view runs the newest build already: its first check is
// skipped, so it never reloads twice in a row, and the ones after it are made as usual.
let reloaded = false;
let retry: ReturnType<typeof setTimeout> | undefined;

// Health answers are kept in the order asked: a late answer to an earlier question (one from
// before the upgrade ended) never replaces a later one already shown.
let healthAsked = 0, healthKept = 0;
async function readHealth() {
  const asked = Date.now() / 1000;  // when asked: an answer to an earlier question never counts as later
  const order = ++healthAsked, round = buildRound;
  const health = await getJson<Health>("/healthz").catch(() => null);
  if (!health) return retryBuildCheck();
  if (order > healthKept) {
    healthKept = order;
    healthStore.set({ ...health, at: asked });
  }
  loaded ??= health.version;
  if (waiting) return;
  if (isNewer(loaded, health.version)) {
    waiting = reloadWhenFree(reloadKeepingView);
    return;
  }
  if (!buildDue || round !== buildRound) return;
  if (reloaded) {
    reloaded = false; buildDue = false;
    return;
  }
  const html = await pageHtml();
  if (round !== buildRound) return;  // a newer reopening checks for itself
  if (html === null) return retryBuildCheck();
  buildDue = false;
  if (otherBuild(html) && !waiting) waiting = reloadWhenFree(reloadKeepingView);
}
function retryBuildCheck() {
  if (!buildDue || retry) return;
  retry = setTimeout(() => { retry = undefined; void readHealth(); }, RETRY_MS);
}
// The page `/` serves now, or null: a redirect (a sign-in page) is not the page.
const pageHtml = () => fetch("/", { cache: "no-store", redirect: "manual" })
  .then((reply) => (reply.ok && !reply.redirected ? reply.text() : null)).catch(() => null);

// Read `/healthz` now, as when an upgrade's row has ended and the page checks what its node runs.
export const checkHealth = () => readHealth();
// Read the machine list over HTTP, as while an upgrade's ending is checked: a heartbeat moves
// `last_seen` but sends no event (dashboard/machines.py, fingerprint), so a node that answered as
// before would otherwise never be read again. Kept only if no event came meanwhile.
let machinesHeard = 0;
export async function checkMachines() {
  const before = machinesHeard;
  const panel = await getJson<MachinesPanel>("/api/machines").catch(() => null);
  if (Array.isArray(panel?.machines) && machinesHeard === before) takePanel(panel);
}
// Open the stream again now, rather than at the browser's next retry.
export const reconnectNow = () => stream?.reconnect();

// A view carried across the reload: its queue shown, its age kept, until a fresh one comes.
// Without one (a first load, or a reload by a page from before 1.102, which carries nothing), the
// queue and the machines are asked over HTTP at once, rather than waiting for the stream's first
// events; whichever comes first is shown. The stream's wins, unless its snapshot is older than the
// one HTTP gave (a first event delayed past the answer): the queue never moves backward.
function restoreCarried(): boolean {
  const view = takeCarried();
  if (!view) return false;
  reloaded = true;
  follow(view.followed ?? []);
  queueStore.set({ snapshot: view.snapshot, at: performance.now() - view.age_ms - (Date.now() - view.saved) });
  connStore.set({ state: "connecting", text: "Reconnecting", heard: view.heard });
  heard = view.heard;
  requestAnimationFrame(() => requestAnimationFrame(() => window.scrollTo(0, view.scroll)));
  return true;
}
function askFirst() {
  const asked = performance.now();
  void getJson<QueueSnapshot>("/api/queue").then((snapshot) => {
    if (Array.isArray(snapshot?.running) && !queueStore.get().snapshot) {
      queueStore.set({ snapshot, at: asked });
      httpNow = snapshot.now;
    }
  }).catch(() => undefined);
  void getJson<MachinesPanel>("/api/machines").then((panel) => {
    if (Array.isArray(panel?.machines) && !machinesStore.get()) takePanel(panel);
  }).catch(() => undefined);
}

// Every event counts as hearing from the coordinator, the server's beats too.
// The server time of the snapshot HTTP gave, until the stream's first newer one; 0 when none.
let httpNow = 0;
function streamQueue(snapshot: QueueSnapshot) {
  if (httpNow && typeof snapshot.now === "number" && snapshot.now < httpNow) return;
  httpNow = 0;
  queueStore.set({ snapshot, at: performance.now() });
}

// A dev machine's own server holds the first stream open while it tries the node, so that the facts come the
// moment there are any. Whether that failed already is asked of it meanwhile, until there is an answer.
const EARLY_MS = 2000;
function whyNotYet(): () => void {
  let timer = setTimeout(ask, EARLY_MS);
  async function ask() {
    const waits = () => connStore.get().state === "connecting" && !queueStore.get().snapshot;
    if (!away() || !waits()) return;
    const asked = Date.now() / 1000, health = await getJson<Health>("/healthz").catch(() => null);
    if (!waits()) return;
    if (!health?.problem) { timer = setTimeout(ask, EARLY_MS); return; }
    healthStore.set({ ...health, at: asked });
    connStore.set({ ...connStore.get(), state: "lost", text: "Reconnecting", gone: false });
  }
  return () => clearTimeout(timer);
}

const hearing = (handle: (event: MessageEvent<string>) => void) => (event: MessageEvent<string>) => {
  heard = Date.now();
  handle(event);
};

export function startLive(): () => void {
  if (!restoreCarried()) askFirst();
  const stop = stream = liveStream(() => "/api/events", Object.fromEntries(Object.entries({
    hello: (event: MessageEvent<string>) => heardHello(parse<{ key: string }>(event)),
    told: (event: MessageEvent<string>) => heardTold(parse<Parameters<typeof heardTold>[0]>(event)),
    queue: (event: MessageEvent<string>) => streamQueue(parse<QueueSnapshot>(event)),
    machines: (event: MessageEvent<string>) => { machinesHeard += 1; takePanel(parse<MachinesPanel>(event)); },
    metrics: (event: MessageEvent<string>) => samplesStore.set((samples) => [...samples, parse<Sample>(event)].slice(-MAX_SAMPLES)),
    metrics_history: (event: MessageEvent<string>) => samplesStore.set(parse<{ history: Sample[] }>(event).history.slice(-MAX_SAMPLES)),
    beat: () => undefined,
  }).map(([name, handle]) => [name, hearing(handle)])), {
    opened: () => {
      if (connStore.get().state !== "live" && connStore.get().heard) {
        buildDue = true; buildRound += 1;
      }  // reopened after a loss
      heard = Date.now();
      connStore.set({ state: "live", text: "Live" });
      void readHealth();
    },
    lost: (closed) => {
      streamLost();
      // The time last heard stays the one from before the loss, however often it is retried.
      connStore.set({ ...connStore.get(), state: "lost", text: "Reconnecting", heard: connStore.get().heard ?? (heard || Date.now()) });
      // The browser retries a dropped connection by itself, but gives up on a refused one.
      void whyLost(closed);
    },
  });
  const notYet = whyNotYet();
  const clock = setInterval(() => { if (!document.hidden) tickStore.set((n) => n + 1); }, 1000);
  const health = setInterval(() => { if (!isTold() || buildDue) void readHealth(); }, HEALTH_EVERY_MS);
  const seen = () => { if (!document.hidden) void readHealth(); };
  document.addEventListener("visibilitychange", seen);
  window.addEventListener("pageshow", seen);  // back from the browser's page cache
  void actionToken();
  return () => {
    stop(); notYet(); clearInterval(clock); clearInterval(health); clearTimeout(retry); waiting?.();
    document.removeEventListener("visibilitychange", seen);
    window.removeEventListener("pageshow", seen);
  };
}

export const useQueue = () => useStore(queueStore, (state) => state.snapshot);
export const useMachines = () => useStore(machinesStore);

// Seconds since the queue snapshot came, moving once a second: what a ticking time adds.
export function useAge(): number {
  useStore(tickStore);
  const at = useStore(queueStore, (state) => state.at);
  return at ? (performance.now() - at) / 1000 : 0;
}

// The node's time now, from the last snapshot's and the seconds since it came, ticking each
// second: a dev machine's clock that runs ahead or behind never moves a node's time (M33.9, M16.13).
export function useNodeNow(): number {
  const age = useAge();
  const sent = useStore(queueStore, (state) => state.snapshot?.now);
  return typeof sent === "number" ? sent + age : Date.now() / 1000;
}

export async function signOut() {
  await fetch("/logout", { method: "POST" }).catch(() => undefined);
  window.location.assign("/login");
}

// Wall seconds the page last heard from the coordinator, while it is not connected; null while live
// or before it ever heard anything.
export const useHeard = () =>
  useStore(connStore, (conn) => (conn.state === "live" || !conn.heard ? null : conn.heard / 1000));
