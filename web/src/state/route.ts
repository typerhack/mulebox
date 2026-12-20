// The route the header's mark shows (lib/route.ts), from the machines panel (state/live.ts) and
// the Remote access page's read (state/remote.ts). Null while away mode is off: the mark is absent.

import type { RemoteRoute } from "../lib/route";
import { createStore } from "../lib/store";

export const routeStore = createStore<RemoteRoute | null>(null);
