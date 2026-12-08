import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import type { Progress } from "../../lib/types";
import { CiProgress } from "./CiProgress";

afterEach(cleanup);

const progress: Progress = { pct: 40, whole: 40, source: "stages", runner: null, stage: "Run tests", runs: 3,
                             step: 4, steps: 10, text: "about 40% (step 4 of 10, ...)" };

describe("a GitHub job's progress on its Steps panel", () => {
  it("gives the whole job's figure with the step it is on, one soft bar, never a warning colour", () => {
    render(<CiProgress progress={progress} />);
    expect(screen.getByText("about 40%")).toBeTruthy();
    expect(screen.getByText(/^of the whole job; estimate: step 4 of 10, Run tests/)).toBeTruthy();
    const bar = screen.getByRole("meter", { name: "Progress about 40% of the whole job" });
    expect(bar.className).toContain("meter-est");
    expect(bar.hasAttribute("data-level")).toBe(false);
    expect(screen.getByText(/never says 100% while the job runs/)).toBeTruthy();
  });

  it("is not there when nothing tells", () => {
    render(<CiProgress progress={null} />);
    expect(screen.queryByRole("region", { name: "Progress" })).toBeNull();
  });
});
