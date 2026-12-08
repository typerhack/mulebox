// Whether a media query matches now, following it as the window changes. `fallback` is the
// answer where the browser has no matchMedia (a test's document).

import { useSyncExternalStore } from "react";

export function useMedia(query: string, fallback: boolean): boolean {
  return useSyncExternalStore(
    (changed) => {
      const list = window.matchMedia?.(query);
      list?.addEventListener("change", changed);
      return () => list?.removeEventListener("change", changed);
    },
    () => window.matchMedia?.(query).matches ?? fallback,
  );
}
