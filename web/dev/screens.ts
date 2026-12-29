// The states in which the app has nothing to show (M36.7, src/features/screens/), for `npm run dev`:
// MULEBOX_MOCK_SCENE names one, or `/api/dev/screen?show=<name>` switches to it while the server runs (then
// load the page again). The `away-` ones need the server started in an `away` scene, as the page is told so
// when it is made. An unknown address (#/nothing) and job (#/job/nothing) need none of them. The servers'
// own screens are at /app/screens/<name>.html (dev/screenPages.tsx).

import type { ServerResponse } from "node:http";

type Said = Record<string, unknown>;
const away = (problem: string, problem_code: string | null, more: Said = {}): Said => ({ problem, problem_code, ...more });
const RELAY_404 = "through the relay: the relay answered 404: the node is not connected to the relay (away mode off on the node), or this device's token is not listed";
const STATES: Record<string, Said | "gone" | "fault"> = {
  "home-broken": {}, "home-gone": "gone", "home-updating": { standing: "updating" }, "home-off": { standing: "off" },
  "home-fault": "fault",
  "away-relay-off": away(RELAY_404, "remote.away_off", { relay: "off" }),
  "away-lock-shut": away("through the relay: away mode is off on the node", "remote.away_off"),
  "away-unreachable": away(RELAY_404, "remote.away_off"),
  "away-no-node": away(RELAY_404, "remote.away_off", { relay: "on" }),
  "away-no-relay": away("through the relay: could not connect", "relay.unreachable"),
  "away-entry-down": away("through the relay: the remote entry does not answer", "remote.entry_down"),
  "away-revoked": away("through the relay: this device was revoked", "remote.revoked"),
  "away-quiet": away("the node has gone quiet", null),
  "away-updating": away("the node ended the connection", null, { standing: "updating" }),
  "away-gone": "gone",
};
let shown = process.env.MULEBOX_MOCK_SCENE ?? "";
export const shownScreen = () => shown;
export const showScreen = (name: string) => { shown = name; };

// Whether the request was answered as a page with nothing to show has it.
export function screenAnswer(url: URL, res: ServerResponse, version: string): boolean {
  if (url.pathname === "/api/dev/screen") {
    shown = url.searchParams.get("show") ?? "";
    res.end(`${STATES[shown] ? shown : "none"}\n`);
    return true;
  }
  const state = STATES[shown];
  if (!state || !["/healthz", "/api/events", "/api/queue", "/api/machines"].includes(url.pathname)) return false;
  if (state === "fault") {
    if (url.pathname === "/api/events") { res.statusCode = 503; res.end("\n"); return true; }  // its queue is whole
    if (url.pathname !== "/api/queue") return false;
    res.setHeader("Content-Type", "application/json");
    res.end(JSON.stringify({ now: 0, running: [null], queued: [], recent: [] }));
  } else if (state === "gone") res.destroy();
  else if (url.pathname === "/healthz") {
    res.setHeader("Content-Type", "application/json");
    res.end(JSON.stringify({ ok: true, version, lan: false, sign_in: false, ...state }));
  } else {
    res.statusCode = 503;
    res.end("nothing to show\n");
  }
  return true;
}
