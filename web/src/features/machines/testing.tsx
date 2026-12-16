// What the tests of a node's settings share: a machine's row, the server's answer, and the
// Settings window opened from the row's button, at Nodes of that node.

import { fireEvent, render, screen } from "@testing-library/react";
import { useLayoutEffect } from "react";

import type { NodeSettings } from "../../lib/nodeSettings";
import type { Machine } from "../../lib/types";
import { machinesStore } from "../../state/live";
import { TipProvider } from "../../ui/Tip";
import { SettingsHost } from "../settings/SettingsWindow";
import { NodeSettingsButton } from "./NodeSettingsButton";

export const machine = (more: Partial<Machine> = {}): Machine =>
  ({ name: "build-2", state: "available", slots: 2, free_slots: 2, capabilities: ["docker"], jobs: [], cores: 16,
     version: "1.16.2", priority: "normal", settings_pending: false, ...more });
export const view = (more: Partial<NodeSettings> = {}): NodeSettings => ({
  worker: "build-2", online: true, draining: false, version: "1.16.2", running: 0, applies: true,
  current: { slots: 2, priority: "normal" }, pending: null, pending_since: null, error: null,
  suggested: { slots: 4, reason: "16 cores and 34.4 GB of memory, at about 4 cores and 6 GB a job" },
  choices: { slots: { min: 1, max: 64 }, priority: ["preferred", "normal", "fallback"] }, editable: true, ...more,
});
export { reply } from "../../lib/heldServer.testing";

// The live stream's machines panel, holding the row shown, as the page's stream would.
function Feed({ shown }: { shown: Machine }) {
  useLayoutEffect(() => { machinesStore.set({ machines: [shown], total: 1, online: 1, free_slots: shown.free_slots }); }, [shown]);
  return null;
}

export const row = (shown: Machine) => (
  <TipProvider><Feed shown={shown} /><NodeSettingsButton machine={shown} /><SettingsHost /></TipProvider>
);

export async function open(shown = machine()) {
  const made = render(row(shown));
  fireEvent.click(screen.getByRole("button", { name: "Settings of build-2" }));
  await screen.findByRole("region", { name: "Slots" });
  return made;
}
export const cell = (name: string, label: string) =>
  screen.getByRole("region", { name }).querySelector(`[data-label="${label}"]`)?.textContent;
