// The hash routes of the page: `#/` the queue, `#/machines`, `#/storage`, `#/history`, `#/stats`, `#/usage`, `#/retired`,
// `#/remote` (Remote access, opened from the header's route mark), `#/ask/<id>`, a dev machine's question on
// a page of its own (M36.5), and `#/job/<id>`; another address after `#/` is a page that is not there
// (features/screens/). A hash needs nothing from the server, so a reload stays where it was. A page
// may carry its own settings after `?`, as History does its filters (lib/history.ts).

import { useSyncExternalStore } from "react";

export type Route =
  | { page: "queue" } | { page: "machines" } | { page: "storage" } | { page: "history" } | { page: "stats" } | { page: "usage" } | { page: "retired" } | { page: "remote" } | { page: "missing" }
  | { page: "ask"; askId: string } | { page: "job"; jobId: string };

export function parseRoute(hash: string): Route {
  const path = hash.replace(/^#\/?/, "").split("?")[0];
  if (path.startsWith("job/")) {
    let jobId = path.slice(4);
    try { jobId = decodeURIComponent(jobId); } catch { /* a broken escape: use it as typed */ }
    return jobId ? { page: "job", jobId } : { page: "missing" };
  }
  if (/^ask\/ask-(?:\d|[a-f]){12}$/.test(path)) return { page: "ask", askId: path.slice(4) };
  for (const page of ["machines", "storage", "history", "stats", "usage", "retired", "remote"] as const) {
    if (path === page || path.startsWith(`${page}/`)) return { page };
  }
  // `#/settings/password` opens a window over the queue (App.tsx); a hash with no `/` is a place on the page.
  return path && hash.startsWith("#/") && path !== "settings/password" ? { page: "missing" } : { page: "queue" };
}

const subscribe = (listener: () => void) => {
  window.addEventListener("hashchange", listener);
  return () => window.removeEventListener("hashchange", listener);
};

// The hash as it is now, for a page that reads its own settings from it.
export const useHash = (): string => useSyncExternalStore(subscribe, () => window.location.hash);

export const useRoute = (): Route => parseRoute(useHash());

export const go = (hash: string) => { window.location.hash = hash; };
