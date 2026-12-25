// The Password category's data and acts (features/password/): `GET /api/password` while the
// Settings window is open, which form is open, and each act sent on its own, applied at once.
// What is typed stays in the form's own state, is sent once, and is never kept here.

import { ApiError, actionToken, getJson, post, problemText } from "../lib/api";
import { others, type Act, type PasswordAsk, type PasswordBody, type Proof, type Refusal } from "../lib/password";
import { createStore, useStore } from "../lib/store";
import { applied } from "./applied";
import { useMachines } from "./live";
import { openStore, markRef, say } from "./notices";
import { openSettings, settingsStore } from "./settings";

export const passwordStore = createStore<{ body: PasswordBody | null; problem: string | null }>({ body: null, problem: null });
export const usePassword = () => useStore(passwordStore);

export async function loadPassword(): Promise<void> {
  try {
    passwordStore.set({ body: await getJson<PasswordBody>("/api/password"), problem: null });
  } catch (failure) {
    passwordStore.set((had) => ({ ...had, problem: problemText(failure) }));
  }
}

// The open form; "asked" is an agent's ask or a link, which opens Set or Change, whichever fits.
export interface OpenForm { act: Act | "asked"; ask?: PasswordAsk }
export const formStore = createStore<OpenForm | null>(null);

// Leaving the category or the window drops the form, and with it what was typed.
settingsStore.subscribe(() => { if (settingsStore.get().at?.cat !== "password" && formStore.get()) formStore.set(null); });

const answeredStore = createStore<number>(0);   // the ask answered here, until the node says so too
export function usePasswordAsk(): PasswordAsk | null {
  const answered = useStore(answeredStore), ask = useMachines()?.password_ask ?? null;
  return ask && ask.asked_at > answered ? ask : null;
}

export function openPassword(ask?: PasswordAsk) {
  formStore.set({ act: "asked", ask });
  openStore.set(false);
  openSettings({ cat: "password" }, markRef.current);
}

export function refusal(failure: unknown): Refusal {
  const text = problemText(failure);
  if (failure instanceof ApiError && failure.status === 409) {
    try { return { wait_s: 0, ...JSON.parse(text) as Partial<Refusal> } as Refusal; } catch { /* plain words */ }
  }
  return { error: "", message: text, wait_s: 0 };
}

// Null when done; the page is then signed in anew where it has to be, so it asks its token again.
async function act(url: string, body: unknown, said: (ended: number) => { head: string; rest?: string }, ask?: PasswordAsk): Promise<Refusal | null> {
  try {
    const { ended } = await post<{ ended: number }>(url, body);
    if (ask) answeredStore.set(ask.asked_at);
    formStore.set(null);
    say(said(ended));
    if (!url.endsWith("/sign-out")) applied("Saved on the node.");
    await actionToken(true);
    await loadPassword();
    return null;
  } catch (failure) { return refusal(failure); }
}
const were = (count: number) => `${others(count)} ${count === 1 ? "was" : "were"} signed out.`;

export const setPassword = (password: string, code: string, ask?: PasswordAsk) => act("/api/password", { password, code },
  () => ({ head: "Password set.", rest: "This browser stays signed in; every other device is asked for it." }), ask);
export const changePassword = (password: string, proof: Proof, ask?: PasswordAsk) => act("/api/password", { password, ...proof },
  (ended) => ({ head: "Password changed.", rest: ended ? were(ended) : "This browser stays signed in." }), ask);
export const removePassword = (proof: Proof) => act("/api/password/remove", proof,
  () => ({ head: "Password removed.", rest: "The dashboard is open to your network again." }));
export const signOutOthers = () => act("/api/password/sign-out", {},
  (ended) => ({ head: ended ? `Signed out ${others(ended)}.` : "No other browser was signed in.", rest: "This one stays as it is." }));

export async function notNow(ask: PasswordAsk): Promise<string | null> {
  try {
    await post("/api/password/not-now", {});
    answeredStore.set(ask.asked_at);
    return null;
  } catch (failure) { return refusal(failure).message; }
}
