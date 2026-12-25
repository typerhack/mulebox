// The Bar icon category's data and its switches (features/baricon/): `GET /api/bar-icon` while the
// Settings window is open, and one change at a time, applied at once:
// the icon of the node that serves the page, or the number beside every machine's icon.

import { getJson, post, problemText } from "../lib/api";
import type { BarIconBody } from "../lib/barIcon";
import { createStore, useStore } from "../lib/store";
import { applied, forgetApplied } from "./applied";

export type Switch = "icon" | "notify" | "show_count";
interface State { body: BarIconBody | null; problem: string | null; busy: { what: Switch; on: boolean } | null; refused: { what: Switch; text: string } | null }
export const EMPTY_BAR_ICON: State = { body: null, problem: null, busy: null, refused: null };
export const barIconStore = createStore<State>(EMPTY_BAR_ICON);
export const useBarIcon = () => useStore(barIconStore);

let turn = 0;  // a read begun before a change must not put the old state back

export async function loadBarIcon(): Promise<void> {
  const mine = turn;
  try {
    const body = await getJson<BarIconBody>("/api/bar-icon");
    if (mine === turn && Array.isArray(body.machines)) barIconStore.set((had) => ({ ...had, body, problem: null }));
  } catch (failure) {
    if (mine === turn) barIconStore.set((had) => ({ ...had, problem: problemText(failure) }));
  }
}

export async function switchHere(what: Switch, on: boolean): Promise<void> {
  if (barIconStore.get().busy) return;
  turn += 1;
  forgetApplied();
  barIconStore.set((had) => ({ ...had, busy: { what, on }, refused: null }));
  try {
    const body = await post<BarIconBody>("/api/bar-icon", { [what]: on });
    barIconStore.set({ body, problem: null, busy: null, refused: null });
    applied(what === "show_count" ? "Saved for every machine's icon." : `Saved on ${body.here ?? "the node"}.`);
  } catch (failure) {
    barIconStore.set((had) => ({ ...had, busy: null, refused: { what, text: problemText(failure) } }));
    void loadBarIcon();
  }
}
