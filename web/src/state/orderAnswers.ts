// The owner's answers to agents' suggested orders of nodes (dashboard/placement_api.py). An answered
// one leaves the page at once; one that sends more source away from home is asked its code first.

import { post, problemText } from "../lib/api";
import { askKey, type OrderAsk } from "../lib/orderAsks";
import { systemName } from "../lib/placement";
import { createStore, useStore } from "../lib/store";
import { useMachines } from "./live";
import { say } from "./notices";
import { loadPlacement } from "./placementEdits";

const answeredStore = createStore<ReadonlySet<string>>(new Set());
export const answeringOrders = createStore<ReadonlySet<string>>(new Set());
const mark = (key: string, on: boolean) => answeringOrders.set((had) => {
  const next = new Set(had);
  if (on) next.add(key); else next.delete(key);
  return next;
});

export function useOrderAsks(): OrderAsk[] {
  const answered = useStore(answeredStore);
  return (useMachines()?.order_asks ?? []).filter((ask) => !answered.has(askKey(ask)));
}

export type Answered = { done: true } | { code: true } | { problem: string };
export async function answerOrder(ask: OrderAsk, approve: boolean, code = ""): Promise<Answered> {
  const key = askKey(ask);
  if (answeringOrders.get().has(key)) return { problem: "An answer for it is on its way." };
  mark(key, true);
  try {
    const reply = await post<{ code_needed?: string }>("/api/placement",
      { answer: approve ? "approve" : "decline", system: ask.system, at: ask.at, ...(code ? { code } : {}) });
    if (reply.code_needed) return { code: true };
    answeredStore.set((had) => new Set([...had, key]));
    say(approve ? { head: "Approved.", rest: `${systemName(ask.system)} jobs go by the new order.`, }
      : { head: "Declined.", rest: `${systemName(ask.system)} jobs go as they did.` });
    void loadPlacement();
    return { done: true };
  } catch (failure) {
    return { problem: problemText(failure) };
  } finally {
    mark(key, false);
  }
}
