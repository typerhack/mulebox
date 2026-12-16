// The Settings window's edits against what moves under them: an edit put back is no edit, so it
// is never sent over another viewer's change; Save waits for a node's drop on its way; a Save
// from before the window was closed never writes over a later one; and Order's Reset, once
// asked, is taken back by leaving Order or by any edit.

import { act, cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { tokenStore } from "../../lib/api";
import { asksStore } from "../../state/asks";
import { machinesStore } from "../../state/live";
import { dropNode } from "../../state/nodeEdits";
import { EMPTY_ORDER, editRules, orderStore } from "../../state/order";
import { RULES } from "../../lib/otherReads.testing";
import { page, serve } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  tokenStore.set(undefined);
  machinesStore.set(null);
  orderStore.set(EMPTY_ORDER);
  asksStore.set({ body: null, problem: null });
});

const NODE = "/api/machines/build-1/settings";
const dialog = () => screen.getByRole("dialog", { name: "Settings" });
const list = () => within(dialog()).getByRole("navigation", { name: "Settings, by category" });
const line = (name: RegExp) => within(list()).getByRole("button", { name });
const dots = () => within(list()).queryAllByRole("img", { name: "unsaved changes" })
  .map((dot) => dot.closest("button")?.querySelector("b")?.textContent);
const slots = () => within(dialog()).findByRole("region", { name: "Slots" });
const save = () => act(async () => { fireEvent.click(within(dialog()).getByRole("button", { name: "Save" })); });
const pickAllow = async () => {
  fireEvent.click(line(/^Agents/));
  fireEvent.click(await within(dialog()).findByRole("radio", { name: "Allow, and record it" }));
};

describe("an edit put back", () => {
  it("of a node is forgotten, so another viewer's change is never overwritten by it", async () => {
    const sent = serve();
    tokenStore.set("token");
    page();
    fireEvent.click(screen.getByRole("button", { name: "Settings of build-1" }));
    const panel = await slots();
    fireEvent.click(within(panel).getByRole("button", { name: "One slot more" }));
    fireEvent.click(within(panel).getByRole("button", { name: "One slot fewer" }));
    expect(dots()).toEqual([]);
    fireEvent.keyDown(dialog(), { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    sent.live.views["build-1"] = { current: { slots: 6, priority: "normal" } };  // another viewer
    fireEvent.click(screen.getByRole("button", { name: "Settings of build-1" }));
    await waitFor(async () => expect(within(await slots()).getByText("6 now")).toBeTruthy());
    expect(dots()).toEqual([]);
    await pickAllow();
    await save();
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent.some((one) => one.url === NODE)).toBe(false);
  });

  it("of Agents is no pick, so the coordinator's later option stands", async () => {
    const sent = serve();
    tokenStore.set("token");
    page();
    fireEvent.click(screen.getByRole("button", { name: "Settings" }));
    await pickAllow();
    fireEvent.click(within(dialog()).getByRole("radio", { name: "Ask me first" }));
    expect(dots()).toEqual([]);
    fireEvent.keyDown(dialog(), { key: "Escape" });
    sent.live.agents = "allow";  // another viewer
    fireEvent.click(screen.getByRole("button", { name: "Settings" }));
    await waitFor(() => expect(within(dialog()).getByRole("radio", { name: "Allow, and record it" }).getAttribute("aria-checked")).toBe("true"));
    expect(dots()).toEqual([]);
  });
});

describe("Save", () => {
  it("waits for a node's drop on its way, then sends that node's edit, and says saved only then", async () => {
    const sent = serve({}, [NODE]);
    tokenStore.set("token");
    page();
    fireEvent.click(screen.getByRole("button", { name: "Settings of build-1" }));
    await slots();
    fireEvent.click(within(dialog()).getByRole("radio", { name: "Fallback" }));
    act(() => dropNode("build-1"));  // "Drop the change", held by the server
    await save();
    expect(within(dialog()).getByRole("status").textContent).toBe("Saving");
    expect(sent.map((one) => one.body)).toEqual([{ cancel: true }]);
    await act(async () => { sent.release(); });
    await waitFor(() => expect(sent.map((one) => one.body)).toEqual([{ cancel: true }, { priority: "fallback" }]));
    await waitFor(() => expect(within(dialog()).getByRole("status").textContent).toContain("Saved: build-1."));
  });

  it("from before the window was closed never writes over a later Save's failure", async () => {
    const sent = serve({ "/api/asks": [409, "the coordinator is busy"] }, ["/api/asks"]);
    tokenStore.set("token");
    page();
    fireEvent.click(screen.getByRole("button", { name: "Settings" }));
    await pickAllow();
    await save();  // held
    fireEvent.keyDown(dialog(), { key: "Escape" });
    fireEvent.click(within(dialog()).getByRole("button", { name: "Discard and close" }));
    fireEvent.click(screen.getByRole("button", { name: "Settings" }));
    await pickAllow();
    await save();  // refused
    await waitFor(() => expect(within(dialog()).getByRole("alert").textContent).toBe("Not saved. the coordinator is busy"));
    await act(async () => { sent.release(); await new Promise((done) => setTimeout(done, 0)); });
    expect(within(dialog()).getByRole("alert").textContent).toBe("Not saved. the coordinator is busy");
    expect(within(dialog()).getByRole("button", { name: "Save" })).toBeTruthy();
  });
});

describe("Order's Reset, once asked", () => {
  it("is taken back by moving to another category, and by an edit", async () => {
    const sent = serve();
    sent.live.rules = { ...RULES, github: 1 };
    tokenStore.set("token");
    page();
    fireEvent.click(screen.getByRole("button", { name: "Order" }));
    const reset = await within(dialog()).findByRole("button", { name: "Reset to defaults" });
    await waitFor(() => expect((reset as HTMLButtonElement).disabled).toBe(false));
    fireEvent.click(reset);
    expect(within(dialog()).getByRole("button", { name: "Yes, reset" })).toBeTruthy();
    fireEvent.click(line(/^Storage/));
    expect(within(dialog()).queryByRole("button", { name: "Yes, reset" })).toBeNull();
    fireEvent.click(line(/^Order/));
    expect(within(dialog()).queryByRole("button", { name: "Yes, reset" })).toBeNull();  // not asked again on the way back
    fireEvent.click(within(dialog()).getByRole("button", { name: "Reset to defaults" }));
    act(() => editRules((rules) => ({ ...rules, fair_turns: true })));
    expect(within(dialog()).queryByRole("button", { name: "Yes, reset" })).toBeNull();
    expect(sent).toHaveLength(0);
  });
});
