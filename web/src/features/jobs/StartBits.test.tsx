import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { choiceText, inAbout, startView } from "../../lib/estimate";
import { jobGroups } from "../../lib/menu";
import type { Estimate, Job } from "../../lib/types";
import { TipProvider } from "../../ui/Tip";
import { WaitRow } from "./WaitRow";

afterEach(cleanup);

const NOW = 10_000;
const waiting = (estimate: Estimate, more: Partial<Job> = {}): Job =>
  ({ job_id: "job-1", project: "example-app", job: "check", state: "queued", kind: "job", position: 2, estimate, ...more });
const row = (job: Job) => render(<TipProvider><ol><WaitRow job={job} total={3} machineCount={1} /></ol></TipProvider>);

describe("a start in words", () => {
  it("is now under a minute, else to the minute", () => {
    expect(inAbout(20)).toBe("now");
    expect(inAbout(4 * 60 + 20)).toBe("4m");
    expect(inAbout(65 * 60)).toBe("1h 05m");
  });

  it("gives the end, or says it is not known", () => {
    expect(startView({ start_at: NOW + 240, end_at: NOW + 432 }, NOW)).toMatchObject({ figure: "4m", end: "done in about 7m" });
    expect(startView({ start_at: NOW + 240 }, NOW)?.end).toMatch(/not known/);
  });

  it("is never a figure when not known, and names who ahead", () => {
    const rows = [{ job_id: "job-x", project: "docs-site", job: "links", state: "queued", kind: "job" } as Job];
    expect(startView({ unknown_ahead: ["job-x"] }, NOW, rows)).toMatchObject(
      { figure: null, unknown: "docs-site / links ahead has no known end yet" });
  });

  it("says when resumed for a paused job", () => {
    expect(startView({ none: "paused" }, NOW)?.figure).toBe("when resumed");
  });

  it("is never now while it waits for another job to end", () => {
    const rows = [{ job_id: "job-x", project: "docs-site", job: "links", state: "running", kind: "job" } as Job];
    expect(startView({ start_at: NOW, end_at: NOW + 60, after: "job-x" }, NOW, rows)).toMatchObject(
      { figure: "when free", freeing: true, waits: "starts when docs-site / links on its branch ends" });
    expect(startView({ start_at: NOW - 5, late: "job-x" }, NOW, rows)).toMatchObject(
      { figure: "when free", waits: "starts when docs-site / links ends, past its usual time" });
    expect(startView({ start_at: NOW + 300, after: "job-x" }, NOW, rows)).toMatchObject(
      { figure: "5m", freeing: false, waits: "starts when docs-site / links on its branch ends" });
  });

  it("says by how much a run passes GitHub's limit", () => {
    const view = startView({ start_at: NOW + 510, end_at: NOW + 1530, likely_cancelled: true, limit_min: 30,
                             sent_at: NOW - 390 }, NOW);
    expect(view?.cancel).toBe("done about 32m into GitHub's 30m limit");
    const just = startView({ start_at: NOW + 60, end_at: NOW + 1820, likely_cancelled: true, limit_min: 30, sent_at: NOW }, NOW);
    expect(just?.cancel).toBe("done about 31m into GitHub's 30m limit");
  });

  it("puts each choice in words", () => {
    expect(choiceText({ kind: "boost", start_at: NOW + 240 }, NOW)).toEqual({ name: "Boost", gives: "starts in about 4m" });
    expect(choiceText({ kind: "boost" }, NOW)?.gives).toBe("goes first");
    expect(choiceText({ kind: "elsewhere", node: "build-2" }, NOW)?.name).toBe("build-2 is free now");
    expect(choiceText({ kind: "nonsense" }, NOW)).toBeNull();
  });
});

describe("a waiting row's start", () => {
  it("stands as a figure with its end as the tip", () => {
    row(waiting({ start_at: Date.now() / 1000 + 240, end_at: Date.now() / 1000 + 432 }));
    expect(screen.getByText("4m").closest("[title]")?.getAttribute("title")).toBe("Starts in about 4m, done in about 7m");
  });

  it("is not known with who ahead on the reason's line", () => {
    row(waiting({ unknown_ahead: ["job-01ABCDEF"] }));
    expect(screen.getByText("not known")).toBeTruthy();
    expect(screen.getByText("ABCDEF ahead has no known end yet")).toBeTruthy();
  });

  it("names the job on its branch once", () => {
    row(waiting({ start_at: Date.now() / 1000, after: "job-01ABCDEF" }, { branch_busy: "job-01ABCDEF" }));
    expect(screen.getByText("when free")).toBeTruthy();
    expect(screen.getByText("starts when ABCDEF on its branch ends")).toBeTruthy();
    expect(screen.queryByText(/is running on this branch/)).toBeNull();
  });

  it("warns of a run likely cancelled", () => {
    row(waiting({ start_at: Date.now() / 1000 + 510, end_at: Date.now() / 1000 + 1530, likely_cancelled: true }));
    expect(screen.getByText(/Likely to be cancelled: its estimated end passes/)).toBeTruthy();
  });
});

describe("the three dots", () => {
  it("lead with the choices, the boost saying what it would change", () => {
    const groups = jobGroups(waiting({ start_at: NOW + 900, choices: [{ kind: "boost", start_at: NOW + 240 },
                                                                        { kind: "elsewhere", node: "build-2" }] }), 3, NOW);
    expect(groups[0].map((i) => i.label)).toEqual(["Boost", "build-2 is free now"]);
    expect(groups[0][0].hint).toBe("Starts in about 4m, ahead of every waiting job not boosted");
    expect(groups.flat().filter((i) => i.id === "boost")).toHaveLength(1);
  });

  it("keep the plain boost when the node gives no choice", () => {
    const groups = jobGroups(waiting({ start_at: NOW + 60 }), 3, NOW);
    expect(groups.flat().find((i) => i.id === "boost")?.hint).toBe("Goes first, then gets its machine to itself");
  });
});
