// The relay on its VPS, as this dev machine's own ssh finds it (M36.2; `/api/relay` of the page's server,
// mulebox/dashboard/away/relay.py). Asked when the switch is shown, after each act, and once a minute while
// the node is silent and the page in sight; never while the node answers.

import { useEffect } from "react";

import { getJson, post } from "../lib/api";
import type { Length } from "../lib/howLong";
import { createStore, useStore } from "../lib/store";
import { connStore } from "./live";
import { refused, type Refusal } from "./remote";

export interface Lock { on: boolean; always: boolean; until?: number | null; connected: boolean; can_always: boolean }
export interface RelayBody {
  node: string;
  vps: boolean;      // whether a VPS was named here, in a terminal
  home: boolean;     // the node answers on this network
  relay: { state: "on" | "off" | "unknown"; until: number | null; nodes: boolean | null };
  lock: Lock | null; // the node's own, told at home alone
  relays?: OwnRelay[];  // each of them, only where there are several; `relay` is then those this machine uses, as one
}
// One of several relays (M36.4), by its id: the VPS behind it is known to this machine's server alone.
export interface OwnRelay {
  id: string; name: string; vps: boolean;
  host?: string | null; url?: string | null;  // its address, told at home: shown and sent with a code
  use: "own" | "backup" | null;  // whether this machine comes by it
  relay: RelayBody["relay"]; lock: Lock | null;
}
interface State { body: RelayBody | null; problem: string | null }
export const relayStore = createStore<State>({ body: null, problem: null });
const EVERY_MS = 60_000;

export async function readRelay(): Promise<void> {
  try {
    relayStore.set({ body: await getJson<RelayBody>("/api/relay"), problem: null });
  } catch (failure) {
    relayStore.set((had) => ({ ...had, problem: refused(failure).message }));
  }
}

export function useRelay(): State {
  useEffect(() => {
    void readRelay();
    const timer = setInterval(() => {
      if (connStore.get().state !== "live" && !document.hidden) void readRelay();
    }, EVERY_MS);
    return () => clearInterval(timer);
  }, []);
  return useStore(relayStore);
}

async function act(body: Record<string, unknown>): Promise<Refusal | null> {
  try {
    await post("/api/relay", body);
    return null;
  } catch (failure) { return refused(failure); } finally { await readRelay(); }
}
export const startRelay = (length: Length, code: string, relay?: string, url?: string | null) => act({ act: "on", ...(relay ? { relay } : {}), ...length, ...(code ? { code, ...(relay && url ? { url } : {}) } : {}) });
export const stopRelay = (lock: boolean, relay?: string) => act({ act: "off", ...(relay ? { relay } : {}), ...(lock ? { lock } : {}) });
