// What the open Settings window reads: the order rules, GitHub CI's modes, Docker mirrors, where jobs go, the Agents option
// (with the settings history, state/asks.ts) and every node's settings, once as it opens and
// again every few seconds while the page is in view, keeping what the viewer has not saved. A
// node is read again too whenever its row changes: that is how the page hears it took a change,
// went away, was paused or upgraded, or started a job.

import { useEffect } from "react";

import { REREAD_MS } from "../../lib/turns";
import type { Machine } from "../../lib/types";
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

export function useSettingsData(machines: Machine[]): void {
  useAsksBody();
  useEffect(() => { void loadRules(); void loadGate(); void loadLight(); void loadMirrors(); void loadPlacement(); void loadPassword(); void loadTwoFactor(); void loadBarIcon(); void refreshRetired(); }, []);
  const rows = machines.map(rowOf).join(" ");
  useEffect(() => {
    for (const row of rows.split(" ").filter(Boolean)) void readNode(row.split("|")[0]);
  }, [rows]);
  const names = machines.map((m) => m.name).join(" ");
  useEffect(() => {
    const timer = setInterval(() => {
      if (document.hidden) return;
      if (!isReading()) void loadRules();
      void loadPassword();
      void loadTwoFactor();
      if (!barIconStore.get().busy) void loadBarIcon();
      if (!lightStore.get().busy) void loadLight();
      if (!mirrorsStore.get().busy) void loadMirrors();
      if (!placementStore.get().busy) void loadPlacement();
      for (const name of names.split(" ").filter(Boolean)) if (!isReadingNode(name)) void readNode(name);
    }, REREAD_MS);
    return () => clearInterval(timer);
  }, [names]);
}
