// What this page shows is told to it, not asked for again and again (M27.24; design.md, Pushed, not
// asked). The live stream begins with `hello`; from then on the page says which addresses it shows
// (`POST /api/watched`), and the server tells each one's answer on that stream as it changes. A view
// keeps its own way of reading: `load` runs, and its `getJson` of that address is given what was told.
//
// With no such stream (the page's server away from home, or none yet) `load` runs every `everyMs`,
// as before. A hidden page shows nothing, so it is told nothing and asks nothing; shown again, it is
// told at once.

import { WATCHED, handed, own, post, type Told } from "./api";

// `opening`: the view's first read, which never waits for a field in use or a read on its way.
type Load = (opening: boolean) => unknown;
interface Watch { paths: () => string[]; load: Load; opening: boolean; owed: boolean; since: number }
interface Grown { path: string; more: { history: { t: number }[] }; from: number }

const watches = new Set<Watch>();
const known = new Map<string, Told>();  // the last told of each address that is watched
const stale = new Set<string>();        // to be told again, changed or not
const OWED_MS = 1000;   // a view that was busy when told is tried again
const SILENT_MS = 5000; // told nothing this long after it began: it asks
let key: string | null = null, turn = 0, sent = "", due = false;
let failed = false, failedAt = 0;
let clock: ReturnType<typeof setInterval> | undefined;

const wanted = () => (document.hidden ? [] : [...new Set([...watches].flatMap((watch) => watch.paths()))]);

// Tells the server what the page shows, once for all that changed in this turn of the page.
function show() {
  if (due) return;
  due = true;
  queueMicrotask(() => {
    due = false;
    const paths = wanted(), said = JSON.stringify([key, paths]);
    for (const path of known.keys()) if (!paths.includes(path)) known.delete(path);
    if (!key || (said === sent && !stale.size)) return;
    const again = paths.filter((path) => stale.has(path) || !known.has(path));
    stale.clear();
    sent = said;
    turn += 1;
    void post(WATCHED, { key, turn, paths, again }).catch(() => { if (sent === said) sent = ""; });
  });
}

// The page has an answer of its own (or none, as its read failed), or changed something: what the server
// last told it is no longer what it shows.
own.read = (url, answered) => {
  if (!answered) failed = true;
  else if (key && wanted().includes(url)) { stale.add(url); show(); }
};
own.changed = () => { if (key) { for (const path of wanted()) stale.add(path); show(); } };

function run(watch: Watch) {
  const opening = watch.opening;
  watch.opening = false;
  watch.load(opening);
}

// `load` with what was told of its addresses at hand, once all of them were told.
function give(watch: Watch): void {
  const told = watch.paths().flatMap((path) => known.get(path) ?? []);
  if (!told.length || told.length < watch.paths().length) return;
  handed.clear();
  for (const one of told) handed.set(one.path, one);
  run(watch);
  watch.owed = handed.size === told.length;  // it was busy, and read nothing
  if (!watch.owed) watch.since = Infinity;
  handed.clear();
}

function took(said: Told | Grown) {
  if (!("more" in said)) known.set(said.path, said);
  else {
    const had = known.get(said.path)?.body as Grown["more"] | undefined;
    if (!had) { stale.add(said.path); show(); return; }
    const kept = had.history.filter((one) => one.t >= said.from);
    known.set(said.path, { path: said.path, body: { ...said.more, history: [...kept, ...said.more.history] } });
  }
  for (const watch of [...watches]) if (watch.paths().includes(said.path)) give(watch);
}

// The live stream's part (state/live.ts): its `hello` and `told` events, and its loss.
export const heardHello = (said: { key: string }) => {
  key = said.key; sent = ""; turn = 0;
  known.clear();
  stale.clear();
  show();
};
export const heardTold = took;
export const streamLost = () => { key = null; };
export const isTold = () => key !== null;

function look() {
  if (document.hidden || !key) return;
  if (failed && performance.now() - failedAt > SILENT_MS) {  // a read of the page's own failed: all again
    failed = false;
    failedAt = performance.now();
    own.changed();
  }
  show();  // an address may hold today's date, and a request that failed is sent again
  for (const watch of watches) {
    if (watch.owed) give(watch);
    else if (performance.now() - watch.since > SILENT_MS) { watch.since = Infinity; run(watch); }
  }
}

// Keeps `load` going while a view needs it, from now until the function it gives is called.
export function watched(paths: () => string[], load: Load, everyMs: number): () => void {
  const watch: Watch = { paths, load, opening: true, owed: false, since: performance.now() };
  if (!watches.size) { clock = setInterval(look, OWED_MS); document.addEventListener("visibilitychange", show); }
  watches.add(watch);
  const had = key && paths().every((path) => known.has(path));
  if (had) give(watch);
  else if (!key) { watch.since = Infinity; run(watch); }
  show();
  const ask = () => { if (!key && !document.hidden) run(watch); };
  const timer = setInterval(ask, everyMs);
  document.addEventListener("visibilitychange", ask);
  return () => {
    clearInterval(timer);
    document.removeEventListener("visibilitychange", ask);
    watches.delete(watch);
    if (!watches.size) { clearInterval(clock); document.removeEventListener("visibilitychange", show); }
    show();
  };
}
