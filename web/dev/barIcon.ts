// Each machine's icon in its desktop's bar, for the stand-in API: MULEBOX_MOCK_ICON is `mixed` (the
// default), `none`, `all`, `server` (no machine heard) or `fails` (the switches are refused). A
// switch takes a second, as a real one does.

import type { BarIconBody, IconRow } from "../src/lib/barIcon";

const WHICH = process.env.MULEBOX_MOCK_ICON ?? "mixed", now = () => Date.now() / 1000;
const row = (name: string, state: IconRow["state"], more: Partial<IconRow> = {}): IconRow =>
  ({ name, node: false, here: false, os: "linux", state, notify: false, version: "1.192.0", seen_at: now() - 720, ...more });
const here = (state: IconRow["state"], notify = false) => row("build-1", state, { node: true, here: true, notify });
const mac = (state: IconRow["state"]) => row("mac-1", state, { os: "macos", notify: null });
const MACHINES: Record<string, IconRow[]> = {
  none: [here("none"), row("build-2", "none", { node: true }), mac("none"), row("alice-desk", "none")],
  mixed: [here("on"), row("build-2", "for-good", { node: true }), mac("none"), row("alice-laptop", "until-login", { seen_at: now() - 86400 }),
          row("alice-desk", "unknown", { os: null, notify: null, version: "1.180.0", seen_at: now() - 86400 * 6 })],
  all: [here("on", true), row("build-2", "on", { node: true }), mac("on"), row("alice-laptop", "on", { notify: true })],
  server: [],
};
const machines = MACHINES[WHICH] ?? MACHINES.mixed;

let showCount = false;

export const barIconBody = (editable: boolean): BarIconBody => ({ here: "build-1", machines, show_count: showCount, editable, now: now() });

export async function barIconPost(said: { icon?: boolean; notify?: boolean; show_count?: boolean }): Promise<BarIconBody | string> {
  await new Promise((done) => { setTimeout(done, 1000); });
  if (WHICH === "fails") return "the user's systemd does not answer: is somebody logged in to this machine's desktop?\n";
  const mine = machines.find((one) => one.here);
  if (typeof said.show_count === "boolean") showCount = said.show_count;
  if (mine && typeof said.icon === "boolean") mine.state = said.icon ? "on" : "for-good";
  if (mine && typeof said.notify === "boolean") mine.notify = said.notify;
  return barIconBody(true);
}
