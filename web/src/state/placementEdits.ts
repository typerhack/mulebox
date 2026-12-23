// Where jobs go as the Settings window holds it (dashboard/placement_api.py): what the coordinator
// said, and the viewer's edits until Save: a system's order (null: back to the one made without
// them) and what agents may pick. Each edit keeps what it was made from (`base`), sent with it, so
// a change made meanwhile by a terminal or an agent is never overwritten unseen. A change that
// sends more source away from home takes the owner's 2FA code: Save sends it with none first, the
// coordinator says one is needed (`needs`), and the pane asks for it in place.

import { getJson, post, problemText } from "../lib/api";
import { isPlacement, plain, sameBase, sameOrder, samePicks, type AgentPicks, type Plain, type PlacementBody, type Step } from "../lib/placement";
import { createStore, until, useStore } from "../lib/store";

export interface OrderEdit { steps: Step[] | null; base: Plain }
export interface PicksEdit { value: AgentPicks; base: AgentPicks }
export interface PlacementState {
  body: PlacementBody | null;
  orders: Record<string, OrderEdit>;     // by system
  picks: PicksEdit | null;
  needs: string | null;                  // the edit that waits for the code: a system, or AGENTS
  problem: string | null;
  busy: boolean;
}

export const AGENTS = "agents";
export const CODE_ASKED = "Not saved yet: more source code would leave home. Give your code under Where jobs go.";
export const EMPTY_PLACEMENT: PlacementState = { body: null, orders: {}, picks: null, needs: null, problem: null, busy: false };
export const placementStore = createStore<PlacementState>(EMPTY_PLACEMENT);
const patch = (part: Partial<PlacementState>) => placementStore.set((state) => ({ ...state, ...part }));
let asked = 0;  // only the latest read is shown

const stored = (body: PlacementBody, system: string) => body.systems[system]?.steps ?? [];
export const stepsOf = (state: PlacementState, system: string): Step[] =>
  state.orders[system]?.steps ?? (state.body ? stored(state.body, system) : []);
export const picksOf = (state: PlacementState): AgentPicks | null => state.picks?.value ?? state.body?.agents ?? null;

// Whether an edit still differs from what is stored: a reset does while the order is the owner's.
function differs(body: PlacementBody, system: string, edit: OrderEdit): boolean {
  if (!body.systems[system]) return false;
  return edit.steps === null ? body.systems[system].chosen : !sameOrder(edit.steps, stored(body, system));
}

// The edits not saved yet: systems, and AGENTS.
export function placementChanges(state: PlacementState = placementStore.get()): string[] {
  const { body, orders, picks } = state;
  if (!body) return [];
  return [...Object.keys(orders).filter((system) => differs(body, system, orders[system])),
          ...(picks && !samePicks(picks.value, body.agents) ? [AGENTS] : [])];
}

// Whether what an edit was made from changed since: Save would be refused.
export function movedMeanwhile(state: PlacementState, which: string): boolean {
  if (!state.body) return false;
  if (which === AGENTS) return Boolean(state.picks && !samePicks(state.picks.base, state.body.agents));
  const edit = state.orders[which];
  return Boolean(edit && !sameBase(edit.base, plain(stored(state.body, which))));
}

export async function loadPlacement(): Promise<void> {
  const mine = ++asked;
  try {
    const body = await getJson<unknown>("/api/placement");
    if (mine !== asked) return;
    if (!isPlacement(body)) { patch({ problem: "Could not read where jobs go." }); return; }
    placementStore.set((state) => {
      const next = { ...state, body, problem: null };
      const left = new Set(placementChanges(next));
      return { ...next, orders: Object.fromEntries(Object.entries(state.orders).filter(([system]) => left.has(system))),
               picks: left.has(AGENTS) ? state.picks : null, needs: state.needs && left.has(state.needs) ? state.needs : null };
    });
  } catch (failure) {
    if (mine === asked) patch({ problem: `Could not read where jobs go. ${problemText(failure)}` });
  }
}

// Any edit takes back the question for a code: what it would confirm is no longer what is shown.
export function editOrder(system: string, steps: Step[] | null): void {
  placementStore.set((state) => {
    if (state.busy || !state.body) return state;
    const base = state.orders[system]?.base ?? plain(stored(state.body, system));
    const orders = { ...state.orders, [system]: { steps, base } };
    if (!differs(state.body, system, orders[system])) delete orders[system];
    return { ...state, orders, needs: null };
  });
}

export function editPicks(value: AgentPicks): void {
  placementStore.set((state) => {
    if (state.busy || !state.body) return state;
    const base = state.picks?.base ?? state.body.agents;
    return { ...state, picks: samePicks(value, state.body.agents) ? null : { value, base }, needs: null };
  });
}

export function dropEdit(which: string): void {
  placementStore.set((state) => {
    const orders = { ...state.orders };
    delete orders[which];
    return { ...state, orders, picks: which === AGENTS ? null : state.picks, needs: state.needs === which ? null : state.needs };
  });
}

export const keepEditing = () => patch({ needs: null });
export const discardPlacement = () => patch({ orders: {}, picks: null, needs: null });

function bodyOf(state: PlacementState, which: string): Record<string, unknown> {
  if (which === AGENTS) return { agents: state.picks!.value, base: state.picks!.base };
  const { steps, base } = state.orders[which];
  return { system: which, steps: steps && steps.map((step) => ({ node: step.node, wait_s: step.wait_s })), base };
}

// Sends every edit; gives back why one was not saved, or null. `code` goes with the edit that asked
// for it alone, as a code is good once: another that needs one asks for its own after.
export async function savePlacement(code = ""): Promise<string | null> {
  await until(placementStore, (state) => !state.busy);
  const start = placementStore.get(), left = placementChanges(start);
  if (!left.length) return null;
  const first = start.needs;
  if (code && first) left.sort((a, b) => Number(b === first) - Number(a === first));
  patch({ busy: true, problem: null });
  let problem: string | null = null, needs: string | null = null;
  for (const which of left) {
    try {
      const reply = await post<{ code_needed?: string }>("/api/placement",
        { ...bodyOf(placementStore.get(), which), ...(code && which === first ? { code } : {}) });
      if (reply.code_needed) { needs ??= which; problem ??= CODE_ASKED; continue; }
      dropEdit(which);
    } catch (failure) {
      problem = `Not saved. ${problemText(failure)}`;
      if (code && which === first) needs = which;  // a wrong code: asked again in place
      break;
    }
  }
  await loadPlacement();
  patch({ busy: false, problem: problem === CODE_ASKED ? null : problem, needs });
  return problem;
}

export const usePlacement = () => useStore(placementStore);
