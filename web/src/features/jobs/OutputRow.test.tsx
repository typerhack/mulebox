import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { boostedLittle, freeCores, outputView } from "../../lib/output";
import type { Doing, Job, Machine } from "../../lib/types";
import { machinesStore } from "../../state/live";
import { TipProvider } from "../../ui/Tip";
import { JobCard } from "./JobCard";

afterEach(() => { cleanup(); machinesStore.set(null); });

const now = () => Date.now() / 1000;
const card = (doing: Doing, more: Partial<Job> = {}) => {
  const job: Job = { job_id: "job-1", project: "example-app", job: "guards", state: "running", kind: "job",
                     worker: "build-1", doing, ...more };
  return render(<TipProvider><JobCard job={job} cores={8} total={1} /></TipProvider>);
};
const node = (cpu_pct: number) => machinesStore.set({ machines: [{ name: "build-1", state: "busy", slots: 2,
  free_slots: 0, capabilities: [], cpu_pct, cores: 8, jobs: [] } as Machine], total: 1, online: 1, free_slots: 0 });

describe("the output view", () => {
  it("is fresh within seconds, plain after, dim once quiet", () => {
    const at = 1000;
    expect(outputView({ last_line: "ok 12", output_at: at }, at + 2)).toMatchObject({ ago: "2s ago", fresh: true, old: false });
    expect(outputView({ last_line: "ok 12", output_at: at }, at + 15)).toMatchObject({ fresh: false, old: false });
    expect(outputView({ last_line: "ok 12", output_at: at }, at + 124)).toMatchObject({ ago: "2m 04s ago", old: true });
  });

  it("is nothing with no line or no time, and never a negative age", () => {
    expect(outputView({ last_line: "  ", output_at: 1 }, 2)).toBeNull();
    expect(outputView({ last_line: "x", output_at: null }, 2)).toBeNull();
    expect(outputView({ last_line: "x", output_at: 10 }, 5)?.ago).toBe("0s ago");
  });

  it("calls a boost using little only with a core free beside it", () => {
    expect(freeCores(8, 50)).toBe(4);
    expect(freeCores(8, null)).toBeNull();
    expect(freeCores(10, 90)).toBe(1);
    expect(boostedLittle(true, 4)).toBe(true);
    expect(boostedLittle(true, 0.5)).toBe(false);
    expect(boostedLittle(false, 4)).toBe(false);
    expect(boostedLittle(true, null)).toBe(false);
  });
});

describe("a card's Output row", () => {
  it("shows the last line and its age on a card with no progress bar", () => {
    card({ stage: "command", cpu_pct: 0, last_line: "ok 41 - guards/path.sh", output_at: now() - 1 });
    expect(screen.getByLabelText(/^Output 1s ago: ok 41 - guards\/path\.sh$/)).toBeTruthy();
    expect(document.querySelector(".output-cursor")).not.toBeNull();
  });

  it("dims a line once the job is quiet", () => {
    card({ stage: "command", cpu_pct: 0, last_line: "Running migrations...", output_at: now() - 124 });
    expect(screen.getByText("Running migrations...").parentElement?.className).toContain("old");
    expect(document.querySelector(".output-cursor")).toBeNull();
  });

  it("is not there beside a progress bar", () => {
    card({ stage: "command", cpu_pct: 320, last_line: "ok 12", output_at: now() - 1,
           progress: { pct: 45, source: "counter", runner: "pytest", done: 45, total: 100, text: "45%", whole: null } });
    expect(screen.queryByText("ok 12")).toBeNull();
  });

  it("is there beside a count with no total", () => {
    card({ stage: "command", cpu_pct: 20, last_line: "ok 466", output_at: now() - 1,
           progress: { pct: null, source: "count", runner: "vitest", done: 466, total: null, text: "466 tests so far", whole: null } });
    expect(screen.getByText("ok 466")).toBeTruthy();
  });

  it("says a boosted job uses what it asks when its node has cores free", () => {
    node(20);
    card({ stage: "command", cpu_pct: 40, last_line: "ok 1", output_at: now() - 1 }, { boost: true });
    expect(screen.getByText("Boosted, using what it asks")).toBeTruthy();
    cleanup();
    node(95);
    card({ stage: "command", cpu_pct: 40, last_line: "ok 1", output_at: now() - 1 }, { boost: true });
    expect(screen.queryByText("Boosted, using what it asks")).toBeNull();
  });
});
