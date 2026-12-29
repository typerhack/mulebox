// How the node is reached from away, for the header's route mark (M27.10, mark 1: words in the
// bar). The machines panel carries it (`route`, dashboard/remote_route.py), and state/live.ts
// puts it in `routeStore` (state/route.ts); the Remote access page's own read does too. Away
// mode off is `off`: a quiet icon with no words, the door to the page's settings and logs (the
// owner, 2026-12-21, in place of nothing). A node with no gateway has no route: null, nothing.

import { clockTime } from "./format";

// nodes: away mode is off and the relay is held for the owner's nodes in other places (M27.11)
export type RouteState = "off" | "away" | "nodes" | "connecting" | "unreachable" | "unknown";
export interface RemoteRoute {
  state: RouteState;          // away: away mode is on and the relay is connected
  until?: number | null;      // when away mode ends, in seconds
  always?: boolean;           // no end: always connected (M36.2)
  count?: number;             // with several relays on: how many (M36.4)
  lost?: number;              // and how many of them do not answer
  trust_soon?: TrustSoon[];   // pairings that end within two weeks (features/remote/trustNotices.tsx)
}

// `unused`: it ends because the machine was not used from away; else at the most a pairing lasts.
export interface TrustSoon { name: string; ends: number; unused?: boolean }

export type RouteLook = "calm" | "warning" | "quiet";
export interface RouteWords { long: string; short: string; look: RouteLook }

// The whole sentence for a wide bar and the tooltip, and one word for a narrower one.
export function routeWords(route: RemoteRoute): RouteWords {
  if (route.count && route.count > 1 && route.state !== "unknown") {
    const { count, lost = 0 } = route;
    if (lost) return { long: lost === count ? `${count} relays on, none reached` : `${count} relays on, ${lost} not reached`, short: `${lost} of ${count} lost`, look: "warning" };
    if (route.state === "nodes") return { long: `Remote access off, nodes in other places let in through ${count} relays`, short: "", look: "quiet" };
    return { long: `${count} relays on`, short: `${count} on`, look: route.state === "connecting" ? "quiet" : "calm" };
  }
  switch (route.state) {
    case "off": return { long: "Remote access off", short: "", look: "quiet" };
    case "nodes": return { long: "Remote access off, nodes in other places let in", short: "", look: "quiet" };
    case "away": return route.always ? { long: "Always connected", short: "Connected", look: "calm" } : route.until ? { long: `Away until ${clockTime(route.until)}`, short: clockTime(route.until), look: "calm" }
      : { long: "Away mode on", short: "Away", look: "calm" };
    case "connecting": return { long: "Connecting", short: "Connecting", look: "quiet" };
    case "unreachable": return { long: "Relay unreachable", short: "Unreachable", look: "warning" };
    default: return { long: "Relay status unknown", short: "Unknown", look: "quiet" };
  }
}
