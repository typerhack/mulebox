import { act, cleanup, render } from "@testing-library/react";
import { afterEach, beforeEach, vi } from "vitest";

import type { Job, Machine, QueueSnapshot } from "../../lib/types";
import { heldStore, marksStore } from "../../state/ended";
import { machinesStore, queueStore } from "../../state/live";
import { TipProvider } from "../../ui/Tip";
import { JobsBox } from "./JobsBox";

// What the tests of a job's end on its card share (JobEnds*.test.tsx, M33.15).
// --dur-base where no stylesheet is loaded: 180 ms, so the ring closes in 360 ms and a card
// leaves in 360 ms; the reveal starts a frame (32 ms) after the card is drawn.
export const FRAME = 32, CLOSE = 360, LEAVE = 360;
export const told = FRAME + CLOSE;

export const now = () => Date.now() / 1000;
export const running = (id: string, more: Partial<Job> = {}): Job => ({ job_id: `job-${id}`, project: `proj-${id}`, job: "check",
  state: "running", kind: "job", worker: "build-1", section: "running", elapsed_s: 61, usual_s: 240,
  doing: { stage: "command", cpu_pct: 320, last_line: "ok 12", output_at: now() - 1 }, ...more });
export const ended = (id: string, shown: string): Job => ({ job_id: `job-${id}`, project: `proj-${id}`, job: "check",
  state: "finished", outcome: shown, shown_state: shown, kind: "job", worker: "build-1", section: "recent",
  duration_s: 62, finished_at: now() });
export const snap = (run: Job[], recent: Job[] = []): QueueSnapshot => ({ now: now(), running: run, queued: [], recent });
export const machine: Machine = { name: "build-1", state: "busy", slots: 2, free_slots: 0, capabilities: [], jobs: [], cores: 8 } as Machine;

export const show = (snapshot: QueueSnapshot) => act(() => { queueStore.set({ at: performance.now(), snapshot }); });
export const wait = (ms: number) => act(() => { vi.advanceTimersByTime(ms); });
export const slot = (id: string) => document.querySelector<HTMLElement>(`[data-ended] a[href*="job-${id}"]`)?.closest<HTMLElement>("[data-ended]") ?? null;

export function start(ids: string[], queued: Job[] = []) {
  machinesStore.set({ machines: [machine], total: 1, online: 1, free_slots: 0 });
  queueStore.set({ at: performance.now(), snapshot: { ...snap(ids.map((id) => running(id))), queued } });
  render(<TipProvider><JobsBox /></TipProvider>);
}

// jsdom's page counts as hidden; a dashboard looked at is visible.
export function setUpEnds() {
  beforeEach(() => { vi.useFakeTimers(); vi.spyOn(document, "hidden", "get").mockReturnValue(false); });
  afterEach(() => {
    cleanup();
    vi.useRealTimers();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    localStorage.clear();
    queueStore.set({ snapshot: null, at: 0 });
    machinesStore.set(null);
    marksStore.set({ failed: [], passed: [], recent: [] });
    heldStore.set([]);
  });
}
