// A job's stages as a waterfall: each bar starts where the stage started and is as long as it
// took, on one scale, so where the time went shows at a glance. The tick is where earlier
// passed runs usually ended the stage. That is a length from the past, so nothing here says
// how far along a job is.

import { bytes, duration } from "./format";
import type { JobDetail } from "./types";

export interface StageRow {
  name: string;
  state: "passed" | "failed" | "running" | "cancelled" | "released" | "queued";  // queued: not started
  from: number;            // seconds after the first stage started
  length: number;
  usualAt: number | null;  // where the stage usually ends, on the same scale
  took: string;
  tip: string;
  extra: { text: string; code: boolean } | null;  // the failing line, or what was fetched
}

export interface Timeline {
  rows: StageRow[];
  scale: number;       // seconds the track spans
  elapsed: number;
  running: boolean;
  usual: number | null;
  axis: string[];      // five labels, 0 to the scale
}

// The axis's step: the smallest of these whose four steps hold the whole time, so its five labels
// are each a different, even time (4m, not "2m, 2m" from quarters rounded to whole minutes).
const STEPS = [1, 2, 5, 10, 15, 20, 30, 60, 120, 180, 300, 600, 900, 1200, 1800, 3600, 7200,
               10800, 21600, 43200, 86400];

export function axisStep(seconds: number): number {
  return STEPS.find((step) => step * 4 >= seconds) ?? Math.ceil(seconds / 4 / 86400) * 86400;
}

// A tick's time, exact: 45s, 1m 30s, 2m, 1h 30m.
export function tickText(seconds: number): string {
  if (!seconds) return "0";
  if (seconds < 60) return `${seconds}s`;
  const h = Math.floor(seconds / 3600), m = Math.floor((seconds % 3600) / 60), s = seconds % 60;
  if (h) return m ? `${h}h ${m}m` : `${h}h`;
  return s ? `${m}m ${s}s` : `${m}m`;
}

export function timeline(job: JobDetail, now: number): Timeline | null {
  const steps = job.steps ?? [];
  if (!steps.length) return null;
  const last = steps[steps.length - 1];
  const running = job.state !== "finished" && last.finished_at === null;
  const base = steps[0].started_at;
  const end = running ? now : Math.max(...steps.map((s) => s.finished_at ?? s.started_at));
  const elapsed = Math.max(0, end - base);
  const usual = job.usual?.job_s ?? null;
  const step = axisStep(Math.max(elapsed, usual ?? 0, 1));
  const scale = step * 4;
  const rows = steps.map((step): StageRow => {
    const open = running && step === last;
    const failed = step.stage === job.failed_stage;
    const length = Math.max(0, (step.finished_at ?? (open ? now : step.started_at)) - step.started_at);
    const typical = job.usual?.stages?.[step.stage] ?? null;
    const took = `${duration(length)}${open ? " so far" : ""}`;
    const from = step.started_at - base;
    const extra = failed && step.failing_line ? { text: step.failing_line, code: true }
      : step.bytes_downloaded ? { text: `${bytes(step.bytes_downloaded)} fetched`, code: false } : null;
    return {
      name: step.stage, state: open ? "running" : failed ? "failed" : "passed", from, length,
      usualAt: typical === null ? null : Math.min(from + typical, scale), took, extra,
      tip: `${step.stage}: ${took}${failed ? ", failed" : ""}${typical === null ? "" : `, usually ${duration(typical)}`}`,
    };
  });
  const axis = [0, 1, 2, 3, 4].map((n) => tickText(n * step));
  return { rows, scale, elapsed, running, usual, axis };
}
