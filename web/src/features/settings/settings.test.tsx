// The Settings window (M33.11, option B of docs/design-system/m33/settings.html): the gear and
// the shortcuts that open it, the list that unfolds, the search across categories, one Save that
// sends only what changed, and the Agents category.

import { act, cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { tokenStore } from "../../lib/api";
import { asksStore } from "../../state/asks";
import { machinesStore } from "../../state/live";
import { EMPTY_ORDER, orderStore } from "../../state/order";
import { node, page, serve } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  tokenStore.set(undefined);
  machinesStore.set(null);
  orderStore.set(EMPTY_ORDER);
  asksStore.set({ body: null, problem: null });
});

const dialog = () => screen.getByRole("dialog", { name: "Settings" });
const list = () => within(dialog()).getByRole("navigation", { name: "Settings, by category" });
const line = (name: RegExp) => within(list()).getByRole("button", { name });
const current = () => within(list()).getByRole("button", { current: true }).querySelector("b")?.textContent;
const dots = () => within(list()).queryAllByRole("img", { name: "unsaved changes" })
  .map((dot) => dot.closest("button")?.querySelector("b")?.textContent);
const reading = () => within(dialog()).findByRole("region", { name: "Slots" });

describe("the ways into the Settings window", () => {
  it("opens from the gear at the category last open, and gives the focus back to the gear", async () => {
    serve();
    page();
    const gear = screen.getByRole("button", { name: "Settings" });
    fireEvent.click(gear);
    expect(gear.getAttribute("aria-expanded")).toBe("true");
    await waitFor(() => expect(current()).toBe("Order"));
    fireEvent.click(line(/^Agents/));
    expect(current()).toBe("Agents");
    expect(within(dialog()).getAllByRole("heading", { level: 3 }).map((one) => one.textContent)).toContain("Agents");
    fireEvent.keyDown(dialog(), { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(gear);
    fireEvent.click(gear);
    expect(current()).toBe("Agents");
  });

  it("opens each shortcut at its own place: Order, GitHub CI, and Nodes of the node pressed", async () => {
    serve();
    page();
    fireEvent.click(screen.getByRole("button", { name: "Order" }));
    await waitFor(() => expect(current()).toBe("Order"));
    expect(within(list()).getByRole("group", { name: "Order, its parts" })).toBeTruthy();
    fireEvent.keyDown(dialog(), { key: "Escape" });
    fireEvent.click(screen.getByRole("button", { name: "GitHub CI" }));
    expect(current()).toBe("GitHub CI");
    fireEvent.keyDown(dialog(), { key: "Escape" });
    const button = screen.getByRole("button", { name: "Settings of build-2" });
    fireEvent.click(button);
    await reading();
    expect(current()).toBe("build-2");
    expect(within(list()).getByRole("group", { name: "Nodes, its parts" })).toBeTruthy();
    expect(within(dialog()).getAllByRole("heading", { level: 3 }).map((one) => one.textContent)).toContain("build-2");
    expect(dialog().textContent).toContain("Saved on build-2: applies to its next job");
    fireEvent.keyDown(dialog(), { key: "Escape" });
    expect(document.activeElement).toBe(button);
  });
});

describe("the list", () => {
  it("unfolds the open category: one line per node under Storage, with each one's state", async () => {
    serve();
    page();
    fireEvent.click(screen.getByRole("button", { name: "Settings" }));
    expect(within(list()).queryByRole("group", { name: "Storage, its parts" })).toBeNull();
    fireEvent.click(line(/^Storage/));
    const parts = within(list()).getByRole("group", { name: "Storage, its parts" });
    expect(within(list()).queryByRole("group", { name: "Order, its parts" })).toBeNull();  // only the open one unfolds
    expect(line(/^Storage/).getAttribute("aria-expanded")).toBe("true");
    await waitFor(() => expect(within(parts).getAllByRole("button").map((one) => one.textContent)).toEqual(["build-1Set as suggested", "build-2Set as suggested"]));
    expect(current()).toBe("build-1");
    fireEvent.click(within(parts).getByRole("button", { name: /^build-2/ }));
    expect(current()).toBe("build-2");
    expect(within(dialog()).getAllByRole("heading", { level: 3 }).map((one) => one.textContent)).toContain("Storage on build-2");
  });

  it("with one node has no parts under Nodes, and opens its settings at once", async () => {
    serve();
    page([node("build-1")]);
    fireEvent.click(screen.getByRole("button", { name: "Settings" }));
    fireEvent.click(line(/^Nodes/));
    expect(within(list()).queryByRole("group", { name: "Nodes, its parts" })).toBeNull();
    expect(current()).toBe("Nodes");
    await reading();
    await waitFor(() => expect(line(/^Nodes/).textContent).toContain("2 slots, Normal"));
  });
});

describe("the search", () => {
  it("finds settings by their words across categories and nodes, each changed where it is found", async () => {
    serve();
    tokenStore.set("token");
    page();
    fireEvent.click(screen.getByRole("button", { name: "Settings" }));
    await waitFor(() => expect(line(/^Nodes/).textContent).toContain("2 nodes"));
    await act(async () => { await new Promise((done) => setTimeout(done, 0)); });  // the nodes' settings read
    fireEvent.change(within(dialog()).getByRole("searchbox", { name: "Find a setting, project, branch or workflow" }), { target: { value: "free" } });
    expect(within(dialog()).getByRole("heading", { name: 'Found for "free"' })).toBeTruthy();
    expect(within(dialog()).queryByRole("button", { current: true })).toBeNull();  // no category open
    const nodes = within(dialog()).getByRole("region", { name: "Found in Nodes" });
    const storage = within(dialog()).getByRole("region", { name: "Found in Storage" });
    expect(within(nodes).getAllByRole("listitem").map((one) => one.querySelector("b")?.textContent)).toEqual(["Least free space", "Least free space"]);
    expect(within(storage).getAllByRole("listitem").map((one) => one.querySelector("b")?.textContent)).toEqual(["Disk floor", "Disk floor"]);
    expect(within(dialog()).getAllByRole("status")[0].textContent).toBe('4 settings found for "free", in 2 categories.');
    fireEvent.click(within(within(nodes).getAllByRole("listitem")[1]).getByRole("button", { name: "One GB more" }));
    expect(dots()).toEqual(["Nodes"]);
    fireEvent.click(within(within(nodes).getAllByRole("listitem")[1]).getByRole("button", { name: "Open Least free space of build-2" }));
    expect(current()).toBe("build-2");
    expect(dots()).toEqual(["Nodes", "build-2"]);
  });
});

describe("Save", () => {
  it("sends only the categories that changed, each to its own request", async () => {
    const sent = serve();
    tokenStore.set("token");
    page();
    fireEvent.click(screen.getByRole("button", { name: "Settings of build-1" }));
    await reading();
    fireEvent.click(within(within(dialog()).getByRole("region", { name: "Slots" })).getByRole("button", { name: "One slot more" }));
    fireEvent.click(line(/^Agents/));
    fireEvent.click(await within(dialog()).findByRole("radio", { name: "Allow, and record it" }));
    expect(dots()).toEqual(["Nodes", "Agents"]);
    expect(within(dialog()).getByRole("status").textContent).toBe("Unsaved changes in Nodes of build-1 and Agents");
    await act(async () => { fireEvent.click(within(dialog()).getByRole("button", { name: "Save" })); });
    await waitFor(() => expect(sent).toHaveLength(2));
    expect(sent).toEqual(expect.arrayContaining([
      { url: "/api/machines/build-1/settings", body: { slots: 3 } }, { url: "/api/asks", body: { action: "agents", option: "allow" } }]));
    expect(sent.some((one) => one.url === "/api/queue/rules" || one.url === "/api/gate")).toBe(false);
  });

  it("keeps the dot and says why where a category failed; the others save", async () => {
    const sent = serve({ "/api/machines/build-1/settings": [409, "build-1 has not reported its settings"] });
    tokenStore.set("token");
    page();
    fireEvent.click(screen.getByRole("button", { name: "Settings of build-1" }));
    await reading();
    fireEvent.click(within(within(dialog()).getByRole("region", { name: "Slots" })).getByRole("button", { name: "One slot more" }));
    fireEvent.click(line(/^Agents/));
    fireEvent.click(await within(dialog()).findByRole("radio", { name: "Allow, and record it" }));
    await act(async () => { fireEvent.click(within(dialog()).getByRole("button", { name: "Save" })); });
    await waitFor(() => expect(sent).toHaveLength(2));
    await waitFor(() => expect(within(dialog()).getByRole("alert").textContent).toBe("build-1: Not saved. build-1 has not reported its settings"));
    expect(dots()).toEqual(["Nodes"]);
  });

  it("asks before closing with unsaved changes, and drops them only when told", async () => {
    serve();
    tokenStore.set("token");
    page();
    fireEvent.click(screen.getByRole("button", { name: "Settings" }));
    fireEvent.click(line(/^This browser/));
    fireEvent.click(line(/^Agents/));
    fireEvent.click(await within(dialog()).findByRole("radio", { name: "Allow, and record it" }));
    fireEvent.keyDown(dialog(), { key: "Escape" });
    expect(within(dialog()).getByRole("alert").textContent).toContain("Close without saving? The changes in Agents are dropped.");
    fireEvent.click(within(dialog()).getByRole("button", { name: "Keep editing" }));
    expect(dots()).toEqual(["Agents"]);
    fireEvent.keyDown(dialog(), { key: "Escape" });
    fireEvent.click(within(dialog()).getByRole("button", { name: "Discard and close" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Settings" }));
    expect(dots()).toEqual([]);
  });
});

describe("Agents", () => {
  it("shows the option and its sentence, saves a change, and is read only with the controls off", async () => {
    const sent = serve();
    page();
    fireEvent.click(screen.getByRole("button", { name: "Settings" }));
    fireEvent.click(line(/^Agents/));
    expect(dialog().textContent).toContain("What agents may do on every node. Saved on the coordinator.");
    await waitFor(() => expect(within(dialog()).getByRole("radio", { name: "Ask me first" }).getAttribute("aria-checked")).toBe("true"));
    expect(dialog().textContent).toContain("Nothing changes until you answer.");
    fireEvent.click(within(dialog()).getByRole("radio", { name: "Allow, and record it" }));
    expect(dialog().textContent).toContain("The change is made at once and recorded with who asked and why.");
    await act(async () => { fireEvent.click(within(dialog()).getByRole("button", { name: "Save" })); });
    expect([...sent]).toEqual([{ url: "/api/asks", body: { action: "agents", option: "allow" } }]);
    await waitFor(() => expect(dialog().textContent).toContain("Saved: Agents."));
    act(() => { asksStore.set({ body: { asks: [], changes: [], agents: "ask", editable: false }, problem: null }); });
    expect(dialog().textContent).toContain("Read only");
    expect((within(dialog()).getByRole("radio", { name: "Allow, and record it" }) as HTMLButtonElement).disabled).toBe(true);
  });
});
