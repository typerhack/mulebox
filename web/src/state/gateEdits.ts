// GitHub CI's modes as the Settings window holds them (M34.7; the server: dashboard/gate_api.py):
// what the node said, and the viewer's switches until Save, the node default under `DEFAULT`.
// Save sends each switch as the same `gate` request `mulebox gate on|off|clear` sends, one after
// the other, then reads again.

import { getJson, post, problemText } from "../lib/api";
import type { GateBody, Mode } from "../lib/gate";
import { createStore, until, useStore } from "../lib/store";

export const DEFAULT = "";  // the node default's key among the edits
export type Choice = Mode | "default";
export interface GateState { body: GateBody | null; draft: Record<string, Choice>; problem: string | null; busy: boolean }

export const EMPTY_GATE: GateState = { body: null, draft: {}, problem: null, busy: false };
export const gateStore = createStore<GateState>(EMPTY_GATE);
const patch = (part: Partial<GateState>) => gateStore.set((state) => ({ ...state, ...part }));
let asked = 0;  // only the latest read is shown

// What a project, or the default, is set to as stored.
export function storedChoice(body: GateBody, project: string): Choice {
  if (project === DEFAULT) return body.default.mode;
  const found = body.projects.find((p) => p.project === project);
  return found?.from === "project" ? found.mode : "default";
}

// The edits that still differ from what is stored.
export function gateChanges(state: GateState = gateStore.get()): Record<string, Choice> {
  const { body, draft } = state;
  if (!body) return {};
  return Object.fromEntries(Object.entries(draft).filter(([project, to]) => storedChoice(body, project) !== to));
}

// A body is the gate's only when it has its shape: an older node may answer something else.
const isGate = (body: unknown): body is GateBody =>
  typeof body === "object" && body !== null && "default" in body && Array.isArray((body as GateBody).projects);

export async function loadGate(): Promise<void> {
  const mine = ++asked;
  try {
    const body = await getJson<unknown>("/api/gate");
    if (mine !== asked) return;
    if (!isGate(body)) { patch({ problem: "Could not read the settings." }); return; }
    // A switch the node now has is no edit, so it is never sent over a change made since.
    gateStore.set((state) => ({ ...state, body, problem: null, draft: pruned(body, state.draft) }));
  } catch (failure) {
    if (mine === asked) patch({ problem: `Could not read the settings. ${problemText(failure)}` });
  }
}

const pruned = (body: GateBody | null, draft: Record<string, Choice>) =>
  (body ? gateChanges({ ...EMPTY_GATE, body, draft }) : draft);

export const editGate = (project: string, to: Choice) =>
  gateStore.set((state) => (state.busy ? state : { ...state, draft: pruned(state.body, { ...state.draft, [project]: to }) }));

export const discardGate = () => patch({ draft: {} });

// Sends every switch; gives back why one failed, or null. A switch sent is forgotten, one that
// failed and those after it stay unsaved. A save already on its way is waited for first.
export async function saveGate(): Promise<string | null> {
  await until(gateStore, (state) => !state.busy);
  const left = gateChanges();
  if (!Object.keys(left).length) return null;
  patch({ busy: true, problem: null });
  let problem: string | null = null;
  for (const [project, mode] of Object.entries(left)) {
    try {
      await post("/api/gate", project === DEFAULT ? { default: true, mode } : { project, mode });
      gateStore.set((state) => {
        const { [project]: _sent, ...rest } = state.draft;  // eslint-disable-line @typescript-eslint/no-unused-vars
        return { ...state, draft: rest };
      });
    } catch (failure) {
      problem = `Not switched. ${problemText(failure)}`;
      break;
    }
  }
  patch({ busy: false, problem });
  await loadGate();
  if (problem) patch({ problem });
  return problem;
}

export const useGate = () => useStore(gateStore);
