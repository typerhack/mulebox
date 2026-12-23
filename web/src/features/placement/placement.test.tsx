// Where jobs go in the Settings window (M27.11, option A of docs/design-system/m27/placement.html):
// a list per system with the waits between, moves and waits that wait for Save, the code asked in
// place for what sends more source away from home, and what agents may pick.

import { act, cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { tokenStore } from "../../lib/api";
import { beforeWait, farInDoubt, sameOrder, waitText, type PlacementBody, type Step } from "../../lib/placement";
import { asksStore } from "../../state/asks";
import { machinesStore } from "../../state/live";
import { EMPTY_ORDER, orderStore } from "../../state/order";
import { AGENTS, EMPTY_PLACEMENT, editOrder, loadPlacement, movedMeanwhile, placementStore, savePlacement } from "../../state/placementEdits";
import { goTo } from "../../state/settings";
import { discardAll } from "../../state/settingsSave";
import { node, page, serve } from "../settings/testing";

afterEach(() => {
  cleanup();
  discardAll();
  vi.unstubAllGlobals();
  tokenStore.set(undefined);
  machinesStore.set(null);
  orderStore.set(EMPTY_ORDER);
  placementStore.set(EMPTY_PLACEMENT);
  asksStore.set({ body: null, problem: null });
});

const home = (name: string, wait_s = 30): Step => ({ node: name, far: false, wait_s, online: true });
const far = (name: string, wait_s = 300, projects = ["example-app", "shop"]): Step => ({ node: name, far: true, wait_s, online: true, projects });
const LINUX = [home("home-1"), home("home-2"), far("office-1")];
const BODY: PlacementBody = {
  systems: { linux: { chosen: false, steps: LINUX }, macos: { chosen: false, steps: [far("office-mac", 300, ["example-app"])] } },
  agents: { level: "allow", never: [] }, week: { "example-app": { jobs: 61, on: { "home-1": 59, "office-1": 2 } }, shop: { jobs: 0, on: {} } },
};
const MACHINES = [node("home-1", { host: true }), node("home-2"), node("office-1"), node("office-mac")];

const dialog = () => screen.getByRole("dialog", { name: "Settings" });
const linux = () => within(dialog()).getByRole("list", { name: "Linux jobs, tried from the top" });
const names = () => within(linux()).getAllByRole("listitem").filter((li) => li.hasAttribute("data-row")).map((li) => li.querySelector("code")?.textContent);
const save = () => act(async () => { fireEvent.click(within(dialog()).getByRole("button", { name: "Save" })); });
const wait = (name: string) => within(dialog()).getByRole("combobox", { name: `The wait before ${name}` }) as HTMLSelectElement;
const posts = (sent: ReturnType<typeof serve>) => sent.filter((one) => one.url === "/api/placement").map((one) => one.body);

async function open(body: PlacementBody = BODY, machines = MACHINES, refuse: Record<string, [number, string]> = {}) {
  const sent = serve(refuse);
  sent.live.placement = body;
  tokenStore.set("token");
  page(machines);
  act(() => goTo({ cat: "nodes" }));
  await within(dialog()).findByRole("list", { name: "Linux jobs, tried from the top" });
  return sent;
}

describe("Where jobs go", () => {
  it("opens under Nodes with a list per system, the waits in words, and a far node's projects", async () => {
    await open();
    expect(within(dialog()).getByRole("button", { name: /^Where jobs go/ }).getAttribute("aria-current")).toBe("true");
    expect(names()).toEqual(["home-1", "home-2", "office-1"]);
    const rows = within(linux()).getAllByRole("listitem").map((li) => li.textContent);
    expect(rows[1]).toContain("If home-1 cannot start it within");
    expect(rows[3]).toContain("If home cannot start it within");
    expect(rows[3]).toContain("it leaves home, through the relay");
    expect(rows[4]).toContain("Only these projects: example-appshop");
    expect(dialog().textContent).toContain("The only macOS node, so its jobs go there at once.");
    expect(dialog().textContent).toContain("You have set no order");
  });

  it("moves a node by keyboard and sends the order with what it was made from, once Saved", async () => {
    const sent = await open();
    const grip = within(linux()).getByRole("button", { name: /^Move home-2, 2 of 3/ });
    fireEvent.keyDown(grip, { key: " " });
    fireEvent.keyDown(grip, { key: "ArrowUp" });
    fireEvent.keyDown(grip, { key: " " });
    expect(names()).toEqual(["home-2", "home-1", "office-1"]);
    expect(posts(sent)).toEqual([]);
    expect(within(dialog()).getByText("Unsaved changes").parentElement?.textContent).toContain("Where jobs go");
    await save();
    expect(posts(sent)).toEqual([{ system: "linux", base: [["home-1", 30], ["home-2", 30], ["office-1", 300]],
      steps: [{ node: "home-2", wait_s: 30 }, { node: "home-1", wait_s: 30 }, { node: "office-1", wait_s: 300 }] }]);
    await waitFor(() => expect(dialog().textContent).toContain("Saved: Where jobs go."));
  });

  it("asks the code in place for a shorter wait before a far node, naming its projects, and sends it once", async () => {
    const sent = await open(BODY, MACHINES, { "/api/placement": [200, JSON.stringify({ code_needed: "needs the code" })] });
    fireEvent.change(wait("office-1"), { target: { value: "60" } });
    await save();
    const ask = await within(dialog()).findByRole("form", { name: "Your code for this change" });
    expect(ask.textContent).toContain("More Linux jobs would leave home.");
    expect(within(ask).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "example-app 61 jobs in the last 7 days, 2 of them on office-1", "shop no job in the last 7 days"]);
    expect(within(dialog()).getByRole("alert").textContent).toContain("Not saved yet");
    const button = within(ask).getByRole("button", { name: "Save with the code" }) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    fireEvent.change(within(ask).getByRole("textbox"), { target: { value: "417 208" } });
    await act(async () => { fireEvent.click(button); });
    expect(posts(sent).map((body) => (body as { code?: string }).code)).toEqual([undefined, "417208"]);
    expect(wait("office-1").value).toBe("60");  // refused again here, so the edit is kept
  });

  it("takes the question for a code back when the change is edited", async () => {
    await open(BODY, MACHINES, { "/api/placement": [200, JSON.stringify({ code_needed: "needs the code" })] });
    fireEvent.change(wait("office-1"), { target: { value: "60" } });
    await save();
    await within(dialog()).findByRole("form", { name: "Your code for this change" });
    fireEvent.change(wait("office-1"), { target: { value: "300" } });
    expect(within(dialog()).queryByRole("form", { name: "Your code for this change" })).toBeNull();
    expect((within(dialog()).getByRole("button", { name: "Save" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("goes back from a set order, and says so before Save", async () => {
    const sent = await open({ ...BODY, systems: { linux: { chosen: true, steps: LINUX } } });
    fireEvent.click(within(dialog()).getByRole("button", { name: "Remove this order" }));
    expect(dialog().textContent).toContain("Your order goes once you save.");
    await save();
    expect(posts(sent)).toEqual([{ system: "linux", steps: null, base: [["home-1", 30], ["home-2", 30], ["office-1", 300]] }]);
  });

  it("sets what agents may pick, and the nodes they never do", async () => {
    const sent = await open();
    fireEvent.click(within(dialog()).getByRole("radio", { name: "Ask me first" }));
    fireEvent.click(within(within(dialog()).getByRole("group", { name: "Agents never pick" })).getByRole("checkbox", { name: "home-2" }));
    await save();
    expect(posts(sent)).toEqual([{ agents: { level: "ask", never: ["home-2"] }, base: { level: "allow", never: [] } }]);
  });

  it("says when the order changed under an edit, and drops the edit on request", async () => {
    const sent = await open();
    fireEvent.change(wait("home-2"), { target: { value: "60" } });
    sent.live.placement = { ...BODY, systems: { linux: { chosen: true, steps: [home("home-2"), home("home-1"), far("office-1")] } } };
    await act(async () => { await loadPlacement(); });
    expect(movedMeanwhile(placementStore.get(), "linux")).toBe(true);
    fireEvent.click(within(dialog()).getByRole("button", { name: "Drop my changes" }));
    expect(names()).toEqual(["home-2", "home-1", "office-1"]);
  });

  it("only shows with the dashboard's controls off", async () => {
    await open();
    act(() => tokenStore.set(null));
    expect(within(linux()).queryByRole("button")).toBeNull();
    expect(within(dialog()).queryByRole("combobox")).toBeNull();
    expect(linux().textContent).toContain("5 min");
  });

  it("with one node has no order: one sentence on the node's own settings", async () => {
    serve();
    tokenStore.set("token");
    page([node("home-1", { host: true })]);
    act(() => goTo({ cat: "nodes" }));
    await within(dialog()).findByText(/Every job runs on home-1, your only node/);
    expect(within(dialog()).queryByRole("button", { name: /^Where jobs go/ })).toBeNull();
  });
});

describe("the code", () => {
  it("says a wrong one beside it, and once taken the foot says it is saved", async () => {
    const refuse: Record<string, [number, string]> = { "/api/placement": [200, JSON.stringify({ code_needed: "needs the code" })] };
    await open(BODY, MACHINES, refuse);
    fireEvent.change(wait("office-1"), { target: { value: "60" } });
    await save();
    const give = async (code: string) => {
      const ask = within(dialog()).getByRole("form", { name: "Your code for this change" });
      fireEvent.change(within(ask).getByRole("textbox"), { target: { value: code } });
      await act(async () => { fireEvent.click(within(ask).getByRole("button", { name: "Save with the code" })); });
    };
    refuse["/api/placement"] = [409, "that code is not right"];
    await give("111111");
    expect(within(within(dialog()).getByRole("form", { name: "Your code for this change" })).getByRole("alert").textContent).toContain("that code is not right");
    delete refuse["/api/placement"];
    await give("222222");
    expect(within(dialog()).queryByRole("form", { name: "Your code for this change" })).toBeNull();
    expect(dialog().textContent).toContain("Saved: Where jobs go.");
    expect(dialog().textContent).not.toContain("Not saved yet");
  });
});

describe("the edits", () => {
  it("send the code with the change that asked for it alone", async () => {
    const sent = serve();
    sent.live.placement = { ...BODY, systems: { ...BODY.systems, macos: { chosen: false, steps: [home("mac-1"), far("office-mac")] } } };
    tokenStore.set("token");
    await loadPlacement();
    editOrder("linux", [home("home-2"), home("home-1"), far("office-1")]);
    editOrder("macos", [far("office-mac"), home("mac-1")]);
    placementStore.set((state) => ({ ...state, needs: "macos" }));
    await savePlacement("123456");
    expect(posts(sent).map((body) => [(body as { system: string }).system, (body as { code?: string }).code]))
      .toEqual([["macos", "123456"], ["linux", undefined]]);
    expect(placementStore.get().picks).toBeNull();
    expect(AGENTS in placementStore.get().orders).toBe(false);
  });
});

describe("the words", () => {
  it("say a wait as people do", () => {
    expect([0, 30, 60, 90, 300, 3600, 5400].map(waitText)).toEqual(["no wait", "30 s", "1 min", "1 min 30 s", "5 min", "1 h", "90 min"]);
  });

  it("name who had the job until then", () => {
    expect(beforeWait([far("office-1"), home("home-1")], 1)).toBe("If office-1 cannot start it within");
    expect(beforeWait([home("a"), home("b"), home("c")], 2)).toBe("If none above can start it within");
  });

  it("know the far nodes a change may send more to, and that the first one's wait counts for nothing", () => {
    expect(farInDoubt(LINUX, [far("office-1"), home("home-1"), home("home-2")]).map((s) => s.node)).toEqual(["office-1"]);
    expect(farInDoubt(LINUX, [home("home-2"), home("home-1"), far("office-1")])).toEqual([]);
    expect(sameOrder(LINUX, [home("home-1", 5), ...LINUX.slice(1)])).toBe(true);
  });
});
