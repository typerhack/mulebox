import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { reply } from "../../lib/heldServer.testing";
import { countText, periodRange, periodWords } from "../../lib/periods";
import { runKind } from "../../lib/runKinds";
import type { Job, SmartAnswer } from "../../lib/types";
import { TipProvider } from "../../ui/Tip";
import { KindLine } from "../job/KindLine";
import { WaitRow } from "../jobs/WaitRow";
import { COLUMNS, HistoryTable, endedText } from "./HistoryTable";
import { HistoryPage } from "./HistoryPage";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); window.location.hash = ""; });

const NOW = new Date(2026, 11, 16, 15, 0).getTime() / 1000;
const done = (id: string, more: Partial<Job> = {}): Job => ({
  job_id: `job-01EXAMPLE${id}`, project: "example-app", job: "check", branch: "main", state: "finished", kind: "job",
  outcome: "passed", shown_state: "passed", finished_at: NOW - 600, duration_s: 372, client_os: "macOS", ...more,
});
const yes: SmartAnswer = { passed: true, why: "these files passed the full job", job: "check", job_id: "job-01EXAMPLE7F3K2A",
                           asked_at: NOW - 400, usual_s: 360, passed_at: new Date(2026, 11, 16, 14, 47).getTime() / 1000,
                           asked_in: { name: "Ask the node", started_at: 100 }, skipped: [{ name: "Test", started_at: 101 }] };
const no: SmartAnswer = { passed: false, why: "no full pass of exactly these files in the last 24 hours", job: "check", job_id: null,
                          asked_at: NOW - 400, usual_s: null };
const ROWS = [
  done("K2M9QD", { kind: "runner", run_kind: "ci", project: "example-org__example-app", job: "mulebox-gate", client: "github", smart: [yes] }),
  done("7F3K2A", { run_kind: "gate", gate: true }),
  done("5D1PXA", { run_kind: "related", scope: "related", narrows: "check", job: "related" }),
  done("G0A711", { kind: "runner", run_kind: "ci", project: "example-org__example-portal", job: "test", outcome: "failed", shown_state: "failed", smart: [no] }),
  done("U4C1ZK", { kind: "upgrade", run_kind: "upgrade", job: "upgrade", branch: "1.134.0" }),
  done("H1B822", { run_kind: "ordinary", job: "run" }),
];

describe("kinds and periods", () => {
  it("work out a kind from an older node's rows", () => {
    expect(runKind({ job_id: "a", state: "finished", kind: "runner" } as Job)).toBe("ci");
    expect(runKind({ job_id: "a", state: "finished", kind: "job", scope: "related" } as Job)).toBe("related");
    expect(runKind({ job_id: "a", state: "finished", kind: "job", gate: true } as Job)).toBe("gate");
    expect(runKind({ job_id: "a", state: "finished", kind: "job" } as Job)).toBe("ordinary");
  });

  it("ask for this browser's days and say the count", () => {
    const now = new Date(2026, 11, 16, 15, 0);
    expect(periodRange("yesterday", undefined, undefined, now)).toEqual(
      { from: new Date(2026, 11, 15).getTime() / 1000, to: new Date(2026, 11, 16).getTime() / 1000 });
    expect(periodRange("custom", "2026-12-12", "2026-12-14", now)).toEqual(
      { from: new Date(2026, 11, 12).getTime() / 1000, to: new Date(2026, 11, 15).getTime() / 1000 });
    expect(periodRange("all", undefined, undefined, now)).toEqual({});
    expect(countText({ total: 38, passed: 31, failed: 4, cancelled: 0, other: 3 }, periodWords("today")))
      .toEqual(["38 jobs", "today: 31 passed, 4 failed, 3 other"]);
    expect(endedText(NOW - 600, NOW)).toMatch(/^\d\d:\d\d( [AP]M)?$/);
    expect(endedText(NOW - 86400, NOW)).toMatch(/^yesterday /);
  });
});

describe("History's table", () => {
  it("is one grid: the heads and every row hold the same seven columns, in order", () => {
    render(<TipProvider><HistoryTable jobs={ROWS} now={NOW} /></TipProvider>);
    const table = screen.getByRole("table", { name: "Finished jobs" });
    const rows = within(table).getAllByRole("row");
    expect(rows.every((row) => row.parentElement === table && row.classList.contains("hist-row"))).toBe(true);
    expect(within(rows[0]).getAllByRole("columnheader").map((head) => head.textContent)).toEqual(COLUMNS);
    for (const row of rows.slice(1)) expect(within(row).getAllByRole("cell")).toHaveLength(COLUMNS.length);
    expect(table.textContent).not.toMatch(/CI example/);  // no stray "CI" before a project
  });

  it("names every kind and says what the node answered a smart CI run", () => {
    render(<TipProvider><HistoryTable jobs={ROWS} now={NOW} /></TipProvider>);
    const kinds = screen.getAllByRole("cell").filter((cell) => cell.classList.contains("hist-kind")).map((cell) => cell.textContent);
    expect(kinds).toEqual(["CI run, smartSkipped: passed on the node in job 7F3K2A", "Full gate", "Related, for check",
      "CI run, smartThe node said no: the node had no pass of these files", "Upgrade", "Ordinary"]);
    expect(screen.getByRole("link", { name: "job 7F3K2A" }).getAttribute("href")).toBe("#/job/job-01EXAMPLE7F3K2A");
  });
});

describe("the job page's line", () => {
  it("names the kind on every job, a skip with the job it rested on", () => {
    const { container, rerender } = render(<KindLine job={ROWS[0]} />);
    expect(container.textContent).toMatch(/^CI run, smart: skipped\. It asked the node, and these files had already passed the full gate in job 7F3K2A at \d\d:47( [AP]M)?\. Steps that wait on the answer were skipped, about 6m saved\.$/);
    rerender(<KindLine job={{ ...ROWS[0], smart: [{ ...yes, skipped: [] }] }} />);  // a yes the node cannot show skipped anything
    expect(container.textContent).toMatch(/^CI run, smart: the node said yes\. It asked the node, and these files had already passed the full gate in job 7F3K2A at [^.]+\.$/);
    rerender(<KindLine job={ROWS[1]} />);
    expect(container.textContent).toMatch(/^Full gate for main\. It ran every test\./);
    rerender(<KindLine job={ROWS[2]} />);
    expect(container.textContent).toMatch(/^Related, for check\. Only the tests/);
    const no = { ...yes, passed: false, why: "no full pass of exactly these files in the last 24 hours", skipped: [] };
    rerender(<KindLine job={{ ...ROWS[0], smart: [no] }} />);  // a no: only what the node said, never what then ran
    expect(container.textContent).toBe("CI run, smart: the node said no. It asked the node: the node had no pass of these files.");
    rerender(<KindLine job={ROWS[5]} />);
    expect(container.textContent).toMatch(/^Ordinary job\./);
  });
});

describe("the waiting line", () => {
  it("has the kind in a column of its own, and no mark beside the name", () => {
    const job: Job = { job_id: "job-1", project: "example-app", job: "check", state: "queued", kind: "job", position: 1, run_kind: "gate", gate: true };
    const { container } = render(<TipProvider><ol><WaitRow job={job} total={1} machineCount={1} /></ol></TipProvider>);
    const side = container.querySelector(".wait-side") as HTMLElement;
    expect(side.firstElementChild?.className).toBe("wait-kind");
    expect(side.firstElementChild?.textContent).toBe("Full gate");
    expect(container.textContent?.match(/Full gate/g)).toHaveLength(1);
  });
});

describe("the History page", () => {
  it("asks for the period, says its count and counts each kind in the Kind filter", async () => {
    const asked: string[] = [];
    vi.stubGlobal("fetch", vi.fn((url: string) => {
      asked.push(url);
      return reply({ jobs: ROWS, next_before: null, choices: {}, counts: { total: 38, passed: 31, failed: 4, cancelled: 0, other: 3 },
                     kinds: { gate: 4, related: 17, ordinary: 6, ci: 9, upgrade: 2, hold: 0 } });
    }));
    window.location.hash = "#/history";
    render(<TipProvider><HistoryPage /></TipProvider>);
    await screen.findByText("38 jobs");
    expect(screen.getByText("today: 31 passed, 4 failed, 3 other")).toBeTruthy();
    expect(new URL(asked[0], "http://x").searchParams.get("from")).not.toBeNull();
    expect(screen.getByRole("option", { name: "Full gate (4)" })).toBeTruthy();
    expect(screen.getByRole("option", { name: "Agent jobs (27)" })).toBeTruthy();  // 4 + 17 + 6
    fireEvent.click(screen.getByRole("radio", { name: "Last 7 days" }));
    await waitFor(() => expect(window.location.hash).toBe("#/history?period=7d"));
    fireEvent.click(screen.getByRole("radio", { name: "Custom" }));
    await waitFor(() => expect(window.location.hash).toMatch(/period=custom&from=\d{4}-\d\d-\d\d&to=/));
    expect(screen.getByLabelText("From")).toBeTruthy();
  });

  it("never pages one set of filters with another's cursor, nor shows an older answer", async () => {
    const waiting: { url: string; answer: (body: unknown) => Promise<void> }[] = [];
    vi.stubGlobal("fetch", vi.fn((url: string) => new Promise((resolve) => {
      waiting.push({ url, answer: (body) => act(async () => { resolve(await reply(body)); }) });
    })));
    const page = (rows: Job[], total: number) => ({ jobs: rows, next_before: 123, choices: {},
      counts: { total, passed: total, failed: 0, cancelled: 0, other: 0 }, kinds: {} });
    window.location.hash = "#/history";
    render(<TipProvider><HistoryPage /></TipProvider>);
    await waitFor(() => expect(waiting).toHaveLength(1));
    await waiting[0].answer(page([ROWS[1]], 38));
    expect(screen.getByRole("button", { name: "Load more" })).toBeTruthy();
    fireEvent.click(screen.getByRole("radio", { name: "Last 7 days" }));
    await waitFor(() => expect(waiting).toHaveLength(2));
    expect(screen.queryByRole("button", { name: "Load more" })).toBeNull();  // today's cursor gone
    fireEvent.click(screen.getByRole("radio", { name: "Today" }));
    await waitFor(() => expect(waiting).toHaveLength(3));
    await waiting[2].answer(page([ROWS[2]], 5));  // today again, answered first
    await waiting[1].answer(page([ROWS[4]], 99));  // the week's, late: not for these filters
    expect(screen.getByText("5 jobs")).toBeTruthy();
    expect(screen.queryByText("99 jobs")).toBeNull();
    expect(screen.queryByText("upgrade")).toBeNull();
  });
});
