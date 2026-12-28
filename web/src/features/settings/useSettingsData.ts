// What the open Settings window reads: the order rules, GitHub CI's modes, Docker mirrors, where jobs go, the Agents option
// (with the settings history, state/asks.ts) and every node's settings, as it opens and
// told as it changes while the page is in view (lib/watched.ts), keeping what the viewer has not saved. A
// node is read again too whenever its row changes: that is how the page hears it took a change,
// went away, was paused or upgraded, or started a job.

import { useEffect, useRef } from "react";

import { settingsUrl } from "../../lib/nodeSettings";
import { REREAD_MS } from "../../lib/turns";
import type { Machine } from "../../lib/types";
import { watched } from "../../lib/watched";
import { useAsksBody } from "../../state/asks";
import { barIconStore, loadBarIcon } from "../../state/barIcon";
import { loadGate } from "../../state/gateEdits";
import { lightStore, loadLight } from "../../state/lightEdits";
import { loadMirrors, mirrorsStore } from "../../state/mirrorEdits";
import { isReadingNode, readNode } from "../../state/nodeEdits";
import { isReading, loadRules } from "../../state/order";
import { loadPassword } from "../../state/password";
import { loadPlacement, placementStore } from "../../state/placementEdits";
import { loadTwoFactor } from "../../state/twoFactor";
import { refreshRetired } from "../../state/retired";

const rowOf = (m: Machine) => [m.name, m.settings_pending, m.slots, m.state, m.version, m.jobs.length].join("|");

// Each part's address and its way of reading, which leaves alone what is on its way to the server.
const READS: [string, (opening: boolean) => void][] = [
  ["/api/queue/rules", (opening) => { if (opening || !isReading()) void loadRules(); }],
  ["/api/password", () => void loadPassword()],
  ["/api/two-factor", () => void loadTwoFactor()],
  ["/api/bar-icon", (opening) => { if (opening || !barIconStore.get().busy) void loadBarIcon(); }],
  ["/api/light", (opening) => { if (opening || !lightStore.get().busy) void loadLight(); }],
  ["/api/mirrors", (opening) => { if (opening || !mirrorsStore.get().busy) void loadMirrors(); }],
  ["/api/placement", (opening) => { if (opening || !placementStore.get().busy) void loadPlacement(); }],
];

export function useSettingsData(machines: Machine[]): void {
  useAsksBody();
  useEffect(() => {
    void loadGate();
    void refreshRetired();
    const stops = READS.map(([address, load]) => watched(() => [address], load, REREAD_MS));
    return () => { for (const stop of stops) stop(); };
  }, []);
  const rows = machines.map(rowOf).join(" ");
  const had = useRef<string[]>(null);  // the rows as last seen: a node read as it opens needs no second read
  useEffect(() => {
    const now = rows.split(" ").filter(Boolean), before = had.current;
    had.current = now;
    if (before) for (const row of now) if (!before.includes(row)) void readNode(row.split("|")[0]);
  }, [rows]);
  const names = machines.map((m) => m.name).join(" ");
  useEffect(() => {
    const stops = names.split(" ").filter(Boolean).map((name) =>
      watched(() => [settingsUrl(name)], (opening) => { if (opening || !isReadingNode(name)) void readNode(name); }, REREAD_MS));
    return () => { for (const stop of stops) stop(); };
  }, [names]);
}
