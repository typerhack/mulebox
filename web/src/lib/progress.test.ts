import { describe, expect, it } from "vitest";

import { countView, progressView, stepsOf } from "./progress";
import type { JobDetail, Progress } from "./types";

const pytest: Progress = { pct: 45, source: "counter", runner: "pytest", done: 45, total: 100,
                           text: "45% (pytest's own counter)", whole: null };

describe("a job's progress in words", () => {
  it("is nothing when nothing tells", () => {
    expect(progressView(null)).toBeNull();
    expect(progressView(undefined)).toBeNull();
  });

  it("is exact for the runner's own count alone", () => {
    expect(progressView(pytest, "command")).toEqual({ value: 45, exact: true, whole: false, figure: "45%",
      source: "45% by pytest's own count", byStage: false });
    const pw = progressView({ ...pytest, runner: "playwright", done: 120, total: 340, pct: 35 });
    expect(pw?.source).toBe("120 of 340 tests, by Playwright's own count");
  });

  it("is about the whole job once stages are known, naming the stage", () => {
    const view = progressView({ ...pytest, whole: 58 }, "command");
    expect(view).toMatchObject({ value: 58, exact: false, whole: true, figure: "about 58%",
      source: "command: 45% by pytest's own count" });
  });

  it("is an estimate for tests against the last pass, cargo's growing count and stages", () => {
    const tests = progressView({ pct: 40, source: "tests", runner: "cargo", done: 136, total: 340, text: "t", whole: null });
    expect(tests).toMatchObject({ figure: "about 40%", source: "about 40%, 136 tests so far of the 340 its last pass ran" });
    const cargo = progressView({ pct: 50, source: "counter", runner: "cargo", done: 10, total: 20, text: "c", whole: null });
    expect(cargo?.exact).toBe(false);
    const stages = progressView({ pct: 21, source: "stages", stage: "install", runs: 5, text: "s", whole: 21 }, "install");
    expect(stages).toMatchObject({ figure: "about 21%", byStage: true,
      source: "estimate: in install, against the usual length of each stage over 5 runs" });
  });

  it("falls back to the coordinator's sentence for a source it does not know", () => {
    expect(progressView({ pct: 3, source: "other", text: "about 3% (something)", whole: 9 }, "command")?.source)
      .toBe("about 3% (something)");
  });
});

const job = (over: Partial<JobDetail> = {}): JobDetail => ({
  job_id: "job-1", project: "example-app", job: "check", state: "running", kind: "job",
  usual: { runs: 5, stages: { prepare: 8, install: 50, setup: 12, command: 120, cleanup: 4 } },
  steps: [{ stage: "prepare", started_at: 0, finished_at: 7 }, { stage: "install", started_at: 7, finished_at: 109 },
          { stage: "setup", started_at: 109, finished_at: 120 }, { stage: "command", started_at: 120, finished_at: null }],
  ...over,
});

describe("a job's stages as steps", () => {
  it("are done, now and next, with their times", () => {
    const rows = stepsOf(job(), "command", 167);
    expect(rows.map((r) => r.state)).toEqual(["done", "done", "done", "now", "next"]);
    expect(rows[1].tip).toBe("took 1m 42s, usually 50s");
    expect(rows[3].tip).toBe("47s so far, usually 2m 00s");
    expect(rows[4]).toMatchObject({ took: null, tip: "usually 4s" });
  });

  it("come from the rows so far with no usual lengths", () => {
    const rows = stepsOf(job({ usual: null }), "command", 130);
    expect(rows.map((r) => r.name)).toEqual(["prepare", "install", "setup", "command"]);
    expect(rows[3].tip).toBe("10s so far");
    expect(stepsOf(job({ usual: null, steps: [] }), null, 0)).toEqual([]);
  });
});

describe("tests counted with nothing to measure them against (M33.10)", () => {
  const counted: Progress = { pct: null, source: "count", runner: "vitest", done: 466, total: null,
                              text: "466 tests so far (vitest; nothing earlier to measure against, so no percentage)", whole: null };

  it("says the count, never a percentage", () => {
    expect(progressView(counted)).toBeNull();
    expect(countView(counted)).toEqual({ done: 466, runner: "vitest",
      line: "466 tests so far by vitest, nothing earlier to measure against" });
    expect(countView({ ...counted, done: 1 })?.line).toBe("1 test so far by vitest, nothing earlier to measure against");
  });

  it("is nothing for any other source or no count", () => {
    expect(countView(pytest)).toBeNull();
    expect(countView({ ...counted, done: 0 })).toBeNull();
    expect(countView(null)).toBeNull();
  });
});
