// The page's list of cards whose job just ended (M33.15; lib/ended.ts): each is shown in its lane
// for its hold, then leaves, one after another when several are due together. And the marks on
// the result tabs, kept until that tab is opened. Page memory only: a reload starts with none.
// What a held card has shown and how long it has held are kept here too, by job id, so a card
// drawn again (its lane changed layout) goes on where it was.

import { endedBetween, keptMarks, shownIndex, tabOf, type Ended, type Mark, type ResultTab } from "../lib/ended";
import { createStore } from "../lib/store";
import type { QueueSnapshot } from "../lib/types";
import { queueStore } from "./live";

export interface HeldCard extends Ended { leaving: boolean }
export type TabMarks = Record<ResultTab, Mark[]>;

export const heldStore = createStore<HeldCard[]>([]);
export const marksStore = createStore<TabMarks>({ failed: [], passed: [], recent: [] });

// `--dur-base` as the page has it now: 0 with reduced motion (tokens.css); its own 180 ms where no
// stylesheet is loaded (tests).
export function durBase(): number {
  const token = typeof document === "undefined" ? ""
    : getComputedStyle(document.documentElement).getPropertyValue("--dur-base").trim();
  if (token) return parseFloat(token) * (token.endsWith("ms") ? 1 : 1000) || 0;
  return window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ? 0 : 180;
}
// The ring closes in two of `--dur-base`; a card gives its place back in as long (design-system.md, Motion).
export const closeMs = () => durBase() * 2;
export const leaveMs = () => durBase() * 2;

// A held card's clock and reveal, by job id: when it was first shown and the hold it has left
// (null until its clock first runs). And what its card says while it is on the page: whether a
// hand is on it now, how to wait a moment more, and where the focus goes if it must leave.
export interface Clock { id: string; shown: number; left: number | null }
export interface Guard { busy(): boolean; wait(): void; release(): void }
const clocks = new Map<string, Clock>();
const guards = new Map<string, Guard>();
export const clockOf = (id: string): Clock => {
  let clock = clocks.get(id);
  if (!clock) { clock = { id, shown: Date.now(), left: null }; clocks.set(id, clock); }
  return clock;
};
export function guard(id: string, given: Guard): () => void {
  guards.set(id, given);
  return () => { if (guards.get(id) === given) guards.delete(id); };
}

let nextLeave = 0;
const timers = new Set<ReturnType<typeof setTimeout>>();
const later = (run: () => void, ms: number) => {
  if (ms <= 0) return run();
  const timer = setTimeout(() => { timers.delete(timer); run(); }, ms);
  timers.add(timer);
};

// Taken off the list; the held cards after it in its lane move up one place.
function drop(ids: Set<string>) {
  heldStore.set((cards) => {
    let kept = cards;
    for (const gone of cards.filter((card) => ids.has(card.id))) {
      kept = kept.filter((card) => card.id !== gone.id)
        .map((card) => (card.worker === gone.worker && card.index > gone.index ? { ...card, index: card.index - 1 } : card));
    }
    return kept;
  });
  ids.forEach((id) => { clocks.delete(id); guards.delete(id); });
}

// A held card's clock ran out: it leaves when the one before it has gone. At that moment it is
// asked again: with a hand on it, or the page hidden, it waits and asks for its turn again later.
// Once fading it goes; a focus inside is given to the next card or the lane, never the page.
export function leave(id: string) {
  const now = Date.now(), at = Math.max(now, nextLeave), ms = leaveMs();
  nextLeave = at + ms;
  later(() => {
    const card = guards.get(id);
    if (card?.busy()) { card.wait(); return; }
    heldStore.set((cards) => cards.map((one) => (one.id === id ? { ...one, leaving: true } : one)));
    later(() => { guards.get(id)?.release(); drop(new Set([id])); }, ms);
  }, at - now);
}

// The tab opened: its marks go.
export const seenTab = (tab: string) => {
  if (tab in marksStore.get()) marksStore.set((marks) => ({ ...marks, [tab]: [] }));
};

function mark(marks: TabMarks, ended: Ended[], open: string, after: QueueSnapshot): TabMarks {
  const next = { ...marks };
  for (const one of ended) {
    const tab = tabOf(one.state);
    if (tab !== open) next[tab] = [...next[tab].filter((m) => m.id !== one.id), { id: one.id, state: one.state }];
  }
  let changed = ended.length > 0;
  for (const tab of Object.keys(next) as ResultTab[]) {
    next[tab] = keptMarks(next[tab], tab, after);
    changed ||= next[tab].length !== marks[tab].length;
  }
  return changed ? next : marks;
}

// Follows the queue while the Jobs box is on the page (JobsBox.tsx). `openTab` names the tab shown,
// whose own results need no mark. A card that was not on the page when its job ended is not replayed.
export function watchEnded(openTab: () => string): () => void {
  let before: QueueSnapshot | null = queueStore.get().snapshot;
  const stop = queueStore.subscribe(() => {
    const after = queueStore.get().snapshot;
    if (!after || after === before) return;
    const ended = endedBetween(before, after);
    // A job that is in the line again (a rerun under the same id) is no longer held.
    const live = new Set([...after.running, ...after.queued].map((job) => job.job_id));
    const back = heldStore.get().filter((card) => live.has(card.id));
    if (back.length) drop(new Set(back.map((card) => card.id)));
    // Only the Queue tab shows the lanes; on another tab the end is told by the marks alone. Nor
    // is an end held while the page is hidden: no one saw it end, and a return would find every
    // end of the while waiting in line to leave.
    if (ended.length && openTab() === "queue" && !document.hidden) {
      const held = heldStore.get();
      const placed = ended.map((one) => {
        const running = (before?.running ?? []).filter((job) => (job.worker ?? "?") === one.worker && job.place !== "quick")
          .map((job) => job.job_id);
        return { ...one, index: shownIndex(running, held.filter((card) => card.worker === one.worker), one.id), leaving: false };
      });
      ended.forEach((one) => clocks.delete(one.id));
      heldStore.set((cards) => [...cards.filter((card) => !ended.some((one) => one.id === card.id)), ...placed]);
    }
    before = after;
    marksStore.set((marks) => mark(marks, ended, openTab(), after));
  });
  return () => {
    stop();
    timers.forEach(clearTimeout); timers.clear(); nextLeave = 0;
    clocks.clear(); guards.clear();
    heldStore.set([]);
  };
}
