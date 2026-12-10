// The notices panel's own state: whether it is open (a mark or a row anywhere on the page can
// open it), what the viewer hid in this browser, the node whose low disk is under review, and
// what just happened: toasts, and the session's own "Done lately" lines for what no API keeps
// (a boost that moved, an idle project kept or cleaned).

import { current, nextDay, rankOf, type HiddenMap, type Level } from "../lib/notices";
import { createStore } from "../lib/store";

export const openStore = createStore(false);
// The mark in the header: what a window opened from the panel gives the focus back to.
export const markRef: { current: HTMLButtonElement | null } = { current: null };
export function openNotices(event?: { preventDefault(): void }) {
  event?.preventDefault();
  openStore.set(true);
}

const HIDDEN = "mulebox.notices.hidden";
// What this browser keeps; null when it keeps nothing (private mode), and the page's own list holds.
function stored(): HiddenMap | null {
  try { return current(JSON.parse(localStorage.getItem(HIDDEN) ?? "{}") as HiddenMap, Date.now() / 1000); } catch { return null; }
}
export const hiddenStore = createStore<HiddenMap>(stored() ?? {});
function keep(next: HiddenMap) {
  hiddenStore.set(next);
  try { localStorage.setItem(HIDDEN, JSON.stringify(next)); } catch { /* private mode: until the page closes */ }
}
// Added to what the browser holds now, not to what this page read when it opened: another tab
// may have hidden something since, and neither overwrites the other.
export function hide(id: string, level: Level, now = Date.now() / 1000) {
  keep({ ...current(stored() ?? hiddenStore.get(), now), [id]: { until: nextDay(now), rank: rankOf(level) } });
}
export const showHidden = () => keep({});
// Another tab hid a notice, or showed them all: this one follows.
export function followHidden(): () => void {
  const follow = (event: StorageEvent) => { if (event.key === HIDDEN || event.key === null) hiddenStore.set(stored() ?? {}); };
  window.addEventListener("storage", follow);
  return () => window.removeEventListener("storage", follow);
}

// The node whose low disk the owner reviews (features/storage/ReviewWindow.tsx).
export const lowReviewStore = createStore<string | null>(null);

// What just happened. `undo` resolves with what went wrong in words, or nothing.
export interface Said {
  id: string;
  key?: string;          // what it is about, so it can be taken back from elsewhere (an answer undone)
  head: string;
  rest?: string;
  link?: { href: string; text: string };
  undo?: () => Promise<string | null>;
  at: number;
}
export const toastStore = createStore<Said[]>([]);
export const doneStore = createStore<Said[]>([]);

const KEPT = 20;
let serial = 0;
// Says it in a toast; with `keep`, also under "Done lately" until Got it or the page closes.
export function say(what: Omit<Said, "id" | "at">, { keep: kept = false } = {}): string {
  const said: Said = { ...what, id: `said-${serial += 1}`, at: Date.now() / 1000 };
  toastStore.set((had) => [...had, said].slice(-3));
  if (kept) doneStore.set((had) => [said, ...had].slice(0, KEPT));
  return said.id;
}
export const dropToast = (id: string) => toastStore.set((had) => had.filter((said) => said.id !== id));
export const dropDone = (id: string) => doneStore.set((had) => had.filter((said) => said.id !== id));
export function dropSaid(id: string) { dropToast(id); dropDone(id); }
export const dropKeyed = (key: string) => toastStore.set((had) => had.filter((said) => said.key !== key));
