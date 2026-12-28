// The one way this page asks the server, and the one way it asks for a change
// (docs/interfaces-m2.md, Controls).
//
// The server gives a token to send back with every change, or null when its controls are off.
// The token is the service's own, or the sign-in's with a password, so after the service
// restarts the old one is refused once: the page then asks for the new one and tries again.

import { awayKey, keyed } from "./away";
import { createStore } from "./store";

export class ApiError extends Error {
  status: number | null;
  constructor(message: string, status: number | null = null) {
    super(message);
    this.status = status;
  }
}

// What the live stream told of an address, while the view that shows it reads it (lib/watched.ts).
export interface Told { path: string; body?: unknown; status?: number; text?: string }
export const handed = new Map<string, Told>();

// Told of every read and change this page made by itself, so that lib/watched.ts can have the server
// say again what it may have missed: it says only what changed since it last told.
export const WATCHED = "/api/watched";
export const own: { read: (url: string, answered: boolean) => void; changed: () => void } = { read: () => {}, changed: () => {} };

export async function getJson<T>(url: string): Promise<T> {
  const told = handed.get(url);
  if (told) {
    handed.delete(url);
    if (told.status) throw new ApiError(`${told.status} ${told.text ?? ""}`.trim(), told.status);
    return told.body as T;
  }
  let answered = false;
  try {
    const reply = await fetch(keyed(url), { headers: { Accept: "application/json" } });
    answered = reply.status < 500;
    if (!reply.ok) throw new ApiError(`${reply.status} ${(await reply.text()).trim()}`, reply.status);
    return await reply.json() as T;
  } finally {
    own.read(url, answered);
  }
}

// What the page may change: `undefined` until the server answered, null with the controls off.
export const tokenStore = createStore<string | null | undefined>(undefined);
let pending: Promise<string | null> | null = null;

export function actionToken(fresh = false): Promise<string | null> {
  if (fresh || !pending) {
    pending = getJson<{ action_token?: string | null; cancel_token?: string | null }>("/api/session")
      .then((access) => access?.action_token ?? access?.cancel_token ?? null)
      .catch(() => null)  // no answer: no buttons, the rest of the page still works
      .then((token) => { tokenStore.set(token); return token; });
  }
  return pending;
}

function once(url: string, body: unknown, token: string | null): Promise<Response> {
  return fetch(keyed(url), {
    method: "POST",
    headers: { "X-Mulebox-Token": token ?? "", Accept: "application/json",
               ...(body ? { "Content-Type": "application/json" } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
}

// The reply's JSON; an ApiError with `status` and the server's own words when it is refused.
export async function post<T = Record<string, unknown>>(url: string, body: unknown = null): Promise<T> {
  let reply = await once(url, body, await actionToken() ?? awayKey());
  if (reply.status === 403) reply = await once(url, body, await actionToken(true) ?? awayKey());
  if (!reply.ok) throw new ApiError((await reply.text()).trim(), reply.status);
  if (url !== WATCHED) own.changed();
  return reply.json() as Promise<T>;
}

// What to tell the viewer when a change failed: the server's words, or that it said nothing.
export const problemText = (failure: unknown) =>
  (failure instanceof ApiError && failure.status ? failure.message : "The dashboard did not answer.");

const jobUrl = (id: string, what: string) => `/api/jobs/${encodeURIComponent(id)}/${what}`;
export type JobAction = "pause" | "resume" | "first" | "up" | "down" | "last" | "boost" | "normal";
export const controlJob = (id: string, action: JobAction) => post(jobUrl(id, "control"), { action });
export const answerPick = (id: string, answer: "approve" | "decline", at: number) => post(jobUrl(id, "node"), { answer, at });
export const releaseHold = (id: string) => post<{ state?: string }>(jobUrl(id, "release"));
export const cancelJob = (id: string) => post<{ state?: string }>(jobUrl(id, "cancel"));
export const resumeProject = (name: string) =>
  post(`/api/projects/${encodeURIComponent(name)}/control`, { action: "resume" });
export const controlMachine = (name: string, action: "pause" | "resume" | "check" | "check-internet") =>
  post(`/api/machines/${encodeURIComponent(name)}/control`, { action });
