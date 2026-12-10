// The route the header's mark shows (lib/route.ts). Null until the node reports one (M27.10):
// nothing sets it yet, so the mark is absent.

import type { RemoteRoute } from "../lib/route";
import { createStore } from "../lib/store";

export const routeStore = createStore<RemoteRoute | null>(null);
