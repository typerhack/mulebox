// A job's end, seen on its card (M33.15): which running cards just ended, between two queue
// snapshots, how each ended, how long its card holds and which tab gets its mark. Pure; the page's
// list of held cards is state/ended.ts, the card is features/jobs/EndedCard.tsx.
//
// The hold lives in the page only, never in the node's queue: a job that ended is in `recent` at
// once, and the card shown for a few seconds is what this page last heard of it while it ran.

import { FAILED, stateOf } from "./format";
import type { Job, QueueSnapshot } from "./types";

// The three ends the card draws its mark for; any other end (timed out, interrupted, a related
// run's) swaps to its own icon with no drawing, and holds as long as the nearest of the three.
export type Drawn = "passed" | "failed" | "cancelled";
export type ResultTab = "failed" | "passed" | "recent";

export interface Ended {
  id: string;
  worker: string;
  index: number;      // its place among its lane's cards, held ones included (shownIndex)
  job: Job;           // the card as last heard while running, with the end's own facts on it
  state: string;      // the end as the Status icon names it
  drawn: Drawn | null;
  hold_ms: number;
}

// How long a card holds once its mark is drawn: a failure has a line to read, a cancel was asked.
export const HOLD_MS: Record<Drawn, number> = { passed: 5000, failed: 8000, cancelled: 4000 };
// A card the pointer or the focus has just left holds at least this much longer.
export const AFTER_MS = 1500;
// An end older than this when first heard is not shown (a carried view, a reconnect after long).
const FRESH_S = 60;

const DRAWN = new Set<string>(["passed", "failed", "cancelled"]);
export const drawnOf = (state: string): Drawn | null => (DRAWN.has(state) ? state as Drawn : null);
const nearest = (state: string): Drawn => (FAILED.has(state) || state === "related_failed" ? "failed"
  : state === "passed" || state === "related_passed" ? "passed" : "cancelled");
export const holdOf = (state: string) => HOLD_MS[drawnOf(state) ?? nearest(state)];

// The tab that lists it (JobsBox.tsx): a cancel is neither a pass nor a failure, so Recent.
export const tabOf = (state: string): ResultTab =>
  FAILED.has(state) ? "failed" : state === "passed" ? "passed" : "recent";

// What the held card keeps of the running one: its rows (Output stays, cores go to 0.0), not what
// only a running job has (a bar, a download, a question, a verdict on its quiet, its marks).
function heldJob(running: Job, done: Job): Job {
  const doing = running.doing ? { ...running.doing, cpu_pct: 0, progress: null, download: null } : running.doing;
  return { ...running, state: done.state, outcome: done.outcome, shown_state: done.shown_state, exit_code: done.exit_code,
           duration_s: done.duration_s ?? running.elapsed_s, finished_at: done.finished_at, section: "recent",
           doing, question: null, looks: null, paused: false, boost: false, smart: done.smart ?? running.smart };
}

// A card goes when an agent job or a GitHub run leaves `running` and shows up in `recent`. Holds,
// upgrades (their row has its own end, UpgradeEnd.tsx) and quick-place rows have no card to hold.
export function endedBetween(before: QueueSnapshot | null, after: QueueSnapshot): Ended[] {
  if (!before) return [];
  const still = new Set(after.running.map((job) => job.job_id));
  const recent = new Map(after.recent.map((job) => [job.job_id, job]));
  const order = new Map<string, number>();
  const found: Ended[] = [];
  for (const job of before.running) {
    if (job.place === "quick") continue;  // a row beside the cards, not a card
    const worker = job.worker ?? "?";
    const index = order.get(worker) ?? 0;  // among the lane's running cards; shownIndex adds the held
    order.set(worker, index + 1);
    if (job.kind !== "job" && job.kind !== "runner") continue;
    const done = recent.get(job.job_id);
    if (still.has(job.job_id) || !done) continue;
    if (typeof done.finished_at === "number" && typeof after.now === "number" && after.now - done.finished_at > FRESH_S) continue;
    const state = stateOf(done);
    found.push({ id: job.job_id, worker, index, job: heldJob(job, done), state, drawn: drawnOf(state), hold_ms: holdOf(state) });
  }
  return found;
}

// A lane's cards in order: the running ones, and each held one back at the place it ran in.
export function placeHeld<T, H extends Ended>(cards: T[], held: H[], make: (ended: H) => T): T[] {
  const all = [...cards];
  for (const ended of [...held].sort((a, b) => a.index - b.index)) {
    all.splice(Math.min(ended.index, all.length), 0, make(ended));
  }
  return all;
}

// Where a card that just ended stood among its lane's cards as shown, held ones included: the ids
// of the lane's running cards before the end, and the cards held there already.
export function shownIndex(running: string[], held: Ended[], id: string): number {
  return placeHeld(running, held, (one) => one.id).indexOf(id);
}

// A tab's marks (JobsBox.tsx, TabMark.tsx): one per job, and only while the tab still lists it.
export interface Mark { id: string; state: string }
export const listedOn = (tab: ResultTab, job: Job) => tab === "recent" || tabOf(stateOf(job)) === tab;
export function keptMarks(marks: Mark[], tab: ResultTab, snapshot: QueueSnapshot): Mark[] {
  const recent = new Map(snapshot.recent.map((job) => [job.job_id, job]));
  return marks.filter((mark) => {
    const job = recent.get(mark.id);
    return job !== undefined && listedOn(tab, job);
  });
}
