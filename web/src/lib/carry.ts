// What a page carries across its own reload after an upgrade (M32.5): the last queue it heard,
// how old that queue was, when it last heard anything, how far it was scrolled, and the ended
// upgrade it follows. The new page shows that queue until the coordinator sends a fresh one, so the
// Jobs box never starts empty, and keeps its place. Kept in the tab's sessionStorage, read once and removed; a carried view older
// than CARRY_MS (a reload that never came, a tab restored days later) is dropped.

import type { Job, QueueSnapshot } from "./types";

const KEY = "mulebox-carried-view";
export const CARRY_MS = 120_000;

export interface Carried {
  snapshot: QueueSnapshot;
  age_ms: number;   // how old the snapshot was when carried
  heard: number;    // wall time in ms the page last heard from the coordinator
  scroll: number;
  saved: number;    // wall time in ms it was carried
  followed?: Job[]; // the ended upgrade the page followed, which the queue may no longer send
}

// Every touch of the storage is guarded: a browser that refuses it (privacy settings, a sandboxed
// frame) throws on reading `sessionStorage` itself, and the page must go on live without it.
export function carry(view: Carried, store?: Storage): void {
  try {
    (store ?? sessionStorage).setItem(KEY, JSON.stringify(view));
  } catch {
    // Full or refused storage: the new page starts as a fresh one does.
  }
}

export function takeCarried(store?: Storage, now: number = Date.now()): Carried | null {
  let text: string | null;
  try {
    const kept = store ?? sessionStorage;
    text = kept.getItem(KEY);
    kept.removeItem(KEY);
  } catch {
    return null;
  }
  if (!text) return null;
  try {
    const view = JSON.parse(text) as Partial<Carried>;
    const fresh = typeof view.saved === "number" && now - view.saved >= 0 && now - view.saved < CARRY_MS;
    if (!fresh || !view.snapshot || !Array.isArray(view.snapshot.running)) return null;
    return { snapshot: view.snapshot, age_ms: Number(view.age_ms) || 0, heard: Number(view.heard) || view.saved!,
             scroll: Number(view.scroll) || 0, saved: view.saved!,
             followed: Array.isArray(view.followed) ? view.followed : [] };
  } catch {
    return null;
  }
}
