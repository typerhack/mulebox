// The retired projects as the page holds them (lib/retired.ts): read as the page opens and
// every minute while it is in view, like Storage (every 5 s while a node is removing files), and
// again at once after a change made here.
// Storage's Retired tab, the Retired page, the notices, the Settings window's Retiring pane and
// the lists that leave retired projects out all read this one copy. The Retire window
// (features/retired/RetireWindow.tsx) is opened from anywhere through `askRetire`.

import { problemText } from "../lib/api";
import { readRetired, sendAuto, sendBack, sendKeepHere, sendRetire, type Auto, type RetiredBody } from "../lib/retired";
import { createStore, until, useStore } from "../lib/store";
import { refreshStorage } from "./storage";

const EVERY_MS = 60_000, BUSY_MS = 5_000;  // every 5 s while a node is removing a project's files
interface State { body: RetiredBody | null; problem: string | null }
export const retiredStore = createStore<State>({ body: null, problem: null });

export async function refreshRetired(): Promise<void> {
  try {
    const body = await readRetired();
    retiredStore.set({ body, problem: null });
  } catch (failure) {
    retiredStore.set((had) => ({ ...had, problem: problemText(failure) }));
  }
}

const removing = () => (retiredStore.get().body?.retirements ?? []).some((r) => r.nodes.some((part) => part.state === "running"));

export function startRetired(): () => void {
  let last = Date.now();
  void refreshRetired();
  const timer = setInterval(() => {
    if (document.hidden || (Date.now() - last < EVERY_MS && !removing())) return;
    last = Date.now();
    void refreshRetired();
  }, BUSY_MS);
  return () => clearInterval(timer);
}

export const useRetired = () => useStore(retiredStore);
// The names retired now, for the lists that leave them out.
export const useRetiredNames = (): string[] => useStore(retiredStore, (state) => state.body?.retired ?? NONE);
const NONE: string[] = [];

// Each resolves with what went wrong, in words, or null.
async function change(work: () => Promise<unknown>, refused: string): Promise<string | null> {
  try {
    await work();
  } catch (failure) {
    return `${refused} ${problemText(failure)}`;
  }
  await Promise.all([refreshRetired(), refreshStorage()]);
  return null;
}
export const retireProject = (project: string, reason: string) => change(() => sendRetire(project, reason), "Not retired.");
export const bringBack = (project: string) => change(() => sendBack(project), "Not brought back.");
export const keepHere = (project: string) => change(() => sendKeepHere(project), "Not kept.");

// The Retire window: which project it asks about, and what gets the focus back.
interface Asking { project: string; opener: HTMLElement | null }
export const retireAskStore = createStore<Asking | null>(null);
export const askRetire = (project: string, opener: HTMLElement | null = null) => retireAskStore.set({ project, opener });
export const closeRetire = () => retireAskStore.set(null);

// The Settings window's Retiring pane: the viewer's choice until Save (state/settingsSave.ts).
export const retireDraftStore = createStore<{ draft: Partial<Pick<Auto, "days" | "include_kept">>; busy: boolean; problem: string | null }>(
  { draft: {}, busy: false, problem: null });

export function retireChange(): Pick<Auto, "days" | "include_kept"> | null {
  const auto = retiredStore.get().body?.auto, { draft } = retireDraftStore.get();
  if (!auto) return null;
  const days = draft.days ?? auto.days, include = draft.include_kept ?? auto.include_kept;
  return days !== auto.days || include !== auto.include_kept ? { days, include_kept: include } : null;
}
export const editRetire = (part: Partial<Pick<Auto, "days" | "include_kept">>) =>
  retireDraftStore.set((state) => (state.busy ? state : { ...state, draft: { ...state.draft, ...part } }));
export const discardRetire = () => retireDraftStore.set({ draft: {}, busy: false, problem: null });

export async function saveRetire(): Promise<string | null> {
  await until(retireDraftStore, (state) => !state.busy);
  const left = retireChange();
  if (!left) return null;
  retireDraftStore.set((state) => ({ ...state, busy: true, problem: null }));
  try {
    const { auto } = await sendAuto(left.days, left.include_kept);
    retiredStore.set((had) => (had.body ? { ...had, body: { ...had.body, auto } } : had));
    retireDraftStore.set({ draft: {}, busy: false, problem: null });
    return null;
  } catch (failure) {
    const problem = `Not saved. ${problemText(failure)}`;
    retireDraftStore.set((state) => ({ ...state, busy: false, problem }));
    return problem;
  }
}
