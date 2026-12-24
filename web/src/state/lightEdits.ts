// Light jobs as the Settings window holds them (M16.18; the server: dashboard/light_api.py): what
// the coordinator said, and the viewer's own exceptions until the window's Save. Save sends both lists
// whole with the version they were made from: when an agent or a terminal changed them meanwhile
// the coordinator refuses it and the pane says so, so nothing is overwritten unseen.

import { getJson, post, problemText } from "../lib/api";
import { isLight, keyOf, nameOf, saidName, type LightBody } from "../lib/light";
import { createStore, until, useStore } from "../lib/store";

export interface LightDraft { off: string[]; slots: string[]; base: string }  // nodes by name, jobs by keyOf
export interface LightState { body: LightBody | null; draft: LightDraft | null; problem: string | null; busy: boolean }

export const EMPTY_LIGHT: LightState = { body: null, draft: null, problem: null, busy: false };
export const lightStore = createStore<LightState>(EMPTY_LIGHT);
const patch = (part: Partial<LightState>) => lightStore.set((state) => ({ ...state, ...part }));
let asked = 0;  // only the latest read is shown

const stored = (body: LightBody): LightDraft =>
  ({ off: body.off, slots: body.jobs.filter((j) => j.slot).map(keyOf), base: body.version });
const same = (a: string[], b: string[]) => a.length === b.length && a.every((item) => b.includes(item));
const isSame = (a: LightDraft, b: LightDraft) => same(a.off, b.off) && same(a.slots, b.slots);

// The lists as the viewer sees them: their edit, else what is stored.
export const lightNow = (state: LightState): LightDraft =>
  state.draft ?? (state.body ? stored(state.body) : { off: [], slots: [], base: "" });
export const lightChanged = (state: LightState = lightStore.get()) => Boolean(state.body && state.draft && !isSame(state.draft, stored(state.body)));
export const lightMeanwhile = (state: LightState) => Boolean(state.body && state.draft && state.draft.base !== state.body.version);

export async function loadLight(): Promise<void> {
  const mine = ++asked;
  try {
    const body = await getJson<unknown>("/api/light");
    if (mine !== asked) return;
    if (!isLight(body)) { patch({ problem: "Could not read the light jobs." }); return; }
    lightStore.set((state) => ({ ...state, body, problem: null, draft: state.draft && !isSame(state.draft, stored(body)) ? state.draft : null }));
  } catch (failure) {
    if (mine === asked) patch({ problem: `Could not read the light jobs. ${problemText(failure)}` });
  }
}

function flip(list: "off" | "slots", item: string, listed: boolean): void {
  lightStore.set((state) => {
    if (state.busy || !state.body) return state;
    const now = lightNow(state);
    const next = { ...now, [list]: [...now[list].filter((one) => one !== item), ...(listed ? [item] : [])] };
    return { ...state, draft: isSame(next, stored(state.body)) ? null : next };
  });
}
export const setLightNode = (name: string, on: boolean) => flip("off", name, !on);
export const setLightJob = (key: string, on: boolean) => flip("slots", key, !on);
export const discardLight = () => patch({ draft: null });

// Sends both lists; gives back why it failed, or null. The edit is held until the answer is in.
export async function saveLight(): Promise<string | null> {
  await until(lightStore, (state) => !state.busy);
  const { draft } = lightStore.get();
  if (!draft || !lightChanged()) return null;
  patch({ busy: true, problem: null });
  let problem: string | null = null;
  try {
    const slots = draft.slots.map(nameOf).filter((name) => name !== null).map(saidName);
    const saved = await post<unknown>("/api/light", { off: draft.off, slots, base: draft.base });
    asked += 1;  // a read on its way is from before the change
    patch(isLight(saved) ? { body: saved, draft: null } : { draft: null });
    if (!isLight(saved)) await loadLight();
  } catch (failure) {
    problem = `Not saved. ${problemText(failure)}`;
    await loadLight();
  }
  patch({ busy: false, problem });
  return problem;
}

export const useLight = () => useStore(lightStore);
