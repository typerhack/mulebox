// The Order category of the Settings window (design-system/m33/settings.html, B; its parts as
// order-2.html, D, listed them): the parts under Order with each one's state, the one search,
// and the phone's list then pane.

import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { tokenStore } from "../../lib/api";
import type { Rules, RulesBody } from "../../lib/types";
import { EMPTY_ORDER, orderStore } from "../../state/order";
import { OrderHarness, go } from "./testing";

const rules = (more: Partial<Rules> = {}): Rules =>
  ({ projects: {}, branches: {}, workflows: {}, github: 0, aging_min: 30, shortest_first: false, fair_turns: false, ...more });

function serve(stored: Rules) {
  const body: RulesBody = { rules: stored, defaults: rules(), levels: { min: -1, max: 1, words: { low: -1, normal: 0, high: 1 } },
    projects: ["docs-site", "example-app"], modes: ["arrival", "quick", "custom"] };
  vi.stubGlobal("fetch", vi.fn(async (url: string) =>
    new Response(JSON.stringify(url === "/api/session" ? { action_token: "tok" } : body))));
}
// A phone: the media query of the window's phone layout matches.
function phone() {
  vi.stubGlobal("matchMedia", (query: string) => ({ matches: query.includes("760"), addEventListener() {}, removeEventListener() {} }));
}
async function open() {
  tokenStore.set("tok");
  render(<OrderHarness />);
  fireEvent.click(screen.getByRole("button", { name: "Order" }));
  const panel = await screen.findByRole("dialog");
  await within(panel).findByRole("navigation", { name: /by category/ });
  return panel;
}
const entries = (panel: HTMLElement) => within(within(panel).getByRole("group", { name: "Order, its parts" })).getAllByRole("button")
  .map((entry) => [entry.querySelector("b")?.textContent, entry.querySelector("small")?.textContent]);
const find = (panel: HTMLElement, text: string) =>
  fireEvent.change(within(panel).getByRole("searchbox", { name: "Find a setting, project, branch or workflow" }), { target: { value: text } });

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  tokenStore.set(undefined);
  orderStore.set(EMPTY_ORDER);
});

describe("the Order category of the Settings window", () => {
  it("lists its five parts under it, each with its state, and opens on Order", async () => {
    serve(rules({ mode: "quick", projects: { "example-app": 1 }, branches: { main: 1, "release/*": -1 }, workflows: { "Nightly build": -1 } }));
    const panel = await open();
    expect(within(panel).getByRole("button", { name: /^Order.*Quick jobs first, 4 levels set/, expanded: true })).toBeTruthy();
    expect(entries(panel)).toEqual([["Order", "Quick jobs first"], ["Rules", "1 of 3 switches on"], ["Projects", "1 set"],
                                    ["Branches", "2 set"], ["GitHub runs", "1 set"]]);
    expect(within(panel).getByRole("button", { current: true }).querySelector("b")?.textContent).toBe("Order");
    expect(within(panel).getByRole("radiogroup", { name: "Order of the line" })).toBeTruthy();
    go(panel, "Branches");
    expect(within(panel).getByRole("button", { current: true }).querySelector("b")?.textContent).toBe("Branches");
    expect(within(panel).getByRole("radiogroup", { name: "release/*" })).toBeTruthy();
    expect(within(panel).queryByRole("radiogroup", { name: /example-app/ })).toBeNull();  // projects are in their own
  });

  it("lists every GitHub run before the workflows in its category, and offers a new name only as a workflow there", async () => {
    serve(rules({ workflows: { "Nightly build": -1 } }));
    const panel = await open();
    go(panel, "GitHub runs");
    fireEvent.click(within(panel).getByRole("radio", { name: "Set 1" }));  // Set lists the workflow; every GitHub run stays on top
    const every = within(panel).getByRole("radiogroup", { name: /^Every GitHub run/ });
    const nightly = within(panel).getByRole("radiogroup", { name: /^Nightly build/ });
    expect(every.compareDocumentPosition(nightly) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    fireEvent.change(within(panel).getByRole("searchbox", { name: "Find or add a workflow by name" }), { target: { value: "Deploy" } });
    expect(within(panel).getByRole("button", { name: "Add as a workflow" })).toBeTruthy();
    expect(within(panel).queryByRole("button", { name: "Add as a branch pattern" })).toBeNull();
  });

  it("finds across projects, branches and workflows from the head, grouped by kind, then back to a category", async () => {
    serve(rules({ branches: { "docs/*": 1 } }));
    const panel = await open();
    find(panel, "doc");
    expect(within(panel).getByRole("heading", { name: 'Found for "doc"' })).toBeTruthy();
    expect(within(panel).getAllByRole("status").map((one) => one.textContent)).toContain("2 found across projects, branches and workflows.");
    const list = within(panel).getByRole("list", { name: 'Found for "doc"' });
    expect(within(list).getAllByRole("heading").map((one) => one.textContent)).toEqual(["Projects", "Branches"]);
    expect(within(list).getByRole("radiogroup", { name: /^docs-site/ })).toBeTruthy();
    expect(within(list).getByRole("radiogroup", { name: "docs/*" })).toBeTruthy();
    go(panel, "Rules");  // picking a category leaves the search
    expect((within(panel).getByRole("searchbox") as HTMLInputElement).value).toBe("");
    expect(within(panel).getByRole("switch", { name: "Fair turns" })).toBeTruthy();
  });

  it("puts the focus on the entry picked, and clears a search with Escape before closing", async () => {
    serve(rules());
    const panel = await open();
    fireEvent.click(within(panel).getByRole("button", { name: "The rules" }));
    expect(document.activeElement?.querySelector("b")?.textContent).toBe("Rules");
    const box = within(panel).getByRole("searchbox", { name: "Find a setting, project, branch or workflow" });
    fireEvent.change(box, { target: { value: "doc" } });
    fireEvent.keyDown(box, { key: "Escape" });
    expect((box as HTMLInputElement).value).toBe("");
    expect(screen.getByRole("dialog")).toBeTruthy();  // still open
    fireEvent.keyDown(box, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("on a phone shows the list first, then one category with a way back", async () => {
    phone();
    serve(rules());
    const panel = await open();
    expect(within(panel).queryByRole("button", { current: true })).toBeNull();
    expect(within(panel).queryByRole("radiogroup", { name: "Order of the line" })).toBeNull();
    go(panel, "Rules");
    expect(within(panel).queryByRole("navigation", { name: /by category/ })).toBeNull();
    expect(within(panel).getByRole("heading", { level: 2 }).textContent).toBe("Rules, strongest first");
    expect(document.activeElement?.textContent).toBe("Settings");  // the focus on the way back
    expect(within(panel).getByRole("switch", { name: "Fair turns" })).toBeTruthy();
    fireEvent.click(within(panel).getByRole("switch", { name: "Fair turns" }));
    fireEvent.click(within(panel).getByRole("button", { name: "Settings" }));
    expect(entries(panel).map(([name]) => name)).toEqual(["Order", "Rules", "Projects", "Branches", "GitHub runs"]);
    expect(document.activeElement?.querySelector("b")?.textContent).toBe("Rules");  // the entry that was open
    // The phone's list carries the unsaved dot too, beside the chevron: on Order and on its part.
    expect(within(panel).getAllByRole("img", { name: "unsaved changes" }).map((dot) => dot.closest("button")?.querySelector("b")?.textContent))
      .toEqual(["Order", "Rules"]);
    expect(within(panel).getByRole("heading", { level: 2 }).textContent).toBe("Settings");
  });
});
