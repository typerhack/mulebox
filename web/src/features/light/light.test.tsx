// The light place on the dashboard (M16.18): the shelf under the cards, a waiting row's reason,
// the boxes of a machine's slots and places, and the Settings window's Light jobs.

import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { tokenStore } from "../../lib/api";
import { keyOf, lightNameOf, type LightBody, type LightJob } from "../../lib/light";
import { jobGroups } from "../../lib/menu";
import { LIGHT_BODY } from "../../lib/otherReads.testing";
import type { Job, Machine } from "../../lib/types";
import { machinesStore, queueStore } from "../../state/live";
import { EMPTY_LIGHT, lightStore, loadLight } from "../../state/lightEdits";
import { closeSettings, openSettings } from "../../state/settings";
import { TipProvider } from "../../ui/Tip";
import { JobsBox } from "../jobs/JobsBox";
import { Slots } from "../machines/parts";
import { page, serve } from "../settings/testing";

afterEach(() => {
  act(() => closeSettings());
  cleanup();
  vi.unstubAllGlobals();
  tokenStore.set(undefined);
  machinesStore.set(null);
  queueStore.set({ snapshot: null, at: 0 });
  lightStore.set(EMPTY_LIGHT);
});

const job = (id: string, more: Partial<Job>): Job =>
  ({ job_id: `job-${id}`, project: "example-app", job: id, state: "queued", kind: "job", section: "queued", can_run_on: ["build-1"], ...more });
const machine = (more: Partial<Machine> = {}): Machine =>
  ({ name: "build-1", state: "busy", slots: 2, free_slots: 0, capabilities: [], jobs: [], cores: 8, ...more });
const known = (name: string, more: Partial<LightJob> = {}): LightJob =>
  ({ project: "example-app", job: name, kind: "job", workflow: null, light: true, slot: false, code: "light", text: "its last 5 runs averaged 0.4 cores at most",
     runs: 5, need: 5, cores: 0.4, memory: 1024 * 1024 * 110, usual_s: 480, held_s: 7200, ...more });
const BODY: LightBody = { ...LIGHT_BODY, nodes: [{ name: "build-1", on: true, can: true, job_id: null }, { name: "office-mac", on: false, can: false, job_id: null }],
  jobs: [known("guards"), known("smoke", { light: false, code: "busy", text: "one of its last 5 runs averaged 2.3 cores" })] };

describe("the queue with a light job", () => {
  it("puts it on the shelf with its output, and says when a waiting one starts", () => {
    tokenStore.set("tok");
    machinesStore.set({ machines: [machine({ light_place: "busy" })], total: 1, online: 1, free_slots: 0 });
    queueStore.set({ at: performance.now(), snapshot: { now: 0, recent: [],
      running: [job("build", { state: "running", worker: "build-1" }),
                job("guards", { state: "running", worker: "build-1", place: "light", light: { light: true, code: "light", text: "light: it runs beside the slots and takes none" },
                                doing: { cpu_pct: 30, peak_memory: 1024 * 1024 * 110, last_line: "ok 212", output_at: 0 } })],
      queued: [job("smoke", { position: 1, light: { light: true, code: "light", text: "light: starts when job-guards leaves the light place, or in a free slot" } })] } });
    render(<TipProvider><JobsBox /></TipProvider>);
    const shelf = screen.getByRole("region", { name: "Beside the slots" });
    expect(shelf.textContent).toContain("It takes no slot.");
    expect(shelf.textContent).toContain("ok 212");
    expect(shelf.textContent).toContain("0.3 cores");
    expect(screen.getByRole("region", { name: "build-1" }).textContent).toContain("1 running, 1 beside the slots, 1 waiting");
    const row = within(screen.getByRole("list", { name: "Waiting for build-1" })).getByRole("listitem");
    expect(within(row).getByText("light:").tagName).toBe("B");
  });

  it("draws both places after the slots, named in the boxes and said while busy", () => {
    render(<Slots machine={machine({ quick_place: "busy", light_place: "busy" })} />);
    const boxes = screen.getByRole("img");
    expect(boxes.children).toHaveLength(4);
    expect(boxes.getAttribute("aria-label")).toBe("0 of 2 slots free, quick place busy, light place busy");
    expect(boxes.parentElement?.textContent).toBe("0 of 2 slots free, both places busy");
  });

  it("offers its settings only for a light job", () => {
    const labels = (one: Job) => jobGroups(one, 1).flat().map((item) => item.label);
    expect(labels(job("test", { light: { light: true, code: "light", text: "light: it starts beside the slots and takes none" } }))).toContain("Light job settings");
    expect(labels(job("test", {}))).not.toContain("Light job settings");
    expect(lightNameOf(job("test", { kind: "runner" }))).toBeNull();  // no workflow named
    expect(lightNameOf(job("test", { kind: "runner", workflow: "CI" }))?.workflow).toBe("CI");
  });
});

describe("Light jobs in Settings", () => {
  const open = async (part?: string, body = BODY) => {
    const sent = serve();
    sent.live.light = body;
    tokenStore.set("token");
    page();
    act(() => openSettings({ cat: "light", part }));
    await screen.findByRole("region", { name: "Beside the slots" });
    return sent;
  };
  const flip = (name: string | RegExp) => fireEvent.click(screen.getByRole("switch", { name }));

  it("sends the switches together on Save, from the version they were made from", async () => {
    const sent = await open();
    expect(screen.getByRole("region", { name: "Beside the slots" }).textContent).toContain("Beside the slots. Last 5 runs: at most 0.4 cores on average");
    const heavy = screen.getByRole("region", { name: "Need a slot" });
    expect(heavy.textContent).toContain("One of its last 5 runs averaged 2.3 cores.");
    expect(within(heavy).queryByRole("switch")).toBeNull();
    expect(screen.getByRole<HTMLButtonElement>("switch", { name: "office-mac" }).disabled).toBe(true);
    flip("build-1");
    flip(/guards/);
    expect(sent).toHaveLength(0);  // nothing is sent before Save
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Save" })); });
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]).toEqual({ url: "/api/light", body: { off: ["build-1"], base: "v1", slots: [
      { project: "example-app", job: "guards", kind: "job", workflow: null }] } });
  });

  it("holds no edit once a switch is put back, and says when the lists changed meanwhile", async () => {
    const sent = await open();
    flip("build-1");
    flip("build-1");
    expect(screen.queryByText("Unsaved changes")).toBeNull();
    flip("build-1");
    sent.live.light = { ...BODY, version: "v2" };
    await act(() => loadLight());
    expect(screen.getByText("Changed meanwhile.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Drop my changes" }));
    expect(screen.queryByText("Changed meanwhile.")).toBeNull();
  });

  it("opens with the job whose three dots led there first", async () => {
    const other = known("scan");
    await open(keyOf(other), { ...BODY, jobs: [...BODY.jobs, other] });
    expect(within(screen.getByRole("region", { name: "Beside the slots" })).getAllByRole("listitem")[0].textContent).toContain("scan");
  });
});
