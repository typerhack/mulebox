// Fresh data in the Settings window (M16.23): each state of a copy in words, the switch that waits
// for Save, Fetch now that does not, and what a page with nothing or an older node says.

import { act, cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { tokenStore } from "../../lib/api";
import { entry as historyEntry } from "../../lib/asksText";
import type { Change } from "../../lib/asks";
import { counts, entriesOf, freshWords, sentence, span, stateOf, type FreshRow } from "../../lib/freshData";
import { EMPTY_FRESH, freshStore, withAsked } from "../../state/freshEdits";
import { machinesStore } from "../../state/live";
import { closeSettings, openSettings } from "../../state/settings";
import { discardAll } from "../../state/settingsSave";
import { node, page, serve } from "../settings/testing";

const H = 3600, NOW = 1_800_000_000;
const row = (more: Partial<FreshRow> = {}, now = NOW): FreshRow => ({
  project: "example-app", name: "trivy", fetch: "trivy --download-db-only", every_s: 6 * H, max_age_s: 24 * H, copy_at: now - 2 * H,
  size: 612e6, took_s: 220, due_at: now + 4 * H, used_at: now - 60, failed: null, fetching_since: null, asked: false, ...more });
const failed = { at: NOW - 600, tries: 3, why: "connection reset" };
const says = (one: FreshRow, off = false, online = true) => {
  const [found] = entriesOf([node("build-1", { fresh_data: [one], state: online ? "available" : "offline", last_seen: NOW - 9000 })], new Set(off ? ["example-app/trivy"] : []), NOW);
  const { bold, rest, why } = sentence(found.copies[0], NOW);
  return `${bold} ${rest} ${why ?? ""}`;
};

afterEach(() => {
  act(() => { closeSettings(); discardAll(); });
  cleanup();
  vi.unstubAllGlobals();
  tokenStore.set(undefined);
  machinesStore.set(null);
  freshStore.set(EMPTY_FRESH);
});

describe("a copy's state", () => {
  it("is the worst thing true of it, and an offline node's is not known", () => {
    expect(stateOf(row(), false, true, NOW)).toBe("fresh");
    expect(stateOf(row({ due_at: NOW - 1 }), false, true, NOW)).toBe("waiting");
    expect(stateOf(row({ failed }), false, true, NOW)).toBe("failed");
    expect(stateOf(row({ failed, copy_at: NOW - 25 * H }), false, true, NOW)).toBe("old");
    expect(stateOf(row({ copy_at: null }), false, true, NOW)).toBe("none");
    expect(stateOf(row({ copy_at: null, failed }), false, true, NOW)).toBe("failed");
    expect(stateOf(row({ fetching_since: NOW - 5 }), true, true, NOW)).toBe("fetching");
    expect(stateOf(row({ copy_at: NOW - 25 * H }), true, true, NOW)).toBe("off");
    expect(stateOf(row(), false, false, NOW)).toBe("offline");
  });

  it("says which copy runs read and what the node does next", () => {
    expect(says(row())).toContain("Fetches again in 4h.");
    expect(says(row({ failed, due_at: NOW + 1200 }))).toMatch(/last fetch failed .*, 3 times in a row\. Runs still read the copy from .*Tries again in 20m\. connection reset/);
    expect(says(row({ failed, copy_at: null }))).toContain("There is no copy yet.");
    expect(says(row({ copy_at: NOW - 33 * H }))).toContain("the project allows 1d. Each run fetches it itself");
    expect(says(row(), true)).toContain("Runs read this copy for 22h more");
    expect(says(row({ copy_at: NOW - 33 * H }), true)).toContain("too old to use");
    expect(says(row({ copy_at: NOW - 33 * H, fetching_since: NOW - 130 }))).toContain("waits for it");
    expect(says(row(), false, false)).toContain("build-1 is offline. As last heard");
  });

  it("is counted by copy, the worst first, and summed up for the list", () => {
    const machines = [node("build-1", { fresh_data: [row({ copy_at: NOW - 33 * H }), row({ name: "clamav" })] }), node("build-2", { fresh_data: [row()] })];
    const entries = entriesOf(machines, new Set(), NOW);
    expect(entries.map((entry) => [entry.name, entry.copies.length])).toEqual([["clamav", 1], ["trivy", 2]]);
    expect(counts(entries)).toEqual([["old", 1], ["fresh", 2]]);
    expect(freshWords(machines, new Set(), NOW)).toBe("2 kept fresh, 1 needs a look");
    expect(freshWords([node("build-1", { fresh_data: [] })], new Set(), NOW)).toBe("Nothing kept fresh");
    expect([span(59), span(6 * H), span(31 * H), span(7 * 24 * H), span(2 * H + 600)]).toEqual(["under a minute", "6h", "1d 7h", "7d", "2h 10m"]);
  });

  it("shows a press of Fetch now until the node answers it", () => {
    const shown = (one: FreshRow, now = NOW) => withAsked([node("build-1", { fresh_data: [one] })], { "build-1 example-app/trivy": NOW - 10 }, now)[0].fresh_data?.[0].asked;
    expect(shown(row())).toBe(true);
    expect(shown(row({ copy_at: NOW - 1 }))).toBe(false);
    expect(shown(row({ failed: { ...failed, at: NOW - 1 } }))).toBe(false);
    expect(shown(row(), NOW + 200)).toBe(false);
  });

  it("has the switch in the settings history in words", () => {
    const change = { id: "1", node: null, setting: "example-org__api/trivy", old: true, new: false, how: "data", asked: null, by: "the dashboard", at: NOW } as unknown as Change;
    expect(historyEntry(change)).toMatchObject({ title: "Fresh data, example-org/api/trivy: turned off.", confirm: "Changed on the dashboard." });
  });
});

describe("the Fresh data category", () => {
  const live = () => row({}, Date.now() / 1000);
  function open(rows: FreshRow[] | null = [live()], refuse: Record<string, [number, string]> = {}) {
    tokenStore.set("tok");
    const sent = serve(refuse);
    page([node("build-1", { fresh_data: rows })]);
    act(() => openSettings({ cat: "data" }));
    return sent;
  }
  const ours = (sent: { url: string; body: unknown }[]) => sent.filter((one) => one.url === "/api/fresh-data").map((one) => one.body);

  it("switches an entry off with the window's Save, not before", async () => {
    const sent = open();
    const toggle = screen.getByRole("switch", { name: "trivy" });
    fireEvent.click(toggle);
    expect(toggle.getAttribute("aria-checked")).toBe("false");
    expect(ours(sent)).toEqual([]);
    expect(screen.getByText("Fresh data", { selector: "p span" , exact: false }).textContent).toContain("Unsaved changes");
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(ours(sent)).toEqual([{ action: "off", project: "example-app", name: "trivy" }]));
  });

  it("asks a node to fetch at once, and says why when it is refused", async () => {
    const sent = open([live()], { "/api/fresh-data": [409, "build-1 is offline"] });
    fireEvent.click(screen.getByRole("button", { name: "Fetch trivy now on build-1" }));
    expect(ours(await waitFor(() => { expect(ours(sent)).toHaveLength(1); return sent; }))).toEqual([{ action: "fetch", node: "build-1", project: "example-app", name: "trivy" }]);
    expect((await screen.findByRole("alert")).textContent).toContain("build-1 is offline");
  });

  it("forgets an edit another viewer made too, and shows a switched off name with no copy left", () => {
    open([]);
    const off = (list: [string, string][]) => act(() => machinesStore.set((panel) => panel && { ...panel, data_off: list }));
    off([["example-app", "trivy"]]);
    const box = screen.getByRole("article", { name: "trivy" });
    expect(box.textContent).toContain("no node keeps a copy of it now");
    fireEvent.click(within(box).getByRole("switch"));
    expect(screen.getByText("Unsaved changes")).toBeTruthy();
    off([]);
    expect(freshStore.get().draft).toEqual({});
  });

  it("opens what the project set, read only", () => {
    open();
    const box = screen.getByRole("article", { name: "trivy" });
    expect(box.textContent).not.toContain("--download-db-only");
    fireEvent.click(within(box).getByRole("button", { name: "What example-app set for trivy" }));
    expect(box.textContent).toContain("trivy --download-db-only");
    expect(box.textContent).toContain("Every 6h");
  });

  it("says how to start with nothing kept, and that an older node says nothing", () => {
    open([]);
    expect(screen.getByRole("region", { name: "Nothing is kept fresh yet" }).textContent).toContain("mulebox guide data");
    act(() => machinesStore.set({ machines: [node("build-1", { fresh_data: null })], total: 1, online: 1, free_slots: 1 }));
    expect(screen.getByText(/No node has said what it keeps yet/)).toBeTruthy();
  });
});
