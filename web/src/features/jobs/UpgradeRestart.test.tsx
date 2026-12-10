// The Jobs box across an upgrade's restart and after it (M32.5; option A of
// docs/design-system/upgrade-row-mockup.html, states 3, 4 and 7).

import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Job, Machine, QueueSnapshot, Step } from "../../lib/types";
import { connStore, healthStore, machinesStore, queueStore } from "../../state/live";
import { TipProvider } from "../../ui/Tip";
import { JobsBox } from "./JobsBox";

afterEach(() => {
  cleanup(); vi.unstubAllGlobals(); sessionStorage.clear(); localStorage.clear();
  queueStore.set({ snapshot: null, at: 0 }); machinesStore.set(null); healthStore.set({});
  connStore.set({ state: "connecting", text: "Connecting" });
});

const now = Date.now() / 1000;
const step = (stage: string, from: number, to: number | null): Step =>
  ({ stage, started_at: now - from, finished_at: to === null ? null : now - to, exit_code: 0 });
const machine = (name: string, more: Partial<Machine> = {}): Machine =>
  ({ name, state: "busy", slots: 1, free_slots: 0, capabilities: [], jobs: [], host: true, version: "1.1.0", ...more });
const installing: Job = {
  job_id: "job-up", kind: "upgrade", job: "upgrade", branch: "1.2.0", state: "running", section: "running",
  worker: "build-1", elapsed_s: 40, upgrade_steps: [step("install", 40, 30), step("restart", 30, null)],
  upgrade_usual: { runs: 3, job_s: 90, stages: { restart: 20 } },
};
const show = (snapshot: Partial<QueueSnapshot>) => {
  localStorage.setItem("mulebox-jobs-tab", JSON.stringify("queue"));
  queueStore.set({ at: performance.now(), snapshot: { now, running: [], queued: [], recent: [], ...snapshot } });
  machinesStore.set({ machines: [machine("build-1")], total: 1, online: 1, free_slots: 0 });
  return render(<TipProvider><JobsBox /></TipProvider>);
};

describe("the Jobs box while the coordinator restarts", () => {
  it("keeps the upgrade card as last heard and says the page reconnects by itself", () => {
    connStore.set({ state: "lost", text: "Reconnecting", heard: (now - 5) * 1000 });
    show({ running: [installing] });
    expect(screen.getByRole("region", { name: "Jobs" }).textContent).toContain("Not connected. Showing what the page last heard");
    expect(screen.getByText("Restarting mulebox.")).toBeTruthy();
    expect(screen.getByRole("img", { name: "Running, when last heard" })).toBeTruthy();
    const restart = within(screen.getByRole("list", { name: "Steps" })).getAllByRole("listitem")[1];
    expect(restart.getAttribute("title")).toMatch(/^Restart services: 25s so far/);  // stopped where last heard
  });

  it("says how long it has heard nothing once that is far past a restart, with Try now", () => {
    connStore.set({ state: "lost", text: "Reconnecting", heard: (now - 300) * 1000 });
    show({ running: [installing] });
    expect(screen.getByRole("region", { name: "Jobs" }).textContent).toMatch(/No word from build-1 for 5m 0\ds\./);
    expect(screen.getByRole("button", { name: "Try now" })).toBeTruthy();
  });

  it("says nothing of a restart while connected", () => {
    connStore.set({ state: "live", text: "Live" });
    show({ running: [installing] });
    expect(screen.queryByText(/Not connected/)).toBeNull();
    expect(screen.queryByText("Restarting mulebox.")).toBeNull();
  });
});

describe("the Jobs box after the upgrade", () => {
  const passed: Job = { ...installing, state: "finished", outcome: "passed", shown_state: "passed", section: "recent",
                        finished_at: now - 10, duration_s: 95 };

  it("checks the version and health before it says Upgraded to X", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ ok: true, version: "1.2.0" }), { status: 200 })));
    connStore.set({ state: "live", text: "Live" });
    healthStore.set({ version: "1.2.0", ok: true, at: now - 60 });  // read before the row ended: not a check
    show({ recent: [passed] });
    expect(screen.getByRole("status", { name: "How the last upgrade ended" }).textContent).toContain("Checking the version");
    await act(async () => { await Promise.resolve(); await Promise.resolve(); });
    const line = await screen.findByText("Upgraded to 1.2.0.");
    expect(line.parentElement?.textContent).toContain("build-1 answers as 1.2.0 and is up");
    fireEvent.click(screen.getByRole("tab", { name: /Recent/ }));
    expect(within(screen.getByRole("tabpanel")).getByText("Upgraded")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Dismiss" }));
    expect(screen.queryByText("Upgraded to 1.2.0.")).toBeNull();
  });

  it("says what failed when the node does not answer as the new version", () => {
    healthStore.set({ version: "1.1.0", ok: true, at: Date.now() / 1000 + 1 });
    show({ recent: [{ ...passed, outcome: "failed", shown_state: "failed" }] });
    expect(screen.getByText("Not upgraded to 1.2.0.").parentElement?.textContent).toContain("build-1 answers as 1.1.0");
  });
});
