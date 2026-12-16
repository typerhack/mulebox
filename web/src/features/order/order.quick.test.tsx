// The order choice and the quick lane on the page (M16.11's UI, M33.1, M33.2): the choice
// across the top of the Order window, a switch that moves it to Custom, the usual time on a
// waiting row, the job in a quick place and the place on its machine.

import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { tokenStore } from "../../lib/api";
import type { Job, Machine, Rules, RulesBody } from "../../lib/types";
import { machinesStore, queueStore } from "../../state/live";
import { EMPTY_ORDER, loadRules, orderStore } from "../../state/order";
import { TipProvider } from "../../ui/Tip";
import { JobsBox } from "../jobs/JobsBox";
import { Slots } from "../machines/parts";
import { OrderHarness, go } from "./testing";

const rules = (more: Partial<Rules> = {}): Rules =>
  ({ projects: {}, branches: {}, workflows: {}, github: 0, aging_min: 30, shortest_first: false, fair_turns: false,
     mode: "arrival", quick_lane: false, quick_limit_s: 60, quick_place: true, ...more });
const facts = (runs: number, longest_s: number | null) => ({ runs, longest_s, can: true });
const reply = (stored: Rules, modes = true): RulesBody =>
  ({ rules: stored, defaults: rules(), levels: { min: -3, max: 3, words: { low: -1, normal: 0, high: 1 } }, projects: ["example-app"],
     ...(modes ? { modes: ["arrival", "quick", "custom"], quick_limit: { min: 10, max: 600 },
                   quick_now: { min_runs: 3, waiting: [facts(20, 12), facts(8, 45), facts(20, 540), facts(1, 5), facts(0, null)] } } : {}) });

function serve(stored: Rules, modes = true) {
  let now = stored;
  const fetched = vi.fn(async (url: string, init?: RequestInit) => {
    if (url === "/api/session") return new Response(JSON.stringify({ action_token: "tok" }));
    if (init?.method === "POST") now = { ...now, ...JSON.parse(String(init.body)).rules };
    return new Response(JSON.stringify(reply(now, modes)));
  });
  vi.stubGlobal("fetch", fetched);
  return Object.assign(fetched, { store: (more: Partial<Rules>) => { now = { ...now, ...more }; } });
}
const posted = (fetched: ReturnType<typeof serve>) => {
  const call = fetched.mock.calls.find(([, init]) => init?.method === "POST");
  return call ? JSON.parse(String(call[1]?.body)) : null;
};
async function openWindow() {
  tokenStore.set("tok");
  render(<OrderHarness />);
  fireEvent.click(screen.getByRole("button", { name: "Order" }));
  const box = await screen.findByRole("dialog", { name: "Settings" });
  await within(box).findByRole("navigation", { name: /by category/ });
  return box;
}
// The choice is in the Order category, the switches in Rules: each helper opens its own.
const choice = (box: HTMLElement) => { go(box, "Order"); return within(box).getByRole("radiogroup", { name: "Order of the line" }); };
const chosen = (box: HTMLElement) => within(choice(box)).getByRole("radio", { checked: true }).querySelector("b")?.textContent;
const count = (box: HTMLElement) => box.querySelector(".quick-set [role=status]")?.textContent;
const isOn = (box: HTMLElement, name: string) => { go(box, "Rules"); return within(box).getByRole("switch", { name }).getAttribute("aria-checked") === "true"; };
const flip = (box: HTMLElement, name: string) => { go(box, "Rules"); fireEvent.click(within(box).getByRole("switch", { name })); };

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  tokenStore.set(undefined);
  queueStore.set({ snapshot: null, at: 0 });
  machinesStore.set(null);
  orderStore.set(EMPTY_ORDER);
});

describe("the order choice", () => {
  it("offers Arrival, Quick jobs first and Custom, and saves the one picked", async () => {
    const fetched = serve(rules());
    const box = await openWindow();
    expect(within(choice(box)).getAllByRole("radio").map((one) => one.querySelector("b")?.textContent))
      .toEqual(["Arrival", "Quick jobs first", "Custom"]);
    expect(chosen(box)).toBe("Arrival");
    expect(isOn(box, "Quick lane")).toBe(false);
    fireEvent.click(within(choice(box)).getByRole("radio", { name: /^Quick jobs first/ }));
    expect(isOn(box, "Quick lane")).toBe(true);  // the switches show what the choice sets
    expect(within(box).getByRole("button", { name: /^Rules/ }).textContent).toContain("1 of 3 switches on");
    go(box, "Order");
    expect(count(box)).toBe("2 of the 5 jobs waiting now are quick");
    expect(box.textContent).toContain("Quick jobs first setsQuick lane onFair turns offShortest first off");
    fireEvent.click(within(box).getByRole("button", { name: "The rules" }));
    expect(within(box).getByRole("heading", { name: "Rules, strongest first" })).toBeTruthy();
    fireEvent.click(within(box).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(posted(fetched)).toEqual({ rules: { mode: "quick" } }));
  });

  it("counts the quick jobs again as the limit moves, before it is saved", async () => {
    const fetched = serve(rules({ mode: "quick" }));
    const box = await openWindow();
    const less = within(box).getByRole("button", { name: "10 seconds fewer" });
    fireEvent.click(less);
    fireEvent.click(less);  // 40 s: the job whose longest run took 45 s is quick no more
    expect(count(box)).toBe("1 of the 5 jobs waiting now is quick");
    fireEvent.click(within(box).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(posted(fetched)).toEqual({ rules: { quick_limit_s: 40 } }));
  });

  it("moves to Custom when a switch is changed under a choice, and takes it back with Undo", async () => {
    const fetched = serve(rules({ mode: "quick" }));
    const box = await openWindow();
    go(box, "Rules");
    expect(box.textContent).toContain("As Quick jobs first sets them.");
    flip(box, "Fair turns");
    expect(chosen(box)).toBe("Custom");
    expect(isOn(box, "Fair turns") && isOn(box, "Quick lane")).toBe(true);  // what was in force is kept
    fireEvent.click(within(box).getByRole("button", { name: "Undo" }));
    expect(chosen(box)).toBe("Quick jobs first");
    expect(isOn(box, "Fair turns")).toBe(false);
    flip(box, "Fair turns");
    fireEvent.click(within(box).getByRole("button", { name: "Save" }));
    // Every switch goes out by name: the line the owner saw is the line that is saved.
    await waitFor(() => expect(posted(fetched)).toEqual({ rules: { mode: "custom", quick_lane: true, fair_turns: true, shortest_first: false } }));
  });

  it("keeps the switches copied from a choice as they were shown when another viewer changes the stored ones", async () => {
    const fetched = serve(rules({ mode: "quick" }));
    const box = await openWindow();
    flip(box, "Fair turns");  // Custom; Shortest first off, as in force
    fetched.store({ shortest_first: true });  // another viewer, still under Quick jobs first
    await act(() => loadRules());
    expect(isOn(box, "Shortest first")).toBe(false);
    expect(within(box).getByText("Unsaved changes")).toBeTruthy();
    fireEvent.click(within(box).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(posted(fetched)?.rules).toMatchObject({ mode: "custom", fair_turns: true, shortest_first: false }));
  });

  it("takes back only the switch that moved the choice once another was changed after it", async () => {
    serve(rules());
    const box = await openWindow();
    flip(box, "Fair turns");
    flip(box, "Shortest first");
    expect(within(box).queryByRole("button", { name: "Undo" })).toBeNull();
    fireEvent.click(within(box).getByRole("button", { name: "Turn Fair turns off again" }));
    expect(chosen(box)).toBe("Custom");
    expect(isOn(box, "Fair turns")).toBe(false);
    expect(isOn(box, "Shortest first")).toBe(true);  // the later edit stays
  });

  it("shows only the switches against a coordinator that has no order choice", async () => {
    serve(rules(), false);
    const box = await openWindow();
    expect(within(box).queryByRole("radiogroup", { name: "Order of the line" })).toBeNull();
    expect(within(within(box).getByRole("group", { name: "Order, its parts" })).getByRole("button", { name: /^Order/ }).textContent).toContain("Switches only");
    go(box, "Rules");
    expect(within(box).queryByRole("switch", { name: "Quick lane" })).toBeNull();
    expect(within(within(box).getByRole("list", { name: "Rules, strongest first" })).getAllByRole("listitem")).toHaveLength(5);
  });
});

describe("the queue under the quick lane", () => {
  const job = (id: string, more: Partial<Job>): Job =>
    ({ job_id: `job-${id}`, project: "example-app", job: id, state: "queued", kind: "job", section: "queued", can_run_on: ["build-1"], ...more });
  const machine = (more: Partial<Machine> = {}): Machine =>
    ({ name: "build-1", state: "busy", slots: 2, free_slots: 0, capabilities: [], jobs: [], ...more });

  it("gives a waiting row its usual time, and the job in the quick place a row above the lane", () => {
    serve(rules({ mode: "quick" }));
    tokenStore.set("tok");
    machinesStore.set({ machines: [machine({ quick_place: "busy" }), machine({ name: "build-9", quick_place: null })], total: 2, online: 2, free_slots: 0 });
    queueStore.set({ at: performance.now(), snapshot: { now: 0, recent: [],
      running: [job("build", { state: "running", worker: "build-1" }), job("e2e", { state: "running", worker: "build-1" }),
                job("scan", { state: "running", worker: "build-1", place: "quick" })],
      queued: [job("lint", { position: 1, usual_s: 12, order: { quick: true, usual_s: 12, runs: 20, limit_s: 60 } }),
               job("deploy", { position: 2, usual_s: 190, order: { quick: false, passed: true, limit_s: 60, usual_s: 190, runs: 20 } }),
               job("check", { position: 3 }),
               job("blink", { position: 4, usual_s: 0 }),
               job("far", { position: 5, can_run_on: ["build-9"], usual_s: 8, order: { quick: true, usual_s: 8, runs: 20, limit_s: 60 } })] } });
    render(<TipProvider><JobsBox /></TipProvider>);
    const lane = screen.getByRole("region", { name: "build-1" });
    expect(lane.textContent).toContain("2 running, 1 in the quick place, 4 waiting for it, usually about 3m in all; 1 not known");
    const beside = lane.querySelector("[data-beside]");
    expect(beside?.textContent).toContain("in the quick place, beside 2 full slots");
    expect(lane.querySelectorAll(".job-card")).toHaveLength(2);  // the placed job is no card
    const rows = within(screen.getByRole("list", { name: "Waiting for build-1" })).getAllByRole("listitem");
    // What a screen reader hears (the column's own words are hidden from it), and what the
    // columns show under their headings: the figure alone (M33.8).
    const heard = (row: HTMLElement) => {
      const fig = row.querySelector(".wait-usual")?.cloneNode(true) as HTMLElement;
      fig.querySelectorAll("[aria-hidden]").forEach((el) => el.remove());
      return fig.textContent;
    };
    expect(rows.map(heard)).toEqual(["usually 12s", "usually 3m 10s", "no usual yet", "usually under 1s"]);  // no seconds is history too
    const shown = (row: HTMLElement) => [...(row.querySelector(".wait-usual")?.querySelectorAll("b, .wait-col") ?? [])].map((el) => el.textContent).join("");
    expect(rows.map(shown)).toEqual(["12s", "3m 10s", "none yet", "under 1s"]);
    expect(rows[0].querySelector(".wait-time .wait-fold")?.textContent).toBe("waiting");
    expect(rows[0].querySelector(".place")?.textContent).toBe("quick lane: usually 12s, runs beside others");
    expect(rows[1].querySelector(".place")?.textContent).toContain("a quick job took a slot ahead of it once");
    // A quick job that can only run on a machine with no quick place never "runs beside others".
    const far = within(screen.getByRole("list", { name: "Waiting for build-9" })).getAllByRole("listitem")[0];
    expect(far.querySelector(".place")?.textContent).toBe("quick lane: usually 8s");
  });

  it("draws the quick place after a machine's slots, in words only while a job runs in it", () => {
    const { rerender } = render(<Slots machine={machine({ quick_place: "busy" })} />);
    const boxes = () => screen.getByRole("img");
    expect(boxes().getAttribute("aria-label")).toBe("0 of 2 slots free, quick place busy");
    expect(boxes().children).toHaveLength(3);
    expect(boxes().parentElement?.textContent).toBe("0 of 2 slots free, quick place busy");
    rerender(<Slots machine={machine({ state: "available", free_slots: 2, quick_place: "free" })} />);
    expect(boxes().getAttribute("aria-label")).toBe("2 of 2 slots free, quick place free");
    expect(boxes().parentElement?.textContent).toBe("2 of 2 slots free");
    rerender(<Slots machine={machine({ quick_place: null })} />);
    expect(boxes().children).toHaveLength(2);
  });
});
