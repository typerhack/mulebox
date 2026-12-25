// The 2FA category's data and its two steps (features/twofactor/): `GET /api/two-factor` while the
// Settings window is open, the one-time key, and the first code. The secret stays in the pane's
// own state while it is shown, and is never kept here.

import { getJson, post, problemText } from "../lib/api";
import { createStore, useStore } from "../lib/store";
import type { Shown, TwoFactorBody } from "../lib/twoFactor";
import { applied } from "./applied";
import { say } from "./notices";
import { loadPassword, refusal } from "./password";
import { goTo, settingsStore } from "./settings";

export const twoFactorStore = createStore<{ body: TwoFactorBody | null; problem: string | null }>({ body: null, problem: null });
export const useTwoFactor = () => useStore(twoFactorStore);

// Whether the owner came here from Password, which then gets a way back once 2FA is on.
export const cameStore = createStore<boolean>(false);
settingsStore.subscribe(() => { if (settingsStore.get().at?.cat !== "twofactor" && cameStore.get()) cameStore.set(false); });
export function setUpFromPassword() {
  goTo({ cat: "twofactor" });
  cameStore.set(true);
}

export async function loadTwoFactor(): Promise<void> {
  const before = twoFactorStore.get().body?.state;
  try {
    const body = await getJson<TwoFactorBody>("/api/two-factor");
    twoFactorStore.set({ body, problem: null });
    if (before && before !== "on" && body.state === "on") void loadPassword();
  } catch (failure) {
    twoFactorStore.set((had) => ({ ...had, problem: problemText(failure) }));
  }
}

export async function showSecret(key: string): Promise<Shown | { error: string; message: string }> {
  try {
    const shown = await post<Shown>("/api/two-factor/begin", { key });
    await loadTwoFactor();  // the pane shows a secret only while its key is the one waiting
    return shown;
  }
  catch (failure) {
    void loadTwoFactor();
    return refusal(failure);
  }
}

export async function turnOn(key: string, code: string): Promise<{ error: string; message: string } | null> {
  try { await post("/api/two-factor/finish", { key, code }); }
  catch (failure) { return refusal(failure); }
  say({ head: "2FA is on.", rest: "The new entry in your app gives the codes." });
  applied("Saved on the node.");
  await loadTwoFactor();
  return null;
}
