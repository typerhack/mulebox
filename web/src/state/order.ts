// The order rules as the page holds them: what the coordinator stores, and the copy being
// edited until Save. One store, so every Order button on the page opens the same rules, and the
// one window (features/order/OrderWindow.tsx) stays open while lanes come and go.
//
// The edits are a change to the rules they were made on (lib/order.ts, changeOf): when the
// rules are read again, only that change is laid over what was read, so a rule another viewer
// changed meanwhile is never sent back as it was. Answers can come back in any order: each
// request takes a turn (lib/turns.ts), a save takes one too, and a read asked before a save is
// dropped; nothing can be edited while a save is on its way, and after it the rules are read again.

import { ApiError, getJson, post, problemText } from "../lib/api";
import { unsent } from "../lib/edits";
import { applyChange, changeOf } from "../lib/order";
import { flip, undoKind, undone, type Moved, type SwitchName } from "../lib/orderMode";
import { createStore } from "../lib/store";
import { createTurns } from "../lib/turns";
import type { Mode, Rules, RulesBody } from "../lib/types";

const URL = "/api/queue/rules";

export interface OrderState {
  body: RulesBody | null;      // as stored, as last read
  draft: Rules | null;         // as edited; equal to body.rules when nothing is unsaved
  busy: "loading" | "saving" | null;
  said: string | null;         // what the last change did
  problem: string | null;      // why the last request failed, in the server's words
  closed: boolean;             // the server refused changes: its controls are off (405)
  openedBy: string | null;     // the Order button the window was opened from, while it is open
  moved: Moved | null;         // a switch just moved the choice to Custom: what undoes it
  touched: SwitchName[];       // the switches the viewer set, by name: theirs whatever is stored
}

export const EMPTY_ORDER: OrderState =
  { body: null, draft: null, busy: null, said: null, problem: null, closed: false, openedBy: null, moved: null, touched: [] };
export const orderStore = createStore<OrderState>(EMPTY_ORDER);
const patch = (part: Partial<OrderState>) => orderStore.set((state) => ({ ...state, ...part }));
const turns = createTurns();

// The viewer's edits, as a change to the rules they were made on. A switch they set is in it
// by its name, not by differing from what is stored: one copied from a choice into Custom may
// equal the stored value today, and must not follow it when another viewer changes that.
function edits(state: OrderState): Partial<Rules> {
  if (!state.body || !state.draft) return {};
  const change = changeOf(state.body.rules, state.draft);
  for (const name of state.touched) change[name] = state.draft[name];
  return change;
}

// Fresh rules from the server, with `change` (the edits still to save) laid over them. A
// change's answer comes from the coordinator and lacks what the dashboard adds to a read
// (`quick_now`): what was last read stays until the read that follows.
const rebased = (body: RulesBody, change: Partial<Rules>, was: RulesBody | null = null) =>
  ({ body: { ...body, quick_now: body.quick_now ?? was?.quick_now }, draft: applyChange(body.rules, change) });

let reading = false;
export const isReading = () => reading;

// Reads the stored rules. Unsaved edits stay, as a change over what was read.
export async function loadRules(): Promise<void> {
  if (orderStore.get().busy === "saving") return;  // the save reads again when it is done
  const mine = turns.take();
  reading = true;
  patch({ busy: "loading" });
  try {
    const body = await getJson<RulesBody>(URL);
    if (!turns.newest(mine)) return;
    orderStore.set((state) => ({ ...state, ...rebased(body, edits(state)), busy: null,
                                 problem: state.problem?.startsWith("Not loaded.") ? null : state.problem }));
  } catch (failure) {
    if (turns.newest(mine)) patch({ busy: null, problem: `Not loaded. ${problemText(failure)}` });
  } finally {
    if (turns.newest(mine)) reading = false;
  }
}

export const editRules = (change: (rules: Rules) => Rules) =>
  orderStore.set((state) => (state.draft && state.busy !== "saving"
    ? { ...state, draft: change(state.draft), said: null, problem: null } : state));

// One of the three choices picked: the stored switches stay as they are (lib/orderMode.ts).
export const pickMode = (mode: Mode) => { editRules((rules) => ({ ...rules, mode })); patch({ moved: null }); };
// (The switches set before stay the viewer's: `touched` is kept.)

// A switch moved; under Arrival or Quick jobs first the choice goes to Custom with it.
export const flipSwitch = (name: SwitchName, on: boolean) =>
  orderStore.set((state) => {
    if (!state.draft || state.busy === "saving") return state;
    const { rules, moved, touched } = flip(state.draft, name, on);
    return { ...state, draft: rules, moved: moved ?? state.moved, touched: [...new Set([...state.touched, ...touched])],
             said: null, problem: null };
  });

// Undo of the move to Custom: all of it while nothing else was switched since, else that one
// switch, so a later edit is never taken back with it (lib/orderMode.ts, undoKind).
export const undoMove = () =>
  orderStore.set((state) => {
    if (!state.draft || !state.moved || state.busy === "saving") return state;
    const all = undoKind(state.draft, state.moved) === "all";
    return { ...state, draft: undone(state.draft, state.moved), moved: null, touched: all ? [] : state.touched };
  });

export const discardRules = () =>
  orderStore.set((state) => ({ ...state, draft: state.body?.rules ?? null, said: null, problem: null, moved: null, touched: [] }));

async function send(payload: { rules: Partial<Rules> } | { reset: true }, said: string, failed: string) {
  if (orderStore.get().busy === "saving") return;
  turns.take();  // a read on its way is older than this change
  reading = false;
  patch({ busy: "saving", said: null, problem: null, moved: null });
  try {
    const body = await post<RulesBody>(URL, payload);
    turns.take();
    orderStore.set((state) => {
      const left = "rules" in payload ? unsent(edits(state), payload.rules) : {};
      return { ...state, ...rebased(body, left, state.body), busy: null, said, touched: [] };
    });
  } catch (failure) {
    const off = failure instanceof ApiError && failure.status === 405;
    patch({ busy: null, closed: orderStore.get().closed || off,
            problem: off ? "Not saved. This dashboard's controls are off." : `${failed} ${problemText(failure)}` });
  }
  void loadRules();  // the answer may be older than what another viewer saved since
}

export function saveRules(): Promise<void> {
  const state = orderStore.get();
  if (!state.body || !state.draft) return Promise.resolve();
  return send({ rules: edits(state) }, "Saved. The line follows these rules now.", "Not saved.");
}

export const resetRules = () =>
  send({ reset: true }, "Reset. The line is first come, first served again.", "Not reset.");

export const openRules = (from: string) => { patch({ openedBy: from }); void loadRules(); };
export const closeRules = () => patch({ openedBy: null });
