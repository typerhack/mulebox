import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Job, Step } from "../../lib/types";
import { TipProvider } from "../../ui/Tip";
import { JobCard } from "./JobCard";

afterEach(cleanup);

const now = Date.now() / 1000;
// The clock stands still, so a slow machine never turns "30s so far" into "31s".
beforeEach(() => { vi.useFakeTimers({ toFake: ["Date"] }); vi.setSystemTime(now * 1000); });
afterEach(() => { vi.useRealTimers(); });
const step = (stage: string, from: number, to: number | null, exit_code: number | null = 0): Step =>
  ({ stage, started_at: now - from, finished_at: to === null ? null : now - to, exit_code });

const card = (steps: Step[], usual: Job["upgrade_usual"] = null) => {
  const job: Job = { upgrade_usual: usual, job_id: "job-1", project: "mulebox", job: "upgrade", branch: "9.9.9", state: "running",
                     kind: "upgrade", doing: { stage: "restart", cpu_pct: 3, download: null }, upgrade_steps: steps };
  return render(<TipProvider><JobCard job={job} cores={8} total={1} /></TipProvider>);
};
const names = () => within(screen.getByRole("list", { name: "Steps" })).getAllByRole("listitem")
  .map((item) => item.getAttribute("title"));

describe("an upgrade's card", () => {
  it("draws the steps so far, the open one growing, and the rest not started", () => {
    card([step("prepare", 120, 110), step("send", 110, 90), step("install", 90, 30), step("restart", 30, null)]);
    expect(names()).toEqual([
      "Prepare: 10s", "Send: 20s", "Install: 1m 00s", expect.stringMatching(/^Restart services: 30s so far/),
      "60 s trial: not started", "Programs: not started",
    ]);
  });

  it("leaves out the time it waited for its turn", () => {
    card([step("prepare", 400, 399), step("send", 399, 398), step("install", 60, 30), step("restart", 30, null)]);
    const axis = screen.getByRole("list", { name: "Steps" }).nextElementSibling?.textContent ?? "";
    expect(axis).not.toMatch(/[3-9]m/);  // about a minute, not the six it waited
    expect(names()[3]).toMatch(/^Restart services: 30s so far/);
  });

  it("shows no cores and no stage word: its steps say what it does", () => {
    card([step("install", 10, null)]);
    expect(screen.queryByRole("meter", { name: /^Cores/ })).toBeNull();
    expect(screen.queryByText(/^Cores/)).toBeNull();
  });

  it("marks the step that failed", () => {
    card([step("install", 90, 30), step("restart", 30, 20), step("trial", 20, 5, 1)]);
    expect(names()[2]).toMatch(/^60 s trial: 15s, failed/);
  });

  it("is a plain card until a step is heard", () => {
    card([]);
    expect(screen.queryByRole("list", { name: "Steps" })).toBeNull();
  });

  it("says what it usually takes here, from how many, and ticks each step", () => {
    card([step("install", 30, 27), step("restart", 27, null)],
         { runs: 3, job_s: 88, stages: { install: 4, restart: 22, trial: 61 } });
    expect(screen.getByText(/Usually about 1m 28s here, from 3 upgrades/)).toBeTruthy();
    expect(names()[1]).toMatch(/usually 22s$/);
  });

  it("says when there is no usual time yet", () => {
    card([step("install", 10, null)]);
    expect(screen.getByText(/^No usual time yet/)).toBeTruthy();
  });

  it("shows the gateway step once it is heard, between the trial and the programs", () => {
    card([step("prepare", 95, 94), step("send", 94, 92), step("install", 90, 80), step("restart", 80, 70),
          step("trial", 70, 10), step("gateway", 10, null)]);
    expect(names().map((tip) => tip?.split(":")[0])).toEqual(
      ["Prepare", "Send", "Install", "Restart services", "60 s trial", "Gateway", "Programs"]);
  });
});

describe("an upgrade asked from away", () => {
  it("keeps its word and shows the relay beside it, the device in its name (the owner, 2026-12-21)", () => {
    const job: Job = { job_id: "job-2", project: "mulebox", job: "upgrade", branch: "1.161.2", state: "queued",
                       kind: "upgrade", via_relay: "alice-laptop", upgrade_steps: [] };
    render(<TipProvider><JobCard job={job} cores={8} total={1} /></TipProvider>);
    expect(screen.getByText("Upgrade")).toBeTruthy();
    expect(screen.getByRole("img", { name: "Asked from alice-laptop through the relay" })).toBeTruthy();
  });
});
