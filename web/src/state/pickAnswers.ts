// The owner's answers to agents' picks of a node (dashboard/pick_answer.py). An answered pick leaves the
// notices at once, before the stream says so; while an answer travels nothing is sent twice.

import { answerPick, problemText } from "../lib/api";
import { createStore, useStore } from "../lib/store";
import { pickAsks, pickId, type PickAsk } from "../lib/where";
import { useQueue } from "./live";
import { say } from "./notices";

export const answeredStore = createStore<ReadonlySet<string>>(new Set());
export const sendingStore = createStore<ReadonlySet<string>>(new Set());
const mark = (key: string, on: boolean) => sendingStore.set((had) => {
  const next = new Set(had);
  if (on) next.add(key); else next.delete(key);
  return next;
});

export function usePickAsks(): PickAsk[] {
  const answered = useStore(answeredStore);
  return pickAsks((useQueue()?.queued ?? []).filter((job) => !answered.has(pickId(job))));
}

// Null when taken, else what went wrong in words. Each shard's pick is answered as it was seen.
export async function answerAsk(ask: PickAsk, approve: boolean): Promise<string | null> {
  if (sendingStore.get().has(ask.key)) return null;
  mark(ask.key, true);
  try {
    for (const job of ask.jobs) {
      await answerPick(job.job_id, approve ? "approve" : "decline", job.pick!.at);
      answeredStore.set((had) => new Set([...had, pickId(job)]));
    }
    say(approve ? { head: "Approved.", rest: `${ask.name} goes ${ask.pick.only ? "only" : "first"} to ${ask.pick.node}.` }
      : { head: "Declined.", rest: `${ask.name} goes by the order of nodes.` });
    return null;
  } catch (failure) {
    return problemText(failure);
  } finally {
    mark(ask.key, false);
  }
}
