// The Remote access page's data (M27.10): `GET /api/remote`, read when the page opens and every
// few seconds while it is shown, as away mode, sessions and the relay's state change on their own.
// The two actions lower exposure, so they ask no code: revoke a device, turn away mode off.

import { useEffect } from "react";

import { getJson, post, problemText } from "../lib/api";
import type { RemoteBody } from "../lib/remote";
import { createStore, useStore } from "../lib/store";
import { routeStore } from "./route";

interface State { body: RemoteBody | null; problem: string | null }
export const remoteStore = createStore<State>({ body: null, problem: null });

export async function refreshRemote(): Promise<void> {
  try {
    const body = await getJson<RemoteBody>("/api/remote");
    remoteStore.set({ body, problem: null });
    routeStore.set(body.route ?? null);
  } catch (failure) {
    remoteStore.set((had) => ({ ...had, problem: problemText(failure) }));
  }
}

const EVERY_MS = 5000;
let watchers = 0, timer: ReturnType<typeof setInterval> | undefined;
function watch(): () => void {
  watchers += 1;
  void refreshRemote();
  timer ??= setInterval(() => { if (!document.hidden) void refreshRemote(); }, EVERY_MS);
  return () => {
    watchers -= 1;
    if (!watchers) { clearInterval(timer); timer = undefined; }
  };
}

// The body, read while a view that needs it is shown.
export function useRemote(): State {
  useEffect(() => watch(), []);
  return useStore(remoteStore);
}

// An action's refusal in the gateway's own words (a 409 body is `{error, message}`), else null.
function refusal(failure: unknown): string {
  const text = problemText(failure);
  try {
    const said = JSON.parse(text) as { message?: string; error?: string };
    return said.message || said.error || text;
  } catch { return text; }
}

async function act(url: string, body: unknown): Promise<string | null> {
  try {
    await post(url, body);
    await refreshRemote();
    return null;
  } catch (failure) { return refusal(failure); }
}

export const revokeDevice = (name: string) => act("/api/remote/revoke", { name });
export const turnAwayOff = () => act("/api/remote/away-off", {});
