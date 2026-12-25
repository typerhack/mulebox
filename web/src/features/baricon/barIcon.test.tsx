// The Bar icon category (M31.6): every state with its one command, the node's own switches, what a
// refusal keeps, and the foot, which has no Save here and says Saved.

import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { tokenStore } from "../../lib/api";
import { barIconWords, type BarIconBody, type IconRow } from "../../lib/barIcon";
import { reply } from "../../lib/heldServer.testing";
import { otherReads } from "../../lib/otherReads.testing";
import { appliedStore } from "../../state/applied";
import { EMPTY_BAR_ICON, barIconStore } from "../../state/barIcon";
import { EMPTY_SETTINGS, openSettings, settingsStore } from "../../state/settings";
import { node, page } from "../settings/testing";

const row = (name: string, state: IconRow["state"], more: Partial<IconRow> = {}): IconRow =>
  ({ name, node: false, here: false, os: "linux", state, notify: false, version: "1.192.0", seen_at: 999_280, ...more });
const HERE = { node: true, here: true };
const of = (...machines: IconRow[]): BarIconBody => ({ here: "build-1", machines, show_count: false, editable: true, now: 1_000_000 });
let body: BarIconBody, sent: unknown[], answer: () => Promise<Response>;

beforeEach(() => {
  sent = [];
  answer = () => reply(body);
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    if (init?.method === "POST") { sent.push([url, JSON.parse(String(init.body))]); return answer(); }
    return url === "/api/bar-icon" ? reply(body) : otherReads(url) ?? reply("no", 404);
  }));
});
afterEach(() => {
  cleanup();
  settingsStore.set(EMPTY_SETTINGS); barIconStore.set(EMPTY_BAR_ICON); appliedStore.set(null); tokenStore.set(undefined); vi.unstubAllGlobals();
});

async function open(...machines: IconRow[]) {
  body = of(...machines);
  page([node("build-1")]);
  openSettings({ cat: "icon" });
  await screen.findByText(/^(In the bar on|The icon is|No machine)/);
}
const line = (name: string) => screen.getAllByRole("listitem").find((item) => item.querySelector("b")?.textContent === name)!;

test("each machine says where its icon stands and the one command for it, named with the machine", async () => {
  await open(row("build-1", "on", HERE), row("build-2", "for-good", { node: true }), row("mac-1", "none", { os: "macos", notify: null }),
             row("alice-laptop", "until-login"), row("alice-desk", "unknown", { os: null, notify: null, version: "1.180.0" }));
  expect(screen.getByText("In the bar on 1 of 5 machines.")).toBeTruthy();
  for (const [name, state, says, command] of [
    ["build-2", "Hidden for good", "To bring it back, on build-2 run", "mulebox tray show"],
    ["mac-1", "Not installed", "On mac-1, run", "mulebox tray install"],
    ["alice-laptop", "Hidden until the next login", "Sooner, on alice-laptop run", "mulebox tray show"],
    ["alice-desk", "Not known", "Its mulebox, 1.180.0, cannot say. Upgrade mulebox on alice-desk, then run", "mulebox tray install"]]) {
    const said = line(name);
    expect(said.textContent).toContain(state);
    expect(said.textContent).toContain(says);
    expect(said.querySelector("code")?.textContent).toBe(command);
    expect(within(said).getByRole("button", { name: `Copy the command to run on ${name}` })).toBeTruthy();
    expect(within(said).queryByRole("switch")).toBeNull();
  }
  expect(line("mac-1").textContent).toContain("Dev machine, macOS. Last heard 12 min ago");
  expect(screen.getByRole("button", { name: "Copy the sentence" })).toBeTruthy();
});

test("with the icon nowhere the box says so, with the command and the agent", async () => {
  await open(row("build-1", "none", HERE), row("mac-1", "none", { os: "macos", notify: null }));
  const box = screen.getByText("The icon is not installed on any machine.").closest("div")!;
  expect(box.textContent).toContain("switch it on for build-1 here, run mulebox tray install on a machine yourself, or ask your coding agent there");
});

test("the node's own switches apply at once, and the foot says Saved with no Save button", async () => {
  await open(row("build-1", "none", HERE));
  const dialog = screen.getByRole("dialog", { name: "Settings" });
  expect(within(dialog).queryByRole("button", { name: "Save" })).toBeNull();
  expect(dialog.textContent).toContain("A switch here applies at once.");
  expect(screen.queryByRole("switch", { name: "Notifications" })).toBeNull();
  body = of(row("build-1", "on", HERE));
  fireEvent.click(screen.getByRole("switch", { name: "Show the icon" }));
  expect(screen.getByRole("switch", { name: "Show the icon" }).hasAttribute("disabled")).toBe(true);
  await screen.findByText("Saved on build-1.");
  fireEvent.click(screen.getByRole("switch", { name: "Notifications" }));
  await waitFor(() => expect(sent).toEqual([["/api/bar-icon", { icon: true }], ["/api/bar-icon", { notify: true }]]));
});

test("a refusal is said in the row and nothing is called saved", async () => {
  await open(row("build-1", "for-good", HERE));
  answer = () => reply("no systemd here", 409);
  fireEvent.click(screen.getByRole("switch", { name: "Show the icon" }));
  expect((await screen.findByRole("alert")).textContent).toBe("no systemd here");
  expect(screen.getByRole("switch", { name: "Show the icon" }).getAttribute("aria-checked")).toBe("false");
  expect(screen.queryByText(/^Saved/)).toBeNull();
});

test("the number beside every icon is one switch, off at first, and a refusal is said with it", async () => {
  await open(row("mac-1", "on", { os: "macos", notify: null }));
  const count = () => screen.getByRole("switch", { name: "Show how many jobs are running" });
  expect(count().getAttribute("aria-checked")).toBe("false");
  body = { ...body, show_count: true };
  fireEvent.click(count());
  await screen.findByText("Saved for every machine's icon.");
  expect([sent, count().getAttribute("aria-checked")]).toEqual([[["/api/bar-icon", { show_count: true }]], "true"]);
  answer = () => reply("the coordinator does not answer", 502);
  fireEvent.click(count());
  expect((await screen.findByRole("alert")).textContent).toContain("does not answer");
  expect(count().getAttribute("aria-checked")).toBe("true");
});

test.each(["number", "count", "slots", "jobs"])("the search finds it by %s", async (typed) => {
  await open(row("build-1", "on", HERE));
  fireEvent.change(screen.getByRole("searchbox"), { target: { value: typed } });
  expect(screen.getByRole("radiogroup", { name: "Show how many jobs are running" })).toBeTruthy();
});

test("the list's words", () => {
  const on = row("a", "on"), off = row("b", "none");
  expect([of(on, off), of(on, on), of(on), of(off), of(row("a", "for-good")), of(row("a", "unknown")), of()].map(barIconWords)).toEqual(
    ["On 1 of 2 machines", "On all 2 machines", "On a", "Not installed", "Hidden", "Not known", "No desktop heard yet"]);
  expect(barIconWords(null)).toBe("Reading");
});

test("the sum never says hidden or not installed of an icon that stopped or is not known", async () => {
  await open(row("mac-1", "unknown"), row("alice-laptop", "none"));
  expect(screen.getByText("The icon is in no bar that mulebox knows of.")).toBeTruthy();
  cleanup();
  await open(row("mac-1", "stopped"), row("alice-laptop", "for-good"));
  expect(screen.getByText("The icon is in no bar right now.")).toBeTruthy();
  expect(barIconWords(body)).toBe("Not running");
  expect(barIconWords(of(row("mac-1", "unknown")))).toBe("Not known");
});
