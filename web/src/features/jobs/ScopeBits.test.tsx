import { cleanup, render as draw, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it } from "vitest";

import type { Job } from "../../lib/types";
import { TipProvider } from "../../ui/Tip";
import { ScopeMark, ScopeSentence, relatedEnd } from "./ScopeBits";

afterEach(cleanup);
const render = (ui: ReactNode) => draw(<TipProvider>{ui}</TipProvider>);

const job = (more: Partial<Job>): Job => ({ job_id: "job-1", project: "example-app", job: "related", kind: "job", state: "running", ...more });

describe("related or full (M33.12)", () => {
  it("marks a related run until it ends, naming the job it stands in for", () => {
    render(<ScopeMark job={job({ scope: "related", narrows: "check" })} />);
    expect(screen.getByText("Related")).toBeTruthy();
    expect(screen.getByText("check")).toBeTruthy();
  });

  it("gives an ended related run its own words, never a pass", () => {
    const ended = { state: "finished", outcome: "passed", shown_state: "passed", scope: "related", narrows: "check" };
    expect(relatedEnd(job(ended))).toEqual({ state: "related_passed", word: "Related passed" });
    expect(relatedEnd(job({ ...ended, tests: { verdict: "unreached" } }))).toEqual({ state: "unreached", word: "No test reached" });
    expect(relatedEnd(job({ ...ended, outcome: "failed", shown_state: "failed" }))?.word).toBe("Related failed");
    expect(relatedEnd(job({ ...ended, scope: null }))).toBeNull();
    const { container } = render(<ScopeMark job={job(ended)} />);
    expect(container.textContent).toBe("");
  });

  it("marks a full gate and says so on its page; other jobs get nothing", () => {
    render(<><ScopeMark job={job({ job: "check", gate: true })} /><ScopeSentence job={job({ job: "check", gate: true })} /></>);
    expect(screen.getByText("Full gate")).toBeTruthy();
    expect(screen.getByText("The full gate.")).toBeTruthy();
    const { container } = render(<ScopeMark job={job({ job: "lint" })} />);
    expect(container.textContent).toBe("");
  });
});
