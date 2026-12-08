import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import type { Job, Progress } from "../../lib/types";
import { TipProvider } from "../../ui/Tip";
import { JobCard } from "./JobCard";

afterEach(cleanup);

const counted: Progress = { pct: 45, source: "counter", runner: "pytest", done: 45, total: 100, text: "45%", whole: null };
const card = (progress: Progress | null) => {
  const job: Job = { job_id: "job-1", project: "example-app", job: "check", state: "running", kind: "job",
                     doing: { stage: "command", cpu_pct: 320, download: null, progress } };
  return render(<TipProvider><JobCard job={job} cores={8} total={1} /></TipProvider>);
};
const meter = () => screen.getByRole("meter", { name: /^Progress/ });

describe("a card's Progress row", () => {
  it("is not there when nothing tells", () => {
    card(null);
    expect(screen.queryByText("Progress")).toBeNull();
    expect(screen.getAllByRole("meter")).toHaveLength(1);
  });

  it("is under Cores, solid and plain for the runner's own count", () => {
    card(counted);
    const names = screen.getAllByRole("meter").map((m) => m.getAttribute("aria-label") ?? "");
    expect(names[0]).toMatch(/^Cores/);
    expect(names[1]).toMatch(/^Progress 45%/);
    expect(meter().getAttribute("aria-valuenow")).toBe("45");
    expect(meter().className).not.toContain("meter-est");
    expect(meter().hasAttribute("data-level")).toBe(false);
    expect(screen.getByText("45%")).toBeTruthy();
    expect(screen.getByText("45% by pytest's own count")).toBeTruthy();
  });

  it("fills soft to the whole job, about, with the stage named under it", () => {
    card({ ...counted, whole: 92 });
    expect(meter().getAttribute("aria-valuenow")).toBe("92");
    expect(meter().className).toContain("meter-est");
    expect(meter().hasAttribute("data-level")).toBe(false);
    expect(screen.getByText("about 92%")).toBeTruthy();
    expect(screen.getByText("command: 45% by pytest's own count")).toBeTruthy();
  });

  it("on a GitHub job's card says the step, of how many, as an estimate never in warning colours", () => {
    const ci: Progress = { pct: 93, whole: 93, source: "stages", runner: null, stage: "Run tests", runs: 5,
                           step: 4, steps: 10, text: "about 93% (step 4 of 10, Run tests, ...)" };
    const job: Job = { job_id: "job-2", project: "example-org__example-app", job: "test", state: "running",
                       kind: "runner", doing: { stage: null, step: "Run tests", cpu_pct: 100, download: null, progress: ci } };
    render(<TipProvider><JobCard job={job} cores={8} total={1} /></TipProvider>);
    expect(meter().className).toContain("meter-est");
    expect(meter().hasAttribute("data-level")).toBe(false);
    expect(screen.getByText("about 93%")).toBeTruthy();
    expect(screen.getByText("estimate: step 4 of 10, Run tests, against the usual length of each step over 5 runs")).toBeTruthy();
  });

  it("with too few runs says the step counted against the job's own list", () => {
    card({ pct: 30, whole: 30, source: "steps", runner: null, stage: "Build", step: 4, steps: 10, text: "about 30%" });
    expect(screen.getByText("estimate: step 4 of 10, counting the steps the job lists; fewer than 3 passed runs to time them by")).toBeTruthy();
  });
});
