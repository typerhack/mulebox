// The internet mark's own state (features/internet/): whether its panel is open (the mark and
// a notice's "What was checked" open it), and what each node said last, so the page says once
// when the internet is back: a toast, and a line under "Done lately" with how long it was out.

import { duration } from "../lib/format";
import { internetOf, type NetState } from "../lib/internet";
import { createStore } from "../lib/store";
import type { Machine } from "../lib/types";
import { markRef, openStore, say } from "./notices";
import { openSettings } from "./settings";

export const netOpenStore = createStore(false);
export const netMarkRef: { current: HTMLButtonElement | null } = { current: null };

interface Seen { state: NetState; since: number | null }
let seen = new Map<string, Seen>();

// Each time the machines change: a node that had no internet, or only partly, and reaches it
// all again is said once. A node that goes offline or stale is forgotten, so nothing is said
// for a return the page did not see.
export function noteInternet(machines: Machine[]) {
  const next = new Map<string, Seen>();
  for (const m of machines) {
    const net = internetOf(m);
    if (!net || net.stale || net.state === "unknown") continue;
    const before = seen.get(m.name);
    if (before && before.state !== "connected" && net.state === "connected") {
      const out = before.since && net.since && net.since > before.since ? ` It was out for ${duration(net.since - before.since)}.` : "";
      say({ head: `${m.name} reaches the internet again.`, rest: out.trim() || undefined }, { keep: true });
    }
    const trouble = before && before.state !== "connected";   // partly then out is one outage, from its start
    next.set(m.name, { state: net.state, since: net.state !== "connected" && trouble ? before.since : net.since });
  }
  seen = next;
}

// The way to the Docker mirrors (Settings, M16.17) from a partial outage with Docker Hub out:
// the panel it is pressed in closes, and the focus comes back to that panel's mark.
export function openMirrors(from: "notices" | "internet") {
  const back = from === "notices" ? markRef.current : netMarkRef.current;
  openStore.set(false);
  netOpenStore.set(false);
  openSettings({ cat: "mirrors" }, back);
}

export const resetInternet = () => { seen = new Map(); netOpenStore.set(false); };
