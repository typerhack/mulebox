// Says that a person is using the page, so the sign-in lasts (it ends after 7 days unused;
// mulebox/dashboard/sessions.py). The page asks the server all day by itself, which counts for
// nothing: only the pointer, a key or coming back to the tab does, told at most once an hour.

import { healthStore } from "./live";

const EVERY_MS = 3_600_000;
const SIGNS = ["pointermove", "pointerdown", "keydown"] as const;

export function startSeen(): () => void {
  let told = -Infinity;
  const seen = () => {
    if (document.hidden || !healthStore.get().sign_in || performance.now() - told < EVERY_MS) return;
    told = performance.now();
    void fetch("/seen", { method: "POST" }).catch(() => { told = -Infinity; });
  };
  for (const sign of SIGNS) document.addEventListener(sign, seen, { passive: true });
  document.addEventListener("visibilitychange", seen);
  return () => {
    for (const sign of SIGNS) document.removeEventListener(sign, seen);
    document.removeEventListener("visibilitychange", seen);
  };
}
