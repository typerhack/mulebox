// The Remote access page's data (M27.10): `GET /api/remote`, told as it changes while it is
// shown (lib/watched.ts), as away mode, sessions and the relay's state change on their own.
// Revoking a device and turning away mode off lower exposure, so they ask no code; the limits
// and a device's projects may raise it, and the gateway then asks the owner's code, which is sent
// once with the change and never kept. The audit log is read a page at a time.

import { useEffect } from "react";

import { getJson, post, problemText } from "../lib/api";
import type { Length } from "../lib/howLong";
import { when, type Limits, type RemoteBody } from "../lib/remote";
import type { DecoyUsed } from "../lib/relays";
import type { AuditPage } from "../lib/remoteAudit";
import { createStore, useStore } from "../lib/store";
import { watched } from "../lib/watched";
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
let watchers = 0, stop: (() => void) | undefined;
function watch(): () => void {
  watchers += 1;
  stop ??= watched(() => ["/api/remote"], refreshRemote, EVERY_MS);
  return () => {
    watchers -= 1;
    if (!watchers) { stop?.(); stop = undefined; }
  };
}

// The body, read while a view that needs it is shown.
export function useRemote(): State {
  useEffect(() => watch(), []);
  return useStore(remoteStore);
}

// An action's refusal in the gateway's own words (a 409 body is `{error, message}`; a read's
// failure starts with its status).
// `put_back` false: the lock was not put back as it was after a failure, and stands as the rest says; `shut`: it is
// shut, and only its line in the audit log is missing.
export interface Refusal { error: string; message: string; put_back?: boolean; away?: boolean; always?: boolean; until?: number | null; shut?: boolean }
export function refused(failure: unknown): Refusal {
  const text = problemText(failure);
  try {
    const said = JSON.parse(text.slice(Math.max(0, text.indexOf("{")))) as Partial<Refusal>;
    return { ...said, error: said.error ?? "", message: said.message || said.error || text };
  } catch { return { error: "", message: text }; }
}
export const refusal = (failure: unknown): string => refused(failure).message;

// How the lock stands after a failure that did not put it back; null when it is as it was.
export function standsNow(said: Refusal, now: number): string | null {
  if (said.put_back !== false) return null;
  if (!said.away) return "The lock was left shut.";
  return `The lock was not put back as it was: it is open ${said.always || !said.until ? "until you turn it off" : `until ${when(said.until, now)}`}.`;
}

async function act(url: string, body: unknown): Promise<string | null> {
  try {
    await post(url, body);
    await refreshRemote();
    return null;
  } catch (failure) { return refusal(failure); }
}

// Turning remote access on (M36.2). The gateway checks the code, opens its lock and waits up to 20 s
// for its line to the relay; when that does not come it puts the lock back and says why.
async function ask(url: string, body: unknown): Promise<Refusal | null> {
  try {
    await post(url, body);
    return null;
  } catch (failure) { return refused(failure); } finally { await refreshRemote(); }
}
const of = (relay: string | null) => (relay ? { relay } : {});  // null: the one relay of an older gateway
export const probeRelay = (relay: string | null = null) => ask("/api/remote/probe", of(relay));
export const turnRemoteOn = (length: Length, code: string, anyway: boolean, relay: string | null = null, url: string | null = null) => ask("/api/remote/on", { ...of(relay), ...(relay && url ? { url } : {}), ...length, code, ...(anyway ? { anyway } : {}) });
export const setRelay = (url: string, token: string, length: Length, code: string) => ask("/api/remote/relay", { url, token, ...length, code });
export const addRelay = (name: string, url: string, token: string, length: Length, code: string) => ask("/api/remote/relay", { add: true, ...(name ? { name } : {}), url, token, ...length, code });
export const renameRelay = (relay: string, name: string) => act("/api/remote/relay-name", { relay, name: name || null });
export const removeRelay = (relay: string) => act("/api/remote/relay-remove", { relay });
// `urls`: the address each was shown with, by id.
export const setDeviceRelays = (name: string, set: string[], code: string, urls: Record<string, string> = {}) => ask("/api/remote/device-relays", { name, set, ...(Object.keys(urls).length ? { urls } : {}), ...(code ? { code } : {}) });
export const setDecoy = (relay: string, hash: string, code: string) => ask("/api/remote/decoy", { relay, hash, code });
export const decoySeen = ({ relay, through, generation }: DecoyUsed) => act("/api/remote/decoy-seen", { relay, through, ...(generation ? { generation } : {}) });

export const revokeDevice = (name: string) => act("/api/remote/revoke", { name });
export const letNodesOut = () => act("/api/remote/nodes-off", {});
export const turnAwayOff = (relay: string | null = null) => act("/api/remote/away-off", of(relay));

const withCode = (code: string) => (code ? { code } : {});
export const setLimits = (set: Partial<Limits>, code: string) => act("/api/remote/limits", { set, ...withCode(code) });
export const setProjects = (name: string, set: string[], code = "") => act("/api/remote/projects", { name, set, ...withCode(code) });
export const setCompose = (name: string, compose: string[], code = "") =>
  act("/api/remote/projects", { name, compose, ...withCode(code) });

// One page of the audit log, newest first: the latest, or those before `before` (the `at` of
// the last line shown). A refusal comes back in the gateway's words.
export async function readAudit(before?: number): Promise<AuditPage | string> {
  try {
    return await getJson<AuditPage>(`/api/remote/audit${before === undefined ? "" : `?before=${before}`}`);
  } catch (failure) { return refusal(failure); }
}
