// How the node is reached from away, for the header's route mark (M27.10, mark 1: words in the
// bar). The node does not report this yet (docs/phases.md, M27.10 lists what it lacks), so
// nothing fills `routeStore` (state/route.ts) and the mark shows nothing; this is the shape the
// mark reads once it does. Remote access off is no route at all: null.

import { clockTime } from "./format";

export type RouteState = "away" | "connecting" | "unreachable" | "unknown";
export interface RemoteRoute {
  state: RouteState;          // away: away mode is on and the relay is connected
  until?: number | null;      // when away mode ends, in seconds
}

export type RouteLook = "calm" | "warning" | "quiet";
export interface RouteWords { long: string; short: string; look: RouteLook }

// The whole sentence for a wide bar and the tooltip, and one word for a narrower one.
export function routeWords(route: RemoteRoute): RouteWords {
  switch (route.state) {
    case "away": return route.until ? { long: `Away until ${clockTime(route.until)}`, short: clockTime(route.until), look: "calm" }
      : { long: "Away mode on", short: "Away", look: "calm" };
    case "connecting": return { long: "Relay connecting", short: "Connecting", look: "quiet" };
    case "unreachable": return { long: "Relay unreachable", short: "Unreachable", look: "warning" };
    default: return { long: "Relay status unknown", short: "Unknown", look: "quiet" };
  }
}
