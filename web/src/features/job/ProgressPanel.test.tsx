import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { JobDetail, Progress } from "../../lib/types";
import { ProgressPanel } from "./ProgressPanel";

const narrow = (matches: boolean) => vi.stubGlobal("matchMedia", () => ({
  matches, addEventListener() {}, removeEventListener() {},
}));
beforeEach(() => narrow(false));
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const progress: Progress = { pct: 45, source: "counter", runner: "pytest", text: "45%", whole: 58 };
const job = (over: Partial<JobDetail> = {}): JobDetail => ({
  job_id: "job-1", project: "example-app", job: "check", state: "running", kind: "job",
  doing: { stage: "command", progress },
  usual: { runs: 5, stages: { prepare: 8, install: 50, setup: 12, command: 120, cleanup: 4 } },
  steps: [{ stage: "prepare", started_at: 0, finished_at: 7 }, { stage: "install", started_at: 7, finished_at: 109 },
          { stage: "setup", started_at: 109, finished_at: 120 }, { stage: "command", started_at: 120, finished_at: null }],
  ...over,
});
const show = (over: Partial<JobDetail> = {}) => render(<ProgressPanel job={job(over)} live={null} now={167} />);
const steps = () => within(screen.getByRole("list", { name: "Stages" })).getAllByRole("listitem");

describe("a job page's Progress panel", () => {
  it("is not there for a finished job or one with nothing to tell", () => {
    show({ state: "finished" });
    expect(screen.queryByRole("region", { name: "Progress" })).toBeNull();
    show({ doing: { stage: "command", progress: null } });
    expect(screen.queryByRole("region", { name: "Progress" })).toBeNull();
  });

  it("gives the whole job's figure, where it is and what it came from", () => {
    show();
    expect(screen.getByText("about 58%")).toBeTruthy();
    expect(screen.getByText("of the whole job; stage 4 of 5, command: 45% by pytest's own count")).toBeTruthy();
    expect(screen.getByText("an estimate")).toBeTruthy();
    expect(screen.getByRole("meter", { name: /^Progress about 58%/ }).className).toContain("meter-est");
    expect(screen.getByText(/never says 100% while the job runs/)).toBeTruthy();
  });

  it("steps through every stage: done, now and next, each with its times", () => {
    show();
    const items = steps();
    expect(items.map((li) => li.getAttribute("data-state"))).toEqual(["done", "done", "done", "now", "next"]);
    expect(items.every((li) => li.tabIndex === 0)).toBe(true);
    expect(items[1].getAttribute("aria-label")).toBe("install, done, took 1m 42s, usually 50s");
    expect(items[3].querySelector(".tip")?.textContent).toBe("47s so far, usually 2m 00s");
    expect(items[4].querySelector(".tip")?.textContent).toBe("usually 4s");
  });

  it("has the stage times closed under the bar, a table when opened", () => {
    const { container } = show();
    const box = container.querySelector("details");
    expect(box?.open).toBe(false);
    fireEvent.click(screen.getByText("Stage times"));
    const table = within(box as HTMLElement).getByRole("table");
    const rows = within(table).getAllByRole("row").map((r) => r.textContent);
    expect(rows).toEqual(["StageTookUsually", "done: prepare7s8s", "done: install1m 42s50s", "done: setup11s12s",
                          "now: command47s so far2m 00s", "next: cleanup4s"]);
  });

  it("lists the stages in the steps' place on a narrow screen", () => {
    narrow(true);
    show();
    expect(screen.queryByRole("list", { name: "Stages" })).toBeNull();
    expect(screen.queryByText("Stage times")).toBeNull();
    expect(screen.getAllByRole("row").map((r) => r.textContent)).toContain("done: install1m 42s50s");
  });

  it("has only the bar with no stages, and counts with no history", () => {
    show({ usual: null, steps: [], doing: { stage: null, progress: { ...progress, whole: null } } });
    expect(screen.queryByRole("list", { name: "Stages" })).toBeNull();
    expect(screen.getByText("45%")).toBeTruthy();
    expect(screen.getByText("counted")).toBeTruthy();
  });
});
