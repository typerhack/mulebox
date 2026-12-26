// What projects keep fresh as the Settings window holds it (M16.23): the viewer's switches until the
// window's Save, by "project/name", and Fetch now, which is sent as it is pressed. What there is comes
// with the machines' stream; nothing here is asked for again and again.

import { post, problemText } from "../lib/api";
import { keyOf, type FreshRow } from "../lib/freshData";
import { createStore, until, useStore } from "../lib/store";
import type { Machine } from "../lib/types";
import { machinesStore } from "./live";

export interface FreshState {
  draft: Record<string, boolean>;       // the switches the viewer moved: on or off
  asked: Record<string, number>;        // Fetch now, pressed at (s), by node and key, until the node says so itself
  problems: Record<string, string>;     // why a Fetch now was refused, by the same
  busy: boolean;
}
export const EMPTY_FRESH: FreshState = { draft: {}, asked: {}, problems: {}, busy: false };
export const freshStore = createStore<FreshState>(EMPTY_FRESH);
const patch = (part: Partial<FreshState>) => freshStore.set((state) => ({ ...state, ...part }));

const ASK_S = 120;  // the coordinator drops what no node took in this time (coordinator/fresh_data.py)
export const at = (node: string, key: string) => `${node} ${key}`;
const storedOff = () => new Set((machinesStore.get()?.data_off ?? []).map(([project, name]) => keyOf(project, name)));
const without = <T,>(all: Record<string, T>, key: string) => Object.fromEntries(Object.entries(all).filter(([one]) => one !== key));

// The switches that differ from what is stored: "project/name" to on.
export function freshChanges(state: FreshState = freshStore.get()): [string, boolean][] {
  const off = storedOff();
  return Object.entries(state.draft).filter(([key, on]) => on === off.has(key));
}

// A switch that reached what is stored, by a Save or by someone else's, is no edit any more: kept, it
// would come back to life once another viewer changes it again.
machinesStore.subscribe(() => {
  const { draft, busy } = freshStore.get(), left = Object.fromEntries(freshChanges());
  if (!busy && Object.keys(left).length < Object.keys(draft).length) patch({ draft: left });
});

// What is off as the viewer sees it: what is stored, with their own switches over it.
export function offNow(state: FreshState, stored: [string, string][] | undefined): Set<string> {
  const off = new Set((stored ?? []).map(([project, name]) => keyOf(project, name)));
  for (const [key, on] of Object.entries(state.draft)) if (on) off.delete(key); else off.add(key);
  return off;
}

export function setFresh(key: string, on: boolean): void {
  freshStore.set((state) => (state.busy ? state : { ...state, draft: on === storedOff().has(key) ? { ...state.draft, [key]: on } : without(state.draft, key) }));
}
export const discardFresh = () => patch({ draft: {} });

// Sends each switch that moved; gives back why one failed, or null. One that failed keeps its edit.
export async function saveFresh(): Promise<string | null> {
  await until(freshStore, (state) => !state.busy);
  const changes = freshChanges();
  patch({ busy: true });
  let problem: string | null = null;
  for (const [key, on] of changes) {
    const [project, name] = key.split("/");
    try {
      const { off } = await post<{ off: [string, string][] }>("/api/fresh-data", { action: on ? "on" : "off", project, name });
      machinesStore.set((panel) => panel && { ...panel, data_off: off });
      freshStore.set((state) => ({ ...state, draft: without(state.draft, key) }));
    } catch (failure) {
      problem = `${name} of ${project} was not switched. ${problemText(failure)}`;
    }
  }
  patch({ busy: false });
  return problem;
}

export async function fetchNow(node: string, project: string, name: string): Promise<void> {
  const place = at(node, keyOf(project, name));
  freshStore.set((state) => ({ ...state, asked: { ...state.asked, [place]: Date.now() / 1000 }, problems: without(state.problems, place) }));
  try {
    await post("/api/fresh-data", { action: "fetch", node, project, name });
  } catch (failure) {
    freshStore.set((state) => ({ ...state, asked: without(state.asked, place), problems: { ...state.problems, [place]: problemText(failure) } }));
  }
}

// The machines with a press the node has not answered yet shown as asked for.
export function withAsked(machines: Machine[], asked: Record<string, number>, now: number): Machine[] {
  const waits = (node: string, row: FreshRow) => {
    const since = asked[at(node, keyOf(row.project, row.name))];
    return since !== undefined && now - since < ASK_S && row.fetching_since === null && (row.copy_at ?? 0) < since && (row.failed?.at ?? 0) < since;
  };
  return machines.map((machine) => ({ ...machine,
    fresh_data: machine.fresh_data?.map((row) => (waits(machine.name, row) ? { ...row, asked: true } : row)) ?? null }));
}

export const useFresh = () => useStore(freshStore);
