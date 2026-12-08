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
});
