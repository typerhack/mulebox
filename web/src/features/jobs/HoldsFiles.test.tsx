import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { tokenStore } from "../../lib/api";
import type { Job, JobDetail, Machine } from "../../lib/types";
import { machinesStore, queueStore } from "../../state/live";
import { TipProvider } from "../../ui/Tip";
import { FilesPanel } from "../job/FilesPanel";
import { Slots, shownState } from "../machines/parts";
import { DoneList } from "./DoneList";
import { JobsBox } from "./JobsBox";

const NOW = Date.now() / 1000;
const job = (id: string, more: Partial<Job>): Job =>
  ({ job_id: `job-01EXAMPLE${id}`, project: "example-app", job: "check", state: "queued", kind: "job", ...more });
const hold = (id: string, more: Partial<Job>): Job =>
  job(id, { kind: "hold", project: "mulebox", job: "hold", branch: "the whole node", client: "dev-1", pinned_worker: "build-1", ...more });
const machine = (more: Partial<Machine> = {}): Machine =>
  ({ name: "build-1", state: "busy", slots: 2, free_slots: 0, capabilities: [], jobs: [], cores: 8, ...more });
const HELD = hold("H0LD01", { state: "running", worker: "build-1", section: "running", started_at: NOW - 1800, elapsed_s: 1800,
                              hold: { slots: 0, for_s: 7200, until: NOW + 5400 } });
const WAITS = hold("H0LD02", { position: 1, section: "queued", elapsed_s: 30, hold: { slots: 1, for_s: 5400 }, branch: "1 slot",
                               waiting_for: "it takes build-1 once its slots are free and nothing ahead in line could start there" });

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  localStorage.clear();
  tokenStore.set(undefined);
  queueStore.set({ snapshot: null, at: 0 });
  machinesStore.set(null);
});

function show(running: Job[], queued: Job[]) {
  tokenStore.set("tok");
  queueStore.set({ at: performance.now(), snapshot: { now: NOW, running, queued, recent: [] } });
  machinesStore.set({ machines: [machine({ held_slots: 2, held: { job_id: HELD.job_id, client: "dev-1", until: NOW + 5400 } })],
                      total: 1, online: 1, free_slots: 0 });
  render(<TipProvider><JobsBox /></TipProvider>);
}

describe("a hold in the Jobs box", () => {
  it("is a card where running jobs sit, with its holder, time left and a hand", () => {
    show([HELD], [job("W1", { position: 1, section: "queued", can_run_on: ["build-1"], waiting_for: "build-1 is held (the whole node) by dev-1" })]);
    const card = screen.getByRole("article", { name: "build-1 held by dev-1" });
    expect(card.textContent).toContain("Held by dev-1");
    expect(card.textContent).toContain("the whole node");
    expect(card.textContent).toMatch(/1h (29|30)m left/);
    expect(card.textContent).toContain("Nothing starts on build-1 meanwhile.");
    expect(within(card).getByRole("meter").getAttribute("aria-valuenow")).toBe("25");
    expect(screen.getByRole("heading", { name: "Held" })).toBeTruthy();
    expect(screen.getByText("build-1 is held (the whole node) by dev-1")).toBeTruthy();
  });

  it("is a row in the line while it waits, with the coordinator's sentence and the move arrows", () => {
    show([], [WAITS, job("W1", { position: 2, section: "queued", can_run_on: ["build-1"] })]);
    const row = screen.getAllByRole("listitem")[0];
    expect(row.textContent).toContain("Hold for dev-1");
    expect(row.textContent).toContain("1 slot");
    expect(row.textContent).toContain("for 1h 30m at most");
    expect(row.textContent).toContain("it takes build-1 once its slots are free");
    expect(within(row).getByRole("button", { name: "Move one place down" })).toBeTruthy();
  });

  it("asks twice before Release, with Keep hold first, then sends it", async () => {
    const asked: string[] = [];
    vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
      if (init?.method === "POST") asked.push(url);
      return Promise.resolve(new Response(JSON.stringify({ state: "finished" }), { status: 200 }));
    }));
    show([HELD], []);
    const dots = screen.getByRole("button", { name: /^Actions for Hold of build-1/ });
    fireEvent.keyDown(dots, { key: "Enter" });
    fireEvent.click(await screen.findByRole("menuitem", { name: /Release/ }));
    expect(asked).toEqual([]);
    expect(screen.getByText(/Give build-1 back now\? Whatever dev-1 runs there loses the node/)).toBeTruthy();
    const answers = screen.getAllByRole("menuitem");
    expect(answers.map((one) => one.textContent)).toEqual(["Keep hold", "Release now"]);
    fireEvent.click(answers[0]);
    expect(asked).toEqual([]);
    fireEvent.click(await screen.findByRole("menuitem", { name: /Release/ }));
    fireEvent.click(screen.getByRole("menuitem", { name: "Release now" }));
    await waitFor(() => expect(asked).toEqual([`/api/jobs/${HELD.job_id}/release`]));
  });
});

describe("a machine's slots", () => {
  it("tells held slots from busy and free ones, and says who holds them", () => {
    const m = machine({ state: "available", slots: 3, free_slots: 1, held_slots: 1, held: { job_id: "j", client: "dev-1" }, jobs: [job("R1", { state: "running" })] });
    const { container } = render(<Slots machine={m} />);
    const boxes = [...container.querySelectorAll("i")].map((box) => box.className);
    expect(boxes.map((name) => (name.includes("slot-held") ? "held" : name.includes("bg-ink-1") ? "busy" : "free"))).toEqual(["held", "busy", "free"]);
    expect(screen.getByRole("img").getAttribute("aria-label")).toBe("1 of 3 slots free, 1 held. 1 slot held by dev-1");
    expect(shownState(machine({ held_slots: 2, held: { job_id: "j", client: "dev-1" } })).word).toBe("Held");
    expect(shownState(m).word).toBe("Working");
  });
});

describe("kept files", () => {
  const FILES: JobDetail = { ...job("F1LE01", { state: "finished", outcome: "failed", shown_state: "failed", section: "recent", duration_s: 9 }),
    keep: ["playwright-report/", "coverage/lcov.info"],
    files: { count: 23, bytes: 187_300_000, left_out_count: 1, left_out: ["coverage/lcov.info: matches nothing"] },
    files_pack: { days: 7, until: NOW + 6 * 86400 + 60, bytes: 61_200_000 } };

  it("are a quiet paperclip and count on a finished row, and nothing on a job that kept none", () => {
    render(<DoneList jobs={[FILES, job("PLAIN1", { state: "finished", outcome: "passed", section: "recent" })]} last="machine" />);
    const [kept, plain] = screen.getAllByRole("listitem");
    expect(kept.textContent).toContain("23files");
    expect(kept.querySelector("[title^='23 files kept, 187.3 MB; 1 left out']")).toBeTruthy();
    expect(plain.textContent).not.toContain("file");
  });

  it("are a panel on the job's page: each entry, the expiry, the download and the command", () => {
    render(<TipProvider><FilesPanel job={FILES} now={NOW} /></TipProvider>);
    const panel = screen.getByRole("region", { name: "Files" });
    expect(panel.textContent).toContain("23 kept, 187.3 MB");
    expect(panel.textContent).toContain("Kept nothing: it matches nothing.");
    expect(panel.textContent).toMatch(/Here until .*, 6 days left\. Files stay 7 days after a job \(files_days\)\./);
    const link = within(panel).getByRole("link", { name: /Download all/ });
    expect(link.getAttribute("href")).toBe(`/api/jobs/${FILES.job_id}/files.tar.gz`);
    expect(panel.textContent).toContain(`mulebox fetch ${FILES.job_id}`);
  });

  it("say when the pack is gone, and offer no download then", () => {
    render(<TipProvider><FilesPanel job={{ ...FILES, files_pack: { days: 7, until: NOW - 86400, bytes: null } }} now={NOW} /></TipProvider>);
    const panel = screen.getByRole("region", { name: "Files" });
    expect(panel.textContent).toMatch(/Its 23 files \(187\.3 MB\) were removed on /);
    expect(within(panel).queryByRole("link")).toBeNull();
  });
});
