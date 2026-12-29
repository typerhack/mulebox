// Whether this page is served by the dev machine itself, away from home (M27.22; mulebox/dashboard/away/):
// that server writes `data-away` on <html>, with the node and this dev machine's name there. The page
// then shows the queue, the machines and the history, follows a job, cancels the jobs this machine sent,
// and has a Remote access page of this machine's own (M36).
// Everything else is the owner's at home, and is not drawn rather than drawn and refused.

export interface Away { node: string; device: string | null }

export function away(): Away | null {
  const said = document.documentElement.dataset.away;
  if (!said) return null;
  try {
    const { node, device } = JSON.parse(said) as Partial<Away>;
    return { node: node || "the node", device: device ?? null };
  } catch {
    return { node: "the node", device: null };
  }
}

// The page's key: every fact needs it beside the browser's cookie, as a browser sends 127.0.0.1's cookies to
// every port there and this storage to none (mulebox/dashboard/away/door.py). It comes once after the # of the
// address, which no server is sent, and is taken out of it before anything reads the route (main.tsx).
const KEY = "mulebox.away.key";

export function takeKey(): void {
  if (!away()) return;
  const said = new URLSearchParams(location.hash.slice(1));
  const key = said.get("key"), job = said.get("job"), ask = said.get("ask"), view = said.get("view");
  if (!key) return;
  localStorage.setItem(KEY, key);
  if (ask) return history.replaceState(null, "", `/#/ask/${encodeURIComponent(ask)}`);
  history.replaceState(null, "", job ? `/#/job/${encodeURIComponent(job)}` : view === "remote" ? "/#/remote" : "/");
}

export const awayKey = () => (away() ? localStorage.getItem(KEY) : null);

// An address of this server's with the key, away from home; at home as it is.
export function keyed(url: string): string {
  const key = awayKey();
  return key ? `${url}${url.includes("?") ? "&" : "?"}key=${encodeURIComponent(key)}` : url;
}

takeKey();

export const AWAY_VIEWS = new Set(["queue", "machines", "history", "job", "remote"]);
