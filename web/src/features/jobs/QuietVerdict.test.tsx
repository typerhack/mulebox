// A quiet job that is fine says so on its card's foot (M33.13, placement 1 of
// docs/design-system/m33/quiet-working.html): in ink and regular weight, opening to the
// coordinator's sentence; the Output row keeps its ink while it holds; a runner's dots are counted.

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { looksView } from "../../lib/looks";
import { countView } from "../../lib/progress";
import type { Doing, Job, Looks } from "../../lib/types";
import { connStore } from "../../state/live";
import { TipProvider } from "../../ui/Tip";
import { JobCard } from "./JobCard";

const NOW = 1_800_000_000;
const WORKING: Looks = { verdict: "quiet_working", figure: "reading and writing 3.1 MB/s", stage: "command", limit_s: 120,
  since: NOW - 45, quiet_s: 45, holds_until: NOW + 26, text: "Quiet, still working: no output for 45s, and reading and writing 3.1 MB/s." };
const USUAL: Looks = { verdict: "quiet_usual", stage: "command", limit_s: 300, since: NOW - 70, quiet_s: 70,
  usual_gap_s: 150, usual_runs: 5, holds_until: NOW + 80,
  text: "Quiet, as usual: no output for 1m 10s; up to 2m 30s between lines is usual in stage command, from its last 5 passed runs." };
const doing = (more: Partial<Doing> = {}): Doing =>
  ({ stage: "command", cpu_pct: 0, last_line: "webpack 5.91.0 compiling production bundle", output_at: NOW - 70, ...more });
const job = (looks: Looks | null, more: Partial<Job> = {}): Job => ({
  job_id: "job-01EXAMPLEA41F9C", project: "example-app", job: "build", state: "running", kind: "job",
  worker: "build-1", doing: doing(), looks, ...more,
});
const card = (row: Job) => render(<TipProvider><JobCard job={row} cores={8} total={1} /></TipProvider>);

beforeEach(() => { vi.useFakeTimers(); vi.setSystemTime(NOW * 1000); });
afterEach(() => { cleanup(); vi.useRealTimers(); connStore.set({ state: "connecting", text: "Connecting" }); });

describe("a calm verdict", () => {
  it("words each with its figure, in the calm level", () => {
    expect(looksView(job(WORKING), NOW)).toMatchObject({ label: "Quiet, still working", level: "calm",
      figure: "reading and writing 3.1 MB/s" });
    expect(looksView(job(USUAL), NOW + 5)).toMatchObject({ label: "Quiet, as usual", level: "calm",
      figure: "1m 15s, up to 2m 30s is usual here" });
  });

  it.each([[WORKING, "Quiet, still working", "lucide-activity"], [USUAL, "Quiet, as usual", "lucide-timer"]])(
    "is a line on the foot in ink, regular weight, that opens to the sentence", (looks, label, icon) => {
      card(job(looks));
      const line = screen.getByRole("button", { name: new RegExp(label) });
      const svg = line.querySelector("svg");
      expect(svg?.getAttribute("class")).toContain("text-ink-2");
      expect(svg?.getAttribute("class")).toContain(icon);
      expect(svg?.getAttribute("class")).not.toContain("status-icon");
      expect(line.querySelector("b")).toBeNull();
      expect(screen.getByText(label).tagName).toBe("SPAN");
      fireEvent.click(line);
      expect(screen.getByText(looks.text as string)).toBeTruthy();
      expect(screen.getByText("Open its log")).toBeTruthy();
    });

  it("keeps the Output row in ink while it holds", () => {
    card(job(USUAL));
    expect(screen.getByText(/webpack 5\.91\.0/).parentElement?.className).not.toContain("old");
    cleanup();
    card(job(null));
    expect(screen.getByText(/webpack 5\.91\.0/).parentElement?.className).toContain("old");
  });

  it("goes once its evidence ends, never outliving it", () => {
    expect(looksView(job(WORKING), NOW + 26)).not.toBeNull();
    expect(looksView(job(WORKING), NOW + 27)).toBeNull();          // the move is over 30 s old
    expect(looksView(job(USUAL), NOW + 80)?.figure).toBe("2m 30s, up to 2m 30s is usual here");
    expect(looksView(job(USUAL), NOW + 81)).toBeNull();            // past the stage's usual quiet
    expect(looksView(job({ ...WORKING, holds_until: undefined }), NOW)).toBeNull();
    expect(looksView(job(WORKING), NOW, false)).toBeNull();        // the page does not hear the node
  });

  it("leaves the card, and the Output row dims, while the page is not connected", () => {
    connStore.set({ state: "lost", text: "Reconnecting", heard: (NOW - 5) * 1000 });
    card(job(USUAL));
    expect(screen.queryByRole("button", { name: /Quiet, as usual/ })).toBeNull();
    expect(screen.getByText(/webpack 5\.91\.0/).parentElement?.className).toContain("old");
  });

  it("is never a bare Working", () => {
    const { container } = card(job({ verdict: "working", text: "" }));
    expect(container.textContent).not.toMatch(/Working|Quiet,/);
  });
});

describe("a runner's dots", () => {
  const dots = { pct: null, source: "count", runner: "dots", done: 120, total: null, text: "", whole: null };

  it("say what they mean", () => {
    expect(countView(dots)?.line).toBe("About 120 tests passed so far, counted from the runner's dots");
  });

  it("show as the count line alone: no Output row pairs an older line with their age", () => {
    // while only dots arrive the node sends no last line (worker/steps.py), so nothing old reads as fresh
    card(job(null, { doing: doing({ last_line: null, output_at: NOW - 1, progress: dots }) }));
    expect(screen.getByText("About 120 tests passed so far, counted from the runner's dots")).toBeTruthy();
    expect(screen.queryByText("Output")).toBeNull();
    expect(screen.queryByText(/ago$/)).toBeNull();
    expect(document.body.textContent).not.toMatch(/\.\.\.\./);
  });
});
