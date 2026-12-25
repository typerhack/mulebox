// What was just changed in the Settings window by a control that applies at once, in the foot's words
// ("Saved in this browser."), so nobody looks for a Save that is not needed. Leaving the category
// or the window takes it back.

import { createStore } from "../lib/store";
import { settingsStore } from "./settings";

export const appliedStore = createStore<string | null>(null);
export const forgetApplied = () => { if (appliedStore.get() !== null) appliedStore.set(null); };

export function applied(text: string) {
  if (settingsStore.get().at) appliedStore.set(text);
}

let at = settingsStore.get().at?.cat;
settingsStore.subscribe(() => {
  const now = settingsStore.get().at?.cat;
  if (now !== at) forgetApplied();
  at = now;
});
