// The Remote access page's data away from home (M36): read when the page opens and after each
// change, not polled, as every read is one request through the relay that the gateway logs. A change
// is sent once with its code, which is kept nowhere. After one that ends this machine's own way in, the
// page says so and asks no more.

import { useEffect } from "react";

import { getJson, post, problemText } from "../lib/api";
import { createStore, useStore } from "../lib/store";
import type { AwayChange, AwayRemote } from "../lib/remoteAway";
import { refusal } from "./remote";

interface State { body: AwayRemote | null; problem: string | null; ended: "revoke_self" | "lock" | null }
export const remoteAwayStore = createStore<State>({ body: null, problem: null, ended: null });

export async function readRemoteAway(): Promise<void> {
  try {
    const body = await getJson<AwayRemote>("/api/remote");
    remoteAwayStore.set((had) => ({ ...had, body, problem: null }));
  } catch (failure) {
    remoteAwayStore.set((had) => ({ ...had, problem: refusal(failure) }));
  }
}

export function useRemoteAway(): State {
  useEffect(() => { void readRemoteAway(); }, []);
  return useStore(remoteAwayStore);
}

export async function changeAway(change: AwayChange, about: { project?: string; device?: string } = {}, code?: string): Promise<string | null> {
  try {
    await post("/api/remote/change", { change, ...about, ...(code ? { code } : {}) });
  } catch (failure) {
    const said = refusal(failure);
    if (code) void readRemoteAway();  // a lock-out shows at once
    return said === problemText(null) ? `${said} Reload the page to see whether it was changed.` : said;
  }
  if (change === "revoke_self" || change === "lock") remoteAwayStore.set((had) => ({ ...had, ended: change }));
  else await readRemoteAway();
  return null;
}
